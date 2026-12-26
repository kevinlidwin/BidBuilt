"""Starter items for what a remodel takes out: they exist, price, carry their label and follow size, and their debris is hauled.
Run: python tests/test_removal.py"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_removal_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, server, store  # noqa: E402

FAILS = []
C = server.app.test_client()
A = engine.assemblies()
UNITS = {"DEMO-STEEL": "LB", "DEMO-STAIRWD": "EA", "DEMO-STAIRST": "EA", "DEMO-STAIRCO": "EA", "DEMO-RAIL": "LF", "PL-PIPEDEMO2": "LF", "PL-PIPEDEMO4": "LF", "PL-PIPEDEMO8": "LF",
         "PL-PIPEDEMO12": "LF", "HV-DIFFDEMO": "EA", "HV-INSDEMO": "LF", "LT-DEMO": "EA", "EL-CONDDEMO": "LF", "EL-TRAYDEMO": "LF"}


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


check("every removal item is there, with the unit the building modeler measures", all(c in A and A[c]["unit"] == u for c, u in UNITS.items()))
check("each says it is a starter price", all(A[c].get("starter") and "assumption" in A[c]["basis"] for c in UNITS))
p = store.new_project({"name": "x", "kind": "gc", "state": "NJ", "labor": "Open shop"})
p["takeoff"] = [{"id": c, "code": c, "desc": A[c]["desc"], "unit": u, "qty": 100, "raw_qty": 100, "method": "manual", "basis": "", "confidence": "high", "alt": [], "trace": []} for c, u in UNITS.items()]
engine.compute(p)
U = {t["code"]: t["mat_unit"] + t["lab_unit"] for t in p["takeoff"]}
check("each has a price", all(v > 0 for v in U.values()), U)
check("bigger pipe costs more to take out", U["PL-PIPEDEMO2"] < U["PL-PIPEDEMO4"] < U["PL-PIPEDEMO8"] < U["PL-PIPEDEMO12"], U)
check("a wood stair costs less to take out than steel, and steel less than concrete", U["DEMO-STAIRWD"] < U["DEMO-STAIRST"] < U["DEMO-STAIRCO"], U)

pid = C.post("/api/projects", json={"name": "Remodel", "kind": "gc", "state": "NJ", "labor": "Open shop"}).get_json()["id"]
bid = C.post(f"/api/projects/{pid}/tradewindows/02-demo", json={}).get_json()["id"]
b = C.put(f"/api/projects/{pid}/tradebids/{bid}", json={"form": {"demo_steel": 4000, "demo_stairwd": 14, "demo_rail": 20}}).get_json()["bid"]
Q = {x["code"]: x["qty"] for x in b["lines"] if x["qty"]}
check("the demolition window prices them and hauls their weight", Q.get("DEMO-STEEL") == 4000 and Q.get("DEMO-STAIRWD") == 14 and abs(Q.get("DEBRIS-HAUL", 0) - (4000 + 14 * 30 + 20 * 12) / 2000) < .02, Q)

print("\n" + ("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
sys.exit(1 if FAILS else 0)
