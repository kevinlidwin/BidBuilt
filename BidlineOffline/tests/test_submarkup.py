"""Subcontractors' overhead and profit in a general contractor's estimate: once, on its own line, never on a typed price or a trade bid.
Run: python tests/test_submarkup.py"""
import io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_sub_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import clientpack, engine, export, docexport, gc_tools, server, store, submarkup  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" and not ok else ""))
    if not ok:
        FAILS.append(label)


def J(method, url, body=None):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != 200:
        check(f"{method} {url}", False, r.get_data(as_text=True)[:200])
    return r.get_json()


def ln(i, code, qty, **kw):
    return {"id": i, "code": code, "desc": engine.assemblies().get(code, {}).get("desc", code), "unit": "EA", "qty": qty, "raw_qty": qty, "method": "manual", "basis": "", "confidence": "high", "alt": [], "trace": [], **kw}


def make(kind="gc", **info):
    p = store.new_project({"name": "Clinic", "kind": kind, "state": "NJ", "labor": "Open shop", "gsf": 5000, **info})
    p["takeoff"] = [ln("a", "PL-WC", 6), ln("b", "EL-RECEP", 40), ln("c", "PART-362-2S", 3000), ln("d", "CMU-8", 900, mat_own=5.0),
                    ln("e", "HV-RTU", 2, mat_own=9000.0, lab_own=2500.0), ln("f", "OTHER", 1, mat_unit=4000.0, lab_unit=1000.0),
                    ln("g", next(c for c, a in engine.assemblies().items() if a.get("trade") == "01-general"), 2)]
    engine.compute(p)
    store.save_project(p)
    return p


near = lambda a, b, d=0.02: abs(a - b) <= d
amt = lambda p, i, s: next(float(t["qty"]) * t[s] for t in p["takeoff"] if t["id"] == i)

p = make()
T = p["totals"]
want = sum((amt(p, i, "mat_unit") * 1.06625 if i != "d" else 0) + amt(p, i, "lab_unit") for i in "abcd") * .21
check("a general contractor's estimate carries 21% on BidLine's price of subcontracted work, with its material tax", T["sub_pct"] == 21 and near(T["sub"], want, 40), (T["sub"], want))
check("typed prices, quotes and general conditions are left out", [t["subbed"] for t in p["takeoff"]] == [[1, 1], [1, 1], [1, 1], [0, 1], [0, 0], [0, 0], [0, 0]], [t["subbed"] for t in p["takeoff"]])
check("the contractor's own markup is separate and goes on the total", near(T["cont"], (T["direct"] + T["tax"] + T["sub"]) * .05) and near(T["ohp"], (T["direct"] + T["tax"] + T["sub"] + T["cont"]) * .12) and near(T["total"], T["direct"] + T["tax"] + T["sub"] + T["cont"] + T["ohp"], .05))
check("retaining wall, framing and trade bid projects are unchanged", all(make(**k)["totals"]["sub"] == 0 for k in ({"kind": "walls"}, {"kind": "framing"}, {"kind": "gc", "bid_trade": "22-plumbing"})))
check("stores and data centers carry it", all(make(k)["totals"]["sub_pct"] == 21 for k in ("store", "datacenter")))

# one trade in the estimate comes to what the same trade's window bids
q = store.new_project({"name": "One trade", "kind": "gc", "state": "NJ", "labor": "Open shop", "markup_cont": 0, "markup_ohp": 0})
wid = J("post", f"/api/projects/{q['id']}/tradewindows/22-plumbing", {})["id"]
b = J("put", f"/api/projects/{q['id']}/tradebids/{wid}", {"form": {"pl_wc": 6, "pl_lav": 6}})["bid"]
q = store.load_project(q["id"])
q["takeoff"] = [ln(x["id"], x["code"], x["qty"]) for x in b["lines"] if x["on"]]
engine.compute(q)
check("one trade in the estimate comes to what its trade window bids", near(q["totals"]["total"], b["totals"]["total"], 2), (q["totals"]["total"], b["totals"]["total"]))

pid, U = p["id"], f"/api/projects/{p['id']}"
r = J("put", U + "/info", {"markup_sub": 10})
check("the percent can be edited", r["totals"]["sub_pct"] == 10 and near(r["totals"]["sub"], T["sub"] * 10 / 21))
check("bid leveling uses the same percent", all(k["sub_pct"] == 10 for k in gc_tools.level(r)))
r = J("put", U + "/info", {"own_trades": ["22-plumbing"]})
check("a trade done with the contractor's own crews is left out", r["takeoff"][0]["subbed"] == [0, 0] and r["takeoff"][1]["subbed"] == [1, 1])
r = J("put", U + "/info", {"markup_sub": 0})
check("0 takes it off", r["totals"]["sub"] == 0)
check("a leveling markup the user had changed is kept", make(sub_markup=17.5)["totals"]["sub_pct"] == 17.5 and make(sub_markup=12)["totals"]["sub_pct"] == 21)

# an older estimate says so, and can go back
p = make(labor_hours="old")
old = p["totals"]["total"]
check("the old hours come with the old price", p["totals"]["sub"] == 0)
del p["info"]["labor_hours"], p["totals"]["sub"], p["totals"]["sub_pct"]
for t in p["takeoff"]:
    t.pop("subbed")
store.save_project(p)
r = J("put", f"/api/projects/{p['id']}/info", {"name": "Clinic"})
n = r.get("hour_notice") or {}
check("repricing an older estimate names the markup, with the right old and new totals", n.get("sub", 0) > 0 and near(n["old_total"], old, 2) and near(n["new_total"], r["totals"]["total"]), (n.get("old_total"), old))
r = J("put", f"/api/projects/{p['id']}/labor_hours", {"use": "old", "seen": True})
check("going back gives the old price", near(r["totals"]["total"], old))

# change orders
c = gc_tools.price_co(make(), {"lines": [{"code": "PL-WC", "qty": 2}], "markup_pct": 15})
check("a change order carries it once", c["sub"] > 0 and near(c["total"], (c["direct"] + c["tax"] + c["sub"]) * 1.15))

# files
import openpyxl  # noqa: E402
p = make()
for o in ({}, {"markups": "spread"}, {"detail": False}, {"detail": False, "split": False}):
    d = clientpack.data(p, {**clientpack.OPTIONS, "basis": "takeoff", **o})
    check(f"the client's files add up to the estimate {o or ''}", near(d["total"], p["totals"]["total"], 25), (d["total"], p["totals"]["total"]))
d = clientpack.data(p, {**clientpack.OPTIONS, "basis": "takeoff"})
check("the client's files give each markup its own line", [m["label"] for m in d["marks"] if m["rate"]] == ["Sales tax on material", "Subcontractors' overhead and profit", "Overhead and profit", "Contingency"], [m["label"] for m in d["marks"]])
out = os.environ.get("SUB_OUT")
if out:
    import json
    for name, data in (("client.xlsx", clientpack.workbook(p, d)), ("client_plain.xlsx", clientpack.workbook(p, clientpack.data(p, {**clientpack.OPTIONS, "basis": "takeoff", "detail": False}))), ("estimate.xlsx", docexport.estimate(p)), ("export.xlsx", export.build(p)), ("client.pdf", clientpack.report(p, d))):
        open(os.path.join(out, name), "wb").write(data if isinstance(data, bytes) else data.getvalue())
    print("TOTAL", p["totals"]["total"])

print("all passed" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
sys.exit(1 if FAILS else 0)
