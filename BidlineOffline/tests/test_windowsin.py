"""The trade windows in the project's own estimate (windowsin.py), and Finish the estimate on a project without plans."""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp()
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import billing, clientpack, engine, finish, store, tradebid, windowsin  # noqa: E402

FAILS = []


def check(name, ok, detail=""):
    print(("PASS  " if ok else "FAIL  ") + name + ("" if ok else f"  | {detail}"))
    if not ok:
        FAILS.append(name)


def school(**k):
    p = store.new_project({"name": "School", "kind": "building", "sub_type": "school", "location": "Paterson, NJ", "gsf": 42000, **k})
    engine.compute(p)
    return p


def window(p, tid, **d):
    b = tradebid.window(p, tid)
    tradebid.apply_form(p, b, {})
    tradebid.update(p, b, d)
    tradebid.reprice(p, b)
    return b


def subs(p):
    """What the project's lines come to with the sales tax and the subcontractors' markup, before the contractor's own markups."""
    t, tax = 0.0, 1 + p["info"]["markup_tax"] / 100
    for x in p["takeoff"]:
        m, l = x["qty"] * x["mat_exact"] * tax, x["qty"] * x["lab_exact"]
        t += m * (1 + .21 * x["subbed"][0]) + l * (1 + .21 * x["subbed"][1])
    return t


near = lambda a, b, tol=.0015: abs(a - b) <= tol * abs(b)
p = school()
check("a school without plans starts Finish the estimate as a whole building", finish.kind_of(p) == "building", finish.kind_of(p))
check("a house as a house and a fit-out as a fit-out", [finish.kind_of(school(sub_type=t)) for t in ("house", "interior", "industrial")] == ["house", "fitout", "shed"])
check("a project with no window has nothing to put in", windowsin.state(p) is None)
L = {x["code"]: x for x in finish.lines(p)}
check("with nothing drawn, the walls between the rooms and the outside walls go by rule", all(L[c]["on"] and L[c]["qty"] > 1000 and "nothing is drawn yet" in L[c]["how"] for c in ("PART-362-2S", "CFMF-WALL", "BRICK-VEN", "INS-BATT"))
      and L["PNT-WALL"]["qty"] > 1000 and len(L) == len(finish.lines(p)), {c: L.get(c) for c in ("PART-362-2S", "BRICK-VEN")})
check("a school has a room for each 400 SF, an office for each 180", finish.figures(p, "building")["rooms"]["value"] == 105 and finish.figures(school(sub_type="office"), "building")["rooms"]["value"] == 234)
q = school(sub_type="house", gsf=2400)
L = {x["code"]: x for x in finish.lines(q)}
check("a house gets studs, siding, insulation and wall board", all(L[c]["on"] and L[c]["qty"] > 1000 for c in ("WD-WALL-2X6", "WD-WALL-2X4", "VINYL-SIDING", "INS-BATT", "DRY-WOOD", "PNT-WALL-RES")) and L["DRY-WOOD"]["qty"] > 6000)
q["takeoff"].append({"id": "BM-1", "code": "PART-362-2S", "desc": "Partition", "unit": "SF", "qty": 900, "bim": "model"})
check("and none of them once a model is drawn", not {"WD-WALL-2X6", "VINYL-SIDING"} & {x["code"] for x in finish.lines(q)})
h, e = window(p, "23-hvac"), window(p, "26-electrical")
s = windowsin.state(p)
check("priced windows are offered, and the client package says they are missing", [x["id"] for x in s["out"]] == ["23-hvac", "26-electrical"] and not s["in"] and not s["out"][0]["other"]
      and any(l == "fix" and "not in this estimate: HVAC" in t for l, t in clientpack.checks(p)), (s, clientpack.checks(p)))
r = windowsin.put(p)
engine.compute(p)
check("in the estimate the windows come to their bid prices", r["put"] == ["HVAC", "Electrical"] and near(subs(p), h["totals"]["total"] + e["totals"]["total"]), (subs(p), h["totals"]["total"], e["totals"]["total"]))
check("as plain lines with their crews, so the client's files keep hours", all(x.get("lab_hours") for x in p["takeoff"] if x["code"] in ("LT-TROFFER", "HV-DUCT")) and clientpack.data(p)["total"] > 0)
check("the windows don't read their own lines back as quantities from the drawings", not tradebid.quantities(p, "23-hvac") and not tradebid.stale(p, h))
check("and the client package has nothing to say about them", not windowsin.checks(p), windowsin.checks(p))
n = len(p["takeoff"])
windowsin.put(p)
engine.compute(p)
check("putting them in again adds nothing twice", len(p["takeoff"]) == n)
L = finish.lines(p)
check("Finish the estimate leaves those trades to the windows", all(not x["on"] and "window" in x["how"] for x in L if x["trade"] in ("23-hvac", "26-electrical")) and any(x["on"] for x in L if x["trade"] == "09-drywall"))
finish.apply(p, {"kind": "building", "lines": {x["code"]: {"on": x["on"], "qty": x["qty"]} for x in L}})
engine.compute(p)
check("and adds no line of them", not [x["code"] for x in p["takeoff"] if x.get("trade_form") == finish.FORM and x["trade"] in ("23-hvac", "26-electrical")])
windowsin.take(p, ["26-electrical"])
engine.compute(p)
check("a window taken out gives the trade back to Finish the estimate", windowsin.held(p) == {"23-hvac"} and any(x["trade"] == "26-electrical" and x.get("trade_form") == finish.FORM for x in p["takeoff"]))
check("then the estimate prices it from its own lines, which is said and is no fault", [x["other"] for x in windowsin.state(p)["out"]] == [True] and [l for l, _ in windowsin.checks(p)] == ["look"], windowsin.checks(p))
check("and the window keeps everything", e["totals"]["total"] > 0 and e["lines"])

# typed prices, other markups, a lump sum
p = school()
b = window(p, "23-hvac", markups={"overhead": 15, "profit": 5, "bond": 1, "cont": 3}, labor="Open shop")
x = next(x for x in b["lines"] if x["code"] == "HV-DUCT")
tradebid.update(p, b, {"lines": [{"id": x["id"], "mat": 4.25, "lab": 7.5}]})
tradebid.reprice(p, b)
windowsin.put(p)
engine.compute(p)
check("a window with its own prices and markups goes in at its bid price", near(subs(p), b["totals"]["total"]), (subs(p), b["totals"]["total"]))
tradebid.update(p, b, {"lines": [{"id": x["id"], "qty": 1000}]})
tradebid.reprice(p, b)
check("a change in the window afterwards is told", [y["id"] for y in windowsin.state(p)["changed"]] == ["23-hvac"] and "Changed in the trade window" in windowsin.checks(p)[0][1])
tradebid.update(p, b, {"lump": 1500000})
tradebid.reprice(p, b)
windowsin.put(p)
engine.compute(p)
check("a lump sum goes in as the lump sum", near(subs(p), 1500000) and not windowsin.state(p)["changed"], subs(p))
p = school()
g = window(p, "01-general")
windowsin.put(p)
engine.compute(p)
check("general requirements carry no subcontractor's markup", near(subs(p), g["totals"]["total"] / 1.21), (subs(p), g["totals"]["total"]))
# a window opened after Finish the estimate starts from that page's lines
p = school()
finish.apply(p, {"kind": "building", "lines": {}})
engine.compute(p)
b = tradebid.window(p, "23-hvac")
n = {x["code"]: x["qty"] for x in b["lines"]}
whole = p["totals"]["total"]
windowsin.put(p)
engine.compute(p)
check("lines the window took from Finish the estimate move over with it", n and {x["code"]: x["qty"] for x in p["takeoff"] if x.get("window")} == n and near(p["totals"]["total"], whole), (n, whole, p["totals"]["total"]))
check("and the window does not call its quantities out of date", not tradebid.stale(p, b) and not windowsin.state(p)["changed"])
windowsin.put(p)
check("nor lose them when it is put in again", {x["code"]: x["qty"] for x in p["takeoff"] if x.get("window")} == n)
windowsin.take(p)
engine.compute(p)
check("taken out, the page has its lines back", not tradebid.stale(p, b) and near(p["totals"]["total"], whole))
# a quantity read from the drawings is in the takeoff already
p = school()
p["takeoff"].append({"id": "T1", "code": "HV-DIFF", "desc": "Diffuser with flex runout", "unit": "EA", "qty": 30, "raw_qty": 30, "method": "symbol", "basis": "", "confidence": "high", "corr_factor": 1.0, "corr_n": 0,
                     "alt": [], "mat_unit": 0.0, "lab_unit": 0.0})
engine.compute(p)
b = tradebid.window(p, "23-hvac")
b["lines"].append(tradebid._line("manual", "HV-UH", "Unit heater", "EA", 4))
tradebid.reprice(p, b)
r = windowsin.put(p)
engine.compute(p)
check("a quantity from the drawings is not put in a second time", [(x["code"], x["qty"]) for x in p["takeoff"]] == [("HV-DIFF", 30), ("HV-UH", 4)] and "already" in " ".join(r["said"]), (r, p["takeoff"]))
# what the proposal calls the work, and how long it takes
p = school()
finish.apply(p, {"kind": "building", "lines": {}})
engine.compute(p)
D = billing.proposal_defaults(p)
wk = finish.figures(p, "building", None)["weeks"]["value"]
check("a school's proposal names a school and the weeks its size asks for", billing.estimate_basis(p)["scope"] == "School at Paterson, NJ, 42,000 SF, as itemized in the estimate."
      and D["schedule"].startswith("Start on notice to proceed; about ") and str(int(-(-wk // 1))) in D["schedule"] and wk > 40, (billing.estimate_basis(p)["scope"], D["schedule"], wk))
g = tradebid.trades.trade("01-general")
check("the general requirements window starts on the same weeks", tradebid.starts(p, g)["weeks"] == int(-(-wk // 1)), tradebid.starts(p, g))
p["info"].update(duration_weeks=70, start_date="2027-04-05", start_set=True)
D = billing.proposal_defaults(p)
check("a typed start and length are used as typed", "April 5, 2027" in D["schedule"] and "about 70 weeks" in D["schedule"] and tradebid.starts(p, g)["weeks"] == 70, D["schedule"])
q = store.new_project({"name": "Suite", "kind": "building", "sub_type": "interior", "location": "Paterson, NJ", "gsf": 2000})
check("an interior fit-out is still called one", billing.estimate_basis(q)["scope"].startswith("Interior fit-out at"), billing.estimate_basis(q)["scope"])
print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
