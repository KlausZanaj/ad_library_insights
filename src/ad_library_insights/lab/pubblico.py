"""Pubblico scelto e raggiunto: the audience an advertiser set against the people reached.

Two facts come from the detail view of each ad: the age, gender and places the advertiser
chose, and how many people of each age and gender the ad reached. Ads of one page that
share the same chosen audience and started within ``WINDOW_DAYS`` of each other are put
side by side, so a difference in who was reached is not a difference in settings or season.

What is not measured is not claimed: the data does not say why two ads reach different
people, and shares are of people whose age and gender Meta publishes.
"""
from __future__ import annotations

import math
from datetime import date
from functools import lru_cache

BANDS = ("18-24", "25-34", "35-44", "45-54", "55-64", "65+")
AGES = (18, 25, 35, 45, 55, 65)              # "from this age up", one for each band
WINDOW_DAYS = 30
MIN_PEOPLE = 1000                            # below this no share is shown
TOP_AGE = 65                                 # the highest age limit offered; it means 65 and over

# Points within which nine pairs in ten of ads with the same text stay (45 pairs, 22 pages,
# same chosen audience, started within 30 days). A wider gap is worth pointing out. They hold for
# two ads: the more ads are compared, the wider the usual gap between the two farthest (``widen``).
GENDER_POINTS = 12
AGE_POINTS = {25: 10, 35: 19, 45: 17, 55: 10, 65: 6}
DEFAULT_AGE = 45

RESPECTED_BELOW = 1.0                        # share of the other gender, in percent
BEYOND_FROM = 20.0                           # from here the chosen gender did not hold back delivery


def _day(raw) -> date | None:
    try:
        return date.fromisoformat(str(raw)[:10])
    except ValueError:
        return None


def _people(reach: dict, country: str | None) -> dict | None:
    """People by band and gender: ``country`` when its cells are published, else every region read."""
    cells = reach.get("breakdown_3d") or []
    local = [c for c in cells if country and c.get("country") == country]
    if local:
        male, female, everyone = [0] * len(BANDS), [0] * len(BANDS), [0] * len(BANDS)
        for cell in local:
            if cell.get("age_range") in BANDS:
                place = BANDS.index(cell["age_range"])
                male[place] += cell.get("male") or 0
                female[place] += cell.get("female") or 0
                everyone[place] += (cell.get("male") or 0) + (cell.get("female") or 0) + (cell.get("unknown") or 0)
        return {"scope": "country", "male": sum(male), "female": sum(female),
                "bands": everyone, "male_bands": male, "female_bands": female}
    by_age = {row.get("age_range"): row.get("reach") or 0 for row in reach.get("by_age") or []}
    by_gender = reach.get("by_gender") or {}
    if not by_age or not by_gender:
        return None
    return {"scope": "published", "male": by_gender.get("male") or 0, "female": by_gender.get("female") or 0,
            "bands": [by_age.get(band, 0) for band in BANDS], "male_bands": None, "female_bands": None}


def everyone(ads: list[dict]) -> dict:
    """People reached by all the ads opened, by age, gender and country: also the ads merged under another one."""
    women, men, countries, opened = [0] * len(BANDS), [0] * len(BANDS), {}, 0
    for ad in ads:
        for reach in [ad.get("reach"), *(card.get("reach") for card in (ad.get("card_details") or {}).values())]:
            cells = (reach or {}).get("breakdown_3d") or []
            opened += bool(cells)
            for cell in cells:
                female, male = cell.get("female") or 0, cell.get("male") or 0
                code = cell.get("country") or ""
                countries[code] = countries.get(code, 0) + female + male + (cell.get("unknown") or 0)
                if cell.get("age_range") in BANDS:
                    women[BANDS.index(cell["age_range"])] += female
                    men[BANDS.index(cell["age_range"])] += male
    return {"ads": opened, "women": women, "men": men,
            "countries": sorted(([k, v] for k, v in countries.items() if k and v), key=lambda row: -row[1])}


def _read(ads: list[dict], country: str | None) -> list[dict]:
    """Every opened ad that has both a chosen audience and people reached."""
    rows = []
    for ad in ads:
        starts = {m.get("library_id"): m.get("started") for m in ad.get("members") or []}
        found = [(ad.get("library_id"), ad.get("audience"), ad.get("reach"), ad.get("ad_started") or ad.get("started"))]
        for card_id, card in (ad.get("card_details") or {}).items():
            found.append((card_id, card.get("audience"), card.get("reach"), starts.get(card_id)))
        for library_id, audience, reach, started in found:
            if not audience or audience.get("age_min") is None or audience.get("age_max") is None:
                continue
            if not reach or not reach.get("available"):
                continue
            total = _people(reach, None)
            if total is None:
                continue
            rows.append({"library_id": library_id, "concept_id": ad.get("library_id"),
                         "page_id": str(ad.get("page_id") or ""), "page": ad.get("advertiser"),
                         "audience": audience, "started": _day(started), "total": total,
                         "local": _people(reach, country) if country else None,
                         "countries": reach.get("countries_reached") or 1})
    return rows


def _setting(audience: dict) -> tuple:
    def names(key):
        return tuple(sorted(str(place.get("name")) for place in audience.get(key) or []))
    return (audience.get("gender") or "All", audience["age_min"], audience["age_max"],
            names("locations_included"), names("locations_excluded"))


def _windows(rows: list[dict]) -> list[list[dict]]:
    """Split ads of one setting so that none started more than ``WINDOW_DAYS`` after the first."""
    dated = sorted((row for row in rows if row["started"]), key=lambda row: (row["started"], row["library_id"]))
    groups: list[list[dict]] = []
    for row in dated:
        if groups and (row["started"] - groups[-1][0]["started"]).days <= WINDOW_DAYS:
            groups[-1].append(row)
        else:
            groups.append([row])
    return groups + [[row] for row in rows if not row["started"]]


def from_age(bands: list[int], age: int, base: int | None = None) -> float:
    """Percent of the people reached who are at least ``age``."""
    base = sum(bands) if base is None else base
    return 100 * sum(bands[AGES.index(age):]) / base if base else 0.0


def _normal(z: float) -> float:
    return 0.5 * (1 + math.erf(z / math.sqrt(2)))


@lru_cache(maxsize=None)
def _usual_range(ads: int) -> float:
    """Standard deviations within which the range of ``ads`` normal values stays nine times in ten."""
    def within(width: float) -> float:                         # the studentised range with a known deviation
        step, total = 0.05, 0.0
        for i in range(-160, 161):
            z = i * step
            total += math.exp(-z * z / 2) * (_normal(z + width) - _normal(z)) ** (ads - 1)
        return ads * total * step / math.sqrt(2 * math.pi)
    low, high = 0.0, 12.0
    for _ in range(30):
        middle = (low + high) / 2
        low, high = (middle, high) if within(middle) < 0.9 else (low, middle)
    return high


def widen(points: int, ads: int) -> int:
    """The usual gap between the farthest two of ``ads`` ads, from the usual gap ``points`` between two.

    Among ten ads the two extremes are far apart by chance alone: measured against the limit for a
    pair, eight groups in ten without any real difference would be pointed out.
    """
    return points if ads <= 2 else round(points * _usual_range(ads) / _usual_range(2))


def _spread(values: list[float], pair: int) -> dict:
    low, high, points = min(values), max(values), widen(pair, len(values))
    return {"low": round(low, 3), "high": round(high, 3), "points": points,
            "notable": len(values) > 1 and high - low > points}


def _group(rows: list[dict]) -> dict:
    # one basis for the whole comparison: the searched country only if every ad has it
    local = all(row["local"] and row["local"]["scope"] == "country" for row in rows)
    ads, few = [], 0
    for row in rows:
        people = row["local"] if local else row["total"]
        if people["male"] + people["female"] < MIN_PEOPLE or not sum(people["bands"]):
            few += 1
            continue
        ads.append({"library_id": row["library_id"], "concept_id": row["concept_id"],
                    "started": row["started"].isoformat() if row["started"] else None,
                    **{key: people[key] for key in ("male", "female", "bands", "male_bands", "female_bands")}})
    first = rows[0]
    gender, age_min, age_max, _, excluded = _setting(first["audience"])
    out = {"page_id": first["page_id"], "page": first["page"], "gender": gender, "age_min": age_min,
           "age_max": age_max, "places": [{"name": place.get("name"), "type": place.get("type")}
                                               for place in first["audience"].get("locations_included") or []], "excluded": len(excluded),
           "scope": "country" if local or all(row["countries"] == 1 for row in rows) else "published",
           "ads": ads, "too_few_people": few, "state": "too_few"}
    if not ads:
        return out
    men = [100 * ad["male"] / (ad["male"] + ad["female"]) for ad in ads]
    out["men"] = _spread(men, GENDER_POINTS)
    out["ages"] = {str(age): _spread([from_age(ad["bands"], age) for ad in ads], points)
                   for age, points in AGE_POINTS.items()}
    notable = [age for age in AGE_POINTS if out["ages"][str(age)]["notable"]]
    out["age"] = DEFAULT_AGE if DEFAULT_AGE in notable or not notable else max(
        notable, key=lambda age: (out["ages"][str(age)]["high"] - out["ages"][str(age)]["low"]) / AGE_POINTS[age])
    if gender in ("Men", "Women"):
        other = max(men) if gender == "Women" else 100 - min(men)
        out["state"] = "respected" if other < RESPECTED_BELOW else "beyond" if other >= BEYOND_FROM else "mostly"
        # an open upper age is where the chosen gender was seen to work as a suggestion
        out["suggestion"] = out["state"] == "beyond" and age_max >= TOP_AGE
        out["view"] = "gender"
    else:
        out["state"] = "differs" if notable or out["men"]["notable"] else "alike" if len(ads) > 1 else "single"
        out["view"] = "gender" if out["men"]["notable"] and not notable else "age"
    return out


_ORDER = {"beyond": 0, "differs": 1, "mostly": 2, "alike": 3, "respected": 4, "single": 5, "too_few": 6}


def analyze(ads: list[dict], country: str | None = None) -> dict:
    """Chosen against reached audience for every page and setting among the ads opened."""
    country = (country or "").upper()
    rows = _read(ads or [], None if country in ("", "ALL", "EU") else country)
    if not rows:
        opened = any(ad.get("audience") or ad.get("reach") for ad in ads or [])
        return {"available": False, "reason": "no_reach" if opened else "not_read", "groups": []}
    settings: dict[tuple, list[dict]] = {}
    for row in rows:
        settings.setdefault((row["page_id"] or row["page"], _setting(row["audience"])), []).append(row)
    groups = [_group(window) for same in settings.values() for window in _windows(same)]
    groups.sort(key=lambda g: (_ORDER[g["state"]], -len(g["ads"]), -sum(a["male"] + a["female"] for a in g["ads"])))
    return {"available": any(g["ads"] for g in groups), "reason": None if any(g["ads"] for g in groups) else "too_few",
            "ads_read": len(rows), "window_days": WINDOW_DAYS, "min_people": MIN_PEOPLE, "groups": groups}


def format_summary(report: dict | None, limit: int = 8) -> list[str]:
    """Plain lines for the data pack read by the assistant."""
    if not report or not report.get("available"):
        return ["- Not available: no opened ad has both a chosen audience and enough people reached."]
    lines = []
    for g in [g for g in report["groups"] if g["ads"]][:limit]:
        top = "65+" if g["age_max"] >= TOP_AGE else g["age_max"]
        men, age = g["men"], g["ages"][str(g["age"])]
        lines.append(f"- {g['page']}: chosen {g['gender']}, {g['age_min']}-{top}, {len(g['places'])} place(s); "
                     f"{len(g['ads'])} ad(s) compared (id {', '.join(str(ad['library_id']) for ad in g['ads'][:6])}); men reached {men['low']:.1f}%-{men['high']:.1f}%; "
                     f"aged {g['age']} and over {age['low']:.1f}%-{age['high']:.1f}%; {g['state']}.")
    lines.append("- Differences are facts about delivery. The data does not say what caused them.")
    return lines
