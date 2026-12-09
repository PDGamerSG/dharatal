"""Quantity take-off: the pavement quantities of the BOQ against the pavement design and the road.

A pavement layer is a slab: its volume is its area times its thickness. So the
BOQ quantity of each layer, divided by the layer's design thickness, gives the
area of pavement that layer covers. Layers of one pavement must cover the same
area (bituminous layers) or a wider one (the base below), and the main
carriageway's area must fit the length and lane count of the road. A take-off
error leaves quantity x rate intact, so the amount column does not show it.

Real estimates split the pavement over several abstracts (main carriageway,
service roads, junctions), and a DPR can carry several pavement designs. So the
BOQ items are grouped by sheet (or table), and each group is read with the
pavement composition table that covers most of its layers, preferring the
pavement design report. Findings that rest on that choice say so.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from ..models import Record
from .base import ReviewContext, arithmetic, consistency, ev, fmt

# Layer families, top to bottom.
FAMILIES: list[tuple[str, str, re.Pattern]] = [
    ("BC", "Bituminous Concrete", re.compile(r"\bBC\b|bituminous\s+concrete", re.I)),
    ("SDBC", "Semi-Dense Bituminous Concrete", re.compile(r"\bSDBC\b|semi[-\s]*dense\s+bituminous", re.I)),
    ("DBM", "Dense Bituminous Macadam", re.compile(r"\bDBM\b|dense\s+(?:graded\s+)?bituminous\s+macadam", re.I)),
    ("BM", "Bituminous Macadam", re.compile(r"\bBM\b|bituminous\s+macadam", re.I)),
    ("WMM", "Wet Mix Macadam", re.compile(r"\bWMM\b|wet\s+mix\s+macadam", re.I)),
    ("CTB", "Cement Treated Base", re.compile(r"\bCTB\b|cement\s+treated\s+base", re.I)),
    ("GSB", "Granular Sub-Base", re.compile(r"\bGSB\b|granular\s+sub[-\s]*base", re.I)),
    ("CTSB", "Cement Treated Sub-Base", re.compile(r"\bCTSB\b|cement\s+treated\s+sub[-\s]*base", re.I)),
]
BITUMINOUS = {"BC", "SDBC", "DBM", "BM"}
SURFACE = {"BC", "SDBC"}
BINDER = {"DBM", "BM"}
ORDER = [f[0] for f in FAMILIES]
_MM = re.compile(r"(\d+(?:\.\d+)?)\s*mm\b", re.I)
_CUM = re.compile(r"^\s*(cum|cu\.?\s*m|m3|m³|cubic\s*met(?:re|er)s?)\s*$", re.I)
# A unit named in the description itself, such as "(sqm)" or "per tonne".
_OTHER_UNIT = re.compile(r"\(\s*(?:sqm|sq\.?\s*m|m2|m²|tonnes?|MT)\s*\)|\bper\s+(?:sqm|sq\.?\s*m|m2|tonnes?|MT)\b", re.I)
_PRIME = re.compile(r"prime\s+coat", re.I)
_EXCLUDE = re.compile(
    r"dismantl|scarif|remov|profile\s+correct|repair|patch|overlay|milling|recycl|renewal|"
    r"footpath|foot\s+path|separator|median|kerb|drain|filter|back[\s-]*fill|parking|crash|bus\s+bay|toll",
    re.I,
)
DOC_PREFERENCE = ["pavement_report", "schedule_b", "main_report"]

# Paved width of the main carriageways and paved shoulders, in metres, that a road of this many lanes can have.
WIDTH_RANGE = {2: (7.0, 14.0), 4: (14.0, 27.0), 6: (21.0, 36.0), 8: (28.0, 45.0)}
SAME_AREA_MINOR = 0.10
SAME_AREA_MAJOR = 0.20


def family(text: str) -> str | None:
    for code, _, pattern in FAMILIES:
        if pattern.search(text):
            return code
    return None


def _label(code: str) -> str:
    return next(f"{name} ({c})" for c, name, _ in FAMILIES if c == code)


@dataclass
class DesignSet:
    """One pavement composition table: thickness in mm of each layer family."""

    rec_by_family: dict[str, Record]
    doc_kind: str
    where: str

    def mm(self, code: str) -> float:
        return float(self.rec_by_family[code].get("thickness"))


@dataclass
class Group:
    """The pavement items of one abstract (a sheet, or a table of a PDF estimate)."""

    name: str
    items: dict[str, Record] = field(default_factory=dict)
    prime: Record | None = None
    design: DesignSet | None = None
    ambiguous: bool = False

    def thickness(self, code: str) -> tuple[float | None, Record | None]:
        if self.design and code in self.design.rec_by_family:
            return self.design.mm(code), self.design.rec_by_family[code]
        m = _MM.search(str(self.items[code].get("description") or ""))
        return (float(m.group(1)), None) if m else (None, None)

    def areas(self) -> list[tuple[str, float, Record, float]]:
        out = []
        for code in ORDER:
            if code not in self.items:
                continue
            mm, _ = self.thickness(code)
            if mm:
                out.append((code, float(self.items[code].get("quantity")) / (mm / 1000.0), self.items[code], mm))
        return out


def _design_sets(ctx: ReviewContext) -> list[DesignSet]:
    tables: dict[tuple[str, int], DesignSet] = {}
    for r in ctx.of_kind("layer"):
        code = family(str(r.get("layer") or ""))
        t = r.get("thickness")
        if not code or not isinstance(t, (int, float)) or not 10 <= t <= 1000:
            continue
        key = (r.doc_id, r.ltable if r.ltable is not None else r.table)
        s = tables.setdefault(key, DesignSet({}, r.doc_kind or "", f"{r.doc_name}, table {key[1]}"))
        s.rec_by_family.setdefault(code, r)
    return list(tables.values())


def _is_cubic(rec: Record) -> bool:
    unit = str(rec.get("unit") or "")
    if unit:
        return bool(_CUM.match(unit))
    # Without a unit column the measure of a pavement layer is taken as cubic metres (MoRTH measures these
    # layers by volume), unless the description names another unit.
    return not _OTHER_UNIT.search(str(rec.get("description") or ""))


def groups(ctx: ReviewContext) -> list[Group]:
    found: dict[str, Group] = {}
    for r in ctx.of_kind("boq"):
        desc = str(r.get("description") or "")
        q = r.get("quantity")
        if not desc or not isinstance(q, (int, float)) or q <= 0 or _EXCLUDE.search(desc):
            continue
        src = r.src("description")
        name = f"{r.doc_name}, sheet {src.sheet}" if src.sheet else f"{r.doc_name}, table {r.ltable or r.table}"
        g = found.setdefault(name, Group(name))
        if _PRIME.search(desc):
            if g.prime is None and not _CUM.match(str(r.get("unit") or "")):
                g.prime = r
            continue
        code = family(desc)
        if code and code not in g.items and _is_cubic(r):
            g.items[code] = r
    sets = _design_sets(ctx)
    out = []
    for g in found.values():
        if not g.items:
            continue
        if sets:
            def score(s: DesignSet) -> tuple[int, int]:
                rank = DOC_PREFERENCE.index(s.doc_kind) if s.doc_kind in DOC_PREFERENCE else len(DOC_PREFERENCE)
                return (len(set(s.rec_by_family) & set(g.items)), -rank)

            ranked = sorted(sets, key=score, reverse=True)
            if score(ranked[0])[0] > 0:
                g.design = ranked[0]
                # Another table covers as many layers with other thicknesses: the choice is a judgement.
                g.ambiguous = any(
                    score(s)[0] == score(ranked[0])[0]
                    and any(c in s.rec_by_family and abs(s.mm(c) - g.design.mm(c)) > 0.5 for c in g.items if c in g.design.rec_by_family)
                    for s in ranked[1:]
                )
        out.append(g)
    return out


def thickness_in_boq(ctx: ReviewContext) -> None:
    run = ctx.start("QT-01", "BOQ layer thickness equals the pavement design", "cross_document")
    for g in groups(ctx):
        if g.design is None:
            continue
        for code, item in g.items.items():
            m = _MM.search(str(item.get("description") or ""))
            if not m or code not in g.design.rec_by_family:
                continue
            run.examined += 1
            stated, layer = float(m.group(1)), g.design.rec_by_family[code]
            designed = g.design.mm(code)
            if abs(stated - designed) < 0.5:
                continue
            others = sorted({s.mm(code) for s in _design_sets(ctx) if code in s.rec_by_family})
            if stated in others and g.ambiguous:
                continue  # the BOQ follows another pavement design of the DPR
            ctx.flag(
                run,
                key=[g.name, code, stated, designed],
                severity="major",
                title=f"BOQ describes {_label(code)} as {fmt(stated)} mm; the pavement design gives {fmt(designed)} mm.",
                detail=(
                    f"The BOQ item reads \"{str(item.get('description'))[:90]}\". {g.design.where} gives {fmt(designed)} mm for the "
                    f"same layer. The quantity, the rate analysis and the specification must follow one thickness."
                ),
                evidence=[ev("BOQ item", item, "description"), ev("Design thickness", layer, "thickness")],
                requirement=consistency("A layer has one thickness in the pavement design, the BOQ and the drawings."),
                action="Confirm the design thickness, then correct the BOQ description and recompute the quantity.",
                subject=f"{code} thickness",
            )


def area_consistency(ctx: ReviewContext) -> None:
    run = ctx.start("QT-02", "Layer quantities imply one paved area", "arithmetic")
    for g in groups(ctx):
        areas = g.areas()
        basis = f" at the thicknesses of {g.design.where}" if g.design else ""
        for upper, lower in zip(areas, areas[1:]):
            (cu, au, ru, tu), (cl, al, rl, tl) = upper, lower
            run.examined += 1
            if cu in BITUMINOUS and cl in BITUMINOUS:
                off = abs(al - au) / max(au, al, 1.0)
                if off <= SAME_AREA_MINOR:
                    continue
                severity = "major" if off > SAME_AREA_MAJOR and not g.ambiguous else "minor"
                problem = f"{fmt(off * 100, 1)}% apart; the bituminous layers of one carriageway have the same width"
                action = "Recompute both quantities from the cross-section widths and lengths, then correct the BOQ and the abstract of cost."
            else:
                if al >= au * (1 - SAME_AREA_MAJOR):
                    continue
                off = (au - al) / max(au, 1.0)
                severity = "advisory"
                problem = f"the lower layer covers {fmt(off * 100, 1)}% less than the layer it carries"
                action = "Confirm whether the existing base is retained under this layer; if not, correct the quantity of the lower layer."
            ctx.flag(
                run,
                key=[g.name, cu, cl],
                severity=severity,
                title=f"{cu} and {cl} quantities imply different pavement areas: {fmt(round(au))} sqm and {fmt(round(al))} sqm.",
                detail=(
                    f"In {g.name}: {_label(cu)} {fmt(ru.get('quantity'))} cum at {fmt(tu)} mm covers {fmt(round(au))} sqm; "
                    f"{_label(cl)} {fmt(rl.get('quantity'))} cum at {fmt(tl)} mm covers {fmt(round(al))} sqm{basis}. "
                    f"The areas are {problem}."
                    + (" Another pavement design of the DPR gives other thicknesses for these layers." if g.ambiguous else "")
                ),
                evidence=[ev(f"{cu} quantity", ru, "quantity"), ev(f"{cl} quantity", rl, "quantity")],
                requirement=arithmetic("Quantity of a pavement layer = area x thickness; layers of one pavement cover the same area or, below, a wider one."),
                action=action,
                subject=f"{cu}/{cl} areas",
                confidence=0.7 if g.ambiguous else 0.9,
            )


def prime_coat(ctx: ReviewContext) -> None:
    run = ctx.start("QT-03", "Prime coat area equals the base it seals", "arithmetic")
    for g in groups(ctx):
        areas = {code: (area, rec) for code, area, rec, _ in g.areas()}
        base = next((c for c in ("WMM", "CTB") if c in areas), None)
        if g.prime is None or base is None:
            continue
        run.examined += 1
        area, rec = areas[base]
        stated = float(g.prime.get("quantity"))
        off = (stated - area) / max(area, 1.0)
        if abs(off) <= 0.10:
            continue
        ctx.flag(
            run,
            key=[g.name, base],
            severity="minor",
            title=f"Prime coat of {fmt(stated)} sqm against {fmt(round(area))} sqm of {base} it seals.",
            detail=(
                f"In {g.name} the prime coat is laid over the granular base. The {base} quantity implies {fmt(round(area))} sqm "
                f"of base; the prime coat item is {fmt(abs(off) * 100, 1)}% {'more' if off > 0 else 'less'}."
            ),
            evidence=[ev("Prime coat", g.prime, "quantity"), ev(f"{base} quantity", rec, "quantity")],
            requirement=arithmetic("Prime coat area = area of the granular base it is applied to."),
            action="Recompute the prime coat area from the base area.",
            subject="Prime coat area",
        )


def paved_width(ctx: ReviewContext) -> None:
    """Only the largest group (the main carriageway) is held to the road's length and lanes."""
    run = ctx.start("QT-04", "Pavement quantity fits the road's length and lanes", "arithmetic")
    start, end = ctx.limits("design")
    try:
        lanes = int(ctx.particulars.get("lanes"))
    except (TypeError, ValueError):
        return
    if start is None or end is None or end - start < 1000 or lanes not in WIDTH_RANGE:
        return
    candidates = [(a, code, rec, mm, g) for g in groups(ctx) for code, a, rec, mm in g.areas() if code in BITUMINOUS]
    if not candidates:
        return
    main = max(candidates, key=lambda c: c[0])[4]
    length = end - start
    low, high = WIDTH_RANGE[lanes]
    for code, area, rec, mm in main.areas():
        if code not in BITUMINOUS:
            continue
        run.examined += 1
        width = area / length
        if low * 0.95 <= width <= high * 1.05:
            continue
        ctx.flag(
            run,
            key=[code, lanes],
            severity="major",
            title=f"{code} quantity covers a paved width of {fmt(width, 1)} m over {fmt(length / 1000, 2)} km of a {lanes}-lane road.",
            detail=(
                f"{fmt(rec.get('quantity'))} cum of {_label(code)} at {fmt(mm)} mm covers {fmt(round(area))} sqm. Spread over the "
                f"project length of {fmt(length / 1000, 2)} km that is {fmt(width, 1)} m wide. A {lanes}-lane road with paved "
                f"shoulders is paved {fmt(low)} m to {fmt(high)} m wide."
            ),
            evidence=[ev(f"{code} quantity", rec, "quantity")],
            requirement=arithmetic("Pavement area = length x paved width of the cross-sections."),
            action="Check the take-off of this layer against the typical cross-sections and their lengths.",
            subject=f"{code} paved width",
            confidence=0.8,
        )


ALL = [thickness_in_boq, area_consistency, prime_coat, paved_width]


def summary(ctx: ReviewContext) -> list[dict[str, Any]]:
    """The take-off as a table for the result: per abstract, the thickness, quantity, area and width of each layer."""
    start, end = ctx.limits("design")
    length = (end - start) if start is not None and end is not None and end > start else None
    rows = []
    for g in groups(ctx):
        for code, area, rec, mm in g.areas():
            rows.append({
                "group": g.name, "layer": code, "label": _label(code), "thickness_mm": mm,
                "thickness_from": g.design.where if g.design and code in g.design.rec_by_family else "BOQ description",
                "quantity_cum": float(rec.get("quantity")), "area_sqm": round(area),
                "width_m": round(area / length, 2) if length else None,
            })
    return rows
