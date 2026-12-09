"""Workbook reader: every sheet is scanned for header rows and the tables under them."""

from __future__ import annotations

import re

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from ..models import Document, Page, Table

ERROR_VALUES = {"#REF!", "#N/A", "#VALUE!", "#DIV/0!", "#NAME?", "#NULL!", "#NUM!"}
_NUMERIC = re.compile(r"^[\s\d.,+\-/()%]*$")
MAX_ROWS = 20000
MAX_COLS = 60


def _text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float):
        if value == int(value) and abs(value) < 1e15:
            return str(int(value))
        return repr(round(value, 6))
    return re.sub(r"\s+", " ", str(value)).strip()


def _is_header(cells: list[str]) -> bool:
    filled = [c for c in cells if c]
    if len(filled) < 3:
        return False
    words = sum(1 for c in filled if not _NUMERIC.match(c))
    return words >= max(3, int(len(filled) * 0.7))


def read_xlsx(path: str, doc_id: str, name: str) -> Document:
    doc = Document(id=doc_id, name=name, path=path, format="xlsx")
    wb = load_workbook(path, data_only=True, read_only=False)
    for sheet_no, ws in enumerate(wb.worksheets, start=1):
        doc.sheets.append(ws.title)
        n_rows = min(ws.max_row or 0, MAX_ROWS)
        n_cols = min(ws.max_column or 0, MAX_COLS)
        grid: list[list[str]] = []
        for r in range(1, n_rows + 1):
            row = []
            for c in range(1, n_cols + 1):
                value = ws.cell(row=r, column=c).value
                text = _text(value)
                if text in ERROR_VALUES:
                    doc.error_cells.append(
                        {"sheet": ws.title, "cell": f"{get_column_letter(c)}{r}", "value": text}
                    )
                row.append(text)
            grid.append(row)
        text_dump = "\n".join(" | ".join(c for c in row if c) for row in grid if any(row))
        doc.pages.append(
            Page(number=sheet_no, text=text_dump, n_words=sum(1 for row in grid for c in row if c))
        )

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
            first_col = next(i for i, c in enumerate(cells) if c)
            last_col = max(i for i, c in enumerate(cells) if c)
            header = cells[first_col : last_col + 1]
            body: list[list[str]] = []
            refs: list[list[str | None]] = []
            blank = 0
            k = r + 1
            while k < len(grid):
                row = grid[k][first_col : last_col + 1]
                if not any(row):
                    blank += 1
                    if blank >= 2:
                        break
                    k += 1
                    continue
                if _is_header(grid[k]) and body:
                    break
                blank = 0
                body.append(row)
                refs.append([f"{get_column_letter(first_col + j + 1)}{k + 1}" for j in range(len(row))])
                k += 1
            if body:
                doc.tables.append(
                    Table(
                        doc_id=doc_id,
                        index=len(doc.tables),
                        header=header,
                        rows=body,
                        sheet=ws.title,
                        cell_refs=refs,
                        caption=title or ws.title,
                        section=ws.title,
                    )
                )
            r = k
    wb.close()
    return doc
