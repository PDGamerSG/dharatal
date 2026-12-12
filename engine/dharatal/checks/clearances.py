"""Compare mapped areas against clearance disclosures and the structure lists."""

from __future__ import annotations

import re

from ..geo.areas import AreaIndex, Span, merge_spans
from ..geo.ground import GroundPolygon
from ..models import CheckRun, Document, Evidence, Record, Requirement, Source
from .base import ReviewContext, ev, fmt, km
from .crossdoc import _majority_param
from .ground import CD_FAMILIES, D, _all_structures, _ground_requirement, _nearest, reach_of

FOREST = re.compile(
    r"(?<!non-)(?<!non )\b(?:forest[\s-]*(?:land|clearances?|diversion|\(?conservation\)?\s+act)|"
    r"diversion\s+of\s+(?:reserved?\s+)?forest|stage[\s-]*(?:I{1,2}|[12])\s+(?:forest\s+)?(?:approval|clearance)|"
    r"stage[\s-]*I\s*(?:/|and|&)\s*stage[\s-]*II)\b", re.I)
WILDLIFE = re.compile(
    r"\b(?:wild\s*life\s+clearances?|national\s+board\s+for\s+wild\s*life|NBWL|"
    r"eco[\s-]*sensitive\s+zones?|ESZ)\b", re.I)
AREA_NUMBER = r"(\d[\d,]*(?:\.\d+)?)"
AREA_UNIT = r"(?:ha|hectares?)\b"
FOREST_AREA = re.compile(
    rf"(?<!non-)(?<!non )\bforest[\s-]*(?:land|area|diversion|clearance)\b[^\d.;]{{0,45}}?"
    rf"(?:{AREA_NUMBER}\s*{AREA_UNIT}|\(\s*(?:in\s+)?{AREA_UNIT}\.?\s*\)\s*[:=|\-]?\s*{AREA_NUMBER})|"
    # A full stop after another land category's area may start a new sentence about forest land.
    rf"\b{AREA_NUMBER}\s*{AREA_UNIT}(?:\.?\s+of)?\s+(?:reserved?\s+)?forest\b", re.I)
ROW_NAME = r"(?:right[\s-]+of[\s-]+way(?:\s*\(ROW\))?|ROW)"
WIDTH = r"\s*(?:width\s*)?(?:(?:is|of|shall be)\s*|[:=|-]\s*)?(\d+(?:\.\d+)?)\s*m(?:etres?|eters?)?\b"
ROW = re.compile(rf"\b{ROW_NAME}{WIDTH}", re.I)
PROPOSED_ROW = re.compile(rf"\b(?:(?:proposed|design)\s+{ROW_NAME}|PROW){WIDTH}", re.I)
FOREST_REQUIREMENT = Requirement(
    ref="Forest (Conservation) Act, 1980", basis="ground", status="to_verify",
    text="Verify forest status, land proposed for diversion and the applicable Stage-I and Stage-II approvals.")
WILDLIFE_REQUIREMENT = Requirement(
    ref="Wild Life (Protection) Act, 1972 and applicable eco-sensitive zone notification",
    basis="ground", status="to_verify",
    text="Check the notified boundary and whether wildlife clearance or National Board for Wildlife review applies.")


Pages = list[tuple[Source, str]]


def _pages(docs: list[Document]) -> Pages:
    pages = []
    for doc in sorted(docs, key=lambda d: d.kind != "main_report"):
        for page in doc.pages:
            if not page.text.strip():
                continue
            source = Source(doc.id, doc.name, doc.kind)
            if doc.format == "xlsx" and page.number <= len(doc.sheets):
                source.sheet = doc.sheets[page.number - 1]
            else:
                source.page = page.number
            text = " ".join(page.text.split())
            pages.append((source, re.sub("[‐‑–]", "-", text)))
    return pages


def _value(pages: Pages, pattern: re.Pattern, label: str) -> tuple[float, Evidence] | None:
    for source, text in pages:
        match = pattern.search(text)
        if match:
            raw = next(v for v in match.groups() if v is not None)
            evidence = Evidence.from_source(label, match[0], source)
            evidence.snippet = text[max(0, match.start() - 50):match.end() + 50]
            return float(raw.replace(",", "")), evidence
    return None


def _searched(pages: Pages, topic: str) -> Evidence:
    # Absence has no matching row. Cite an actual page of the search, preferring the environment chapter.
    chapter = re.compile(r"environmental (?:impact|screening|clearance)|social assessment", re.I)
    source, text = next(((s, t) for s, t in pages if s.doc_kind == "environment_report" or chapter.search(t)), pages[0])
    match = chapter.search(text)
    start = match.start() if match else 0
    evidence = Evidence.from_source("DPR text searched", f"No {topic} reference in {len(pages)} readable pages and sheets", source)
    evidence.snippet = text[start:start + 180]
    return evidence


def _map(ctx: ReviewContext, feature: GroundPolygon, span: Span) -> Evidence:
    lon, lat = ctx.alignment.point_at(span.start)
    name = feature.name or feature.ref or feature.kind.replace("_", " ")
    url = feature.url
    if not url and re.fullmatch(r"(?:way|relation)/\d+", feature.id):
        url = f"https://www.openstreetmap.org/{feature.id}"
    return Evidence(
        label="Entry on the alignment" if span.length_m else "Closest point on the alignment",
        value=f"{name} at {km(span.start)} ({lat:.5f}, {lon:.5f})", kind="ground",
        lat=round(lat, 6), lon=round(lon, 6),
        url=url or f"https://www.openstreetmap.org/?mlat={lat:.6f}&mlon={lon:.6f}#map=17/{lat:.6f}/{lon:.6f}",
        snippet=f"{ctx.ground.source}, feature {feature.id}. Position computed from {ctx.alignment.name}.",
    )


def _forest_area(ctx: ReviewContext, run: CheckRun, hits: list[tuple[GroundPolygon, Span]],
                 stated: tuple[float, Evidence], width: float, width_evidence: Evidence | None) -> None:
    spans = merge_spans([span for _, span in hits])
    estimate = sum(s.corridor_area_ha(width) for s in spans)
    area, evidence = stated
    if abs(area - estimate) <= max(0.01, estimate * ctx.tolerances["forest_area_rel"]) + 1e-9:
        return
    sources = [_map(ctx, f, s) for f, s in hits] + [evidence]
    if width_evidence:
        sources.append(width_evidence)
    ctx.flag(
        run, key=["forest-area", area, round(estimate, 3)], severity="advisory",
        title=f"Forest land stated as {area:.3f} ha against an estimated {estimate:.3f} ha",
        detail=(f"The alignment runs through mapped forest for {fmt(sum(s.length_m for s in spans))} m. "
                f"Using the {'stated' if width_evidence else 'assumed'} {fmt(width)} m right of way gives "
                f"about {estimate:.3f} ha. The DPR states {area:.3f} ha. Existing road land may affect diversion."),
        evidence=sources, requirement=FOREST_REQUIREMENT, chainage=spans[0].start, confidence=0.5,
        action="Reconcile the diversion area with the forest land schedule, surveyed boundaries and existing road land.")


def clearance_checks(ctx: ReviewContext) -> None:
    runs = {
        "forest": ctx.start("GT-05", "Forest crossings and diversion area are addressed in the DPR", "ground"),
        "protected_area": ctx.start("GT-06", "The DPR addresses wildlife clearance near protected areas", "ground"),
        "water_body": ctx.start("GT-07", "Water body crossings over 30 m have a structure", "ground"),
    }
    if ctx.alignment is None or ctx.ground is None:
        for run in runs.values():
            run.skipped_reason = "No digital alignment." if ctx.alignment is None else "No ground layer."
        return

    if not ctx.ground.polygons:
        for run in runs.values():
            run.skipped_reason = "No polygons in the ground layer."
        return

    pages = _pages(ctx.docs)
    # An existing and a proposed width can both be printed in the same report.
    row = _value(pages, PROPOSED_ROW, "Proposed right of way")
    if row is None:
        param = _majority_param(ctx, "row_width_m")
        row = (param[0], ev("Right of way", param[1], "value")) if param else _value(pages, ROW, "Right of way")
    width, width_evidence = row if row and row[0] > 0 else (60.0, None)
    stated = _value(pages, FOREST_AREA, "Stated forest land area")
    mentioned = {
        "forest": bool(stated) or any(FOREST.search(t) for _, t in pages),
        "protected_area": any(WILDLIFE.search(t) for _, t in pages),
    }
    index = AreaIndex(ctx.alignment)
    structures, _ = _all_structures(ctx)
    for kind, run in runs.items():
        features = [f for f in ctx.ground.polygons if f.kind == kind]
        if not features:
            run.skipped_reason = f"No {kind.replace('_', ' ')} polygons in the ground layer."
            continue
        if kind != "water_body" and not pages:
            run.skipped_reason = "No readable DPR text to search."
            continue
        if kind == "water_body" and not structures and not any(s.doc_kind == "schedule_b" for s, _ in pages):
            run.skipped_reason = "No structure lists or readable Schedule B available."
            continue

        run.examined = len(features)
        proximity = 1000.0 if kind == "protected_area" else None
        hits = [(f, span) for f in features for span in index.spans(f, proximity)]
        hits.sort(key=lambda hit: hit[1].start)
        if kind == "forest" and hits and stated:
            _forest_area(ctx, run, hits, stated, width, width_evidence)
        for f, span in hits:
            name = f.name or f.ref or f.subtype or kind.replace("_", " ")
            present = mentioned.get(kind, False)
            near = None
            if kind == "water_body":
                mid = (span.start + span.end) / 2
                near, dist = _nearest(structures, mid, CD_FAMILIES)
                gap = max(0, dist - span.length_m / 2)
                present = near is not None and gap <= reach_of(ctx, ctx.tolerances["ground_river_m"], near) + 1e-6
            ctx.clearances.append({
                "kind": kind, "name": name, "feature_id": f.id,
                "chainage_from": round(span.start, 1), "chainage_to": round(span.end, 1),
                "length_m": round(span.length_m, 1), "distance_m": round(span.distance_m, 1),
                "row_m": width, "corridor_area_ha": round(span.corridor_area_ha(width), 4),
                "mentioned_in_dpr": present,
            })
            if present or (kind == "water_body" and span.length_m <= 30.0 + 1e-6):
                continue
            _missing(ctx, run, f, span, name, pages, near)


def _missing(ctx: ReviewContext, run: CheckRun, f: GroundPolygon, span: Span, name: str,
             pages: Pages, near: Record | None) -> None:
    evidence = [_map(ctx, f, span)]
    severity = "major"
    where = f"from {km(span.start)} to {km(span.end)}"
    crossing = f"The alignment crosses {name} for {fmt(span.length_m)} m {where}."
    if f.kind == "forest":
        title = f"No forest clearance reference for mapped forest {where}"
        detail = f"{crossing} The readable DPR text does not address forest land or diversion."
        evidence.append(_searched(pages, "forest land or clearance"))
        requirement = FOREST_REQUIREMENT
        action = "Verify the boundary and land status on site. Document diversion area and the forest clearance plan."
    elif f.kind == "protected_area":
        if span.length_m:
            severity = "critical"
            title = f"No wildlife clearance reference for a protected area crossing {where}"
        else:
            title = f"No wildlife clearance reference within 1 km of {name} at {km(span.start)}"
            crossing = f"The alignment comes within {fmt(span.distance_m)} m of {name} at {km(span.start)}."
        detail = f"{crossing} No wildlife clearance, NBWL or eco-sensitive zone reference was found in readable DPR text."
        evidence.append(_searched(pages, "wildlife clearance or eco-sensitive zone"))
        requirement = WILDLIFE_REQUIREMENT
        action = "Verify the protected area and notified zone boundaries. Record the applicable wildlife review and approvals."
    else:
        title = f"No bridge or culvert for the water body crossing {where}"
        detail = f"{crossing} No bridge or culvert is listed within {fmt(ctx.tolerances['ground_river_m'])} m of this stretch."
        if near is not None:
            evidence.append(ev(f"Nearest bridge or culvert at {km(D(near))}", near))
        else:
            schedule = [(s, t) for s, t in pages if s.doc_kind == "schedule_b"]
            if schedule:
                source, text = next(((s, t) for s, t in schedule if "structure" in t.lower()), schedule[0])
                item = Evidence.from_source("Schedule B searched", "No bridge or culvert located", source)
                item.snippet = text[:180]
                evidence.append(item)
        requirement = _ground_requirement("Check provision of drainage structures where the road crosses a water body.")
        action = "Verify the shoreline and water levels on site. Reconcile the crossing with Schedule B, drawings and estimate."
    ctx.flag(run, key=[f.id, round(span.start, 1)], severity=severity, title=title, detail=detail,
             evidence=evidence, requirement=requirement, action=action, subject=name,
             chainage=round(span.start, 1), confidence=0.65)


ALL = [clearance_checks]
