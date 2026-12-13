"""Checks of the DPR against the ground: what the alignment actually crosses."""

from __future__ import annotations

import re

from ..extract.lexicon import lexicon
from ..geo.ground import find_crossings
from ..models import Evidence, Record, Requirement
from .base import ReviewContext, ev, fmt, km
from .crossdoc import _majority_param, _reference, registers

CD_FAMILIES = {"bridge", "culvert"}
WATER_SEVERITY = {"river": "critical", "canal": "major", "stream": "major"}


def _ground_requirement(text: str) -> Requirement:
    return Requirement(
        ref="Agreement of the DPR with site conditions",
        text=text,
        basis="ground",
        status="n/a",
    )


def _ground_evidence(c: dict, label: str) -> Evidence:
    name = c.get("name") or c.get("ref")
    what = f"{c['subtype']} '{name}'" if name else f"Unnamed {c['subtype']}"
    return Evidence(
        label=label,
        value=f"{what} at {km(round(c['chainage']))} ({c['lat']:.5f}, {c['lon']:.5f})",
        kind="ground",
        lat=c["lat"],
        lon=c["lon"],
        url=c.get("url"),
        snippet=f"Open map data, feature {c['feature_id']}. Position computed from the submitted alignment.",
    )


def D(rec: Record) -> float:
    """Design chainage of a record, as set by ``_all_structures`` and the junction list."""
    return rec.attrs["_design"]


def _nearest(rows: list[Record], chainage: float, families: set[str] | None = None) -> tuple[Record | None, float]:
    lex = lexicon()
    best, dist = None, float("inf")
    for r in rows:
        if families and lex.family(r.get("type")) not in families:
            continue
        d = abs(D(r) - chainage)
        if d < dist:
            best, dist = r, d
    return best, dist


def _placed(ctx: ReviewContext, rows: list[Record]) -> list[Record]:
    """Rows that can be placed on the design centre line, each with its design chainage."""
    out = []
    for r in rows:
        value, as_printed = ctx.chainages.position(r, "design")
        if value is None:
            continue
        r.attrs["_design"], r.attrs["_design_exact"] = value, as_printed
        out.append(r)
    return out


def _all_structures(ctx: ReviewContext) -> tuple[list[Record], str]:
    """Structures of the proposed highway: the reference list, plus retained existing ones."""
    regs = registers(ctx)
    rows: list[Record] = []
    label = "the structure lists"
    ref_id = _reference(ctx, "proposed", regs["proposed"])
    if ref_id:
        rows += regs["proposed"][ref_id]
        label = regs["proposed"][ref_id][0].doc_name
    for docs in (regs["proposed"], regs["existing"]):
        for doc_id, items in docs.items():
            if doc_id != ref_id:
                rows += items
    return _placed(ctx, rows), label


def reach_of(ctx: ReviewContext, base: float, rec: Record | None) -> float:
    """Allow for the uncertainty of conversion from existing chainage."""
    converted = rec is not None and not rec.attrs.get("_design_exact", True)
    return base + (ctx.chainages.spread_m if converted else 0.0)


def ground_checks(ctx: ReviewContext) -> None:
    lex = lexicon()
    water = ctx.start("GT-01", "Every watercourse the alignment crosses has a cross-drainage structure", "ground")
    rail = ctx.start("GT-02", "Every railway the alignment crosses has an ROB or RUB", "ground")
    road = ctx.start("GT-03", "Every classified road the alignment crosses has a junction or grade separator", "ground")
    length = ctx.start("GT-04", "Stated project length agrees with the length of the submitted alignment", "ground")
    runs = (water, rail, road, length)
    if ctx.alignment is None:
        for run in runs:
            run.skipped_reason = "No digital alignment (KML/KMZ) in the submission."
        return

    stated = _majority_param(ctx, "project_length_km")
    if stated is not None:
        length.examined += 1
        measured = ctx.alignment.length_m
        diff = measured - stated[0] * 1000.0
        if abs(diff) > max(100.0, ctx.tolerances["length_rel"] * measured):
            ctx.flag(
                length,
                key=["length", round(stated[0], 3), round(measured, -1)],
                severity="major",
                title=f"Alignment file measures {fmt(measured / 1000, 3)} km; the DPR states {fmt(stated[0], 3)} km",
                detail=(
                    f"The centre line in {ctx.alignment.name} is {fmt(measured)} m long. "
                    f"The stated project length is {fmt(stated[0] * 1000)} m. Difference: {fmt(abs(diff))} m."
                ),
                evidence=[
                    ev(f"Stated project length: {fmt(stated[0], 3)} km", stated[1], "value"),
                    Evidence(label="Length of submitted alignment", value=f"{fmt(measured / 1000, 3)} km", kind="ground",
                             snippet=f"Computed from {len(ctx.alignment.points)} vertices of {ctx.alignment.name}."),
                ],
                requirement=_ground_requirement("The alignment file submitted must be the alignment the DPR describes."),
                action="Confirm that the alignment file is the final alignment. Correct the stated length or submit the correct file.",
                subject="Project length",
                confidence=0.85,
            )
    else:
        length.skipped_reason = "No project length found in the text."

    if ctx.ground is None:
        for run in (water, rail, road):
            run.skipped_reason = "No ground layer available for this corridor."
        return

    crossings = find_crossings(ctx.alignment, ctx.ground, ctx.particulars.get("nh_number"))
    structures, list_label = _all_structures(ctx)
    junctions = _placed(ctx, [r for r in ctx.of_kind("junction") if r.get("chainage") is not None])
    tol = ctx.tolerances

    for c in crossings:
        c["status"] = "not_checked"
        c["matched"] = None
        if c["kind"] == "waterway":
            if c["subtype"] not in WATER_SEVERITY:
                c["status"] = "not_checked"   # drains and ditches are not tested
                continue
            water.examined += 1
            reach = tol["ground_river_m"] if c["subtype"] == "river" else tol["ground_stream_m"]
            near, dist = _nearest(structures, c["chainage"], CD_FAMILIES)
            if near is not None and dist <= reach_of(ctx, reach, near):
                c["status"] = "provided"
                c["matched"] = f"{lex.label(near.get('type'))} at {km(D(near))}"
                if c["subtype"] == "river" and near.get("type") == "pipe_culvert":
                    ctx.flag(
                        water,
                        key=["river-pipe", c["feature_id"], round(c["chainage"], -1)],
                        severity="major",
                        title=f"River crossing at {km(round(c['chainage']))} has only a pipe culvert",
                        detail=f"Open map data shows a river at {km(round(c['chainage']))}. The nearest structure listed is a pipe culvert at {km(D(near))}.",
                        evidence=[_ground_evidence(c, "Watercourse on the ground"), ev(f"Structure listed in {near.doc_name}", near)],
                        requirement=_ground_requirement("The type of cross-drainage structure must suit the watercourse."),
                        action="Check the hydrology of this crossing and confirm the structure type.",
                        subject=f"River at {km(round(c['chainage']))}",
                        chainage=c["chainage"],
                        confidence=0.6,
                    )
                continue
            c["status"] = "missing"
            name = c["name"] or f"unnamed {c['subtype']}"
            what = f"{c['subtype']} '{c['name']}'" if c["name"] else f"unnamed {c['subtype']}"
            evidence = [_ground_evidence(c, "Watercourse on the ground")]
            if near is not None:
                evidence.append(ev(f"Nearest structure listed ({fmt(round(dist))} m away) in {near.doc_name}", near))
            ctx.flag(
                water,
                key=["water", c["feature_id"], round(c["chainage"], -1)],
                severity=WATER_SEVERITY[c["subtype"]],
                title=f"No cross-drainage structure within {fmt(reach)} m of the {c['subtype']} crossing at {km(round(c['chainage']))} ({name})",
                detail=(
                    f"Open map data shows the {what} crossing the submitted alignment at {km(round(c['chainage']))}. "
                    + (
                        f"The nearest bridge or culvert in the structure lists is {fmt(round(dist))} m away, at {km(D(near))}."
                        if near is not None
                        else "The structure lists have no bridge or culvert."
                    )
                    + " A watercourse without a structure blocks drainage and damages the embankment."
                ),
                evidence=evidence,
                requirement=_ground_requirement(
                    "A cross-drainage structure is required wherever the highway crosses a natural watercourse."
                ),
                action=(
                    "Verify the watercourse on site and on the topographic survey. If it exists, add a structure to "
                    "Schedule B, the drawings and the estimate. If the schedule chainage is wrong, correct it."
                ),
                subject=f"{c['subtype'].capitalize()} at {km(round(c['chainage']))}",
                chainage=c["chainage"],
                confidence=0.7 if c["subtype"] == "river" else 0.6,
            )
        elif c["kind"] == "railway":
            rail.examined += 1
            near, dist = _nearest(structures, c["chainage"], {"rail"})
            if near is not None and dist <= reach_of(ctx, tol["ground_rail_m"], near):
                c["status"], c["matched"] = "provided", f"{lex.label(near.get('type'))} at {km(D(near))}"
                continue
            c["status"] = "missing"
            ctx.flag(
                rail,
                key=["rail", c["feature_id"], round(c["chainage"], -1)],
                severity="critical",
                title=f"No ROB or RUB within {fmt(tol['ground_rail_m'])} m of the railway crossing at {km(round(c['chainage']))}",
                detail=f"Open map data shows a railway line crossing the submitted alignment at {km(round(c['chainage']))}. The structure lists have no ROB or RUB there.",
                evidence=[_ground_evidence(c, "Railway on the ground")],
                requirement=_ground_requirement("A National Highway must cross a railway line by a grade-separated structure."),
                action="Verify on site. Add the ROB or RUB to Schedule B, the drawings and the estimate, and start the railway approval.",
                subject=f"Railway at {km(round(c['chainage']))}",
                chainage=c["chainage"],
                confidence=0.75,
            )
        elif c["kind"] == "road":
            if c["subtype"] not in ("motorway", "trunk", "primary", "secondary"):
                continue
            road.examined += 1
            near_j = min(junctions, key=lambda r: abs(D(r) - c["chainage"]), default=None)
            dist_j = abs(D(near_j) - c["chainage"]) if near_j else float("inf")
            near_s, dist_s = _nearest(structures, c["chainage"], {"underpass", "overpass"})
            if dist_j <= reach_of(ctx, tol["ground_road_m"], near_j):
                c["status"], c["matched"] = "provided", f"Junction at {km(D(near_j))}"
                continue
            if near_s is not None and dist_s <= reach_of(ctx, tol["ground_road_m"], near_s):
                c["status"], c["matched"] = "provided", f"{lex.label(near_s.get('type'))} at {km(D(near_s))}"
                continue
            c["status"] = "missing"
            name = " ".join(x for x in (c["ref"], c["name"]) if x) or f"{c['subtype']} road"
            evidence = [_ground_evidence(c, "Road on the ground")]
            if near_j is not None:
                evidence.append(ev(f"Nearest junction listed ({fmt(round(dist_j))} m away) in {near_j.doc_name}", near_j))
            ctx.flag(
                road,
                key=["road", c["feature_id"], round(c["chainage"], -1)],
                severity="major",
                title=f"No junction or grade separator within {fmt(tol['ground_road_m'])} m of the crossing with {name} at {km(round(c['chainage']))}",
                detail=(
                    (f"Open map data shows the {c['subtype']} road '{name}' " if (c["ref"] or c["name"]) else f"Open map data shows an unnamed {c['subtype']} road ") + f"{c['how']} the submitted alignment at {km(round(c['chainage']))}. "
                    "The junction list and the structure lists have nothing at this place."
                ),
                evidence=evidence,
                requirement=_ground_requirement(
                    "Every crossing with a classified road needs a junction or a grade-separated structure in the schedules."
                ),
                action="Verify on site. Add the junction or structure to Schedule B, or correct the chainage in the junction list.",
                subject=f"Road crossing at {km(round(c['chainage']))}",
                chainage=c["chainage"],
                confidence=0.65,
            )
    ctx.crossings = crossings


_GRADE_SEPARATED = re.compile(r"grade[\s-]*separat|interchange|flyover|over\s*pass|under\s*pass|\b(?:VUP|VOP|LVUP|ROB|RUB)\b|trumpet|clover", re.I)
_NH_SH = re.compile(r"^\s*(NH|SH)[\s-]*\d", re.I)
TERMINAL_M = 500.0  # a crossing this close to either end is the project's terminal junction


def grade_separation(ctx: ReviewContext) -> None:
    """IRC:SP:84-2019 clause 2.13.2: a vehicular under- or overpass at every NH and SH crossing."""
    run = ctx.start("GT-08", "Every National or State Highway crossing has a grade separator", "ground")
    crossings = getattr(ctx, "crossings", None)
    if ctx.alignment is None or ctx.ground is None or crossings is None:
        run.skipped_reason = "No digital alignment and ground layer to find the crossings."
        return
    junctions = _placed(ctx, [r for r in ctx.of_kind("junction") if r.get("chainage") is not None])
    lo = ctx.limits("design")[0] or 0.0
    hi = lo + ctx.alignment.length_m
    for c in crossings:
        if c["kind"] != "road" or not _NH_SH.match(c.get("ref") or ""):
            continue
        if c["chainage"] - lo <= TERMINAL_M or hi - c["chainage"] <= TERMINAL_M:
            continue
        if c.get("status") != "provided" or not str(c.get("matched", "")).startswith("Junction at"):
            continue  # a structure serves it, or GT-03 already reports that nothing does
        run.examined += 1
        near = min(junctions, key=lambda r: abs(D(r) - c["chainage"]), default=None)
        if near is None:
            continue
        kind = " ".join(str(near.get(a) or "") for a in ("junction_type", "type", "description"))
        if _GRADE_SEPARATED.search(kind):
            continue
        ref = re.sub(r"\s+", "", c["ref"]).upper()
        ctx.flag(
            run,
            key=["grade-sep", c["feature_id"], round(c["chainage"], -1)],
            severity="major",
            title=f"Crossing with {ref} at {km(round(c['chainage']))} is an at-grade junction; a VUP or VOP is required",
            detail=(f"Open map data shows {ref} crossing the alignment at {km(round(c['chainage']))}. The DPR provides "
                    f"{(kind.strip() or 'a junction').lower()} at {km(D(near))}. The manual requires a vehicular underpass "
                    "or overpass at every crossing with a National or State Highway."),
            evidence=[_ground_evidence(c, "Road on the ground"), ev("Junction in the DPR", near)],
            requirement=Requirement(
                ref="IRC:SP:84-2019, clause 2.13.2 (vehicular underpass/overpass)",
                text="The vehicular under/overpass structures shall be provided at the intersection of the Project Highway "
                     "with all the National Highways and State Highways.",
                basis="code", status="cross_checked",
            ),
            action="Provide a VUP or VOP at this crossing in Schedule B, or list it as a deviation with the reasons.",
            subject=f"Road crossing at {km(round(c['chainage']))}",
            chainage=c["chainage"],
            confidence=0.8,
        )


SCHOOL_REACH_M = 200.0   # IRC:SP:84-2019 clause 2.13.4(iv)
FRONTING_M = 150.0       # a school or hospital this close to the centre line fronts the highway


def pedestrian_crossings(ctx: ReviewContext) -> None:
    """IRC:SP:84-2019 clause 2.13.4(iv): an SVUP or foot over bridge within 200 m of a school or hospital."""
    run = ctx.start("GT-09", "Schools and hospitals beside the highway have a pedestrian crossing", "ground")
    if ctx.alignment is None or ctx.ground is None:
        run.skipped_reason = "No digital alignment and ground layer."
        return
    lex = lexicon()
    structures, _ = _all_structures(ctx)
    crossings_ok = [s for s in structures if lex.family(s.get("type")) in ("underpass", "overpass")]
    for f in ctx.ground.features:
        if f.kind != "amenity" or not f.coords:
            continue
        hit = ctx.alignment.locate(*f.coords[0], reach=2)
        if hit is None or hit[1] > FRONTING_M:
            continue
        run.examined += 1
        at, offset = hit
        near, dist = _nearest(crossings_ok, at)
        if near is not None and dist <= SCHOOL_REACH_M:
            continue
        what = f.subtype
        name = f.name or f"unnamed {what}"
        ctx.flag(
            run,
            key=["pedestrian", f.id, round(at, -1)],
            severity="major",
            title=f"No SVUP or foot over bridge within 200 m of {name} ({what}) at {km(round(at))}",
            detail=(f"Open map data shows {name}, a {what}, {fmt(round(offset))} m from the centre line at {km(round(at))}. "
                    + (f"The nearest underpass or overpass in the DPR is {fmt(round(dist))} m away, at {km(D(near))}. " if near is not None
                       else "The DPR lists no underpass or overpass. ")
                    + {"school": "Pupils", "college": "Students", "hospital": "Patients"}.get(what, "People") + " cross here on foot."),
            evidence=[Evidence(label=f"{what.capitalize()} on the map", value=f"{name} at {km(round(at))} ({f.coords[0][1]:.5f}, {f.coords[0][0]:.5f})",
                               kind="ground", lat=f.coords[0][1], lon=f.coords[0][0], url=f.url)]
                     + ([ev(f"Nearest crossing structure ({fmt(round(dist))} m away)", near)] if near is not None else []),
            requirement=Requirement(
                ref="IRC:SP:84-2019, clause 2.13.4 (iv) (SVUP and foot over bridge)",
                text="SVUP/Foot over Bridge shall also be provided within a distance of 200 m from a school or hospital or "
                     "factory/industrial area.",
                basis="code", status="cross_checked",
            ),
            action="Verify the school or hospital on site. Provide an SVUP or foot over bridge within 200 m of it in Schedule B.",
            subject=f"{what.capitalize()} at {km(round(at))}",
            chainage=at,
            confidence=0.7,
        )


ALL = [ground_checks, grade_separation, pedestrian_crossings]
