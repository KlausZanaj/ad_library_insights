"""Remember each search and tell what changed since the previous one.

The Ad Library shows what runs today, not what started or stopped. Every search is
therefore saved as a small snapshot in the tool's home folder; comparing the last
two snapshots of the same company or keyword gives new ads, ads no longer listed,
and ads whose copy or offer changed. It needs two searches, so the first one only
sets the baseline.
"""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path

from .lab import ritmo, struttura
from .scoring import text_fingerprint
from .storage import _read_json, _write_json, home_dir

KEEP = 30                      # snapshots kept per company or keyword
COMPLETE_SHARE = 0.9           # a list loaded at least this far counts as the whole list
MIN_PICTURE_BYTES = 6_000      # a smaller file is a blank frame or a stand-in, not an ad worth showing
AGE_GROUPS = (("under 7 days", 0, 7), ("7 to 29 days", 7, 30), ("30 to 89 days", 30, 90),
              ("90 days or more", 90, None))
_OFFER = re.compile(r"\d+\s?%|[€$£]\s?\d+(?:[.,]\d+)?|\d+(?:[.,]\d+)?\s?(?:€|\$|£|eur|usd)", re.I)
_FIELDS = (("headline", "headline"), ("cta", "button"), ("landing_domain", "destination"))


def subject(result: dict) -> dict:
    """What a result is about, with a key that is the same at every search."""
    country = result.get("country") or ""
    if result.get("mode") == "company":
        page = result.get("page") or {}
        return {"key": f"company:{country}:{page.get('page_id')}", "mode": "company",
                "label": page.get("name") or result.get("query"), "country": country,
                "page_id": page.get("page_id")}
    query = result.get("query") or ""
    return {"key": f"keyword:{country}:{query.casefold()}", "mode": "keyword", "label": query,
            "country": country, "query": query}


def _lite(ad: dict) -> dict:
    """The few fields of an ad needed to compare it later and to show it in a list."""
    body = ad.get("body") or ""
    reach = ad.get("reach") or {}
    return {
        "library_id": ad["library_id"],
        "ids": sorted({ad["library_id"], *ad.get("variant_ids", []), *ad.get("collation_ids", [])}),
        "ad_url": ad.get("ad_url"),
        "advertiser": ad.get("advertiser"),
        "opening": (body.strip().splitlines() or [ad.get("headline") or ""])[0][:160],
        "body": body,
        "headline": ad.get("headline"),
        "cta": ad.get("cta"),
        "landing_domain": ad.get("landing_domain"),
        "media_type": ad.get("media_type"),
        # dynamic and catalogue ads show a different variation at every load
        "dynamic": bool(ad.get("multiple_versions")),
        "status": ad.get("status"),
        "started": ad.get("started"),
        "ended": ad.get("ended"),
        "days_running": ad.get("days_running"),
        "impression_rank": ad.get("impression_rank"),
        "creatives": ad.get("creatives", 1),
        "reach_total": ad.get("reach_total"),
        "reach_per_day": ad.get("reach_per_day"),
        "reach_cards_read": ad.get("reach_cards_read"),
        "eu_total": reach.get("eu_total"),
        "uk_total": reach.get("uk_total"),
        "score": ad.get("score"),
        "verdict": ad.get("verdict"),
        "thumbnail_path": ad.get("thumbnail_path"),
    }


def _audience_distribution(ads: list[dict]) -> dict | None:
    """Normalized country × age_range × gender reach share across ads carrying breakdown_3d."""
    counts: Counter[tuple[str, str, str]] = Counter()
    ads_count = 0
    for ad in ads:
        cells = (ad.get("reach") or {}).get("breakdown_3d") or []
        if not cells:
            continue
        has_positive = False
        for cell in cells:
            country = cell.get("country") or ""
            age_range = cell.get("age_range") or "?"
            for gender in ("male", "female", "unknown"):
                val = int(cell.get(gender) or 0)
                if val > 0:
                    counts[(country, age_range, gender)] += val
                    has_positive = True
        if has_positive:
            ads_count += 1
    total = sum(counts.values())
    if not total:
        return None
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0][0], item[0][1], item[0][2]))
    return {
        "ads_with_breakdown": ads_count,
        "total_cell_reach": total,
        "cells": [
            {"country": country, "age_range": age_range, "gender": gender,
             "reach": count, "share": round(count / total, 6)}
            for (country, age_range, gender), count in ordered
        ],
    }


def active_only(result: dict) -> dict:
    """The part of a result with active and ended ads that a snapshot compares: the active ads.

    A list that ended ads had to complete is not the whole list of the active ones only when
    fewer active ads were read than the library counts.
    """
    if result.get("active_status") != "all":
        return result
    ads = [ad for ad in result.get("ads", []) if ad.get("status") == "active"]
    found = result.get("signals") or {}
    read = {i for ad in ads for i in ad.get("active_ids") or [ad["library_id"]]}
    known = not found.get("active_ads_at_least")
    share = min(int(100 * len(read) / found["active_ads"] + 1e-9) / 100, 1.0) if known and found.get("active_ads") else None
    return {**result, "ads": ads, "ads_parsed": len(read), "signals": {**found, "loaded_share": share}}


def snapshot_of(result: dict, now: datetime | None = None) -> dict:
    taken = result.get("fetched_at") or (now or datetime.now(timezone.utc)).isoformat(timespec="seconds")
    found = result.get("signals") or {}
    active = found.get("active_ads")
    return {"subject": subject(result), "taken_at": taken,
            "active_ads": active, "active_ads_at_least": bool(found.get("active_ads_at_least")), "ads_loaded": result.get("ads_parsed"),
            # how much of what the library lists was read, every ad counted once
            "loaded_share": found.get("loaded_share"),
            "audience_distribution": _audience_distribution(result.get("ads", [])),
            "ads": [_lite(ad) for ad in result.get("ads", [])]}


def _floor(snapshot: dict) -> bool:
    """Whether the active ads are only a minimum. Searches saved before this was kept: one of the EU may always be."""
    return bool(snapshot.get("active_ads_at_least", snapshot["subject"].get("country") == "EU"))


def _text(ad: dict) -> tuple | None:
    """The advertiser and the words of an ad; None without words, which are never "the same words"."""
    print_ = text_fingerprint(ad.get("body") or "")
    return (ad.get("advertiser"), print_) if print_ else None


def _offers(ad: dict) -> set[str]:
    text = f"{ad.get('body') or ''} {ad.get('headline') or ''}"
    return {re.sub(r"\s+", "", match.lower()) for match in _OFFER.findall(text)}


def _public(ad: dict) -> dict:
    return {key: value for key, value in ad.items() if key not in ("body", "ids")}


def age_group(days: int | None) -> str | None:
    for label, low, high in AGE_GROUPS:
        if days is not None and days >= low and (high is None or days < high):
            return label
    return None


def survival(previous: dict, current: dict) -> dict:
    """Of the ads listed at the previous search, how many are still listed, by age then.

    Survival only means something between ads of the same age: a three-day-old ad and a
    three-month-old one do not face the same odds. It is measured between two searches of
    one company whose lists were read in full; a keyword search loads a sample of the most
    shown ads, where an ad can leave the sample without having stopped.
    """
    if current["subject"]["mode"] != "company":
        return {"measurable": False, "reason": "sample"}
    shares = [previous.get("loaded_share"), current.get("loaded_share")]
    if any(share is None or share < COMPLETE_SHARE for share in shares):
        return {"measurable": False, "reason": "partial_list"}
    after = {i for ad in current["ads"] for i in ad["ids"]}
    groups = []
    for label, _, _ in AGE_GROUPS:
        then = [ad for ad in previous["ads"] if age_group(ad.get("days_running")) == label]
        alive = sum(any(i in after for i in ad["ids"]) for ad in then)
        groups.append({"age": label, "listed_before": len(then), "still_listed": alive,
                       "stopped": len(then) - alive})
    return {"measurable": True, "groups": groups}


def compare(previous: dict, current: dict) -> dict:
    """New, stopped and changed ads between two snapshots of the same subject.

    Ads are matched by library id, counting the ids of ads merged for sharing one
    text, so a group is "stopped" only when none of its ads is listed any more.
    "Changed" means the same ad now shows different copy, headline, button,
    destination, or different prices and percentages (its offer). Dynamic ads are
    left out of it: they rotate their variations by design.
    """
    before = {i: ad for ad in previous["ads"] for i in ad["ids"]}
    after = {i: ad for ad in current["ads"] for i in ad["ids"]}
    known_texts, texts_now = ({_text(ad) for ad in side["ads"]} - {None} for side in (previous, current))

    new, changed = [], []
    for ad in current["ads"]:
        old = next((before[i] for i in ad["ids"] if i in before), None)
        if old is None:
            new.append({**_public(ad), "new_text": _text(ad) not in known_texts})
            continue
        if old.get("dynamic") or ad.get("dynamic"):
            continue                      # a rotating variation is not an edit
        fields = []
        if text_fingerprint(old.get("body") or "") != text_fingerprint(ad.get("body") or ""):
            fields.append("text")
        fields += [name for key, name in _FIELDS if (old.get(key) or "") != (ad.get(key) or "")]
        if _offers(old) != _offers(ad):
            fields.append("offer")
        if fields:
            changed.append({**_public(ad), "fields": fields,
                            "before": {"opening": old.get("opening"), "headline": old.get("headline"),
                                       "cta": old.get("cta"), "landing_domain": old.get("landing_domain")}})
    # the same words launched again under another ad: the ad is over, what it says is not
    stopped = [{**_public(ad), "text_goes_on": _text(ad) in texts_now} for ad in previous["ads"] if not any(i in after for i in ad["ids"])]
    new.sort(key=lambda ad: ad.get("started") or "", reverse=True)      # latest launches first

    then = datetime.fromisoformat(previous["taken_at"])
    now = datetime.fromisoformat(current["taken_at"])
    return {
        "available": True,
        "subject": current["subject"],
        "previous": {**{k: previous.get(k) for k in ("taken_at", "active_ads", "ads_loaded")}, "at_least": _floor(previous)},
        "current": {**{k: current.get(k) for k in ("taken_at", "active_ads", "ads_loaded")}, "at_least": _floor(current)},
        "days_between": round((now - then).total_seconds() / 86400, 1),
        # a keyword search loads the most shown ads, not all of them
        "sample": current["subject"]["mode"] == "keyword",
        "counts": {"new": len(new), "new_texts": sum(ad["new_text"] for ad in new),
                   "stopped": len(stopped), "changed": len(changed)},
        "new": new, "stopped": stopped, "changed": changed,
        "survival": survival(previous, current),
    }


class History:
    """Snapshots on disk, one folder per company or keyword."""

    def __init__(self, directory: Path | None = None):
        self.directory = Path(directory) if directory else home_dir() / "snapshots"

    def _folder(self, key: str) -> Path:
        return self.directory / hashlib.sha1(key.encode("utf-8")).hexdigest()[:16]

    def snapshots(self, key: str) -> list[dict]:
        """Saved snapshots of one subject, oldest first."""
        folder = self._folder(key)
        found = [_read_json(path) for path in sorted(folder.glob("*.json"))] if folder.is_dir() else []
        return sorted((s for s in found if s and s.get("ads") is not None), key=lambda s: s["taken_at"])

    def record(self, result: dict) -> dict:
        """Save a snapshot of a search that returned ads and report what changed.

        A result served again from the cache carries the same timestamp and is not
        saved twice. Returns the output of ``changes`` for this subject.
        """
        if not result.get("ads"):
            return {"available": False, "reason": "no_ads"}
        snap = snapshot_of(result)
        key = snap["subject"]["key"]
        folder = self._folder(key)
        path = folder / (re.sub(r"[^0-9A-Za-z]", "", snap["taken_at"]) + ".json")
        if not path.exists():
            _write_json(path, snap)
            for old in sorted(folder.glob("*.json"))[:-KEEP]:
                old.unlink(missing_ok=True)
        return self.changes(key)

    def changes(self, key: str) -> dict:
        """What changed between the last two snapshots of a subject."""
        saved = self.snapshots(key)
        if len(saved) < 2:
            return {"available": False, "reason": "first_search" if saved else "never_searched",
                    "subject": saved[0]["subject"] if saved else None, "snapshots": len(saved)}
        return {**compare(saved[-2], saved[-1]), "snapshots": len(saved),
                "ritmo": ritmo.analyze_snapshots(saved),
                "audience_drift": struttura.audience_js_drift(saved)}

    def ritmo(self, key: str, *, durata_report: dict | None = None, as_of: date | None = None) -> dict:
        """Launch pace, format drift (CUSUM), and Little's Law from saved snapshots of a subject."""
        return ritmo.analyze_snapshots(self.snapshots(key), durata_report=durata_report, as_of=as_of)

    def subjects(self) -> list[dict]:
        """Every company or keyword searched so far, latest search first."""
        rows = []
        for folder in (self.directory.iterdir() if self.directory.is_dir() else []):
            files = sorted(folder.glob("*.json")) if folder.is_dir() else []
            last = _read_json(files[-1]) if files else None
            if not last:
                continue
            rows.append({**last["subject"], "snapshots": len(files), "last_taken_at": last["taken_at"],
                         "active_ads": last.get("active_ads"), "active_ads_at_least": _floor(last)})
        return sorted(rows, key=lambda row: row["last_taken_at"], reverse=True)


def longest_running(snapshots: list[dict], limit: int = 96, enough: int = 48) -> list[dict]:
    """Saved ads with a picture on disk, longest running first and no picture twice.

    The same picture under two advertisers is a stand-in for a missing one, so it is left out altogether.
    Each advertiser gives one ad; more only when that would leave fewer than ``enough``.
    """
    pictures: dict[str, list[dict]] = {}
    for snapshot in snapshots:
        for ad in snapshot["ads"]:
            path = Path(ad.get("thumbnail_path") or "")
            if ad.get("days_running") and ad.get("advertiser") and path.is_file() and path.stat().st_size >= MIN_PICTURE_BYTES:
                pictures.setdefault(hashlib.sha256(path.read_bytes()).hexdigest(), []).append(
                    {"file": path.name, "name": ad["advertiser"], "days": ad["days_running"],
                     "active": ad.get("status") == "active", "taken_at": snapshot["taken_at"]})
    rows = [max(same, key=lambda row: row["days"]) for same in pictures.values()
            if len({row["name"] for row in same}) == 1]
    rows.sort(key=lambda row: (-row["days"], row["file"]))
    turn, seen = [], Counter()
    for row in rows:
        seen[row["name"]] += 1
        turn.append(seen[row["name"]])
    for most in range(1, max(turn, default=0) + 1):
        kept = [row for row, nth in zip(rows, turn) if nth <= most]
        if len(kept) >= enough:
            return kept[:limit]
    return rows[:limit]


def summary(changes: dict) -> dict:
    """The short form attached to a search result."""
    if not changes.get("available"):
        return {"available": False, "reason": changes.get("reason"), "key": (changes.get("subject") or {}).get("key")}
    return {"available": True, "key": changes["subject"]["key"],
            "previous_taken_at": changes["previous"]["taken_at"],
            "days_between": changes["days_between"], "counts": changes["counts"],
            "survival": changes.get("survival") or {"measurable": False, "reason": "first_search"}}
