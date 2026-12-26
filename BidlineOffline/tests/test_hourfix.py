"""Labor hours BidLine changed: the new hours are in use, an older estimate says what moved, typed prices stand, and the old hours can come back.
Run: python tests/test_hourfix.py"""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_hours_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, hourfix, server, store  # noqa: E402

FAILS = []
C = server.app.test_client()
R = hourfix.revision()["items"]


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != 200:
        check(f"{method} {url}", False, r.get_data(as_text=True)[:200])
    return r.get_json()


def ln(code, qty, **kw):
    return {"id": code, "code": code, "desc": code, "unit": "EA", "qty": qty, "raw_qty": qty, "method": "manual", "basis": "", "confidence": "high", "alt": [], "trace": [], **kw}


def older(typed=False):
    """A project priced at the old hours, as an earlier BidLine left it."""
    pid = J("post", "/api/projects", {"name": "Older", "kind": "framing", "state": "NJ", "labor": "Open shop"})["id"]
    p = store.load_project(pid)
    p["info"]["labor_hours"] = "old"
    p["takeoff"] = [ln("EL-PANEL", 2, **({"lab_own": 999.0} if typed else {})), ln("EL-RECEP", 40), ln("PART-362-2S", 500)]
    engine.compute(p)
    del p["info"]["labor_hours"]
    store.save_project(p)
    return pid, p


L = store.load_data("labor.json")["assemblies"]
A = engine.assemblies()
check("the shipped hours are the new ones", all(abs(L[c]["hours"] - x["new"]) < 1e-9 and abs(A[c]["lab_hours"] - x["new"]) < 1e-9 for c, x in R.items()))
check("each item keeps its equipment unless the list says otherwise", all(abs(L[c]["other"] - x.get("other", 0)) < 1e-9 for c, x in R.items()))
check("6 in block carries fewer hours than 8 in, and the premium tile ceiling no fewer than the standard one (Dec 24 2026)",
      L["CMU-6"]["hours"] < L["CMU-8"]["hours"] and L["CLG-ACT-HI"]["hours"] >= L["CLG-ACT"]["hours"] - 1e-3 and R["CMU-6"]["old"] == 0.3 and R["CLG-ACT-HI"]["old"] == 0.022)
check("the reference labor price follows the hours", all(abs(A[c]["labor"] / x["new"] - A["EL-DISC"]["labor"] / L["EL-DISC"]["hours"]) < .5 for c, x in R.items() if L[c]["crew"] == [["ELE", 1]]))

pid, was = older()
old_total, unit = was["totals"]["total"], {t["code"]: t["lab_unit"] for t in was["takeoff"]}
check("opening an older estimate changes nothing", J("get", f"/api/projects/{pid}")["totals"]["total"] == old_total)
p = J("put", f"/api/projects/{pid}/takeoff", {"items": was["takeoff"]})
n = p.get("hour_notice")
check("pricing it again says which lines moved", n and [x["code"] for x in n["lines"]] == ["EL-PANEL", "EL-RECEP"], n)
check("the notice's totals are the old and the new estimate", n and abs(n["old_total"] - old_total) < .5 and abs(n["new_total"] - p["totals"]["total"]) < .01 and n["new_total"] < n["old_total"], n)
check("labor drops in proportion to the hours", abs(p["takeoff"][0]["lab_unit"] / unit["EL-PANEL"] - 16 / R["EL-PANEL"]["old"]) < 1e-3)
check("other lines keep their price", p["takeoff"][2]["lab_unit"] == unit["PART-362-2S"])
p = J("put", f"/api/projects/{pid}/labor_hours", {"seen": True})
p = J("put", f"/api/projects/{pid}/takeoff", {"items": p["takeoff"]})
check("a notice that was read stays away", "hour_notice" not in p)
p = J("put", f"/api/projects/{pid}/labor_hours", {"use": "old"})
check("the old hours can be put back", abs(p["totals"]["total"] - old_total) < .01 and "hour_notice" not in p)
p = J("put", f"/api/projects/{pid}/labor_hours", {"use": "new"})
check("and the new ones again", p["totals"]["total"] < old_total)

pid, was = older(typed=True)
p = J("put", f"/api/projects/{pid}/takeoff", {"items": was["takeoff"]})
check("a labor price you typed is not touched or listed", p["takeoff"][0]["lab_unit"] == 999.0 and [x["code"] for x in p["hour_notice"]["lines"]] == ["EL-RECEP"])

pid, was = older()
p = store.load_project(pid)
for t in p["takeoff"]:                  # reading the drawings again rebuilds the lines with no prices on them
    for k in ("lab_unit", "lab_hours", "mat_unit"):
        t.pop(k, None)
engine.compute(p)
check("reading the drawings again gives the notice too", [x["code"] for x in p.get("hour_notice", {}).get("lines", [])] == ["EL-PANEL", "EL-RECEP"])

new = J("post", "/api/projects", {"name": "New", "kind": "framing", "state": "NJ"})["id"]
p = J("put", f"/api/projects/{new}/takeoff", {"items": [{"code": "EL-PANEL", "qty": 1}]})
check("a new estimate has no notice", "hour_notice" not in p and p["takeoff"][0]["lab_hours"] == R["EL-PANEL"]["new"])

# items with equipment in their price: one that keeps it, and one where a crane was added
pid = J("post", "/api/projects", {"name": "Equipment", "kind": "framing", "state": "NJ", "labor": "Open shop"})["id"]
p = store.load_project(pid)
p["info"]["labor_hours"] = "old"
p["takeoff"] = [ln("HV-RTU", 1), ln("EXC-BULK", 1000), ln("PL-GAS", 100)]
engine.compute(p)
was = p["totals"]["total"], [t["total"] for t in p["takeoff"]]
del p["info"]["labor_hours"]
engine.compute(p)
n = p["hour_notice"]
check("equipment is carried right on both sides of the note", [x["code"] for x in n["lines"]] == ["HV-RTU", "EXC-BULK", "PL-GAS"] and abs(n["old_total"] - was[0]) < 1.5, (n["old_total"], was[0]))
check("a crane is in the rooftop unit's price", p["takeoff"][0]["equip_unit"] > 400)
check("hours that were low go up", n["lines"][2]["new_labor"] > n["lines"][2]["old_labor"])

# trade bids
p = store.load_project(new)
p["info"]["labor_hours"] = "old"
store.save_project(p)
bid = J("post", f"/api/projects/{new}/tradewindows/26-electrical", {})["id"]
d = J("get", f"/api/projects/{new}/tradebids/{bid}")
check("a window on the old hours shows them", abs(d["names"]["EL-PANEL"]["hours"] - R["EL-PANEL"]["old"]) < 1e-3)
U = f"/api/projects/{new}/tradebids/{bid}"
d = J("put", U, {"form": {"area_sf": 20000}})
before = d["bid"]["totals"]["total"]
p = store.load_project(new)
b = p["trade_bids"][0]
del p["info"]["labor_hours"], b["labor_rev"]
typed = next(x for x in b["lines"] if x["code"] == "EL-RECEP")
typed["lab"] = typed["lab_unit"] = 50.0
store.save_project(p)
d = J("put", U, {"valid_days": 45})
n = d["bid"].get("hour_notice")
check("an older trade bid says what moved, and leaves the typed price", n and n["name"] == "Electrical" and "EL-RECEP" not in [x["code"] for x in n["lines"]] and next(x for x in d["bid"]["lines"] if x["code"] == "EL-RECEP")["lab_unit"] == 50.0, n)
check("its totals agree", n and abs(n["new_total"] - d["bid"]["totals"]["total"]) < .01 and n["old_total"] > n["new_total"])

# plumbing pipe: worked out per fixture, or typed by size, never both
pid = J("post", "/api/projects", {"name": "Plumbing", "kind": "gc", "state": "NJ", "labor": "Open shop"})["id"]
bid = J("post", f"/api/projects/{pid}/tradewindows/22-plumbing", {})["id"]
U = f"/api/projects/{pid}/tradebids/{bid}"
qty = lambda d: {x["code"]: x["qty"] for x in d["bid"]["lines"]}
q1 = qty(J("put", U, {"form": {"pl_wc": 4, "pl_wc_wall": 6}}))
q2 = qty(J("put", U, {"form": {"pl_wc": 4, "pl_wc_wall": 6, "pl_cu34": 300, "pl_pvc4": 200}}))
check("wall-hung water closets carry pipe like the others", q1["PL-DW"] / 10 == int(q1["PL-DW"] / 10) and q1["PL-SAN"] > 0 and q1["PL-DW"] >= 200, q1)
check("pipe typed by size replaces the pipe per fixture", not q2.get("PL-DW") and not q2.get("PL-SAN") and q2["PL-CU34"] == 300 and q2["PL-PVC4"] == 200, q2)

# retaining wall and site projects start on the old hours
for kind in ("walls", "shoring", "earthwork"):
    w = J("post", "/api/projects", {"name": "Wall", "kind": kind, "state": "NJ", "labor": "Open shop"})["id"]
    p = J("put", f"/api/projects/{w}/takeoff", {"items": [{"code": "EXC-BULK", "qty": 900}, {"code": "FORM-LINER", "qty": 2000}]})
    check(f"{kind} projects start on the old hours", all(abs(t["lab_hours"] - R[t["code"]]["old"]) < 1e-3 for t in p["takeoff"]) and "hour_notice" not in p, p["takeoff"])
old_total = p["totals"]["total"]
p = J("put", f"/api/projects/{w}/labor_hours", {"use": "new"})
n = p.get("hour_notice")
check("one step puts it on the new hours and says what moved", n and p["totals"]["total"] < old_total and abs(n["old_total"] - old_total) < .5 and abs(n["new_total"] - p["totals"]["total"]) < .01, n)
p = J("put", f"/api/projects/{w}/labor_hours", {"use": "old", "seen": True})
check("and back again", abs(p["totals"]["total"] - old_total) < .01 and "hour_notice" not in p)
g = J("post", "/api/projects", {"name": "GC", "kind": "gc", "state": "NJ", "labor": "Open shop"})["id"]
J("put", f"/api/projects/{g}/labor_hours", {"use": "old"})
old_total = J("put", f"/api/projects/{g}/takeoff", {"items": [{"code": "EXC-BULK", "qty": 900}]})["totals"]["total"]
p = J("put", f"/api/projects/{g}/labor_hours", {"use": "new"})
n = p.get("hour_notice")
check("a general contractor's note has the subcontractors' markup in the new total only", n and n["sub"] > 0 and abs(n["old_total"] - old_total) < .5 and abs(n["new_total"] - p["totals"]["total"]) < .01, (n, old_total))
check("a subcontractor's own bid starts on the new hours", not hourfix.uses_old({"kind": "walls", "bid_trade": "26-electrical"}))

# any project, a new one too, goes to the old hours and back, and the subcontractors' percent goes with the new hours
for typed in (None, 15):
    g = J("post", "/api/projects", {"name": "New GC", "kind": "gc", "state": "NJ", "labor": "Open shop", **({"markup_sub": typed} if typed else {})})["id"]
    new = J("put", f"/api/projects/{g}/takeoff", {"items": [{"code": "EXC-BULK", "qty": 900}, {"code": "PL-WC", "qty": 4}]})["totals"]
    o = J("put", f"/api/projects/{g}/labor_hours", {"use": "old"})
    o = J("put", f"/api/projects/{g}/labor_hours", {"use": "old"})
    check("a new project goes to the old hours without the subcontractors' markup", new["sub"] > 0 and o["totals"]["sub"] == 0 and o["takeoff"][0]["lab_hours"] > .1 and "markup_sub" not in o["info"], o["totals"])
    n = J("put", f"/api/projects/{g}/labor_hours", {"use": "new"})
    check("and back to the same price and percent", abs(n["totals"]["total"] - new["total"]) < .01 and n["info"].get("markup_sub") == typed and n["totals"]["sub_pct"] == (typed or 21), n["totals"])
row = next(x for x in J("get", "/api/projects") if x["id"] == g)
check("the project list shows the takeoff's total until the project's own window has one", abs(row["total"] - n["totals"]["total"]) < .01, row)

print("all passed" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
