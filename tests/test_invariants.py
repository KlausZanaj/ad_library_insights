"""Permanent anti-contradiction invariants across copy, strings, lexicon, language, and compare.

Guards against domain contradictions (e.g. claiming Meta shows spend), missed promo keywords
(Black Friday / omaggio), short-copy language drops, and misleading single-sided compare highlights.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ad_library_insights import compare, copy_analysis, signals

STATIC = Path(__file__).resolve().parents[1] / "src" / "ad_library_insights" / "web" / "static"


def test_strings_never_imply_observed_competitor_spend_in_tier_labels():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    for lang in ("it", "en"):
        tier_keys = [k for k in strings[lang] if k.startswith(("tier.", "leg.v.", "verdict."))]
        assert tier_keys
        for key in tier_keys:
            val = strings[lang][key].casefold()
            assert "picchi di spesa" not in val, (lang, key)
            assert "spend spike" not in val, (lang, key)


def test_strings_it_and_en_keys_stay_in_sync():
    strings = json.loads((STATIC / "strings.json").read_text(encoding="utf-8"))
    it_keys = set(strings["it"])
    en_keys = set(strings["en"])
    assert it_keys == en_keys, {"only_it": it_keys - en_keys, "only_en": en_keys - it_keys}


def test_offer_lexicon_recognizes_black_friday_and_italian_promos():
    copy_analysis._patterns.cache_clear()
    for text in (
        "Il New Year Black Friday è arrivato! Inizia oggi.",
        "Cyber Week attiva: scopri il pacchetto dedicato.",
        "7 giorni omaggio + prova gratuita senza impegno.",
    ):
        assert copy_analysis.hook_type(text) == "offer", text


def test_detect_language_handles_short_italian_copy():
    short_it = "Hai provato le palestre. Ora prova un club diverso nella tua città."
    assert signals.detect_language(short_it) == "it"


def test_compare_reach_highlight_carries_total_reach_when_leader_flips():
    def _side(name, rpd, total, days):
        return {
            "query": name,
            "country": "IT",
            "page": {"name": name},
            "ads": [{"days_running": days, "creatives": 2}],
            "signals": {
                "active_ads": 6,
                "distinct_texts": 2,
                "new_per_week": 1.0,
                "started_last_30_days": 2,
                "share_started_last_30_days": 0.33,
                "verdicts": {},
                "needs_review": 0,
                "video_share": 0.0,
                "format_share": {"image": 1.0},
                "languages": [],
                "copy_patterns": {"share_with_proof": 0.0, "share_mentioning_offer": 0.0},
                "reach": {
                    "available": True,
                    "ads_with_reach": 1,
                    "median_reach_per_day": rpd,
                    "highest_reach_per_day": rpd,
                    "median_reach_total": total,
                    "highest_reach_total": total,
                },
                "audience": {},
                "platforms": [],
                "buttons": [],
                "destinations": [],
            },
        }

    out = compare.compare(_side("Local Club", 5475, 237552, 68), _side("Big Chain", 10945, 87562, 8))
    hl = next(item for item in out["highlights"] if item["key"] == "median_reach_per_day")
    assert hl["leader"] == "b"
    assert hl["lead_total"] == 87562 and hl["trail_total"] == 237552
    assert hl["trail_total"] > hl["lead_total"]
    assert not re.search(r"spend|roas", json.dumps(hl), re.I)
