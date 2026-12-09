"""Workbook reader: every visible sheet is scanned for heading rows and the tables under them.

Two copies of the workbook are opened: one with the values Excel last
computed, one with the formulas behind them. The values feed the same checks
as a PDF table. The formulas let the review say how a total was built.
"""

from __future__ import annotations

import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..extract.lexicon import lexicon
from ..models import Document, Page, Table
from .grid import Cell, is_data_row, normalise

ERROR_VALUES = {"#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!"}
_NUMERIC = re.compile(r"^[\s\d.,+\-/()%]*$")
MAX_ROWS = 20000
MAX_COLS = 60


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return repr(round(value, 6))
    return re.sub(r"\s+", " ", str(value)).strip()


def _is_header(cells: list[str]) -> bool:
    filled = [c for c in cells if c]
    if len(filled) < 3 or is_data_row(cells):
        return False
    words = sum(1 for c in filled if not _NUMERIC.match(c))
    return words >= max(3, int(len(filled) * 0.7))


def _is_new_header(cells: list[str]) -> bool:
    """A heading row met inside a table: it must use known column headings."""
    if not _is_header(cells):
        return False
    lex = lexicon()
    return sum(1 for c in cells if c and len(c) <= 60 and lex.role_of(c)) >= 2


def read_xlsx(path: str, doc_id: str, name: str) -> Document:
    doc = Document(id=doc_id, name=name, path=path, format="xlsx")
    wb = load_workbook(path, data_only=True, read_only=False)
    try:
        wb_formulas = load_workbook(path, data_only=False, read_only=False)
    except Exception:
        wb_formulas = None

    for sheet_no, ws in enumerate(wb.worksheets, start=1):
        doc.sheets.append(ws.title)
        hidden = ws.sheet_state != "visible"
        if hidden:
            doc.hidden_sheets.append(ws.title)
        n_rows = min(ws.max_row or 0, MAX_ROWS)
        n_cols = min(ws.max_column or 0, MAX_COLS)
        grid: list[list[str]] = []
        values: dict[str, float] = {}
        labels: dict[str, str] = {}
        for r, row_cells in enumerate(ws.iter_rows(min_row=1, max_row=n_rows, max_col=n_cols), start=1):
            row = []
            for c, cell in enumerate(row_cells, start=1):
                value = cell.value
                text = _text(value)
                if text:
                    ref = f"{get_column_letter(c)}{r}"
                    if isinstance(value, (int, float)) and not isinstance(value, bool):
                        values[ref] = float(value)
                    elif not hidden:
                        labels[ref] = text
                    if text in ERROR_VALUES and not hidden:
                        doc.error_cells.append({"sheet": ws.title, "cell": ref, "value": text})
                row.append(text)
            grid.append(row)
        doc.values[ws.title] = values
        text_dump = "" if hidden else "\n".join(" | ".join(c for c in row if c) for row in grid if any(row))
        doc.pages.append(
            Page(number=sheet_no, text=text_dump, n_words=sum(1 for row in grid for c in row if c))
        )
        if hidden:
            continue  # a hidden sheet is reported, not reviewed
        doc.labels[ws.title] = labels
        if wb_formulas is not None and ws.title in wb_formulas.sheetnames:
            formulas: dict[str, str] = {}
            wf = wb_formulas[ws.title]
            for row_cells in wf.iter_rows(min_row=1, max_row=n_rows, max_col=n_cols):
                for cell in row_cells:
                    if isinstance(cell.value, str) and cell.value.startswith("="):
                        formulas[cell.coordinate] = cell.value
            doc.formulas[ws.title] = formulas

        # Merged ranges: anchor -> (last row, last column); covered cells are not cells of their own.
        anchors: dict[tuple[int, int], tuple[int, int]] = {}
        covered: set[tuple[int, int]] = set()
        for rng in ws.merged_cells.ranges:
            anchors[(rng.min_row - 1, rng.min_col - 1)] = (rng.max_row - 1, rng.max_col - 1)
            for rr in range(rng.min_row - 1, rng.max_row):
                for cc in range(rng.min_col - 1, rng.max_col):
                    if (rr, cc) != (rng.min_row - 1, rng.min_col - 1):
                        covered.add((rr, cc))

        r = 0
        title: str | None = None
        while r < len(grid):
            cells = grid[r]
            filled = [c for c in cells if c]
            if not _is_header(cells):
                if len(filled) == 1 and len(filled[0]) > 4:
                    title = filled[0]
                r += 1
                continue
            blank = 0
            k = r + 1
            body_seen = False
            while k < len(grid):
                row = grid[k]
                if not any(row):
                    blank += 1
                    if blank >= 2:
                        break
                    k += 1
                    continue
                if body_seen and _is_new_header(row):
                    break
                blank = 0
                body_seen = body_seen or is_data_row(row)
                k += 1
            block = range(r, k)
            first_col = min((i for rr in block for i, c in enumerate(grid[rr]) if c), default=0)
            last_col = max((i for rr in block for i, c in enumerate(grid[rr]) if c), default=0)
            block_cells: list[Cell] = []
            for rr in block:
                for cc in range(first_col, last_col + 1):
                    if (rr, cc) in covered:
                        continue
                    end = anchors.get((rr, cc), (rr, cc))
                    block_cells.append(
                        Cell(
                            text=grid[rr][cc],
                            r0=rr - r,
                            c0=cc - first_col,
                            r1=min(end[0], k - 1) - r,
                            c1=min(end[1], last_col) - first_col,
                            ref=f"{get_column_letter(cc + 1)}{rr + 1}",
                        )
                    )
            made = normalise(block_cells, k - r, last_col - first_col + 1)
            if made is not None and made.body and made.n_header >= 1:
                doc.tables.append(
                    Table(
                        doc_id=doc_id,
                        index=len(doc.tables),
                        header=made.header,
                        rows=made.body,
                        sheet=ws.title,
                        cell_refs=made.refs,
                        caption=made.title or title or ws.title,
                        section=ws.title,
                        spans=[list(s) for s in made.spans],
                        raw_cols=last_col - first_col + 1,
                        title=made.title,
                    )
                )
            r = max(k, r + 1)
    wb.close()
    if wb_formulas is not None:
        wb_formulas.close()
    return doc
