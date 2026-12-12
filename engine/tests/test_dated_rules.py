from dharatal.checks.code import in_force_from, load_rules, not_in_force
from dharatal.extract.narrative import dpr_date
from dharatal.models import Document, Page
from dharatal.pipeline import run_review
from dharatal.synth import generate


def test_rules_are_in_force_from_their_code_edition():
    sp84 = {"clause": {"code": "IRC:SP:84-2019"}}
    both = {"clause": {"code": "IRC:SP:73-2018 / IRC:SP:84-2019"}}
    assert in_force_from(sp84) == "2019-01-01" and in_force_from(both) == "2018-01-01"
    assert in_force_from({"clause": {"code": "Design basis of the DPR"}}) is None
    assert not_in_force(sp84, "2019-06-01") is None and not_in_force(sp84, None) is None
    assert "issued in 2019" in not_in_force(sp84, "2018-11-01")
    dated = {"clause": {"code": "MoRTH circular"}, "in_force": {"from": "2024-04-01", "to": "2025-03-31"}}
    assert "applies from 2024-04-01" in not_in_force(dated, "2024-03-31")
    assert "replaced on 2025-03-31" in not_in_force(dated, "2025-06-01")
    assert not_in_force(dated, "2024-12-01") is None
    assert all(in_force_from(r) or r["clause"]["code"].startswith("Design basis") for r in load_rules()["rules"])


def test_dpr_date_is_read_from_the_cover_only():
    doc = Document(id="m", name="Main Report.pdf", path="", format="pdf", kind="main_report",
                   pages=[Page(number=1, text="Detailed Project Report\nFinal DPR\nDecember 2025"), Page(number=2, text="")])
    assert dpr_date([doc]) == ("2025-12-01", "Main Report.pdf, page 1")
    doc.pages = [Page(number=1, text="Volume I"), Page(number=2, text=""), Page(number=3, text="Survey in March 2019")]
    assert dpr_date([doc]) is None


def test_an_older_dpr_is_not_held_to_a_later_code(tmp_path):
    generate(str(tmp_path), seeded=True)
    today = run_review(str(tmp_path))
    old = run_review(str(tmp_path), particulars={"dpr_date": "2017-06-01"})
    runs = {c["check_id"]: c for c in old["checks"]}
    assert "issued in 2019" in (runs["GEO-01"]["skipped_reason"] or "")
    sp84 = {r["id"] for r in load_rules()["rules"] if r["clause"]["code"] == "IRC:SP:84-2019"}
    assert any(o["check_id"] in sp84 for o in today["observations"])
    assert not any(o["check_id"] in sp84 for o in old["observations"])
