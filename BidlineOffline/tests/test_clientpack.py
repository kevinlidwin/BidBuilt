"""The client package: structural quantities, marked plans, the clean workbook and report, and the zip.
Run: python tests/test_clientpack.py"""
import io, os, re, shutil, subprocess, sys, tempfile, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_client_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import openpyxl, pymupdf  # noqa: E402
import clientpack, engine, geometry, planmarks, server, store, structqty as sq  # noqa: E402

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
        check(f"{method} {url} gives {code}", False, (r.status_code, r.get_data(as_text=True)[:300]))
    return r.get_json()


# ---------------------------------------------------------------- reading what people write
check("bars by count, by spacing and in feet", sq.bars("7-#5") == [{"size": 5, "n": 7}] and sq.bars('#5@12" O.C. E.W.') == [{"size": 5, "sp": 12.0}]
      and sq.bars("#4 @ 1'-0\"") == [{"size": 4, "sp": 12.0}] and sq.bars("(4) #6 + 2-#8") == [{"size": 6, "n": 4}, {"size": 8, "n": 2}])
check("a bar size that does not exist is not read", sq.bars("4-#12") == [] and sq.bars("see plan") == [])
check("sizes in feet and inches", [sq.feet(x) for x in ("8'-0\"", "1'-6 1/2\"", '18"', "2.5'", "3")] == [8, 1 + 6.5 / 12, 1.5, 2.5, 3] and sq.feet("VARIES") is None)
check("steel weight from the name", sq.steel_weight("W12x26") == 26 and sq.steel_weight("C10X15.3") == 15.3 and near(sq.steel_weight("PL1/2x12"), 20.42) and near(sq.steel_weight("L4x4x3/8"), 9.73)
      and sq.steel_weight("HSS6x6x1/4") > 19 and sq.steel_weight("JOIST") is None)

# ---------------------------------------------------------------- members, worked by hand
q = sq.calc({"type": "pad", "count": 4, "length": 8, "width": 8, "depth": 1.5, "bars": {"bottom": "8-#6"}})
check("spread footing: 4 at 8 x 8 x 1.5", near(q["cy"], 4 * 96 / 27) and near(q["forms_sf"], 192) and near(q["rebar_lb"], 64 * 7.5 * 1.502), q["rebar_lb"])
q = sq.calc({"type": "strip", "count": 1, "length": 100, "width": 2, "depth": 1, "bars": {"long": "3-#5", "cross": "#4@24"}})
# long bars: 99.5 ft, one joint past 60 ft, lap 48 x 0.625 in = 2.5 ft; cross bars: ceil(99.5 / 2) + 1 = 51 at 1.5 ft
check("strip footing with a lap", near(q["cy"], 200 / 27) and near(q["forms_sf"], 200) and near(q["rebar_lb"], 3 * 102 * 1.043 + 51 * 1.5 * 0.668), q["rebar_lb"])
q = sq.calc({"type": "wall", "count": 1, "length": 40, "height": 10, "depth": 1, "faces": 2, "bars": {"vert": "#5@12", "horiz": "#4@12"}})
wl, wh = 40 - 4 / 12, 10 - 4 / 12
check("wall, both faces", near(q["cy"], 400 / 27) and near(q["forms_sf"], 800) and near(q["rebar_lb"], 2 * (41 * wh * 1.043 + 11 * wl * 0.668)), q["rebar_lb"])
q = sq.calc({"type": "column", "count": 2, "width": 1.5, "depth": 1.5, "height": 12, "bars": {"vert": "8-#8", "ties": "#3@12"}})
tie = 4 * (1.5 - 0.25) + 0.5
check("column with ties", near(q["cy"], 2 * 27 / 27) and near(q["forms_sf"], 144) and near(q["rebar_lb"], 2 * (8 * 12 * 2.67 + 13 * tie * 0.376)), q["rebar_lb"])
q = sq.calc({"type": "steel", "count": 6, "length": 25, "section": "W16x31"})
check("steel beams", near(q["steel_lb"], 4650))
check("a missing size is asked for", sq.calc({"type": "pad", "count": 2, "length": 5, "width": 5})["problems"] == ["Type the thickness or depth."] and sq.calc({"type": "steel", "count": 1, "length": 9, "section": "ABC"})["problems"] != [])
check("a bar note it cannot read is said, not dropped", sq.calc({"type": "pad", "count": 1, "length": 5, "width": 5, "depth": 1, "bars": {"bottom": "see detail"}})["problems"] != [])


# ---------------------------------------------------------------- a project with a floor plan and a foundation sheet
def drawings(turned=False):
    d = pymupdf.open()
    pg = d.new_page(width=1224, height=792)       # A-101: 1/4" = 1'-0", 18 points to the foot
    def wall(x0, y0, x1, y1, t=7.3):
        if y0 == y1:
            pg.draw_line((x0, y0), (x1, y0)); pg.draw_line((x0, y0 + t), (x1, y0 + t))
        else:
            pg.draw_line((x0, y0), (x0, y1)); pg.draw_line((x0 + t, y0), (x0 + t, y1))
    wall(200, 200, 740, 200); wall(200, 560, 740, 560); wall(200, 207.3, 200, 560); wall(480, 207.3, 480, 560)
    for i in range(60):
        pg.draw_line((900, 100 + i * 3), (902, 100 + i * 3))
    for x in (260, 340, 420):
        pg.draw_rect(pymupdf.Rect(x, 300, x + 36, 336))
    pg.insert_text((420, 640), "FLOOR PLAN", fontsize=14); pg.insert_text((420, 660), "SCALE: 1/4\" = 1'-0\"", fontsize=10); pg.insert_text((1100, 750), "A-101", fontsize=22)
    if turned:
        pg.set_rotation(90)
    pg = d.new_page(width=1224, height=792)       # S-101
    pg.insert_text((300, 640), "FOUNDATION PLAN", fontsize=14); pg.insert_text((300, 660), "SCALE: 1/4\" = 1'-0\"", fontsize=10); pg.insert_text((1100, 750), "S-101", fontsize=22)
    for i in range(60):
        pg.draw_line((900, 700 + i), (902, 700 + i))
    for x, y, m in [(100, 100, "F1"), (300, 100, "F1"), (500, 100, "F1"), (100, 300, "F2"), (300, 300, "F2")]:
        pg.insert_text((x, y), m, fontsize=9)
    for y in (150, 180, 210):
        pg.insert_text((150, y), "W12X26", fontsize=8)
    rows = [["MARK", "SIZE", "REINFORCING"], ["F1", "6'-0\" x 6'-0\" x 1'-4\"", "(6) #5 E.W."], ["F2", "8'-0\" x 8'-0\" x 1'-6\"", "(8) #6 E.W."]]
    pg.insert_text((700, 90), "FOOTING SCHEDULE", fontsize=11)
    xs, y0 = [700, 760, 920, 1060], 100
    for r in range(4):
        pg.draw_line((700, y0 + 24 * r), (1060, y0 + 24 * r))
    for x in xs:
        pg.draw_line((x, y0), (x, y0 + 72))
    for r, row in enumerate(rows):
        for c, t in enumerate(row):
            pg.insert_text((xs[c] + 4, y0 + 16 + 24 * r), t, fontsize=9)
    return d.tobytes()


def project(turned=False, kind="gc"):
    pid = J("post", "/api/projects", {"name": "Corner Clinic", "kind": kind, "location": "Newark, NJ", "state": "NJ", "gsf": 2400, "wall_height": 10})["id"]
    r = C.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(drawings(turned)), "set.pdf")}, content_type="multipart/form-data")
    assert r.status_code == 200, r.get_data(as_text=True)[:300]
    engine.process(pid)
    return pid


store.put_company({"name": "Acme & Sons Estimating", "phone": "555-0100"})
pid = project()
p = store.load_project(pid)
plan, fnd = p["sheets"][0], p["sheets"][1]
check("the sample set reads as a plan with walls and a structural sheet", plan["walls"] and sq.is_structural(fnd) and not sq.is_structural(plan), (plan["sheet_no"], fnd["sheet_no"]))

r = J("post", f"/api/projects/{pid}/structural/read", {})
by = {m["mark"] or m["section"]: m for m in r["members"]}
check("the footing schedule is read with sizes, bars and tag counts", by.get("F1", {}).get("count") == 3 and by["F1"]["length"] == 6 and near(by["F1"]["depth"], 1.3333) and by["F2"]["count"] == 2 and sq.bars(by["F2"]["bars"]["bottom"]) == [{"size": 6, "n": 8}],
      [(k, m["count"], m["length"], m["width"], m["depth"], m["bars"]) for k, m in by.items()])
# schedules laid out the way real sheets do it: a heading row inside the frame, group names over the columns, top and bottom bars
got = sq.parse_table([["", "DIMENSIONS", "", "", "REINFORCING", ""], ["MARK", "WIDTH", "LENGTH", "THICKNESS", "W (SHORT BARS)", "L (LONG BARS)"],
                      ["F-7", "5'-0\"", "9'-0\"", "2'-0\"", "(11 )#6 T&B", "(6) #6"]], "FOOTING SCHEDULE")
q = sq.calc({**got[0], "count": 1}) if got else {"bars": []}
check("bars each way are kept apart, and T&B doubles them", [(b["qty"], b["length"]) for b in q["bars"]] == [(22, 4.5), (6, 8.5)], q["bars"])
got = sq.parse_table([["MARK", "WIDTH", "LENGTH", "TOP ELEVATION", "VERTICAL", "TIES"], ["P-2", "1'-8\"", "3'-2\"", "99'-4\"", "(10) #6", "#5 @ 12\" O.C."]], "PIER SCHEDULE")
check("a pier takes width by length, and no height from the elevation", got and near(got[0]["width"], 1.6667) and near(got[0]["depth"], 3.1667) and not got[0].get("height") and got[0]["bars"] == {"ties": '#5 @ 12" O.C.', "vert": "(10) #6"}, got)
got = sq.parse_table([["MARK", "MEMBER", "BASE PLATE"], ["C-1", "W10X33", ""], ["C-5", "HSS4X4X1/4", ""]], "COLUMN SCHEDULE")
check("steel columns are read as steel", [(m["type"], m["section"]) for m in got] == [("steel", "W10X33"), ("steel", "HSS4X4X1/4")], got)
got = sq.parse_table([["MARK", "WIDTH", "DEPTH", "LONG", "SHORT"], ["CF3.0", "3'-0\"", "1'-0\"", "(3) #5", "#5 @ 12\" OC"]], "CONTINUOUS FOOTING SCHEDULE")
check("a continuous footing gets no made-up length", got and got[0]["type"] == "strip" and not got[0].get("length") and got[0]["bars"] == {"long": "(3) #5", "cross": '#5 @ 12" OC'}, got)
got = sq.parse_table([["SHAFT DIA.", "VERT. BARS", "TIES"], ["24\"", "6 - #6", "#3 @ 14\""]], "FOOTING SCHEDULE")
check("drilled shafts are read by diameter", got and got[0]["type"] == "round" and got[0]["width"] == 2, got)
W = lambda t, line, y=0: [(i * 30, y, i * 30 + 25, y + 20, x, 0, line, i) for i, x in enumerate(t.split())]
check("part plans are told from whole plans", sq.plan_part(W("FOUNDATION PLAN - ZONE 'B'", 1)) == ("FOUNDATION PLAN", "B") and sq.plan_part(W("FOUNDATION PLAN", 1)) == ("", ""))
check("a note that mentions a schedule is not a heading", len(sq.schedule_titles(W("SEE FOOTING SCHEDULE", 1))) == 0 and len(sq.schedule_titles(W("PIER SCHEDULE", 1))) == 1)
check("steel names on the plan are counted and wait for a length", by.get("W12X26", {}).get("count") == 3 and by["W12X26"]["q"]["problems"] != [])
check("nothing read counts until it is confirmed", r["totals"]["cy"] == 0 and r["unconfirmed"] == 3)
check("reading twice adds nothing twice", J("post", f"/api/projects/{pid}/structural/read", {})["added"] == 0)
M = [{k: v for k, v in m.items() if k != "q"} for m in r["members"]]
for m in M:
    m["ok"] = True
    if m["type"] == "steel":
        m["length"] = "20'-0\""
r = J("put", f"/api/projects/{pid}/structural", {"members": M, "settings": {"waste_pct": 10}})
want = (3 * 36 * (4 / 3) + 2 * 64 * 1.5) / 27
check("confirmed members total", near(r["totals"]["cy"], want) and near(r["totals"]["order_cy"], want * 1.1) and near(r["totals"]["steel_lb"], 1560), r["totals"])
r = J("post", f"/api/projects/{pid}/structural/takeoff", {})
p = store.load_project(pid)
L = {x["code"]: x for x in p["takeoff"] if x.get("structural")}
check("concrete, forms, bars and steel are separate priced lines", set(L) == {"CONC-PLACE", "FORM-SFCA", "REBAR", "STL-STRUCT"} and all(x["total"] > 0 for x in L.values()), {k: (x["qty"], x["total"]) for k, x in L.items()})
J("post", f"/api/projects/{pid}/structural/takeoff", {})
check("pressing it again replaces the lines", sum(1 for x in store.load_project(pid)["takeoff"] if x.get("structural")) == 4)
engine.process(pid)
check("they stay when the drawings are read again", sum(1 for x in store.load_project(pid)["takeoff"] if x.get("structural")) == 4)

# measured by hand on the plan, and a line that would be a formula if Excel read it as one
sid = store.load_project(pid)["sheets"][0]["id"]
J("post", f"/api/projects/{pid}/measures", {"sid": sid, "kind": "area", "points": [[210, 210], [470, 210], [470, 550], [210, 550]], "code": "FLR-CPT" if "FLR-CPT" in engine.assemblies() else "FLR-SEAL"})
p = store.load_project(pid)
p["takeoff"].append({"id": "M-x", "code": "OTHER", "desc": "=HYPERLINK(\"http://x\")", "unit": "LS", "qty": 1, "raw_qty": 1, "method": "manual", "basis": "added by you", "confidence": "low", "alt": [], "mat_unit": 100.0, "lab_unit": 50.0})
p["info"].update(markup_tax=6.625, markup_cont=5, markup_ohp=10)
engine.compute(p); store.save_project(p)

# ---------------------------------------------------------------- the marked plans
p = store.load_project(pid)
rows = planmarks.collect(p)
raw, info = planmarks.build(p)
d = pymupdf.open("pdf", raw)
wall_line = next(x for x in p["takeoff"] if x["method"] == "geometry")
on = next(r for r in rows if r[0] is not None and r[0]["id"] == wall_line["id"])
check("the wall marks add up to the wall quantity", near(sum(m["qty"] for ms in on[2].values() for m in ms) * 10, wall_line["raw_qty"], 0.5), wall_line["raw_qty"])
last = d[-1]
annots = list(last.annots())
check("the marks are PDF annotations on the drawing, beside a legend", info["sheets"] == 1 and len(annots) == info["marks"] and last.rect.width > 1224 and "TAKEOFF LEGEND" in last.get_text(), info)
w0 = p["sheets"][0]["walls"][0]
hit = [a for a in annots if a.type[1] == "PolyLine" and (abs(a.rect.y0 + a.rect.height / 2 - w0["c"]) < 3 if w0["o"] == "h" else abs(a.rect.x0 + a.rect.width / 2 - w0["c"]) < 3)]
check("a mark sits on its wall", bool(hit))
check("the index says which lines have no mark", "no mark on a drawing" in "".join(d[i].get_text() for i in range(d.page_count - 1)))

def ink(page, box):
    pm = page.get_pixmap(clip=pymupdf.Rect(*box))
    s = pm.samples
    return sum(1 for i in range(0, len(s), pm.n) if max(s[i:i + 3]) - min(s[i:i + 3]) > 60)
check("the color can be seen when the page is drawn", ink(last, (190, 195, 750, 215)) > 500)

tp = project(turned=True)
p2 = store.load_project(tp)
d2 = pymupdf.open("pdf", planmarks.build(p2)[0])
pg, w = d2[-1], next(x for x in p2["sheets"][0]["walls"] if x["len_ft"] > 25)
box = (w["a"], w["c"] - 5, w["b"], w["c"] + 5) if w["o"] == "h" else (w["c"] - 5, w["a"], w["c"] + 5, w["b"])
check("on a page stored sideways the mark still sits on the wall", pg.rotation == 0 and ink(pg, box) > 500, (w["o"], ink(pg, box)))
try:
    planmarks.build({**p, "takeoff": []}); check("nothing to mark is said plainly", False)
except ValueError as e:
    check("nothing to mark is said plainly", "tied to a place" in str(e))

# ---------------------------------------------------------------- the workbook and the report
soffice = shutil.which("soffice")
def values(raw):
    """The workbook as a spreadsheet program calculates it; None where LibreOffice is not installed."""
    if not soffice:
        return None
    t = tempfile.mkdtemp()
    open(os.path.join(t, "a.xlsx"), "wb").write(raw)
    subprocess.run([soffice, "--headless", f"-env:UserInstallation=file://{t}/lo", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", os.path.join(t, "o"), os.path.join(t, "a.xlsx")], capture_output=True, timeout=120)
    return openpyxl.load_workbook(os.path.join(t, "o", "a.xlsx"), data_only=True)

def total_cell(wb):
    return next([c.value for c in r if c.value is not None][-1] for r in wb["Summary"].iter_rows() if r[1].value == "TOTAL ESTIMATE")

text = lambda wb: "\n".join(str(c.value) for ws in wb for r in ws.iter_rows() for c in r if c.value is not None)
raw = C.get(f"/api/projects/{pid}/client/estimate.xlsx").data
wb = openpyxl.load_workbook(io.BytesIO(raw))
check("tabs", wb.sheetnames == ["Summary", "Takeoff", "Structural", "Bar list", "Materials", "Crews", "Scope", "Drawings"], wb.sheetnames)
T = text(wb)
check("BidLine's own notes stay out", not re.search(r"confidence|\bML\b|\bvision|starter|p90|lead time|\bRFI", T, re.I), re.findall(r".{0,30}(?:confidence|\bML\b|\bvision|starter|p90|lead time).{0,30}", T, re.I)[:3])
hl = [c for r in wb["Takeoff"].iter_rows() for c in r if c.value and "HYPERLINK" in str(c.value)]
check("typed text never becomes a formula", hl and hl[0].data_type == "s")
v = values(raw)
if v is None:
    print("SKIP  workbook totals calculated (LibreOffice is not installed)")
else:
    check("the workbook adds up to the program's total", near(total_cell(v), p["totals"]["total"], 0.5 + 0.005 * sum(float(x["qty"]) for x in p["takeoff"])), (total_cell(v), p["totals"]["total"]))
    check("and has no error cells", not re.search(r"#(REF|NAME|VALUE|DIV/0|N/A)", text(v)))
    pack = clientpack.data(p)
    check("the workbook and the report show the same total", near(total_cell(v), pack["total"], 0.51), (total_cell(v), pack["total"]))
rep = " ".join("".join(x.get_text() for x in pymupdf.open("pdf", C.get(f"/api/projects/{pid}/client/estimate.pdf").data)).split())
check("the report has the total, the company and the bar sizes", clientpack.billing.money(clientpack.data(p)["total"], False) in rep and "Acme & Sons" in rep and "Reinforcing by bar size" in rep)

# the cost-book layout: our codes and names, crews, equipment, and a total with overhead and profit on every line
COST = ["Code", "Description", "Crew", "Daily output", "Labor-hours / unit", "Unit", "Material / unit", "Labor / unit", "Equipment / unit", "Bare total / unit", "Total incl O&P / unit"]
tk = wb["Takeoff"]
check("the takeoff columns run in cost-book order", [c.value for c in tk[4]][:11] == COST, [c.value for c in tk[4]])
sumr = [r[1].value for r in wb["Summary"].iter_rows() if r[1].value]
order = ["Subtotal, bare costs", "General requirements", "Sales tax on material", "Overhead and profit", "Contingency", "Bond", "Location adjustment", "TOTAL ESTIMATE"]
at = [next((i for i, x in enumerate(sumr) if str(x).startswith(k)), -1) for k in order]
check("the summary runs from bare costs to the total, one line each", -1 not in at and at == sorted(at), sumr)
R = {r[0].value: r for r in tk.iter_rows(min_row=5) if r[0].value}
rb = R.get(engine.assemblies()["REBAR"]["line"])
check("a line has its code, crew and labor-hours", rb and rb[2].value == engine.assemblies()["REBAR"]["crew"] and rb[4].value and rb[8].value, rb and [c.value for c in rb][:12])
if v is not None:
    full = [[c.value for c in r] for r in v["Takeoff"].iter_rows(min_row=5) if isinstance(r[11].value, (int, float))]
    check("the lines with overhead and profit add up to the total", near(sum(r[10] * r[11] for r in full), total_cell(v), 0.02), (sum(r[10] * r[11] for r in full), total_cell(v)))
    check("material, labor and equipment make the bare total", all(near(sum(r[6:9]), r[9], 1e-6) and near(r[9] * r[11], r[15], 1e-6) for r in full))
check("the report ends with the cost lines", "Cost lines, per unit" in rep and "Labor-hours" in rep and engine.assemblies()["REBAR"]["line"] in rep.replace("\xa0", " "))
A_ = engine.assemblies()
pr = next((a, b) for a in A_.values() for b in A_.values() if a is not b and a["line"][:11] == b["line"][:11] and a["parent"] == b["parent"] and a["variation"] and b["variation"] and a["parent"] and a["parent"] != a["group"])
kin = clientpack.from_lines(p, [{"csi": a["csi"], **clientpack.names(a, a["desc"]), "qty": 1, "unit": a["unit"], "mat": 1, "lab": 2, "eq": 0.5} for a in pr])
kt = [str(r[1].value) for r in openpyxl.load_workbook(io.BytesIO(clientpack.workbook(p, kin)))["Takeoff"].iter_rows()]
check("variations are listed under one parent line", kt.count(pr[0]["parent"]) == 1 and pr[0]["variation"] in kt and pr[1]["variation"] in kt, kt)
check("a description typed over stays as typed", clientpack.names(pr[0], "My wording")["desc"] == "My wording" and clientpack.names(pr[0], pr[0]["desc"])["desc"] == f"{pr[0]['parent']}, {pr[0]['variation']}")
J("put", f"/api/projects/{pid}/client", {"detail": False})
off = openpyxl.load_workbook(io.BytesIO(C.get(f"/api/projects/{pid}/client/estimate.xlsx").data))
check("the crew and equipment columns can be left out, at the same total", "Crews" not in off.sheetnames and "Labor-hours" not in text(off) and near(clientpack.data(store.load_project(pid))["total"], clientpack.data(p)["total"]))
J("put", f"/api/projects/{pid}/client", {"detail": True})

base = clientpack.data(p)["total"]
J("put", f"/api/projects/{pid}/client", {"markups": "spread"})
sp = C.get(f"/api/projects/{pid}/client/estimate.xlsx").data
s1 = text(openpyxl.load_workbook(io.BytesIO(sp)))
check("spread: the markups are inside the unit prices and named nowhere", "Overhead and profit" not in s1 and "Contingency" not in s1 and abs(clientpack.data(store.load_project(pid))["total"] / base - 1) < 0.002)
if v is not None:
    check("spread: the same total, calculated", abs(total_cell(values(sp)) / base - 1) < 0.002)
J("put", f"/api/projects/{pid}/client", {"markups": "lines", "prices": False})
s2, s3 = text(openpyxl.load_workbook(io.BytesIO(C.get(f"/api/projects/{pid}/client/estimate.xlsx").data))), pymupdf.open("pdf", C.get(f"/api/projects/{pid}/client/estimate.pdf").data)
check("quantities only: no dollar anywhere", "$" not in s2 and "=G" not in s2 and "TOTAL ESTIMATE" not in s2 and "$" not in "".join(x.get_text() for x in s3))
J("put", f"/api/projects/{pid}/client", {"prices": True, "split": False})
s4 = openpyxl.load_workbook(io.BytesIO(C.get(f"/api/projects/{pid}/client/estimate.xlsx").data))
check("one price per line when material and labor are not shown apart", "Labor / unit" not in text(s4) and "Unit price" not in text(s4))
if v is not None:
    check("one price per line: the same total, calculated", abs(total_cell(values(C.get(f"/api/projects/{pid}/client/estimate.xlsx").data)) - base) < 1)
J("put", f"/api/projects/{pid}/client", {"split": True})

# one trade's lines, not the whole project
one = clientpack.from_lines(store.load_project(pid), [{"csi": "26 27 26", "desc": "Receptacle", "qty": 40, "unit": "EA", "mat": 12.5, "lab": 30}, {"csi": "26 24 16", "desc": "Panelboard", "qty": 2, "unit": "EA", "mat": 900, "lab": 600}],
                            [("Sales tax on material", 0.06, "material"), ("Overhead", 0.10, "all"), ("Profit", 0.10, "all"), ("Bond", 0.02, "all")], company={"name": "Volt Co"}, client={"name": "Acme"}, exclusions=["Fire alarm"], title="ELECTRICAL BID")
want = (500 + 1200 + 1800 + 1200 + 2300 * 0.06) * 1.1 * 1.1 * 1.02
check("a list of lines with its own markups makes the same files", near(one["total"], want), (one["total"], want))
ow = clientpack.workbook(store.load_project(pid), one)
otx, orep = text(openpyxl.load_workbook(io.BytesIO(ow))), "".join(x.get_text() for x in pymupdf.open("pdf", clientpack.report(store.load_project(pid), one)))
check("with only that trade in them", "Volt Co" in otx and "Fire alarm" in otx and "Carpet" not in otx + orep and "Structural" not in otx + orep and "ELECTRICAL BID" in otx and "ELECTRICAL BID" in orep)
if v is not None:
    check("and they add up when calculated", near(total_cell(values(ow)), want, 0.01))
    lump = clientpack.from_lines(store.load_project(pid), [{"csi": "", "desc": "Work", "qty": 1, "unit": "LS", "mat": 100, "lab": 0}], total=90)
    check("a price of its own shows the difference", near(total_cell(values(clientpack.workbook(store.load_project(pid), lump))), 90))

# ---------------------------------------------------------------- checks, the zip, a project priced in its own model
c = J("get", f"/api/projects/{pid}/client")
msgs = " ".join(x["text"] for x in c["checks"])
check("the page says what to fix, and none of it is in the files", "who it is for" in msgs and "not sure of" in msgs and "starter prices" in msgs and "not sure of" not in T, len(c["checks"]))
z = zipfile.ZipFile(io.BytesIO(C.get(f"/api/projects/{pid}/client/package.zip").data))
check("the zip holds the three files", sorted(z.namelist()) == ["Corner Clinic - Estimate.pdf", "Corner Clinic - Estimate.xlsx", "Corner Clinic - Marked plans.pdf"], z.namelist())
p = store.load_project(pid); p["info"]["kind"] = "walls"; p["walls_state"] = {"bid": 250000, "summary": {"sov": [{"desc": "Excavation", "value": 100000}, {"desc": "Wall", "value": 150000}]}}; store.save_project(p)
c = J("get", f"/api/projects/{pid}/client")
check("a project priced in its own model gives the model's price, with the takeoff as quantities", c["basis"] == "model" and c["total"] == 250000)
w = C.get(f"/api/projects/{pid}/client/estimate.xlsx").data
tk = openpyxl.load_workbook(io.BytesIO(w))["Takeoff"]
check("its takeoff carries no second price", [x.value for x in tk[4]] == ["Code", "Item", "Quantity", "Unit", "Sheets"])
if v is not None:
    check("its sections add up", total_cell(values(w)) == 250000)
e = J("post", "/api/projects", {"name": "Empty", "kind": "gc"})["id"]
check("an empty project still opens, and says there is nothing yet", any("nothing in the takeoff" in x["text"] for x in J("get", f"/api/projects/{e}/client")["checks"]) and C.get(f"/api/projects/{e}/client/package.zip").status_code == 200)
g = store.load_project(project()); g["gc_state"] = {"total": 116595603, "summary": {"project": "Sound Shore Lofts", "lines": [{"code": "03", "name": "Concrete", "amount": 116595603}]}}; store.save_project(g)
c = J("get", f"/api/projects/{g['id']}/client")
check("the contractor model's sample price never replaces a priced takeoff", c["basis"] == "takeoff" and c["total"] < 100000, c["total"])
c = J("put", f"/api/projects/{g['id']}/client", {"basis": "model"})
check("choosing that model warns when it is another job", c["total"] == 116595603 and any("Sound Shore Lofts" in x["text"] and x["level"] == "fix" for x in c["checks"]))
J("get", "/api/projects/none/client", code=404)

# ---------------------------------------------------------------- retaining walls: marked on the plans, and soil findings without the page header
import pymupdf  # noqa: E402
import planmarks, walls  # noqa: E402
d = pymupdf.open()
pg = d.new_page(width=1200, height=800)
pg.insert_text((900, 40), "RETAINING WALL PLAN", fontsize=9)
for a, b, y in ((100, 300, 200), (300, 500, 200), (100, 460, 500)):
    pg.draw_line((a, y), (b, y), width=3)
for y in range(20, 780, 20):
    pg.draw_line((20, y), (1180, y), width=0.3, color=(.7, .7, .7))
pg.insert_text((280, 185), "RW-1", fontsize=9)
pg.insert_text((260, 485), "RW-2", fontsize=9)
rw = walls.read_drawing(pg, "C-101", 2.0)
geo = {g["id"]: g for g in rw["geometry"]}
check("each wall keeps the lines it was measured on", {k: g["length"] for k, g in geo.items()} == {"RW-1": 200, "RW-2": 180} and len(geo["RW-1"]["segs"]) == 2, geo)
wp = J("post", "/api/projects", {"name": "Marked walls", "kind": "walls", "location": "Kearny, NJ"})
os.makedirs(os.path.dirname(store.project_path(wp["id"], "files", "a.pdf")), exist_ok=True)
d.save(store.project_path(wp["id"], "files", "a.pdf"))
wp = store.load_project(wp["id"])
wp["files"] = [{"name": "Walls.pdf", "stored": "a.pdf"}]
wp["sheets"] = [{"id": "1-1", "file": "Walls.pdf", "page": 1, "sheet_no": "C-101", "title": "WALL PLAN", "kind": "drawing", "ppf": 2.0, "scale": "", "walls": [], "rw": rw}]
wp["walls"] = {"walls": [{"id": "RW-1", "type": "CIP Cantilever", "length": 200, "avg_ht": 10, "location": "STA 1"}, {"id": "RW-2", "type": "SRW", "length": 180, "avg_ht": 6, "location": None}, {"id": "RW-9", "type": "SRW", "length": 50, "avg_ht": 4, "location": None}], "pavers": []}
wp["walls_state"] = {"overrides": [["Wall Schedule!C6", "STA 1"], ["Wall Schedule!D6", "SRW / Geogrid (MSE)"], ["Wall Schedule!E6", 200], ["Wall Schedule!F6", 12]]}
store.save_project(wp)
raw, info = planmarks.build(wp)
m = pymupdf.open("pdf", raw)
said = " ".join(" ".join(x.get_text().split()) for x in m)
check("walls are marked on their plan with length and face area", info == {"sheets": 1, "marks": 2, "drawn": 2, "undrawn": 1} and "200 LF, 2,400 SF of face" in said and "180 LF, 1,080 SF of face" in said, info)
check("the marked plans use the wall as it is priced, and list the one not found", "RW-1, SRW / Geogrid (MSE), 12 ft high" in said and "RW-9" in said and "its line was not found on a drawing" in said)
for g in wp["sheets"][0]["rw"]["geometry"]:
    g.pop("segs")
wp["sheets"][0]["rw"].pop("near", None)
try:
    planmarks.build(wp); old = ""
except ValueError as ex:
    old = str(ex)
check("walls read by an older BidLine say to read the drawings again", "Re-read drawings" in old, old)
head = "Acme Geotechnical | Report of Investigation\nPractice report Page {} of 9\n"
pages = [head.format(n) + b for n, b in enumerate(["The borings met groundwater.", "Soil at test depth silty sand with organics", "Global stability was checked; the slope stability is adequate.", "With a factor of safety of 2, the infiltration rate is 0.05 in./hr."], 1)]
run = walls.running_lines(pages)
got = [f for t in pages for f in walls.read_report("GEOTECHNICAL borings\n" + t, "p", run)]
check("soil findings do not quote the page header", got and not any("Acme" in f["finding"] or "Page" in f["finding"] for f in got), got)
check("an infiltration rate's safety factor is not a stability finding", sum(f["topic"] == "Global stability" for f in got) == 1, [f["finding"] for f in got])
long = walls.read_report("GEOTECHNICAL borings " + "word " * 80 + "PEAT below the footing", "p")
check("a finding deep in a table quotes the part that says it", any("PEAT" in f["finding"] for f in long), long)

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(1 if FAILS else 0)
