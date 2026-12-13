"""Crest vertical curves against the stopping sight distance."""

import json

from dharatal.checks.profile import crest_length
from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_crest_length_formula():
    # S < L: L = N S^2 / 4.4. A = 3.8%, S = 180 m: about 280 m.
    assert round(crest_length(3.8, 180)) == 280
    # S > L: L = 2S - 4.4 / N. A = 1%, S = 180 m: 2S - 4.4 / N is negative, so the sight distance needs no curve.
    assert crest_length(1.0, 180) == 0.0
    # A = 2%: N S^2 / 4.4 = 147 m is shorter than S, so L = 2 x 180 - 4.4 / 0.02 = 140 m.
    assert round(crest_length(2.0, 180)) == 140


def _review(folder):
    p = json.load(open(folder / "project.json"))
    return run_review(str(folder), particulars={"nh_number": p["nh_number"], "lanes": 4, "terrain": "plain_rolling"})


def test_short_crest_is_found_and_clean_profile_passes(tmp_path):
    generate(str(tmp_path / "seeded"), seed=7)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "GEO-11"]
    assert len(found) == 1 and "Crest curve of 60 m" in found[0]["title"]
    generate(str(tmp_path / "clean"), seed=7, seeded=False)
    clean = _review(tmp_path / "clean")
    assert not [o for o in clean["observations"] if o["check_id"] == "GEO-11"]
    assert {c["check_id"]: c for c in clean["checks"]}["GEO-11"]["examined"] > 5


def test_grade_changes_closer_than_150_m_are_found(tmp_path):
    generate(str(tmp_path / "seeded"), seed=11)
    found = [o for o in _review(tmp_path / "seeded")["observations"] if o["check_id"] == "GEO-12"]
    assert len(found) == 1 and "are 100 m apart; the manual needs 150 m" in found[0]["title"]
    generate(str(tmp_path / "clean"), seed=11, seeded=False)
    clean = _review(tmp_path / "clean")
    assert not [o for o in clean["observations"] if o["check_id"] == "GEO-12"]
