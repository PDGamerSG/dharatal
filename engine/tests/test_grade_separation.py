"""IRC:SP:84-2019 clause 2.13.2: a VUP or VOP at every NH and SH crossing."""

from dharatal.pipeline import run_review
from dharatal.synth import generate


def _review(folder):
    return run_review(str(folder), particulars={"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling"})


def test_at_grade_state_highway_crossing_is_found(tmp_path):
    generate(str(tmp_path / "seeded"), seed=7)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "GT-08"]
    assert len(found) == 1
    assert "is an at-grade junction; a VUP or VOP is required" in found[0]["title"]
    assert found[0]["requirement"]["ref"].startswith("IRC:SP:84-2019, clause 2.13.2")


def test_grade_separated_crossings_pass(tmp_path):
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    result = _review(tmp_path / "clean")
    assert not [o for o in result["observations"] if o["check_id"] == "GT-08"]
    run = {c["check_id"]: c for c in result["checks"]}["GT-08"]
    assert run["examined"] >= 2  # SH crossings served by a junction; the terminal junction is left out
