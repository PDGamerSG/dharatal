"""The vertical profile: can a driver see far enough to stop over a crest?

A crest vertical curve must be long enough that a driver whose eye is 1.2 m above
the road sees an object 0.15 m high at the stopping sight distance. IRC:SP:23-1983
gives the minimum length for an algebraic difference of grades N (as a fraction)
and a sight distance S:

    L = N x S^2 / 4.4         when S is shorter than L
    L = 2 S - 4.4 / N         when S is longer than L

IRC:SP:84-2019 (Table 2.7) sets the stopping sight distance: 180 m at 100 km/h
and 130 m at 80 km/h.
"""

from __future__ import annotations

from ..models import Requirement
from .base import ReviewContext, ev, fmt, km
from .crossdoc import _majority_param

SSD_M = {100: 180, 80: 130, 60: 90, 40: 45}  # IRC:SP:84-2019 Table 2.7, safe stopping sight distance


def crest_length(a_pct: float, ssd: float) -> float:
    """Minimum length of a crest curve for the stopping sight distance."""
    n = a_pct / 100.0
    if n <= 0:
        return 0.0
    long_curve = n * ssd * ssd / 4.4
    return long_curve if long_curve >= ssd else max(0.0, 2 * ssd - 4.4 / n)


def _speed(ctx: ReviewContext, rec) -> float | None:
    for attr in ("design_speed", "speed"):
        if rec.get(attr):
            return float(rec.get(attr))
    stated = _majority_param(ctx, "design_speed_kmph")
    if stated:
        return stated[0]
    return 100.0 if ctx.particulars.get("terrain", "plain_rolling") == "plain_rolling" else None


def crest_sight_distance(ctx: ReviewContext) -> None:
    run = ctx.start("GEO-11", "Crest vertical curve long enough for the stopping sight distance", "code")
    for rec in ctx.of_kind("vcurve"):
        g1, g2, length = rec.get("grade_in"), rec.get("grade_out"), rec.get("curve_length")
        if g1 is None or g2 is None or not length:
            continue
        if g1 <= g2:
            continue  # a sag curve: headlight distance governs, not tested here
        speed = _speed(ctx, rec)
        ssd = SSD_M.get(int(speed)) if speed else None
        if ssd is None:
            continue
        run.examined += 1
        a = g1 - g2
        need = crest_length(a, ssd)
        if length + 0.5 >= need:
            continue
        at = ctx.pos(rec, "design")
        ctx.flag(
            run,
            key=["crest", round(at or 0, -1), round(length), round(a, 2)],
            severity="major",
            title=(f"Crest curve of {fmt(length)} m at {km(at)} is shorter than the {fmt(round(need))} m "
                   f"needed to see {ssd} m ahead at {fmt(speed)} km/h"),
            detail=(f"The grade changes from {g1:g}% to {g2:g}%, an algebraic difference of {round(a, 2):g}%. "
                    f"A driver must see an object 0.15 m high at the stopping sight distance of {ssd} m. "
                    f"That needs a curve of at least {fmt(round(need))} m (L = N × S² / 4.4); the profile provides {fmt(length)} m."),
            evidence=[ev("Vertical curve as printed", rec), ev("Curve length", rec, "curve_length", f"{fmt(length)} m")],
            requirement=Requirement(
                ref="IRC:SP:84-2019, Table 2.7 (sight distance); IRC:SP:23-1983 (length of crest vertical curves)",
                text=f"Stopping sight distance {ssd} m at {fmt(speed)} km/h. Minimum crest length L = N S² / 4.4 when S < L, "
                     "and 2S - 4.4 / N when S > L.",
                basis="code", status="to_verify",
            ),
            action="Lengthen the crest curve, or flatten the grades, so that the stopping sight distance is available. Revise the profile drawing.",
            subject=f"Crest curve at {km(at)}",
            chainage=at,
        )


MIN_GRADE_SPACING_M = 150.0  # IRC:SP:84-2019 clause 2.9.6.1


def grade_change_spacing(ctx: ReviewContext) -> None:
    """IRC:SP:84-2019 clause 2.9.6.1: no grade change within 150 m of the last one."""
    run = ctx.start("GEO-12", "Grade changes are at least 150 m apart", "code")
    seen: set[tuple[int, int]] = set()
    # The gradient schedule: a stretch at one grade shorter than 150 m between two changes.
    rows = sorted((r for r in ctx.of_kind("gradient") if r.get("ch_from") is not None and r.get("ch_to") is not None),
                  key=lambda r: (r.doc_id, r.get("ch_from")))
    for prev, cur, nxt in zip(rows, rows[1:], rows[2:]):
        if not (prev.doc_id == cur.doc_id == nxt.doc_id):
            continue
        g0, g1, g2 = prev.get("gradient"), cur.get("gradient"), nxt.get("gradient")
        if None in (g0, g1, g2):
            continue
        run.examined += 1
        a, b = ctx.pos(cur, "design", "ch_from"), ctx.pos(cur, "design", "ch_to")
        if a is None or b is None or b - a >= MIN_GRADE_SPACING_M or g0 == g1 or g1 == g2:
            continue
        seen.add((round(a), round(b)))
        _flag_spacing(ctx, run, a, b, [ev("Short stretch", cur), ev("Grade before", prev, "gradient"), ev("Grade after", nxt, "gradient")],
                      f"The profile changes grade at {km(a)} ({g0:g}% to {g1:g}%) and again at {km(b)} ({g1:g}% to {g2:g}%).")
    # The vertical curve report: two intersection points closer than 150 m.
    vips = sorted((r for r in ctx.of_kind("vcurve") if r.get("chainage") is not None), key=lambda r: (r.doc_id, r.get("chainage")))
    for p, q in zip(vips, vips[1:]):
        if p.doc_id != q.doc_id:
            continue
        run.examined += 1
        a, b = ctx.pos(p, "design"), ctx.pos(q, "design")
        if a is None or b is None or b - a >= MIN_GRADE_SPACING_M or b - a <= 0:
            continue
        if any(abs(a - s) < 20 and abs(b - e) < 20 for s, e in seen):
            continue
        _flag_spacing(ctx, run, a, b, [ev("Intersection point", p), ev("Next intersection point", q)],
                      f"The vertical curve report has intersection points at {km(a)} and {km(b)}.")


def _flag_spacing(ctx: ReviewContext, run, a: float, b: float, evidence, what: str) -> None:
    ctx.flag(
        run,
        key=["grade-spacing", round(a), round(b)],
        severity="minor",
        title=f"Grade changes at {km(a)} and {km(b)} are {fmt(round(b - a))} m apart; the manual needs 150 m",
        detail=f"{what} Changes of grade this close make kinks in the profile that a driver sees as a broken line.",
        evidence=evidence,
        requirement=Requirement(
            ref="IRC:SP:84-2019, clause 2.9.6.1 (vertical alignment)",
            text="Grade changes shall not be too frequent as to cause kinks and visual discontinuities in the profile and "
                 "grade change shall not be allowed within 150 m.",
            basis="code", status="cross_checked",
        ),
        action="Merge the short stretch into one grade, or move the grade change so that changes are at least 150 m apart.",
        subject=f"Grade changes {km(a)} to {km(b)}",
        chainage=a,
    )


ALL = [crest_sight_distance, grade_change_spacing]
