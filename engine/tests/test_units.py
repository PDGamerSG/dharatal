from dharatal.chainage import format_chainage, parse_chainage, parse_chainage_range, parse_number
from dharatal.checks.code import safe_eval
from dharatal.extract.lexicon import lexicon
from dharatal.extract.tables import parse_span
from dharatal.geo.alignment import Alignment, stitch
import pytest


def test_chainage_forms():
    assert parse_chainage("45+200") == 45200
    assert parse_chainage("Km 45+200.5") == 45200.5
    assert parse_chainage("45.2") == 45200
    assert parse_chainage("45200") == 45200
    assert parse_chainage("1250", plain_unit="m") == 1250
    assert parse_chainage("") is None
    assert parse_chainage_range("12+300 to 14+850") == (12300, 14850)
    assert format_chainage(45200) == "45+200"
    assert format_chainage(7) == "0+007"


def test_numbers_with_indian_grouping():
    assert parse_number("1,23,456.50") == 123456.5
    assert parse_number("7.0 m") == 7.0
    assert parse_number("-") is None


def test_span_arrangements():
    assert parse_span("3 x 25.0")["span_total_m"] == 75
    box = parse_span("1 x 6.0 x 4.0")
    assert (box["n_spans"], box["span_m"], box["cell_height_m"]) == (1, 6.0, 4.0)
    assert parse_span("2 x 1.2 m dia")["pipe_dia_m"] == 1.2


def test_header_roles():
    lex = lexicon()
    assert lex.role_of("Design Chainage From (km)") == "ch_from"
    assert lex.role_of("Design Chainage To (km)") == "ch_to"
    assert lex.role_of("Design Chainage (km)") == "chainage"
    assert lex.role_of("Existing Chainage (km)") == "chainage"
    assert lex.role_of("Type of Structure Foundation") == "structure_part"
    assert lex.role_of("Profile Curve Length") == "curve_length"
    assert lex.role_of("Type of Structure") == "structure_type"
    assert lex.role_of("Span Arrangement (m)") == "span"
    assert lex.role_of("Total Length (m)") == "structure_length"
    assert lex.role_of("Rate (Rs.)") == "rate"
    assert lex.role_of("Remarks: separate") == "remarks"
    assert lex.role_of("Sl No") == "sl"


def test_structure_names():
    lex = lexicon()
    assert lex.structure_type("Light Vehicular Underpass (LVUP)") == "lvup"
    assert lex.structure_type("LVUPs") == "lvup"
    assert lex.structure_type("Minor Bridge") == "minor_bridge"
    assert lex.structure_type("RCC Box Culvert") == "box_culvert"
    assert lex.family("svup") == "underpass"


def test_rule_expressions_are_sandboxed():
    assert safe_eval("radius >= 250", {"radius": 300}) is True
    assert safe_eval("abs(gradient) <= 3.3", {"gradient": -4.0}) is False
    assert safe_eval("lateral_clearance >= (20 if type == 'vup' else 12)", {"lateral_clearance": 12, "type": "lvup"}) is True
    with pytest.raises(ValueError):
        safe_eval("__import__('os').system('true')", {})
    with pytest.raises(ValueError):
        safe_eval("radius.__class__", {"radius": 1})


def test_alignment_chainage_and_crossing():
    # A straight east-west line about 11.1 km long at the equator.
    al = Alignment(points=[(0.0, 0.0), (0.05, 0.0), (0.1, 0.0)])
    assert 11000 < al.length_m < 11200
    ch, off = al.locate(0.05, 0.001)
    assert abs(ch - al.length_m / 2) < 5 and 100 < off < 120
    hits = al.crossings([(0.025, -0.01), (0.025, 0.01)])
    assert len(hits) == 1 and abs(hits[0]["chainage"] - al.length_m / 4) < 5 and hits[0]["angle"] > 85
    assert al.crossings([(0.2, -0.01), (0.2, 0.01)]) == []


def test_stitch_joins_pieces_in_either_direction():
    chain = stitch([[(0, 0), (1, 0)], [(2, 0), (1, 0)], [(2, 0), (3, 0)]])
    assert chain == [(0, 0), (1, 0), (2, 0), (3, 0)]
