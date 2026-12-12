"""Numbers, plurals and dates read the way an Indian reviewer writes them."""

from dharatal.checks.base import fmt, indian, plural
from dharatal.export.dates import review_day


def test_indian_grouping():
    assert indian(999) == "999"
    assert indian(123456) == "1,23,456"
    assert indian(5209040285) == "5,20,90,40,285"
    assert indian(-1234567) == "-12,34,567"
    assert fmt(1026150.5) == "10,26,150.50"
    assert fmt(23.511, 4) == "23.5110"


def test_plurals():
    assert plural(1, "row") == "1 row"
    assert plural(2, "row") == "2 rows"
    assert plural(1, "broken reference", "broken references") == "1 broken reference"


def test_review_day_is_the_day_in_india():
    # 23:34 UTC on 12 December is 05:04 IST on 13 December.
    assert review_day("2026-12-12T23:34:31Z") == "13 Dec 2026"
    assert review_day("2026-12-12T10:00:00Z") == "12 Dec 2026"
    assert review_day(None) == "-"


def test_nh_number_is_normalised():
    from dharatal.api.app import normal_nh

    assert normal_nh("NH-753B") == "753B"
    assert normal_nh("nh 48") == "48"
    assert normal_nh("N.H. 44") == "44"
    assert normal_nh("753b") == "753B"


def test_chainage_rounds_carries_and_keeps_the_sign():
    from dharatal.chainage import format_chainage

    assert format_chainage(45999.996) == "46+000"
    assert format_chainage(-200) == "-0+200"
    assert format_chainage(0) == "0+000"
