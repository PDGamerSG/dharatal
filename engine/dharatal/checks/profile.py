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


ALL = [crest_sight_distance]
