"""What an omitted structure would cost, at the DPR's own rates.

A crossing on the ground with no structure in the DPR (GT-01, GT-02) becomes a
change of scope if it is found during construction. This module prices the
omission from the DPR's own estimate, so that the officer sees its weight:

- a culvert item priced per number gives its rate;
- a bridge item priced per square metre of deck gives a typical bridge: the BOQ
  quantity divided by the number of such bridges the schedules list, times the rate.

A stream may need a pipe culvert or a bridge, so the cost is a range from the
cheapest to the dearest structure that would serve. Nothing is priced when the
estimate has no item for it. Every figure names the BOQ item it comes from.
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Any

from .checks.base import ReviewContext, fmt
from .models import Observation

ITEMS: dict[str, re.Pattern] = {
    "pipe_culvert": re.compile(r"pipe\s+culverts?", re.I),
    "box_culvert": re.compile(r"box\s+culverts?", re.I),
    "minor_bridge": re.compile(r"minor\s+bridges?", re.I),
    "major_bridge": re.compile(r"major\s+bridges?", re.I),
    "rob": re.compile(r"\bROBs?\b|road\s+over\s+(rail(way)?\s+)?bridge", re.I),
    "rub": re.compile(r"\bRUBs?\b|road\s+under\s+(rail(way)?\s+)?bridge", re.I),
}
LABEL = {"pipe_culvert": "pipe culvert", "box_culvert": "box culvert", "minor_bridge": "minor bridge",
         "major_bridge": "major bridge", "rob": "ROB", "rub": "RUB"}
# What could serve each crossing, cheapest first.
SERVES = {
    "drain": ["pipe_culvert", "box_culvert"],
    "stream": ["pipe_culvert", "box_culvert", "minor_bridge"],
    "canal": ["box_culvert", "minor_bridge"],
    "river": ["minor_bridge", "major_bridge"],
    "railway": ["rub", "rob"],
}
_SUBTYPE = re.compile(r"\b(river|canal|stream|drain)\s+crossing|\b(railway)\s+crossing", re.I)
_NOS = re.compile(r"^\s*(nos?\.?|numbers?|each|no\.)\s*$", re.I)
_SQM = re.compile(r"^\s*(sqm|sq\.?\s*m|m2|m²)\s*$", re.I)


def unit_costs(ctx: ReviewContext) -> dict[str, dict[str, Any]]:
    """Cost of one structure of each kind from the BOQ, with the item it rests on."""
    listed = Counter(e["type"] for e in ctx.entities if e.get("scope") != "existing")
    out: dict[str, dict[str, Any]] = {}
    for r in ctx.of_kind("boq"):
        desc = str(r.get("description") or "")
        rate, qty = r.get("rate"), r.get("quantity")
        if not isinstance(rate, (int, float)) or rate <= 0:
            continue
        unit = str(r.get("unit") or "")
        for kind, pattern in ITEMS.items():
            if kind in out or not pattern.search(desc) or re.search(r"dismantl|widen|repair|rehabilit", desc, re.I):
                continue
            src = r.src("rate")
            basis = {"item": desc[:100], "rate": rate, "unit": unit, "doc_name": r.doc_name, "sheet": src.sheet, "page": src.page,
                     "row": r.row}
            if _NOS.match(unit):
                out[kind] = {"cost": float(rate), **basis, "how": f"rate per number {fmt(rate)}"}
            elif _SQM.match(unit) and isinstance(qty, (int, float)) and qty > 0 and listed.get(kind):
                deck = qty / listed[kind]
                out[kind] = {"cost": deck * rate, **basis, "deck_sqm": round(deck, 1),
                             "how": f"{fmt(qty)} sqm for {listed[kind]} {LABEL[kind]}s listed, {fmt(deck, 1)} sqm each, at {fmt(rate)} per sqm"}
    return out


def crore(value: float) -> str:
    return f"₹ {value / 1e7:,.2f} crore"


def annotate(ctx: ReviewContext) -> dict[str, Any] | None:
    """Add the cost of the omission to each GT-01 and GT-02 observation. Returns the total for the summary."""
    costs = unit_costs(ctx)
    if not costs:
        return None
    low = high = 0.0
    priced = 0
    for o in ctx.observations:
        if o.check_id not in ("GT-01", "GT-02"):
            continue
        m = _SUBTYPE.search(o.title)
        if not m:
            continue
        subtype = (m.group(1) or m.group(2)).lower()
        options = [k for k in SERVES.get(subtype, []) if k in costs]
        if not options:
            continue
        cheap = min(options, key=lambda k: costs[k]["cost"])
        dear = max(options, key=lambda k: costs[k]["cost"])
        _attach(o, costs, cheap, dear)
        low += costs[cheap]["cost"]
        high += costs[dear]["cost"]
        priced += 1
    if not priced:
        return None
    return {"crossings": priced, "low": round(low), "high": round(high)}


def _attach(o: Observation, costs: dict[str, dict[str, Any]], cheap: str, dear: str) -> None:
    a, b = costs[cheap], costs[dear]
    o.cost = {
        "low": round(a["cost"]), "high": round(b["cost"]),
        "options": [{"structure": LABEL[k], **{x: costs[k][x] for x in ("cost", "item", "rate", "unit", "how", "doc_name", "sheet", "page")}}
                    for k in dict.fromkeys([cheap, dear])],
    }
    if cheap == dear:
        text = f"At the DPR's own rates a {LABEL[cheap]} here costs about {crore(a['cost'])} ({a['how']})."
    else:
        text = (f"At the DPR's own rates the structure costs about {crore(a['cost'])} as a {LABEL[cheap]} to "
                f"{crore(b['cost'])} as a {LABEL[dear]}; found during construction it becomes a change of scope.")
    o.detail = f"{o.detail} {text}"


def estimate_total(ctx: ReviewContext) -> dict[str, Any] | None:
    """The DPR's estimated civil cost: the sum of the BOQ item amounts (totals excluded), in rupees."""
    from .checks.arithmetic import _scale

    amount, items = 0.0, 0
    seen: set[tuple[str, str]] = set()
    for r in ctx.of_kind("boq"):
        a = r.get("amount")
        if not isinstance(a, (int, float)) or a <= 0:
            continue
        key = (r.doc_id, str(r.get("item_no") or r.get("sl") or "") + "|" + str(r.get("description") or "")[:60] + f"|{a}")
        if key in seen:  # the same item printed in two tables of one document
            continue
        seen.add(key)
        amount += a * _scale(r, "amount")
        items += 1
    return {"amount": round(amount), "items": items} if items else None
