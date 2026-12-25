"""What one advertiser does differently from the others: counted by code, never guessed.

Level 1 says what a company runs. A fact such as "it offers discounts" is of little use when
everyone does. Here the texts of one company are set against those of up to four others and a
difference is reported only when it is solid:

* one vote per family of texts, not per text: ten rewrites of one script are one choice;
* Fisher's exact test on the families, corrected (Holm) for the number of traits checked;
* a gap of at least fifteen points between the shares of texts;
* at least fifteen points, in the same direction, against every single competitor, each with
  a Fisher test of its own at five percent.

When the group as a whole is different but one competitor does about the same, the row is kept
apart as "some": it names the competitors the company differs from and the ones it resembles.

What nobody writes and what everybody does are reported too. Nothing here says that a trait
sells: Meta publishes no sales. The advice attached to a row is "try", "keep" or "not alone",
with the study behind it when there is one.

The promises of the texts cannot be read by rules. An assistant classifies them blind: the
sheet holds the texts of all companies shuffled, under neutral codes and with the names masked,
and a few texts appear twice to measure how consistent the reading is. The counting stays here.
"""
from __future__ import annotations

import json
import math
import random
import re
import unicodedata
from datetime import date, timedelta
from functools import lru_cache
from importlib import resources

from .. import copy_analysis
from ..signals import detect_language
from .struttura import NCD_THRESHOLD, _deflate_len, _ncd, _normalize_copy

MAX_RIVALS = 4
MIN_TEXTS = 10                 # texts a company needs to be compared
MIN_GAP = 0.15
ALPHA = 0.05
COMMON_SHARE = 0.6             # a trait at least this frequent in every company is a habit of the group
FREE_SHARE = 0.05              # a trait at most this frequent in every company is open ground
FREE_TEXTS = 40                # texts needed, all together, to say that nobody does it
MAX_TEXTS = 200                # per company, most shown first
SHORT_WORDS = 20
RECENT_DAYS = 365              # an ad off air for longer says little about what a company does
UNREAD_LANGUAGES = 0.2         # above this share of texts in other languages the words are not counted
LABEL_TEXTS = 40               # texts per company on the blind sheet
LABEL_CHARS = 420
LABEL_REPEATS = 8              # texts that appear twice, to measure consistency
MIN_CONSISTENCY = 0.75
MIN_READ = 0.75                # share of the texts of each company that must have an answer

WORD_TRAITS = ("price", "offer", "deadline", "reviews", "guarantee", "question", "short")
FORM_TRAITS = ("video", "carousel", "button_buy", "button_contact")
OPEN_TRAITS = ("price", "offer", "deadline", "reviews", "guarantee")     # worth saying when nobody writes them
PROMISES = ("save_money", "save_time", "visible_result", "feel_good", "status", "safety", "people",
            "belonging", "range", "novelty", "ease", "none")

# the study that speaks about a trait, when there is one
STUDY = {"offer": "offer_alone", "deadline": None, "short": "simple_text", "video": "product_moment"}     # about how, never about whether


@lru_cache(maxsize=1)
def studies() -> dict:
    return _words("studi")


def suggestions() -> dict:
    """One concrete way to test each trait and each promise."""
    return _words("prove")


def _words(name: str) -> dict:
    raw = json.loads(resources.files("ad_library_insights").joinpath(f"data/{name}.json").read_text("utf-8"))
    return {key: value for key, value in raw.items() if not key.startswith("_")}


@lru_cache(maxsize=1)
def _everyday() -> frozenset[str]:
    """Words of the language that are also found in the names of companies."""
    raw = json.loads(resources.files("ad_library_insights").joinpath("data/tratti.json").read_text("utf-8"))
    return frozenset(raw["everyday"])


@lru_cache(maxsize=1)
def _patterns() -> tuple[dict[str, re.Pattern], frozenset[str]]:
    raw = json.loads(resources.files("ad_library_insights").joinpath("data/tratti.json").read_text("utf-8"))
    made = {name: re.compile(r"(?<!\w)(?:" + "|".join(rules) + r")(?!\w)", re.I)
            for name, rules in raw.items() if isinstance(rules, list) and name not in ("languages", "everyday")}
    return made, frozenset(raw["languages"])


# --- companies and their texts ------------------------------------------------------------

def company(source: dict) -> dict:
    """Name and distinct texts of a company, from a search result or a saved snapshot."""
    subject = source.get("subject") or {}
    page = source.get("page") or {}
    found = source.get("signals") or {}
    texts, seen = [], set()
    everything = source.get("ads") or []
    ads, older = _recent(everything, source.get("taken_at") or source.get("fetched_at"))
    for ad in ads:
        body = (ad.get("body") or "").strip()
        key = _normalize_copy(body)
        if len(key) < 15 or "{{" in key or key in seen:      # empty, or a catalogue placeholder
            continue
        seen.add(key)
        texts.append({"id": str(ad.get("library_id") or ""), "body": body, "headline": ad.get("headline") or "",
                      "cta": ad.get("cta") or "", "media_type": ad.get("media_type") or ""})
    share, total = source.get("loaded_share"), source.get("listed")
    if share is None and found.get("listed_ads"):
        share, total = found.get("loaded_share"), found["listed_ads"]
    return {"name": page.get("name") or subject.get("label") or source.get("query") or "?",
            "page_id": str(page.get("page_id") or subject.get("page_id") or ""),
            "country": source.get("country") or subject.get("country"),
            "taken_at": source.get("taken_at") or source.get("fetched_at"),
            "loaded_share": share, "listed": total, "older": older, "read": source.get("ads_read") or source.get("ads_parsed") or len(everything),
            "found": len(texts), "texts": texts[:MAX_TEXTS]}


def _recent(ads: list[dict], taken_at) -> tuple[list[dict], bool]:
    """The ads on air in the last year; all of them, and True, when too few texts would be left."""
    try:
        since = (date.fromisoformat(str(taken_at)[:10]) - timedelta(days=RECENT_DAYS)).isoformat()
    except ValueError:
        return ads, False
    kept = [ad for ad in ads if not ad.get("ended") or str(ad["ended"]) >= since]
    enough = len({_normalize_copy(ad.get("body") or "") for ad in kept}) >= MIN_TEXTS
    return (kept, False) if enough or len(kept) == len(ads) else (ads, True)


def families(texts: list[dict]) -> list[int]:
    """The family of each text: rewrites of one script share a number (raw-DEFLATE distance)."""
    leaders: list[tuple[bytes, int]] = []
    out = []
    for item in texts:
        data = _normalize_copy(item["body"]).encode("utf-8")
        size = _deflate_len(data)
        best, nearest = None, NCD_THRESHOLD
        for index, (other, length) in enumerate(leaders):
            if min(size, length) / max(size, length, 1) < 1 - NCD_THRESHOLD:
                continue                                       # lengths too far apart to be one script
            distance = _ncd(data, other, size, length)
            if distance <= nearest:
                best, nearest = index, distance
        if best is None:
            leaders.append((data, size))
            best = len(leaders) - 1
        out.append(best)
    return out


def traits(item: dict) -> dict[str, bool]:
    """Which traits one ad has. Words are looked up in five languages, the rest is structure."""
    patterns, _ = _patterns()
    text = unicodedata.normalize("NFKC", f"{item['body']}\n{item['headline']}").replace("’", "'")     # some write in mathematical letters
    body = item["body"]
    first = (copy_analysis.split_segments(body) or [""])[0]
    kind = copy_analysis.cta_kind(item["cta"])
    deals = patterns["free_info"].sub(" ", text)                         # a free quiz is not a deal, nor "save 50% of your time"
    percent_off = re.search(r"(?:(?<![\w%])-|(?<![\w%])(?<![\d%] )-\s|sconto del |fino al )\d{1,2}\s?%|\d{1,2}\s?% (?:off|di sconto|de descuento|de réduction|rabatt)", deals, re.I)
    return {
        "price": copy_analysis.states_price(text),                          # a discount is not a price
        "offer": bool(patterns["offer"].search(deals) or percent_off),
        "deadline": bool(patterns["deadline"].search(patterns["opening"].sub(" ", text))),     # nor an exhibition an offer
        "reviews": bool(patterns["reviews"].search(patterns["not_reviews"].sub(" ", text)) or re.search("[★⭐]{3,}", text)),
        "guarantee": bool(patterns["guarantee"].search(text)),
        "question": copy_analysis.asks(first),
        "short": len(re.findall(r"\w+", body)) <= SHORT_WORDS,
        "video": item["media_type"] == "video",
        "carousel": item["media_type"] == "carousel",
        "button_buy": kind == "purchase",
        "button_contact": kind in ("lead", "message"),
    }


# --- statistics -----------------------------------------------------------------------------

def fisher(a: int, n: int, b: int, m: int) -> float:
    """Two-sided exact test: a of n against b of m."""
    if not n or not m:
        return 1.0
    hits, total = a + b, n + m
    whole = math.comb(total, hits)
    chance = lambda x: math.comb(n, x) * math.comb(m, hits - x) / whole          # noqa: E731
    seen = chance(a) * (1 + 1e-9)
    return min(1.0, sum(p for p in map(chance, range(max(0, hits - m), min(n, hits) + 1)) if p <= seen))


def holm(values: list[float]) -> list[float]:
    """Holm-corrected p-values, in the order given."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    out, worst = [1.0] * len(values), 0.0
    for rank, index in enumerate(order):
        worst = max(worst, min(1.0, values[index] * (len(values) - rank)))
        out[index] = worst
    return out


def _votes(flags: list[bool], groups: list[int]) -> tuple[int, int]:
    """Families with the trait and families in all: a family has it when most of its texts do."""
    count: dict[int, list[int]] = {}
    for flag, group in zip(flags, groups):
        row = count.setdefault(group, [0, 0])
        row[0] += flag
        row[1] += 1
    return sum(1 for yes, n in count.values() if yes * 2 > n), len(count)


def _rows(keys, companies: list[dict], flags: list[list[dict]], groups: list[list[int]],
          readable=lambda index, key: True, open_ground: tuple = ()) -> list[dict]:
    """One row per trait. ``readable`` says whether a trait can be counted for a company."""
    rows = []
    for key in keys:
        used = [i for i in range(len(companies)) if flags[i] and readable(i, key)]      # no text read, nothing to count
        cells = []
        for i in range(len(companies)):
            hits = sum(bool(f.get(key)) for f in flags[i])
            n = len(flags[i])
            cells.append({"count": hits, "texts": n, "share": round(hits / n, 3) if n else None} if i in used
                         else {"count": None, "texts": n, "share": None})
        row = {"key": key, "cells": cells, "p": None, "solid": False, "status": None, "gap": None, "apart": []}
        rivals = [i for i in used if i]
        if 0 in used and rivals:
            yes, n = _votes([bool(f.get(key)) for f in flags[0]], groups[0])
            others = [_votes([bool(f.get(key)) for f in flags[i]], groups[i]) for i in rivals]
            row["p"] = fisher(yes, n, sum(o[0] for o in others), sum(o[1] for o in others))
            mean = sum(cells[i]["share"] for i in rivals) / len(rivals)      # each company weighs the same
            row["gap"] = round(cells[0]["share"] - mean, 3)
            up = row["gap"] > 0
            sign = 1 if up else -1
            row["_same"] = (yes / n > sum(o[0] for o in others) / sum(o[1] for o in others)) == up
            far = [(i, o) for i, o in zip(rivals, others) if sign * (cells[0]["share"] - cells[i]["share"]) >= MIN_GAP
                   and sign * (yes / n - o[0] / o[1]) > 0]
            row["apart"] = [i for i, o in far if fisher(yes, n, *o) < ALPHA]
            row["_all"] = len(row["apart"]) == len(rivals)
            row["_against"] = any(sign * (cells[0]["share"] - cells[i]["share"]) <= -MIN_GAP for i in rivals)
        row["_used"] = used
        rows.append(row)
    tested = [row for row in rows if row["p"] is not None]
    for row, p in zip(tested, holm([row["p"] for row in tested])):
        row["p"] = round(p, 4)
        real = p < ALPHA and abs(row["gap"]) >= MIN_GAP and row["_same"]
        row["solid"] = real and row["_all"]
        if row["solid"]:
            row["status"] = "more" if row["gap"] > 0 else "less"
        elif real and row["apart"] and not row["_against"]:
            row["status"] = "some"
    for row in rows:
        used = row.pop("_used")
        for name in ("_same", "_all", "_against"):
            row.pop(name, None)
        if not row["status"]:
            row["apart"] = []
        shares = [row["cells"][i]["share"] for i in used]
        if row["status"]:
            continue
        if len(used) == len(companies) and min(shares) >= COMMON_SHARE:
            row["status"] = "common"
        elif (row["key"] in open_ground and len(used) == len(companies) and max(shares) <= FREE_SHARE
              and sum(c["texts"] for c in row["cells"]) >= FREE_TEXTS):
            row["status"] = "free"
    return rows


def _advice(row: dict) -> dict:
    """What to do with a row, and the study it leans on (None when no study was found)."""
    status, key = row["status"], row["key"]
    if status == "some":                             # some do as much as the company: it is known ground
        status = "more" if row["gap"] > 0 else "less"
    if status == "common":
        return {"action": "keep", "study": "similar_category"}
    if status in ("more", "free") and key in ("offer", "deadline"):
        return {"action": "not_alone", "study": STUDY.get(key) or "offer_alone"}
    if status == "less":
        return {"action": "weigh", "study": STUDY.get(key)}
    if status in ("more", "free"):
        return {"action": "try", "study": STUDY.get(key)}
    return {"action": None, "study": None}


def _order(row: dict) -> tuple:
    return ({"more": 0, "less": 0, "some": 1, "free": 2, "common": 3}.get(row["status"], 4), -abs(row["gap"] or 0))


def analyze(subject: dict, rivals: list[dict]) -> dict:
    """The differences between ``subject`` and up to four other companies.

    Each argument is a search result or a saved snapshot. Companies with fewer than ten
    distinct texts are listed under ``left_out`` and not compared.
    """
    first = company(subject)
    others, seen = [], {first["page_id"]}
    for item in map(company, rivals):
        if item["page_id"] and item["page_id"] in seen:
            continue
        seen.add(item["page_id"])
        others.append(item)
    left_out = [{"name": c["name"], "texts": len(c["texts"])} for c in others if len(c["texts"]) < MIN_TEXTS]
    others = [c for c in others if len(c["texts"]) >= MIN_TEXTS][:MAX_RIVALS]
    head = {"subject": first["name"], "left_out": left_out, "min_texts": MIN_TEXTS}
    if len(first["texts"]) < MIN_TEXTS:
        return {**head, "measurable": False, "reason": "few_texts", "texts": len(first["texts"])}
    if not others:
        return {**head, "measurable": False, "reason": "no_rivals", "texts": len(first["texts"])}
    companies = [first, *others]
    _, languages = _patterns()
    groups = [families(c["texts"]) for c in companies]
    readable = []
    for c in companies:
        spoken = [detect_language(t["body"]) for t in c["texts"]]
        known = [code for code in spoken if code]
        readable.append(bool(known) and sum(code not in languages for code in known) / len(known) <= UNREAD_LANGUAGES)
    flags = [[traits(t) for t in c["texts"]] for c in companies]
    known = [{name: sum(bool(t[name]) for t in c["texts"]) >= len(c["texts"]) * 0.8 for name in ("media_type", "cta")}
             for c in companies]

    def can_count(index: int, key: str) -> bool:
        if key in WORD_TRAITS:
            return readable[index]
        return known[index]["cta" if key.startswith("button") else "media_type"]

    rows = _rows(WORD_TRAITS + FORM_TRAITS, companies, flags, groups, can_count, OPEN_TRAITS)
    for row in rows:
        row.update(_advice(row))
        row["examples"] = [[t["id"] for t, f in zip(c["texts"], flag) if f[row["key"]]][:3]
                           for c, flag in zip(companies, flags)]
    rows.sort(key=_order)
    return {
        **head, "measurable": True,
        "companies": [{"name": c["name"], "page_id": c["page_id"], "texts": len(c["texts"]), "found": c["found"],
                       "families": len(set(g)), "partial": c["loaded_share"] is not None and c["loaded_share"] < 0.9,
                       "loaded_share": c["loaded_share"], "listed": c["listed"], "read": c["read"], "older": c["older"],
                       "words_read": r, "taken_at": c["taken_at"]}
                      for c, g, r in zip(companies, groups, readable)],
        "rows": rows, "checked": sum(1 for row in rows if row["p"] is not None),
        "solid": sum(1 for row in rows if row["solid"]),
        "note": "Differences in what companies write and show. Meta publishes no sales, so none of them is proof that it works.",
    }


# --- the blind reading of the promises --------------------------------------------------------

_HANDLE = r"(?:(?:[@#]|https?://|www\.)[^\s,;]*|(?<![\w.-])[\w.-]+\.(?:com|it|eu|net|org|io|co|de|fr|es|shop|store|app)\b[^\s,;]*)"


def _mask(text: str, names: list[str]) -> str:
    """Hide the brands. "Time" in Time Corp is an everyday word: it goes only with the whole name or in an address.

    The everyday words are a fixed list: what the texts say cannot decide it, because a competitor may name the brand.
    """
    for name in names:
        parts = re.findall(r"\w+", name)
        joined, words = "".join(parts), {word for word in parts if len(word) >= 4}
        for word in {joined, *words} - {""}:             # in a handle or an address any part of the name tells
            text = re.sub(rf"(?={_HANDLE})[^\s,;]*{re.escape(word)}[^\s,;]*", "[brand]", text, flags=re.I)
        # a one-word brand that is also an everyday word goes only as a name is written: Fresh, FRESH
        usual = name.lower() in _everyday()
        written = "|".join(map(re.escape, dict.fromkeys((name, name.capitalize(), name.upper())))) if usual else re.escape(name)
        text = re.sub(rf"(?<!\w)(?:{written})(?!\w)", "[brand]", text, flags=0 if usual else re.I)
        if len(parts) > 1 and len(joined) >= 5:          # "C&A" must not hide every "ca"
            words.add(joined)
        for word in words:
            if word.lower() not in _everyday():
                text = re.sub(rf"(?<!\w)\w*{re.escape(word)}\w*", "[brand]", text, flags=re.I)
    return re.sub(r"(?:\[brand\][\s,.]*){2,}", "[brand] ", text)


def label_sheet(subject: dict, rivals: list[dict], seed: int = 7) -> tuple[str, dict]:
    """The texts to classify, shuffled and without names, and the key that says whose they are.

    The key must stay out of the hands of the reader: it is what makes the reading blind.
    """
    companies = [c for c in map(company, [subject, *rivals[:MAX_RIVALS]]) if len(c["texts"]) >= MIN_TEXTS]
    names = [c["name"] for c in companies]
    rng = random.Random(seed)
    items = [(index, position) for index, c in enumerate(companies) for position in range(min(LABEL_TEXTS, len(c["texts"])))]
    repeats = rng.sample(items, min(LABEL_REPEATS, len(items) // 4))
    rng.shuffle(items)
    items += repeats                                    # at the end, far from the first reading on average
    lines, key = [], {}
    for number, (index, position) in enumerate(items, start=1):
        code = f"T{number:03d}"
        key[code] = [index, position]
        text = " ".join(_mask(companies[index]["texts"][position]["body"], names).split())[:LABEL_CHARS]
        lines.append(f"{code} | {text.replace('<', '‹').replace('>', '›')}")
    groups = [families(c["texts"][:LABEL_TEXTS]) for c in companies]
    ids = [[t["id"] for t in c["texts"][:LABEL_TEXTS]] for c in companies]
    return "\n".join(lines) + "\n", {"names": names, "codes": key, "groups": groups, "ids": ids}


def read_labels(raw) -> dict[str, list[str]]:
    """Labels as ``{"T001": ["save_time"]}``, from a dict or from text holding one JSON object."""
    if isinstance(raw, str):
        start, end = raw.find("{"), raw.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("no JSON object with the labels was found")
        raw = json.loads(raw[start:end + 1])
    if not isinstance(raw, dict):
        raise ValueError("labels must be an object: code to list of promises")
    out = {}
    for code, value in raw.items():
        found = [v for v in ([value] if isinstance(value, str) else value or []) if v in PROMISES]
        if re.fullmatch(r"T\d{3}", str(code)) and found:
            out[code] = found[:2]
    return out


def count_labels(key: dict, raw) -> dict:
    """Turn a blind reading into the same rows as the code traits.

    Refused when a tenth of the texts was left out, or a quarter of those of one company, or when
    the texts read twice got different answers too often: a reading that does not agree with itself
    cannot be counted.
    """
    labels = read_labels(raw)
    missing = [code for code in key["codes"] if code not in labels]
    asked, read = ([len({position for index, position in codes if index == own}) for own in range(len(key["names"]))]
                   for codes in (key["codes"].values(), [key["codes"][code] for code in labels if code in key["codes"]]))
    thin = any(done < MIN_READ * all_ for done, all_ in zip(read, asked))
    if len(missing) > len(key["codes"]) * 0.1 or thin:
        return {"measurable": False, "reason": "incomplete", "missing": len(missing), "asked": len(key["codes"])}
    first: dict[tuple, str] = {}
    pairs = agree = 0
    for code, place in key["codes"].items():
        place = tuple(place)
        if place in first:
            if code in labels and first[place] in labels:
                pairs += 1
                agree += labels[code][0] in labels[first[place]] or labels[first[place]][0] in labels[code]
            continue
        first[place] = code
    if pairs and agree / pairs < MIN_CONSISTENCY:
        return {"measurable": False, "reason": "inconsistent", "agree": agree, "pairs": pairs}
    flags: list[list[dict]] = [[] for _ in key["names"]]
    groups: list[list[int]] = [[] for _ in key["names"]]
    examples: dict[str, list[list[str]]] = {}
    for (index, position), code in sorted(first.items()):
        if code in labels:
            flags[index].append({name: True for name in labels[code]})
            groups[index].append(key["groups"][index][position])
            for name in labels[code]:
                examples.setdefault(name, [[] for _ in key["names"]])[index].append(((key.get("ids") or {index: {}})[index] or {position: ""})[position])
    companies = [{"name": name} for name in key["names"]]
    rows = _rows(PROMISES[:-1], companies, flags, groups, open_ground=PROMISES[:-1])
    for row in rows:
        row.update(_advice(row))
        row["examples"] = [[i for i in ids if i][:3] for ids in examples.get(row["key"], [[] for _ in key["names"]])]
    rows.sort(key=_order)
    return {"measurable": True, "names": key["names"], "rows": rows, "texts": [len(f) for f in flags],
            "agree": agree, "pairs": pairs, "solid": sum(1 for row in rows if row["solid"])}
