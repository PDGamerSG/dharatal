"""Builds the demo corridor fixture from an Overpass response.

The fixture holds open map data only (OpenStreetMap, ODbL): the centre line
of an existing road and the watercourses, railways and roads near it. It has
no content from any DPR.
"""

from __future__ import annotations

import json
from pathlib import Path

from ..geo.alignment import stitch
from ..geo.ground import ATTRIBUTION, from_overpass_json

FIXTURE = Path(__file__).resolve().parent / "corridor.json"


def build_fixture(raw_path: str, ref: str, max_lon: float | None = None, out_path: str | None = None) -> dict:
    with open(raw_path, encoding="utf-8") as fh:
        raw = json.load(fh)
    own = [
        [(p["lon"], p["lat"]) for p in el["geometry"]]
        for el in raw["elements"]
        if el["type"] == "way" and ref in el.get("tags", {}).get("ref", "") and "highway" in el.get("tags", {})
    ]
    chain = stitch(own)
    if chain[0][0] < chain[-1][0]:
        chain.reverse()                      # start at the eastern end
    if max_lon is not None:
        chain = [p for p in chain if p[0] <= max_lon]
    layer = from_overpass_json(raw)
    for f in layer.features:
        f.coords = [(round(x, 6), round(y, 6)) for x, y in f.coords]
    data = {
        "name": f"Open map centre line of NH-{ref}",
        "ref": ref,
        "attribution": ATTRIBUTION,
        "alignment": [[round(x, 6), round(y, 6)] for x, y in chain],
        "layer": layer.to_dict(),
    }
    with open(out_path or FIXTURE, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    return data


def load_fixture() -> dict:
    with open(FIXTURE, encoding="utf-8") as fh:
        return json.load(fh)
