"""Observations on the map, as KML for Google Earth or any GIS.

The file holds the submitted alignment, each observation that is not rejected (at its map evidence, or at its
chainage on the alignment) coloured by severity, and each crossing of the alignment that has no structure.
"""

from __future__ import annotations

from typing import Any
from xml.sax.saxutils import escape

from ..chainage import format_chainage
from ..geo.alignment import Alignment
from .dates import review_day

# KML colours are aabbggrr.
COLOURS = {"critical": "ff2a2ab4", "major": "ff1e78d2", "minor": "ff2ab4d2", "advisory": "ffb48c50"}
SEVERITY_ORDER = ["critical", "major", "minor", "advisory"]


def _position(o: dict[str, Any], line: Alignment | None) -> tuple[float, float] | None:
    for e in o.get("evidence") or []:
        if e.get("kind") == "ground" and e.get("lat") is not None and e.get("lon") is not None:
            return float(e["lon"]), float(e["lat"])
    at = o.get("chainage")
    if line is None or at is None or not (line.start_chainage - 1 <= at <= line.end_chainage + 1):
        return None
    return line.point_at(at)


def _alignment(result: dict[str, Any]) -> Alignment | None:
    a = result.get("alignment") or {}
    points = [tuple(p) for p in a.get("points") or []]
    if len(points) < 2:
        return None
    return Alignment(points=points, start_chainage=float(a.get("start_chainage") or 0.0), name=a.get("name") or "Alignment")


def _placemark(name: str, description: str, style: str, lon: float, lat: float) -> str:
    return (f"<Placemark><name>{escape(name)}</name><description>{escape(description)}</description>"
            f"<styleUrl>#{style}</styleUrl><Point><coordinates>{lon:.6f},{lat:.6f},0</coordinates></Point></Placemark>")


def kml(result: dict[str, Any], project_name: str = "") -> tuple[str, int]:
    """The KML text and the number of observations placed on it."""
    line = _alignment(result)
    title = project_name or (result.get("project") or {}).get("name") or "DPR review"
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<kml xmlns="http://www.opengis.net/kml/2.2"><Document>',
           f"<name>{escape(title)}: observations of {escape(review_day(result['generated_at']))}</name>",
           "<description>Machine-generated observations for the officer's review. Map data © OpenStreetMap contributors (ODbL).</description>",
           '<Style id="alignment"><LineStyle><color>ff3c3c3c</color><width>3</width></LineStyle></Style>',
           '<Style id="missing"><IconStyle><color>ff0000ff</color><scale>1.1</scale></IconStyle></Style>']
    for sev, colour in COLOURS.items():
        out.append(f'<Style id="{sev}"><IconStyle><color>{colour}</color></IconStyle></Style>')
    if line is not None:
        coords = " ".join(f"{lon:.6f},{lat:.6f},0" for lon, lat in line.points)
        out.append(f"<Placemark><name>{escape(line.name)}</name><styleUrl>#alignment</styleUrl>"
                   f"<LineString><tessellate>1</tessellate><coordinates>{coords}</coordinates></LineString></Placemark>")
    placed = 0
    live = [o for o in result.get("observations") or [] if o.get("status") != "rejected"]
    for sev in SEVERITY_ORDER:
        marks = []
        for o in (x for x in live if x["severity"] == sev):
            where = _position(o, line)
            if where is None:
                continue
            at = f"Ch. {format_chainage(round(o['chainage']))}. " if o.get("chainage") is not None else ""
            text = f"{at}{o['detail']} Requirement: {o['requirement']['ref']}. Action: {o['action']}"
            marks.append(_placemark(f"{o['check_id']}: {o['title']}", text, sev, *where))
        if marks:
            placed += len(marks)
            out.append(f"<Folder><name>{sev.capitalize()} ({len(marks)})</name>" + "".join(marks) + "</Folder>")
    missing = [c for c in result.get("crossings") or [] if c.get("status") == "missing" and c.get("lon") is not None]
    if missing:
        out.append(f"<Folder><name>Crossings without a structure ({len(missing)})</name>")
        for c in missing:
            name = c.get("name") or f"Unnamed {c.get('subtype') or c.get('kind')}"
            out.append(_placemark(f"{name} at Ch. {format_chainage(round(c['chainage']))}",
                                  f"{(c.get('subtype') or c.get('kind') or '').capitalize()} on the map with no structure in the DPR. {c.get('url') or ''}".strip(),
                                  "missing", float(c["lon"]), float(c["lat"])))
        out.append("</Folder>")
    out.append("</Document></kml>")
    return "".join(out), placed
