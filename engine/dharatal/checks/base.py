"""Shared state and helpers for the checks."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from ..chainage import format_chainage
from ..frames import ChainageMap
from ..models import (
    CheckRun,
    Document,
    Evidence,
    Observation,
    Record,
    Requirement,
    fingerprint,
)

DEFAULT_TOLERANCES = {
    "length_m": 1.0,            # segment arithmetic and continuity
    "link_m": 60.0,             # same structure in two documents
    "link_window_m": 300.0,     # beyond link_m but inside this: reported as a chainage shift
    "chainage_note_m": 5.0,     # matched, but chainage differs by more than this
    "amount_abs": 1.0,
    "amount_rel": 0.001,
    "span_rel": 0.02,
    "ground_river_m": 150.0,    # a bridge must be this close to a river crossing
    "ground_stream_m": 100.0,
    "forest_area_rel": 0.25,    # advisory difference from estimated corridor area
    "ground_rail_m": 200.0,
    "ground_road_m": 150.0,
    "length_rel": 0.005,        # alignment length against stated length
}


@dataclass
class ReviewContext:
    docs: list[Document]
    records: list[Record]
    particulars: dict[str, Any] = field(default_factory=dict)
    tolerances: dict[str, float] = field(default_factory=lambda: dict(DEFAULT_TOLERANCES))
    alignment: Any = None
    ground: Any = None
    rule_pack: dict[str, Any] | None = None
    completeness: dict[str, Any] = field(default_factory=dict)
    observations: list[Observation] = field(default_factory=list)
    runs: list[CheckRun] = field(default_factory=list)
    crossings: list[dict[str, Any]] = field(default_factory=list)
    clearances: list[dict[str, Any]] = field(default_factory=list)
    entities: list[dict[str, Any]] = field(default_factory=list)
    chainages: ChainageMap = field(default_factory=ChainageMap)

    def pos(self, rec: Record, frame: str = "design", attr: str = "chainage") -> float | None:
        """Chainage of a record in the existing or the design chainage of the project."""
        return self.chainages.position(rec, frame, attr)[0]

    def limits(self, frame: str = "design") -> tuple[float | None, float | None]:
        if frame == "design":
            return self.particulars.get("start_chainage_m"), self.particulars.get("end_chainage_m")
        extent = self.chainages.extents.get("existing")
        if extent is None and self.chainages.identical:
            return self.limits("design")
        return extent if extent else (None, None)

    def of_kind(self, kind: str, totals: bool = False) -> list[Record]:
        return [r for r in self.records if r.kind == kind and (totals or not r.is_total)]

    def doc(self, doc_id: str) -> Document:
        return next(d for d in self.docs if d.id == doc_id)

    def start(self, check_id: str, title: str, category: str) -> CheckRun:
        run = CheckRun(check_id=check_id, title=title, category=category)
        self.runs.append(run)
        return run

    def flag(
        self,
        run: CheckRun,
        *,
        key: Iterable[object],
        severity: str,
        title: str,
        detail: str,
        evidence: list[Evidence],
        requirement: Requirement,
        action: str,
        subject: str = "",
        chainage: float | None = None,
        confidence: float = 1.0,
        impact: dict[str, Any] | None = None,
    ) -> Observation:
        obs = Observation(
            id=fingerprint(run.check_id, *key),
            check_id=run.check_id,
            category=run.category,
            severity=severity,
            title=title,
            detail=detail,
            evidence=evidence,
            requirement=requirement,
            action=action,
            subject=subject,
            chainage=chainage,
            confidence=confidence,
            impact=impact,
        )
        same = next((o for o in self.observations if o.id == obs.id), None)
        if same is not None:
            # The same finding reached from another document: keep one
            # observation and add the further evidence to it.
            have = {(e.doc_id, e.page, e.sheet, e.row, e.cell, e.label) for e in same.evidence}
            for e in evidence:
                if (e.doc_id, e.page, e.sheet, e.row, e.cell, e.label) not in have and len(same.evidence) < 8:
                    same.evidence.append(e)
            return same
        self.observations.append(obs)
        run.flagged += 1
        return obs


def ev(label: str, rec: Record, attr: str | None = None, value: Any = None) -> Evidence:
    """Evidence for one attribute of a record, with the printed text as its value."""
    source = rec.src(attr)
    shown = value if value is not None else (source.snippet if attr else source.snippet)
    return Evidence.from_source(label, shown, source)


def km(metres: float | None) -> str:
    return format_chainage(metres)


def indian(whole: int) -> str:
    """Group digits the Indian way: ``52,09,04,285``."""
    sign, digits = ("-" if whole < 0 else ""), str(abs(whole))
    if len(digits) <= 3:
        return sign + digits
    head, tail = digits[:-3], digits[-3:]
    groups = []
    while len(head) > 2:
        groups.insert(0, head[-2:])
        head = head[:-2]
    if head:
        groups.insert(0, head)
    return sign + ",".join(groups) + "," + tail


def fmt(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "-"
    if abs(value - round(value)) < 10 ** (-digits) / 2:
        return indian(int(round(value)))
    whole, frac = f"{abs(value):.{digits}f}".split(".")
    return ("-" if value < 0 else "") + indian(int(whole)) + "." + frac


def plural(n: int, word: str, many: str | None = None) -> str:
    """``1 row``, ``2 rows``; ``many`` for irregular plurals."""
    return f"{n} {word if n == 1 else (many or word + 's')}"


def consistency(text: str) -> Requirement:
    return Requirement(ref="Internal consistency of the DPR", text=text, basis="consistency")


def arithmetic(text: str) -> Requirement:
    return Requirement(ref="Arithmetic accuracy of schedules and estimates", text=text, basis="arithmetic")
