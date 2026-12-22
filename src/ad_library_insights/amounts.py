"""One reader for every figure a person types or a file holds.

"3.000" is three thousand in Italian and "3,000" is three thousand in English. A separator followed
by exactly three digits is therefore always a thousands separator: nobody writes money or a
percentage with three decimals. "0.125" stays a decimal, because no grouping starts with a zero.
"""
from __future__ import annotations

import math
import re

_MONEY = re.compile(r"[€$£%]|\b(?:euros?|eur|usd|gbp)\b", re.I)
_GROUPED = {mark: re.compile(rf"[1-9]\d{{0,2}}(?:{re.escape(mark)}\d{{3}})+") for mark in ".,"}


def read(value) -> float | None:
    """The number in ``value``, or None when it cannot be read with certainty."""
    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value) if math.isfinite(value) else None
    text = re.sub(r"[\s'’]", "", _MONEY.sub(" ", str(value))).replace("−", "-")
    sign, text = (-1, text[1:]) if text.startswith("-") else (1, text)
    if not re.fullmatch(r"\d+(?:[.,]\d+)*|[.,]\d+", text):
        return None
    if "." in text and "," in text:
        point = "," if text.rfind(",") > text.rfind(".") else "."
        whole, _, rest = text.rpartition(point)
        if not _GROUPED["." if point == "," else ","].fullmatch(whole):
            return None
        text = f"{re.sub(r'[.,]', '', whole)}.{rest}"
    else:
        mark = "," if "," in text else "."
        if _GROUPED[mark].fullmatch(text):
            text = text.replace(mark, "")
        elif text.count(mark) > 1:
            return None
        text = text.replace(",", ".")
    return sign * float(text)
