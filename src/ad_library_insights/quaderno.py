"""The test notebook: every test planned, its results, and what they teach the next one.

Kept in ``tests.json`` in the tool's home folder. Nothing is sent anywhere. Once there are enough
results, the plan of a new test starts from the user's own figures (``prova.calibrate``): those of
the same product only, because another product has its own margin and its own public. The spend is
measured against the most a sale may cost today: prices and costs change.
"""
from __future__ import annotations

import json
import uuid
from datetime import date
from pathlib import Path

from . import project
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


def _known(tests: list[dict], subject: tuple[str, str], cost: float) -> dict:
    return prova.calibrate([(row["spend"] / cost, row["results"]) for test in tests
                            if subject[1] and _subject(test) == subject for row in test.get("results") or []])


def learned(directory: Path | None = None, card: dict | None = None) -> dict:
    """The assumptions for the next test of the product on ``card``: general, or the user's own when results suffice."""
    card = card or {}
    subject = _subject(card)
    if not subject[1]:
        return prova.calibrate([])
    return _known(load(directory), subject, card.get("max_cost") or project.result_cost(card)["max_cost"])


def _judge(test: dict, tests: list[dict], rows: list[dict]) -> dict:
    """Read the results of a test with what the others taught, not with itself, and keep the verdicts."""
    known = _known([other for other in tests if other is not test], _subject(test), test["max_cost"])
    found = prova.read(rows, test["max_cost"], known["mean"], known["spread"], test.get("per_ad"), test.get("missing") or 0)
    test["results"] = [{key: row[key] for key in ("name", "spend", "results", "add_to_cart", "verdict", "beats", "best", "expected")}
                       for row in found["ads"]]
    test["over"], test["next"] = found["over"], found["next"]
    test["known"] = known["past"] if known["own_data"] else None
    return found


def drop(test_id: str, directory: Path | None = None) -> bool:
    """Take a test and its results out of the notebook, and read again the tests it weighed on."""
    tests = load(directory)
    gone = next((test for test in tests if test["id"] == test_id), None)
    if gone is None:
        return False
    left = [test for test in tests if test is not gone]
    for test in left:
        if gone.get("results") and test.get("results") and _subject(test) == _subject(gone):
            _judge(test, left, test["results"])
    _store(left, directory)
    return True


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
    def answered(row: dict) -> bool:           # a spend of 0 is an answer: the ad never ran. A spend without results is not
        return row.get("spend") == 0 or (row.get("spend") is not None and row.get("results") is not None)
    given, waiting = [row for row in rows if answered(row)], [row for row in rows if not answered(row) and row.get("name")]
    missing = max(int(test.get("ads") or 0) - len(given), len(waiting))
    test["missing"] = missing
    found = _judge(test, tests, given)
    listed = {str(row.get("name") or "") for row in rows}
    ideas = [{"name": idea["name"]} for idea in test.get("ideas") or [] if idea["name"] not in listed]
    test["left"] = [{"name": str(row.get("name") or "")[:_TEXT], **({"spend": row["spend"]} if row.get("spend") is not None else {})}
                    for row in [*waiting, *(row for row in given if not row["spend"])]] + ideas[:missing - len(waiting)]
    test["column"] = str(column)[:_TEXT]
    test["read_on"] = (today or date.today()).isoformat()
    _store(tests, directory)
    return {**found, "test": test}
