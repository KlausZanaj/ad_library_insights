"""The user's own project: what they sell, what a sale leaves them, and what they can spend.

Level 3 is worked out for this project, so it is asked once and kept on the user's
machine (``project.json`` in the tool's home folder). Without it no plan is prepared:
one more question beats a generic plan. Three kinds of business are covered: a product
sold online, contacts that become customers, and a subscription.
"""
from __future__ import annotations

import json
from pathlib import Path

from . import amounts
from .lab import prova
from .storage import home_dir

FIELDS = ("kind", "product", "price", "product_cost", "market", "goal", "main_problem")
TEXT_FIELDS = ("product", "goal", "main_problem")
NEEDED = {"product": ("price", "product_cost"), "contact": ("customer_value", "close_rate_pct"),
          "subscription": ("monthly_margin", "months")}
OPTIONAL_FIELDS = {"product": (), "contact": (), "subscription": ("close_rate_pct",)}
TEST_FIELDS = ("test_budget", "make_cost", "follow")
OPTIONAL_COST_FIELDS = (
    "vat_pct",
    "shipping_cost",
    "payment_fee_pct",
    "payment_fee_fixed",
    "return_rate_pct",
    "other_costs",
    "ad_fee_pct",
)


# Standard VAT rates: https://europa.eu/youreurope/business/finance-and-tax/vat/vat-rules-rates/index_en.htm (July 2026),
# https://www.gov.uk/vat-rates and the Swiss tax administration (December 2026). Used only when the card has none.
VAT_STANDARD = {
    "AT": 20.0, "BE": 21.0, "BG": 20.0, "CH": 8.1, "CY": 19.0, "CZ": 21.0, "DE": 19.0, "DK": 25.0, "EE": 24.0, "ES": 21.0,
    "FI": 25.5, "FR": 20.0, "GB": 20.0, "GR": 24.0, "HR": 25.0, "HU": 27.0, "IE": 23.0, "IT": 22.0, "LT": 21.0, "LU": 17.0,
    "LV": 21.0, "MT": 18.0, "NL": 21.0, "PL": 23.0, "PT": 23.0, "RO": 21.0, "SE": 25.0, "SI": 22.0, "SK": 23.0,
}


def _path(directory: Path | None = None) -> Path:
    return (Path(directory) if directory else home_dir()) / "project.json"


def clean(data: dict) -> tuple[dict, dict]:
    """Normalise a submitted card. Returns ``(card, errors)``; errors map field to a code."""
    data = data or {}
    card, errors = {}, {}
    for field in TEXT_FIELDS:
        card[field] = " ".join(str(data.get(field) or "").split())
    if not card["product"]:
        errors["product"] = "required"
    kind = card["kind"] = str(data.get("kind") or "product")
    if kind not in NEEDED:
        return card, {"kind": "unknown"}
    for field in NEEDED[kind]:
        card[field] = amounts.read(data.get(field))
        if card[field] is None:
            errors[field] = "number"
        elif card[field] < 0 or (field != "product_cost" and card[field] == 0):
            errors[field] = "positive"
    if kind == "product" and not {"price", "product_cost"} & set(errors) and card["product_cost"] >= card["price"]:
        errors["product_cost"] = "above_price"
    costs = OPTIONAL_COST_FIELDS if kind == "product" else ("ad_fee_pct",)
    for field in (*costs, *OPTIONAL_FIELDS[kind], *TEST_FIELDS):
        raw = data.get(field)
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            continue
        val = amounts.read(raw)
        if val is None:
            errors[field] = "number"
        elif val < 0 or (field == "test_budget" and not val):
            errors[field] = "positive" if field in (*NEEDED[kind], "test_budget") else "negative"
        elif field.endswith("_pct") and field != "close_rate_pct" and val >= 100:
            errors[field] = "below_100"
        else:
            card[field] = val
    card["market"] = str(data.get("market") or "").strip().upper()
    if not (len(card["market"]) == 2 and card["market"].isalpha()):
        errors["market"] = "country"
    if card.get("close_rate_pct") is not None and card["close_rate_pct"] > 100:
        errors["close_rate_pct"] = "above_100"
    if not errors:
        try:
            most = result_cost(card)["max_cost"]
            if most > 0 and (card.get("test_budget") or 0) > most * prova.TOO_BIG:
                errors["test_budget"] = "too_big"
        except ValueError:
            errors[NEEDED[kind][1]] = "no_margin" if kind == "product" else "positive"
    return card, errors


def costs(card: dict) -> dict:
    """The costs written on the card. Shop prices include VAT: without a rate, the country's standard one counts."""
    found = {field: card[field] for field in OPTIONAL_COST_FIELDS if card.get(field) is not None}
    return {"vat_pct": VAT_STANDARD.get(card.get("market") or "", 0.0), **found}


def _parts(card: dict, most: dict) -> list[dict]:
    """From the price to the most a sale may cost: what is taken away, one item at a time."""
    given, price = costs(card), card["price"]
    vat = price - price / (1 + given["vat_pct"] / 100)
    items = {"vat": vat, "cost": card["product_cost"],
             "back": (price - vat - card["product_cost"]) * given.get("return_rate_pct", 0) / 100,
             "ship": given.get("shipping_cost", 0), "other": given.get("other_costs", 0),
             "fees": price * given.get("payment_fee_pct", 0) / 100 + given.get("payment_fee_fixed", 0)}
    found = [{"key": key, "value": round(value, 2)} for key, value in items.items() if round(value, 2)]
    left = round(price - sum(item["value"] for item in found) - most["max_cost"], 2)
    return [*found, {"key": "meta", "value": left}] if most["ad_fee_pct"] else found


def result_cost(card: dict) -> dict:
    """The most one sale or contact may cost, from the card (``prova.max_cost``)."""
    kind = card.get("kind") or "product"
    fields = (*NEEDED.get(kind, ()), *OPTIONAL_FIELDS.get(kind, ()), "ad_fee_pct")
    given = {field: card[field] for field in fields if card.get(field) is not None}
    if kind != "product":
        return prova.max_cost(kind, market=card.get("market") or "", **given)
    most = prova.max_cost(kind, market=card.get("market") or "", **{**costs(card), **given})
    return {**most, "price": card["price"], "vat_pct": costs(card)["vat_pct"], "parts": _parts(card, most),
            "unsaid": [field for field in ("shipping_cost", "payment_fee_pct", "return_rate_pct") if card.get(field) is None]}


def test_plan(card: dict, known: dict | None = None) -> dict:
    """The plan of the next test for a card. ``known`` is what earlier tests taught (``quaderno.learned``)."""
    known = known or prova.calibrate([])
    cost = result_cost(card)["max_cost"]
    budget = card.get("test_budget") or cost * prova.STOP_AT * 5
    return prova.plan(cost, budget, card.get("make_cost") or 0, card.get("follow"),
                      known["mean"], known["spread"], known["own_data"], known["weight"])


test_plan.__test__ = False        # not a test, whatever pytest makes of the name


def load(directory: Path | None = None) -> dict | None:
    """The saved card, or None when it is missing or no longer valid."""
    try:
        card, errors = clean(json.loads(_path(directory).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return None
    return None if errors else card


def save(data: dict, directory: Path | None = None) -> tuple[dict, dict]:
    """Validate and store the card. Nothing is written when there are errors."""
    card, errors = clean(data)
    if not errors:
        path = _path(directory)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(card, ensure_ascii=False, indent=1), encoding="utf-8")
    return card, errors
