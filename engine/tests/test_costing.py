from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_omitted_structures_are_priced_at_the_dprs_own_rates(tmp_path):
    generate(str(tmp_path), seeded=True)
    result = run_review(str(tmp_path))
    priced = [o for o in result["observations"] if o.get("cost")]
    assert {o["check_id"] for o in priced} == {"GT-01"}
    river = next(o for o in priced if "river crossing" in o["title"])
    stream = next(o for o in priced if "stream crossing" in o["title"])
    # A river needs a bridge: from a typical minor bridge of this DPR to a typical major bridge.
    assert [x["structure"] for x in river["cost"]["options"]] == ["minor bridge", "major bridge"]
    # A stream may take a pipe culvert, priced per number in the BOQ.
    pipe = stream["cost"]["options"][0]
    assert pipe["structure"] == "pipe culvert" and pipe["cost"] == pipe["rate"]
    assert "crore" in river["detail"]
    total = result["summary"]["omission_cost"]
    assert {k: total[k] for k in ("crossings", "low", "high")} == {
        "crossings": 2, "low": river["cost"]["low"] + stream["cost"]["low"], "high": river["cost"]["high"] + stream["cost"]["high"]}
    estimate = result["summary"]["estimate"]["amount"]
    assert total["share_of_estimate_high"] == round(total["high"] / estimate, 4)


def test_no_cost_without_omissions(tmp_path):
    generate(str(tmp_path), seeded=False)
    assert run_review(str(tmp_path))["summary"]["omission_cost"] is None
