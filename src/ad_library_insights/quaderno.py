"""The test notebook: every test planned, its results, and what they teach the next one.

Kept in ``tests.json`` in the tool's home folder. Nothing is sent anywhere. With the results read,
the plan of a new test starts from the user's own figures (``prova.calibrate``): those of
the same product only, because another product has its own margin and its own public. The spend is
measured against the most a sale may cost today: costs change. When the user changes the offer, the
price or the page, ``restart`` sets the earlier tests aside.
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
    tests = [t for t in found if isinstance(t, dict) and t.get("id") and t.get("max_cost")] if isinstance(found, list) else []
    for test in tests:                                 # tests read before 1.0.2 did not say it
        if "in_steps" not in test and test.get("over"):
            test["in_steps"] = prova.in_steps(True, [row for row in test.get("results") or [] if "verdict" in row and row.get("beats") is not None])
    return tests


def _store(tests: list[dict], directory: Path | None) -> None:
    path = _path(directory)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(tests[:KEEP], ensure_ascii=False, indent=1), encoding="utf-8")


def _subject(item: dict) -> tuple[str, str]:
    """What a test or a card is about: the kind of sale and the product."""
    return item.get("kind") or "product", " ".join(str(item.get("product") or item.get("name") or "").split()).casefold()


def _known(tests: list[dict], like: dict) -> dict:
    """What some tests taught about the product of ``like``; those set aside by ``restart`` do not count."""
    subject, era = _subject(like), like.get("era") or 0
    return prova.calibrate([(row["spend"] / test["max_cost"], row["results"]) for test in tests
                            if subject[1] and _subject(test) == subject and (test.get("era") or 0) == era
                            for row in test.get("results") or []])


def learned(directory: Path | None = None, card: dict | None = None) -> dict:
    """The assumptions for the next test of the product on ``card``: general, moved by the user's own results."""
    return _known(refresh(load(directory), card), card or {})


def _judge(test: dict, tests: list[dict], rows: list[dict]) -> dict:
    """Read the results of a test with what the earlier ones taught, and keep the verdicts."""
    known = _known(tests[tests.index(test) + 1:], test)
    found = prova.read(rows, test["max_cost"], known["mean"], known["spread"], test.get("per_ad"), test.get("missing") or 0,
                       known["weight"])
    test["results"] = [{key: row[key] for key in ("name", "spend", "results", "add_to_cart", "verdict", "beats", "best", "expected")}
                       for row in found["ads"]]
    test["over"], test["in_steps"], test["next"], test["known"] = found["over"], found["in_steps"], found["next"], known["past"]
    return found


def _again(tests: list[dict], subject: tuple[str, str]) -> None:
    """Read again the tests of a product, the oldest first."""
    for test in reversed(tests):
        if test.get("results") and _subject(test) == subject:
            _judge(test, tests, test["results"])


def refresh(tests: list[dict], card: dict | None) -> list[dict]:
    """Bring the tests of the product on ``card`` to the most a sale may cost today.

    A cost added or removed counts in full. When the price has changed the limit can only go down:
    nobody knows whether people would have bought as much at a higher price.
    """
    subject = _subject(card or {})
    if not subject[1]:
        return tests
    today = project.result_cost(card)["max_cost"]
    for test in tests:
        if _subject(test) == subject:
            planned = test.get("planned_cost") or test["max_cost"]
            same = test.get("price") in (None, card.get("price"))
            test["max_cost"] = today if same else min(today, planned)
            if test.get("per_ad"):
                test["stop"] = round(min(prova.STOP_AT * test["max_cost"], test["per_ad"]), 2)
    _again(tests, subject)
    return tests


def restart(card: dict, directory: Path | None = None) -> int:
    """The user changed the offer, the price or the page: the tests of that product read so far stop counting.

    A test still waiting for its results is the new one: it is not set aside.
    """
    tests, subject = load(directory), _subject(card)
    mine = [test for test in tests if subject[1] and _subject(test) == subject and test.get("results")]
    for test in mine:
        test["era"] = (test.get("era") or 0) + 1
    if mine:
        _store(tests, directory)
    return len(mine)


def count_again(test_id: str, directory: Path | None = None) -> bool:
    """Undo ``restart`` for one test, and read again the tests it weighs on."""
    tests = load(directory)
    test = next((test for test in tests if test["id"] == test_id and test.get("era")), None)
    if test:
        test["era"] = 0
        _again(tests, _subject(test))
        _store(tests, directory)
    return bool(test)


def drop(test_id: str, directory: Path | None = None) -> bool:
    """Take a test and its results out of the notebook, and read again the tests it weighed on."""
    tests = load(directory)
    gone = next((test for test in tests if test["id"] == test_id), None)
    if gone is None:
        return False
    left = [test for test in tests if test is not gone]
    _again(left, _subject(gone))
    _store(left, directory)
    return True


def add(plan: dict, ads: list[dict] | None = None, name: str = "", kind: str = "product",
        directory: Path | None = None, today: date | None = None, result: str = "", card: dict | None = None) -> dict:
    """Save a planned test. ``ads`` are ``{"name", "changes"}``: what each ad tries."""
    if not plan.get("enough"):
        raise ValueError("the budget is too small to compare two ads")
    item = {"id": uuid.uuid4().hex[:10], "created": (today or date.today()).isoformat(),
            "name": " ".join(str(name).split())[:_TEXT], "kind": kind, "product": str((card or {}).get("product") or name)[:_TEXT],
            "price": (card or {}).get("price"), "planned_cost": plan["max_cost"],
            "result": result or ("sale" if kind == "product" else "contact"),
            **{key: plan[key] for key in ("max_cost", "budget", "ads", "per_ad", "stop", "at_risk", "loss", "follow")},
            "ideas": [{"name": str(ad.get("name") or "")[:_TEXT], "changes": str(ad.get("changes") or "")[:_TEXT]}
                      for ad in (ads or [])[:prova.MAX_ADS]], "results": []}
    _store([item, *refresh(load(directory), card)], directory)
    return item


def record(test_id: str, rows: list[dict], directory: Path | None = None, today: date | None = None,
           column: str = "", card: dict | None = None) -> dict:
    """Store the results of a test and return their reading."""
    tests = load(directory)
    test = next((t for t in tests if t["id"] == test_id), None)
    if test is None:
        raise ValueError("test not found")
    if card and _subject(card) == _subject(test):
        refresh(tests, card)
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
    _again(tests, _subject(test))              # a correction also counts in the tests that came after
    test["read_on"] = (today or date.today()).isoformat()
    _store(tests, directory)
    return {**found, "test": test}
