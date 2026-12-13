"""Arithmetic errors carry the rupees by which they move the estimate."""

from dharatal.export.note import paragraphs
from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_boq_errors_say_how_much_they_move_the_estimate(tmp_path):
    generate(str(tmp_path), seed=7)
    result = run_review(str(tmp_path))
    by = {o["check_id"]: o for o in result["observations"] if o.get("impact")}
    ar04 = by["AR-04"]
    # Seed S04 raised the WMM amount by 10%: the overstatement is a tenth of quantity x rate.
    assert ar04["impact"]["amount"] > 0
    assert abs(ar04["impact"]["amount"] - 0.1 * 69_64_95_240) < 1000
    assert by["AR-05"]["impact"]["amount"] > 0


def test_the_note_states_the_net_effect_of_standing_errors():
    obs = [
        {"id": "a", "check_id": "AR-04", "severity": "major", "title": "A", "chainage": None, "status": "accepted",
         "impact": {"amount": 2_50_00_000.0, "how": "x"}},
        {"id": "b", "check_id": "AR-05", "severity": "major", "title": "B", "chainage": None, "status": "rejected",
         "impact": {"amount": 9_00_00_000.0, "how": "x"}},
    ]
    result = {
        "generated_at": "2026-12-10T00:00:00Z", "project": {"nh_number": "753B"},
        "coverage": {"files": 8, "pdf_pages": 40, "pdf_pages_read": 40, "sheets": 6, "checks_run": 49, "items_examined": 1400},
        "observations": obs,
    }
    text = "\n".join(t for _, t in paragraphs(result, {"revision": 1, "label": "R1"}, {"name": "P", "particulars": {}}))
    assert "1 arithmetic error that stands overstates the estimate by Rs 2.50 crore." in text
