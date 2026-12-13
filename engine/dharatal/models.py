"""Data model shared by ingestion, extraction, checks and the API."""

from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from typing import Any

SEVERITIES = ["critical", "major", "minor", "advisory"]

REVIEW_NOTE = "Machine-generated finding. For review by the officer."


@dataclass
class Source:
    """Where a value was read from."""

    doc_id: str
    doc_name: str
    doc_kind: str = "unknown"
    page: int | None = None          # 1-based PDF page
    sheet: str | None = None         # worksheet name
    cell: str | None = None          # worksheet cell, e.g. "D14"
    table: int | None = None         # table index within the document
    row: int | None = None           # data-row index within the table (1-based)
    column: str | None = None        # header text of the column
    bbox: tuple[float, float, float, float] | None = None  # x0, top, x1, bottom (PDF points)
    caption: str | None = None       # table caption or section heading
    snippet: str | None = None       # the text as printed

    def locator(self) -> str:
        parts = [self.doc_name]
        if self.page is not None:
            parts.append(f"p.{self.page}")
        if self.sheet:
            parts.append(f"sheet '{self.sheet}'")
        if self.cell:
            parts.append(f"cell {self.cell}")
        if self.caption:
            parts.append(self.caption)
        if self.row is not None:
            parts.append(f"row {self.row}")
        return ", ".join(parts)


@dataclass
class Table:
    doc_id: str
    index: int
    header: list[str]
    rows: list[list[str]]
    page: int | None = None
    sheet: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    row_bboxes: list[tuple[float, float, float, float] | None] = field(default_factory=list)
    cell_refs: list[list[str | None]] = field(default_factory=list)  # worksheet cell addresses
    caption: str | None = None
    section: str | None = None
    continued: bool = False
    spans: list[list[int]] = field(default_factory=list)  # printed columns behind each column kept
    raw_cols: int = 0                # number of printed columns, before merged cells were resolved
    title: str | None = None         # heading cell printed across the whole table
    hidden: bool = False             # the worksheet is hidden in the workbook


@dataclass
class Page:
    number: int
    text: str
    width: float = 0.0
    height: float = 0.0
    n_words: int = 0
    n_tables: int = 0
    n_images: int = 0
    words: list[tuple[str, float, float, float, float]] = field(default_factory=list)

    @property
    def machine_readable(self) -> bool:
        return self.n_words >= 5


@dataclass
class Document:
    id: str
    name: str
    path: str
    format: str                      # pdf | xlsx | kml | kmz | other
    kind: str = "unknown"            # schedule_a, main_report, cost_estimate ...
    sha256: str = ""
    pages: list[Page] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    sheets: list[str] = field(default_factory=list)
    hidden_sheets: list[str] = field(default_factory=list)
    error_cells: list[dict[str, Any]] = field(default_factory=list)
    formulas: dict[str, dict[str, str]] = field(default_factory=dict)   # sheet -> cell -> formula
    values: dict[str, dict[str, float]] = field(default_factory=dict)   # sheet -> cell -> number
    labels: dict[str, dict[str, str]] = field(default_factory=dict)     # sheet -> cell -> text
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Record:
    """One extracted item: a structure, a road segment, a BOQ line, a parameter..."""

    id: str
    kind: str                        # structure | segment | row | tcs_width | deviation | junction | facility | boq | curve | gradient | layer | count | abstract | param
    doc_id: str
    doc_name: str
    doc_kind: str
    attrs: dict[str, Any] = field(default_factory=dict)
    sources: dict[str, Source] = field(default_factory=dict)
    table: int | None = None
    ltable: int | None = None        # first table of a chain continued over pages
    row: int | None = None
    scope: str | None = None         # existing | proposed
    group: str | None = None         # table caption / register name
    is_total: bool = False

    def get(self, attr: str, default: Any = None) -> Any:
        return self.attrs.get(attr, default)

    def src(self, attr: str | None = None) -> Source:
        if attr and attr in self.sources:
            return self.sources[attr]
        if "_row" in self.sources:
            return self.sources["_row"]
        return next(iter(self.sources.values()))


@dataclass
class Evidence:
    """One piece of evidence under an observation."""

    label: str                       # what this evidence shows, e.g. "Schedule B list"
    value: str                       # the value as extracted
    doc_id: str | None = None
    doc_name: str | None = None
    doc_kind: str | None = None
    page: int | None = None
    sheet: str | None = None
    cell: str | None = None
    table: int | None = None
    row: int | None = None
    bbox: tuple[float, float, float, float] | None = None
    caption: str | None = None
    snippet: str | None = None
    kind: str = "document"           # document | ground
    lat: float | None = None
    lon: float | None = None
    url: str | None = None

    @classmethod
    def from_source(cls, label: str, value: Any, source: Source) -> "Evidence":
        return cls(
            label=label,
            value=str(value),
            doc_id=source.doc_id,
            doc_name=source.doc_name,
            doc_kind=source.doc_kind,
            page=source.page,
            sheet=source.sheet,
            cell=source.cell,
            table=source.table,
            row=source.row,
            bbox=source.bbox,
            caption=source.caption,
            snippet=source.snippet,
        )


@dataclass
class Requirement:
    """The requirement an observation relies upon."""

    ref: str                         # e.g. "IRC:SP:84-2019, Table 2.6"
    text: str
    basis: str = "consistency"       # consistency | arithmetic | code | completeness | ground
    status: str = "n/a"              # for code clauses: cross_checked | to_verify
    rule_id: str | None = None


@dataclass
class Observation:
    id: str
    check_id: str
    category: str                    # arithmetic | cross_document | code | completeness | ground
    severity: str
    title: str
    detail: str
    evidence: list[Evidence]
    requirement: Requirement
    action: str
    subject: str = ""
    chainage: float | None = None
    confidence: float = 1.0
    status: str = "pending_review"   # pending_review | accepted | rejected | referred
    note: str = REVIEW_NOTE
    wording: str | None = None       # optional language-model rewording, numbers verified
    cost: dict[str, Any] | None = None  # cost of an omitted structure at the DPR's own rates, when one applies
    impact: dict[str, Any] | None = None  # rupees by which an arithmetic error over- (+) or understates (-) the estimate

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CheckRun:
    """How many items a check examined, so that passes are visible too."""

    check_id: str
    title: str
    category: str
    examined: int = 0
    flagged: int = 0
    skipped_reason: str | None = None


def fingerprint(*parts: object) -> str:
    """Stable id for an observation, so that reviews survive a re-run."""
    raw = "|".join(str(p) for p in parts)
    return hashlib.sha1(raw.encode("utf-8")).hexdigest()[:12]
