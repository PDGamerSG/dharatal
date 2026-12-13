"""Ground features near the alignment (points, lines and polygons).

The layer is plain data. It can come from OpenStreetMap through an Overpass
server, from a file that was saved earlier, or from the Authority's own GIS
layers exported in the same shape. The checks never call the network.
"""

from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any

from shapely import LineString, MultiLineString, Polygon, build_area, get_parts
from shapely.ops import polygonize

from .alignment import Alignment

ATTRIBUTION = "Map data © OpenStreetMap contributors, available under the Open Database Licence (ODbL)."
ROAD_CLASSES = ("motorway", "trunk", "primary", "secondary", "tertiary")


@dataclass
class GroundFeature:
    id: str
    kind: str                         # waterway | railway | road | place | amenity | forest | protected_area | water_body
    subtype: str = ""
    name: str = ""
    ref: str = ""
    coords: list[tuple[float, float]] = field(default_factory=list)  # (lon, lat)
    url: str = ""


@dataclass
class GroundPolygon(GroundFeature):
    """One exterior ring and optional exclusions, all in (lon, lat) order."""

    holes: list[list[tuple[float, float]]] = field(default_factory=list)

    def shape(self, alignment: Alignment | None = None) -> Polygon:
        if alignment is None:
            return Polygon(self.coords, self.holes)
        return Polygon(
            [alignment.project(*p) for p in self.coords],
            [[alignment.project(*p) for p in ring] for ring in self.holes],
        )

    def for_map(self) -> dict[str, Any]:
        shape = self.shape().simplify(0.00002)

        def rounded(ring):
            return [[round(x, 6), round(y, 6)] for x, y in ring.coords]

        return {"id": self.id, "kind": self.kind, "subtype": self.subtype, "name": self.name or self.ref,
                "coords": rounded(shape.exterior), "holes": [rounded(r) for r in shape.interiors]}


@dataclass
class GroundLayer:
    features: list[GroundFeature]
    source: str = "OpenStreetMap"
    fetched_at: str = ""
    attribution: str = ATTRIBUTION
    polygons: list[GroundPolygon] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "source": self.source,
            "fetched_at": self.fetched_at,
            "attribution": self.attribution,
            "features": [asdict(f) for f in self.features],
            "polygons": [asdict(f) for f in self.polygons],
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "GroundLayer":
        def fields(f):
            return dict(
                id=f["id"], kind=f["kind"], subtype=f.get("subtype", ""),
                name=f.get("name", ""), ref=f.get("ref", ""), url=f.get("url", ""),
                coords=[(c[0], c[1]) for c in f.get("coords", [])],
            )

        polygons = []
        for f in data.get("polygons", []):
            holes = [[(c[0], c[1]) for c in ring] for ring in f.get("holes", [])]
            poly = GroundPolygon(**fields(f), holes=holes)
            if len(poly.coords) >= 3 and all(len(r) >= 3 for r in holes) and poly.shape().is_valid:
                polygons.append(poly)
        return cls(
            features=[GroundFeature(**fields(f)) for f in data.get("features", [])],
            polygons=polygons,
            source=data.get("source", "file"),
            fetched_at=data.get("fetched_at", ""),
            attribution=data.get("attribution", ATTRIBUTION),
        )

    @classmethod
    def load(cls, path: str) -> "GroundLayer":
        with open(path, encoding="utf-8") as fh:
            return cls.from_dict(json.load(fh))

    def save(self, path: str) -> None:
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(self.to_dict(), fh, separators=(",", ":"))


AREA_TAGS = {
    ("landuse", "forest"): "forest",
    ("natural", "wood"): "forest",
    ("boundary", "protected_area"): "protected_area",
    ("boundary", "national_park"): "protected_area",
    ("leisure", "nature_reserve"): "protected_area",
    ("natural", "water"): "water_body",
    ("landuse", "reservoir"): "water_body",
}


def _area_parts(el: dict[str, Any]) -> list[Polygon]:
    """Assemble closed rings from OSM ways, including split relation members and holes."""
    members = el.get("members", []) if el["type"] == "relation" else [el]
    outer, inner = [], []
    for member in members:
        if member.get("type") != "way" or member.get("role", "") not in ("", "outer", "inner"):
            continue
        points = member.get("geometry", [])
        if len(points) >= 2 and all(points):
            rings = inner if member.get("role") == "inner" else outer
            rings.append([(p["lon"], p["lat"]) for p in points])
    if not outer:
        return []
    parts = [p for p in get_parts(build_area(MultiLineString(outer + inner)))
             if isinstance(p, Polygon) and not p.is_empty and p.is_valid]
    if inner:
        # A closed inner ring with a missing or incomplete outer is not a site.
        shells = list(polygonize(outer))
        parts = [p for p in parts if any(shell.covers(p.representative_point()) for shell in shells)]
    return parts


AMENITIES = ("school", "college", "hospital")  # IRC:SP:84-2019 clause 2.13.4(iv): a pedestrian crossing within 200 m


def _centre(el: dict[str, Any]) -> tuple[float, float] | None:
    """A point for a node, or the centre of a way or relation (from ``center`` or its geometry)."""
    if el["type"] == "node" and "lon" in el:
        return (el["lon"], el["lat"])
    if el.get("center"):
        return (el["center"]["lon"], el["center"]["lat"])
    pts = [(p["lon"], p["lat"]) for p in el.get("geometry") or []]
    for m in el.get("members") or []:
        pts += [(p["lon"], p["lat"]) for p in m.get("geometry") or []]
    if not pts:
        return None
    return (sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts))


def from_overpass_json(data: dict[str, Any]) -> GroundLayer:
    feats: list[GroundFeature] = []
    polygons = []
    for el in data.get("elements", []):
        tags = el.get("tags", {})
        if tags.get("amenity") in AMENITIES:
            point = _centre(el)
            if point is not None:
                feats.append(GroundFeature(
                    id=f"{el['type']}/{el['id']}", kind="amenity", subtype=tags["amenity"], name=tags.get("name", ""),
                    coords=[point], url=f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
                ))
            continue
        if el["type"] == "node":
            if "place" in tags:
                feats.append(
                    GroundFeature(
                        id=f"node/{el['id']}",
                        kind="place",
                        subtype=tags["place"],
                        name=tags.get("name", ""),
                        coords=[(el["lon"], el["lat"])],
                        url=f"https://www.openstreetmap.org/node/{el['id']}",
                    )
                )
            continue
        kinds = {kind: value for (key, value), kind in AREA_TAGS.items() if tags.get(key) == value}
        if kinds and tags.get("area") != "no":
            fid = f"{el['type']}/{el['id']}"
            for part in _area_parts(el):
                for kind, subtype in kinds.items():
                    polygons.append(GroundPolygon(
                        id=fid, kind=kind, subtype=tags.get("water", subtype) if kind == "water_body" else subtype,
                        name=tags.get("name", ""), ref=tags.get("ref", ""), url=f"https://www.openstreetmap.org/{fid}",
                        coords=list(part.exterior.coords), holes=[list(r.coords) for r in part.interiors],
                    ))
        geometry = el.get("geometry")
        if el["type"] != "way" or not geometry:
            continue
        if "waterway" in tags:
            kind, subtype = "waterway", tags["waterway"]
        elif "railway" in tags:
            kind, subtype = "railway", tags["railway"]
        elif "highway" in tags:
            kind, subtype = "road", tags["highway"]
        else:
            continue
        feats.append(
            GroundFeature(
                id=f"way/{el['id']}",
                kind=kind,
                subtype=subtype,
                name=tags.get("name", ""),
                ref=tags.get("ref", ""),
                coords=[(p["lon"], p["lat"]) for p in geometry],
                url=f"https://www.openstreetmap.org/way/{el['id']}",
            )
        )
    return GroundLayer(features=feats, polygons=polygons, fetched_at=datetime.now(timezone.utc).strftime("%Y-%m-%d"))


BOX_STEP = 0.05   # degrees: the box sent to the map server is rounded outward to this grid (about 5 km)


def query_box(alignment: Alignment) -> tuple[float, float, float, float]:
    """South, west, north, east of a box around the alignment, rounded outward to a coarse grid."""
    lons = [p[0] for p in alignment.points]
    lats = [p[1] for p in alignment.points]
    pad = 0.02
    down = lambda v: math.floor((v - pad) / BOX_STEP) * BOX_STEP  # noqa: E731
    up = lambda v: math.ceil((v + pad) / BOX_STEP) * BOX_STEP     # noqa: E731
    return (round(down(min(lats)), 2), round(down(min(lons)), 2), round(up(max(lats)), 2), round(up(max(lons)), 2))


def overpass_query(alignment: Alignment, buffer_m: int = 400, mode: str = "box") -> str:
    """Send only a coarse box, even if an older caller requests corridor mode."""
    roads = "|".join(ROAD_CLASSES)
    s, w, n, e = query_box(alignment)
    area = f"({s:.2f},{w:.2f},{n:.2f},{e:.2f})"
    polygons = "".join(f'wr["{key}"="{value}"]{area};' for key, value in AREA_TAGS)
    return (
        "[out:json][timeout:120];("
        f'way["waterway"]{area};'
        f'way["railway"~"^(rail|narrow_gauge)$"]{area};'
        f'way["highway"~"^({roads})$"]{area};'
        f'node["place"~"^(city|town|village)$"]{area};'
        f'nwr["amenity"~"^({"|".join(AMENITIES)})$"]{area};'
        f"{polygons}"
        ");out body geom;"
    )


def near_alignment(layer: GroundLayer, alignment: Alignment, reach_m: float = 1500.0) -> GroundLayer:
    """Keep the features that come within reach of the centre line."""
    cells = max(1, int(reach_m // 400) + 1)
    kept = []
    for f in layer.features:
        for lon, lat in f.coords:
            hit = alignment.locate(lon, lat, reach=cells)
            if hit is not None and hit[1] <= reach_m:
                kept.append(f)
                break
    # A polygon may enclose the whole road with no vertex anywhere near it.
    line = LineString(alignment.xy)
    polygons = [p for p in layer.polygons if line.distance(p.shape(alignment)) <= reach_m]
    return GroundLayer(features=kept, polygons=polygons, source=layer.source,
                       fetched_at=layer.fetched_at, attribution=layer.attribution)


def fetch_overpass(alignment: Alignment, endpoint: str | None = None, timeout: float = 150.0) -> GroundLayer:
    """Fetch the layer from an Overpass server. The server address is a deployment setting."""
    import httpx

    endpoint = endpoint or os.environ.get("DHARATAL_OVERPASS_URL")
    if not endpoint:
        raise RuntimeError("No Overpass server is configured (DHARATAL_OVERPASS_URL).")
    response = httpx.post(
        endpoint,
        data={"data": overpass_query(alignment)},
        headers={"User-Agent": "dharatal-dpr-review/0.1"},
        timeout=timeout,
    )
    response.raise_for_status()
    return near_alignment(from_overpass_json(response.json()), alignment)


def find_crossings(alignment: Alignment, layer: GroundLayer, own_ref: str | None = None) -> list[dict[str, Any]]:
    """Every place where a ground feature crosses or meets the centre line."""
    own = (own_ref or "").replace(" ", "").replace("-", "").upper()
    raw: list[dict[str, Any]] = []
    for f in layer.features:
        if f.kind == "place" or len(f.coords) < 2:
            continue
        if f.kind == "road":
            refs = f.ref.replace(" ", "").replace("-", "").upper()
            if own and own in refs:
                continue  # the project highway itself
        hits = alignment.crossings(f.coords)
        for h in hits:
            if f.kind == "road" and h["angle"] < 20.0:
                continue  # runs along the highway, does not cross it
            raw.append({**h, "feature": f, "how": "crosses"})
        if f.kind == "road" and not hits:
            for end in (f.coords[0], f.coords[-1]):
                loc = alignment.locate(end[0], end[1], reach=1)
                if loc and loc[1] <= 20.0:
                    raw.append(
                        {"chainage": loc[0], "lon": end[0], "lat": end[1], "angle": 90.0, "feature": f, "how": "meets"}
                    )
    raw.sort(key=lambda c: c["chainage"])
    # A river mapped as several ways, or a meander, gives several hits at one place.
    rank = {"river": 0, "canal": 1, "stream": 2}
    road_rank = {c: i for i, c in enumerate(ROAD_CLASSES)}
    merged: list[dict[str, Any]] = []
    for c in raw:
        f: GroundFeature = c["feature"]
        same = next(
            (
                m
                for m in reversed(merged[-6:])
                if m["kind"] == f.kind and abs(m["chainage"] - c["chainage"]) <= (120.0 if f.kind == "waterway" else 60.0)
            ),
            None,
        )
        entry = {
            "kind": f.kind,
            "subtype": f.subtype,
            "name": f.name,
            "ref": f.ref,
            "feature_id": f.id,
            "url": f.url,
            "chainage": round(c["chainage"], 1),
            "lon": round(c["lon"], 6),
            "lat": round(c["lat"], 6),
            "how": c["how"],
        }
        if same is None:
            merged.append(entry)
            continue
        if f.kind == "waterway":
            better = rank.get(f.subtype, 9) < rank.get(same["subtype"], 9)
        else:
            better = road_rank.get(f.subtype, 9) < road_rank.get(same["subtype"], 9)
        if better or (not same["name"] and f.name):
            keep_ch = same["chainage"]
            same.update(entry)
            same["chainage"] = keep_ch
    return merged
