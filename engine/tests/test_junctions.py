"""IRC:SP:84-2019 clause 2.12.1 (iv): village roads join at least 3 km from the nearest intersection."""

from dharatal.pipeline import run_review
from dharatal.synth import generate


def _review(folder):
    return run_review(str(folder), particulars={"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling"})


def test_village_junction_too_near_is_found_once(tmp_path):
    generate(str(tmp_path / "seeded"), seed=7)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "JN-01"]
    assert len(found) == 1 and "is 1,500 m from the junction at" in found[0]["title"]


def test_spaced_village_junctions_pass(tmp_path):
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    result = _review(tmp_path / "clean")
    assert not [o for o in result["observations"] if o["check_id"] == "JN-01"]
    assert {c["check_id"]: c for c in result["checks"]}["JN-01"]["examined"] >= 2
