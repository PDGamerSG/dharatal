"""Design traffic recomputed from the DPR's own traffic inputs (IRC:37-2018)."""

import json

from dharatal.checks.traffic import LDF_BY_LANES, cumulative_msa
from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_formula_matches_irc37():
    # 1,325 CVPD each way, 5% growth, 20 years, LDF 0.75, VDF 2.5: about 30 msa.
    assert round(cumulative_msa(2650, 5.0, 20, 0.75, 2.5, divided=True), 1) == 30.0
    # A single carriageway counts both directions on the design lane.
    assert round(cumulative_msa(2650, 5.0, 20, 0.50, 2.5, divided=False), 1) == 40.0
    assert LDF_BY_LANES[4] == 0.75 and LDF_BY_LANES[2] == 0.50


def _review(folder):
    p = json.load(open(folder / "project.json"))
    return run_review(str(folder), particulars={"nh_number": p["nh_number"], "lanes": 4, "terrain": "plain_rolling"})


def test_seeded_traffic_errors_are_found(tmp_path):
    generate(str(tmp_path), seed=7)
    by = {}
    for o in _review(tmp_path)["observations"]:
        by.setdefault(o["check_id"], []).append(o)
    assert "below the 54 msa" in by["TR-01"][0]["title"]
    assert by["TR-01"][0]["severity"] == "major"
    assert "0.5 is used; IRC:37 sets 0.75" in by["TR-02"][0]["title"]


def test_consistent_traffic_raises_nothing(tmp_path):
    generate(str(tmp_path), seed=7, seeded=False)
    result = _review(tmp_path)
    assert not [o for o in result["observations"] if o["check_id"] in ("TR-01", "TR-02")]
    runs = {c["check_id"]: c for c in result["checks"]}
    assert runs["TR-01"]["examined"] == 1 and runs["TR-02"]["examined"] == 1
