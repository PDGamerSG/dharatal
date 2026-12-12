import pytest

from dharatal.benchmark import score
from dharatal.pipeline import run_review
from dharatal.synth import generate


@pytest.fixture(scope="module")
def clean(tmp_path_factory):
    folder = tmp_path_factory.mktemp("clean")
    generate(str(folder), seeded=False)
    return run_review(str(folder))


@pytest.fixture(scope="module")
def seeded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("seeded")
    truth = generate(str(folder), seeded=True)["errors"]
    return truth, run_review(str(folder))


def test_clean_package_raises_nothing(clean):
    assert [o["title"] for o in clean["observations"]] == []


def test_every_document_is_recognised(clean):
    kinds = {d["kind"] for d in clean["documents"]}
    assert {"schedule_a", "schedule_b", "schedule_c", "schedule_d", "main_report", "cost_estimate", "curve_report", "alignment"} <= kinds
    assert clean["coverage"]["tables_understood"] == clean["coverage"]["tables"]


def test_every_seeded_error_is_found(seeded):
    truth, result = seeded
    assert {"S37", "S38", "S39"} <= {error["id"] for error in truth}
    s = score(truth, result["observations"])
    missed = [r["id"] for r in s["rows"] if not r["detected"]]
    assert missed == []
    assert s["evidence_located"] == s["seeded"]


def test_every_observation_is_traceable(seeded):
    _, result = seeded
    for o in result["observations"]:
        assert o["severity"] in ("critical", "major", "minor", "advisory")
        assert o["evidence"], o["title"]
        assert o["requirement"]["ref"] and o["requirement"]["text"]
        assert o["action"]
        assert o["status"] == "pending_review"
        assert "For review by the officer" in o["note"]
        for e in o["evidence"]:
            assert e["doc_name"] or e["kind"] == "ground" or e["label"].startswith("Files")


def test_observation_ids_are_stable_across_runs(seeded, tmp_path):
    _, first = seeded
    generate(str(tmp_path), seeded=True)
    second = run_review(str(tmp_path))
    assert [o["id"] for o in first["observations"]] == [o["id"] for o in second["observations"]]


def test_ground_checks_report_what_they_tested(seeded):
    _, result = seeded
    statuses = {c["status"] for c in result["crossings"]}
    assert "provided" in statuses and "missing" in statuses
    water = next(c for c in result["checks"] if c["check_id"] == "GT-01")
    assert water["examined"] >= 5 and water["flagged"] == 2


def test_ground_checks_are_skipped_without_alignment(tmp_path):
    generate(str(tmp_path), seeded=False)
    (tmp_path / "Alignment.kml").unlink()
    result = run_review(str(tmp_path))
    gt = [c for c in result["checks"] if c["check_id"].startswith("GT-")]
    assert all(c["skipped_reason"] for c in gt)
    assert any(o["check_id"] == "CP-01" and "alignment" in o["title"].lower() for o in result["observations"])
