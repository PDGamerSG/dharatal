"""Checks of the formulas behind an estimate workbook.

A printed estimate shows numbers. The workbook also shows how each number was
made. These checks read the formulas: a total that was typed in, a SUM that
stops short of the rows below it, a percentage that differs from its label,
and values that come from sheets the reviewer cannot see.
"""

from __future__ import annotations

import re
from collections import defaultdict

from ..models import Document, Evidence, Requirement
from .base import ReviewContext, arithmetic, fmt, plural

_CELL = re.compile(r"^\$?([A-Z]{1,3})\$?(\d{1,7})$")
_SUM = re.compile(r"SUM\(\s*\$?([A-Z]{1,3})\$?(\d{1,7})\s*:\s*\$?([A-Z]{1,3})\$?(\d{1,7})\s*\)", re.I)
_SHEET = re.compile(r"(?:'((?:[^']|'')+)'|([A-Za-z_][\w.]*))!")
_LOCAL_REF = re.compile(r"(?<![!\w'])\$?([A-Z]{1,3})\$?(\d{1,7})(?!\w)")
_PCT_LABEL = re.compile(r"(\d+(?:\.\d+)?)\s*%")
_PCT_FORMULA = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)%")
_FRACTION = re.compile(r"(?<![\w.$:])(0?\.\d+)(?![\w%.])")
_ONE_PLUS = re.compile(r"[*/]\s*(1\.\d+)(?![\w%.])")


def _col(letters: str) -> int:
    n = 0
    for ch in letters:
        n = n * 26 + (ord(ch) - 64)
    return n


def _split(ref: str) -> tuple[str, int] | None:
    m = _CELL.match(ref)
    return (m.group(1), int(m.group(2))) if m else None


def _row_labels(doc: Document, sheet: str) -> dict[int, str]:
    """The words printed on each row of a sheet, left to right."""
    rows: dict[int, list[tuple[int, str]]] = defaultdict(list)
    for ref, text in doc.labels.get(sheet, {}).items():
        at = _split(ref)
        if at:
            rows[at[1]].append((_col(at[0]), text))
    return {r: " | ".join(t for _, t in sorted(cells)) for r, cells in rows.items()}


def _cell_evidence(doc: Document, sheet: str, ref: str, label: str, value: str, snippet: str = "") -> Evidence:
    return Evidence(
        label=label, value=value, doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, sheet=sheet, cell=ref,
        snippet=snippet or value,
    )


def _requirement(text: str) -> Requirement:
    return arithmetic(text)


def _workbooks(ctx: ReviewContext) -> list[Document]:
    return [d for d in ctx.docs if d.format == "xlsx" and d.formulas]


TOTAL_ATTRS = ("amount", "quantity", "length_m")


def typed_totals(ctx: ReviewContext) -> None:
    run = ctx.start("WB-01", "Totals of a workbook are formulas, not typed numbers", "arithmetic")
    for doc in _workbooks(ctx):
        live: dict[tuple[str, str], int] = defaultdict(int)   # (sheet, column) -> number of formulas
        for sheet, formulas in doc.formulas.items():
            for ref in formulas:
                at = _split(ref)
                if at:
                    live[(sheet, at[0])] += 1
        by_sheet: dict[str, list[tuple[str, float, str]]] = defaultdict(list)
        for r in ctx.records:
            if r.doc_id != doc.id or not r.is_total:
                continue
            for attr in TOTAL_ATTRS:
                src, value = r.sources.get(attr), r.get(attr)
                if src is None or value is None or not src.sheet or not src.cell:
                    continue
                at = _split(src.cell)
                if not at or live[(src.sheet, at[0])] < 3:
                    continue  # nothing in this column is computed: the sheet is typed throughout
                run.examined += 1
                if src.cell not in doc.formulas.get(src.sheet, {}) and abs(value) >= 1.0:
                    by_sheet[src.sheet].append((src.cell, float(value), r.src().snippet or ""))
        for sheet, cells in by_sheet.items():
            cells.sort(key=lambda c: (_split(c[0])[1], c[0]))
            shown = ", ".join(f"{ref} ({fmt(value)})" for ref, value, _ in cells[:8])
            ctx.flag(
                run,
                key=[doc.id, sheet, "typed-total", len(cells)],
                severity="major" if doc.kind == "cost_estimate" else "minor",
                title=f"{plural(len(cells), 'total')} in sheet '{sheet}' of {doc.name} {'is a typed number' if len(cells) == 1 else 'are typed numbers'}, not {'a formula' if len(cells) == 1 else 'formulas'}",
                detail=(
                    f"The other amounts of these columns are formulas. These totals are typed in: {shown}"
                    f"{' ...' if len(cells) > 8 else ''}. A typed total does not change when a row above it changes."
                ),
                evidence=[_cell_evidence(doc, sheet, ref, "Typed total", fmt(value), text[:200]) for ref, value, text in cells[:5]],
                requirement=_requirement("A total of an estimate must be computed from the rows it totals."),
                action="Replace each typed total with a formula. Then compare the result with the typed value.",
                subject=f"{doc.name} / {sheet}",
                confidence=0.8,
            )


def short_sums(ctx: ReviewContext) -> None:
    run = ctx.start("WB-02", "A SUM covers every row above it", "arithmetic")
    for doc in _workbooks(ctx):
        for sheet, formulas in doc.formulas.items():
            values = doc.values.get(sheet, {})
            labels = _row_labels(doc, sheet)
            for ref, formula in formulas.items():
                at = _split(ref)
                sums = _SUM.findall(formula)
                if not at or len(sums) != 1:
                    continue
                c0, r0, c1, r1 = sums[0][0].upper(), int(sums[0][1]), sums[0][2].upper(), int(sums[0][3])
                if c0 != c1 or c0 != at[0] or r1 >= at[1] - 1 or at[1] - r1 > 12:
                    continue
                run.examined += 1
                named = {f"{c.upper()}{r}" for c, r in _LOCAL_REF.findall(_SUM.sub("", formula))}
                left_out = []
                for row in range(r1 + 1, at[1]):
                    cell = f"{c0}{row}"
                    if cell in formulas or cell in named:
                        left_out = []
                        break  # the rows between are computed lines of their own, not items of the list
                    if cell in values and abs(values[cell]) > 0:
                        left_out.append((cell, values[cell]))
                if not left_out:
                    continue
                missed = sum(v for _, v in left_out)
                shown = ", ".join(f"{cell} ({fmt(v)})" for cell, v in left_out[:6])
                ctx.flag(
                    run,
                    key=[doc.id, sheet, ref, "short-sum"],
                    severity="major",
                    title=f"SUM in {sheet}!{ref} stops at row {r1}; {plural(len(left_out), 'value')} below it {'is' if len(left_out) == 1 else 'are'} left out",
                    detail=(
                        f"The formula is {formula}. Rows {r1 + 1} to {at[1] - 1} of the same column hold values that the "
                        f"sum does not include: {shown}. Together: {fmt(missed)}."
                    ),
                    evidence=[_cell_evidence(doc, sheet, ref, "Formula", formula, labels.get(at[1], ""))]
                    + [_cell_evidence(doc, sheet, cell, "Value left out", fmt(v), labels.get(_split(cell)[1], "")) for cell, v in left_out[:4]],
                    requirement=_requirement("A total must include every row of the list it totals."),
                    action="Extend the range of the SUM to the last row. Then correct every total that reads this cell.",
                    subject=f"{doc.name} / {sheet}!{ref}",
                    confidence=0.75,
                )


def _percentages(formula: str) -> set[float]:
    body = _SHEET.sub("", formula)
    out = {float(x) for x in _PCT_FORMULA.findall(body)}
    out |= {round(float(x) * 100.0, 6) for x in _FRACTION.findall(body)}
    out |= {round((float(x) - 1.0) * 100.0, 6) for x in _ONE_PLUS.findall(body)}
    return {round(v, 4) for v in out if 0 < v <= 100}


def label_percentages(ctx: ReviewContext) -> None:
    run = ctx.start("WB-03", "A percentage in a row label is the percentage its formula uses", "arithmetic")
    for doc in _workbooks(ctx):
        for sheet, formulas in doc.formulas.items():
            labels = _row_labels(doc, sheet)
            done: set[int] = set()
            for ref, formula in sorted(formulas.items(), key=lambda kv: (_split(kv[0]) or ("", 0))[1]):
                at = _split(ref)
                if not at or at[1] in done:
                    continue
                label = labels.get(at[1], "")
                stated = {round(float(x), 4) for x in _PCT_LABEL.findall(label)}
                if not stated:
                    continue
                used = _percentages(formula)
                if not used:
                    continue  # the rate is read from a cell: nothing typed in the formula to compare
                run.examined += 1
                done.add(at[1])
                only_label, only_formula = stated - used, used - stated
                if not only_label or not only_formula:
                    continue
                ctx.flag(
                    run,
                    key=[doc.id, sheet, ref, "label-pct"],
                    severity="major" if doc.kind == "cost_estimate" else "minor",
                    title=(
                        f"{sheet}!{ref}: the label says {', '.join(fmt(v) + '%' for v in sorted(only_label))} "
                        f"but the formula uses {', '.join(fmt(v) + '%' for v in sorted(only_formula))}"
                    ),
                    detail=(
                        f"Label of the row: '{label[:160]}'. Formula: {formula}. "
                        "Either the label or the formula was changed without the other."
                    ),
                    evidence=[
                        _cell_evidence(doc, sheet, ref, "Formula", formula, label[:200]),
                        _cell_evidence(doc, sheet, ref, "Label of the row", label[:160]),
                    ],
                    requirement=_requirement("The rate applied in an estimate must be the rate stated for that item."),
                    action="Confirm the correct percentage. Correct the label or the formula, then the totals that follow.",
                    subject=f"{doc.name} / {sheet}!{ref}",
                    confidence=0.7,
                )


def hidden_sheets(ctx: ReviewContext) -> None:
    run = ctx.start("WB-04", "Hidden sheets of a workbook are declared, and what reads them", "arithmetic")
    for doc in ctx.docs:
        if doc.format != "xlsx":
            continue
        n_sheets = len(set(doc.sheets) | set(doc.hidden_sheets))
        run.examined += n_sheets
        if not doc.hidden_sheets:
            continue
        hidden = {name.lower(): name for name in doc.hidden_sheets}
        readers: dict[str, list[tuple[str, str, str]]] = defaultdict(list)
        for sheet, formulas in doc.formulas.items():
            for ref, formula in formulas.items():
                for quoted, bare in _SHEET.findall(formula):
                    name = (quoted or bare).replace("''", "'").lower()
                    if name in hidden:
                        readers[hidden[name]].append((sheet, ref, formula))
        names = ", ".join(f"'{n}'" for n in doc.hidden_sheets[:10])
        more = f" and {len(doc.hidden_sheets) - 10} more" if len(doc.hidden_sheets) > 10 else ""
        n_cells = sum(len(v) for v in readers.values())
        if readers:
            detail = (
                f"{plural(n_cells, 'formula')} on visible sheets {'takes its' if n_cells == 1 else 'take their'} value from {plural(len(readers), 'hidden sheet')}: "
                + ", ".join(f"'{n}' ({len(v)})" for n, v in sorted(readers.items(), key=lambda kv: -len(kv[1]))[:8])
                + ". These values are part of the estimate but cannot be seen in the workbook as submitted."
            )
        else:
            detail = "No formula on a visible sheet reads them. They may be left over from an earlier project or revision."
        evidence = [
            _cell_evidence(doc, sheet, ref, f"Reads hidden sheet '{name}'", formula[:120])
            for name, cells in sorted(readers.items(), key=lambda kv: -len(kv[1]))[:5]
            for sheet, ref, formula in cells[:1]
        ] or [Evidence(label="Hidden sheets", value=f"{len(doc.hidden_sheets)} sheets", doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, snippet=names)]
        ctx.flag(
            run,
            key=[doc.id, "hidden", len(doc.hidden_sheets), n_cells],
            severity="minor" if readers else "advisory",
            title=f"{len(doc.hidden_sheets)} of {n_sheets} sheets of {doc.name} {'is' if len(doc.hidden_sheets) == 1 else 'are'} hidden",
            detail=f"Hidden sheets: {names}{more}. {detail} This review did not examine the hidden sheets.",
            evidence=evidence,
            requirement=Requirement(
                ref="Coverage of this review",
                text="Every sheet that feeds the estimate must be visible, so that it can be checked.",
                basis="completeness",
            ),
            action="Ask for the workbook with all working sheets visible, and with sheets of other projects removed.",
            subject=doc.name,
        )


def typed_amounts(ctx: ReviewContext) -> None:
    run = ctx.start("WB-05", "Amounts of the cost abstract are linked to their sub-estimates", "arithmetic")
    for doc in _workbooks(ctx):
        per_sheet: dict[str, list] = defaultdict(list)
        linked: dict[str, int] = defaultdict(int)
        for r in ctx.of_kind("abstract"):
            if r.doc_id != doc.id or r.is_total or r.get("amount") is None:
                continue
            src = r.sources.get("amount")
            if src is None or not src.cell or not src.sheet:
                continue
            run.examined += 1
            if src.cell in doc.formulas.get(src.sheet, {}):
                linked[src.sheet] += 1
            elif abs(r.get("amount")) >= 1.0:
                per_sheet[src.sheet].append(r)
        for sheet, rows in per_sheet.items():
            if linked[sheet] < 2 * len(rows) or linked[sheet] < 4:
                continue  # the sheet is typed throughout: there is no link to expect
            shown = "; ".join(f"{r.sources['amount'].cell}: {str(r.get('description', ''))[:50]} ({fmt(r.get('amount'))})" for r in rows[:6])
            ctx.flag(
                run,
                key=[doc.id, sheet, "typed-amount", len(rows)],
                severity="advisory",
                title=f"{plural(len(rows), 'amount')} in sheet '{sheet}' of {doc.name} {'is' if len(rows) == 1 else 'are'} typed in, not linked to a sub-estimate",
                detail=(
                    f"{linked[sheet]} amounts of this sheet are formulas. These are typed numbers: {shown}"
                    f"{' ...' if len(rows) > 6 else ''}. A lump sum needs a basis in the report."
                ),
                evidence=[
                    _cell_evidence(doc, sheet, r.sources["amount"].cell, "Typed amount", fmt(r.get("amount")), r.src().snippet)
                    for r in rows[:5]
                ],
                requirement=_requirement("Each amount of the abstract of cost must follow from a sub-estimate or a stated basis."),
                action="State the basis of each lump sum, or link the cell to the sheet that computes it.",
                subject=f"{doc.name} / {sheet}",
            )


ALL = [typed_totals, short_sums, label_percentages, hidden_sheets, typed_amounts]
