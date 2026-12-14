"""Arithmetic and sequence checks inside one document."""

from __future__ import annotations

import re
from collections import defaultdict

from ..chainage import parse_number
from ..models import Evidence, Record
from .base import ReviewContext, arithmetic, ev, fmt, km, plural

_SIDE = re.compile(r"\b(lhs|rhs|left|right)\b", re.I)
CONTINUOUS_GROUPS = {"tcs", "lane_configuration"}
_SCALE = [(re.compile(r"crore|\bcr\b", re.I), 1e7), (re.compile(r"lakh|lac", re.I), 1e5)]


def _scale(rec: Record, attr: str) -> float:
    column = (rec.sources.get(attr).column if rec.sources.get(attr) else "") or ""
    for pattern, factor in _SCALE:
        if pattern.search(column):
            return factor
    return 1.0


def _by_table(records: list[Record]) -> dict[tuple[str, int], list[Record]]:
    out: dict[tuple[str, int], list[Record]] = defaultdict(list)
    for r in records:
        out[(r.doc_id, r.ltable if r.ltable is not None else (r.table or 0))].append(r)
    for rows in out.values():
        rows.sort(key=lambda r: (r.table or 0, r.row or 0))
    return out


def segment_arithmetic(ctx: ReviewContext) -> None:
    run = ctx.start("AR-01", "Segment length equals end minus start chainage", "arithmetic")
    tol = ctx.tolerances["length_m"]
    rows_all = ctx.of_kind("segment") + ctx.of_kind("gradient")

    # In some tables the length column is not end minus start: it gives the work on one side, or leaves
    # out the structure in the middle. The rule is applied only where most rows of the table follow it.
    follows: dict[tuple[str, int], bool] = {}
    for key, rows in _by_table(rows_all).items():
        stated = [
            r for r in rows
            if r.get("ch_from") is not None and r.get("ch_to") is not None and r.get("length_m") is not None
        ]
        agree = sum(1 for r in stated if abs((r.get("ch_to") - r.get("ch_from")) - r.get("length_m")) <= tol)
        follows[key] = bool(stated) and agree * 2 > len(stated)

    for r in rows_all:
        a, b, length = r.get("ch_from"), r.get("ch_to"), r.get("length_m")
        if a is None or b is None:
            continue
        if b == a and r.group not in CONTINUOUS_GROUPS:
            continue  # a place given as a stretch of no length, such as a toll plaza
        run.examined += 1
        if b <= a:
            ctx.flag(
                run,
                key=[r.doc_id, r.group, a, b],
                severity="major",
                title=f"End chainage {km(b)} is not after start chainage {km(a)}",
                detail=f"The row runs from {km(a)} to {km(b)}, which gives a length of {fmt(b - a)} m.",
                evidence=[ev("Row as printed", r)],
                requirement=arithmetic("Each stretch must end after it starts."),
                action="Correct the start or end chainage of this row.",
                subject=f"{km(a)} to {km(b)}",
                chainage=a,
            )
            continue
        if length is None:
            continue
        if not follows.get((r.doc_id, r.ltable if r.ltable is not None else (r.table or 0))):
            run.examined -= 1
            continue
        diff = (b - a) - length
        if abs(diff) > tol:
            ctx.flag(
                run,
                key=[r.doc_id, r.group, a, b],
                severity="major" if abs(diff) >= 100 else "minor",
                title=f"Stated length {fmt(length)} m does not match {km(a)} to {km(b)} ({fmt(b - a)} m)",
                detail=(
                    f"End minus start chainage is {fmt(b - a)} m. The length column states {fmt(length)} m. "
                    f"Difference: {fmt(abs(diff))} m."
                ),
                evidence=[
                    ev("Start chainage", r, "ch_from"),
                    ev("End chainage", r, "ch_to"),
                    ev("Stated length", r, "length_m"),
                ],
                requirement=arithmetic("Length of a stretch = end chainage - start chainage."),
                action="Correct the chainages or the length. Then correct every total that uses this row.",
                subject=f"{km(a)} to {km(b)}",
                chainage=a,
            )


def segment_continuity(ctx: ReviewContext) -> None:
    run = ctx.start("AR-02", "Stretches are continuous, with no gap or overlap", "arithmetic")
    tol = ctx.tolerances["length_m"]
    for (_, _), rows in _by_table([r for r in ctx.of_kind("segment") if r.group in CONTINUOUS_GROUPS]).items():
        rows = [r for r in rows if r.get("ch_from") is not None and r.get("ch_to") is not None and not r.is_total]
        if len(rows) < 2:
            continue
        extent = max(r.get("ch_to") for r in rows) - min(r.get("ch_from") for r in rows)
        covered = sum(max(0.0, r.get("ch_to") - r.get("ch_from")) for r in rows)
        if extent <= 0 or covered < 0.85 * extent:
            continue  # a list of separate places, not a table that divides the road
        for prev, cur in zip(rows, rows[1:]):
            run.examined += 1
            gap = cur.get("ch_from") - prev.get("ch_to")
            if abs(gap) <= tol:
                continue
            word = "gap" if gap > 0 else "overlap"
            # A gap runs from the end of one row to the start of the next; an overlap from the
            # start of the next row back to the end of the first, so show it in chainage order.
            lo, hi = (prev.get("ch_to"), cur.get("ch_from")) if gap > 0 else (cur.get("ch_from"), min(prev.get("ch_to"), cur.get("ch_to")))
            ctx.flag(
                run,
                key=[cur.doc_id, cur.group, prev.get("ch_to"), cur.get("ch_from")],
                severity="major",
                title=f"{fmt(abs(gap))} m {word} between {km(lo)} and {km(hi)}",
                detail=(
                    f"One row ends at {km(prev.get('ch_to'))}. The next row starts at {km(cur.get('ch_from'))}. "
                    f"The table should cover the project highway without a {word}."
                ),
                evidence=[ev("Row ending", prev, "ch_to"), ev("Next row starting", cur, "ch_from")],
                requirement=arithmetic(
                    "A table that divides the project highway into stretches must cover every metre exactly once."
                ),
                action=f"Remove the {word}: correct the end chainage of the first row or the start chainage of the next.",
                subject=f"{km(lo)} to {km(hi)}",
                chainage=lo,
            )


def _is_formula(ctx: ReviewContext, rec: Record, attr: str) -> bool:
    """Whether this value of a workbook row is computed by a formula."""
    src = rec.sources.get(attr)
    if src is None or not src.sheet or not src.cell:
        return False
    doc = next((d for d in ctx.docs if d.id == rec.doc_id), None)
    return bool(doc and src.cell in doc.formulas.get(src.sheet, {}))


def _column_sums(ctx: ReviewContext, rows: list[Record]) -> list[float]:
    """Sum of every numeric column over these rows, and of every pair of columns.

    The total of a printed table is often drawn in a merged cell, so it is not sure which column
    it belongs to; and a total may add the left side and the right side. Any of these sums is a
    correct total.
    """
    docs = {d.id: d for d in ctx.docs}
    sums: dict[int, float] = defaultdict(float)
    for r in rows:
        doc = docs.get(r.doc_id)
        if doc is None or r.table is None or r.row is None or r.table >= len(doc.tables):
            continue
        table = doc.tables[r.table]
        if not 1 <= r.row <= len(table.rows):
            continue
        for col, text in enumerate(table.rows[r.row - 1]):
            value = parse_number(text) if text and not re.search(r"\d\s*\+\s*\d{3}", text) else None
            if value is not None:
                sums[col] += value
    single = list(sums.values())
    return single + [a + b for i, a in enumerate(single) for b in single[i + 1 :]]


def totals(ctx: ReviewContext) -> None:
    run = ctx.start("AR-03", "Printed totals equal the sum of the rows", "arithmetic")
    columns = {"length_m": "length", "amount": "amount", "count": "number", "quantity": "quantity"}
    kinds = ("segment", "boq", "abstract", "count", "structure")
    # A slide shows a summary cut to fit, with sections left out of its rows: its totals are not checked.
    pool = [r for r in ctx.records if r.kind in kinds and r.doc_kind != "appraisal_note"]
    for (_, _), rows in _by_table(pool).items():
        since_total: list[Record] = []
        all_rows: list[Record] = []
        earlier_totals: list[Record] = []
        for r in rows:
            if not r.is_total:
                since_total.append(r)
                all_rows.append(r)
                continue
            label = " ".join(str(v) for v in r.attrs.values() if isinstance(v, str)).lower()
            base = all_rows if ("grand" in label or "sub" not in label) else since_total
            for attr, word in columns.items():
                stated = r.get(attr)
                if stated is None:
                    continue
                if _is_formula(ctx, r, attr):
                    continue  # the workbook computed it: the formula is checked, not the arithmetic
                parts = [x.get(attr) for x in base if x.get(attr) is not None]
                if len(parts) < 2:
                    continue
                run.examined += 1
                total = sum(parts)
                tol = max(ctx.tolerances["amount_abs"], abs(stated) * 1e-6)
                if abs(total - stated) <= tol:
                    continue
                # Other ways a correct total is built: the rows since the last sub-total, the
                # sub-totals themselves, or the sub-totals and the rows after the last one.
                recent = [x.get(attr) for x in since_total if x.get(attr) is not None]
                subs = [x.get(attr) for x in earlier_totals if x.get(attr) is not None]
                others = [sum(recent)] if len(recent) >= 2 else []
                if subs:
                    others += [sum(subs), sum(subs) + sum(recent)]
                if any(abs(o - stated) <= tol for o in others):
                    continue
                printed = r.sources[attr].snippet if attr in r.sources else None
                as_printed = parse_number(printed) if printed else None
                scale = stated / as_printed if as_printed else 1.0   # a length printed in km is held in metres
                if any(abs(o * scale - stated) <= max(tol, abs(stated) * 1e-4) for o in _column_sums(ctx, base)):
                    continue
                first_no = parse_number(str(base[0].get("sl", ""))) if base else None
                if first_no is not None and first_no > 1 and base is all_rows:
                    run.examined -= 1
                    continue  # the table starts on an earlier page that was not joined to this one
                if subs and len(earlier_totals) >= 2:
                    run.examined -= 1
                    continue  # several levels of sub-totals: which rows this one adds cannot be told from the page
                unit = " m" if attr == "length_m" else ""
                ctx.flag(
                    run,
                    key=[r.doc_id, r.ltable, r.row, attr],
                    severity="major",
                    title=f"Printed total {word} {fmt(stated)}{unit} differs from the sum of rows {fmt(total)}{unit}",
                    detail=(
                        f"The {len(parts)} rows above the total add up to {fmt(total)}{unit}. "
                        f"The total row states {fmt(stated)}{unit}. Difference: {fmt(abs(total - stated))}{unit}."
                    ),
                    evidence=[
                        ev("Total row", r, attr),
                        ev("First row summed", base[0]),
                        ev("Last row summed", base[-1]),
                    ],
                    requirement=arithmetic("A total must equal the sum of the rows it totals."),
                    action="Recompute the total. Check for a missing, repeated or mistyped row.",
                    subject=r.src().caption or "table total",
                )
            since_total = []
            earlier_totals.append(r)


def boq_arithmetic(ctx: ReviewContext) -> None:
    run = ctx.start("AR-04", "BOQ amount equals quantity × rate", "arithmetic")
    for r in ctx.of_kind("boq"):
        q, rate, amount = r.get("quantity"), r.get("rate"), r.get("amount")
        if q is None or rate is None or amount is None:
            continue
        run.examined += 1
        expected = q * rate * _scale(r, "rate") / _scale(r, "amount")
        tol = max(ctx.tolerances["amount_abs"], abs(amount) * ctx.tolerances["amount_rel"])
        diff = amount - expected
        if abs(diff) <= tol:
            continue
        rel = abs(diff) / max(abs(expected), 1.0)
        item = str(r.get("description", "BOQ item"))[:80]
        ctx.flag(
            run,
            key=[r.doc_id, r.ltable, r.row],
            severity="major" if rel > 0.01 else "minor",
            title=f"Amount {fmt(amount)} is not quantity × rate ({fmt(expected)}): {item}",
            detail=(
                f"Quantity {fmt(q, 3)} x rate {fmt(rate)} = {fmt(expected)}. The amount column states {fmt(amount)}. "
                f"The estimate is {'over' if diff > 0 else 'under'}stated by {fmt(abs(diff))} on this item."
            ),
            evidence=[ev("Quantity", r, "quantity"), ev("Rate", r, "rate"), ev("Amount", r, "amount")],
            requirement=arithmetic("Amount of a BOQ item = quantity × rate."),
            action="Correct the quantity, the rate or the amount. Then correct the sub-total and the abstract of cost.",
            subject=item,
            impact={"amount": round(diff * _scale(r, "amount"), 2), "how": "the amount stated less quantity × rate"},
        )


def duplicates(ctx: ReviewContext) -> None:
    run = ctx.start("AR-05", "No item or structure is listed twice", "arithmetic")
    seen: dict[tuple, Record] = {}
    for r in ctx.of_kind("boq"):
        desc = re.sub(r"[^a-z0-9]+", " ", str(r.get("description", "")).lower()).strip()
        if len(desc) < 12 or r.get("rate") is None:
            continue
        run.examined += 1
        # One bill of quantities: the same item in two sub-estimates is two pieces of work.
        key = (r.doc_id, r.src().sheet or r.ltable, desc, str(r.get("unit", "")).lower(), r.get("rate"))
        first = seen.get(key)
        if first is None:
            seen[key] = r
            continue
        ctx.flag(
            run,
            key=[r.doc_id, desc, r.get("rate"), r.row],
            severity="major",
            title=f"BOQ item appears twice with the same rate: {str(r.get('description'))[:80]}",
            detail=(
                "Two rows have the same description, unit and rate. "
                f"Amounts: {fmt(first.get('amount'))} and {fmt(r.get('amount'))}. "
                "If the work is one item, the estimate counts it twice."
            ),
            evidence=[ev("First row", first), ev("Second row", r)],
            requirement=arithmetic("Each item of work is to be estimated once."),
            action="Confirm that the two rows are different work. If not, delete one and correct the totals.",
            subject=str(r.get("description"))[:80],
            confidence=0.8,
            impact=({"amount": round(r.get("amount") * _scale(r, "amount"), 2), "how": "the repeated row, if the work is one item"}
                    if r.get("amount") is not None else None),
        )
    seen_s: dict[tuple, Record] = {}
    for r in ctx.of_kind("structure"):
        if r.get("chainage") is None:
            continue
        run.examined += 1
        side = _SIDE.search(r.src().snippet or "")
        key = (r.doc_id, r.ltable, r.get("type"), round(r.get("chainage")), side.group(1).lower()[0] if side else "")
        first = seen_s.get(key)
        if first is None:
            seen_s[key] = r
            continue
        ctx.flag(
            run,
            key=[r.doc_id, r.ltable, r.get("type"), round(r.get("chainage")), r.row],
            severity="major",
            title=f"Structure at {km(r.get('chainage'))} is listed twice in the same table",
            detail="Two rows of one table give the same structure type at the same chainage.",
            evidence=[ev("First row", first), ev("Second row", r)],
            requirement=arithmetic("Each structure is to be listed once."),
            action="Delete the repeated row or correct its chainage. Then correct the structure count.",
            subject=f"{r.get('type', 'structure')} at {km(r.get('chainage'))}",
            chainage=r.get("chainage"),
        )


def span_arithmetic(ctx: ReviewContext) -> None:
    run = ctx.start("AR-06", "Structure length equals number of spans × span", "arithmetic")
    for r in ctx.of_kind("structure"):
        total, stated = r.get("span_total_m"), r.get("total_length_m")
        if total is None or stated is None:
            continue
        run.examined += 1
        if abs(total - stated) <= max(0.5, stated * ctx.tolerances["span_rel"]):
            continue
        ctx.flag(
            run,
            key=[r.doc_id, r.ltable, r.row],
            severity="major",
            title=(
                f"Length {fmt(stated)} m at {km(r.get('chainage'))} does not match span arrangement "
                f"{r.get('span_text')} ({fmt(total)} m)"
            ),
            detail=(
                f"{r.get('n_spans')} spans of {fmt(r.get('span_m'))} m give {fmt(total)} m. "
                f"The length column states {fmt(stated)} m."
            ),
            evidence=[ev("Span arrangement", r, "span_text"), ev("Stated length", r, "total_length_m")],
            requirement=arithmetic("Total length of a structure = number of spans × span length."),
            action="Correct the span arrangement or the total length. Check the GAD and the quantity of the structure.",
            subject=f"{r.get('type', 'structure')} at {km(r.get('chainage'))}",
            chainage=r.get("chainage"),
        )


def workbook_errors(ctx: ReviewContext) -> None:
    run = ctx.start("AR-07", "Workbooks have no formula error cells", "arithmetic")
    for doc in ctx.docs:
        if doc.format != "xlsx":
            continue
        run.examined += len(doc.sheets)
        by_sheet: dict[str, list[dict]] = defaultdict(list)
        for cell in doc.error_cells:
            by_sheet[cell["sheet"]].append(cell)
        for sheet, cells in by_sheet.items():
            shown = ", ".join(f"{c['cell']} ({c['value']})" for c in cells[:8])
            ctx.flag(
                run,
                key=[doc.id, sheet],
                severity="major" if doc.kind == "cost_estimate" else "minor",
                title=f"{plural(len(cells), 'formula error cell')} in sheet '{sheet}' of {doc.name}",
                detail=f"Cells that show an error value: {shown}{' ...' if len(cells) > 8 else ''}. "
                "A total that reads such a cell is not reliable.",
                evidence=[
                    Evidence(
                        label="Error cell",
                        value=c["value"],
                        doc_id=doc.id,
                        doc_name=doc.name,
                        doc_kind=doc.kind,
                        sheet=sheet,
                        cell=c["cell"],
                        snippet=c["value"],
                    )
                    for c in cells[:5]
                ],
                requirement=arithmetic("Estimate workbooks must compute without error values."),
                action="Repair the broken references. Then recheck every total that depends on these cells.",
                subject=f"{doc.name} / {sheet}",
            )


def chainage_range(ctx: ReviewContext) -> None:
    run = ctx.start("AR-08", "Chainages are inside the project limits and in sequence", "arithmetic")
    start, end = ctx.limits("design")
    tol = 50.0
    located = [r for r in ctx.records if r.kind in ("structure", "junction", "facility") and not r.is_total]
    if start is not None and end is not None:
        for r in located:
            ch = r.get("chainage")
            if ch is None or r.scope == "existing" or r.get("frame") == "existing":
                continue
            run.examined += 1
            if ch < start - tol or ch > end + tol:
                ctx.flag(
                    run,
                    key=[r.doc_id, r.ltable, r.row, "range"],
                    severity="major",
                    title=f"Chainage {km(ch)} is outside the project limits {km(start)} to {km(end)}",
                    detail=f"The item is listed at {km(ch)}. The project highway runs from {km(start)} to {km(end)}.",
                    evidence=[ev("Listed chainage", r, "chainage")],
                    requirement=arithmetic("Every item must lie within the project limits stated in the schedules."),
                    action="Correct the chainage, or confirm the project limits.",
                    subject=f"{r.get('type', r.kind)} at {km(ch)}",
                    chainage=ch,
                )
    runs: dict[tuple, list[Record]] = defaultdict(list)
    for (doc_id, table), rows in _by_table(located).items():
        for r in rows:
            if r.get("chainage") is not None:
                # One sequence per type and per chainage: a table may list its major bridges, then its
                # minor bridges, and may give one row by the existing chainage.
                runs[(doc_id, table, r.get("type"), r.get("frame"))].append(r)
    for rows in runs.values():
        if len(rows) < 4:
            continue
        ascending = sum(1 for a, b in zip(rows, rows[1:]) if b.get("chainage") >= a.get("chainage"))
        if ascending < (len(rows) - 1) * 0.8:
            continue  # the table is not ordered by chainage at all
        ch = [r.get("chainage") for r in rows]
        for i in range(1, len(rows)):
            run.examined += 1
            if ch[i] >= ch[i - 1] - 1.0:
                continue
            # One row out of place is a mistyped chainage. A list that starts again from a low
            # chainage (a second block of the sheet, or the other side of the road) is not.
            if i + 1 < len(rows) and ch[i + 1] >= ch[i - 1]:
                odd, before = i, i - 1          # this row is too low; the next one carries on
            elif i == len(rows) - 1 and ch[i - 1] - ch[i] < 0.5 * (max(ch) - min(ch)):
                odd, before = i, i - 1          # the last row, a little out of place
            elif i >= 2 and ch[i] >= ch[i - 2] and (i + 1 == len(rows) or ch[i + 1] >= ch[i]):
                odd, before = i - 1, i - 2      # the row before is too high
            else:
                continue
            cur, prev = rows[odd], rows[before]
            ctx.flag(
                run,
                key=[cur.doc_id, cur.ltable, cur.row, "sequence"],
                severity="minor",
                title=f"Chainage {km(cur.get('chainage'))} is out of sequence after {km(prev.get('chainage'))}",
                detail="The table is in chainage order except for this row. A digit may be mistyped.",
                evidence=[ev("Previous row", prev, "chainage"), ev("This row", cur, "chainage")],
                requirement=arithmetic("Rows of a chainage-ordered table must increase in chainage."),
                action="Check the chainage of this row against the plan and profile drawing.",
                subject=f"{cur.get('type', cur.kind)} at {km(cur.get('chainage'))}",
                chainage=cur.get("chainage"),
                confidence=0.8,
            )

ALL = [
    segment_arithmetic,
    segment_continuity,
    totals,
    boq_arithmetic,
    duplicates,
    span_arithmetic,
    workbook_errors,
    chainage_range,
]
