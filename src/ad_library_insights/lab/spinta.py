"""Is the company pushing now? Launches of the last four weeks against its other weeks of the year.

Counted in ads, each on the day it started. Ads are launched in batches, so a formula that takes
them one by one would call a push what is only a busy month: the last four weeks are set beside
every other four weeks in a row of the year, starting from any day. ``pushing`` and ``slowing``
are said only when the last four are above, or below, all of them and well away from the middle
one. The comparison is made only when it can hold: ended ads are kept by the library (it does so for the European
Union and the United Kingdom), the list was read to its end, there is half a year to look at.
Otherwise the answer is what is certain, how many ads are on air and when the last one started.
"""
from __future__ import annotations

from datetime import date, timedelta
from itertools import accumulate
from statistics import median_low

COMPLETE_SHARE = 0.9
RECENT_DAYS = 28
YEAR_DAYS = 365               # the library keeps ended ads for a year: the same season a year ago is part of it
MIN_WINDOWS = 6               # whole periods before the last four weeks
RATIO = 1.5                   # below this a difference is not worth a word
MIN_ADS = 5                   # fewer launches than this, now and usually, are told one by one
PEAK_DAYS = 42
MIN_PEAK_ADS = 10
MIN_ENDED = 10                # fewer ended ads than this do not make a usual length
PEAK_SHARE = 0.4


def _day(value) -> date | None:
    try:
        return date.fromisoformat(str(value)[:10])
    except ValueError:
        return None


def runs_of(ads: list[dict]) -> list[list]:
    """[id, started, ended or None, active] of every ad, identical ads on one card included."""
    rows = [run for ad in ads for run in
            (ad.get("runs") or [[ad.get("library_id"), ad.get("ad_started") or ad.get("started"), ad.get("ended"),
                                 ad.get("status") == "active"]])]
    return list({str(run[0]): run for run in rows}.values())


def _peak(starts: list[date]) -> dict | None:
    """The six weeks in which most of the ads started, when they hold a large part of them."""
    if len(starts) < MIN_PEAK_ADS:
        return None
    best = max(((sum(first <= d < first + timedelta(days=PEAK_DAYS) for d in starts), first) for first in sorted(set(starts))),
               key=lambda item: (item[0], item[1]))
    inside = [d for d in starts if best[1] <= d < best[1] + timedelta(days=PEAK_DAYS)]
    if len(inside) < max(MIN_PEAK_ADS, PEAK_SHARE * len(starts)) or (max(starts) - min(starts)).days < 2 * PEAK_DAYS:
        return None
    return {"from": min(inside).isoformat(), "to": max(inside).isoformat(), "ads": len(inside), "of": len(starts)}


def _lasted(runs: list[list], as_of: date) -> int | None:
    """Days within which half of the ended ads of the year were over, counted as everywhere in the app: from the first day to the last."""
    ran = [(_day(run[1]), _day(run[2])) for run in runs if not run[3]]
    lengths = [(end - start).days for start, end in ran
               if start and end and start <= end <= as_of and (as_of - start).days < YEAR_DAYS]
    return median_low(lengths) if len(lengths) >= MIN_ENDED else None


def analyze(ads: list[dict], found: dict, as_of: date, active_status: str = "all",
            ended_kept: bool = True, area_known: bool = True) -> dict:
    """What can be said about the pace, in ``state``.

    ``pushing``, ``slowing`` and ``steady`` compare; ``above`` and ``below`` are away from the usual
    pace but no more than it already happened in the year; ``on_air`` has no comparison, for the
    ``reason`` given; then ``stopped``, ``none`` and ``unknown``.

    ``ended_kept``: the library keeps the ended ads of this country. ``area_known``: every ad is
    known to be, or not to be, of the area asked for.
    """
    runs = runs_of(ads)
    starts = [d for d in (_day(run[1]) for run in runs) if d and d <= as_of]
    ends = [d for d in (_day(run[2]) for run in runs) if d and d <= as_of]
    active, floor = found.get("active_ads") or 0, bool(found.get("active_ads_at_least"))
    share = found.get("loaded_share")
    reason = ("country" if not ended_kept else "active_only" if active_status != "all" else "area" if not area_known
              else "partial" if share is None or share < COMPLETE_SHARE else None)
    complete = reason is None
    year = [d for d in starts if (as_of - d).days < YEAR_DAYS]
    answer = {"state": "unknown", "active": active, "at_least": floor, "complete": complete, "reason": reason,
              "loaded_share": share, "as_of": as_of.isoformat(),
              "last_start": max(starts).isoformat() if starts else None, "last_end": max(ends).isoformat() if ends else None,
              "year": len(year) if complete else None,
              # a stopped company launched something too, or nothing; without dates it is not known
              "recent": sum((as_of - d).days < RECENT_DAYS for d in starts) if complete and (starts or not runs) else None,
              "usual": None, "days": None,
              "previous": None, "most": None, "least": None,
              "peak": _peak(year) if complete else None, "lasted": _lasted(runs, as_of) if complete else None}
    if not active:
        if floor:
            return answer
        return {**answer, "state": "stopped" if runs else "none"}
    answer["state"] = "on_air"
    if not complete or not starts:
        return answer
    ages = [(as_of - d).days for d in starts]
    recent = sum(age < RECENT_DAYS for age in ages)
    span = min(max(ages) + 1, YEAR_DAYS)                                 # how far back the comparison goes
    if span < RECENT_DAYS * (MIN_WINDOWS + 1):
        return {**answer, "recent": recent, "reason": "young"}
    until = list(accumulate((ages.count(day) for day in range(span)), initial=0))
    past = [until[day + RECENT_DAYS] - until[day] for day in range(RECENT_DAYS, span - RECENT_DAYS + 1)]
    usual = median_low(past)
    answer.update(recent=recent, usual=usual, days=span, previous=past[0], most=max(past), least=min(past))
    if max(recent, usual) < MIN_ADS:
        return {**answer, "reason": "few"}
    if recent >= RATIO * usual:
        return {**answer, "state": "pushing" if recent > max(past) else "above"}
    if recent * RATIO <= usual:
        return {**answer, "state": "slowing" if recent < min(past) else "below"}
    return {**answer, "state": "steady"}
