"""Is the company pushing now: the comparison is made only when it can hold."""
from datetime import date, timedelta

from ad_library_insights.lab import spinta

AS_OF = date(2026, 12, 23)


def ads(*days_ago, ended=None):
    return [{"library_id": str(i), "started": (AS_OF - timedelta(days=d)).isoformat(),
             "ended": (AS_OF - timedelta(days=ended)).isoformat() if ended is not None else None,
             "status": "inactive" if ended is not None else "active"} for i, d in enumerate(days_ago)]


def ask(rows, active=5, share=1.0, floor=False, status="all"):
    return spinta.analyze(rows, {"active_ads": active, "active_ads_at_least": floor, "loaded_share": share}, AS_OF, status)


USUAL = [d for week in range(4, 44) for d in (week * 7, week * 7 + 3)]        # two a week for forty weeks


def test_more_launches_than_usual_is_a_push_and_fewer_is_a_slowdown():
    push = ask(ads(*USUAL, *range(1, 25)))
    assert (push["state"], push["recent"], push["usual"]) == ("pushing", 24, 8.1)
    assert ask(ads(*USUAL, 5))["state"] == "slowing"
    assert ask(ads(*USUAL, *range(1, 9)))["state"] == "steady"


def test_a_difference_that_chance_explains_is_not_a_push():
    few = ask(ads(*[40 + 28 * k for k in range(8)], 3, 9))                      # two against one a month
    assert few["state"] == "steady" and few["recent"] == 2 and few["usual"] == 1.1


def test_no_comparison_on_a_partial_list_a_short_past_or_active_ads_only():
    rows = ads(*USUAL, *range(1, 25))
    for answer in (ask(rows, share=0.4), ask(rows, share=None), ask(rows, status="active")):
        assert answer["state"] == "on_air" and answer["usual"] is None and answer["peak"] is None
    young = ask(ads(1, 2, 3, 60))
    assert young["state"] == "on_air" and young["recent"] == 3 and young["usual"] is None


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
