"""Whether the project needs prior environmental clearance, and whether the DPR says so.

Item 7(f) of the Schedule to the EIA Notification, 2006, as substituted by
S.O. 2559(E) of 22.08.2013, covers the "expansion of National Highways greater
than 100 km involving additional right of way or land acquisition greater than
40 meters on existing alignments and 60 meters on realignments or by passes".
Such a project needs prior environmental clearance (category A). The Supreme
Court (NHAI v. M. Hasina Begum, 19.01.2021) held that the length is the
project's, so a corridor split into packages under 100 km is still covered.
"""

from __future__ import annotations

import re

from ..models import Record, Requirement
from .base import ReviewContext, ev, fmt, km
from .clearances import _pages, _searched
from .crossdoc import _majority_param
from .land import _additional, _interval

LENGTH_KM = 100.0
EXISTING_M, REALIGNED_M = 40.0, 60.0
EC_TEXT = re.compile(
    r"environment(?:al)?\s+clearances?|prior\s+environmental|\bMoE(?:F|FCC|F&CC)\b|\bEIA\s+notification|\bparivesh\b|"
    r"\bSEIAA\b|expert\s+appraisal\s+committee", re.I)
EC_SHORT = re.compile(r"\bEC\b")
REALIGNED = re.compile(r"by[\s-]*pass|re[\s-]*align|green[\s-]*field|new\s+alignment", re.I)

REQUIREMENT = Requirement(
    ref="EIA Notification, 2006 (S.O. 1533(E)), Schedule item 7(f), as amended by S.O. 2559(E) of 22.08.2013",
    text=("Expansion of a National Highway longer than 100 km that needs additional right of way or land acquisition of "
          "more than 40 m on the existing alignment, or more than 60 m on realignments or bypasses, needs prior "
          "environmental clearance (category A). Splitting the project into packages under 100 km does not remove it."),
    basis="code", status="cross_checked")


def _realigned(ctx: ReviewContext, row: Record, bypasses: list[tuple[float, float]]) -> bool:
    if REALIGNED.search(f"{row.src().caption or ''} {row.src().snippet or ''}"):
        return True
    bounds = _interval(ctx, row)
    return bool(bounds) and any(a < bounds[1] and b > bounds[0] for a, b in bypasses)


def environmental_clearance(ctx: ReviewContext) -> None:
    run = ctx.start("EN-01", "Prior environmental clearance is addressed where the EIA Notification requires it", "code")
    stated = _majority_param(ctx, "project_length_km")
    length = stated[0] if stated else (float(ctx.particulars["length_km"]) if ctx.particulars.get("length_km") else None)
    corridor = max((r for r in ctx.of_kind("param") if r.get("name") == "corridor_length_km"),
                   key=lambda r: r.get("value"), default=None)
    if length is None and corridor is None:
        run.skipped_reason = "Project length not stated."
        return
    run.examined += 1
    governing = max(v for v in (length, corridor.get("value") if corridor else None) if v is not None)
    if governing <= LENGTH_KM:
        return
    whole = corridor is not None and corridor.get("value") == governing and (length is None or length < governing)

    pages = _pages(ctx.docs)
    if any(EC_TEXT.search(t) or EC_SHORT.search(t) for _, t in pages):
        return  # the DPR discusses environmental clearance

    bypasses = [b for s in ctx.of_kind("segment") if s.group == "bypass" and (b := _interval(ctx, s))]
    widths = []
    for row in ctx.of_kind("row"):
        width = _additional(row)
        if width is None:
            continue
        run.examined += 1
        limit = REALIGNED_M if _realigned(ctx, row, bypasses) else EXISTING_M
        widths.append((width, limit, row))
    over = [w for w in widths if w[0] > w[1]]

    evidence = []
    if whole:
        evidence.append(ev("Length of the whole corridor", corridor, "value", f"{fmt(governing, 3)} km"))
    if stated:
        evidence.append(ev("Project length", stated[1], "value", f"{fmt(stated[0], 3)} km"))
    what = (f"a package of a {fmt(governing, 3)} km corridor" if whole else f"a {fmt(governing, 3)} km highway expansion")
    if over:
        width, limit, row = max(over, key=lambda w: w[0] - w[1])
        bounds = _interval(ctx, row)
        evidence += [ev("Additional land width", row, "additional_width_m", f"{fmt(width)} m")] + \
                    [ev("Additional land width", r, "additional_width_m", f"{fmt(w)} m") for w, _, r in over if r is not row][:3]
        evidence.append(_searched(pages, "environmental clearance") if pages else None)
        where = f" from {km(bounds[0])} to {km(bounds[1])}" if bounds else ""
        ctx.flag(
            run, key=["ec", round(governing, 3), len(over)], severity="major",
            title=(f"No prior environmental clearance is discussed for {what} that adds "
                   f"{fmt(width)} m of right of way{where}"),
            detail=(f"The project is longer than {fmt(LENGTH_KM)} km and {len(over)} of {len(widths)} stretches of the land "
                    f"schedule add more than {fmt(EXISTING_M)} m of right of way on the existing alignment or "
                    f"{fmt(REALIGNED_M)} m on a realignment or bypass. Such an expansion needs prior environmental "
                    "clearance (category A) before work starts. The readable text of the DPR does not mention "
                    "environmental clearance, the EIA Notification or MoEF&CC."),
            evidence=[e for e in evidence if e is not None], requirement=REQUIREMENT,
            action=("State the environmental clearance status: the Form-1 and terms of reference, the EIA and public "
                    "hearing, and the expected date of clearance. Allow for it in the project schedule."),
            subject="Prior environmental clearance", chainage=bounds[0] if bounds else None,
        )
    elif not widths:
        if pages:
            evidence.append(_searched(pages, "environmental clearance"))
        ctx.flag(
            run, key=["ec-widths", round(governing, 3)], severity="advisory",
            title=f"No land widths to decide whether {what} needs prior environmental clearance",
            detail=(f"The project is longer than {fmt(LENGTH_KM)} km. Prior environmental clearance is needed if it adds "
                    f"more than {fmt(EXISTING_M)} m of right of way on the existing alignment or {fmt(REALIGNED_M)} m on "
                    "a realignment or bypass. No additional land widths were read, and the DPR does not mention "
                    "environmental clearance."),
            evidence=evidence, requirement=REQUIREMENT, confidence=0.6,
            action="Give the additional land width of each stretch and state whether prior environmental clearance is needed.",
            subject="Prior environmental clearance",
        )


ALL = [environmental_clearance]
