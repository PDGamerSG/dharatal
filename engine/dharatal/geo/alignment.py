"""The project centre line as geometry: chainage of a point, crossings with other lines."""

from __future__ import annotations

import io
import json
import math
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field

EARTH_R = 6371008.8
CELL = 400.0  # metres, grid cell for the crossing search


def stitch(lines: list[list[tuple[float, float]]], gap_deg: float = 0.0005) -> list[tuple[float, float]]:
    """Join line pieces end to end into the longest single chain."""
    pieces = [list(l) for l in lines if len(l) >= 2]
    if not pieces:
        return []
    chain = pieces.pop(max(range(len(pieces)), key=lambda i: len(pieces[i])))

    def d(a: tuple[float, float], b: tuple[float, float]) -> float:
        return math.hypot(a[0] - b[0], a[1] - b[1])

    while pieces:
        best = None
        for i, p in enumerate(pieces):
            for where, dist, rev in (
                ("tail", d(chain[-1], p[0]), False),
                ("tail", d(chain[-1], p[-1]), True),
                ("head", d(chain[0], p[-1]), False),
                ("head", d(chain[0], p[0]), True),
            ):
                if best is None or dist < best[0]:
                    best = (dist, i, where, rev)
        dist, i, where, rev = best
        if dist > gap_deg:
            break
        piece = pieces.pop(i)
        if rev:
            piece.reverse()
        chain = chain + piece[1:] if where == "tail" else piece[:-1] + chain
    return chain


@dataclass
class Alignment:
    points: list[tuple[float, float]]            # (lon, lat)
    start_chainage: float = 0.0
    name: str = "alignment"
    xy: list[tuple[float, float]] = field(default_factory=list, repr=False)
    cum: list[float] = field(default_factory=list, repr=False)
    _grid: dict[tuple[int, int], list[int]] = field(default_factory=dict, repr=False)

    def __post_init__(self) -> None:
        self.lat0 = sum(p[1] for p in self.points) / len(self.points)
        self.lon0 = sum(p[0] for p in self.points) / len(self.points)
        self.xy = [self.project(lon, lat) for lon, lat in self.points]
        self.cum = [0.0]
        for a, b in zip(self.xy, self.xy[1:]):
            self.cum.append(self.cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        grid: dict[tuple[int, int], list[int]] = defaultdict(list)
        for i, (a, b) in enumerate(zip(self.xy, self.xy[1:])):
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for gx in range(int(x0 // CELL) - 1, int(x1 // CELL) + 2):
                for gy in range(int(y0 // CELL) - 1, int(y1 // CELL) + 2):
                    grid[(gx, gy)].append(i)
        self._grid = dict(grid)

    def project(self, lon: float, lat: float) -> tuple[float, float]:
        x = math.radians(lon - self.lon0) * math.cos(math.radians(self.lat0)) * EARTH_R
        y = math.radians(lat - self.lat0) * EARTH_R
        return (x, y)

    def unproject(self, x: float, y: float) -> tuple[float, float]:
        lat = self.lat0 + math.degrees(y / EARTH_R)
        lon = self.lon0 + math.degrees(x / (EARTH_R * math.cos(math.radians(self.lat0))))
        return (lon, lat)

    @property
    def length_m(self) -> float:
        return self.cum[-1]

    @property
    def end_chainage(self) -> float:
        return self.start_chainage + self.length_m

    def point_at(self, chainage: float) -> tuple[float, float]:
        s = min(max(chainage - self.start_chainage, 0.0), self.length_m)
        lo, hi = 0, len(self.cum) - 1
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if self.cum[mid] <= s:
                lo = mid
            else:
                hi = mid
        seg = self.cum[hi] - self.cum[lo]
        t = 0.0 if seg == 0 else (s - self.cum[lo]) / seg
        a, b = self.xy[lo], self.xy[hi]
        return self.unproject(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)

    def _candidates(self, x: float, y: float, reach: int = 1) -> set[int]:
        gx, gy = int(x // CELL), int(y // CELL)
        out: set[int] = set()
        for dx in range(-reach, reach + 1):
            for dy in range(-reach, reach + 1):
                out.update(self._grid.get((gx + dx, gy + dy), ()))
        return out

    def locate(self, lon: float, lat: float, reach: int = 2) -> tuple[float, float] | None:
        """(chainage, offset in metres) of the nearest point of the centre line, if within reach."""
        x, y = self.project(lon, lat)
        best: tuple[float, float] | None = None
        for i in self._candidates(x, y, reach):
            a, b = self.xy[i], self.xy[i + 1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            seg2 = dx * dx + dy * dy
            t = 0.0 if seg2 == 0 else max(0.0, min(1.0, ((x - a[0]) * dx + (y - a[1]) * dy) / seg2))
            px, py = a[0] + dx * t, a[1] + dy * t
            off = math.hypot(x - px, y - py)
            if best is None or off < best[1]:
                best = (self.start_chainage + self.cum[i] + math.sqrt(seg2) * t, off)
        return best

    def crossings(self, line: list[tuple[float, float]]) -> list[dict[str, float]]:
        """Where another line crosses the centre line: chainage, position and crossing angle."""
        pts = [self.project(lon, lat) for lon, lat in line]
        out: list[dict[str, float]] = []
        for p, q in zip(pts, pts[1:]):
            cells: set[int] = set()
            steps = max(1, int(math.hypot(q[0] - p[0], q[1] - p[1]) // CELL) + 1)
            for s in range(steps + 1):
                t = s / steps
                cells |= self._candidates(p[0] + (q[0] - p[0]) * t, p[1] + (q[1] - p[1]) * t, 1)
            for i in cells:
                a, b = self.xy[i], self.xy[i + 1]
                r = (b[0] - a[0], b[1] - a[1])
                s_ = (q[0] - p[0], q[1] - p[1])
                denom = r[0] * s_[1] - r[1] * s_[0]
                if abs(denom) < 1e-9:
                    continue
                t = ((p[0] - a[0]) * s_[1] - (p[1] - a[1]) * s_[0]) / denom
                u = ((p[0] - a[0]) * r[1] - (p[1] - a[1]) * r[0]) / denom
                if 0.0 <= t <= 1.0 and 0.0 <= u <= 1.0:
                    x, y = a[0] + r[0] * t, a[1] + r[1] * t
                    lon, lat = self.unproject(x, y)
                    cosang = abs(r[0] * s_[0] + r[1] * s_[1]) / (math.hypot(*r) * math.hypot(*s_) or 1.0)
                    out.append(
                        {
                            "chainage": self.start_chainage + self.cum[i] + math.hypot(*r) * t,
                            "lon": lon,
                            "lat": lat,
                            "angle": math.degrees(math.acos(min(1.0, cosang))),
                        }
                    )
        out.sort(key=lambda c: c["chainage"])
        return out

    def simplified(self, step_m: float = 400.0) -> list[tuple[float, float]]:
        out = [self.points[0]]
        last = 0.0
        for p, c in zip(self.points, self.cum):
            if c - last >= step_m:
                out.append(p)
                last = c
        if out[-1] != self.points[-1]:
            out.append(self.points[-1])
        return out

    def to_dict(self, step_m: float = 60.0) -> dict:
        return {
            "name": self.name,
            "start_chainage": self.start_chainage,
            "length_m": round(self.length_m, 1),
            "points": [[round(lon, 6), round(lat, 6)] for lon, lat in self.simplified(step_m)],
        }


_COORDS = re.compile(r"<coordinates>([\s\S]*?)</coordinates>", re.I)
_LINE = re.compile(r"<LineString[\s\S]*?</LineString>", re.I)


def _lines_from_kml(text: str) -> list[list[tuple[float, float]]]:
    lines = []
    for block in _LINE.findall(text):
        m = _COORDS.search(block)
        if not m:
            continue
        pts = []
        for token in m.group(1).split():
            parts = token.split(",")
            if len(parts) >= 2:
                try:
                    pts.append((float(parts[0]), float(parts[1])))
                except ValueError:
                    continue
        if len(pts) >= 2:
            lines.append(pts)
    return lines


def _kml_texts(path: str) -> list[str]:
    lower = path.lower()
    if lower.endswith(".kmz"):
        out = []
        with zipfile.ZipFile(path) as zf:
            for member in zf.namelist():
                if member.lower().endswith(".kml"):
                    with zf.open(member) as fh:
                        out.append(io.TextIOWrapper(fh, encoding="utf-8", errors="replace").read())
        return out
    if lower.endswith(".kml"):
        with open(path, encoding="utf-8", errors="replace") as fh:
            return [fh.read()]
    return []


def read_alignment(path: str, start_chainage: float = 0.0, name: str | None = None) -> Alignment | None:
    """Read the centre line from a KML, KMZ or GeoJSON file."""
    lower = path.lower()
    lines: list[list[tuple[float, float]]] = []
    for text in _kml_texts(path):
        lines += _lines_from_kml(text)
    if lower.endswith((".geojson", ".json")):
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        feats = data.get("features", [data])
        for f in feats:
            geom = f.get("geometry", f)
            if geom.get("type") == "LineString":
                lines.append([(c[0], c[1]) for c in geom["coordinates"]])
            elif geom.get("type") == "MultiLineString":
                lines += [[(c[0], c[1]) for c in part] for part in geom["coordinates"]]
    chain = stitch(lines)
    if len(chain) < 2:
        return None
    return Alignment(points=chain, start_chainage=start_chainage, name=name or path.rsplit("/", 1)[-1])


_PLACEMARK = re.compile(r"<Placemark[\s\S]*?</Placemark>", re.I)
_NAME = re.compile(r"<name>\s*(?:<!\[CDATA\[)?\s*([^<\]]*?)\s*(?:\]\]>)?\s*</name>", re.I)
_POINT = re.compile(r"<Point[\s\S]*?<coordinates>\s*([-\d.]+)\s*,\s*([-\d.]+)", re.I)
_LABEL = re.compile(r"^(?:km\.?\s*)?(\d{1,4})\s*\+\s*(\d{3}(?:\.\d+)?)$", re.I)


def read_chainage_labels(path: str) -> list[tuple[float, float, float]]:
    """Points of a KML or KMZ file that are named with a chainage: (chainage in m, lon, lat)."""
    out: list[tuple[float, float, float]] = []
    for text in _kml_texts(path):
        for block in _PLACEMARK.findall(text):
            name, point = _NAME.search(block), _POINT.search(block)
            if not name or not point:
                continue
            label = _LABEL.match(name.group(1).strip())
            if not label:
                continue
            out.append((int(label.group(1)) * 1000.0 + float(label.group(2)), float(point.group(1)), float(point.group(2))))
    return out


def calibrate(alignment: Alignment, labels: list[tuple[float, float, float]]) -> dict | None:
    """Start chainage and direction of the centre line, from the chainage labels drawn along it.

    Returns None when fewer than five labels lie on the line.
    """
    step = max(1, len(labels) // 400)
    seen: list[tuple[float, float]] = []   # (distance along the line, labelled chainage)
    for chainage, lon, lat in labels[::step]:
        hit = alignment.locate(lon, lat, reach=1)
        if hit is not None and hit[1] <= 40.0:
            seen.append((hit[0] - alignment.start_chainage, chainage))
    if len(seen) < 5:
        return None
    seen.sort()
    rising = sum(1 for a, b in zip(seen, seen[1:]) if b[1] >= a[1])
    reverse = rising < (len(seen) - 1) / 2
    if reverse:
        total = alignment.length_m
        seen = sorted((total - along, chainage) for along, chainage in seen)
    starts = sorted(chainage - along for along, chainage in seen)
    start = starts[len(starts) // 2]
    residuals = sorted(abs((chainage - along) - start) for along, chainage in seen)
    return {
        "start_chainage": round(start, 1),
        "reverse": reverse,
        "labels": len(labels),
        "labels_on_line": len(seen),
        "first_label": min(c for c, _, _ in labels),
        "last_label": max(c for c, _, _ in labels),
        "residual_m": round(residuals[int(len(residuals) * 0.9)], 1),
    }


def write_kml(path: str, points: list[tuple[float, float]], name: str) -> None:
    coords = " ".join(f"{lon:.6f},{lat:.6f},0" for lon, lat in points)
    kml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>'
        f"<name>{name}</name><Placemark><name>{name}</name>"
        f"<LineString><coordinates>{coords}</coordinates></LineString></Placemark></Document></kml>\n"
    )
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(kml)
