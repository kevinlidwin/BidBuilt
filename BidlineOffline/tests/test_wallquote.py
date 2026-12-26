"""Wall quotes priced with your own rates, read from a quote workbook. The workbook here is invented.
Run: python tests/test_wallquote.py"""
import datetime as dt, io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_wallquote_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import openpyxl, pymupdf  # noqa: E402
import billing, server, store, wallquote  # noqa: E402

FAILS = []
C = server.app.test_client()


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra != "" else ""))
    if not ok:
        FAILS.append(label)


near = lambda a, b, tol=0.01: abs(float(a) - float(b)) <= tol


def J(method, url, body=None, code=200):
    r = getattr(C, method)(url, json=body) if body is not None else getattr(C, method)(url)
    if r.status_code != code:
        check(f"{method} {url}", False, f"{r.status_code} {r.get_data(as_text=True)[:200]}")
    return r.get_json(silent=True)


def rows(ws, at):
    for (r, c), v in at.items():
        ws.cell(r, c, v)


def wall(wb, name, sf, lf, days, men, hours, shift=0):
    """A wall sheet: 2 materials, 2 activities, 2 machines (one with no price), a charge, the wage build-up and the schedule."""
    ws, wage = wb.create_sheet(name), {"j": 40.0, "f": 50.0}
    burd = {k: v * 1.2 + 20 for k, v in wage.items()}
    rows(ws, {(1, 1): "Job Description:", (1, 10): "Quantity", (1, 12): sf, (2, 10): "Unit", (2, 12): "sq.ft", (1, 15): "Total linear ft", (2, 15): lf})
    rows(ws, {(5, i): h for i, h in ((3, "Activity"), (6, "Material Description"), (7, "Specification"), (9, "Quantity"), (10, "Unit"), (11, "Unit Cost"), (12, "Cost"))})
    mats = [("Installation of Wall Blocks", "Block", "8 in face", sf, "pc", 6.0), ("Installation of Drain Pipe", "Drain pipe", "4 in", lf / 10, "pc", 30.0), ("Clearing", "Not used", "", 0, "lot", 5.0)]
    for i, (s, d, sp, q, u, p) in enumerate(mats):
        rows(ws, {(6 + i, 1): i + 1, (6 + i, 2): s, (6 + i, 6): d, (6 + i, 7): sp, (6 + i, 9): q, (6 + i, 10): u, (6 + i, 11): p, (6 + i, 12): q * p})
    rows(ws, {(9, 1): "Sub-total Cost", (9, 12): sum(m[3] * m[5] for m in mats)})
    lab = 8 * sum(d * (f * burd["f"] + j * burd["j"]) for d, (f, j) in zip(days, men))
    k = 12 + shift
    rows(ws, {(k, i): h for i, h in ((6, "Labor Type"), (7, "No. of Manpower"), (9, "Duration"), (11, "Unit Cost"), (12, "Cost"))})
    for i, (s, h) in enumerate(hours):
        rows(ws, {(k + 1 + i, 1): i + 1, (k + 1 + i, 2): s, (k + 1 + i, 7): 2, (k + 1 + i, 9): h / 2, (k + 1 + i, 12): lab * h / sum(x[1] for x in hours)})
    rows(ws, {(k + 5, 12): lab})                # a sub-total with no name, as people leave them
    e = k + 8
    rows(ws, {(e, i): h for i, h in ((6, "Equipment"), (7, "No. of Equipment"), (9, "Duration"), (11, "Unit Cost"), (12, "Cost"))})
    rows(ws, {(e + 1, 2): "Clearing", (e + 1, 6): "Skid steer", (e + 1, 7): 1, (e + 1, 9): 0.5, (e + 2, 2): "Grading Works", (e + 2, 6): "Plate compactor", (e + 2, 7): 2, (e + 2, 9): 1, (e + 2, 11): 500, (e + 2, 12): 1000})
    rows(ws, {(e + 1, 17): "Taxable wages", (e + 1, 19): 40.0, (e + 1, 20): 50.0, (e + 2, 17): "Fringe Benefits", (e + 2, 19): 20.0, (e + 2, 20): 20.0, (e + 3, 17): "WC", (e + 3, 18): 0.08, (e + 4, 17): "Employer Payroll Tax", (e + 4, 18): 0.12})
    rows(ws, {(e + 8, 17 + i): h for i, h in enumerate(("Activity", "No. of Days", "No. of Hours", "Manpower Type", "No. of Manpower", "Rate", "Total Amount"))})
    r = e + 9
    for ph, d, (f, j) in zip(("Mobilization", "Peak Manpower", "Finishing"), days, men):
        for who, n in (("Foreman", f), ("Journeyman", j)):
            rows(ws, {(r, 17): ph, (r, 18): d, (r, 19): d * 8, (r, 20): who, (r, 21): n}); r += 1
    rows(ws, {(r + 2, 3): "Description", (r + 2, 9): "Quantity", (r + 2, 11): "Unit Cost", (r + 2, 12): "Cost", (r + 3, 2): "Fuel", (r + 3, 9): 1, (r + 3, 11): 100, (r + 3, 12): 100})
    rows(ws, {(r + 8, 2): "Contingency", (r + 8, 5): "Contingency", (r + 8, 6): 0.10, (r + 9, 5): "Profit", (r + 9, 6): 0, (r + 10, 5): "Overhead", (r + 10, 6): 0.05})
    return (sum(m[3] * m[5] for m in mats) + lab + 1000 + 100) * 1.15


def workbook():
    wb = openpyxl.Workbook(); co = wb.active; co.title = "Cover"
    a = wall(wb, "Retaining Wall A", 2000, 400, (1, 20, 1), ((1, 2), (1, 5), (1, 2)), (("Installation of Wall Blocks", 900), ("Clearing", 300)))
    b = wall(wb, "Retaining Wall B", 200, 60, (1, 2, 1), ((1, 1), (1, 2), (1, 1)), (("Installation of Wall Blocks", 60), ("Clearing", 20)), shift=2)
    rows(co, {(1, 2): "Testwall Builders LLC", (5, 10): "Date:", (5, 11): dt.datetime(2020, 1, 1), (7, 10): "Validity:", (7, 11): "30 days", (13, 2): "Customer:", (14, 2): "Pat Example", (15, 2): "Sample Customer Inc.",
              (22, 2): "Project Address:", (22, 3): "12 Invented Road, Nowhere", (25, 2): "Item", (25, 3): "Scope of Work", (25, 11): "Total Cost",
              (26, 2): "I.", (26, 3): "Wall A", (26, 6): "Prep, blocks and finishing works", (26, 11): a, (27, 2): "II.", (27, 3): "Wall B", (27, 6): "Prep, blocks and finishing of B", (27, 11): b,
              (28, 2): "Pricing excludes sales tax, which is added to the contract price unless an exemption is given.", (28, 11): a + b,
              (31, 2): "Terms and Condition", (32, 2): "1. The Contractor furnishes all labor, materials and equipment for the project at 12 Invented Road, Nowhere.",
              (33, 2): "2. Testwall Builders LLC may stop work if Sample Customer Inc. does not pay. Write to pat@example.com or call (555) 010-0199, attention Pat Example.",
              (34, 2): "3.a. Site work by others. All grading, drainage and survey are excluded from the price of this quote.",
              (35, 2): "3.b. Testwall Builders' work stops at the cap. Handrails and fences are by others unless they are listed.",
              (36, 2): "4. This Agreement is governed by the laws of the State of Example, and any dispute goes to mediation first.", (40, 2): "Signature:"})
    f = io.BytesIO(); wb.save(f)
    return f.getvalue(), a + b


data, want = workbook()
send = lambda b, n="My quote.xlsx": C.post("/api/wallrates", data={"file": (io.BytesIO(b), n)}, content_type="multipart/form-data")
r = send(data); d = r.get_json(); s = d["set"]
check("The workbook is read, and priced again it comes to its own total", r.status_code == 200 and near(d["total"], round(want, 2)), f"{d['total']} vs {want:.2f}")
kept = open(wallquote.PATH, encoding="utf-8").read()
check("The customer, the people, the address, the email and the phone are left out of the set", not any(x in kept for x in ("Pat Example", "Sample Customer", "Invented Road", "example.com", "010-0199", "Testwall")))
check("Terms keep their order and their letters", [t.split(" ")[0] for t in wallquote.number(s["terms"])] == ["1.", "2.", "3.a.", "3.b.", "4."], wallquote.number(s["terms"]))
ck = " ".join(d["checks"])
check("Checks: hours that disagree, no profit, a date that passed, equipment without a price", "1,200 hours" in ck and "1,008" in ck and "Profit is 0%" in ck and "January 31, 2020" in ck and "Skid steer" in ck, ck)
check("Burdened rates are wage plus taxes on the wage plus fringe", near(s["rates"]["Journeyman"], 68) and near(s["rates"]["Foreman"], 80))
bad = io.BytesIO(); openpyxl.Workbook().save(bad)
check("A workbook with no wall sheet, a file that isn't Excel and a wrong type are refused with a reason", all(x.status_code == 400 and x.get_json()["error"] for x in (send(bad.getvalue()), send(b"nope"), send(b"x", "a.pdf"))))

# a project keeps its own estimate until its wall quote is switched on
p = J("post", "/api/projects", {"name": "Wall job", "location": "Elsewhere", "kind": "walls"}); pid, U = p["id"], f"/api/projects/{p['id']}/wallquote"
P = store.load_project(pid); P["walls_state"] = {"bid": 1234.0}; store.save_project(P)
q = J("post", U, {"set": s["id"], "mode": "quote"})
check("The workbook's own walls price to the same total on a project", near(q["result"]["price"], want), q["result"]["price"])
check("Starting a wall quote does not change the project's price", near(store.estimate_total(store.load_project(pid)), 1234) and "wall_quote" in store.load_project(pid))
J("put", U, {"use": True}); P = store.load_project(pid); B = billing.estimate_basis(P)
check("Switched on, it is the project's price everywhere", near(B["total"], want, 0.02) and near(store.estimate_total(P), B["total"], 0) and near(sum(x["amount"] for x in B["lines"]), B["total"]))
store.put_company({**store.get_company(), "name": "Mine Walls"})
words = "".join(pg.get_text() for pg in pymupdf.open(stream=billing.proposal(P), filetype="pdf")).replace("\n", " ")
check("The proposal has the walls, the total, the terms and this project's names", all(x in words for x in ("Retaining Wall A", f"${B['total']:,.2f}", "3.a.", "Mine Walls's work", "at Elsewhere", "Signature")) and "{" not in words, words[:300])
check("The PDF page works and saves nothing", C.get(U + ".pdf").data[:4] == b"%PDF")

# new walls sized from the set
q = J("post", U, {"set": s["id"], "walls": [{"name": "Big", "sf": 2000, "lf": 400}, {"name": "Small", "sf": 210, "lf": 60}, {"name": "Twice", "sf": 4000, "lf": 800}]}); W = q["result"]["walls"]; Q = q["quote"]["walls"]
check("A new wall the size of a quoted wall prices the same, with that wall's crew", near(W[0]["price"], wallquote.compute({**q["quote"], "walls": [wallquote.find(s["id"])["quote"][0]]})["price"]) and W[0]["hours"] == 1008)
check("A small wall takes the small crew, and a wall twice the size doubles the main stretch only", Q[1]["crew"][1]["Journeyman"] == 2 and Q[1]["crew"][1]["days"] == 3 and [x["days"] for x in Q[2]["crew"]] == [1, 40, 1])
w = q["quote"]; before = q["result"]["price"]; w["markups"]["profit"] = 10; w["walls"][0]["lines"][0]["price"] = "7.5"; w["walls"][0]["activities"] = []
q = J("put", U, w)
check("An edited price and markup reprice, and activity hours do not", near(q["result"]["price"], (before / 1.15 + 2000 * 1.5) * 1.25), q["result"]["price"])
check("Prices of the activities add up to the wall", near(sum(a["price"] for a in q["result"]["walls"][2]["activities"]), q["result"]["walls"][2]["price"]))
J("put", U, {"walls": [{"name": "x", "sf": "abc", "lines": [{"qty": "nan", "price": -5, "evil": 1}]}], "junk": 1})
Q = store.load_project(pid)["wall_quote"]
check("Only known fields and sensible numbers are kept", Q["walls"][0]["lines"][0]["qty"] == 0 and Q["walls"][0]["lines"][0]["price"] == 0 and "evil" not in Q["walls"][0]["lines"][0] and "junk" not in Q)
J("post", U, {"set": s["id"], "walls": [{"name": "No length", "sf": 100}]}, 400)

# the set can be edited, and a project keeps the rates it started with
e = J("put", f"/api/wallrates/{s['id']}", {**s, "name": "Winter rates", "classes": [{**s["classes"][0], "wage": 60}, s["classes"][1]]})
check("A set can be edited", e["name"] == "Winter rates" and near(e["rates"]["Journeyman"], 92))
J("delete", f"/api/wallrates/{s['id']}")
check("Deleting a set leaves the project's quote", J("get", "/api/wallrates") == [] and J("get", U)["quote"]["set"] == "My quote")
J("delete", U)
check("Deleting the quote gives the project its own estimate back", near(store.estimate_total(store.load_project(pid)), 1234))
J("post", U, {"set": "gone"}, 404)
print(f"\n{len(FAILS)} failed" if FAILS else "\nAll wall quote tests passed")
sys.exit(1 if FAILS else 0)
