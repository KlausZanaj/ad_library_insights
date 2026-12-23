"""What was read, counted once; active and ended ads together; the ads of the EU and the UK only."""
import asyncio
from datetime import date, timedelta

import pytest

from ad_library_insights import history, records, service
from ad_library_insights.browser import PageSnapshot
from ad_library_insights.client import AdLibraryClient

AS_OF = date(2026, 12, 23)
PAGE = "42"


def stamp(day):
    from datetime import datetime, timezone
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp())


def edge(*ads, copies=None, text="Desk"):
    """One card: every ad is (id, started, ended or None, delivered in the EU or UK)."""
    return {"node": {"collated_results": [
        {"ad_archive_id": i, "is_active": ended is None, "start_date": stamp(started),
         "end_date": stamp(ended or AS_OF.isoformat()), "is_aaa_eligible": area, "page_id": PAGE,
         **({"collation_count": copies or len(ads)} if place == 0 else {}),
         "snapshot": {"page_name": "Northwind Desks", "display_format": "image", "body": {"text": text}}}
        for place, (i, started, ended, area) in enumerate(ads)]}}


def client(active, everything, seen=None, uk=([], 0)):
    """A client whose library answers with (edges, total) for each list; None is a block."""
    async def render(url, wait_seconds, scroll_rounds, on_progress=None):
        if on_progress:
            on_progress({"cards": 1, "listed": 3})
        if seen is not None:
            seen.append("all" if "active_status=all" in url else "active")
        answer = uk if "country=GB" in url else everything if "active_status=all" in url else active
        if answer is None:
            return PageSnapshot(url=url, status_code=403, page_text="", cards=[])
        edges, total = answer
        text = "~5 results" if edges else "No ads match your search criteria"
        return PageSnapshot(url=url, status_code=200, page_text=text, cards=[], edges=edges, total_count=total)

    async def no_wait(_seconds):
        return None
    return AdLibraryClient(renderer=render, sleep=no_wait, max_retries=0)


def company(found, country="IT", status="all"):
    return asyncio.run(service.research_company(found, country, page_id=PAGE, active_status=status, as_of=AS_OF))


def test_identical_ads_served_twice_do_not_make_a_list_complete():
    # two cards of the same group: each says "50 copies", but two ads were read out of a hundred
    cards = [edge(("1", "2026-12-01", None, True), copies=50, text="A"), edge(("2", "2026-12-01", None, True), copies=50, text="B")]
    found = company(client((cards, 100), (cards, 100)))
    assert found["signals"]["loaded_share"] == 0.02 and found["signals"]["ads_read"] == 2
    assert found["durata"]["reason"] == found["ritmo"]["reason"] == "partial_list"


def test_identical_ads_on_one_card_count_one_by_one():
    card = [edge(("1", "2026-12-01", None, True), ("2", "2026-11-01", None, True), ("3", "2026-10-01", None, True))]
    found = company(client((card, 3), (card, 3)))
    assert found["signals"]["loaded_share"] == 1.0 and found["signals"]["active_ads"] == 3 and found["ads_parsed"] == 1
    assert found["ads"][0]["started"] == "2026-10-01"             # on air since the first of them
    assert [run[0] for run in found["ads"][0]["runs"]] == ["3", "2", "1"]


def test_share_read_is_never_rounded_up():
    ads = [{"library_id": str(i)} for i in range(199)]
    assert records.share_read(ads, 200) == 0.99 and records.share_read(ads, None) is None


def test_a_page_that_stopped_shows_its_ended_ads_without_asking():
    seen = []
    ended = [edge(("1", "2026-05-01", "2026-06-24", True))]
    found = company(client(([], 0), (ended, 1), seen))
    assert seen == ["active", "all"] and found["ok"]
    assert found["signals"]["active_ads"] == 0 and not found["signals"]["active_ads_at_least"]
    assert found["signals"]["listed_ads"] == 1 and found["ads"][0]["ended"] == "2026-06-24"


def test_active_ads_missing_from_a_cut_list_are_added_after_it():
    old = [edge(("1", "2026-01-01", "2026-03-01", True), text="Old")]
    now = [edge(("9", "2026-12-20", None, True), text="New")]
    found = company(client((now, 1), (old, 400)))
    ranks = {ad["library_id"]: (ad["impression_rank"], ad["status"]) for ad in found["ads"]}
    assert ranks == {"1": (1, "inactive"), "9": (2, "active")}
    assert found["signals"]["active_ads"] == 1 and found["signals"]["loaded_share"] == 0.0


def test_one_list_that_does_not_load_is_declared_and_the_other_is_used():
    now = [edge(("9", "2026-12-20", None, True))]
    found = company(client((now, 1), None))
    assert found["ok"] and found["signals"]["active_ads"] == 1 and found["signals"]["loaded_share"] is None
    assert found["durata"]["reason"] == "partial_list"            # nothing is said about how long ads last
    found = company(client(None, (now, 1)))
    assert found["signals"]["active_ads"] == 1 and found["signals"]["active_ads_at_least"] is True


def test_the_eu_and_uk_together_leave_out_ads_delivered_elsewhere():
    asia = [edge((str(i), "2026-12-01", None, False), text=f"Asia {i}") for i in range(3)]
    europe = [edge(("9", "2026-10-05", "2026-10-19", True), text="Europa")]
    lists = (asia, 3), (asia + europe, 4)
    found = company(client(*lists), "EU")
    assert [ad["library_id"] for ad in found["ads"]] == ["9"] and found["outside_area"] == 3
    assert found["signals"]["active_ads"] == 0 and not found["signals"]["active_ads_at_least"]
    assert found["signals"]["listed_ads"] == 1 and found["signals"]["loaded_share"] == 1.0
    assert len(company(client(*lists), "ALL")["ads"]) == 4        # no area asked for: nothing is left out


def test_ads_of_the_united_kingdom_alone_are_found_in_its_own_list():
    # the library marks the ads of the European Union only: one that ran in the UK alone looks like one of Asia
    asia, london = edge(("1", "2026-12-01", None, False), text="Asia"), edge(("2", "2026-12-02", None, False), text="London")
    both, seen = ([asia, london], 2), []
    found = company(client(both, both, seen, uk=([london], 1)), "EU")
    assert [ad["library_id"] for ad in found["ads"]] == ["2"] and found["outside_area"] == 1 and len(seen) == 3
    assert found["signals"]["active_ads"] == 1 and not found["signals"]["active_ads_at_least"]
    unread = company(client(both, both, uk=None), "EU")["signals"]
    assert unread["active_ads"] == 0 and unread["active_ads_at_least"] is True and unread["listed_ads"] is None


def test_the_list_of_the_united_kingdom_is_asked_only_when_it_is_needed():
    rome, seen = ([edge(("1", "2026-12-01", None, True))], 1), []
    assert company(client(rome, rome, seen), "EU")["outside_area"] == 0 and len(seen) == 2


def test_a_card_of_identical_ads_keeps_only_those_of_the_area():
    card = edge(("1", "2026-12-01", None, False), ("2", "2026-10-01", "2026-10-09", True))
    kept, outside = records.in_area(records.ads_from_edges([card]))
    assert outside == {"1"} and kept[0]["library_id"] == "2" and kept[0]["ad_url"].endswith("id=2")
    assert kept[0]["status"] == "inactive" and kept[0]["ended"] == "2026-10-09" and kept[0]["collation_ids"] == []


def test_the_count_of_an_area_is_a_floor_when_the_list_was_cut():
    now = [edge(("9", "2026-12-20", None, True))]
    found = company(client((now, 80), (now, 90)), "EU")["signals"]
    assert found["active_ads"] == 1 and found["active_ads_at_least"] is True and found["listed_ads"] is None


def test_what_changed_compares_active_ads_only():
    card = [edge(("1", "2026-12-01", None, True), text="Now"), edge(("2", "2026-01-01", "2026-02-01", True), text="Then")]
    found = company(client((card[:1], 1), (card, 2)))
    snapshot = history.snapshot_of(history.active_only(found))
    assert [ad["library_id"] for ad in snapshot["ads"]] == ["1"] and snapshot["loaded_share"] == 1.0


def test_active_and_ended_concepts_take_turns_in_the_reading():
    from ad_library_insights import rating
    ads = [{"library_id": str(i), "impression_rank": i, "status": "inactive" if i < 9 else "active"} for i in range(1, 11)]
    assert [ad["library_id"] for ad in rating.first_concepts(ads, 4)] == ["9", "1", "10", "2"]


@pytest.mark.parametrize("status", ["active", "all"])
def test_new_ads_per_week_count_every_launch(status):
    card = [edge(*[(str(i), "2026-12-20", None, True) for i in range(8)])]
    assert company(client((card, 8), (card, 8)), status=status)["signals"]["new_per_week"] == 2.0


def test_progress_says_which_list_is_being_read():
    lists, told = ([edge(("1", "2026-12-01", None, False))], 1), []
    asyncio.run(service.research_company(client(lists, lists), "EU", page_id=PAGE, active_status="all", as_of=AS_OF,
                                         on_progress=told.append))
    assert told == [{"cards": 1, "listed": 3, "list": name} for name in ("active", "all", "uk")]


# --- found by the independent check of the figures ----------------------------------------

def test_an_idea_is_on_air_while_one_of_its_ads_is_even_when_the_most_shown_has_ended():
    ended, on = edge(("1", "2026-03-01", "2026-05-01", True)), edge(("2", "2026-12-01", None, True))
    found = company(client(([on], 1), ([ended, on], 2)))
    assert len(found["ads"]) == 1 and found["ads"][0]["library_id"] == "1"
    assert found["ads"][0]["status"] == "active" and found["ads"][0]["ended"] is None
    assert history.active_only(found)["ads_parsed"] == 1


def test_the_pace_is_compared_only_where_ended_ads_are_kept():
    old = [edge((str(i), (date(2026, 11, 20) - timedelta(days=9 * i)).isoformat(), None, True), text=f"old {i}") for i in range(20)]
    new = [edge((str(100 + i), "2026-12-15", None, True), text=f"new {i}") for i in range(30)]
    lists = ((old + new, 50), (old + new, 50))
    assert company(client(*lists), "IT")["spinta"]["state"] == "pushing"
    for country in ("US", "ALL"):
        found = company(client(*lists), country)
        assert (found["spinta"]["state"], found["spinta"]["reason"], found["spinta"]["year"]) == ("on_air", "country", None)
        assert found["durata"]["reason"] == "country"


def test_without_the_list_of_the_united_kingdom_the_gap_is_declared():
    here = [edge(("1", "2026-05-01", None, True))]
    there = [edge(("2", "2026-12-20", None, False), text="Chair")]
    found = company(client((here + there, 2), (here + there, 2), uk=None), "EU")
    assert found["area_known"] is False and found["outside_area"] == 1
    assert found["spinta"]["reason"] == "area" and found["spinta"]["at_least"] is True


def test_a_few_unread_ads_of_the_united_kingdom_make_a_floor_not_a_gap():
    here = [edge((str(i), "2026-05-01", None, True), text=f"desk {i}") for i in range(5)]
    london = [edge((str(100 + i), "2026-12-20", None, False), text=f"chair {i}") for i in range(20)]
    lists = (here + london, 25)
    for total, known in ((21, True), (40, False)):                      # 20 read out of 21, then out of 40
        found = company(client(lists, lists, uk=(london, total)), "EU")
        assert found["area_known"] is known and (found["spinta"]["reason"] == "area") is not known
        assert found["signals"]["active_ads_at_least"] is True          # one ad is missing: the count says "at least"
    whole = company(client(lists, lists, uk=(london, 20)), "EU")
    assert whole["signals"]["active_ads_at_least"] is False


def test_the_list_holds_the_ended_ads_only_where_the_library_keeps_them():
    said = lambda country, status: service.listed_status({"country": country, "active_status": status})
    assert [said("IT", "all"), said("EU", "all"), said("US", "all"), said("ALL", "all"), said("IT", "active")] \
        == ["all", "all", "active", "active", "active"]


def test_the_pace_told_after_the_reading_of_people_still_knows_the_country(tmp_path, monkeypatch):
    # the rate is computed again once the details are read: that step used to forget where it was
    from ad_library_insights import server
    saved = history.History(tmp_path)
    monkeypatch.setattr(server.history, "History", lambda: saved)
    old = [edge((str(i), (date(2026, 11, 20) - timedelta(days=9 * i)).isoformat(), None, True), text=f"old {i}") for i in range(20)]
    new = [edge((str(100 + i), "2026-12-15", None, True), text=f"new {i}") for i in range(30)]
    for country, source in (("US", "active_only"), ("IT", "cohort_all")):
        found = company(client((old + new, 50), (old + new, 50)), country)
        again = asyncio.run(server._deepen(found, 0, False, True))
        assert again["ritmo"]["source"] == source, country


def test_ads_seen_on_air_are_never_reported_as_none():
    found = company(client(([], 0), ([edge(("1", "2026-12-01", None, True), ("2", "2026-12-02", None, True))], 2)))
    assert found["signals"]["active_ads"] == 2 and found["signals"]["active_ads_at_least"] is True
    assert found["spinta"]["state"] == "on_air"


def test_the_two_lists_never_contradict_each_other():
    active = [edge(("9", "2026-12-01", None, True), ("10", "2026-12-02", None, True))]
    both = [edge(("9", "2026-12-01", "2026-12-23", True))]
    found = company(client((active, 2), (both, 1)))
    assert found["ads"][0]["status"] == "active" and records.active_ids(found["ads"]) == {"9", "10"}
    assert [run[0] for run in found["ads"][0]["runs"] if run[3]] == ["9", "10"]


def test_the_pace_of_a_country_without_ended_ads_is_told_as_active_only(tmp_path):
    """The rate is computed again after the details: that step must still know what the list holds."""
    from ad_library_insights.web.app import Job, create_app

    old = [edge((str(i), (date.today() - timedelta(days=33 + 9 * i)).isoformat(), None, True), text=f"old {i}") for i in range(20)]
    new = [edge((str(100 + i), (date.today() - timedelta(days=5)).isoformat(), None, True), text=f"new {i}") for i in range(30)]
    asgi = create_app(client=client((old + new, 50), (old + new, 50)), home=tmp_path)
    space = asgi.state.workspace
    for country, source in (("US", "active_only"), ("IT", "cohort_all")):
        params = {"mode": "company", "page_id": "42", "country": country, "active_status": "all", "level": "data",
                  "deep": 0, "frames": False, "scroll_rounds": 5, "use_cache": False}
        job = Job(id=country, params=params)
        found = asyncio.run(space._collect(job, params, "42"))
        assert found["ritmo"]["source"] == source, country
        assert found["ritmo"]["as_of"] == found["spinta"]["as_of"]


def test_today_is_the_day_the_list_was_read():
    from datetime import datetime
    both = ([edge(("1", "2026-12-01", None, True))], 1)
    found = client(both, both)
    found._clock = lambda: datetime(2026, 12, 20, 12).timestamp()
    result = asyncio.run(service.research_company(found, "IT", page_id=PAGE, active_status="all"))
    assert result["spinta"]["as_of"] == "2026-12-20"


def test_a_message_keeps_its_words_in_every_language():
    italian = edge(("1", "2026-12-01", None, True), text="La scrivania per lavorare in piedi è di nuovo disponibile con lo sconto del 37% \U0001f389\U0001f389")
    german = edge(("2", "2026-12-02", None, True), text="Der Schreibtisch für das Arbeiten im Stehen ist wieder da und wir geben dir 37% Rabatt \U0001f389\U0001f389")
    found = company(client(([italian, german], 2), ([italian, german], 2)))
    assert found["ads_parsed"] == 1 or len(found["ads"]) == 1
    assert set(found["ads"][0]["said"]) == {"it", "de"} and found["ads"][0]["said"]["it"].startswith("La scrivania")
    alone = company(client(([italian], 1), ([italian], 1)))
    assert alone["ads"][0]["said"] is None
