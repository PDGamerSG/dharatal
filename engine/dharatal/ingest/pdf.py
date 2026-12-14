"""PDF reader: page text, word positions and tables with their position on the page."""

from __future__ import annotations

import re
from collections import Counter

import pdfplumber

from ..models import Document, Page, Table
from .grid import Cell, header_rows, is_number, normalise

_HEADING = re.compile(
    r"^\s*(?:\d+(?:\.\d+){0,3}\.?|Annex(?:ure)?[\s-]*[IVX\d]+|Appendix[\s-]*[A-Z\d]+)\s+[A-Za-z(]"
)
_CAPTION = re.compile(r"^\s*Table\s*[-:]?\s*[\w.\-]+", re.I)
_CHAINAGE = re.compile(r"\d{1,4}\s*\+\s*\d{3}")
_PAGE_NO = re.compile(r"^\s*(page\s*)?\d{1,4}(\s*(of|/)\s*\d{1,4})?\s*$", re.I)

MAX_WORDS_KEPT = 6000  # per page; a drawing sheet can carry far more labels than a report page


def _clean(cell: object) -> str:
    if cell is None:
        return ""
    return re.sub(r"\s+", " ", str(cell)).strip()


def _key(line: str) -> str:
    """A line with its digits masked, so that 'Page 12' and 'Page 13' are the same line."""
    return re.sub(r"\d+", "#", re.sub(r"\s+", " ", line).strip().lower())


def is_heading(line: str) -> bool:
    """A numbered section heading, and not a table row that starts with its serial number."""
    if len(line) >= 120 or not _HEADING.match(line) or _CHAINAGE.search(line):
        return False
    tokens = line.split()
    return len(tokens) <= 16 and sum(1 for t in tokens[1:] if is_number(t)) <= 1


def running_lines(texts: list[str]) -> set[str]:
    """Lines printed on most pages: the running header and footer."""
    if len(texts) < 5:
        return set()
    seen: Counter[str] = Counter()
    for text in texts:
        for key in {_key(ln) for ln in text.splitlines() if ln.strip()}:
            seen[key] += 1
    need = max(3, int(len(texts) * 0.4))
    return {key for key, n in seen.items() if n >= need and len(key) >= 4}


def _table_cells(tb) -> tuple[list[Cell], int, int]:
    """Cells of a pdfplumber table with the rows and columns each one covers."""
    raw = tb.extract()
    rows = tb.rows
    n_rows = len(rows)
    n_cols = max((len(r.cells) for r in rows), default=0)
    col_x0: list[float | None] = [None] * n_cols
    row_top: list[float | None] = [None] * n_rows
    for r, row in enumerate(rows):
        for c, box in enumerate(row.cells):
            if box is None:
                continue
            col_x0[c] = box[0] if col_x0[c] is None else min(col_x0[c], box[0])
            row_top[r] = box[1] if row_top[r] is None else min(row_top[r], box[1])
    cells: list[Cell] = []
    for r, row in enumerate(rows):
        for c, box in enumerate(row.cells):
            if box is None:
                continue
            c1 = c
            while c1 + 1 < n_cols and (col_x0[c1 + 1] is None or col_x0[c1 + 1] < box[2] - 1.5):
                c1 += 1
            r1 = r
            while r1 + 1 < n_rows and (row_top[r1 + 1] is None or row_top[r1 + 1] < box[3] - 1.5):
                r1 += 1
            text = _clean(raw[r][c]) if r < len(raw) and c < len(raw[r]) else ""
            cells.append(Cell(text=text, r0=r, c0=c, r1=r1, c1=c1))
    return cells, n_rows, n_cols


def _lines(words: list[dict], boxes: list[tuple]) -> list[tuple[float, str]]:
    """Text lines outside the tables of a page, as (top, text), from the top of the page down."""
    rows: list[tuple[float, list[dict]]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        cx, cy = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
        if any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in boxes):
            continue
        if rows and abs(rows[-1][0] - w["top"]) <= 3:
            rows[-1][1].append(w)
        else:
            rows.append((w["top"], [w]))
    return [(top, " ".join(w["text"] for w in sorted(ws, key=lambda w: w["x0"]))) for top, ws in rows]


def _caption_above(lines: list[tuple[float, str]], top: float, running: set[str]) -> str | None:
    """The line printed just above a table."""
    for line_top, text in reversed(lines):
        if line_top >= top or line_top < top - 90:
            continue
        if _key(text) in running or _PAGE_NO.match(text) or _CHAINAGE.search(text):
            continue
        if _CAPTION.match(text) or len(text) <= 110:
            return text.strip()
    return None


def _signature(cells: list[Cell]) -> tuple[str, ...]:
    return tuple(sorted({_key(c.text) for c in cells if c.text and not _PAGE_NO.match(c.text)}))


def read_pdf(path: str, doc_id: str, name: str) -> Document:
    doc = Document(id=doc_id, name=name, path=path, format="pdf")
    last_table: Table | None = None
    last_section: str | None = None
    with pdfplumber.open(path) as pdf:
        # First pass: text, words and raw tables of every page.
        texts: list[str] = []
        found_all: list[list[tuple]] = []
        words_all: list[list[dict]] = []
        for page in pdf.pages:
            try:
                texts.append(page.extract_text() or "")
            except Exception:  # a damaged content stream must not stop the whole package
                texts.append("")
            try:
                words_all.append(page.extract_words(keep_blank_chars=False, use_text_flow=False))
            except Exception:
                words_all.append([])
            try:
                tables = page.find_tables()
            except Exception:
                tables = []
            found: list[tuple] = []
            for tb in tables:
                try:
                    cells, n_rows, n_cols = _table_cells(tb)
                except Exception:
                    continue
                found.append((tb.bbox, cells, n_rows, n_cols, [r.bbox for r in tb.rows]))
            found_all.append(found)
            doc.pages.append(
                Page(
                    number=len(texts),
                    text=texts[-1],
                    width=float(page.width),
                    height=float(page.height),
                    n_words=len(words_all[-1]),
                    n_tables=len(found),
                    n_images=len(page.images),
                    words=[
                        (w["text"], round(w["x0"], 1), round(w["top"], 1), round(w["x1"], 1), round(w["bottom"], 1))
                        for w in words_all[-1][:MAX_WORDS_KEPT]
                    ],
                )
            )
            page.flush_cache()

        # The running header and footer: lines, and small tables, printed on most pages.
        running = running_lines(texts)
        signatures: Counter[tuple[str, ...]] = Counter()
        for found in found_all:
            for sig in {_signature(t[1]) for t in found}:
                signatures[sig] += 1
        need = max(3, int(len(texts) * 0.4))
        running_tables = {sig for sig, n in signatures.items() if n >= need and len(texts) >= 5}
        doc.meta["running_lines"] = len(running)

        for number, found in enumerate(found_all, start=1):
            page_obj = doc.pages[number - 1]
            boxes = [t[0] for t in found]
            lines = _lines(words_all[number - 1], boxes)
            headings = [(top, text.strip()) for top, text in lines if is_heading(text) and _key(text) not in running]

            for bbox, cells, n_rows, n_cols, raw_boxes in found:
                filled = [c.text for c in cells if c.text]
                if n_rows < 2 or n_cols < 2 or not filled:
                    continue
                if _signature(cells) in running_tables or all(_key(t) in running or _PAGE_NO.match(t) for t in filled):
                    continue  # the running header drawn as a table
                for top, text in headings:
                    if top < bbox[1]:
                        last_section = text
                n_head = header_rows(cells, n_rows)
                at_top = bbox[1] < page_obj.height * 0.35
                own_caption = _caption_above(lines, bbox[1], running)
                titled = bool(own_caption and _CAPTION.match(own_caption))  # "Table 5.2: ..." starts a new table
                floor = last_table.bbox[3] if last_table is not None and last_table.page == number and last_table.bbox else 0.0
                if any(floor <= top < bbox[1] for top, _ in headings):
                    titled = True  # a numbered heading stands between the last table and this one
                follows = last_table is not None and last_table.page in (number, number - 1) and not titled
                continued = False
                if follows and n_head == 0 and n_cols == last_table.raw_cols and last_table.spans:
                    grid = normalise(cells, n_rows, n_cols, spans=[tuple(s) for s in last_table.spans], n_header=0)
                    continued = True
                else:
                    grid = normalise(cells, n_rows, n_cols)
                    if grid is None:
                        continue
                    if follows and n_head == 0 and len(grid.header) == len(last_table.header) and at_top:
                        continued = True
                    elif (
                        follows
                        and last_table.page == number - 1
                        and at_top
                        and n_head
                        and [h.lower() for h in grid.header] == [h.lower() for h in last_table.header]
                    ):
                        continued = True  # a long table that repeats its heading on the next page
                if grid is None or not grid.body:
                    continue
                body_boxes = [raw_boxes[i] if i < len(raw_boxes) else None for i in grid.body_rows]
                if continued:
                    header = list(last_table.header)
                    caption, section = last_table.caption, last_table.section
                    body = [(row + [""] * len(header))[: len(header)] for row in grid.body]
                else:
                    header, body = grid.header, grid.body
                    caption, section = own_caption, last_section
                    if grid.title and not caption:
                        caption = grid.title
                    if n_head == 0:
                        header = [""] * len(grid.header)  # a table of labels and values, without headings
                table = Table(
                    doc_id=doc_id,
                    index=len(doc.tables),
                    header=header,
                    rows=body,
                    page=number,
                    bbox=tuple(round(v, 1) for v in bbox),
                    row_bboxes=[tuple(round(v, 1) for v in b) if b else None for b in body_boxes],
                    caption=caption,
                    section=section,
                    continued=continued,
                    spans=[list(s) for s in grid.spans],
                    raw_cols=n_cols,
                    title=grid.title,
                )
                doc.tables.append(table)
                last_table = table
            for top, text in headings:
                last_section = text
    return doc


def _pdfium_words(textpage, height: float) -> list[tuple[str, float, float, float, float]]:
    """Words of a page with their boxes, from pdfium's text segments (top-left origin, as pdfplumber gives them).

    pdfium returns runs of text on one line with one box each. A run is split
    into words, each given its share of the run's width by its length.
    """
    out: list[tuple[str, float, float, float, float]] = []
    for i in range(textpage.count_rects()):
        left, bottom, right, top = textpage.get_rect(i)
        run = textpage.get_text_bounded(left, bottom, right, top) or ""
        tokens = run.split()
        if not tokens:
            continue
        total = sum(len(t) + 1 for t in tokens) - 1
        width = max(0.1, right - left)
        pos = 0
        for t in tokens:
            x0 = left + width * pos / total
            x1 = left + width * (pos + len(t)) / total
            out.append((t, x0, height - top, x1, height - bottom))
            pos += len(t) + 1
        if len(out) >= MAX_WORDS_KEPT:
            break
    return out


def read_pdf_text_only(path: str, doc_id: str, name: str) -> Document:
    """Second reader for a file the first one cannot parse: page text, no tables."""
    import pypdfium2

    doc = Document(id=doc_id, name=name, path=path, format="pdf")
    pdf = pypdfium2.PdfDocument(path)
    try:
        for number in range(1, len(pdf) + 1):
            page = pdf[number - 1]
            width, height = page.get_size()
            words: list[tuple[str, float, float, float, float]] = []
            try:
                textpage = page.get_textpage()
                text = textpage.get_text_bounded() or ""
                words = _pdfium_words(textpage, float(height))
                textpage.close()
            except Exception:
                text = ""
            n_images = sum(1 for obj in page.get_objects(max_depth=1) if obj.type == pypdfium2.raw.FPDF_PAGEOBJ_IMAGE)
            doc.pages.append(
                Page(
                    number=number,
                    text=text,
                    width=float(width),
                    height=float(height),
                    n_words=len(text.split()),
                    n_images=n_images,
                    words=words,
                )
            )
            page.close()
    finally:
        pdf.close()
    doc.meta["reader"] = "text only"
    return doc
