"""Read ads from the structured data the Ad Library page itself receives.

The page gets its results as JSON twice over: the first batch sits in a script tag
of the HTML, the following ones arrive as responses while the list scrolls. Both
carry the same "search_results_connection" object, which is far steadier than the
text on screen and adds what the cards only show as icons: platforms, media
addresses, the advertiser's page id.

Each edge of the connection is one card. When several ads share creative and text
the edge lists them all; the first one carries the group counter and stands for the
card, exactly as the page shows it.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone
from urllib.parse import urlparse

AD_URL = "https://www.facebook.com/ads/library/?id={}"
CONNECTION_KEY = "search_results_connection"

# how the library names a creative -> the media types used everywhere else
_FORMATS = {"video": "video", "image": "image", "carousel": "carousel", "multi_images": "carousel",
            "multi_videos": "video", "multi_medias": "carousel", "text": "text", "event": "image"}


def find_key(obj, key: str):
    """First value stored under ``key`` anywhere inside nested dicts and lists."""
    stack = [obj]
    while stack:
        current = stack.pop()
        if isinstance(current, dict):
            if key in current:
                return current[key]
            stack.extend(current.values())
        elif isinstance(current, list):
            stack.extend(current)
    return None


def load_payload(text: str):
    """Parse a response body; streamed bodies hold one JSON document per line."""
    try:
        return json.loads(text)
    except (TypeError, ValueError):
        pass
    for line in (text or "").splitlines():
        try:
            return json.loads(line)
        except ValueError:
            continue
    return None


def connection_from_text(text: str) -> dict | None:
    """The results connection inside a script tag or a response body, if any."""
    if not text or CONNECTION_KEY not in text:
        return None
    found = find_key(load_payload(text), CONNECTION_KEY)
    return found if isinstance(found, dict) else None


def _iso_day(stamp) -> str | None:
    if not stamp:
        return None
    return datetime.fromtimestamp(int(stamp), timezone.utc).date().isoformat()


def _domain(url: str | None) -> str | None:
    host = urlparse(url or "").netloc.lower()
    return host[4:] if host.startswith("www.") else host or None


def _is_template(value) -> bool:
    return isinstance(value, str) and "{{" in value


def _pick(snapshot: dict, cards: list[dict], key: str):
    """A snapshot field, or the first variation's when the snapshot holds a placeholder."""
    value = snapshot.get(key)
    if isinstance(value, dict):          # body arrives as {"text": ...}
        value = value.get("text")
    if value and not _is_template(value):
        return value
    for card in cards:
        candidate = card.get(key)
        if candidate and not _is_template(candidate):
            return candidate
    return None


def _media(snapshot: dict, cards: list[dict]) -> tuple[str, str | None, str | None]:
    """(media type, thumbnail address, video address) for a creative."""
    videos = snapshot.get("videos") or [c for c in cards if c.get("video_sd_url") or c.get("video_hd_url")]
    images = snapshot.get("images") or [c for c in cards if c.get("resized_image_url") or c.get("original_image_url")]
    thumbnail = video_url = None
    if videos:
        first = videos[0]
        thumbnail = first.get("video_preview_image_url")
        video_url = first.get("video_sd_url") or first.get("video_hd_url")
    if not thumbnail and images:
        thumbnail = images[0].get("resized_image_url") or images[0].get("original_image_url")

    raw = (snapshot.get("display_format") or "").lower()
    if raw in _FORMATS:
        kind = _FORMATS[raw]
    elif videos:                           # dynamic and catalogue creatives: judge by content
        kind = "video"
    elif len(cards) > 1 and raw != "dco":
        kind = "carousel"
    else:
        kind = "image" if images else "text"
    return kind, thumbnail, video_url


def ad_from_record(record: dict, members: list[dict] | None = None, rank: int | None = None) -> dict | None:
    """One ad in the same shape the card parser produces, plus the structured extras."""
    library_id = str(record.get("ad_archive_id") or "")
    if not library_id:
        return None
    snapshot = record.get("snapshot") or {}
    cards = snapshot.get("cards") or []
    kind, thumbnail, video_url = _media(snapshot, cards)
    raw_format = (snapshot.get("display_format") or "").lower()
    landing_url = _pick(snapshot, cards, "link_url")
    group = [record, *(members or [])]
    flags = [r.get("is_active") for r in group if r.get("is_active") is not None]
    active = any(flags) if flags else None               # a card is on air while one of its identical ads is
    return {
        "library_id": library_id,
        "ad_url": AD_URL.format(library_id),
        "status": None if active is None else "active" if active else "inactive",
        "started": _iso_day(record.get("start_date")),
        "ended": None if active else max(filter(None, (_iso_day(r.get("end_date")) for r in group)), default=None),
        "copies": int(record.get("collation_count") or 1),
        "multiple_versions": raw_format in ("dco", "dpa"),
        "advertiser": snapshot.get("page_name") or record.get("page_name"),
        "advertiser_url": snapshot.get("page_profile_uri"),
        "body": _pick(snapshot, cards, "body") or "",
        "headline": _pick(snapshot, cards, "title"),
        "description": _pick(snapshot, cards, "link_description"),
        "cta": _pick(snapshot, cards, "cta_text"),
        "landing_url": landing_url,
        "landing_domain": _domain(landing_url) or (snapshot.get("caption") or "").lower() or None,
        "media_type": kind,
        "image_url": thumbnail,
        # structured extras
        "format": raw_format or None,
        "video_url": video_url,
        "logo_url": snapshot.get("page_profile_picture_url"),
        "page_id": str(record.get("page_id") or snapshot.get("page_id") or "") or None,
        "page_likes": snapshot.get("page_like_count"),
        "page_categories": snapshot.get("page_categories") or [],
        "platforms": [p.lower() for p in record.get("publisher_platform") or []],
        "collation_ids": [str(m.get("ad_archive_id")) for m in (members or [])
                          if m.get("ad_archive_id")],
        "impression_rank": rank,
        # the first and last day of every ad of the card: [id, started, ended or None, active]
        "runs": [[str(r.get("ad_archive_id")), _iso_day(r.get("start_date")),
                  None if r.get("is_active") else _iso_day(r.get("end_date")), bool(r.get("is_active"))]
                 for r in group if r.get("ad_archive_id")],
        # the ads of the card delivered in the European Union, as the library marks them for its transparency
        # section; None when the page did not say. The mark is not there for the United Kingdom (``mark_uk``)
        "area_ids": [str(r.get("ad_archive_id")) for r in group if r.get("is_aaa_eligible")]
                    if any("is_aaa_eligible" in r for r in group) else None,
    }


def ads_from_edges(edges: list[dict]) -> list[dict]:
    """Ads for every card, in page order, without the repeats that scrolling can produce.

    The page lists results by total impressions, highest first, so the position of a
    card is kept as ``impression_rank``.
    """
    ads, seen = [], set()
    for edge in edges or []:
        group = (edge.get("node") or {}).get("collated_results") or []
        if not group:
            continue
        head = next((r for r in group if r.get("collation_count")), group[0])
        ad = ad_from_record(head, [r for r in group if r is not head], rank=len(ads) + 1)
        if ad and ad["library_id"] not in seen:
            seen.update([ad["library_id"], *ad["collation_ids"]])
            ads.append(ad)
    return ads


def listed_ids(ads: list[dict]) -> set[str]:
    """Every library id the ads stand for: their own and those of the identical ads on the same card.

    The library's total counts ids, so this is what says how much of a list was read. The
    ``copies`` counter does not: the same group can be served on more than one card.
    """
    return {str(i) for ad in ads for i in (ad.get("library_id"), *(ad.get("collation_ids") or [])) if i}


def active_ids(ads: list[dict]) -> set[str]:
    """The ids on air today, identical ads on one card included."""
    return {str(i) for ad in ads
            for i in ([run[0] for run in ad["runs"] if run[3]] if ad.get("runs")
                      else listed_ids([ad]) if ad.get("status") == "active" else [])}


def outside_eu(ads: list[dict]) -> set[str]:
    """The ids the library does not mark as delivered in the European Union."""
    return {i for ad in ads if ad.get("area_ids") is not None for i in listed_ids([ad]) - set(ad["area_ids"])}


def mark_uk(ads: list[dict], uk: list[dict]) -> list[dict]:
    """The same ads, with those of the United Kingdom's own list ``uk`` counted in the area too."""
    there = listed_ids(uk)
    marked = [ad if ad.get("area_ids") is None else
              {**ad, "area_ids": sorted({*ad["area_ids"], *(listed_ids([ad]) & there)})} for ad in ads]
    return join_lists([{**ad, "area_ids": sorted(listed_ids([ad]))} for ad in uk], marked)


def in_area(ads: list[dict]) -> tuple[list[dict], set[str]]:
    """The ads delivered in the European Union or the United Kingdom, and the ids of the others.

    The library has no filter for that area, so a search there lists the ads of every
    country; each ad says whether it was delivered in the area. An ad that does not say is kept.
    """
    kept, outside = [], set()
    for ad in ads:
        ids = ad.get("area_ids")
        if ids is None:
            kept.append(ad)
            continue
        outside |= listed_ids([ad]) - set(ids)
        if not ids:
            continue
        own = ad["library_id"] if ad["library_id"] in ids else ids[0]
        runs = [run for run in ad.get("runs") or [] if run[0] in ids]
        active = any(run[3] for run in runs) if runs else ad.get("status") == "active"
        kept.append({**ad, "library_id": own, "ad_url": AD_URL.format(own), "runs": runs,
                     "collation_ids": [i for i in ids if i != own], "copies": min(ad.get("copies") or 1, len(ids)),
                     "status": "active" if active else "inactive",
                     "started": next((run[1] for run in runs if run[0] == own), ad.get("started")),
                     "ended": None if active else max((run[2] for run in runs if run[2]), default=ad.get("ended"))})
    return kept, outside


def share_read(ads: list[dict], total: int | None) -> float | None:
    """How much of the ``total`` ads listed the ads read stand for, rounded down."""
    return min(int(100 * len(listed_ids(ads)) / total + 1e-9) / 100, 1.0) if total else None


def join_lists(active: list[dict], everything: list[dict]) -> list[dict]:
    """The list of the active ads and the list of active and ended ones, as one, no ad twice.

    The order is the one of the longer list. An ad that list did not get to is less shown
    than those it did, so it comes after them. What is on air is what the list of the active
    ads says: a card of identical ads can come with some of them missing, or read as ended.
    """
    running = {i: ad for ad in active if ad.get("status") == "active" for i in listed_ids([ad])}
    on_air = {str(run[0]): run for ad in active for run in ad.get("runs") or [] if run[3]}
    known = listed_ids(everything)
    joined, seen = [], set()
    for ad in everything:
        ids = listed_ids([ad])
        same = [running[i] for i in sorted(ids) if i in running]
        if same:
            missing = sorted({i for card in same for i in listed_ids([card])} - known - seen)
            ids |= set(missing)
            ad = {**ad, "status": "active", "ended": None,
                  "collation_ids": [*(ad.get("collation_ids") or []), *missing]}
            if ad.get("runs"):
                ad["runs"] = [on_air.get(str(run[0]), run) for run in ad["runs"]] + [on_air[i] for i in missing if i in on_air]
            if ad.get("area_ids") is not None:
                ad["area_ids"] = sorted({*ad["area_ids"], *(i for card in same for i in card.get("area_ids") or [] if i in ids)})
        seen |= ids
        joined.append(ad)
    last = max((ad.get("impression_rank") or 0 for ad in joined), default=0)
    for ad in active:
        if not listed_ids([ad]) & seen:
            last += 1
            joined.append({**ad, "impression_rank": last})
    return joined


def pages_from_typeahead(payload) -> list[dict]:
    """Advertiser pages the library's own search box suggests for a name."""
    results = find_key(payload, "page_results") or []
    pages = []
    for row in results:
        page_id = str(row.get("page_id") or row.get("id") or "")
        if not page_id:
            continue
        pages.append({
            "page_id": page_id,
            "name": row.get("name"),
            "category": row.get("category"),
            "followers": row.get("likes"),
            "page_alias": row.get("page_alias") or None,
            "instagram": row.get("ig_username") or None,
            "instagram_followers": row.get("ig_followers"),
            "verified": row.get("verification") in ("BLUE_VERIFIED", "VERIFIED"),
            "logo_url": row.get("image_uri"),
        })
    return pages
