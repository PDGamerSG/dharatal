"""Reads the files of a DPR submission."""

from __future__ import annotations

import hashlib
import os

from ..models import Document
from .classify import classify
from .pdf import read_pdf, read_pdf_text_only
from .pptx import read_pptx
from .xlsx import read_xlsx

SUPPORTED = (".pdf", ".xlsx", ".xlsm", ".pptx", ".kml", ".kmz", ".geojson")
SIDECARS = ("project.json", "ground_layer.json", "truth.json")
LARGE_PDF_BYTES = int(os.environ.get("DHARATAL_LARGE_PDF_MB", "60")) * (1 << 20)


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def list_files(folder: str) -> list[str]:
    out = []
    for root, _, files in os.walk(folder):
        for name in sorted(files):
            if name.startswith((".", "~$")) or name in SIDECARS:
                continue
            if name.lower().endswith(SUPPORTED):
                out.append(os.path.join(root, name))
    return sorted(out)


def read_document(path: str, doc_id: str) -> Document:
    name = os.path.basename(path)
    lower = name.lower()
    try:
        if lower.endswith(".pdf") and os.path.getsize(path) > LARGE_PDF_BYTES:
            # A drawing volume: hundreds of megabytes of line work. Its text is read, its tables are not.
            doc = read_pdf_text_only(path, doc_id, name)
            doc.meta["tables_not_read"] = f"file larger than {LARGE_PDF_BYTES // (1 << 20)} MB, read as text only"
        elif lower.endswith(".pdf"):
            doc = read_pdf(path, doc_id, name)
        elif lower.endswith((".xlsx", ".xlsm")):
            doc = read_xlsx(path, doc_id, name)
        elif lower.endswith(".pptx"):
            doc = read_pptx(path, doc_id, name)
        else:
            doc = Document(id=doc_id, name=name, path=path, format=lower.rsplit(".", 1)[-1])
    except Exception as exc:  # one unreadable file must not stop the review
        doc = Document(id=doc_id, name=name, path=path, format=lower.rsplit(".", 1)[-1])
        if lower.endswith(".pdf"):
            try:
                doc = read_pdf_text_only(path, doc_id, name)
                doc.meta["tables_not_read"] = f"{type(exc).__name__}: {str(exc)[:120]}"
            except Exception:
                doc = Document(id=doc_id, name=name, path=path, format="pdf")
        if not doc.pages:
            doc.meta["read_error"] = f"{type(exc).__name__}: {str(exc)[:200]}"
    doc.sha256 = _sha256(path)
    doc.kind = classify(doc)
    return doc
