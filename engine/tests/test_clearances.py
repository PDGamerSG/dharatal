"""Ground polygon geometry, offline map ingestion and evidence for GT-05 to GT-07."""

import pytest

from dharatal.checks.base import ReviewContext
from dharatal.checks.clearances import clearance_checks
from dharatal.geo.alignment import Alignment
from dharatal.geo.areas import AreaIndex
from dharatal.geo.ground import GroundLayer, GroundPolygon, from_overpass_json, near_alignment, overpass_query
from dharatal.models import Document, Page, Record, Source

# Coordinates below are metres east and north of an arbitrary origin.
origin = Alignment([(77, 20), (77, 20)])
point = origin.unproject
road = Alignment([point(x, 0) for x in (0, 500, 1000)], start_chainage=2000)


def ring(start, end, low=-100, high=100):
    return [point(start, low), point(end, low), point(end, high), point(start, high), point(start, low)]


def polygon(kind, start=200, end=800, low=-100, high=100, fid="way/123"):
    return GroundPolygon(fid, kind, coords=ring(start, end, low, high))


def test_chainage_holes_reentry_and_corridor_area():
    forest = polygon("forest")
    forest.holes = [ring(350, 450, -50, 50)]
    first, second = AreaIndex(road).spans(forest)
    assert (first.start, first.end, first.length_m) == pytest.approx((2200, 2350, 150))
    assert (second.start, second.end, second.length_m) == pytest.approx((2450, 2800, 350))
    assert first.corridor_area_ha() == pytest.approx(0.9)
    assert second.corridor_area_ha(40) == pytest.approx(1.4)
    back = Alignment([point(x, 0) for x in (0, 1000, 0)])
    visits = AreaIndex(back).spans(polygon("forest"))
    assert [s.start for s in visits] == pytest.approx([200, 1200])
    assert [s.end for s in visits] == pytest.approx([800, 1800])


def test_boundary_contact_is_nearby_and_not_a_crossing():
    feature = polygon("protected_area", low=0)
    index = AreaIndex(road)
    assert index.spans(feature) == []
    closest, = index.spans(feature, 1000)
    assert closest.length_m == closest.distance_m == 0


def test_old_layer_and_enclosing_polygon(tmp_path):
    path = tmp_path / "ground_layer.json"
    path.write_text('{"features":[{"id":"way/1","kind":"waterway","coords":[[77,20],[78,21]]}]}')
    old = GroundLayer.load(path)
    assert not old.polygons and old.features[0].coords == [(77, 20), (78, 21)]
    old.polygons = [polygon("forest", -3000, 3000, -3000, 3000), polygon("water_body", low=1600, high=1700)]
    kept = near_alignment(old, road)
    assert [p.kind for p in kept.polygons] == ["forest"]
    span, = AreaIndex(road).spans(kept.polygons[0])
    assert span.length_m == pytest.approx(road.length_m)


def geometry(coords):
    return [{"lon": x, "lat": y} for x, y in coords]


@pytest.mark.parametrize("key,value,kind", [
    ("landuse", "forest", "forest"), ("natural", "wood", "forest"),
    ("boundary", "protected_area", "protected_area"), ("boundary", "national_park", "protected_area"),
    ("leisure", "nature_reserve", "protected_area"), ("natural", "water", "water_body"),
    ("landuse", "reservoir", "water_body"),
])
def test_closed_ways_and_query(key, value, kind):
    query = overpass_query(road)
    assert f'wr["{key}"="{value}"]' in query
    way = dict(type="way", id=1, tags={key: value}, geometry=geometry(ring(300, 400)))
    layer = from_overpass_json({"elements": [way, dict(way, id=2, geometry=way["geometry"][:-1])]})
    area, = layer.polygons
    assert area.kind == kind and area.url == "https://www.openstreetmap.org/way/1"


def test_split_relation_with_hole_and_island_round_trip(tmp_path):
    outer = ring(100, 900)
    members = [
        dict(type="way", role="outer", geometry=geometry(outer[:3])),
        dict(type="way", role="outer", geometry=geometry(outer[2:][::-1])),
        dict(type="way", role="inner", geometry=geometry(ring(200, 800, -80, 80))),
        dict(type="way", role="outer", geometry=geometry(ring(300, 400, -50, 50))),
    ]
    relation = dict(type="relation", id=4, tags={"natural": "water", "water": "lake"}, members=members)
    incomplete = dict(relation, id=5, members=members[1:3])
    layer = from_overpass_json({"elements": [relation, incomplete]})
    path = tmp_path / "map.json"
    layer.save(path)
    assert GroundLayer.load(path) == layer
    lake, island = sorted(layer.polygons, key=lambda f: -len(f.holes))
    assert lake.id == island.id == "relation/4" and lake.subtype == "lake"
    assert lake.for_map()["holes"] and not island.holes
    assert [s.length_m for s in AreaIndex(road).spans(lake)] == pytest.approx([100, 100])


def review(features, text="Environmental impact assessment", records=()):
    doc = Document("report", "Main Report.pdf", "", "pdf", "main_report", pages=[Page(4, text)])
    ctx = ReviewContext([doc], list(records), alignment=road, ground=GroundLayer([], polygons=features))
    clearance_checks(ctx)
    return ctx


def test_forest_omission_cites_entry_and_search_even_for_multiple_visits():
    forest = polygon("forest")
    forest.holes = [ring(350, 450, -50, 50)]
    ctx = review([forest], "Environmental impact assessment. Non-forest land is 20 ha.")
    assert ctx.runs[0].examined == 1 and ctx.runs[0].flagged == 2
    first, second = ctx.observations
    assert first.check_id == "GT-05" and first.severity == "major" and first.requirement.status == "to_verify"
    assert "150 m" in first.detail and "2+200" in first.detail and "2+350" in first.detail
    assert second.chainage == 2450
    entry, searched = first.evidence
    assert (entry.lon, entry.lat) == pytest.approx(point(200, 0), abs=1e-6)
    assert "way/123" in entry.snippet and entry.url.endswith("/way/123")
    assert searched.page == 4 and "Environmental impact" in searched.snippet


@pytest.mark.parametrize("text", [
    "Forest clearance is pending.", "Forest (Conservation) Act, 1980", "Stage-II approval pending", "Stage-I/Stage-II",
    "Diversion of 3.6 ha of forest land.", "Forest land required is 3.60 hectares.",
])
def test_forest_disclosed(text):
    ctx = review([polygon("forest")], text)
    assert not ctx.observations and ctx.clearances[0]["mentioned_in_dpr"]


def test_forest_area_stays_with_its_land_category():
    forest = polygon("forest")
    for text in ("Non-forest land: 20 ha. Forest land: 3.60 ha.",
                 "Total area: 42 ha. Forest clearance for 3.6 ha.",
                 "Diversion of 3.60 ha. of reserved forest land."):
        assert not review([forest], text).observations
    for label in ("Forest land (ha):", "Forest land required (in ha) |"):
        obs, = review([forest], f"{label} 0.30").observations
        assert obs.severity == "advisory" and "0.300 ha" in obs.title


def test_forest_total_uses_union_and_stated_row_with_evidence():
    features = [polygon("forest", 400, 800), polygon("forest", 200, 500, fid="way/45")]
    ctx = review(features, "Existing ROW 20 m. Proposed right of way is 40 metres. Forest land required is 0.8 ha.")
    obs, = ctx.observations
    assert obs.severity == "advisory" and obs.chainage == pytest.approx(2200)
    assert "0.800 ha" in obs.title and "2.400 ha" in obs.title
    assert obs.evidence[0].url.endswith("/way/45")
    assert all(e.page == 4 for e in obs.evidence[-2:])
    assert ctx.runs[0].examined == 2
    assert not review(features, "ROW: 40 m. Forest land: 3.0 ha.").observations  # exactly 25%


def test_protected_area_distance_and_severity():
    sites = [polygon("protected_area", low=d, high=d + 300, fid=f"way/{i}") for i, d in enumerate([-50, 1000, 1001])]
    ctx = review(sites)
    assert ctx.runs[1].examined == 3
    assert {o.severity for o in ctx.observations} == {"critical", "major"}
    assert all(o.check_id == "GT-06" and o.requirement.status == "to_verify" for o in ctx.observations)
    assert sorted(c["distance_m"] for c in ctx.clearances) == [0, 1000]
    for text in ("Wildlife clearance", "National Board for Wild Life", "NBWL", "Eco-sensitive zone"):
        assert not review(sites, text).observations


def test_water_requires_more_than_30_metres_and_a_nearby_drainage_structure():
    tank = polygon("water_body", 200, 240)
    bridge = Record("b", "structure", "schedule_b", "Schedule B", "schedule_b",
                    attrs={"type": "minor_bridge", "chainage": 2391},
                    sources={"_row": Source("schedule_b", "Schedule B", page=2, row=4, snippet="Bridge")})
    ctx = review([tank, polygon("water_body", 300, 330, fid="way/2")], records=[bridge])
    obs, = ctx.observations
    assert obs.check_id == "GT-07" and obs.severity == "major" and obs.chainage == 2200
    assert obs.evidence[1].row == 4 and ctx.runs[2].examined == 2
    bridge.attrs["chainage"] = 2390  # 150 m from the end of the crossing
    assert not review([tank], records=[bridge]).observations
    bridge.attrs.update(type="vup", chainage=2220)
    assert review([tank], records=[bridge]).observations


def test_no_evidence_skips_checks():
    features = [polygon(kind) for kind in ("forest", "protected_area", "water_body")]
    for ctx in (review(features, ""), review([]), ReviewContext([], [], alignment=road)):
        if not ctx.runs:
            clearance_checks(ctx)
        assert all(run.skipped_reason and not run.examined for run in ctx.runs)
        assert not ctx.observations
