"""IRC:SP:84-2019 clause 2.13.4 (iv): an SVUP or foot over bridge within 200 m of a school or hospital."""

from dharatal.geo.ground import from_overpass_json
from dharatal.pipeline import run_review
from dharatal.synth import generate


def _review(folder):
    return run_review(str(folder), particulars={"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling"})


def test_school_without_a_crossing_is_found(tmp_path):
    generate(str(tmp_path / "seeded"), seed=7)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "GT-09"]
    assert len(found) == 1 and "within 200 m of Synthetic school (school)" in found[0]["title"]


def test_school_beside_an_svup_passes(tmp_path):
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    result = _review(tmp_path / "clean")
    assert not [o for o in result["observations"] if o["check_id"] == "GT-09"]
    assert {c["check_id"]: c for c in result["checks"]}["GT-09"]["examined"] == 1
    assert any(p["subtype"] == "school" for p in result["ground"]["places"])


def test_schools_and_hospitals_are_read_from_the_map():
    layer = from_overpass_json({"elements": [
        {"type": "node", "id": 1, "lat": 21.5, "lon": 73.5, "tags": {"amenity": "school", "name": "Govt school"}},
        {"type": "way", "id": 2, "tags": {"amenity": "hospital"},
         "geometry": [{"lat": 21.0, "lon": 73.0}, {"lat": 21.0, "lon": 73.2}, {"lat": 21.2, "lon": 73.2}, {"lat": 21.2, "lon": 73.0}]},
        {"type": "node", "id": 3, "lat": 21.5, "lon": 73.5, "tags": {"amenity": "cafe"}},
    ]})
    amenities = [f for f in layer.features if f.kind == "amenity"]
    assert [a.subtype for a in amenities] == ["school", "hospital"]
    assert amenities[1].coords[0] == (73.1, 21.1)
