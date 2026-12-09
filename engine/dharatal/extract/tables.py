"""Turns raw tables into typed records with cell-level provenance."""

from __future__ import annotations

import re
from typing import Any

from ..chainage import parse_chainage, parse_chainage_range, parse_number
from ..models import Document, Record, Source, Table
from .lexicon import lexicon

_TOTAL = re.compile(r"^\s*(grand\s+)?(sub[\s-]*)?total\b", re.I)
_BLANK = re.compile(r"^\s*(-+|–|—|nil|n/?a|tbd|to\s+be\s+(decided|finali[sz]ed|updated|confirmed))?\s*$", re.I)
_SPAN = re.compile(r"(\d+)\s*[xX×]\s*(\d+(?:\.\d+)?)(?:\s*[xX×]\s*(\d+(?:\.\d+)?))?")
_DIA = re.compile(r"(\d+(?:\.\d+)?)\s*(m|mm)?\s*(?:dia|ø|diameter)", re.I)

_EXISTING = re.compile(r"\bexisting\b|\bretain", re.I)
_PROPOSED = re.compile(r"\bpropos|\bnew\b|to\s+be\s+(constructed|provided)|reconstruct", re.I)

FACILITY_WORDS = [
    ("toll_plaza", r"toll\s+plaza"),
    ("bus_bay", r"bus[\s-]*(bay|shelter|stop)"),
    ("truck_lay_by", r"truck[\s-]*lay"),
    ("rest_area", r"rest\s+area|way[\s-]*side\s+amenit"),
    ("traffic_aid_post", r"traffic\s+aid"),
    ("medical_aid_post", r"medical\s+aid"),
    ("street_lighting", r"light"),
]

LAYER_PARAMS = [
    ("bc_thickness_mm", r"bituminous\s+concrete|\bbc\b"),
    ("dbm_thickness_mm", r"dense\s+bituminous|\bdbm\b"),
    ("wmm_thickness_mm", r"wet\s+mix|\bwmm\b"),
    ("gsb_thickness_mm", r"granular\s+sub|\bgsb\b"),
]

NUMERIC_ROLES = {
    "width", "carriageway_width", "vertical_clearance", "lateral_clearance", "radius",
    "design_speed", "superelevation", "gradient", "thickness", "quantity", "rate",
    "amount", "count", "lat", "lon",
}


def parse_span(text: str) -> dict[str, Any]:
    """'3 x 25.0' -> 3 spans of 25 m; '1 x 6.0 x 4.0' -> one 6 m x 4 m box cell."""
    out: dict[str, Any] = {}
    m = _SPAN.search(text or "")
    if m:
        out["n_spans"] = int(m.group(1))
        out["span_m"] = float(m.group(2))
        if m.group(3):
            out["cell_height_m"] = float(m.group(3))
        out["span_total_m"] = round(out["n_spans"] * out["span_m"], 3)
    d = _DIA.search(text or "")
    if d:
        dia = float(d.group(1))
        if (d.group(2) or "").lower() == "mm" or dia > 10:
            dia = dia / 1000.0
        out["pipe_dia_m"] = dia
    return out


def table_roles(table: Table) -> list[str | None]:
    lex = lexicon()
    roles: list[str | None] = []
    for h in table.header:
        role = lex.role_of(h)
        # Only the first column of a role carries it; a repeated heading
        # (e.g. two "Remarks" columns) keeps the first.
        roles.append(role if role not in roles or role is None else None)
    return roles


def table_kind(table: Table, roles: list[str | None]) -> str | None:
    have = {r for r in roles if r}
    context = " ".join(filter(None, [table.caption, table.section])).lower()
    if {"quantity", "rate", "amount"} <= have:
        return "boq"
    if "radius" in have:
        return "curve"
    if "gradient" in have and ({"ch_from", "chainage"} & have):
        return "gradient"
    if "layer" in have and "thickness" in have:
        return "layer"
    if "ch_from" in have and "ch_to" in have:
        if "span" in have or "structure_type" in have:
            return "structure"
        return "segment"
    if "chainage" in have:
        if {"junction_type", "cross_road"} & have or re.search(r"junction|intersection", context):
            return "junction"
        if (
            {"structure_type", "span", "structure_length"} & have
            or lexicon().structure_type(context)
        ):
            return "structure"
        if "facility" in have or any(re.search(p, context) for _, p in FACILITY_WORDS):
            return "facility"
        return "location"
    if "count" in have and ({"description", "structure_type", "facility"} & have):
        return "count"
    if "amount" in have and "description" in have:
        return "abstract"
    return None


def _scope(doc_kind: str, *texts: str | None) -> str:
    text = " ".join(t for t in texts if t)
    if _EXISTING.search(text) and not _PROPOSED.search(text):
        return "existing"
    if _PROPOSED.search(text):
        return "proposed"
    return "existing" if doc_kind == "schedule_a" else "proposed"


def _group_key(table: Table, kind: str, roles: list[str | None]) -> str:
    context = " ".join(filter(None, [table.caption, table.section])).lower()
    if kind == "segment":
        if "tcs_type" in roles or re.search(r"cross[\s-]*section|\btcs\b", context):
            return "tcs"
        if re.search(r"service\s+road|slip\s+road", context):
            return "service_road"
        if re.search(r"lane|carriageway|widening", context):
            return "lane_configuration"
        if re.search(r"built[\s-]*up|habitation|settlement", context):
            return "built_up"
        if re.search(r"bypass|realign", context):
            return "bypass"
        if re.search(r"crash\s+barrier|guard\s*rail|retaining|drain|protection", context):
            return "linear_works"
    return re.sub(r"[^a-z0-9]+", "_", (table.caption or kind).lower()).strip("_")[:60] or kind


def records_from_table(doc: Document, table: Table) -> tuple[str | None, list[Record]]:
    lex = lexicon()
    roles = table_roles(table)
    kind = table_kind(table, roles)
    if kind is None:
        return None, []
    group = _group_key(table, kind, roles)
    caption_type = lex.structure_type(" ".join(filter(None, [table.caption])))
    section_type = lex.structure_type(table.section or "")
    records: list[Record] = []

    for i, row in enumerate(table.rows):
        cells = list(row) + [""] * (len(roles) - len(row))
        row_no = i + 1
        bbox = table.row_bboxes[i] if i < len(table.row_bboxes) else None
        refs = table.cell_refs[i] if i < len(table.cell_refs) else []

        def source(col: int | None, snippet: str) -> Source:
            return Source(
                doc_id=doc.id,
                doc_name=doc.name,
                doc_kind=doc.kind,
                page=table.page,
                sheet=table.sheet,
                cell=refs[col] if col is not None and col < len(refs) else None,
                table=table.index,
                row=row_no,
                column=table.header[col] if col is not None and col < len(table.header) else None,
                bbox=bbox,
                caption=table.caption or table.section,
                snippet=snippet,
            )

        row_text = " | ".join(c for c in cells if c)
        rec = Record(
            id=f"{doc.id}:t{table.index}:r{row_no}",
            kind=kind,
            doc_id=doc.id,
            doc_name=doc.name,
            doc_kind=doc.kind,
            table=table.index,
            row=row_no,
            group=group,
            is_total=any(_TOTAL.match(c) for c in cells[:4] if c),
        )
        rec.sources["_row"] = source(None, row_text)
        blanks: list[str] = []

        for col, role in enumerate(roles):
            if role is None or col >= len(cells):
                continue
            text = cells[col]
            header = table.header[col].lower()
            if _BLANK.match(text):
                if role not in ("sl", "remarks", "side", "name"):
                    blanks.append(table.header[col])
                continue
            value: Any = text
            if role in ("chainage", "ch_from", "ch_to", "existing_chainage"):
                unit = "m" if re.search(r"\(\s*m\s*\)", header) else "km"
                rng = parse_chainage_range(text) if role == "chainage" else None
                if rng:
                    rec.attrs["ch_from"], rec.attrs["ch_to"] = rng
                    rec.sources["ch_from"] = rec.sources["ch_to"] = source(col, text)
                    value = (rng[0] + rng[1]) / 2.0
                else:
                    value = parse_chainage(text, plain_unit=unit)
                if value is None:
                    continue
            elif role in ("length", "structure_length"):
                value = parse_number(text)
                if value is None:
                    continue
                if "km" in header:
                    value *= 1000.0
                role = "length_m" if role == "length" else "total_length_m"
            elif role == "span":
                parsed = parse_span(text)
                for k, v in parsed.items():
                    rec.attrs[k] = v
                    rec.sources[k] = source(col, text)
                role, value = "span_text", text
            elif role == "structure_type":
                canonical = lex.structure_type(text)
                if canonical:
                    rec.attrs["type"] = canonical
                    rec.sources["type"] = source(col, text)
                role = "type_text"
            elif role in NUMERIC_ROLES:
                value = parse_number(text)
                if value is None:
                    continue
            rec.attrs[role] = value
            rec.sources[role] = source(col, text)

        if blanks:
            rec.attrs["_blank"] = blanks

        if kind == "structure":
            if "type" not in rec.attrs:
                guess = (
                    lex.structure_type(str(rec.attrs.get("description", "")))
                    or lex.structure_type(str(rec.attrs.get("remarks", "")))
                    or caption_type
                    or section_type
                )
                if guess:
                    rec.attrs["type"] = guess
            if "chainage" not in rec.attrs and "ch_from" in rec.attrs and "ch_to" in rec.attrs:
                rec.attrs["chainage"] = (rec.attrs["ch_from"] + rec.attrs["ch_to"]) / 2.0
                rec.sources["chainage"] = rec.sources["ch_from"]
            if "chainage" not in rec.attrs and not rec.is_total:
                continue
            rec.scope = _scope(doc.kind, table.caption, table.section, str(rec.attrs.get("remarks", "")))
        elif kind in ("segment", "gradient"):
            if not rec.is_total and ("ch_from" not in rec.attrs or "ch_to" not in rec.attrs):
                continue
            rec.scope = _scope(doc.kind, table.caption, table.section)
        elif kind in ("junction", "facility", "location"):
            if "chainage" not in rec.attrs and not rec.is_total:
                continue
            rec.scope = _scope(doc.kind, table.caption, table.section)
            if kind == "facility":
                own = " ".join(str(rec.attrs.get(k, "")) for k in ("facility", "description"))
                for text in (own, table.caption or ""):
                    hit = next((name for name, pattern in FACILITY_WORDS if re.search(pattern, text, re.I)), None)
                    if hit:
                        rec.attrs["type"] = hit
                        break
        elif kind == "count":
            label = str(
                rec.attrs.get("type_text") or rec.attrs.get("description") or rec.attrs.get("facility") or ""
            )
            if "count" not in rec.attrs or not label:
                continue
            rec.attrs["label"] = label
            canonical = rec.attrs.get("type") or lex.structure_type(label)
            if canonical:
                rec.attrs["type"] = canonical
            rec.scope = _scope(doc.kind, table.caption, table.section, label)
        elif kind == "boq":
            if not rec.is_total and "description" not in rec.attrs:
                continue
        elif kind == "abstract":
            if "amount" not in rec.attrs:
                continue
        elif kind == "curve":
            if "radius" not in rec.attrs and not rec.is_total:
                continue
            if "chainage" not in rec.attrs and "ch_from" in rec.attrs:
                rec.attrs["chainage"] = rec.attrs["ch_from"]
                rec.sources["chainage"] = rec.sources["ch_from"]
        elif kind == "layer":
            if "thickness" not in rec.attrs:
                continue

        if len(rec.attrs) == 0:
            continue
        records.append(rec)

        if kind == "layer":
            name = str(rec.attrs.get("layer", ""))
            for param, pattern in LAYER_PARAMS:
                if re.search(pattern, name, re.I):
                    records.append(
                        Record(
                            id=f"{rec.id}:param",
                            kind="param",
                            doc_id=doc.id,
                            doc_name=doc.name,
                            doc_kind=doc.kind,
                            table=table.index,
                            row=row_no,
                            attrs={"name": param, "value": rec.attrs["thickness"], "origin": "table"},
                            sources={"_row": rec.sources["thickness"], "value": rec.sources["thickness"]},
                        )
                    )
                    break
    return kind, records
