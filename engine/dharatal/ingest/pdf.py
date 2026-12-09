"""PDF reader: page text, word positions and tables with their position on the page."""

from __future__ import annotations

import re

import pdfplumber

from ..models import Document, Page, Table

_HEADING = re.compile(r"^\s*(?:\d+(?:\.\d+){0,3}\.?|Annex(?:ure)?[\s-]*[IVX\d]+|Appendix[\s-]*[A-Z\d]+)\s+\S")
_CAPTION = re.compile(r"^\s*Table\s*[-:]?\s*[\w.\-]+", re.I)
_NUMERIC = re.compile(r"^[\s\d.,+\-/()%xX×]*$")

MAX_WORDS_KEPT = 6000  # per page; a drawing sheet can carry far more labels than a report page


def _clean(cell: object) -> str:
    if cell is None:
        return ""
    return re.sub(r"\s+", " ", str(cell)).strip()


def _looks_like_header(row: list[str]) -> bool:
    filled = [c for c in row if c]
    if len(filled) < 2:
        return False
    numeric = sum(1 for c in filled if _NUMERIC.match(c))
    return numeric <= len(filled) * 0.3


def _merge_header_rows(rows: list[list[str]]) -> tuple[list[str], int]:
    """Join a two-row header ('Design Chainage' over 'From' / 'To') into one row."""
    header = rows[0]
    if len(rows) < 3:
        return header, 1
    second = rows[1]
    has_gap = any(not c for c in header)
    if has_gap and _looks_like_header(second) and not any(_NUMERIC.match(c) and c for c in second):
        merged: list[str] = []
        last = ""
        for top, low in zip(header, second):
            if top:
                last = top
            merged.append(" ".join(p for p in (top or last, low) if p).strip())
        return merged, 2
    return header, 1


def _caption_above(page: pdfplumber.page.Page, top: float) -> tuple[str | None, str | None]:
    """Caption and nearest section heading printed above a table."""
    if top <= 2:
        return None, None
    try:
        text = page.crop((0, max(0, top - 90), page.width, top)).extract_text() or ""
    except ValueError:
        return None, None
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    caption = None
    section = None
    for ln in reversed(lines):
        if caption is None and (_CAPTION.match(ln) or len(ln) <= 110):
            caption = ln
        if section is None and _HEADING.match(ln):
            section = ln
        if caption and section:
            break
    return caption, section


def read_pdf(path: str, doc_id: str, name: str) -> Document:
    doc = Document(id=doc_id, name=name, path=path, format="pdf")
    last_table: Table | None = None
    last_section: str | None = None
    with pdfplumber.open(path) as pdf:
        for number, page in enumerate(pdf.pages, start=1):
            try:
                words_raw = page.extract_words(keep_blank_chars=False, use_text_flow=False)
            except Exception:  # a damaged content stream must not stop the whole package
                words_raw = []
            words = [
                (w["text"], round(w["x0"], 1), round(w["top"], 1), round(w["x1"], 1), round(w["bottom"], 1))
                for w in words_raw[:MAX_WORDS_KEPT]
            ]
            text = page.extract_text() or ""
            for ln in text.splitlines():
                if _HEADING.match(ln) and len(ln) < 120:
                    last_section = ln.strip()
            try:
                found = page.find_tables()
            except Exception:
                found = []
            page_obj = Page(
                number=number,
                text=text,
                width=float(page.width),
                height=float(page.height),
                n_words=len(words_raw),
                n_tables=len(found),
                n_images=len(page.images),
                words=words,
            )
            doc.pages.append(page_obj)
            for tb in found:
                raw = [[_clean(c) for c in row] for row in tb.extract()]
                raw_boxes = [r.bbox for r in tb.rows]
                keep = [i for i, r in enumerate(raw) if any(r)]
                rows = [raw[i] for i in keep]
                boxes = [raw_boxes[i] if i < len(raw_boxes) else None for i in keep]
                if len(rows) < 2 or max(len(r) for r in rows) < 2:
                    continue
                caption, section = _caption_above(page, tb.bbox[1])
                first = rows[0]
                continued = (
                    last_table is not None
                    and not _looks_like_header(first)
                    and len(first) == len(last_table.header)
                    and last_table.page in (number, number - 1)
                )
                # A long table that repeats its header row on the next page.
                repeated = (
                    last_table is not None
                    and not continued
                    and last_table.page == number - 1
                    and first == last_table.header
                    and tb.bbox[1] < page.height * 0.35
                    and not (caption and _CAPTION.match(caption))
                )
                if continued or repeated:
                    skip = 1 if repeated else 0
                    header, body, body_boxes = last_table.header, rows[skip:], boxes[skip:]
                    caption = last_table.caption
                    section = last_table.section
                    continued = True
                else:
                    header, used = _merge_header_rows(rows)
                    body, body_boxes = rows[used:], boxes[used:]
                table = Table(
                    doc_id=doc_id,
                    index=len(doc.tables),
                    header=header,
                    rows=body,
                    page=number,
                    bbox=tuple(round(v, 1) for v in tb.bbox),
                    row_bboxes=[tuple(round(v, 1) for v in b) if b else None for b in body_boxes],
                    caption=caption,
                    section=section or last_section,
                    continued=continued,
                )
                doc.tables.append(table)
                last_table = table
    return doc
