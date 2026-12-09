from dharatal import llm


def test_language_model_wording_cannot_add_numbers():
    obs = {
        "title": "Radius 180 m at 9+250 is below the absolute minimum of 250 m",
        "detail": "Radius 180 m.",
        "severity": "critical",
        "requirement": {"ref": "IRC:SP:84-2019, Table 2.6", "text": "absolute 250 m"},
        "action": "Redesign the curve.",
        "evidence": [],
    }
    assert llm.verify("The radius of 180 m at 9+250 is below the 250 m minimum.", obs)[0] is True
    assert llm.verify("The radius of 180 m is below 250 m and should be 400 m.", obs)[0] is False
