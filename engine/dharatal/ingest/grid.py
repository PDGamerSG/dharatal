"""Turns a raw cell grid, merged cells included, into one header row and clean body rows.

Tables in real DPRs are rarely a plain rectangle. A heading spans two columns
("Design Chainage" over "From" and "To"), a heading cell is split over three
printed lines, a data cell is as wide as three heading cells, and a span
arrangement is typed into three cells ("2", "x", "30"). Both readers (PDF and
workbook) describe what they found as cells with a row and column span. This
module does the rest, the same way for both.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

MAX_HEADER_ROWS = 12

_REPEATED = re.compile(r"\b([A-Za-z][A-Za-z ./()-]{3,}?)(?:\s+\1\b)+")
_CHAINAGE = re.compile(r"\d{1,4}\s*\+\s*\d{3}")
_NUMBER = re.compile(r"^[\s₹$(]*-?[\d,]*\.?\d+[\s%)]*$")
_NIL = re.compile(r"^\s*(nil|none|not\s+applicable)\s*\.?\s*$", re.I)
_COLUMN_NO = re.compile(r"^\(?\s*(\d{1,2})\s*\)?$")
_TIMES = re.compile(r"^\s*[xX×*]\s*$")

# Words that a narrow heading cell breaks in two ("Chaina" / "ge").
_WHOLE_WORDS = {
    "chainage", "carriageway", "arrangement", "clearance", "structure", "superstructure",
    "location", "description", "quantity", "thickness", "composition", "configuration",
    "intersection", "junction", "roadway", "proposed", "existing", "remarks", "provision",
    "crossing", "construction", "reconstruction", "category", "elevation", "foundation",
}


@dataclass
class Cell:
    """One printed cell: its text and the rows and columns it covers (inclusive)."""

    text: str
    r0: int
    c0: int
    r1: int
    c1: int
    ref: str | None = None      # worksheet address of the cell


@dataclass
class Grid:
    header: list[str]
    body: list[list[str]]
    body_rows: list[int]                     # physical row of each body row
    spans: list[tuple[int, int]]             # physical columns of each logical column
    refs: list[list[str | None]] = field(default_factory=list)
    n_header: int = 0
    title: str | None = None                 # a heading cell printed across the whole table


def is_number(text: str) -> bool:
    return bool(text) and bool(_NUMBER.match(text)) and any(ch.isdigit() for ch in text)


def is_data_row(texts: list[str]) -> bool:
    """True for a row that carries values, false for a row of headings."""
    filled = [t for t in texts if t]
    if not filled:
        return False
    if len(filled) == 1 and _NIL.match(filled[0]):
        return True
    if len(filled) >= 3 and all(_COLUMN_NO.match(t) for t in filled):
        numbers = [int(_COLUMN_NO.match(t).group(1)) for t in filled]
        rising = all(b > a for a, b in zip(numbers, numbers[1:]))
        if rising and numbers[0] <= 2 and numbers[-1] <= len(texts) + 2:
            return False  # the row that numbers the columns: (1) (2) (3); merged columns skip a number
    if any(_CHAINAGE.search(t) for t in filled):
        return True
    return any(is_number(t) for t in filled)


def join_heading(parts: list[str]) -> str:
    """Join the lines of a heading; mend a word that the cell width broke in two."""
    out = ""
    for part in parts:
        part = part.strip()
        if not part:
            continue
        if not out:
            out = part
            continue
        last = re.findall(r"[A-Za-z]+$", out)
        first = re.findall(r"^[A-Za-z]+", part)
        if last and first and (last[0] + first[0]).lower() in _WHOLE_WORDS:
            out += part
        else:
            out += " " + part
    out = re.sub(r"\s+", " ", out).strip()
    # A heading cell drawn across several columns is read once per column: keep one copy.
    return _REPEATED.sub(r"\1", out)


def _cover(cells: list[Cell], n_rows: int, n_cols: int) -> list[list[Cell | None]]:
    cover: list[list[Cell | None]] = [[None] * n_cols for _ in range(n_rows)]
    for cell in cells:
        for r in range(cell.r0, min(cell.r1, n_rows - 1) + 1):
            for c in range(cell.c0, min(cell.c1, n_cols - 1) + 1):
                if cover[r][c] is None or cover[r][c].text == "":
                    cover[r][c] = cell
    return cover


def _row_texts(cells_by_row: dict[int, list[Cell]], r: int) -> list[str]:
    return [c.text for c in sorted(cells_by_row.get(r, []), key=lambda c: c.c0)]


def header_rows(cells: list[Cell], n_rows: int) -> int | None:
    """Number of heading rows above the first data row; None when no data row is near the top."""
    by_row: dict[int, list[Cell]] = {}
    for cell in cells:
        by_row.setdefault(cell.r0, []).append(cell)
    for r in range(min(n_rows, MAX_HEADER_ROWS + 1)):
        if is_data_row(_row_texts(by_row, r)):
            return r
    return None


def logical_columns(cells: list[Cell], n_cols: int, first_data_row: int, n_rows: int) -> list[tuple[int, int]]:
    """Column ranges as the data rows use them."""
    starts: Counter[int] = Counter()
    rows_seen = 0
    for r in range(first_data_row, n_rows):
        row = [c for c in cells if c.r0 <= r <= c.r1]
        if not any(c.text for c in row if c.r0 == r):
            continue
        rows_seen += 1
        for c in row:
            starts[c.c0] += 1
    if not rows_seen:
        return [(c, c) for c in range(n_cols)]
    bounds = sorted(c for c, n in starts.items() if n >= rows_seen * 0.5)
    if not bounds or bounds[0] != 0:
        bounds = [0] + bounds
    return [(a, (bounds[i + 1] - 1) if i + 1 < len(bounds) else n_cols - 1) for i, a in enumerate(bounds)]


def normalise(
    cells: list[Cell],
    n_rows: int,
    n_cols: int,
    spans: list[tuple[int, int]] | None = None,
    n_header: int | None = None,
) -> Grid | None:
    """Build the header and the body. ``spans`` and ``n_header`` continue an earlier table."""
    if n_rows < 1 or n_cols < 1:
        return None
    if n_header is None:
        found = header_rows(cells, n_rows)
        n_header = 1 if found is None else found
    if spans is None:
        spans = logical_columns(cells, n_cols, n_header, n_rows)
    cover = _cover(cells, n_rows, n_cols)

    # Headings: every heading cell that stands over a logical column, top to bottom.
    title = None
    parts: list[list[str]] = [[] for _ in spans]
    for r in range(n_header):
        row_cells = {id(c): c for c in cover[r] if c is not None and c.r0 == r}
        texts = [c.text for c in row_cells.values() if c.text]
        if len(texts) >= 3 and not is_data_row(texts) and all(_COLUMN_NO.match(t) for t in texts):
            continue
        for cell in row_cells.values():
            if not cell.text:
                continue
            wide = cell.c1 - cell.c0 + 1
            if n_cols >= 3 and wide >= n_cols * 0.8 and len(texts) == 1:
                title = title or cell.text
                continue
            for i, (a, b) in enumerate(spans):
                if cell.c0 <= b and cell.c1 >= a and cell.text not in parts[i]:
                    parts[i].append(cell.text)
    header = [join_heading(p) for p in parts]

    body: list[list[str]] = []
    refs: list[list[str | None]] = []
    body_rows: list[int] = []
    for r in range(n_header, n_rows):
        row: list[str] = []
        row_refs: list[str | None] = []
        for a, b in spans:
            here = [c for c in {id(x): x for x in cover[r][a : b + 1] if x is not None}.values() if c.r0 == r]
            here.sort(key=lambda c: c.c0)
            row.append(" ".join(c.text for c in here if c.text).strip())
            row_refs.append(next((c.ref for c in here if c.ref), None))
        if not any(row):
            continue
        if n_header and [t.lower() for t in row if t] == [h.lower() for h in header if h]:
            continue  # the heading row printed again
        body.append(row)
        refs.append(row_refs)
        body_rows.append(r)

    header, body, refs, spans = _merge_times(header, parts, body, refs, list(spans))
    header, body, refs, spans = _drop_empty_twins(header, body, refs, spans)
    return Grid(header=header, body=body, body_rows=body_rows, spans=spans, refs=refs, n_header=n_header, title=title)


def _merge_times(header, parts, body, refs, spans):
    """Join 'n', 'x', 'span' typed in three cells into one cell 'n x span'."""
    i = 1
    while i < len(header) - 1:
        filled = [row[i] for row in body if i < len(row) and row[i]]
        if len(filled) >= 1 and sum(1 for t in filled if _TIMES.match(t)) >= len(filled) * 0.6:
            merged_parts: list[str] = []
            for p in parts[i - 1] + parts[i] + parts[i + 1]:
                if p not in merged_parts and not _TIMES.match(p):
                    merged_parts.append(p)
            header[i - 1 : i + 2] = [join_heading(merged_parts)]
            parts[i - 1 : i + 2] = [merged_parts]
            spans[i - 1 : i + 2] = [(spans[i - 1][0], spans[i + 1][1])]
            for row in body:
                left, mid, right = row[i - 1], row[i], row[i + 1]
                if left and right and _TIMES.match(mid or "x"):
                    joined = f"{left} x {right}"
                else:
                    joined = " ".join(t for t in (left, mid, right) if t and not _TIMES.match(t))
                row[i - 1 : i + 2] = [joined]
            for row in refs:
                row[i - 1 : i + 2] = [row[i - 1]]
            continue
        i += 1
    return header, body, refs, spans


def _drop_empty_twins(header, body, refs, spans):
    """Drop a column with no values whose heading repeats the heading of a column beside it.

    A heading cell printed over three narrow cells gives three columns of the
    same name; the values sit in one of them.
    """
    used = [any(i < len(row) and row[i] for row in body) for i in range(len(header))]
    keep: list[int] = []
    for i, h in enumerate(header):
        if used[i] or not h:
            keep.append(i)
            continue
        twin = False
        for step in (-1, 1):
            j = i + step
            while 0 <= j < len(header) and header[j] == h:
                if used[j]:
                    twin = True
                    break
                j += step
        if not twin:
            keep.append(i)
    if len(keep) == len(header):
        return header, body, refs, spans
    return (
        [header[i] for i in keep],
        [[row[i] for i in keep] for row in body],
        [[row[i] for i in keep] for row in refs],
        [spans[i] for i in keep],
    )
