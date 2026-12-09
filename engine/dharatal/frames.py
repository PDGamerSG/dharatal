"""Existing chainage and design chainage.

An upgradation DPR measures the road twice. Schedule A lists what is on the
ground by the existing chainage (the kilometre stones). Schedule B, the
drawings and the estimate use the design chainage of the new centre line,
which is shorter or longer wherever the road is realigned. A structure at
existing km 23+000 can be at design km 21+400.

This module decides which chainage each record uses, and builds the
conversion between the two from every row of the DPR that prints both.
"""

from __future__ import annotations

from bisect import bisect_right
from dataclasses import dataclass, field
from statistics import median
from typing import Any

from .models import Record

PAIRED = (("existing_chainage", "chainage"), ("existing_ch_from", "ch_from"), ("existing_ch_to", "ch_to"))
PAIRED_E = (("chainage", "design_chainage"), ("ch_from", "design_ch_from"), ("ch_to", "design_ch_to"))


@dataclass
class ChainageMap:
    """Conversion between existing and design chainage, from rows that print both."""

    pairs: list[tuple[float, float]] = field(default_factory=list)   # (existing, design), ascending
    identical: bool = True
    spread_m: float = 0.0            # how far a converted chainage may be off
    extents: dict[str, tuple[float, float] | None] = field(default_factory=dict)
    sources: int = 0                 # rows of the DPR that gave a pair

    def _convert(self, value: float, src: int) -> float | None:
        if self.identical:
            return value
        if not self.pairs:
            return None
        dst = 1 - src
        pairs = sorted(self.pairs, key=lambda p: p[src])
        keys = [p[src] for p in pairs]
        i = bisect_right(keys, value)
        if i == 0:
            return value + (pairs[0][dst] - pairs[0][src])
        if i == len(pairs):
            return value + (pairs[-1][dst] - pairs[-1][src])
        a, b = pairs[i - 1], pairs[i]
        if b[src] == a[src]:
            return a[dst]
        t = (value - a[src]) / (b[src] - a[src])
        return a[dst] + t * (b[dst] - a[dst])

    def to_design(self, existing: float) -> float | None:
        return self._convert(existing, 0)

    def to_existing(self, design: float) -> float | None:
        return self._convert(design, 1)

    def position(self, rec: Record, frame: str, attr: str = "chainage") -> tuple[float | None, bool]:
        """Chainage of a record in ``frame``, and whether it was read as printed (not converted)."""
        value = rec.get(attr)
        own = rec.get("frame") or "design"
        if value is None:
            return None, True
        if own == frame or self.identical:
            return value, True
        printed = rec.get(("existing_" if frame == "existing" else "design_") + attr)
        if printed is not None:
            return printed, True
        converted = self.to_design(value) if frame == "design" else self.to_existing(value)
        return converted, False

    def to_dict(self) -> dict[str, Any]:
        return {
            "identical": self.identical,
            "pairs": len(self.pairs),
            "rows_with_both": self.sources,
            "spread_m": round(self.spread_m, 1),
            "extents": {k: list(v) if v else None for k, v in self.extents.items()},
        }


def _extent(records: list[Record], frame: str) -> tuple[float, float] | None:
    """Start and end of the project in one chainage, from the tables that divide the whole road."""
    best: tuple[float, float] | None = None
    for groups, kinds in (
        (("tcs", "lane_configuration"), ("schedule_b", "schedule_a")),
        (("tcs", "lane_configuration"), None),
    ):
        tables: dict[tuple[str, int | None], list[Record]] = {}
        for r in records:
            if r.kind != "segment" or r.is_total or r.group not in groups or r.get("frame") != frame:
                continue
            if kinds is not None and r.doc_kind not in kinds:
                continue
            if r.get("ch_from") is None or r.get("ch_to") is None or r.get("ch_to") <= r.get("ch_from"):
                continue
            tables.setdefault((r.doc_id, r.ltable), []).append(r)
        for rows in tables.values():
            lo, hi = min(r.get("ch_from") for r in rows), max(r.get("ch_to") for r in rows)
            covered = sum(r.get("ch_to") - r.get("ch_from") for r in rows)
            if covered < 0.8 * (hi - lo) or hi - lo < 500:
                continue  # a list of places, not a table that covers the road
            if best is None or (hi - lo) > (best[1] - best[0]):
                best = (lo, hi)
        if best is not None:
            return best
    return best


def resolve_frames(records: list[Record]) -> ChainageMap:
    """Give every record a frame, then work out how the two chainages relate."""
    for r in records:
        if r.kind == "param" or "frame" in r.attrs:
            continue
        if not any(k in r.attrs for k in ("chainage", "ch_from", "ch_to")):
            continue
        # Schedule A describes the site as it is; Schedule B specifies the work, by design chainage.
        existing = r.doc_kind == "schedule_a" or (r.scope == "existing" and r.doc_kind != "schedule_b")
        r.attrs["frame"] = "existing" if existing else "design"

    pairs: list[tuple[float, float]] = []
    for r in records:
        own = r.get("frame")
        for a, b in PAIRED if own != "existing" else PAIRED_E:
            e, d = r.get(a), r.get(b)
            if e is not None and d is not None:
                pairs.append((float(e), float(d)))
    sources = len(pairs)
    extents = {"existing": _extent(records, "existing"), "design": _extent(records, "design")}
    cmap = ChainageMap(extents=extents, sources=sources)

    if pairs:
        mid = median(e - d for e, d in pairs)
        pairs = [(e, d) for e, d in pairs if abs((e - d) - mid) <= 5000.0]
    ex, de = extents["existing"], extents["design"]
    if ex and de:
        pairs += [(ex[0], de[0]), (ex[1], de[1])]
    if not pairs:
        return cmap  # nothing in the DPR says that the two chainages differ

    offsets = [e - d for e, d in pairs]
    if max(abs(o) for o in offsets) <= 50.0 or abs(median(offsets)) <= 25.0:
        return cmap

    cmap.identical = False
    clean: list[tuple[float, float]] = []
    for e, d in sorted(set((round(e, 1), round(d, 1)) for e, d in pairs)):
        if clean and (e - clean[-1][0] < 1.0 or d <= clean[-1][1]):
            continue  # keep the conversion increasing
        clean.append((e, d))
    cmap.pairs = clean
    steps = [abs((b[0] - b[1]) - (a[0] - a[1])) for a, b in zip(clean, clean[1:])]
    cmap.spread_m = min(400.0, max(25.0, max(steps, default=0.0) / 2.0))
    return cmap
