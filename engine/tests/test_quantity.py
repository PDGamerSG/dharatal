from dharatal.checks import quantity
from dharatal.checks.base import ReviewContext
from dharatal.models import Record, Source


def test_layer_families():
    assert quantity.family("Dense Bituminous Macadam (DBM), 95 mm thick") == "DBM"
    assert quantity.family("Bituminous Macadam 50 mm") == "BM"
    assert quantity.family("Bituminous Concrete (BC), 40 mm thick") == "BC"
    assert quantity.family("Granular Sub-Base (GSB), 200 mm thick") == "GSB"
    assert quantity.family("Wet Mix Macadam") == "WMM"
    assert quantity.family("Tack coat") is None


def _rec(kind, rid, **attrs):
    src = Source(doc_id="d", doc_name="d.xlsx", page=None, sheet="BOQ", cell=None, table=1, row=1, bbox=None, caption="")
    return Record(id=rid, kind=kind, doc_id="d", doc_name="d.xlsx", doc_kind="cost_estimate", table=1, row=1,
                  attrs=attrs, sources={k: src for k in attrs} | {"_row": src})


def _ctx(records, lanes=4, length=10_000.0):
    return ReviewContext(docs=[], records=records, particulars={"lanes": lanes, "start_chainage_m": 0.0, "end_chainage_m": length})


def test_take_off_is_silent_when_consistent_and_flags_a_short_layer():
    area = 10_000 * 18.0
    layers = [_rec("layer", "l1", layer="BC", thickness=40), _rec("layer", "l2", layer="DBM", thickness=95)]
    boq = [
        _rec("boq", "b1", description="Bituminous Concrete (BC), 40 mm thick", unit="cum", quantity=area * 0.04),
        _rec("boq", "b2", description="Dense Bituminous Macadam (DBM), 95 mm thick", unit="cum", quantity=area * 0.095),
        _rec("boq", "b3", description="Dismantling of existing bituminous concrete", unit="cum", quantity=10.0),
    ]
    ctx = _ctx(layers + boq)
    for check in quantity.ALL:
        check(ctx)
    assert ctx.observations == []
    assert [t["width_m"] for t in quantity.summary(ctx)] == [18.0, 18.0]

    boq[1].attrs["quantity"] = area * 0.095 * 0.8
    boq[0].attrs["description"] = "Bituminous Concrete (BC), 50 mm thick"
    ctx = _ctx(layers + boq)
    for check in quantity.ALL:
        check(ctx)
    assert sorted(o.check_id for o in ctx.observations) == ["QT-01", "QT-02"]


def test_paved_width_out_of_range():
    boq = [_rec("boq", "b1", description="Bituminous Concrete (BC), 40 mm thick", unit="cum", quantity=10_000 * 6.0 * 0.04)]
    ctx = _ctx(boq)
    quantity.paved_width(ctx)
    assert [o.check_id for o in ctx.observations] == ["QT-04"]
