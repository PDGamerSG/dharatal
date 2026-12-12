"""Chainage parsing and formatting.

Chainages are held everywhere as metres (float). Indian highway documents
write them as ``45+200`` (km + m), ``Km 45.200`` or occasionally as a bare
number of metres.
"""

from __future__ import annotations

import re

_PLUS = re.compile(r"(\d{1,4})\s*\+\s*(\d{1,3}(?:\.\d+)?)")
_NUM = re.compile(r"-?\d+(?:\.\d+)?")


def parse_chainage(text: object, plain_unit: str = "km") -> float | None:
    """Return the chainage in metres, or ``None`` when the text has none.

    ``plain_unit`` says how to read a bare number such as ``45.2``: as
    kilometres (the default) or as metres. Bare integers of 1000 or more are
    always read as metres, because no National Highway is 1000 km of one
    package.
    """
    if text is None:
        return None
    if isinstance(text, (int, float)):
        value = float(text)
        if plain_unit == "m" or value >= 1000:
            return value
        return value * 1000.0
    s = str(text).replace(",", "").strip()
    if not s:
        return None
    m = _PLUS.search(s)
    if m:
        return int(m.group(1)) * 1000.0 + float(m.group(2))
    m = _NUM.search(s)
    if not m:
        return None
    value = float(m.group(0))
    if value < 0:
        return None
    if plain_unit == "m" or (value >= 1000 and "." not in m.group(0)):
        return value
    return value * 1000.0


def parse_chainage_range(text: object) -> tuple[float, float] | None:
    """Parse ``12+300 to 14+850`` style ranges."""
    if text is None:
        return None
    found = _PLUS.findall(str(text))
    if len(found) >= 2:
        a = int(found[0][0]) * 1000.0 + float(found[0][1])
        b = int(found[1][0]) * 1000.0 + float(found[1][1])
        return (a, b)
    return None


def format_chainage(metres: float | None) -> str:
    """``45200.0`` -> ``45+200``."""
    if metres is None:
        return "-"
    sign = "-" if metres < 0 else ""
    whole = round(abs(metres), 2)
    km, rest = divmod(whole, 1000)
    km, rest = int(km), round(rest, 2)
    if rest >= 1000:
        km, rest = km + 1, 0.0
    if abs(rest - round(rest)) < 0.005:
        return f"{sign}{km}+{int(round(rest)):03d}"
    return f"{sign}{km}+{rest:06.2f}"


def parse_number(text: object) -> float | None:
    """Parse ``1,23,456.50`` / ``7.0 m`` / ``(120)`` into a float."""
    if text is None:
        return None
    if isinstance(text, bool):
        return None
    if isinstance(text, (int, float)):
        return float(text)
    s = str(text).replace(",", "").replace("₹", "").strip()
    if not s:
        return None
    m = _NUM.search(s)
    if not m:
        return None
    try:
        return float(m.group(0))
    except ValueError:
        return None
