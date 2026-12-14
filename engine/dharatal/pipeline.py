"""Runs a review: read the submission, extract records, run every check, assemble the result."""

from __future__ import annotations

import json
import os
import time
from collections import Counter
from dataclasses import asdict
from datetime import datetime, timezone
from typing import Any, Callable

from . import __version__, costing, ocr
from .checks import (
    arithmetic, bridges, clearances, code, completeness, crossdoc, economics, environment, ground, hydrology, junctions, land, median, profile, quantity,
    traffic, workbook,
)
from .checks.base import DEFAULT_TOLERANCES, ReviewContext
from .extract.drawings import records_from_drawings
from .extract.narrative import infer_context, records_from_text
from .extract.tables import records_from_table
from .frames import resolve_frames
from .geo.alignment import Alignment, calibrate, read_alignment, read_chainage_labels
from .geo.ground import GroundLayer, fetch_overpass
from .ingest import list_files, read_document
from .ingest.classify import DOC_KINDS, classify
from .models import SEVERITIES, Document, Record

CHECK_GROUPS = [arithmetic.ALL, workbook.ALL, quantity.ALL, crossdoc.ALL, land.ALL, code.ALL, junctions.ALL, median.ALL, profile.ALL, traffic.ALL,
                bridges.ALL, hydrology.ALL, economics.ALL, environment.ALL, completeness.ALL, ground.ALL, clearances.ALL]
Progress = Callable[[str, float], None]


def _load_sidecar(folder: str, name: str) -> dict[str, Any] | None:
    path = os.path.join(folder, name)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return None


def extract_records(docs: list[Document]) -> tuple[list[Record], dict[str, Counter]]:
    records: list[Record] = []
    table_kinds: dict[str, Counter] = {}
    for doc in docs:
        kinds: Counter = Counter()
        ltable: dict[int, int] = {}
        for table in doc.tables:
            ltable[table.index] = ltable.get(table.index - 1, table.index) if table.continued else table.index
            kind, recs = records_from_table(doc, table)
            kinds[kind or "unrecognised"] += 1
            for r in recs:
                r.ltable = ltable[table.index]
                for s in r.sources.values():
                    s.doc_kind = doc.kind
            records += recs
        records += records_from_text(doc)
        records += records_from_drawings(doc)
        table_kinds[doc.id] = kinds
    return records, table_kinds


def run_review(
    folder: str,
    particulars: dict[str, Any] | None = None,
    tolerances: dict[str, float] | None = None,
    allow_network: bool = False,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Review the DPR submission in ``folder`` and return a JSON-ready result."""
    started = time.time()
    say = progress or (lambda message, fraction: None)
    files = list_files(folder)
    docs: list[Document] = []
    for i, path in enumerate(files):
        say(f"Reading {os.path.basename(path)}", 0.05 + 0.55 * i / max(1, len(files)))
        docs.append(read_document(path, f"d{i + 1:02d}"))

    ocr_info = None
    if ocr.configured():
        say("Reading scanned pages", 0.6)
        ocr_info = ocr.read_scanned_pages(docs, lambda message: say(message, 0.6))
        for doc in docs:
            if doc.meta.get("ocr_pages") and doc.kind in ("unknown", "other"):
                doc.kind = classify(doc)

    # Ids follow what a document is, not the order of the files, so that an
    # observation keeps its id when the consultant renames a file.
    seen: Counter = Counter()
    for doc in sorted(docs, key=lambda d: (d.kind, d.name)):
        seen[doc.kind] += 1
        doc.id = doc.kind if seen[doc.kind] == 1 else f"{doc.kind}-{seen[doc.kind]}"
        for table in doc.tables:
            table.doc_id = doc.id

    say("Extracting records", 0.62)
    records, table_kinds = extract_records(docs)

    given = dict(_load_sidecar(folder, "project.json") or {})
    given.update({k: v for k, v in (particulars or {}).items() if v not in (None, "")})
    ctx_auto = infer_context(docs, records)
    parts: dict[str, Any] = {**ctx_auto, **given}
    if "terrain" not in parts:
        parts["terrain"] = "plain_rolling"
        parts["terrain_assumed"] = True
    chainages = resolve_frames(records)
    design = chainages.extents.get("design") or (chainages.extents.get("existing") if chainages.identical else None)
    start, end = design if design else (None, None)
    if parts.get("start_chainage_km") is not None:
        start = float(parts["start_chainage_km"]) * 1000.0
        if parts.get("length_km"):
            end = start + float(parts["length_km"]) * 1000.0
    parts["start_chainage_m"], parts["end_chainage_m"] = start, end
    parts["chainages"] = chainages.to_dict()

    alignment = None
    for doc in docs:
        if doc.kind != "alignment":
            continue
        alignment = read_alignment(doc.path, start_chainage=start or 0.0, name=doc.name)
        if alignment is None:
            continue
        fit = calibrate(alignment, read_chainage_labels(doc.path))
        reverse = bool(parts.get("alignment_reversed"))
        if fit is not None:
            # The file carries its own chainage labels: they place the line better than a table does.
            reverse = fit["reverse"]
            doc.meta["chainage_labels"] = fit
        if reverse or fit is not None:
            alignment = Alignment(
                points=list(reversed(alignment.points)) if reverse else alignment.points,
                start_chainage=fit["start_chainage"] if fit is not None else (start or 0.0),
                name=doc.name,
            )
        doc.meta["alignment_length_m"] = round(alignment.length_m, 1)
        if start is None:
            parts["start_chainage_m"], parts["end_chainage_m"] = alignment.start_chainage, alignment.end_chainage
            parts["limits_from"] = "alignment file"
        break

    layer = None
    ground_note = None
    side = _load_sidecar(folder, "ground_layer.json")
    if side is not None:
        layer = GroundLayer.from_dict(side)
    elif alignment is not None and allow_network and os.environ.get("DHARATAL_OVERPASS_URL"):
        say("Fetching ground features", 0.7)
        try:
            layer = fetch_overpass(alignment)
            layer.save(os.path.join(folder, "ground_layer.json"))
        except Exception as exc:
            ground_note = f"Ground layer could not be fetched: {type(exc).__name__}"

    ctx = ReviewContext(
        docs=docs,
        records=records,
        particulars=parts,
        tolerances={**DEFAULT_TOLERANCES, **(tolerances or {})},
        alignment=alignment,
        ground=layer,
        chainages=chainages,
    )
    n_checks = sum(len(g) for g in CHECK_GROUPS)
    done = 0
    for group in CHECK_GROUPS:
        for check in group:
            say(f"Checking: {check.__name__.replace('_', ' ')}", 0.72 + 0.25 * done / n_checks)
            check(ctx)
            done += 1

    omission = costing.annotate(ctx)
    estimate = costing.estimate_total(ctx)
    if omission and estimate:
        omission["share_of_estimate_high"] = round(omission["high"] / estimate["amount"], 4)
        omission["share_of_estimate_low"] = round(omission["low"] / estimate["amount"], 4)

    order = {s: i for i, s in enumerate(SEVERITIES)}
    ctx.observations.sort(key=lambda o: (order[o.severity], o.chainage if o.chainage is not None else 1e12, o.check_id))
    for n, o in enumerate(ctx.observations, start=1):
        o.subject = o.subject or o.title

    per_doc_records = Counter(r.doc_id for r in records)
    documents = []
    for d in docs:
        unread = [p.number for p in d.pages if d.format == "pdf" and not p.machine_readable]
        documents.append(
            {
                "id": d.id,
                "name": d.name,
                "path": os.path.relpath(d.path, folder),
                "kind": d.kind,
                "kind_label": DOC_KINDS.get(d.kind, d.kind),
                "format": d.format,
                "sha256": d.sha256,
                "pages": len(d.pages),
                "sheets": d.sheets,
                "tables": len(d.tables),
                "tables_by_kind": dict(table_kinds.get(d.id, {})),
                "records": per_doc_records.get(d.id, 0),
                "unread_pages": unread,
                "page_sizes": [[round(p.width, 1), round(p.height, 1)] for p in d.pages] if d.format == "pdf" else [],
                "error_cells": len(d.error_cells),
                "meta": d.meta,
            }
        )
    pages_total = sum(len(d.pages) for d in docs if d.format == "pdf")
    pages_unread = sum(len(x["unread_pages"]) for x in documents)
    tables_total = sum(len(d.tables) for d in docs)
    tables_used = tables_total - sum(k.get("unrecognised", 0) for k in table_kinds.values())

    say("Done", 1.0)
    return {
        "engine": {"name": "dharatal", "version": __version__},
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "duration_s": round(time.time() - started, 2),
        "project": {k: v for k, v in parts.items() if k not in ("completeness_matrix",)},
        "completeness": parts.get("completeness_matrix", []),
        "documents": documents,
        "coverage": {
            "files": len(docs),
            "pdf_pages": pages_total,
            "pdf_pages_read": pages_total - pages_unread,
            "sheets": sum(len(d.sheets) for d in docs),
            "tables": tables_total,
            "tables_understood": tables_used,
            "records": len(records),
            "records_by_kind": dict(Counter(r.kind for r in records)),
            "checks_run": sum(1 for r in ctx.runs if not r.skipped_reason),
            "checks_skipped": sum(1 for r in ctx.runs if r.skipped_reason),
            "items_examined": sum(r.examined for r in ctx.runs),
            "pdf_pages_ocr": sum(len(d.meta.get("ocr_pages", [])) for d in docs),
            "ocr": ocr_info,
        },
        "summary": {
            "total": len(ctx.observations),
            "by_severity": {s: sum(1 for o in ctx.observations if o.severity == s) for s in SEVERITIES},
            "by_category": dict(Counter(o.category for o in ctx.observations)),
            "omission_cost": omission,
            "estimate": estimate,
        },
        "observations": [o.to_dict() for o in ctx.observations],
        "checks": [asdict(r) for r in ctx.runs],
        "entities": sorted(ctx.entities, key=lambda e: e["chainage"]),
        "junctions": [
            {"chainage": ctx.pos(r, "design"), "label": str(r.get("junction_type") or r.get("cross_road") or "Junction"), "doc_name": r.doc_name}
            for r in ctx.of_kind("junction")
            if ctx.pos(r, "design") is not None
        ],
        "crossings": ctx.crossings,
        "clearances": sorted(ctx.clearances, key=lambda c: c["chainage_from"]),
        "takeoff": quantity.summary(ctx),
        "alignment": alignment.to_dict() if alignment is not None else None,
        "ground": (
            {
                "source": layer.source,
                "fetched_at": layer.fetched_at,
                "attribution": layer.attribution,
                "features": len(layer.features) + len(layer.polygons),
                "polygons": [p.for_map() for p in layer.polygons],
                "lines": [
                    {"kind": f.kind, "subtype": f.subtype, "name": f.name or f.ref,
                     "coords": [[round(x, 5), round(y, 5)] for x, y in f.coords[:: max(1, len(f.coords) // 60)]]}
                    for f in layer.features
                    if f.kind not in ("place", "amenity")
                ],
                "places": [
                    {"name": f.name, "subtype": f.subtype, "lon": f.coords[0][0], "lat": f.coords[0][1]}
                    for f in layer.features
                    if f.kind in ("place", "amenity") and f.name
                ],
            }
            if layer is not None
            else {"note": ground_note or "No ground layer for this corridor."}
        ),
    }
