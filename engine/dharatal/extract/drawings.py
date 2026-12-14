"""Structures read from the drawings: the structure boxes of plan and profile sheets and the title blocks of GADs.

A plan and profile sheet prints a small table for each structure on it, the
"STRUCTURE DETAIL" box: existing and proposed chainage, existing and proposed
type, what is to be done (retain, dismantle, new construction, reconstruction)
and the existing and proposed span arrangement. A General Arrangement Drawing
prints the same particulars in its title block. Both are read here into
structure records, so that the drawings join the technical schedules, the
report and the estimate in the structure reconciliation (XD-02, XD-03).

Drawing volumes run to hundreds of megabytes and are often read as text only
(see ``ingest``): the words and their boxes come from pdfium, so each record
still points to its sheet and the place on it.
"""

from __future__ import annotations

import re

from ..chainage import parse_chainage
from ..models import Document, Record, Source
from .lexicon import lexicon
from .narrative import _bbox, _flatten
from .tables import parse_span

_CH = r"\d{1,3}\s*\+\s*\d{3}(?:\.\d+)?"
_NONE = r"(?:-\s+)+"
_SPAN = r"\d+\s*[xX×]\s*\d+(?:\.\d+)?(?:\s*[xX×]\s*\d+(?:\.\d+)?)?\s*(?:Ø\s*)?M\b"
_PROPOSAL = r"NEW\s+CONS\w*\.?|RE-?\s*CONS\w*\.?|RECON\w*\.?|WIDEN\w*|REPAIR\w*|REHAB\w*|RETAIN\w*"

# One structure box of a plan and profile sheet, as its text runs.
BOX = re.compile(
    rf"(?P<ech>{_CH}|{_NONE})\s*(?P<pch>{_CH})\s+(?P<types>(?:(?!{_CH}).){{1,40}}?)\s*"
    rf"(?P<eprop>RETAIN\w*|DISMANTLE\w*|{_NONE})?\s*(?P<pprop>{_PROPOSAL})\s+"
    rf"(?P<espan>{_SPAN}|{_NONE})?\s*(?P<pspan>{_SPAN})",
    re.I,
)

# The title block of a General Arrangement Drawing.
GAD_TITLE = re.compile(r"GENERAL\s+ARRANGEMENT(?:\s+DRAWING)?\s+(?:OF\s+)?(?P<type>(?:(?!\b(?:AT|KM|CH)\b).){3,40}?)\s+(?:AT\s+)?(?:DESIGN\s+)?(?:KM|CH(?:AINAGE)?\.?)\s*[:.]?\s*(?P<ch>" + _CH + ")", re.I)
GAD_FIELDS = {
    "span_text": re.compile(r"SPAN\s+ARRANGEMENT\s*[:=-]?\s*(" + _SPAN + r"|\d+\s*[xX×]\s*\d+(?:\.\d+)?)", re.I),
    "total_length_m": re.compile(r"(?:TOTAL|OVERALL)\s+LENGTH(?:\s+OF\s+(?:BRIDGE|STRUCTURE))?\s*[:=-]?\s*(\d+(?:\.\d+)?)\s*M\b", re.I),
    "width": re.compile(r"(?:OVERALL|DECK|TOTAL)\s+WIDTH(?:\s+OF\s+(?:DECK|STRUCTURE|BRIDGE))?\s*[:=-]?\s*(\d+(?:\.\d+)?)\s*M\b", re.I),
    "vertical_clearance": re.compile(r"VERTICAL\s+CLEARANCE\s*[:=-]?\s*(\d+(?:\.\d+)?)\s*M\b", re.I),
}

# Short forms printed in the boxes. Anything else goes to the lexicon.
ABBREVIATIONS = {
    "PC": "pipe_culvert", "HPC": "pipe_culvert", "BC": "box_culvert", "SC": "slab_culvert",
    "MNB": "minor_bridge", "MJB": "major_bridge", "VUP": "vup", "LVUP": "lvup", "SVUP": "svup",
    "PUP": "pup", "CUP": "cup", "ROB": "rob", "RUB": "rub", "FLYOVER": "flyover", "FO": "flyover",
    "SYPHON": "syphon", "SIPHON": "syphon",
}


def _types(text: str) -> list[str]:
    """Structure types named in the type columns of a box, in order (existing first)."""
    out = []
    if re.search(r"canal\s+s[iy]phon", text, re.I):
        return ["syphon"]  # one name over both type columns
    for token in re.findall(r"[A-Za-z][A-Za-z.]*", text):
        key = token.replace(".", "").upper()
        kind = ABBREVIATIONS.get(key)
        if kind is None and len(key) > 3:
            kind = lexicon().structure_type(token)
        if kind:
            out.append(kind)
    return out


def _blank(text: str | None) -> bool:
    return not text or not text.replace("-", "").strip()


def records_from_drawings(doc: Document) -> list[Record]:
    if doc.kind != "drawings" or doc.format != "pdf":
        return []
    records: list[Record] = []
    n = 0
    for page in doc.pages:
        if not page.words:
            continue
        flat, spans = _flatten(page, [])

        def source(m: re.Match, group: str, caption: str) -> Source:
            return Source(
                doc_id=doc.id,
                doc_name=doc.name,
                doc_kind=doc.kind,
                page=page.number,
                bbox=_bbox(page, spans, m.start(group), m.end(group)),
                caption=caption,
                snippet=re.sub(r"\s+", " ", m.group(0)).strip()[:200],
            )

        for m in BOX.finditer(flat):
            kinds = _types(m.group("types"))
            if not kinds:
                continue
            existing_blank = _blank(m.group("ech"))
            ptype = kinds[-1]
            etype = kinds[0] if len(kinds) > 1 else (None if existing_blank else kinds[0])
            pch = parse_chainage(m.group("pch"))
            if pch is None:
                continue
            caption = f"Structure detail, sheet {page.number}"
            n += 1
            src = source(m, "pch", caption)
            ech = None if existing_blank else parse_chainage(m.group("ech"))
            espan, pspan = m.group("espan"), m.group("pspan")
            if ech is not None and espan is None:
                espan, pspan = pspan, None  # one span printed for a box with an existing structure: it is the existing one
            attrs = {"chainage": pch, "type": ptype, "frame": "design",
                     "remarks": re.sub(r"\s+", " ", m.group("pprop")).strip()}
            if pspan:
                attrs["span_text"] = pspan.strip()
                attrs.update(parse_span(pspan))
            if ech is not None:
                attrs["existing_chainage"] = ech
            records.append(Record(
                id=f"{doc.id}:p{page.number}:sd{n}", kind="structure", doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind,
                attrs=attrs, sources={k: src for k in ["_row", *attrs]}, scope="proposed", group=caption,
            ))
            if ech is not None and etype:
                # Read as a list of existing structures is read: by design chainage, with the existing one beside it.
                esrc = source(m, "ech", caption)
                eattrs = {"chainage": pch, "existing_chainage": ech, "type": etype, "frame": "design",
                          "remarks": re.sub(r"\s+", " ", m.group("eprop") or "").strip()}
                if not _blank(espan):
                    eattrs["span_text"] = espan.strip()
                    eattrs.update(parse_span(espan))
                records.append(Record(
                    id=f"{doc.id}:p{page.number}:sd{n}e", kind="structure", doc_id=doc.id, doc_name=doc.name,
                    doc_kind=doc.kind, attrs=eattrs, sources={k: esrc for k in ["_row", *eattrs]}, scope="existing",
                    group=caption,
                ))

        for m in GAD_TITLE.finditer(flat):
            phrase = m.group("type")
            named = lexicon().structure_type(phrase)
            kind = [named] if named else _types(phrase)
            ch = parse_chainage(m.group("ch"))
            if not kind or ch is None:
                continue
            caption = f"GAD title block, sheet {page.number}"
            n += 1
            src = source(m, "ch", caption)
            attrs = {"chainage": ch, "type": kind[-1], "frame": "design"}
            sources = {"_row": src, "chainage": src, "type": src, "frame": src}
            for attr, rx in GAD_FIELDS.items():
                f = rx.search(flat, m.end(), m.end() + 1500)
                if not f:
                    continue
                fsrc = Source(
                    doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind, page=page.number,
                    bbox=_bbox(page, spans, f.start(1), f.end(1)), caption=caption, snippet=f.group(0)[:200],
                )
                if attr == "span_text":
                    attrs["span_text"] = f.group(1).strip()
                    for k, v in parse_span(f.group(1)).items():
                        attrs[k] = v
                        sources[k] = fsrc
                else:
                    attrs[attr] = float(f.group(1))
                sources[attr] = fsrc
            records.append(Record(
                id=f"{doc.id}:p{page.number}:gad{n}", kind="structure", doc_id=doc.id, doc_name=doc.name, doc_kind=doc.kind,
                attrs=attrs, sources=sources, scope="proposed", group=caption,
            ))
    for i, r in enumerate(records, start=1):
        r.ltable = -i  # each box and title block stands alone: no row order or repeated row within a sheet to check
    return records
