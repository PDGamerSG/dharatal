"""Scanned pages read by Sarvam Vision (Document AI), so that the checks can use them.

A page without a text layer is a scan: without OCR the review can only list it
for manual reading. With ``DHARATAL_OCR=sarvam`` and ``SARVAM_API_KEY`` set,
each such page is sent on its own to Sarvam's Document AI parse job, which
returns Markdown that keeps the reading order and the tables. The text becomes
the page's text (for parameters, counts and placeholder text), and every
Markdown table goes through the same table normaliser as a PDF table, so a
scanned schedule gives records like a typed one.

The layer is off by default because the page leaves the machine. Pages of
drawing volumes are not sent, and at most ``DHARATAL_OCR_MAX_PAGES`` pages
(25 by default) are read per review. Every page read this way is marked, and
findings that rest on it say the text came from OCR.
"""

from __future__ import annotations

import io
import os
import re
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from typing import Callable

from .ingest.grid import Cell, normalise
from .models import Document, Table

TERMINAL = {"completed", "partially_completed", "failed", "rejected"}
_SEPARATOR = re.compile(r"^\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
_HEADING = re.compile(r"^\s*(#{1,6}\s+|\*\*)(.+?)(\*\*)?\s*$")
SKIP_KINDS = {"drawings", "drawing"}


class OcrError(RuntimeError):
    pass


def configured() -> bool:
    return os.environ.get("DHARATAL_OCR", "").lower() == "sarvam" and bool(os.environ.get("SARVAM_API_KEY"))


def max_pages() -> int:
    try:
        return max(0, int(os.environ.get("DHARATAL_OCR_MAX_PAGES", "25")))
    except ValueError:
        return 25


def _base() -> str:
    return os.environ.get("DHARATAL_SARVAM_URL", "https://api.sarvam.ai").rstrip("/")


def _headers() -> dict[str, str]:
    return {"api-subscription-key": os.environ.get("SARVAM_API_KEY", "")}


def page_pdf(path: str, number: int) -> bytes:
    """One page of a PDF as a PDF of its own."""
    import pypdfium2

    src = pypdfium2.PdfDocument(path)
    out = pypdfium2.PdfDocument.new()
    try:
        out.import_pages(src, [number - 1])
        buf = io.BytesIO()
        out.save(buf)
        return buf.getvalue()
    finally:
        out.close()
        src.close()


def parse_page(pdf: bytes, language: str = "en-IN", timeout: float = 180.0) -> str:
    """Markdown of one page from Sarvam Document AI."""
    import httpx

    with httpx.Client(base_url=_base(), headers=_headers(), timeout=60.0) as client:
        r = client.post("/doc-ai/v1/job/parse", files={"file": ("page.pdf", pdf, "application/pdf")},
                        data={"language": language, "output_format": "md"})
        if r.status_code >= 400:
            raise OcrError(f"The OCR service refused the page ({r.status_code}).")
        job = r.json()["job_id"]
        waited, status = 0.0, ""
        while waited < timeout:
            st = client.get(f"/doc-ai/v1/job/{job}/status").json()
            status = st.get("status", "")
            if status in TERMINAL:
                break
            time.sleep(2.0)
            waited += 2.0
        if status not in ("completed", "partially_completed"):
            raise OcrError(f"The OCR job ended as {status or 'unfinished'}.")
        link = client.get(f"/doc-ai/v1/job/{job}/download-url").json()
    got = httpx.request(link.get("method", "GET"), link["url"], headers=link.get("headers") or {}, timeout=60.0)
    got.raise_for_status()
    with zipfile.ZipFile(io.BytesIO(got.content)) as zf:
        names = [n for n in zf.namelist() if n.lower().endswith(".md")]
        if not names:
            raise OcrError("The OCR output had no Markdown file.")
        return zf.read(names[0]).decode("utf-8", errors="replace")


def markdown_tables(md: str) -> list[tuple[str | None, list[list[str]]]]:
    """Pipe tables of a Markdown text, each with the heading or bold line above it."""
    out: list[tuple[str | None, list[list[str]]]] = []
    caption: str | None = None
    rows: list[list[str]] = []
    for line in md.splitlines() + [""]:
        stripped = line.strip()
        if stripped.startswith("|"):
            if _SEPARATOR.match(stripped):
                continue
            cells = [c.strip().replace("<br>", " ") for c in stripped.strip("|").split("|")]
            rows.append(cells)
            continue
        if rows:
            out.append((caption, rows))
            rows = []
        m = _HEADING.match(stripped)
        if m:
            caption = m.group(2).strip()
        elif stripped and len(stripped) < 140 and re.match(r"(?i)^(table|schedule|annex|list)\b", stripped):
            caption = stripped
    return out


def plain_text(md: str) -> str:
    text = re.sub(r"^\s*#{1,6}\s*", "", md, flags=re.M)
    text = text.replace("**", "")
    text = re.sub(r"^\|?\s*:?-{2,}.*$", "", text, flags=re.M)
    return re.sub(r"[ \t]+", " ", text.replace("|", " ")).strip()


def apply(doc: Document, number: int, md: str) -> int:
    """Put the OCR text and tables of page ``number`` into the document. Returns the number of tables added."""
    page = doc.pages[number - 1]
    page.text = plain_text(md)
    page.n_words = len(page.text.split())
    added = 0
    for caption, rows in markdown_tables(md):
        width = max(len(r) for r in rows)
        if width < 2 or len(rows) < 2:
            continue
        cells = [Cell(text=(row + [""] * width)[c], r0=r, c0=c, r1=r, c1=c) for r, row in enumerate(rows) for c in range(width)]
        grid = normalise(cells, len(rows), width)
        if grid is None or not grid.body:
            continue
        doc.tables.append(
            Table(
                doc_id=doc.id,
                index=len(doc.tables),
                header=grid.header,
                rows=grid.body,
                page=number,
                caption=caption or grid.title,
                section=caption,
                spans=[list(s) for s in grid.spans],
                raw_cols=width,
                title=grid.title,
            )
        )
        added += 1
    doc.meta.setdefault("ocr_pages", []).append(number)
    return added


def read_scanned_pages(docs: list[Document], say: Callable[[str], None] | None = None) -> dict[str, int]:
    """OCR the pages without text, up to the page limit. Returns counts for the result."""
    wanted: list[tuple[Document, int]] = []
    for doc in docs:
        if doc.format != "pdf" or doc.kind in SKIP_KINDS or doc.meta.get("tables_not_read"):
            continue
        wanted += [(doc, p.number) for p in doc.pages if not p.machine_readable]
    budget = max_pages()
    chosen, skipped = wanted[:budget], len(wanted) - min(len(wanted), budget)
    done = failed = tables = 0

    def work(item: tuple[Document, int]) -> tuple[Document, int, str | None]:
        doc, number = item
        try:
            return doc, number, parse_page(page_pdf(doc.path, number))
        except Exception:
            return doc, number, None

    with ThreadPoolExecutor(max_workers=4) as pool:
        for doc, number, md in pool.map(work, chosen):
            if say:
                say(f"Reading scanned page {number} of {doc.name}")
            if md is None or not md.strip():
                failed += 1
                continue
            tables += apply(doc, number, md)
            done += 1
    return {"pages_read": done, "pages_failed": failed, "pages_over_limit": skipped, "tables": tables}
