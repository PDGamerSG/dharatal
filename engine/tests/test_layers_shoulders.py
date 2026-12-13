"""Superelevation above the desirable minimum radius, paved shoulder width and granular layer thickness."""

import pytest

from dharatal.pipeline import run_review
from dharatal.synth import generate


def _review(folder):
    return run_review(str(folder), particulars={"nh_number": "753B", "lanes": 4, "terrain": "plain_rolling"})


@pytest.fixture(scope="module")
def reviews(tmp_path_factory):
    base = tmp_path_factory.mktemp("pkgs")
    generate(str(base / "seeded"), seed=11)
    generate(str(base / "clean"), seed=11, seeded=False)
    return _review(base / "seeded"), _review(base / "clean")


def _by(result, check):
    return [o for o in result["observations"] if o["check_id"] == check]


def test_superelevation_limited_to_five_percent_on_flat_curves(reviews):
    seeded, clean = reviews
    found = _by(seeded, "GEO-13")
    assert any("Superelevation 6" in o["title"] or "6%" in o["detail"] or "6.0%" in o["detail"] for o in found)
    assert all("400 m" in o["detail"] for o in found)
    assert not _by(clean, "GEO-13")


def test_paved_shoulder_of_four_lane_road(reviews):
    seeded, clean = reviews
    found = _by(seeded, "PAR-04")
    assert len(found) == 1 and "1.5 m" in found[0]["detail"]
    assert found[0]["requirement"]["status"] == "cross_checked"
    assert not _by(clean, "PAR-04")


def test_granular_layers_at_least_150_mm(reviews):
    seeded, clean = reviews
    found = _by(seeded, "PV-02")
    assert len(found) == 1 and "125 mm" in found[0]["detail"]
    assert not _by(seeded, "PV-01") and not _by(clean, "PV-02") and not _by(clean, "PV-01")
