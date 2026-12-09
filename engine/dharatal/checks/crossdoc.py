"""Checks that compare one document of the DPR against another."""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from typing import Any

from ..extract.lexicon import lexicon
from ..extract.narrative import parameter_defs
from ..ingest.classify import DOC_KINDS
from ..models import Evidence, Record
from .base import ReviewContext, consistency, ev, fmt, km

GENERIC = {"bridge", "culvert", "structure", None}
HEAVY_FAMILIES = {"bridge", "underpass", "overpass", "rail"}
REFERENCE_KIND = {"proposed": "schedule_b", "existing": "schedule_a"}


def _doc_label(rec: Record) -> str:
    return DOC_KINDS.get(rec.doc_kind, rec.doc_name).split(" (")[0] if rec.doc_kind != "unknown" else rec.doc_name


def _unique(rows: list[Record]) -> list[Record]:
    """One record per structure inside a document (a summary and a detailed table can both list it)."""
    lex = lexicon()
    out: list[Record] = []
    for r in sorted(rows, key=lambda r: (r.get("chainage"), -len(r.attrs))):
        fam = lex.family(r.get("type"))
        twin = next(
            (o for o in out if lex.family(o.get("type")) == fam and abs(o.get("chainage") - r.get("chainage")) <= 1.0),
            None,
        )
        if twin is None:
            out.append(r)
        else:
            for k, v in r.attrs.items():
                if k not in twin.attrs:
                    twin.attrs[k] = v
                    if k in r.sources:
                        twin.sources[k] = r.sources[k]
    return out


def registers(ctx: ReviewContext) -> dict[str, dict[str, list[Record]]]:
    """scope -> doc_id -> unique structure records."""
    out: dict[str, dict[str, list[Record]]] = {"proposed": defaultdict(list), "existing": defaultdict(list)}
    for r in ctx.of_kind("structure"):
        if r.get("chainage") is None or r.get("type") is None:
            continue
        out[r.scope or "proposed"][r.doc_id].append(r)
    return {scope: {d: _unique(rows) for d, rows in docs.items()} for scope, docs in out.items()}


def _reference(ctx: ReviewContext, scope: str, regs: dict[str, list[Record]]) -> str | None:
    if not regs:
        return None
    wanted = REFERENCE_KIND[scope]
    for doc_id, rows in regs.items():
        if rows and rows[0].doc_kind == wanted:
            return doc_id
    return max(regs, key=lambda d: len(regs[d]))


def _match(a_rows: list[Record], b_rows: list[Record], tol: float) -> tuple[list[tuple[Record, Record]], list[Record], list[Record]]:
    lex = lexicon()
    cands = []
    for i, a in enumerate(a_rows):
        fa = lex.family(a.get("type"))
        for j, b in enumerate(b_rows):
            if lex.family(b.get("type")) != fa:
                continue
            d = abs(a.get("chainage") - b.get("chainage"))
            if d <= tol:
                cands.append((d, i, j))
    cands.sort()
    used_a: set[int] = set()
    used_b: set[int] = set()
    pairs = []
    for _, i, j in cands:
        if i in used_a or j in used_b:
            continue
        used_a.add(i)
        used_b.add(j)
        pairs.append((a_rows[i], b_rows[j]))
    return (
        pairs,
        [a for i, a in enumerate(a_rows) if i not in used_a],
        [b for j, b in enumerate(b_rows) if j not in used_b],
    )


def structure_reconciliation(ctx: ReviewContext) -> None:
    lex = lexicon()
    run_missing = ctx.start("XD-02", "Every structure appears in every structure list", "cross_document")
    run_attr = ctx.start("XD-03", "A structure has the same particulars in every document", "cross_document")
    tol = ctx.tolerances["link_m"]
    window = ctx.tolerances["link_window_m"]
    note = ctx.tolerances["chainage_note_m"]

    for scope, regs in registers(ctx).items():
        ref_id = _reference(ctx, scope, regs)
        if ref_id is None:
            continue
        ref_rows = regs[ref_id]
        entities = {
            r.id: {
                "id": r.id,
                "scope": scope,
                "type": r.get("type"),
                "label": lex.label(r.get("type")),
                "chainage": r.get("chainage"),
                "mentions": [_mention(r)],
            }
            for r in ref_rows
        }
        for doc_id, rows in regs.items():
            if doc_id == ref_id or len(rows) < 1:
                continue
            fam_other = Counter(lex.family(r.get("type")) for r in rows)
            fam_ref = Counter(lex.family(r.get("type")) for r in ref_rows)
            pairs, only_ref, only_other = _match(ref_rows, rows, tol)
            ref_label, other_label = _doc_label(ref_rows[0]), _doc_label(rows[0])

            for a, b in pairs:
                run_attr.examined += 1
                entities[a.id]["mentions"].append(_mention(b))
                diffs: list[tuple[str, str, str, str, str]] = []  # attr, label, a, b, severity
                ta, tb = a.get("type"), b.get("type")
                if ta != tb and ta not in GENERIC and tb not in GENERIC:
                    diffs.append(("type", "Structure type", lex.label(ta), lex.label(tb), "major"))
                if a.get("n_spans") and b.get("n_spans"):
                    if a.get("n_spans") != b.get("n_spans") or abs(a.get("span_m") - b.get("span_m")) > 0.05:
                        diffs.append(("span_text", "Span arrangement", str(a.get("span_text")), str(b.get("span_text")), "major"))
                for attr, label, unit, sev, rel in (
                    ("total_length_m", "Total length", " m", "major", 0.02),
                    ("width", "Width", " m", "minor", 0.0),
                    ("vertical_clearance", "Vertical clearance", " m", "major", 0.0),
                ):
                    va, vb = a.get(attr), b.get(attr)
                    if va is not None and vb is not None and abs(va - vb) > max(0.05, rel * max(va, vb)):
                        diffs.append((attr, label, f"{fmt(va)}{unit}", f"{fmt(vb)}{unit}", sev))
                shift = abs(a.get("chainage") - b.get("chainage"))
                if shift > note:
                    diffs.append(("chainage", "Chainage", km(a.get("chainage")), km(b.get("chainage")), "minor"))
                if not diffs:
                    continue
                severity = "major" if any(d[4] == "major" for d in diffs) else "minor"
                what = "; ".join(f"{d[1]}: {d[2]} against {d[3]}" for d in diffs)
                evidence = []
                for attr, label, va, vb, _ in diffs:
                    evidence.append(ev(f"{label} in {ref_label}", a, attr, va))
                    evidence.append(ev(f"{label} in {other_label}", b, attr, vb))
                ctx.flag(
                    run_attr,
                    key=[scope, a.get("type"), round(a.get("chainage")), doc_id, *[d[0] for d in diffs]],
                    severity=severity,
                    title=f"{lex.label(ta)} at {km(a.get('chainage'))}: {ref_label} and {other_label} disagree on {', '.join(d[1].lower() for d in diffs)}",
                    detail=f"The same {scope} structure is described differently. {what}.",
                    evidence=evidence,
                    requirement=consistency(
                        "A structure must have the same type, chainage, span arrangement and dimensions in the "
                        "technical schedules, the report, the drawings and the estimate."
                    ),
                    action=f"Decide the correct particulars. Then correct {ref_label} or {other_label}, and the GAD and quantities that follow from it.",
                    subject=f"{lex.label(ta)} at {km(a.get('chainage'))}",
                    chainage=a.get("chainage"),
                )

            leftover = list(only_other)
            for a in only_ref:
                fam = lex.family(a.get("type"))
                if not fam_other.get(fam):
                    continue  # the other document does not list this family at all
                run_missing.examined += 1
                near = min(
                    (b for b in leftover if lex.family(b.get("type")) == fam),
                    key=lambda b: abs(b.get("chainage") - a.get("chainage")),
                    default=None,
                )
                if near is not None and abs(near.get("chainage") - a.get("chainage")) <= window:
                    leftover.remove(near)
                    entities[a.id]["mentions"].append(_mention(near))
                    d = abs(near.get("chainage") - a.get("chainage"))
                    ctx.flag(
                        run_attr,
                        key=[scope, a.get("type"), round(a.get("chainage")), doc_id, "shift"],
                        severity="major",
                        title=f"{lex.label(a.get('type'))}: chainage {km(a.get('chainage'))} in {ref_label} but {km(near.get('chainage'))} in {other_label}",
                        detail=f"The two documents place what appears to be the same structure {fmt(d)} m apart.",
                        evidence=[
                            ev(f"Chainage in {ref_label}", a, "chainage", km(a.get("chainage"))),
                            ev(f"Chainage in {other_label}", near, "chainage", km(near.get("chainage"))),
                        ],
                        requirement=consistency("A structure must be at the same chainage in every document."),
                        action="Confirm the chainage from the plan and profile drawing. Correct the document that is wrong.",
                        subject=f"{lex.label(a.get('type'))} at {km(a.get('chainage'))}",
                        chainage=a.get("chainage"),
                        confidence=0.8,
                    )
                    continue
                ctx.flag(
                    run_missing,
                    key=[scope, a.get("type"), round(a.get("chainage")), doc_id, "absent"],
                    severity="critical" if fam in HEAVY_FAMILIES else "major",
                    title=f"{lex.label(a.get('type'))} at {km(a.get('chainage'))} is in {ref_label} but not in {other_label}",
                    detail=(
                        f"{ref_label} lists this {scope} structure. {other_label} lists {fam_other[fam]} structure(s) of the "
                        f"same family, but none within {fmt(window)} m of this chainage."
                    ),
                    evidence=[ev(f"Listed in {ref_label}", a)] + [_table_evidence(f"List searched in {other_label}", rows, fam)],
                    requirement=consistency(
                        "Every structure in the technical schedules must also be in the report, the drawings and the estimate, and the reverse."
                    ),
                    action=f"Add the structure to {other_label}, or remove it from {ref_label} if it is not proposed. Correct the count and the cost.",
                    subject=f"{lex.label(a.get('type'))} at {km(a.get('chainage'))}",
                    chainage=a.get("chainage"),
                )
            for b in leftover:
                fam = lex.family(b.get("type"))
                if not fam_ref.get(fam):
                    continue
                run_missing.examined += 1
                entities[b.id] = {
                    "id": b.id,
                    "scope": scope,
                    "type": b.get("type"),
                    "label": lex.label(b.get("type")),
                    "chainage": b.get("chainage"),
                    "mentions": [_mention(b)],
                }
                ctx.flag(
                    run_missing,
                    key=[scope, b.get("type"), round(b.get("chainage")), doc_id, "extra"],
                    severity="critical" if fam in HEAVY_FAMILIES else "major",
                    title=f"{lex.label(b.get('type'))} at {km(b.get('chainage'))} is in {other_label} but not in {ref_label}",
                    detail=(
                        f"{other_label} lists this {scope} structure. {ref_label} has no structure of the same family "
                        f"within {fmt(window)} m of this chainage."
                    ),
                    evidence=[ev(f"Listed in {other_label}", b)] + [_table_evidence(f"List searched in {ref_label}", ref_rows, fam)],
                    requirement=consistency(
                        "Every structure in the report, the drawings and the estimate must also be in the technical schedules."
                    ),
                    action=f"Add the structure to {ref_label} if it is proposed, or remove it from {other_label}.",
                    subject=f"{lex.label(b.get('type'))} at {km(b.get('chainage'))}",
                    chainage=b.get("chainage"),
                )
        ctx.entities.extend(entities.values())


def _mention(r: Record) -> dict[str, Any]:
    s = r.src("chainage")
    return {
        "doc_id": r.doc_id,
        "doc_name": r.doc_name,
        "doc_kind": r.doc_kind,
        "page": s.page,
        "sheet": s.sheet,
        "row": r.row,
        "type": r.get("type"),
        "chainage": r.get("chainage"),
        "span": r.get("span_text"),
        "length": r.get("total_length_m"),
        "width": r.get("width"),
    }


def _table_evidence(label: str, rows: list[Record], family: str) -> Evidence:
    lex = lexicon()
    same = [r for r in rows if lex.family(r.get("type")) == family]
    first = same[0]
    source = first.src()
    return Evidence(
        label=label,
        value=f"{len(same)} {family} row(s), {km(same[0].get('chainage'))} to {km(same[-1].get('chainage'))}",
        doc_id=source.doc_id,
        doc_name=source.doc_name,
        doc_kind=source.doc_kind,
        page=source.page,
        sheet=source.sheet,
        table=source.table,
        caption=source.caption,
        snippet=source.caption,
    )


def parameter_conflicts(ctx: ReviewContext) -> None:
    run = ctx.start("XD-01", "Key project parameters have one value across the DPR", "cross_document")
    defs = parameter_defs()
    by_name: dict[str, list[Record]] = defaultdict(list)
    for r in ctx.of_kind("param"):
        by_name[r.get("name")].append(r)
    for name, recs in by_name.items():
        d = defs.get(name)
        if d is None or d.get("compare") is False:
            continue
        run.examined += 1
        tol = float(d.get("tolerance", 0))
        groups: list[tuple[float, list[Record]]] = []
        for r in recs:
            v = r.get("value")
            for g in groups:
                if abs(g[0] - v) <= tol:
                    g[1].append(r)
                    break
            else:
                groups.append((v, [r]))
        if len(groups) < 2:
            continue
        groups.sort(key=lambda g: -len(g[1]))
        unit = d["unit"]
        listing = "; ".join(
            f"{fmt(v, 3)} {unit} ({len(rs)} place{'s' if len(rs) != 1 else ''}, first at {rs[0].src().locator()})"
            for v, rs in groups
        )
        evidence = []
        for v, rs in groups[:4]:
            for r in rs[:2]:
                evidence.append(ev(f"{d['label']} = {fmt(v, 3)} {unit}", r, "value", f"{fmt(v, 3)} {unit}"))
        severity = "minor" if name == "design_speed_kmph" else d.get("severity", "major")
        ctx.flag(
            run,
            key=[name, *sorted(round(g[0], 3) for g in groups)],
            severity=severity,
            title=f"{d['label']} is stated as {' and '.join(fmt(g[0], 3) for g in groups[:4])} {unit}",
            detail=f"The DPR gives {len(groups)} different values. {listing}.",
            evidence=evidence,
            requirement=consistency(f"{d['label']} must have one value in every volume, unless the difference is explained where it is stated."),
            action=(
                "Confirm that each lower value is an approved deviation listed in Schedule D. Otherwise make the volumes agree."
                if name == "design_speed_kmph"
                else "Decide the correct value. Make every volume agree with it, and correct the designs and quantities that use it."
            ),
            subject=d["label"],
            confidence=0.85 if all(r.get("origin") == "table" for r in recs) else 0.75,
        )


def count_reconciliation(ctx: ReviewContext) -> None:
    lex = lexicon()
    run = ctx.start("XD-04", "Stated counts equal the number of items listed", "cross_document")
    regs = registers(ctx)
    listed: dict[tuple[str, str], list[Record]] = {}
    ref_label: dict[str, str] = {}
    for scope, docs in regs.items():
        ref_id = _reference(ctx, scope, docs)
        if ref_id is None:
            continue
        ref_label[scope] = _doc_label(docs[ref_id][0])
        for r in docs[ref_id]:
            listed.setdefault((scope, r.get("type")), []).append(r)
            fam = lex.family(r.get("type"))
            if fam:
                listed.setdefault((scope, f"family:{fam}"), []).append(r)
    facilities: dict[str, list[Record]] = defaultdict(list)
    for r in ctx.of_kind("facility"):
        if r.get("type"):
            facilities[r.get("type")].append(r)

    for c in ctx.of_kind("count"):
        kind, scope = c.get("type"), c.scope or "proposed"
        if not kind:
            continue
        if kind in facilities or kind in ("toll_plaza", "bus_bay", "truck_lay_by", "rest_area"):
            rows = facilities.get(kind, [])
            if not rows:
                continue
            where = "the facility list"
        else:
            key = (scope, f"family:{kind}") if kind in ("bridge", "culvert") else (scope, kind)
            rows = listed.get(key, [])
            fam = kind if kind in ("bridge", "culvert") else lex.family(kind)
            if not rows and not listed.get((scope, f"family:{fam}")):
                continue  # no list of this family to count against
            where = ref_label.get(scope, "the structure list")
        if rows and rows[0].doc_id == c.doc_id and rows[0].ltable == c.ltable:
            continue
        run.examined += 1
        stated, counted = int(c.get("count")), len(rows)
        if stated == counted:
            continue
        from_text = c.get("origin") == "text"
        label = lex.label(kind) if kind in lex.labels else str(c.get("label"))
        evidence = [ev("Stated count", c, "count", str(stated))]
        if rows:
            evidence.append(ev(f"First of {counted} listed in {where}", rows[0]))
            evidence.append(ev(f"Last of {counted} listed in {where}", rows[-1]))
        ctx.flag(
            run,
            key=[kind, scope, c.doc_id, stated, counted],
            severity="minor" if from_text else "major",
            title=f"{_doc_label(c)} states {stated} {label.lower()}(s); {where} lists {counted}",
            detail=(
                f"Count stated: {stated}. Rows counted in {where} ({scope}): {counted}. "
                "A wrong count carries into the cost estimate and the scope of work."
            ),
            evidence=evidence,
            requirement=consistency("A summary count must equal the number of items in the list it summarises."),
            action="Reconcile the count with the list. Correct whichever is wrong, and the estimate if it uses the count.",
            subject=f"Count of {label.lower()}",
            confidence=0.6 if from_text else 0.9,
        )


def tcs_reconciliation(ctx: ReviewContext) -> None:
    run = ctx.start("XD-05", "Cross-section lengths agree across documents and with the project length", "cross_document")
    per_doc: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    first: dict[tuple[str, str], Record] = {}
    for r in ctx.of_kind("segment"):
        if r.group != "tcs" or r.get("ch_from") is None:
            continue
        kind = re.sub(r"\s+", " ", str(r.get("tcs_type", r.get("description", "")))).strip().upper()
        if not kind:
            continue
        length = r.get("ch_to") - r.get("ch_from")
        per_doc[r.doc_id][kind] += length
        first.setdefault((r.doc_id, kind), r)
    doc_ids = list(per_doc)
    for i, a in enumerate(doc_ids):
        for b in doc_ids[i + 1 :]:
            for kind in sorted(set(per_doc[a]) | set(per_doc[b])):
                run.examined += 1
                la, lb = per_doc[a].get(kind, 0.0), per_doc[b].get(kind, 0.0)
                if abs(la - lb) <= ctx.tolerances["length_m"]:
                    continue
                ra, rb = first.get((a, kind)), first.get((b, kind))
                evidence = []
                if ra:
                    evidence.append(ev(f"{kind} in {ra.doc_name}: {fmt(la)} m in total", ra))
                if rb:
                    evidence.append(ev(f"{kind} in {rb.doc_name}: {fmt(lb)} m in total", rb))
                ctx.flag(
                    run,
                    key=["tcs", kind, a, b],
                    severity="major",
                    title=f"Length of cross-section {kind} is {fmt(la)} m in {ctx.doc(a).name} and {fmt(lb)} m in {ctx.doc(b).name}",
                    detail=f"The two documents give different total lengths for {kind}. Difference: {fmt(abs(la - lb))} m.",
                    evidence=evidence,
                    requirement=consistency("The length under each typical cross-section must be the same in the schedule, the drawings and the estimate."),
                    action="Reconcile the cross-section schedule. Correct the earthwork and pavement quantities that use these lengths.",
                    subject=f"Cross-section {kind}",
                )
    stated = _majority_param(ctx, "project_length_km")
    if stated is None and ctx.particulars.get("length_km"):
        stated = (float(ctx.particulars["length_km"]), None)
    if stated is None:
        return
    for doc_id, kinds in per_doc.items():
        run.examined += 1
        covered = sum(kinds.values())
        if abs(covered - stated[0] * 1000.0) <= max(5.0, ctx.tolerances["length_m"]):
            continue
        any_row = next(r for (d, _), r in first.items() if d == doc_id)
        evidence = [ev(f"Cross-section schedule: {fmt(covered)} m in total", any_row)]
        if stated[1] is not None:
            evidence.append(ev(f"Project length: {fmt(stated[0], 3)} km", stated[1], "value"))
        ctx.flag(
            run,
            key=["tcs-total", doc_id, round(covered)],
            severity="major",
            title=f"Cross-section schedule covers {fmt(covered / 1000, 3)} km; the project length is {fmt(stated[0], 3)} km",
            detail=f"The stretches in {ctx.doc(doc_id).name} add up to {fmt(covered)} m. The stated project length is {fmt(stated[0] * 1000)} m.",
            evidence=evidence,
            requirement=consistency("The typical cross-section schedule must cover the full project length."),
            action="Find the missing or extra stretch in the cross-section schedule, or correct the project length.",
            subject="Cross-section schedule total",
        )


def _majority_param(ctx: ReviewContext, name: str) -> tuple[float, Record] | None:
    recs = [r for r in ctx.of_kind("param") if r.get("name") == name]
    if not recs:
        return None
    counts = Counter(round(r.get("value"), 3) for r in recs)
    value = counts.most_common(1)[0][0]
    return value, next(r for r in recs if round(r.get("value"), 3) == value)


def foreign_identifiers(ctx: ReviewContext) -> None:
    run = ctx.start("XD-07", "No other highway's number is left in the text", "cross_document")
    own = str(ctx.particulars.get("nh_number") or "").upper()
    if not own:
        run.skipped_reason = "Project NH number not known."
        return
    pattern = re.compile(r"\bNH[\s-]*(\d{1,4}[A-Z]{0,2})\b")
    hits: dict[str, list[tuple]] = defaultdict(list)
    for doc in ctx.docs:
        if doc.format != "pdf":
            continue
        for page in doc.pages:
            run.examined += 1
            for m in pattern.finditer(page.text):
                number = m.group(1).upper()
                if number == own:
                    continue
                line_start = page.text.rfind("\n", 0, m.start()) + 1
                line_end = page.text.find("\n", m.end())
                line = page.text[line_start : line_end if line_end != -1 else None].strip()
                if re.search(r"junction|cross|connect|intersect|leads|meets|towards|bypass|link|network|corridor", line, re.I):
                    continue  # another highway is named for a reason
                hits[number].append((doc, page.number, line[:160]))
    for number, places in hits.items():
        doc, page_no, line = places[0]
        ctx.flag(
            run,
            key=["foreign-nh", number],
            severity="advisory",
            title=f"NH-{number} is named {len(places)} time(s) in a DPR for NH-{own}",
            detail=(
                f"The text names NH-{number} without a junction or connection in the same line. "
                "This can be text copied from another project. First place: "
                f"{doc.name}, p.{page_no}."
            ),
            evidence=[
                Evidence(
                    label=f"Mention of NH-{number}",
                    value=f"NH-{number}",
                    doc_id=d.id,
                    doc_name=d.name,
                    doc_kind=d.kind,
                    page=p,
                    snippet=text,
                )
                for d, p, text in places[:4]
            ],
            requirement=consistency("Text must refer to the project highway. Text reused from another DPR must be corrected."),
            action="Read each place. Correct the highway number, or confirm that the reference is intended.",
            subject=f"NH-{number}",
            confidence=0.5,
        )


ALL = [parameter_conflicts, structure_reconciliation, count_reconciliation, tcs_reconciliation, foreign_identifiers]
