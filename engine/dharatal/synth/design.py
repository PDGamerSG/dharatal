"""A made-up highway design on a real open-map centre line.

The design is the single source from which every document of the synthetic
DPR is written. Because all documents start from one design, a clean package
is fully consistent, and each seeded error is a known, single change.
"""

from __future__ import annotations

import random
from typing import Any

from ..checks.economics import irr
from ..geo.alignment import Alignment
from ..geo.ground import GroundFeature, GroundLayer, GroundPolygon, find_crossings
from .fixture import load_fixture

# Straight stretches of the fixture, in design metres. These sites are invented.
FOREST_START, FOREST_END = 2100, 2500
TANK_BRIDGE = 36500
RESERVE_START, RESERVE_OFFSET = 40200, 550


def _synthetic_areas(line: Alignment) -> list[GroundPolygon]:
    """Place rectangles by station and signed perpendicular offset from the road."""
    def rectangle(start, end, low, high):
        x, y = line.project(*line.point_at(start))
        u, v = line.project(*line.point_at(end))
        dx, dy = (u - x) / (end - start), (v - y) / (end - start)
        corners = [(x, y, low), (u, v, low), (u, v, high), (x, y, high), (x, y, low)]
        return [line.unproject(a - dy * offset, b + dx * offset) for a, b, offset in corners]

    return [
        GroundPolygon("synthetic/forest", "forest", "forest", "Synthetic reserve forest",
                      coords=rectangle(FOREST_START, FOREST_END, -150, 150)),
        GroundPolygon("synthetic/reserve", "protected_area", "nature_reserve", "Synthetic wildlife sanctuary",
                      coords=rectangle(RESERVE_START, RESERVE_START + 300, RESERVE_OFFSET, 800)),
        GroundPolygon("synthetic/tank", "water_body", "tank", "Synthetic irrigation tank",
                      coords=rectangle(TANK_BRIDGE - 20, TANK_BRIDGE + 20, -100, 100)),
    ]


RIVER_SPANS = [(5, 30.0), (3, 30.0), (2, 25.0), (3, 18.0), (1, 30.0), (2, 20.0)]
STREAM_OPTIONS = [
    ("minor_bridge", 1, 20.0, None),
    ("box_culvert", 1, 6.0, 4.0),
    ("box_culvert", 2, 3.0, 3.0),
    ("box_culvert", 1, 4.0, 3.0),
    ("minor_bridge", 1, 15.0, None),
    ("box_culvert", 1, 5.0, 3.0),
]
TYPE_NAMES = {
    "major_bridge": "Major Bridge",
    "minor_bridge": "Minor Bridge",
    "box_culvert": "Box Culvert",
    "pipe_culvert": "Pipe Culvert",
    "vup": "Vehicular Underpass (VUP)",
    "lvup": "Light Vehicular Underpass (LVUP)",
    "svup": "Smaller Vehicular Underpass (SVUP)",
}


# Classified traffic count: heading, class, PCU factor of IRC:64-1990 Table 1, daily count at the busiest station.
VEHICLE_CLASSES = [
    ("Car / Jeep / Van", "car", 1.0, 6200),
    ("Three Wheeler", "three_wheeler", 1.0, 900),
    ("Two Wheeler", "two_wheeler", 0.5, 4800),
    ("LCV", "lcv", 1.5, 700),
    ("Bus", "bus", 3.0, 400),
    ("Truck (2/3-Axle)", "truck", 3.0, 850),
    ("Multi Axle Truck", "mav", 4.5, 550),
    ("Tractor Trailer", "tractor_trailer", 4.5, 120),
    ("Cycle", "cycle", 0.5, 300),
    ("Bullock Cart", "bullock_cart", 8.0, 10),
]
COUNT_STATIONS = [("TVC-1", 8400, 0.82), ("TVC-2", 27600, 1.0), ("TVC-3", 49200, 0.91)]
BASE_YEAR, DESIGN_YEAR = 2025, 2045


def pcu(counts: dict[str, int]) -> float:
    factor = {key: f for _, key, f, _ in VEHICLE_CLASSES}
    return sum(n * factor[k] for k, n in counts.items())


def traffic_counts(seed: int) -> list[dict[str, Any]]:
    """Average daily traffic at each count station, by vehicle class."""
    rng = random.Random(seed + 1000)  # its own stream: the rest of the design does not change
    stations = []
    for name, ch, scale in COUNT_STATIONS:
        counts = {key: round(n * scale * rng.uniform(0.95, 1.05)) for _, key, _, n in VEHICLE_CLASSES}
        stations.append({"name": name, "ch": ch, "counts": counts})
    return stations


def span_text(s: dict[str, Any]) -> str:
    if s["type"] == "pipe_culvert":
        return f"{s['n']} x {s['span']:.1f} m dia"
    if s.get("height"):
        return f"{s['n']} x {s['span']:.1f} x {s['height']:.1f}"
    return f"{s['n']} x {s['span']:.1f}"


def hydrology(s: dict[str, Any]) -> tuple[int, float, float]:
    """Design discharge (cumecs), HFL and soffit level (m) of a bridge, from its length and chainage.

    The soffit clears the HFL by at least 1.6 m, above the largest minimum of IRC:5-2015 clause 106.8.2.
    """
    q = round(s["length"] * (12 if s["type"] == "major_bridge" else 6))
    hfl = round(95.0 + (s["ch"] % 9000) / 1500.0, 3)
    return q, hfl, round(hfl + 1.6 + (s["ch"] % 5) / 10.0, 3)


ECON_START = 2026       # first year of construction
ECON_BUILD = (0.3, 0.4, 0.3)
ECON_YEARS = 20         # years of operation analysed
ECON_GROWTH = 0.065     # yearly growth of road user benefits
ECON_EIRR = 15.2        # base-case EIRR the stream is built to give


def economic_stream(capital_cr: float, target: float = ECON_EIRR, operating_years: int = ECON_YEARS) -> dict[str, Any]:
    """Yearly economic costs and road user benefits (Rs crore) whose EIRR is ``target`` percent."""
    years, costs, shape = [], [], []
    for i, share in enumerate(ECON_BUILD):
        years.append(f"{ECON_START + i}-{(ECON_START + i + 1) % 100:02d}")
        costs.append(round(capital_cr * share, 2))
        shape.append(0.0)
    # The printed instalments must add up to the capital cost even after rounding.
    costs[-1] = round(capital_cr - sum(costs[:-1]), 2)
    for t in range(1, operating_years + 1):
        y = ECON_START + len(ECON_BUILD) + t - 1
        years.append(f"{y}-{(y + 1) % 100:02d}")
        costs.append(capital_cr * (0.01 + (0.06 if t % 6 == 0 else 0.0)))
        shape.append((1 + ECON_GROWTH) ** (t - 1))

    def rate(b0: float) -> float:
        return irr([b0 * g - c for g, c in zip(shape, costs)]) or 0.0

    lo, hi = 0.0, capital_cr
    for _ in range(80):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if rate(mid) < target else (lo, mid)
    b0 = (lo + hi) / 2
    return {"years": years, "cost": [round(c, 2) for c in costs], "benefit": [round(b0 * g, 2) for g in shape]}


def build_design(seed: int = 7) -> dict[str, Any]:
    rng = random.Random(seed)
    fix = load_fixture()
    alignment = Alignment(points=[tuple(p) for p in fix["alignment"]], name="alignment.kml")
    layer = GroundLayer.from_dict(fix["layer"])
    layer.source = "OpenStreetMap lines and places with synthetic polygons"
    layer.polygons = _synthetic_areas(alignment)
    crossings = find_crossings(alignment, layer, own_ref=fix["ref"])
    length = round(alignment.length_m)

    structures: list[dict[str, Any]] = []
    junctions: list[dict[str, Any]] = []
    rivers = [c for c in crossings if c["kind"] == "waterway" and c["subtype"] == "river"]
    rivers_by_size = sorted(rivers, key=lambda c: (c["name"] == "", c["chainage"]))
    for i, c in enumerate(rivers_by_size):
        n, span = RIVER_SPANS[i % len(RIVER_SPANS)]
        kind = "major_bridge" if n * span > 60 else "minor_bridge"
        structures.append({"type": kind, "ch": round(c["chainage"]), "n": n, "span": span, "width": 12.5, "name": c["name"]})
    streams = [c for c in crossings if c["kind"] == "waterway" and c["subtype"] in ("stream", "canal")]
    for i, c in enumerate(streams):
        kind, n, span, height = STREAM_OPTIONS[i % len(STREAM_OPTIONS)]
        structures.append({"type": kind, "ch": round(c["chainage"]), "n": n, "span": span, "height": height, "width": 12.5, "name": c["name"]})

    tertiary = [c for c in crossings if c["kind"] == "road" and c["subtype"] == "tertiary"]
    for i, c in enumerate(tertiary):
        kind = "lvup" if i % 2 == 0 else "svup"
        structures.append(
            {"type": kind, "ch": round(c["chainage"]), "n": 1, "span": 12.0 if kind == "lvup" else 7.0,
             "width": 12.5, "vc": 4.0, "lc": 12.0 if kind == "lvup" else 7.0, "name": ""}
        )
    majors = [c for c in crossings if c["kind"] == "road" and c["subtype"] in ("trunk", "primary", "secondary")]
    for i, c in enumerate(majors):
        label = " ".join(x for x in (c["ref"], c["name"]) if x) or f"{c['subtype'].capitalize()} road"
        if c["ref"].startswith("SH") and i % 2 == 0:
            structures.append(
                {"type": "vup", "ch": round(c["chainage"]), "n": 1, "span": 20.0, "width": 12.5, "vc": 5.5, "lc": 20.0, "name": label}
            )
        elif c["ref"].startswith(("SH", "NH")) and 500 < c["chainage"] < length - 500:
            # IRC:SP:84-2019 clause 2.13.2: the cross road is carried over the project highway.
            junctions.append({"ch": round(c["chainage"]), "type": "Grade separated (VOP)", "road": label})
        else:
            junctions.append({"ch": round(c["chainage"]), "type": "Major junction (at grade)", "road": label})

    taken = sorted(s["ch"] for s in structures)
    ch = 600
    while ch < length - 400:
        if abs(ch - TANK_BRIDGE) > 200 and all(abs(ch - t) > 450 for t in taken):
            structures.append({"type": "pipe_culvert", "ch": ch, "n": rng.choice([1, 1, 2]), "span": 1.2, "width": 12.5, "name": ""})
            taken.append(ch)
        ch += rng.choice([1100, 1300, 1500, 1700])
    structures.sort(key=lambda s: s["ch"])
    for s in structures:
        s["length"] = round(s["n"] * s["span"], 2)

    used = [j["ch"] for j in junctions] + [s["ch"] for s in structures]
    for ch in range(2400, length - 1500, 6100):
        ch = ch + rng.randrange(0, 900, 10)
        # IRC:SP:84-2019 clause 2.12.1 (iv): a village road joins at least 3 km from the nearest intersection.
        if all(abs(ch - u) > 300 for u in used) and all(abs(ch - j["ch"]) >= 3000 for j in junctions):
            junctions.append({"ch": ch, "type": "Minor junction (at grade)", "road": "Village road"})
    junctions.sort(key=lambda j: j["ch"])

    existing = []
    for s in structures:
        if s["type"] in ("major_bridge", "minor_bridge", "box_culvert") and rng.random() < 0.8:
            old_n = max(1, s["n"] - 1)
            existing.append(
                {"type": "minor_bridge" if s["type"] != "box_culvert" else "slab_culvert",
                 "ch": s["ch"], "ech": s["ch"] + rng.randrange(-40, 40, 5), "n": old_n,
                 "span": round(s["span"] * 0.6, 1), "width": 8.4, "condition": rng.choice(["Fair", "Poor", "Good"])}
            )

    # A new bridge, with no existing structure in Schedule A.
    structures.append({"type": "minor_bridge", "ch": TANK_BRIDGE, "n": 2, "span": 25.0,
                       "length": 50.0, "width": 12.5, "name": "Synthetic irrigation tank"})
    structures.sort(key=lambda s: s["ch"])

    # A school 80 m off the road beside the last SVUP, which is its pedestrian crossing
    # (IRC:SP:84-2019 clause 2.13.4 (iv): within 200 m of a school or hospital).
    svups = [s for s in structures if s["type"] == "svup"]
    if svups:
        x, y = alignment.project(*alignment.point_at(svups[-1]["ch"] + 60))
        layer.features.append(GroundFeature(
            id="node/synthetic-school", kind="amenity", subtype="school", name="Synthetic school",
            coords=[alignment.unproject(x, y + 80.0)], url="",
        ))

    cuts = sorted(rng.sample(range(3000, length - 3000, 10), 8))
    bounds = [0] + cuts + [length]
    tcs_types = ["TCS-1", "TCS-2", "TCS-3", "TCS-1", "TCS-4", "TCS-2", "TCS-5", "TCS-1", "TCS-3"]
    tcs = [{"from": a, "to": b, "type": tcs_types[i % len(tcs_types)]} for i, (a, b) in enumerate(zip(bounds, bounds[1:]))]

    formation = {"TCS-1": 32, "TCS-2": 36, "TCS-3": 45, "TCS-4": 42, "TCS-5": 38}
    row_m = 60
    right_of_way, land = [], []
    for i, t in enumerate(tcs):
        t["formation"] = formation[t["type"]]
        stretch = {"from": t["from"], "to": t["to"], "village": f"Village {i + 1}", "district": f"District {1 + i // 5}"}
        existing_width = 24 + 2 * (i % 3)
        right_of_way.append({**stretch, "existing": existing_width, "proposed": row_m})
        additional = row_m - existing_width
        land.append({**stretch, "additional": additional, "area": (t["to"] - t["from"]) * additional / 10000})

    curves = []
    ch = 700
    n = 1
    while ch < length - 600:
        radius = rng.choice([400, 450, 500, 600, 750, 800, 1000, 1200, 1500, 2000])
        # IRC:SP:84-2019 clause 2.9.3: 7% at most below the desirable minimum radius (400 m), 5% above it.
        e = min(7.0 if radius <= 400 else 5.0, round(100.0 * 100 * 100 / (225.0 * radius), 1))
        curves.append({"no": n, "ch": ch, "radius": radius, "speed": 100, "e": e})
        ch += rng.randrange(900, 2100, 50)
        n += 1

    gradients = []
    a = 0
    while a < length:
        b = min(length, a + rng.randrange(1200, 2600, 100))
        if length - b < 800:
            b = length
        gradients.append({"from": a, "to": b, "grade": rng.choice([-2.4, -1.8, -1.2, -0.6, 0.3, 0.5, 0.9, 1.4, 2.0, 2.5])})
        a = b

    # A vertical curve at each change of grade, long enough for the stopping sight distance
    # at 100 km/h on a crest (L = A x S^2 / 440 for S = 180 m) and for headlight distance on a sag.
    vcurves = []
    for n, (g1, g2) in enumerate(zip(gradients, gradients[1:]), start=1):
        a = abs(g1["grade"] - g2["grade"])
        need = a * 180 * 180 / 440 if g1["grade"] > g2["grade"] else a * 180 * 180 / (150 + 3.5 * 180)
        vcurves.append({"no": n, "ch": g1["to"], "g1": g1["grade"], "g2": g2["grade"],
                        "length": max(100, int(-(-(need * 1.15) // 20)) * 20)})

    # Median openings in open country, at least 2 km apart (IRC:SP:84-2019 clause 2.14.1).
    medians = []
    ch = 2600
    while ch < length - 1500:
        medians.append({"ch": ch + rng.randrange(0, 300, 10), "length": 20, "setting": "Open country"})
        ch += rng.randrange(2400, 3400, 100)

    facilities = [{"type": "Toll Plaza", "ch": 24500, "side": "Both"}]
    for ch in (4200, 13800, 21900, 30800, 39500, 48600):
        facilities.append({"type": "Bus Bay with Shelter", "ch": ch, "side": rng.choice(["LHS", "RHS"])})
    for ch in (17200, 43900):
        facilities.append({"type": "Truck Lay-bye", "ch": ch, "side": "Both"})

    layers = [
        {"layer": "Bituminous Concrete (BC)", "mm": 40},
        {"layer": "Dense Bituminous Macadam (DBM)", "mm": 95},
        {"layer": "Wet Mix Macadam (WMM)", "mm": 250},
        {"layer": "Granular Sub-Base (GSB)", "mm": 200},
    ]

    counts = traffic_counts(seed)
    busiest = round(max(pcu(st["counts"]) for st in counts))
    design: dict[str, Any] = {
        "name": "Synthetic DPR: four-laning on the open-map centre line of NH-753B",
        "nh": fix["ref"],
        "length_m": length,
        "lanes": 4,
        "design_speed": 100,
        "carriageway_m": 7.0,
        "row_m": row_m,
        "right_of_way": right_of_way,
        "land": land,
        "msa": 30,
        # IRC:37-2018: 365 x [(1.05^20 - 1) / 0.05] x 1,325 CVPD each way x 0.75 x 2.5 = 30.0 msa
        "traffic": {"count_days": "seven", "cvpd": 2650, "growth": 5.0, "vdf": 2.5, "ldf": 0.75},
        "traffic_counts": counts,
        # The busiest station, grown at 5% a year over the 20 years to the design year.
        "projection": {"base_year": BASE_YEAR, "design_year": DESIGN_YEAR, "base_pcu": busiest,
                       "design_pcu": round(busiest * 1.05 ** (DESIGN_YEAR - BASE_YEAR))},
        "cbr": 8,
        "design_life": 20,
        "structures": structures,
        "existing": existing,
        "junctions": junctions,
        "tcs": tcs,
        "curves": curves,
        "gradients": gradients,
        "vcurves": vcurves,
        "medians": medians,
        "facilities": facilities,
        "layers": layers,
        "paved_shoulder_m": 2.5,
        "alignment": fix["alignment"],
        "layer": layer.to_dict(),
    }
    design["boq"] = build_boq(design)
    # Economic cost: the civil cost less taxes and duties, taken as 85% of it.
    capital = round(boq_total(design["boq"]) / 1e7 * 0.85, 2)
    stream = economic_stream(capital)
    design["economics"] = {**stream, "capital_cr": capital, "stated": stated_eirr(stream)}
    return design


def stated_eirr(stream: dict[str, Any]) -> dict[str, float]:
    """EIRR of the base case and the three sensitivity cases of the NHAI terms of reference, to one decimal."""
    out = {}
    for case, cf, bf in (("base", 1.0, 1.0), ("cost", 1.15, 1.0), ("benefit", 1.0, 0.85), ("both", 1.15, 0.85)):
        out[case] = round(irr([bf * b - cf * c for c, b in zip(stream["cost"], stream["benefit"])]), 1)
    return out


def build_boq(d: dict[str, Any]) -> list[dict[str, Any]]:
    length = d["length_m"]
    area = length * 2 * 9.0                      # two carriageways with paved shoulders
    count = lambda t: sum(1 for s in d["structures"] if s["type"] == t)  # noqa: E731
    mm = {x["layer"]: x["mm"] for x in d.get("layers", [])}
    gsb, wmm = mm.get("Granular Sub-Base (GSB)", 200), mm.get("Wet Mix Macadam (WMM)", 250)
    deck = lambda t: sum(s["length"] * s["width"] * 2 for s in d["structures"] if s["type"] == t)  # noqa: E731
    sections = [
        ("A", "Site Clearance and Dismantling", [
            ("Clearing and grubbing of road land", "ha", round(length * 60 / 10000, 2), 61500.0),
            ("Dismantling of existing flexible pavement", "cum", round(length * 7 * 0.15), 412.0),
            ("Dismantling of existing cross-drainage structures", "cum", 1840.0, 1265.0),
        ]),
        ("B", "Earthwork", [
            ("Excavation for roadway in soil", "cum", round(length * 14.5), 78.0),
            ("Construction of embankment with approved material", "cum", round(length * 41.0), 236.0),
            ("Construction of subgrade and earthen shoulders", "cum", round(area * 0.5 * 1.1), 312.0),
        ]),
        ("C", "Sub-base and Base Courses", [
            (f"Granular Sub-Base (GSB), {gsb} mm thick", "cum", round(area * gsb / 1000), 2460.0),
            (f"Wet Mix Macadam (WMM), {wmm} mm thick", "cum", round(area * wmm / 1000), 2715.0),
        ]),
        ("D", "Bituminous Courses", [
            ("Prime coat over granular base", "sqm", round(area), 38.0),
            ("Tack coat", "sqm", round(area * 2), 14.5),
            ("Dense Bituminous Macadam (DBM), 95 mm thick", "cum", round(area * 0.095), 9840.0),
            ("Bituminous Concrete (BC), 40 mm thick", "cum", round(area * 0.040), 11260.0),
        ]),
        ("E", "Culverts", [
            ("Pipe culverts, NP4 pipe of 1.2 m diameter, complete", "nos", float(count("pipe_culvert")), 1485000.0),
            ("RCC box culverts, complete", "nos", float(count("box_culvert")), 9650000.0),
        ]),
        ("F", "Bridges", [
            ("Major bridges, superstructure and substructure, complete", "sqm", round(deck("major_bridge")), 68500.0),
            ("Minor bridges, superstructure and substructure, complete", "sqm", round(deck("minor_bridge")), 61200.0),
        ]),
        ("G", "Underpasses", [
            ("Vehicular underpasses (VUP), complete", "nos", float(count("vup")), 84500000.0),
            ("Light vehicular underpasses (LVUP), complete", "nos", float(count("lvup")), 41200000.0),
            ("Smaller vehicular underpasses (SVUP), complete", "nos", float(count("svup")), 26800000.0),
        ]),
        ("H", "Drainage and Protection Works", [
            ("Lined roadside drain in built-up sections", "m", 18400.0, 4250.0),
            ("Stone pitching on embankment slopes", "sqm", 64200.0, 1180.0),
            ("Retaining wall in RCC", "cum", 5320.0, 8900.0),
        ]),
        ("I", "Traffic Signs, Markings and Safety Devices", [
            ("Metal beam crash barrier, W-beam", "m", 28600.0, 3180.0),
            ("Road markings with thermoplastic paint", "sqm", round(length * 1.35), 742.0),
            ("Retro-reflective traffic signs", "nos", 486.0, 9650.0),
            ("Road studs", "nos", 11400.0, 385.0),
        ]),
        ("J", "Project Facilities", [
            ("Toll plaza complex, complete", "nos", 1.0, 186000000.0),
            ("Bus bay with passenger shelter", "nos", 6.0, 2450000.0),
            ("Truck lay-bye, complete", "nos", 2.0, 14800000.0),
            ("Highway lighting at junctions and built-up sections", "m", 9200.0, 6850.0),
        ]),
    ]
    boq = []
    for code, title, items in sections:
        rows = [
            {"no": f"{code}.{i}", "desc": desc, "unit": unit, "qty": qty, "rate": rate, "amount": round(qty * rate, 2)}
            for i, (desc, unit, qty, rate) in enumerate(items, start=1)
        ]
        boq.append({"code": code, "title": title, "items": rows})
    return boq


def boq_total(boq: list[dict[str, Any]]) -> float:
    return round(sum(i["amount"] for s in boq for i in s["items"]), 2)
