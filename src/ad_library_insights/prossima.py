"""Level 3 end to end: from the user's figures to the next test, and from its results to the one after.

Used by the web page, by the embedded page and by the MCP tools, so that the three say the same.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from . import amounts, breakeven, project, quaderno
from .lab import prova


def _today(card: dict | None, home: Path | None) -> dict | None:
    """The card as it is being filled in, when it holds, or the saved one."""
    given, errors = project.clean(card or {})
    return project.load(home) if errors else given


def preview(data: dict, home: Path | None = None) -> dict:
    """The plan for the figures in ``data``, without saving anything.

    Texts are not needed to compute, so a missing product name is not an error here.
    """
    card, errors = project.clean({**(data or {}), "product": (data or {}).get("product") or "-"})
    read = {key: value for key, value in card.items() if isinstance(value, float)}      # shown beside the fields
    if errors:
        return {"ok": False, "errors": errors, "read": read}
    named = {**card, "product": (data or {}).get("product")}
    known = quaderno.learned(home, named)
    cost = project.result_cost(card)
    return {"ok": True, "read": read, "cost": cost, "plan": project.test_plan(card, known), "learned": known,
            "tests": quaderno.refresh(quaderno.load(home), named)}


def start(data: dict, ads: list[dict] | None = None, name: str = "", home: Path | None = None) -> dict:
    """Save the card and write the test in the notebook."""
    card, errors = project.save(data, home)
    if errors:
        return {"ok": False, "errors": errors}
    plan = project.test_plan(card, quaderno.learned(home, card))
    if not plan["enough"]:
        return {"ok": False, "error": "budget_too_small", "plan": plan}
    test = quaderno.add(plan, ads, name or card["product"], card["kind"], home,
                        result=project.result_cost(card)["result"], card=card)
    return {"ok": True, "test": test, "plan": plan, "project": card}


def csv_rows(text: str, result: str = "") -> tuple[list[dict], str]:
    """Rows of an Ads Manager export, without the totals, and the column their results come from."""
    if len(text) > 2_000_000:
        raise ValueError("the file is too large")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "export.csv"
        path.write_text(text, encoding="utf-8")
        found, column = breakeven.read_ads_csv(path, result)
    named, rows = [row for row in found if (row["name"] or "").strip()], {}
    for number, row in enumerate(named or found, start=1):          # an ad in several ad sets, or day by day, is one ad
        name = (row["name"] or "").strip() or str(number)
        one = rows.setdefault(name, {"name": name, "spend": 0.0, "results": 0.0, "add_to_cart": None})
        one["spend"], one["results"] = round(one["spend"] + row["spend"], 2), one["results"] + row["purchases"]
        one["add_to_cart"] = (one["add_to_cart"] or 0) + row["add_to_cart"] or None
    return list(rows.values()), column


def _of_the_test(test: dict, rows: list[dict]) -> tuple[list[dict], bool]:
    """The rows of a file that carry the name of a planned ad, and whether they are all there."""
    def key(name) -> str:
        return " ".join(str(name or "").split()).casefold()
    planned = {key(ad.get("name")) for ad in [*(test.get("results") or []), *(test.get("left") or []), *(test.get("ideas") or [])]} - {""}
    mine = [row for row in rows if key(row["name"]) in planned]
    return mine, len(mine) >= int(test.get("ads") or 0)


def finish(test_id: str, rows: list[dict] | None = None, csv: str = "", home: Path | None = None,
           column: str = "", card: dict | None = None) -> dict:
    """Store the results of a test, read them and say what the next test starts from.

    ``card`` is the project as it stands: a cost added since the test was planned counts at once.
    """
    if csv:
        test = next((t for t in quaderno.load(home) if t["id"] == test_id), None)
        try:
            rows, column = csv_rows(csv, (test or {}).get("result", ""))
        except breakeven.MissingColumn as exc:
            return {"ok": False, "error": "column", "columns": exc.columns}
        mine, complete = _of_the_test(test or {}, rows) if test else (rows, True)
        if not complete:                                          # other campaigns in the file, or other names: ask, do not guess
            names = {row["name"] for row in mine} or ({row["name"] for row in rows} if len(rows) <= int(test["ads"]) else set())
            rows.sort(key=lambda row: (row["name"] not in names, -row["spend"]))
            return {"ok": False, "error": "choose", "column": column, "rows": [{**row, "planned": row["name"] in names} for row in rows[:200]]}
        rows = mine
    else:
        clean = []
        for number, row in enumerate(rows or [], start=1):
            given = {key: row.get(key) for key in ("spend", "results", "add_to_cart")}
            typed = {key: value for key, value in given.items() if value is not None and str(value).strip()}
            figures = {key: amounts.read(value) for key, value in typed.items()}
            if any(value is None or value < 0 for value in figures.values()):
                return {"ok": False, "error": "number", "row": number}
            if figures.get("results") and not figures.get("spend"):
                return {"ok": False, "error": "spend", "row": number}
            clean.append({"name": row.get("name"), **figures})
        rows = clean
    if not any(row.get("spend") and row.get("results") is not None for row in rows):
        return {"ok": False, "error": "empty"}
    found = quaderno.record(test_id, rows, home, column=column, card=_today(card, home))
    return {"ok": True, **found, "learned": quaderno.learned(home, _today(card, home))}


def restart(card: dict, home: Path | None = None, test_id: str = "") -> dict:
    """Set the tests of a product aside, after a change of offer, price or page; with an id, count that one again."""
    if test_id:
        return {"ok": quaderno.count_again(test_id, home)}
    return {"ok": True, "set_aside": quaderno.restart(card, home)}


def notebook(home: Path | None = None) -> dict:
    return {"ok": True, "tests": quaderno.refresh(quaderno.load(home), project.load(home))}
