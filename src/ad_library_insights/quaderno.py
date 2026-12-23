"""The test notebook: every test planned, its results, and what they teach the next one.

Kept in ``tests.json`` in the tool's home folder. Nothing is sent anywhere. Once there are enough
results, the plan of a new test starts from the user's own figures (``prova.calibrate``): those of
the same product only, because another product has its own margin and its own public.
"""
from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path

from .lab import prova
from .storage import home_dir

KEEP = 100
_TEXT = 300


def _path(directory: Path | None = None) -> Path:
    return (Path(directory) if directory else home_dir()) / "tests.json"


def load(directory: Path | None = None) -> list[dict]:
    """Saved tests, latest first."""
    try:
        found = json.loads(_path(directory).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    return [t for t in found if isinstance(t, dict) and t.get("id") and t.get("max_cost")] if isinstance(found, list) else []


def _store(tests: list[dict], directory: Path | None) -> None:
    path = _path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tests[:KEEP], ensure_ascii=False, indent=1), encoding="utf-8")


def _subject(item: dict) -> tuple[str, str]:
    """What a test or a card is about: the kind of sale and the product."""
    return item.get("kind") or "product", " ".join(str(item.get("product") or item.get("name") or "").split()).casefold()


def _known(tests: list[dict], subject: tuple[str, str]) -> dict:
    return prova.calibrate([(row["spend"] / test["max_cost"], row["results"]) for test in tests
                            if subject[1] and _subject(test) == subject for row in test.get("results") or []])


def learned(directory: Path | None = None, card: dict | None = None) -> dict:
    """The assumptions for the next test of the product on ``card``: general, or the user's own when results suffice."""
    return _known(load(directory), _subject(card or {}))


def drop(test_id: str, directory: Path | None = None) -> bool:
    """Take a test and its results out of the notebook."""
    tests = load(directory)
    left = [test for test in tests if test["id"] != test_id]
    if len(left) < len(tests):
        _store(left, directory)
    return len(left) < len(tests)


def add(plan: dict, ads: list[dict] | None = None, name: str = "", kind: str = "product",
        directory: Path | None = None, today: date | None = None, result: str = "", product: str = "") -> dict:
    """Save a planned test. ``ads`` are ``{"name", "changes"}``: what each ad tries."""
    if not plan.get("enough"):
        raise ValueError("the budget is too small to compare two ads")
    item = {"id": uuid.uuid4().hex[:10], "created": (today or date.today()).isoformat(),
            "name": " ".join(str(name).split())[:_TEXT], "kind": kind, "product": str(product or name)[:_TEXT],
            "result": result or ("sale" if kind == "product" else "contact"),
            **{key: plan[key] for key in ("max_cost", "budget", "ads", "per_ad", "stop", "at_risk", "loss", "follow")},
            "ideas": [{"name": str(ad.get("name") or "")[:_TEXT], "changes": str(ad.get("changes") or "")[:_TEXT]}
                      for ad in (ads or [])[:prova.MAX_ADS]], "results": []}
    _store([item, *load(directory)], directory)
    return item


def record(test_id: str, rows: list[dict], directory: Path | None = None, today: date | None = None,
           column: str = "") -> dict:
    """Store the results of a test and return their reading."""
    tests = load(directory)
    test = next((t for t in tests if t["id"] == test_id), None)
    if test is None:
        raise ValueError("test not found")
    test["results"] = []                       # read with what the other tests taught, not with itself
    known = _known(tests, _subject(test))
    def answered(row: dict) -> bool:           # a spend of 0 is an answer: the ad never ran. A spend without results is not
        return row.get("spend") == 0 or (row.get("spend") is not None and row.get("results") is not None)
    given, waiting = [row for row in rows if answered(row)], [row for row in rows if not answered(row) and row.get("name")]
    missing = max(int(test.get("ads") or 0) - len(given), len(waiting))
    found = prova.read(given, test["max_cost"], known["mean"], known["spread"], test.get("per_ad"), missing)
    listed = {str(row.get("name") or "") for row in rows}
    ideas = [{"name": idea["name"]} for idea in test.get("ideas") or [] if idea["name"] not in listed]
    test["left"] = [{"name": str(row.get("name") or "")[:_TEXT], **({"spend": row["spend"]} if row.get("spend") is not None else {})}
                    for row in [*waiting, *(row for row in given if not row["spend"])]] + ideas[:missing - len(waiting)]
    test["missing"] = missing
    test["results"] = [{key: row[key] for key in ("name", "spend", "results", "add_to_cart", "verdict", "beats", "best", "expected")}
                       for row in found["ads"]]
    test["over"], test["column"] = found["over"], str(column)[:_TEXT]
    test["known"] = known["mean"] if known["own_data"] else None
    test["read_on"] = (today or date.today()).isoformat()
    _store(tests, directory)
    return {**found, "test": test}
