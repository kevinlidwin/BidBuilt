"""Importer pieces that read real supplier files: headings, dates, lead times, matching."""
import os, sys, tempfile, datetime
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp(prefix="bl_mlimp_"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import ml

def test_columns_price():
    c = ml._columns(["Line", "Item Description", "UOM", "Net Unit $", "Qty Ordered", "Job State", "Invoice Date", "PO #"], "price")
    assert c["desc"] == "Item Description" and c["cost"] == "Net Unit $" and c["unit"] == "UOM"
    assert c["qty"] == "Qty Ordered" and c["state"] == "Job State" and c["date"] == "Invoice Date"

def test_columns_not_cost():
    c = ml._columns(["Vendor Item", "UOM", "Unit Price($)", "Quantity"], "price")
    assert c["cost"] == "Unit Price($)" and c["unit"] == "UOM"

def test_iso_date():
    assert ml._iso_date("2025-03-04") == "2025-03-04"
    assert ml._iso_date("3/4/2025") == "2025-03-04"
    assert ml._iso_date("3/4/25") == "2025-03-04"
    assert ml._iso_date(datetime.datetime(2025, 3, 4)) == "2025-03-04"

def test_weeks():
    assert ml._weeks("12-14 wks") == 13
    assert ml._weeks("STOCK") == 0
    assert ml._weeks("TBD") is None
    assert abs(ml._weeks("21 days") - 3) < 1e-9

def test_matcher():
    m = ml.Matcher()
    for text, key in [("GWB 5/8 TYPE X 4X12", "gwb_58x"), ('3-5/8" 20GA STUD', "stud_362"),
                      ("PANELBOARD 225A", "panel_225"), ("epoxy rebar #5", "rebar_epoxy"),
                      ("REBAR FABRICATED", "rebar"), ("lean concrete", "conc_lean")]:
        assert m.match(text)[0] == key, text
    for text in ["TEMP FENCE RENTAL 6FT / MO", "ELEVATOR CAB INTERIOR ALLOWANCE", "TPO ROOF MEMBRANE 60 MIL"]:
        assert m.match(text)[0] is None, text
    for k, v in ml.model_catalog().items():
        assert m.match(v["desc"])[0] == k
    # the trade estimators' starter bundles are never picked for a quote line on their own
    for k, v in ml.catalog().items():
        if v.get("starter"):
            assert not str(m.match(v["desc"])[0] or "").startswith("tr_"), k

if __name__ == "__main__":
    n = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn(); print("PASS", name); n += 1
    print(n, "passed")
