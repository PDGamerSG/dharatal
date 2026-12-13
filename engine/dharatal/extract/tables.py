"""Turns raw tables into typed records with cell-level provenance."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from ..chainage import parse_chainage, parse_chainage_range, parse_number
from ..models import Document, Record, Source, Table
from .lexicon import lexicon

_TOTAL = re.compile(r"^\s*(grand\s+)?(sub[\s-]*)?total\b", re.I)
_BLANK = re.compile(r"^\s*(-+|–|—|nil|n/?a|tbd|to\s+be\s+(decided|finali[sz]ed|updated|confirmed))?\s*$", re.I)
_SPAN = re.compile(r"(\d+)\s*[xX×]\s*(\d+(?:\.\d+)?)(?:\s*[xX×]\s*(\d+(?:\.\d+)?))?")
_DIA = re.compile(r"(\d+(?:\.\d+)?)\s*(m|mm)?\s*(?:dia|ø|diameter)", re.I)

_EXISTING = re.compile(r"\bexisting\b|\bretain", re.I)
_PROPOSED = re.compile(
    r"\bpropos|\bnew\b|\badditional\b|to\s+be\s+(re[\s-]*)?(constructed|provided|widened)|shall\s+be\s+(re[\s-]*)?(constructed|provided|widened)"
    r"|re[\s-]*construct|\bwiden",
    re.I,
)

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

LAND_ROLES = {"existing_row_m", "proposed_row_m", "additional_width_m", "land_area_ha"}
NUMERIC_ROLES = {
    "width", "carriageway_width", "vertical_clearance", "lateral_clearance", "radius", "min_radius",
    "design_speed", "superelevation", "gradient", "grade_in", "grade_out", "k_value", "curve_length",
    "thickness", "quantity", "rate", "amount", "count", "lat", "lon",
    "discharge", "hfl", "soffit_level", "eirr", "econ_cost", "econ_benefit", "net_benefit",
}
CH_ROLES = ("chainage", "ch_from", "ch_to")
SIDED_ROLES = {"structure_type", "span", "width", "carriageway_width", "structure_length", "structure_part"}
PERCENT_ROLES = ("gradient", "grade_in", "grade_out")

_EXISTING_H = re.compile(r"\bexisting\b|\bold\b", re.I)
_DESIGN_H = re.compile(r"\bdesign\b|\bproposed\b|\brevised\b", re.I)
_NIL_ROW = re.compile(r"^\s*(nil|none|not\s+applicable)\s*\.?\s*$", re.I)
_COUNT_LABEL = re.compile(r"\bno\.?\s*of\b|\bnos\.?\s*of\b|\bnumber\s+of\b|\btotal\b", re.I)
_BARE_METRES = re.compile(r"^\s*\d{4,7}(\.\d+)?\s*m?\s*$")


@dataclass
class Layout:
    """What each column of a table holds."""

    roles: list[str | None]
    frame: str | None = None                  # existing | design | None (not said in the headings)
    existing_roles: list[str | None] | None = None  # second reading of a table that gives the existing
                                                    # structure and the proposal in one row


def parse_span(text: str) -> dict[str, Any]:
    """'3 x 25.0' -> 3 spans of 25 m; '1 x 6.0 x 4.0' -> one 6 m x 4 m box cell."""
    out: dict[str, Any] = {}
    groups = list(_SPAN.finditer(text or ""))
    if groups:
        m = groups[0]
        out["n_spans"] = int(m.group(1))
        out["span_m"] = float(m.group(2))
        if m.group(3):
            out["cell_height_m"] = float(m.group(3))
        out["span_total_m"] = round(out["n_spans"] * out["span_m"], 3)
        if len(groups) > 1 and "+" in text and not any(g.group(3) for g in groups):
            # "4x30 + 4x35 + 4x30": spans of several lengths
            out["n_spans"] = sum(int(g.group(1)) for g in groups)
            out["span_m"] = max(float(g.group(2)) for g in groups)
            out["span_total_m"] = round(sum(int(g.group(1)) * float(g.group(2)) for g in groups), 3)
            out["mixed_spans"] = True
    d = _DIA.search(text or "")
    if d:
        dia = float(d.group(1))
        if (d.group(2) or "").lower() == "mm" or dia > 10:
            dia = dia / 1000.0
        out["pipe_dia_m"] = dia
    return out


def _side(header: str) -> str | None:
    if _EXISTING_H.search(header):
        return "E"
    if _DESIGN_H.search(header):
        return "P"
    return None


def _first_wins(roles: list[str | None]) -> list[str | None]:
    """Only the first column of a role carries it; a repeated heading keeps the first."""
    out: list[str | None] = []
    for role in roles:
        out.append(role if role is None or role not in out else None)
    return out


def _traffic_roles(table: Table, base: list[str | None]) -> list[str | None] | None:
    """Roles of a classified traffic count (vehicle classes as columns), or None for any other table.

    Each vehicle column keeps its own role (``veh:truck:7``), as a count may split one class over
    several columns (two-axle and three-axle trucks).
    """
    lex = lexicon()
    traffic = [lex.role_of(h, traffic=True) for h in table.header]
    classes = [r for r in traffic if r and r.startswith("veh:")]
    if len(classes) < 3 or not {"total_pcu", "total_vehicles"} & set(traffic):
        return None
    roles: list[str | None] = []
    for col, (t, b) in enumerate(zip(traffic, base)):
        if t and t.startswith("veh:"):
            roles.append(f"{t}:{col}")
        else:
            roles.append(t or (b if b in CH_ROLES or b == "sl" else None))
    return roles


def table_layout(table: Table) -> Layout:
    lex = lexicon()
    base = [lex.role_of(h) for h in table.header]
    traffic = _traffic_roles(table, base)
    if traffic is not None:
        return Layout(roles=_first_wins(traffic), frame="design" if any(r in CH_ROLES for r in traffic) else None)
    # A bridge's total width is still a structure width.
    context = " ".join(filter(None, [table.caption, table.section]))
    if "tcs_type" not in base and not re.search(r"cross[\s-]*section|\btcs\b", context, re.I):
        base = ["width" if r == "formation_width_m" else r for r in base]
    side = [_side(h) for h in table.header]
    ch_cols = [i for i, r in enumerate(base) if r in CH_ROLES]
    existing_ch = [i for i in ch_cols if side[i] == "E"]
    other_ch = [i for i in ch_cols if side[i] != "E"]
    if existing_ch and other_ch:
        frame = "design" if any(side[i] == "P" for i in other_ch) else None
    elif existing_ch:
        frame = "existing"
    else:
        frame = "design" if any(side[i] == "P" for i in other_ch) else None

    e_sided = {base[i] for i in range(len(base)) if side[i] == "E" and base[i] in SIDED_ROLES}
    p_sided = {base[i] for i in range(len(base)) if side[i] == "P" and base[i] in SIDED_ROLES}
    if existing_ch and other_ch and e_sided and p_sided:
        # One row gives the existing structure and what is proposed in its place.
        proposed = [None if side[i] == "E" and (r in SIDED_ROLES or r in CH_ROLES) else r for i, r in enumerate(base)]
        existing = [None if side[i] != "E" and (r in SIDED_ROLES or r in CH_ROLES) else r for i, r in enumerate(base)]
        for i in other_ch:
            existing[i] = "design_" + base[i]
        for i in existing_ch:
            proposed[i] = "existing_" + base[i]
        return Layout(roles=_first_wins(proposed), frame=frame or "design", existing_roles=_first_wins(existing))
    if existing_ch and other_ch:
        for i in existing_ch:
            base[i] = "existing_" + base[i]
    return Layout(roles=_first_wins(base), frame=frame)


def table_roles(table: Table) -> list[str | None]:
    return table_layout(table).roles


def is_nil(table: Table) -> bool:
    """A table printed only to say that there is nothing to list."""
    filled = [c for row in table.rows for c in row if c]
    return len(table.rows) <= 2 and bool(filled) and all(_NIL_ROW.match(c) for c in filled)


def _label_value_counts(table: Table) -> bool:
    """A table without headings whose rows read 'No. of Minor Bridges | 20'."""
    if any(table.header) or len(table.rows) < 2:
        return False
    hits = sum(1 for row in table.rows if any(_COUNT_LABEL.search(c) for c in row if c))
    return hits >= max(2, len(table.rows) // 2)


def table_kind(table: Table, roles: list[str | None]) -> str | None:
    have = {r for r in roles if r}
    context = " ".join(filter(None, [table.caption, table.section])).lower()
    if not any(table.header):
        return "count" if _label_value_counts(table) else None
    if any(r.startswith("veh:") for r in have):
        return "traffic_count"
    if {"quantity", "rate", "amount"} <= have:
        return "boq"
    located = bool({"chainage", "ch_from"} & have)
    if "eirr" in have and not located:
        return "eirr"
    if "year" in have and {"econ_benefit", "net_benefit"} & have and not located:
        return "economic"
    if located and "hfl" in have and {"discharge", "soffit_level"} & have and "span" not in have:
        # A structure list with spans keeps its kind; its HFL columns ride along.
        return "hydrology"
    if located and ("k_value" in have or {"grade_in", "grade_out"} <= have):
        return "vcurve"
    if "radius" in have and located:
        return "curve"
    if "gradient" in have and located:
        return "gradient"
    if "layer" in have and "thickness" in have:
        return "layer"
    if "modified_provision" in have and "description" in have:
        return "deviation"
    if located and LAND_ROLES & have:
        if re.search(r"deviat|relax", context):
            return "deviation"
        return "row"
    if not located and {"tcs_type", "formation_width_m"} <= have:
        return "tcs_width"
    if "ch_from" in have and "ch_to" in have:
        if "span" in have or "structure_type" in have:
            return "structure"
        return "segment"
    if "chainage" in have:
        if re.search(r"median\s+opening", context):
            return "median"
        if {"junction_type", "cross_road"} & have or re.search(r"junction|intersection", context):
            return "junction"
        if {"structure_type", "span"} & have or lexicon().structure_type(context):
            return "structure"
        if "facility" in have or any(re.search(p, context) for _, p in FACILITY_WORDS):
            return "facility"
        return "location"
    if "count" in have and ({"description", "structure_type", "facility"} & have):
        return "count"
    if "amount" in have and "description" in have:
        return "abstract"
    return None


def _scope(doc_kind: str, *texts: str | None, frame: str | None = None) -> str:
    text = " ".join(t for t in texts if t)
    if _EXISTING.search(text) and not _PROPOSED.search(text):
        return "existing"
    if _PROPOSED.search(text):
        return "proposed"
    if frame == "existing":
        return "existing"  # listed by existing chainage only: an inventory of what is there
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


def _column_units(table: Table, roles: list[str | None]) -> dict[int, str]:
    """How to read a bare number in each chainage column: as kilometres or as metres."""
    units: dict[int, str] = {}
    for col, role in enumerate(roles):
        if role is None or not role.endswith(("chainage", "ch_from", "ch_to")):
            continue
        header = table.header[col].lower()
        cells = [row[col] for row in table.rows if col < len(row) and row[col]]
        metres = re.search(r"\(\s*m\s*\)", header) or any(_BARE_METRES.match(c.replace(",", "")) for c in cells)
        units[col] = "m" if metres else "km"
    return units


def _fraction_columns(table: Table, roles: list[str | None]) -> set[int]:
    """Grade columns written as a fraction (0.025) and not as a percentage (2.5)."""
    out: set[int] = set()
    for col, role in enumerate(roles):
        if role not in PERCENT_ROLES or "%" in table.header[col]:
            continue
        values = [parse_number(row[col]) for row in table.rows if col < len(row) and row[col] and "%" not in row[col]]
        values = [v for v in values if v is not None]
        if len(values) >= 3 and max(abs(v) for v in values) < 0.2:
            out.add(col)
    return out


def _count_records(doc: Document, table: Table) -> list[Record]:
    """Rows such as '(d) | No. of Minor Bridges | 20' of a table without headings."""
    lex = lexicon()
    records: list[Record] = []
    for i, row in enumerate(table.rows):
        texts = [c for c in row if c]
        label = max((c for c in texts if not parse_number(c) or re.search(r"[A-Za-z]{3}", c)), key=len, default="")
        if not label or not _COUNT_LABEL.search(label):
            continue
        value_text = next((c for c in reversed(texts) if c is not label), "")
        value = 0.0 if _BLANK.match(value_text) or _NIL_ROW.match(value_text) else parse_number(value_text)
        if value is None:
            continue
        kind = lex.structure_type(label)
        source = Source(
            doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, page=table.page, sheet=table.sheet,
            table=table.index, row=i + 1,
            bbox=table.row_bboxes[i] if i < len(table.row_bboxes) else None,
            caption=table.caption or table.section, snippet=" | ".join(texts),
        )
        rec = Record(
            id=f"{doc.id}:t{table.index}:r{i + 1}", kind="count", doc_id=doc.id, doc_name=doc.name,
            doc_kind=doc.kind, table=table.index, row=i + 1, group="stated_counts",
            attrs={"label": label, "count": float(value), "origin": "table"},
            sources={"_row": source, "count": source},
        )
        if kind:
            rec.attrs["type"] = kind
        rec.scope = _scope(doc.kind, table.caption, table.section, label)
        records.append(rec)
    return records


def records_from_table(doc: Document, table: Table) -> tuple[str | None, list[Record]]:
    lex = lexicon()
    layout = table_layout(table)
    kind = table_kind(table, layout.roles)
    if kind is None:
        return None, []
    if kind == "count" and not any(table.header):
        return kind, _count_records(doc, table)
    if is_nil(table):
        return kind, []
    group = _group_key(table, kind, layout.roles)
    caption_type = lex.structure_type(" ".join(filter(None, [table.caption])))
    section_type = lex.structure_type(table.section or "")
    records: list[Record] = []
    views: list[tuple[list[str | None], str | None, str | None, str]] = [(layout.roles, layout.frame, None, "")]
    if layout.existing_roles is not None and kind == "structure":
        views = [(layout.roles, "design", "proposed", ""), (layout.existing_roles, "existing", "existing", ":e")]
    units = {id(v[0]): _column_units(table, v[0]) for v in views}
    fractions = _fraction_columns(table, layout.roles)

    for i, row in enumerate(table.rows):
        row_no = i + 1
        bbox = table.row_bboxes[i] if i < len(table.row_bboxes) else None
        refs = table.cell_refs[i] if i < len(table.cell_refs) else []

        for roles, frame, forced_scope, suffix in views:
            cells = list(row) + [""] * (len(roles) - len(row))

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
                id=f"{doc.id}:t{table.index}:r{row_no}{suffix}",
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
            row_frame = frame

            for col, role in enumerate(roles):
                if role is None or col >= len(cells):
                    continue
                text = cells[col]
                header = table.header[col].lower()
                if kind == "traffic_count" and role.startswith("veh:") and _BLANK.match(text):
                    text = "0"  # a dash in a count is no vehicles of that class
                if _BLANK.match(text):
                    if role not in ("sl", "remarks", "side", "name", "structure_part") and not role.startswith(("existing_", "design_")):
                        blanks.append(table.header[col])
                    continue
                value: Any = text
                if role.endswith(("chainage", "ch_from", "ch_to")):
                    unit = units[id(roles)].get(col, "km")
                    rng = parse_chainage_range(text) if role == "chainage" else None
                    if rng:
                        rec.attrs["ch_from"], rec.attrs["ch_to"] = rng
                        rec.sources["ch_from"] = rec.sources["ch_to"] = source(col, text)
                        value = (rng[0] + rng[1]) / 2.0
                    else:
                        value = parse_chainage(text, plain_unit=unit)
                    if value is None:
                        continue
                    if role == "chainage" and _EXISTING_H.search(text) and not _DESIGN_H.search(text):
                        row_frame = "existing"  # the cell itself says "Existing Ch 12+250"
                elif role in ("length", "structure_length", "curve_length"):
                    value = parse_number(text)
                    if value is None:
                        continue
                    if "km" in header:
                        value *= 1000.0
                    role = {"length": "length_m", "structure_length": "total_length_m"}.get(role, role)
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
                elif role == "lateral_clearance":
                    parsed = parse_span(text)
                    value = parsed.get("span_m") if parsed.get("span_m") is not None else parse_number(text)
                    if value is None:
                        continue
                elif role == "tcs_type" and "formation_width_m" not in roles:
                    width = re.search(r"\b(?:total|formation)\s+width\s*[:=-]?\s*(\d+(?:\.\d+)?)\s*m\b", text, re.I)
                    if width:
                        rec.attrs["formation_width_m"] = float(width.group(1))
                        rec.sources["formation_width_m"] = source(col, text)
                        value = text[:width.start()].rstrip(" (:-,") or text
                elif role in LAND_ROLES or role == "formation_width_m":
                    # Do not turn a width range or a combined left/right entry into a single width.
                    unit = r"ha|hectares?" if role == "land_area_ha" else r"m|metres?"
                    if re.search(r"\b(mm|cm|km|sq|m2|m²|acres?)\b", header):
                        continue
                    if not re.fullmatch(rf"\d[\d,]*(?:\.\d+)?\s*(?:{unit})?\.?", text.strip(), re.I):
                        continue
                    value = parse_number(text)
                    if value is None:
                        continue
                elif role.startswith("veh:") or role in ("total_pcu", "total_vehicles"):
                    value = parse_number(text)
                    if value is None:
                        continue
                elif role in NUMERIC_ROLES:
                    value = parse_number(text)
                    twin = _SPAN.fullmatch(text.strip()) if role in ("width", "carriageway_width") else None
                    if twin and not twin.group(3):
                        value = int(twin.group(1)) * float(twin.group(2))  # "2 x 12.5": two carriageways
                    if value is None:
                        continue
                    if col in fractions:
                        value = round(value * 100.0, 4)
                rec.attrs[role] = value
                rec.sources[role] = source(col, text)

            if blanks:
                rec.attrs["_blank"] = blanks
            if row_frame:
                rec.attrs["frame"] = row_frame

            if kind == "structure":
                if "type" not in rec.attrs:
                    guess = (
                        lex.structure_type(str(rec.attrs.get("description", "")))
                        or lex.structure_type(str(rec.attrs.get("remarks", "")))
                        or caption_type
                        or section_type
                        or lex.structure_type(str(rec.attrs.get("crossing_type", "")))
                    )
                    if guess:
                        rec.attrs["type"] = guess
                if "chainage" not in rec.attrs and "ch_from" in rec.attrs and "ch_to" in rec.attrs:
                    rec.attrs["chainage"] = (rec.attrs["ch_from"] + rec.attrs["ch_to"]) / 2.0
                    rec.sources["chainage"] = rec.sources["ch_from"]
                if "chainage" not in rec.attrs and not rec.is_total:
                    continue
                rec.scope = forced_scope or _scope(
                    doc.kind, table.caption, table.section, str(rec.attrs.get("remarks", "")), frame=row_frame
                )
            elif kind in ("segment", "gradient", "row"):
                if not rec.is_total and ("ch_from" not in rec.attrs or "ch_to" not in rec.attrs):
                    continue
                rec.scope = _scope(doc.kind, table.caption, table.section, frame=frame)
            elif kind in ("junction", "facility", "location", "median"):
                if "chainage" not in rec.attrs and not rec.is_total:
                    continue
                rec.scope = _scope(doc.kind, table.caption, table.section, frame=frame)
                if kind == "facility":
                    own = " ".join(str(rec.attrs.get(k, "")) for k in ("facility", "description"))
                    for text in (own, table.caption or ""):
                        hit = next((name for name, pattern in FACILITY_WORDS if re.search(pattern, text, re.I)), None)
                        if hit:
                            rec.attrs["type"] = hit
                            break
            elif kind == "traffic_count":
                if not any(k.startswith("veh:") or k in ("total_pcu", "total_vehicles") for k in rec.attrs):
                    continue
                # A numeric column that is no known vehicle class: its vehicles are in the totals,
                # but the reader cannot add them up or give them a PCU factor.
                unread = [table.header[c] for c, r in enumerate(roles)
                          if r is None and c < len(cells) and parse_number(cells[c]) is not None
                          and not re.search(r"[A-Za-z]{2}", cells[c])]
                if unread:
                    rec.attrs["_unread"] = unread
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
            elif kind in ("curve", "vcurve"):
                if "chainage" not in rec.attrs and "ch_from" in rec.attrs:
                    rec.attrs["chainage"] = rec.attrs["ch_from"]
                    rec.sources["chainage"] = rec.sources["ch_from"]
                if "chainage" not in rec.attrs or rec.is_total:
                    continue
                if kind == "curve" and "radius" not in rec.attrs:
                    continue
                if kind == "vcurve" and not ({"k_value", "grade_in", "grade_out"} & set(rec.attrs)):
                    continue
            elif kind == "layer":
                if "thickness" not in rec.attrs:
                    continue
            elif kind == "hydrology":
                if "chainage" not in rec.attrs or rec.is_total or "hfl" not in rec.attrs:
                    continue
                if "type" not in rec.attrs:
                    guess = lex.structure_type(str(rec.attrs.get("description", "")))
                    if guess:
                        rec.attrs["type"] = guess
                rec.scope = _scope(doc.kind, table.caption, table.section, frame=row_frame)
            elif kind == "economic":
                if rec.is_total or not ({"econ_benefit", "net_benefit"} & set(rec.attrs)):
                    continue
                year = str(rec.attrs.get("year", ""))
                if not re.search(r"\d", year) or re.search(r"\b(npv|e?irr|b\s*/\s*c|ratio|discount)", year, re.I):
                    continue  # a summary row under the stream: NPV, EIRR, B/C ratio
            elif kind == "eirr":
                if "eirr" not in rec.attrs:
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
                                attrs={
                                    "name": param,
                                    "value": rec.attrs["thickness"],
                                    "origin": "table",
                                    "context": " ".join(filter(None, [table.caption, table.section]))[:200],
                                },
                                sources={"_row": rec.sources["thickness"], "value": rec.sources["thickness"]},
                            )
                        )
                        break
    return kind, records
