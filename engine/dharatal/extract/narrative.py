"""Reads project-level parameters and stated counts from running text."""

from __future__ import annotations

import re
from collections import Counter
from functools import lru_cache
from typing import Any

from ..chainage import parse_number
from ..models import Document, Page, Record, Source
from .lexicon import lexicon, load_pack
from .tables import FACILITY_WORDS


_TCS_WIDTH = re.compile(
    r"\b(TCS[\s-]*\d+[A-Za-z]?)\b[\s:,(–-]*(?:has\s+(?:a\s+)?)?"
    r"(?:total|overall|formation)\s+(?:formation\s+)?width\s*(?:is|of|[:=-])?\s*(\d+(?:\.\d+)?)\s*m\b",
    re.I,
)


@lru_cache(maxsize=1)
def _pack() -> dict[str, Any]:
    pack = load_pack("parameters.yaml")
    for p in pack["parameters"]:
        p["_compiled"] = [re.compile(x, re.I) for x in p["patterns"]]
    pack["_count"] = re.compile(pack["count_pattern"], re.I)
    pack["_terrain"] = re.compile(pack["terrain_pattern"], re.I)
    pack["_nh"] = re.compile(pack["nh_pattern"])
    return pack


def parameter_defs() -> dict[str, dict[str, Any]]:
    return {p["name"]: p for p in _pack()["parameters"]}


def _flatten(page: Page, tables: list[tuple[float, float, float, float]]) -> tuple[str, list[tuple[int, int, int]]]:
    """Running text of a page joined by spaces, with (start, end, word index) offsets.

    Words inside a table are left out: tables are read cell by cell elsewhere,
    and a flattened row ("Major Bridge 2 Minor Bridge 5") reads as false prose.
    """
    parts: list[str] = []
    spans: list[tuple[int, int, int]] = []
    pos = 0
    for i, w in enumerate(page.words):
        text = w[0]
        cx, cy = (w[1] + w[3]) / 2, (w[2] + w[4]) / 2
        if any(b[0] <= cx <= b[2] and b[1] <= cy <= b[3] for b in tables):
            continue
        spans.append((pos, pos + len(text), i))
        parts.append(text)
        pos += len(text) + 1
    return " ".join(parts), spans


def _bbox(page: Page, spans: list[tuple[int, int, int]], start: int, end: int):
    hit = [page.words[i] for s, e, i in spans if s < end and e > start]
    if not hit:
        return None
    # A match that wraps onto the next line would give a box across the whole
    # column; keep the words on the first line only.
    top = hit[0][2]
    line = [w for w in hit if abs(w[2] - top) < 4] or hit
    return (
        min(w[1] for w in line),
        min(w[2] for w in line),
        max(w[3] for w in line),
        max(w[4] for w in line),
    )


def records_from_text(doc: Document) -> list[Record]:
    pack = _pack()
    lex = lexicon()
    records: list[Record] = []
    n = 0
    boxes: dict[int, list] = {}
    for t in doc.tables:
        if t.page is not None and t.bbox is not None:
            boxes.setdefault(t.page, []).append(t.bbox)
    if doc.kind in ("drawings", "tcs") and doc.meta.get("reader") == "text only":
        # The text of a drawing comes in drawing order, not reading order: "250 mm WMM 40 mm BC" is two layers
        # read across each other. Its structure boxes are read by extract.drawings instead.
        return records
    for page in doc.pages:
        if doc.format in ("pdf", "pptx"):
            flat, spans = _flatten(page, boxes.get(page.number, []))
        else:
            continue  # a workbook is all tables; its cells are read as records
        if not flat:
            continue

        def source(m: re.Match, group: int = 0) -> Source:
            start, end = m.span(group)
            snippet = flat[max(0, m.start() - 70) : min(len(flat), m.end() + 70)].strip()
            return Source(
                doc_id=doc.id,
                doc_name=doc.name,
                doc_kind=doc.kind,
                page=page.number if doc.format in ("pdf", "pptx") else None,
                sheet=doc.sheets[page.number - 1] if doc.format == "xlsx" and page.number <= len(doc.sheets) else None,
                bbox=_bbox(page, spans, m.start(), m.end()) if spans else None,
                snippet=snippet,
            )

        for p in pack["parameters"]:
            seen: set[tuple[int, int]] = set()
            for pattern in p["_compiled"]:
                for m in pattern.finditer(flat):
                    if m.span(1) in seen:
                        continue
                    seen.add(m.span(1))
                    raw = m.group(1)
                    value = pack["word_numbers"].get(raw.lower()) if raw.isalpha() else parse_number(raw)
                    if value is None:
                        continue
                    n += 1
                    src = source(m)
                    records.append(
                        Record(
                            id=f"{doc.id}:p{page.number}:x{n}",
                            kind="param",
                            doc_id=doc.id,
                            doc_name=doc.name,
                            doc_kind=doc.kind,
                            attrs={"name": p["name"], "value": float(value), "origin": "text", "raw": raw},
                            sources={"_row": src, "value": src},
                        )
                    )

        for m in _TCS_WIDTH.finditer(flat):
            n += 1
            src = source(m)
            records.append(Record(
                id=f"{doc.id}:p{page.number}:tcs{n}", kind="tcs_width",
                doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind,
                attrs={"tcs_type": m.group(1), "formation_width_m": float(m.group(2))},
                sources={"_row": src, "formation_width_m": src},
            ))

        for m in pack["_count"].finditer(flat):
            label = m.group(2)
            canonical = lex.structure_type(label)
            key = canonical or next(
                (name for name, pat in FACILITY_WORDS if re.search(pat, label, re.I)),
                re.sub(r"[^a-z]+", "_", label.lower()).strip("_").rstrip("s"),
            )
            n += 1
            src = source(m)
            context = flat[max(0, m.start() - 60) : m.end() + 20]
            records.append(
                Record(
                    id=f"{doc.id}:p{page.number}:c{n}",
                    kind="count",
                    doc_id=doc.id,
                    doc_name=doc.name,
                    doc_kind=doc.kind,
                    attrs={"label": label, "type": key, "count": float(m.group(1)), "origin": "text"},
                    sources={"_row": src, "count": src},
                    scope="existing" if re.search(r"existing", context, re.I) else "proposed",
                )
            )
    return records


def infer_context(docs: list[Document], records: list[Record]) -> dict[str, Any]:
    """Project particulars read from the package itself; the officer can override them."""
    pack = _pack()
    nh: Counter[str] = Counter()
    terrain: Counter[str] = Counter()
    for doc in docs:
        for page in doc.pages[:40]:
            for m in pack["_nh"].finditer(page.text):
                nh[m.group(1).upper()] += 1
            for m in pack["_terrain"].finditer(page.text):
                word = m.group(1).lower()
                if "plain" in word or "rolling" in word:
                    terrain["plain_rolling"] += 1
                elif "steep" in word:
                    terrain["steep"] += 1
                else:
                    terrain["mountainous"] += 1
    lanes = Counter(
        int(r.attrs["value"]) for r in records if r.kind == "param" and r.attrs.get("name") == "lanes"
    )
    ctx: dict[str, Any] = {}
    if nh:
        ctx["nh_number"] = nh.most_common(1)[0][0]
        ctx["nh_mentions"] = dict(nh)
    if terrain:
        ctx["terrain"] = terrain.most_common(1)[0][0]
    if lanes:
        ctx["lanes"] = lanes.most_common(1)[0][0]
    dated = dpr_date(docs)
    if dated:
        ctx["dpr_date"], ctx["dpr_date_from"] = dated
    return ctx


MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                      "september", "october", "november", "december"), start=1)}
_COVER_DATE = re.compile(r"\b(" + "|".join(MONTHS) + r")[,\s]+((?:19|20)\d{2})\b", re.I)


def dpr_date(docs: list[Document]) -> tuple[str, str] | None:
    """The DPR's date as printed on the cover of the Main Report ("December 2025"): (YYYY-MM-01, where it was read).

    Only the first two pages are read, where the submission date is printed; a date in the body may be a survey or a
    reference. The officer's own date, when given for the project, takes precedence.
    """
    for doc in sorted(docs, key=lambda d: d.kind != "main_report"):
        if doc.format != "pdf" or doc.kind not in ("main_report", "feasibility_report"):
            continue
        for page in doc.pages[:2]:
            m = _COVER_DATE.search(page.text or "")
            if m:
                return f"{m.group(2)}-{MONTHS[m.group(1).lower()]:02d}-01", f"{doc.name}, page {page.number}"
    return None
