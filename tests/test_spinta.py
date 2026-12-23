"""Is the company pushing now: the comparison is made only when it can hold."""
import random
from datetime import date, timedelta

from ad_library_insights.lab import spinta

AS_OF = date(2026, 12, 23)


def ads(*days_ago, ended=None):
    return [{"library_id": str(i), "started": (AS_OF - timedelta(days=d)).isoformat(),
             "ended": (AS_OF - timedelta(days=ended)).isoformat() if ended is not None else None,
             "status": "inactive" if ended is not None else "active"} for i, d in enumerate(days_ago)]


def ask(rows, active=5, share=1.0, floor=False, status="all", **known):
    return spinta.analyze(rows, {"active_ads": active, "active_ads_at_least": floor, "loaded_share": share}, AS_OF, status, **known)


USUAL = [d for week in range(4, 44) for d in (week * 7, week * 7 + 3)]        # two a week for forty weeks


def test_above_every_other_month_is_a_push_and_below_every_one_a_slowdown():
    push = ask(ads(*USUAL, *range(1, 25)))
    assert (push["state"], push["recent"], push["usual"], push["days"]) == ("pushing", 24, 8, 305)
    assert ask(ads(*USUAL, 5))["state"] == "slowing"
    assert ask(ads(*USUAL, *range(1, 9)))["state"] == "steady"
    assert ask(ads(*USUAL))["state"] == "slowing"                       # none at all is never the usual pace


def test_a_month_like_others_of_the_year_is_not_called_a_push():
    busy = ask(ads(*USUAL, *[100] * 40, *[1] * 24))                     # one batch of forty in the autumn
    assert (busy["state"], busy["recent"], busy["usual"]) == ("above", 24, 8)
    assert (busy["previous"], busy["most"], busy["least"]) == (8, 48, 8)
    quiet = ask(ads(*[d for d in USUAL if not 84 <= d < 112], 2))
    assert (quiet["state"], quiet["recent"]) == ("below", 1)


def test_a_quiet_month_across_two_periods_is_not_missed():
    # nothing for four weeks, half in one period of twenty-eight days and half in the next
    rows = ads(*[d for d in USUAL if not 126 <= d < 154], 2)
    assert (ask(rows)["state"], ask(rows)["recent"]) == ("below", 1)


def test_the_same_season_a_year_ago_is_part_of_the_year():
    # thirty-three ads around last Christmas: twenty this Christmas are not a push, whatever came in between
    answer = ask(ads(*[d for d in USUAL if d < 300], *[345] * 33, *range(1, 21)))
    assert (answer["state"], answer["most"], answer["days"]) == ("above", 33, 346)
    assert ask(ads(*USUAL, *[500] * 99, *range(1, 25)))["days"] == 365        # and nothing older than a year


def test_the_usual_pace_is_a_whole_number_and_it_is_the_one_compared():
    answer = ask(ads(*USUAL, *range(1, 13)))
    assert isinstance(answer["usual"], int) and answer["state"] == ("pushing" if answer["recent"] >= 1.5 * answer["usual"] else "steady")


def test_a_handful_of_ads_is_told_without_a_verdict():
    for rows in (ads(700, 2), ads(*[40 + 28 * k for k in range(8)], 3, 9)):
        assert ask(rows)["state"] == "on_air" and ask(rows)["reason"] == "few"


def test_no_comparison_when_it_would_not_hold():
    rows = ads(*USUAL, *range(1, 25))
    for how, reason in (({"share": .4}, "partial"), ({"share": None}, "partial"), ({"status": "active"}, "active_only"),
                        ({"ended_kept": False}, "country"), ({"area_known": False}, "area")):
        answer = ask(rows, **how)
        assert (answer["state"], answer["reason"]) == ("on_air", reason)
        assert answer["usual"] is answer["peak"] is answer["year"] is None
    young = ask(ads(1, 2, 3, 60))
    assert (young["state"], young["reason"], young["recent"], young["usual"]) == ("on_air", "young", 3, None)


def test_launches_in_batches_at_a_steady_pace_are_seldom_called_a_push():
    """The days of a page that launches in batches, shuffled: nothing changed, so a verdict is a mistake."""
    days = [0] * 300 + [1] * 12 + [3] * 8 + [10] * 10 + [30] * 6
    dice, said = random.Random(7), 0
    for _ in range(400):
        dice.shuffle(days)
        said += ask(ads(*[age for age, n in enumerate(days) for _ in range(n)]))["state"] in ("pushing", "slowing")
    assert said / 400 < .1


def test_a_page_without_dates_is_still_told():
    answer = ask([{"library_id": "1", "started": None, "status": "active"}], active=1)
    assert answer["state"] == "on_air" and answer["last_start"] is None and answer["recent"] is None


def test_a_stopped_company_still_says_how_many_it_launched():
    answer = ask(ads(5, 9, 200), active=0)
    assert (answer["state"], answer["recent"], answer["usual"]) == ("stopped", 2, None)


def test_stopped_needs_the_list_of_the_active_ads():
    rows = ads(200, 190, ended=182)
    assert ask(rows, active=0)["state"] == "stopped" and ask(rows, active=0)["last_end"] == "2026-06-24"
    assert ask(rows, active=0, floor=True)["state"] == "unknown"
    assert ask([], active=0)["state"] == "none"


def test_the_weeks_that_hold_most_launches():
    peak = ask(ads(*[340 + i for i in range(20)], 200, 199, 100, ended=5), active=0)["peak"]
    assert peak == {"from": "2025-12-29", "to": "2026-01-17", "ads": 20, "of": 23}
    assert ask(ads(*USUAL))["peak"] is None


def test_identical_ads_on_one_card_are_launches_too():
    card = {"library_id": "1", "started": "2026-12-01", "status": "active",
            "runs": [["1", "2026-12-01", None, True], ["2", "2026-12-02", None, True]]}
    assert ask([card, card])["year"] == 2


def test_how_long_ads_last_is_told_only_on_enough_ended_ads_and_a_whole_list():
    ended = [{"library_id": f"e{i}", "started": (AS_OF - timedelta(days=60)).isoformat(),
              "ended": (AS_OF - timedelta(days=60 - long)).isoformat(), "status": "inactive"} for i, long in enumerate([1, 3, 3, 4, 8, 8, 9, 20, 30, 40])]
    assert ask([*ended, *ads(400, 2)])["lasted"] == 8                   # active ads have not ended
    assert ask(ended[1:])["lasted"] is None
    assert ask(ended, share=0.5)["lasted"] is None
