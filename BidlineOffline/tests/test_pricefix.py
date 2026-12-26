"""Starter prices BidLine changed: the new ones are in use, an older estimate says what moved, typed prices and the user's own records stand, and the old prices can come back.
Run: python tests/test_pricefix.py"""
import os, re, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_prices_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import engine, hourfix, ml, pricefix, server, store  # noqa: E402

FAILS = []
C = server.app.test_client()
R = pricefix.revision()["items"]
A = engine.assemblies()
CODES = list(R)


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != 200:
        check(f"{method} {url}", False, r.get_data(as_text=True)[:200])
    return r.get_json()


def ln(code, qty=100, **kw):
    return {"id": code, "code": code, "desc": A[code]["desc"], "unit": A[code]["unit"], "qty": qty, "raw_qty": qty, "method": "manual", "basis": "", "confidence": "high", "alt": [], "trace": [], **kw}


def priced(info, codes=CODES, **kw):
    p = store.new_project({"name": "x", "kind": "gc", "state": "NJ", "labor": "Open shop", **info})
    p["takeoff"] = [ln(c, **kw) for c in codes]
    engine.compute(p)
    return p


def units(p):
    return {t["code"]: (t["mat_unit"], t["lab_unit"]) for t in p["takeoff"]}


L = store.load_data("labor.json")["assemblies"]
HRS = {c: x for c, x in R.items() if "hours" in x}
check("the shipped hours are the new ones", all(abs(L[c]["hours"] - x["hours"]) < 1e-9 for c, x in HRS.items()))
check("the tasks add up to the hours", all(abs(sum(map(float, re.findall(r"\d+\.\d+", x["tasks"]))) - x["hours"]) < 1e-9 for x in HRS.values()))
check("the hours list and the price list agree", all(hourfix.revision()["items"][c]["new"] == x["hours"] for c, x in HRS.items() if c in hourfix.revision()["items"]))

now, old = priced({}), priced({"starter_prices": "old"})
un, uo = units(now), units(old)
up = {"HV-DUCT", "CMU-8", "CMU-12", "PART-362-2S", "PART-600-2S", "PART-362-1S", "FLR-LVT"}
up |= {"FP-HEAD", "PL-PEX", "PL-PVC2", "PL-PVC3", "EL-SERV-RES"}
up |= {"PL-WC", "PL-LAV", "PL-SAN", "PL-CI2", "PL-CI3", "PL-CI4", "PL-CI6", "PL-PVC4", "PL-PVC6", "HV-VRF", "HV-RADIANT", "FA-PANEL", "EL-EV"}
up |= {"ROOF-TPO", "ROOF-EPDM", "ROOF-PVC", "ROOF-INS", "ROOF-COVER", "ROOF-METAL", "AIR-BARRIER", "SF-ALUM", "WIN-ALUM", "CURTAIN-WALL", "DOOR-ALUM"}   # Dec 25 2026, third round: roofing and aluminum glazing   # Dec 25 2026; diffuser, troffer, site light pole, 6 in block, wall paint, tile, carpet tile, rubber base and slab on grade went down
up |= {"FLR-EPOXY", "DAMPPROOF", "DEMO-ROOF", "PNT-CMU"}   # Dec 25 2026, fourth round; the sealed concrete floor went down
up |= {"HV-COND", "PL-MIXVALVE", "EL-DISC100", "EL-DISC200", "EL-GRROD", "HV-FLEX6", "HV-FLEX8", "HV-FLEX12", "HV-PIPEINS8", "HV-PIPEINS12", "HV-FINTUBE", "PL-SHWR-RES"}   # Dec 25 2026, fifth round; copper of 1-1/2 in and up and two transformers went down
check("ductwork, partitions, block, vinyl tile, house pipe and the electric service cost more, the fence, windows, doors, trim and house paint less", all((sum(un[c]) > sum(uo[c])) == (c in up) for c in CODES), (un, uo))
check("the old prices use the old hours", all(abs(t["lab_hours"] - R[t["code"]]["old_hours"]) < 1e-4 for t in old["takeoff"] if "old_hours" in R[t["code"]]))
check("a project with no estimate before it gets no notice", "price_notice" not in now and "price_notice" not in old)
cat = {m["key"]: m for m in store.load_data("materials.json")}
check("every changed material keeps its old price beside the new one", all(cat[x["material"]].get("model_cost") and cat[x["material"]]["model_cost"] == x.get("old_cost", cat[x["material"]]["model_cost"]) for x in R.values() if "material" in x))
check("a house window goes back to its old material price", un["WIN-VINYL"][0] < uo["WIN-VINYL"][0] and abs(un["WIN-VINYL"][0] / uo["WIN-VINYL"][0] - 360 / 520) < .001, (un["WIN-VINYL"], uo["WIN-VINYL"]))
pm = [units(priced({"starter_prices": s}, ["GEN-PM", "GEN-SUPER"])) for s in ("new", "old")]
check("a superintendent is paid less than a project manager now, the same before, and the manager does not move", pm[0]["GEN-SUPER"][1] < pm[1]["GEN-SUPER"][1] and pm[0]["GEN-PM"] == pm[1]["GEN-PM"], pm)
rest = [c for c in ("CLG-ACT", "EL-RECEP", "GATE-SWING", "CLG-GWB", "STL-DECK") if c in A]   # carpet tile and wall paint moved on Dec 25 2026
check("nothing else moves", units(priced({}, rest)) == units(priced({"starter_prices": "old"}, rest)))

# (the notice works from prices in whole cents, so 100 of each may be off by half a cent each, markups included)
# an estimate from before the change: priced at the old figures, without the project saying so
def older(**kw):
    pid = J("post", "/api/projects", {"name": "Older", "kind": "gc", "state": "NJ", "labor": "Open shop"})["id"]
    p = store.load_project(pid)
    p["info"]["starter_prices"] = "old"
    p["takeoff"] = [ln(c, **kw) for c in CODES] + [ln("EL-RECEP", 40)]
    engine.compute(p)
    del p["info"]["starter_prices"]
    store.save_project(p)
    return pid, p


pid, was = older()
p = J("put", f"/api/projects/{pid}/takeoff", {"items": was["takeoff"]})
n = p.get("price_notice")
check("pricing it again lists every line that moved", n and {x["code"] for x in n["lines"]} == set(CODES), n)
check("the notice's totals are the old and the new estimate", n and abs(n["old_total"] - was["totals"]["total"]) < len(CODES) * 100 * .005 * 1.6 and abs(n["new_total"] - p["totals"]["total"]) < .01, (n and n["old_total"], was["totals"]["total"]))
check("the hour notice does not claim these lines", "hour_notice" not in p, p.get("hour_notice"))
p = J("put", f"/api/projects/{pid}/starter_prices", {"use": "old", "seen": True})
check("going back gives the old total, with no notice", abs(p["totals"]["total"] - was["totals"]["total"]) < .02 and "price_notice" not in p, (p["totals"]["total"], was["totals"]["total"]))
p = J("put", f"/api/projects/{pid}/starter_prices", {"use": "new"})
check("and the new prices can return", abs(p["totals"]["total"] - n["new_total"]) < .02 and "price_notice" not in p)
p = J("put", f"/api/projects/{pid}/takeoff", {"items": p["takeoff"]})
check("it is said once", "price_notice" not in p)

# an estimate priced after the first five changes and before the house ones
pid, was = older()
one = {"HV-DUCT", "CMU-8", "CMU-12", "PART-362-2S", "PART-600-2S", "PART-362-1S", "FLR-LVT", "FENCE-CL"}
q = store.load_project(pid)
for t in q["takeoff"]:
    if t["code"] in one:
        t["mat_unit"], t["lab_unit"] = un[t["code"]]
        t["lab_hours"] = R[t["code"]].get("hours", t["lab_hours"])
q["price_rev"] = "2026-12-23-prices"
store.save_project(q)
n = J("put", f"/api/projects/{pid}/takeoff", {"items": q["takeoff"]}).get("price_notice")
check("only the later changes are listed then", n and {x["code"] for x in n["lines"]} == set(CODES) - one, n and [x["code"] for x in n["lines"]])

pid, was = older(mat_own=2.0, lab_own=3.0)
p = J("put", f"/api/projects/{pid}/takeoff", {"items": was["takeoff"]})
check("prices you typed do not change", abs(p["totals"]["total"] - was["totals"]["total"]) < .02 and "price_notice" not in p)

# the hours corrected the same day keep their own switch
both = units(priced({"labor_hours": "old"}))
check("a project on the old labor hours keeps them for ductwork", both["HV-DUCT"][1] > un["HV-DUCT"][1])
a = {**A["HV-DUCT"], "code": "HV-DUCT"}
s = hourfix.shown(a, {"starter_prices": "old"})
check("a trade window shows the old hours and output with the old prices", abs(s["hours"] - .11) < 1e-6 and abs(s["output"] * s["hours"] - a["daily_output"] * a["lab_hours"]) < .01, s)

# trade bids
pid = J("post", "/api/projects", {"name": "Bid", "kind": "gc", "state": "NJ", "labor": "Open shop"})["id"]
J("put", f"/api/projects/{pid}/starter_prices", {"use": "old"})
bid = J("post", f"/api/projects/{pid}/tradewindows/23-hvac", {})["id"]
b = J("put", f"/api/projects/{pid}/tradebids/{bid}", {"form": {"area_sf": 20000}})["bid"]
before = b["totals"]["total"]
p = store.load_project(pid)
del p["info"]["starter_prices"]
store.save_project(p)
b = J("put", f"/api/projects/{pid}/tradebids/{b['id']}", {"valid_days": 45})["bid"]
n = b.get("price_notice")
check("a trade bid says what moved too", n and [y["code"] for y in n["lines"]] == ["HV-DUCT", "HV-DIFF"] and abs(n["old_total"] - before) < 1 and n["new_total"] > n["old_total"], (n, before))
J("put", f"/api/projects/{pid}/starter_prices", {"use": "old", "seen": True})
b = J("get", f"/api/projects/{pid}/tradebids/{b['id']}")["bid"]
check("and goes back with its project", abs(b["totals"]["total"] - before) < .02 and "price_notice" not in b, (b["totals"]["total"], before))

# your own records win over BidLine's change
con = store.db()
for i in range(3):
    con.execute("INSERT INTO price_history(descr,material_key,unit,unit_cost,qty,state,date,source) VALUES('fence','fence_cl','LF',28,100,'NJ','2026-12-01','test')")
con.commit(); con.close()
k = [("fence_cl", 100), ("lvt", 100)]
f1, f0 = ml.predict_materials(k, "NJ", "2026-12-23"), ml.predict_materials(k, "NJ", "2026-12-23", old=True)
check("a material you have records for follows them, not the change", f1["fence_cl"] == f0["fence_cl"] and f1["lvt"][0] > f0["lvt"][0], (f1, f0))

print("\n" + ("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
sys.exit(1 if FAILS else 0)
