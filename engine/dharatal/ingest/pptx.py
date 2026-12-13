"""Slide deck reader (PowerPoint .pptx), for appraisal papers such as the PATSC presentation.

A .pptx file is a zip of XML parts, so no extra library is needed. Each slide
becomes a page: its text runs become words with a box placed at the shape
that holds them, and each table on the slide becomes a table. The figures an
appraisal committee sees (length, cost, structure counts) are then read by
the same extractors as a PDF, and checked against the DPR.
"""

from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET  # stdlib expat: no external entities, guarded against entity expansion

from ..models import Document, Page, Table

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
}
EMU_PER_PT = 12700.0
_SLIDE = re.compile(r"ppt/slides/slide(\d+)\.xml$")


def _text(el: ET.Element) -> str:
    """Text of a shape or cell, one line per paragraph, joined by spaces."""
    lines = []
    for para in el.iter(f"{{{NS['a']}}}p"):
        line = "".join(t.text or "" for t in para.iter(f"{{{NS['a']}}}t"))
        if line.strip():
            lines.append(re.sub(r"\s+", " ", line).strip())
    return " ".join(lines)


def _box(el: ET.Element) -> tuple[float, float, float, float] | None:
    xfrm = el.find("p:xfrm", NS)  # a table's frame
    if xfrm is None:
        xfrm = el.find(".//a:xfrm", NS)  # a shape
    if xfrm is None:
        return None
    off = xfrm.find("a:off", NS)
    ext = xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    x, y = int(off.get("x", 0)) / EMU_PER_PT, int(off.get("y", 0)) / EMU_PER_PT
    w, h = int(ext.get("cx", 0)) / EMU_PER_PT, int(ext.get("cy", 0)) / EMU_PER_PT
    return (x, y, x + w, y + h)


def _words(text: str, box: tuple[float, float, float, float]) -> list[tuple[str, float, float, float, float]]:
    """Split a shape's text into words laid along the top of its box (an estimate of where each word is)."""
    tokens = text.split()
    if not tokens:
        return []
    x0, top, x1, _ = box
    width = max(1.0, x1 - x0)
    total = sum(len(t) + 1 for t in tokens)
    out, pos = [], 0
    for t in tokens:
        a = x0 + width * pos / total
        pos += len(t) + 1
        b = x0 + width * (pos - 1) / total
        out.append((t, a, top, b, top + 12.0))
    return out


def read_pptx(path: str, doc_id: str, name: str) -> Document:
    doc = Document(id=doc_id, name=name, path=path, format="pptx")
    with zipfile.ZipFile(path) as zf:
        slides = sorted(
            ((int(m.group(1)), n) for n in zf.namelist() if (m := _SLIDE.search(n))),
        )
        size = (720.0, 540.0)
        if "ppt/presentation.xml" in zf.namelist():
            pres = ET.fromstring(zf.read("ppt/presentation.xml"))
            sz = pres.find("p:sldSz", NS)
            if sz is not None:
                size = (int(sz.get("cx", 0)) / EMU_PER_PT, int(sz.get("cy", 0)) / EMU_PER_PT)
        for number, part in slides:
            root = ET.fromstring(zf.read(part))
            words: list[tuple[str, float, float, float, float]] = []
            texts: list[str] = []
            title = None
            shapes: list[tuple[tuple[float, float, float, float], str]] = []
            top_text: tuple[float, str] | None = None  # the top-most short text: the title when no placeholder says so
            n_images = len(root.findall(".//p:pic", NS))
            n_tables = 0
            for sp in root.iter(f"{{{NS['p']}}}sp"):
                text = _text(sp)
                if not text:
                    continue
                ph = sp.find(".//p:nvPr/p:ph", NS)
                if ph is not None and ph.get("type") in ("title", "ctrTitle") and title is None:
                    title = text
                texts.append(text)
                box = _box(sp) or (0.0, 0.0, size[0], size[1])
                shapes.append((box, text))
                if len(text) <= 90 and (top_text is None or box[1] < top_text[0]):
                    top_text = (box[1], text)
                words += _words(text, box)
            title = title or (top_text[1] if top_text else None)
            for frame in root.iter(f"{{{NS['p']}}}graphicFrame"):
                tbl = frame.find(".//a:tbl", NS)
                if tbl is None:
                    continue
                rows = [[_text(tc) for tc in tr.findall("a:tc", NS)] for tr in tbl.findall("a:tr", NS)]
                rows = [r for r in rows if any(c for c in r)]
                if len(rows) < 2:
                    continue
                width = max(len(r) for r in rows)
                rows = [r + [""] * (width - len(r)) for r in rows]
                n_tables += 1
                fbox = _box(frame)
                above = None
                if fbox is not None:
                    # the label printed just above the table ("Minor Bridges"), as a PDF caption is
                    near = [(fbox[1] - b[3], t) for b, t in shapes if len(t) <= 90 and t != title and b[3] <= fbox[1] + 6]
                    above = min(near)[1] if near else None
                texts.append("\n".join(" | ".join(r) for r in rows))
                doc.tables.append(
                    Table(
                        doc_id=doc_id,
                        index=len(doc.tables),
                        header=rows[0],
                        rows=rows[1:],
                        page=number,
                        bbox=fbox,
                        caption=above or title or f"Slide {number}",
                        section=title,
                        raw_cols=width,
                    )
                )
            doc.pages.append(
                Page(
                    number=number,
                    text="\n".join(texts),
                    width=size[0],
                    height=size[1],
                    n_words=len(words),
                    n_tables=n_tables,
                    n_images=n_images,
                    words=words,
                )
            )
    doc.meta["reader"] = "slides"
    return doc
