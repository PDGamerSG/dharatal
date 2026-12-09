"""Reads the files of a DPR submission."""

from __future__ import annotations

import hashlib
import os

from ..models import Document
from .classify import classify
from .pdf import read_pdf
from .xlsx import read_xlsx

SUPPORTED = (".pdf", ".xlsx", ".xlsm", ".kml", ".kmz", ".geojson")
SIDECARS = ("project.json", "ground_layer.json", "truth.json")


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
        if lower.endswith(".pdf"):
            doc = read_pdf(path, doc_id, name)
        elif lower.endswith((".xlsx", ".xlsm")):
            doc = read_xlsx(path, doc_id, name)
        else:
            doc = Document(id=doc_id, name=name, path=path, format=lower.rsplit(".", 1)[-1])
    except Exception as exc:  # one unreadable file must not stop the review
        doc = Document(id=doc_id, name=name, path=path, format=lower.rsplit(".", 1)[-1])
        doc.meta["read_error"] = f"{type(exc).__name__}: {exc}"
    doc.sha256 = _sha256(path)
    doc.kind = classify(doc)
    return doc
