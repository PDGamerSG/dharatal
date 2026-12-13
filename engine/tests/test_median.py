"""Median openings: 2 km apart in open country, 500 m in a built-up area (IRC:SP:84-2019 clause 2.14.1)."""

from dharatal.pipeline import run_review
from dharatal.synth import generate


def _review(folder):
    return run_review(str(folder), particulars={"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling"})


def test_close_openings_are_found_once(tmp_path):
    generate(str(tmp_path / "seeded"), seed=42)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "MO-01"]
    assert len(found) == 1
    assert "are 1,200 m apart; open country needs 2,000 m" in found[0]["title"]


def test_spaced_openings_pass(tmp_path):
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    result = _review(tmp_path / "clean")
    assert not [o for o in result["observations"] if o["check_id"] == "MO-01"]
    assert {c["check_id"]: c for c in result["checks"]}["MO-01"]["examined"] > 10


def test_long_opening_is_found_and_clean_lengths_pass(tmp_path):
    generate(str(tmp_path / "seeded"), seed=42)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "MO-02"]
    assert len(found) == 1 and "is 35 m long; the manual sets 18 to 20 m" in found[0]["title"]
    assert found[0]["requirement"]["ref"].startswith("IRC:SP:84-2019, clause 2.14.4")
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    clean = _review(tmp_path / "clean")
    assert not [o for o in clean["observations"] if o["check_id"] == "MO-02"]
    assert {c["check_id"]: c for c in clean["checks"]}["MO-02"]["examined"] > 10
