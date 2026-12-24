"""Pubblico scelto e raggiunto: grouping by setting and date, shares, and what counts as a difference."""
import asyncio
import random

import pytest

from ad_library_insights import mcp_app, packs, service
from ad_library_insights.lab import pubblico

BANDS = pubblico.BANDS


def _reach(bands, male, female, country="IT", cells=False, countries=1):
    out = {"available": True, "countries_reached": countries,
           "by_age": [{"age_range": band, "reach": n} for band, n in zip(BANDS, bands)],
           "by_gender": {"male": male, "female": female, "unknown": 0}}
    if cells:
        share = male / (male + female)
        out["breakdown_3d"] = [{"country": country, "age_range": band, "male": round(n * share),
                                "female": n - round(n * share), "unknown": 0, "reach": n}
                               for band, n in zip(BANDS, bands)]
    return out


def _ad(lib_id, bands=(100, 200, 200, 200, 200, 100), men=0.5, *, gender="All", ages=(18, 65), started="2026-01-10",
        page="Acme Co", page_id="1", places=("Italy",), scale=100, **extra):
    bands = [n * scale for n in bands]
    male = round(sum(bands) * men)
    return {"library_id": lib_id, "advertiser": page, "page_id": page_id, "ad_started": started, "started": started,
            "body": f"Text of {lib_id}", "members": [{"library_id": lib_id, "started": started}],
            "audience": {"age_min": ages[0], "age_max": ages[1], "gender": gender,
                         "locations_included": [{"name": name} for name in places], "locations_excluded": []},
            "reach": _reach(bands, male, sum(bands) - male, **extra)}


YOUNG = (300, 300, 240, 100, 40, 20)       # 16% aged 45 and over
OLDER = (130, 290, 190, 200, 130, 60)      # 39%


def test_nothing_opened_and_nothing_published_are_told_apart():
    assert pubblico.analyze([{"library_id": "1"}], "IT")["reason"] == "not_read"
    unread = _ad("1")
    unread["reach"] = {"available": False}
    report = pubblico.analyze([unread], "IT")
    assert report == {"available": False, "reason": "no_reach", "groups": []}


def test_same_setting_with_a_wide_gap_is_pointed_out():
    [group] = pubblico.analyze([_ad("1", YOUNG), _ad("2", OLDER)], "IT")["groups"]
    assert group["state"] == "differs" and group["view"] == "age" and group["age"] == 45
    assert group["ages"]["45"] == {"low": 16.0, "high": 39.0, "points": 17, "notable": True}


def test_a_small_gap_is_called_alike():
    [group] = pubblico.analyze([_ad("1", OLDER), _ad("2", OLDER, men=0.55)], "IT")["groups"]
    assert group["state"] == "alike"
    assert not any(row["notable"] for row in group["ages"].values())


def test_a_gap_equal_to_the_limit_is_not_notable():
    assert pubblico._spread([20.0, 32.0], 12)["notable"] is False
    assert pubblico._spread([20.0, 32.1], 12)["notable"] is True


def test_the_usual_gap_grows_with_the_number_of_ads():
    # the table of the studentised range, 10% column, infinite degrees of freedom
    for ads, table in ((2, 2.326), (3, 2.902), (5, 3.478), (10, 4.129)):
        assert pubblico._usual_range(ads) == pytest.approx(table, abs=0.002)
    assert [pubblico.widen(12, n) for n in (1, 2, 3, 5, 10, 20)] == [12, 12, 15, 18, 21, 24]


@pytest.mark.parametrize("ads", [2, 3, 5, 10, 20, 30])
def test_ads_that_do_not_really_differ_are_seldom_pointed_out(ads):
    """Ten times in a hundred, whatever the size of the group: it was 82 in a hundred with ten ads."""
    rng = random.Random(ads)
    spread = pubblico.GENDER_POINTS / 2.326                   # two such ads stay within the limit nine times in ten
    wrong = sum(pubblico._spread([rng.gauss(50, spread) for _ in range(ads)], pubblico.GENDER_POINTS)["notable"] for _ in range(3000))
    assert 0.07 < wrong / 3000 < 0.13


def test_the_limit_shown_for_a_group_is_the_one_for_its_size():
    [group] = pubblico.analyze([_ad(str(n), men=0.40 + 0.01 * n) for n in range(20)], "IT")["groups"]
    assert group["men"]["points"] == 24 and group["men"]["high"] - group["men"]["low"] == pytest.approx(19)
    assert group["state"] == "alike" and not group["men"]["notable"]       # 19 points among 20 ads: nothing to say


@pytest.mark.parametrize("other", [{"gender": "Women"}, {"ages": (18, 54)}, {"places": ("Milan, Italy",)},
                                   {"page_id": "2", "page": "Other"}, {"started": "2026-02-10"}])
def test_ads_that_cannot_be_compared_stay_apart(other):
    groups = pubblico.analyze([_ad("1", YOUNG), _ad("2", OLDER, **other)], "IT")["groups"]
    assert [len(group["ads"]) for group in groups] == [1, 1]


def test_thirty_days_apart_are_compared_and_thirty_one_are_not():
    near = pubblico.analyze([_ad("1"), _ad("2", started="2026-02-09")], "IT")["groups"]
    far = pubblico.analyze([_ad("1"), _ad("2", started="2026-02-10")], "IT")["groups"]
    assert (len(near), len(far)) == (1, 2)


def test_an_ad_without_a_date_is_never_compared():
    groups = pubblico.analyze([_ad("1"), _ad("2"), _ad("3", started=None)], "IT")["groups"]
    assert sorted(len(group["ads"]) for group in groups) == [1, 2]


def test_chosen_gender_respected():
    [group] = pubblico.analyze([_ad("1", men=0.0, gender="Women", ages=(25, 45))], "IT")["groups"]
    assert group["state"] == "respected" and group["view"] == "gender" and group["suggestion"] is False


@pytest.mark.parametrize("gender,men", [("Women", 0.6), ("Men", 0.4)])
def test_chosen_gender_not_kept_with_an_open_upper_age(gender, men):
    [group] = pubblico.analyze([_ad("1", men=men, gender=gender)], "IT")["groups"]
    assert group["state"] == "beyond" and group["suggestion"] is True


def test_chosen_gender_not_kept_with_a_limited_age_gives_no_explanation():
    [group] = pubblico.analyze([_ad("1", men=0.6, gender="Women", ages=(18, 54))], "IT")["groups"]
    assert group["state"] == "beyond" and group["suggestion"] is False


@pytest.mark.parametrize("men,state", [(0.005, "respected"), (0.05, "mostly"), (0.19, "mostly"), (0.2, "beyond")])
def test_how_far_the_chosen_gender_was_kept(men, state):
    [group] = pubblico.analyze([_ad("1", men=men, gender="Women")], "IT")["groups"]
    assert group["state"] == state


def test_people_of_unknown_gender_count_for_age():
    ad = _ad("1", OLDER, cells=True)
    ad["reach"]["breakdown_3d"][5]["unknown"] = 5000
    [group] = pubblico.analyze([ad], "IT")["groups"]
    assert group["ads"][0]["bands"][5] == 6000 + 5000 and sum(group["ads"][0]["male_bands"]) == group["ads"][0]["male"]


def test_too_few_people_give_no_share():
    report = pubblico.analyze([_ad("1", scale=0.9)], "IT")
    assert report["available"] is False and report["reason"] == "too_few"
    assert report["groups"][0]["too_few_people"] == 1 and "men" not in report["groups"][0]


def test_searched_country_is_used_only_when_every_ad_has_it():
    cells = _ad("1", YOUNG, cells=True, countries=3)
    [group] = pubblico.analyze([cells, _ad("2", OLDER, cells=True, countries=3)], "IT")["groups"]
    assert group["scope"] == "country" and group["ads"][0]["male_bands"]
    [mixed] = pubblico.analyze([cells, _ad("2", OLDER, countries=3)], "IT")["groups"]
    assert mixed["scope"] == "published" and mixed["ads"][0]["male_bands"] is None


def test_from_age_reads_the_share_from_that_age_up():
    assert pubblico.from_age([10, 20, 30, 20, 10, 10], 18) == 100
    assert pubblico.from_age([10, 20, 30, 20, 10, 10], 65) == 10
    assert pubblico.from_age([0] * 6, 45) == 0


def test_findings_come_first():
    ads = [_ad("1", page_id="1", page="One"), _ad("2", men=0.0, gender="Women", ages=(25, 45), page_id="2", page="Two"),
           _ad("3", men=0.6, gender="Women", page_id="3", page="Three")]
    assert [g["page"] for g in pubblico.analyze(ads, "IT")["groups"]] == ["Three", "Two", "One"]


def test_other_ads_of_a_concept_are_compared_with_their_own_date():
    lead, other = _ad("1", YOUNG), _ad("2", OLDER, started="2026-01-20")
    lead["members"] += other["members"]
    lead["card_details"] = {"2": {"audience": other["audience"], "reach": other["reach"]}}
    [group] = pubblico.analyze([lead], "IT")["groups"]
    assert [(ad["library_id"], ad["concept_id"], ad["started"]) for ad in group["ads"]] == [
        ("1", "1", "2026-01-10"), ("2", "1", "2026-01-20")]


def test_deepen_keeps_audience_and_reach_of_the_other_ads():
    lead, other = _ad("1", YOUNG), _ad("2", OLDER)
    lead.update(members=[{"library_id": "1", "started": "2026-01-10", "impression_rank": 1},
                         {"library_id": "2", "started": "2026-01-12", "impression_rank": 2}],
                impression_rank=1, creatives=2, cards=2, copies_total=2, days_running=5, ad_days=5, repetitions=2,
                creative_variants=2, longevity_score=1.0)
    found = {i: {"ok": True, "details": {"reach": ad["reach"], "audience": ad["audience"], "payer": None, "page": None}}
             for i, ad in (("1", lead), ("2", other))}
    lead.pop("reach"), lead.pop("audience")

    class Client:
        media = None

        async def read_details(self, *args):
            return {i: found[i] for i in args[1]}

    result = {"ads": [lead], "url": "u", "country": "IT", "mode": "company", "signals": {}}
    real = service.media.save_ad_media
    service.media.save_ad_media = lambda *args: None
    try:
        asyncio.run(service.deepen(Client(), result, 1))
    finally:
        service.media.save_ad_media = real
    [group] = result["pubblico"]["groups"]
    assert len(group["ads"]) == 2 and group["state"] == "differs"
    assert "card_details" not in mcp_app.compact_result(result)["ads"][0]


def test_summary_states_the_limit():
    lines = pubblico.format_summary(pubblico.analyze([_ad("1", YOUNG), _ad("2", OLDER)], "IT"))
    assert "2 ad(s) compared (id 1, 2)" in lines[0]                       # which ads, or nobody can check it
    assert "16.0%-39.0%" in lines[0] and "does not say" in lines[-1]
    assert pubblico.format_summary(None)[0].startswith("- Not available")
    assert packs.pubblico is pubblico


def test_embedded_page_carries_every_text_it_can_show_in_both_languages():
    import json
    import re
    raw = json.loads((mcp_app.STATIC_DIR / "strings.json").read_text(encoding="utf-8"))
    found = re.search(r"window\.__STRINGS__=\(a=>\{.*?\}\)\((\{.*?\})\);</script>", mcp_app.build_studio_html(), re.S)
    paired = json.loads(found.group(1))
    # a text used twice is written once: the second key holds the name of the first, as the page reads it
    assert {k: paired.get(v, v).split("^") for k, v in paired.items()} == {
        k: [raw["it"][k], raw["en"][k]] for k in raw["en"] if not mcp_app.CONNECTION_TEXTS.match(k)}
    # the texts left out are used only by the connection screen, which the embedded page never draws
    script = (mcp_app.STATIC_DIR / "app.js").read_text(encoding="utf-8")
    start, end = script.index("/* ---------- connection to Claude Code"), script.index("function updateProgress()")
    outside = mcp_app._WEB_ONLY.sub("", script[:start] + script[end:]).split("\n")
    left = [line for line in outside for key in re.findall(r"t\([`']((?:way|link|how|country|wall|lv\.see)\.[\w.]*)", line)
            if mcp_app.CONNECTION_TEXTS.match(key) and "IS_MCP_APP ? ''" not in line]
    assert left == []
