"""Chainage intervals inside mapped areas and nearest approaches in the alignment's metric plane."""

from __future__ import annotations

from dataclasses import dataclass

from shapely import STRtree, LineString, Point, get_parts
from shapely.ops import nearest_points

from .alignment import Alignment
from .ground import GroundPolygon


@dataclass(frozen=True)
class Span:
    start: float
    end: float
    distance_m: float = 0.0

    @property
    def length_m(self) -> float:
        return self.end - self.start

    def corridor_area_ha(self, row_m: float = 60.0) -> float:
        """Screening estimate assuming the full ROW across the length inside."""
        return self.length_m * row_m / 10_000


def merge_spans(spans: list[Span]) -> list[Span]:
    """Union of chainage intervals, including overlapping forest designations."""
    merged: list[Span] = []
    for s in sorted(spans, key=lambda s: s.start):
        if merged and s.start <= merged[-1].end + 1e-6:
            merged[-1] = Span(merged[-1].start, max(merged[-1].end, s.end))
        else:
            merged.append(s)
    return merged


class AreaIndex:
    def __init__(self, alignment: Alignment):
        self.alignment = alignment
        self.line = LineString(alignment.xy)
        self.segments = STRtree([LineString([a, b]) for a, b in zip(alignment.xy, alignment.xy[1:])])

    def spans(self, feature: GroundPolygon, proximity_m: float | None = None) -> list[Span]:
        """Separate visits to a polygon, or a zero-length span at closest approach."""
        area = feature.shape(self.alignment)
        boundary = area.boundary
        spans = []
        # Clip individual segments so a self-crossing or retraced road keeps its chainages.
        for i in self.segments.query(area, predicate="intersects"):
            segment = self.segments.geometries[i]
            base = self.alignment.start_chainage + self.alignment.cum[i]
            inside = segment.intersection(area).difference(boundary)
            for part in get_parts(inside):
                if part.length > 1e-6:
                    start = base + segment.project(Point(part.coords[0]))
                    spans.append(Span(start, start + part.length))
        if spans or proximity_m is None:
            return merge_spans(spans)
        on_road, on_area = nearest_points(self.line, area)
        distance = on_road.distance(on_area)
        if distance > proximity_m + 1e-6:
            return []
        chainage = self.alignment.start_chainage + self.line.project(on_road)
        return [Span(chainage, chainage, distance)]
