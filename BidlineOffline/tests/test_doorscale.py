"""The scale of a plan checked against the width of its doors (app/doorscale.py)."""
import math, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app"))
import tempfile
os.environ.setdefault("BIDLINE_HOME", tempfile.mkdtemp())
import pymupdf

import doorscale, wallask

FAILS = []


def check(what, ok, got=None):
    print(("PASS  " if ok else "FAIL  ") + what + ("" if ok else f"  | {got}"))
    if not ok:
        FAILS.append(what)


def plan(doors, pieces=0, leaf=True):
    """A page with a room 30 x 20 ft at 18 points to the foot and door swings of the widths given (ft)."""
    doc = pymupdf.open()
    page = doc.new_page(width=900, height=700)
    P = 18
    page.draw_rect(pymupdf.Rect(100, 100, 100 + 30 * P, 100 + 20 * P), width=1)
    for i, w in enumerate(doors):
        c, r = pymupdf.Point(130 + i * 70, 100), w * P
        if pieces:              # the arc as short straight pieces, each its own line
            pts = [pymupdf.Point(c.x + r * math.cos(a), c.y + r * math.sin(a)) for a in [math.pi / 2 * k / pieces for k in range(pieces + 1)]]
            for a, b in zip(pts, pts[1:]):
                page.draw_line(a, b, width=0.3)
        else:
            page.draw_sector(c, pymupdf.Point(c.x + r, c.y), -90, width=0.3, fullSector=False)
        if leaf:
            page.draw_line(c, pymupdf.Point(c.x, c.y + r), width=0.8)
    walls = [{"o": "h", "a": 100, "b": 640, "c": 100, "len_ft": 30}, {"o": "h", "a": 100, "b": 640, "c": 460, "len_ft": 30},
             {"o": "v", "a": 100, "b": 460, "c": 100, "len_ft": 20}, {"o": "v", "a": 100, "b": 460, "c": 640, "len_ft": 20}]
    return page.get_drawings(), walls


D, W = plan([2.5, 2.5, 2.67, 3.0, 2.5])
got = doorscale.swings(D)
check("door swings are found with their width", len(got) == 5 and abs(sorted(q[2] for q in got)[2] - 45) < 1, got)
r = doorscale.read({"walls": W, "ppf": 18.0}, D)
check("doors of the usual width back the scale up", r and r["fits"] is True and r["n"] == 5 and abs(r["ft"] - 2.5) < 0.05, r)
r = doorscale.read({"walls": W, "ppf": 9.0}, D)
check("at half the scale they are far too wide, and the right scale is named", r and r["fits"] is False and r["ppf"] == 18, r)
r = doorscale.read({"walls": W, "ppf": 36.0}, D)
check("at twice the scale they are far too narrow", r and r["fits"] is False and r["ppf"] == 18, r)
r = doorscale.read({"walls": W, "ppf": 21.0}, D)
check("a little off is left alone", r and r["fits"] is not False, r)
check("two doors say nothing", doorscale.read({"walls": W, "ppf": 9.0}, plan([2.5, 2.5])[0]) is None)
check("arcs without a leaf are not doors", doorscale.swings(plan([2.5, 2.5, 2.5], leaf=False)[0]) == [])
D2, _ = plan([2.5, 2.67, 3.0, 2.5], pieces=12)
r = doorscale.read({"walls": W, "ppf": 18.0}, D2)
check("arcs drawn as short straight pieces count too", r and r["n"] == 4 and r["fits"] is True, r)
check("a sheet without a scale is left alone", doorscale.read({"walls": W, "ppf": None}, D) is None)

# ---- on a house drawn by Bidline: the doors are read with the walls, and the guided check uses them
import io
import drawgen, drawlearn, drawsheets, engine, server, store  # noqa: E402
m, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "sf": 1400}), drawlearn.sizes())
pdf, _ = drawsheets.pdf(m, drawlearn.habits(), {"project": "Sample house", "lines": [], "draft": True}, {})
c = server.app.test_client()
pid = c.post("/api/projects", json={"name": "Sample house", "kind": "gc", "state": "NJ"}).json["id"]
c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(pdf), "house.pdf")}, content_type="multipart/form-data")
engine.process(pid)
u = f"/api/projects/{pid}/planfix"
sid = next(q["id"] for q in c.get(u).json["sheets"] if q["used"])
p = store.load_project(pid)
S = next(q for q in p["sheets"] if q["id"] == sid)
check("the doors of a drawn house are read and fit its scale", (S.get("doors") or {}).get("fits") is True, S.get("doors"))
scale = lambda: [q for q in wallask.ask(p, lambda q: 0, {})["list"] if q["kind"] == "scale" and q["sheet"] == sid]
S.pop("scale_ok", None)
check("doors that fit spare the scale question", scale() == [], scale())
S["doors"] = None
check("without doors the scale is asked about as before", [q["how"] for q in scale()] == ["alone"], scale())
right = S["ppf"]
S["doors"] = {"n": 6, "ft": 5.1, "fits": False, "ppf": 18}
S["ppf"] = 9.0
q = scale()
check("doors far off make a scale question that names the likely scale", len(q) == 1 and q[0]["how"] == "doors" and q[0]["doors"][2] == 18, q)
store.save_project(p)
r = c.put(f"{u}/{sid}/scale", json={"doors": True})
S = next(q for q in store.load_project(pid)["sheets"] if q["id"] == sid)
check("its answer sets that scale and reads the walls again", r.status_code == 200 and S["ppf"] == 18 and S.get("scale_ok") and "doors" in S["scale"], (r.status_code, S["ppf"], S.get("scale")))


# ---- plans with no scale written on them (section 247)
leaves = lambda ppf, *inch: [v / 12 * ppf for v in inch]
HOUSE = (30, 30, 32, 32, 28, 28, 24, 24, 36, 36)
check("the doors of a house give a usual scale", doorscale.alone(leaves(18, *HOUSE)) == 18 and doorscale.alone(leaves(9, *HOUSE)) == 9, (doorscale.alone(leaves(18, *HOUSE)), doorscale.alone(leaves(9, *HOUSE))))
got = doorscale.alone(leaves(11.3, *HOUSE))
check("and the scale of a print that is not to a usual one", got and abs(got / 11.3 - 1) < 0.01, got)
check("four doors are too few", doorscale.alone(leaves(18, 30, 30, 32, 32)) is None)
check("one width says nothing about a print's own scale", doorscale.alone(leaves(11.3, 30, 30, 30, 30, 30, 30)) is None)
check("arcs that are no door widths give no scale", doorscale.alone([20.1, 20.1, 23.7, 23.7, 27.9, 27.9, 31.2, 31.2, 38.3, 38.3]) is None, doorscale.alone([20.1, 20.1, 23.7, 23.7, 27.9, 27.9, 31.2, 31.2, 38.3, 38.3]))
again, engine.measure_again = engine.measure_again, lambda p, pid, s: s.update(again=True)
bare = lambda i, *inch: {"id": i, "file": 1, "w": 900, "h": 700, "ppf": None, "scale": None, "sheet_no": i, "leaves": leaves(18, *inch), "notes": []}
q = [bare("1-1", *HOUSE), bare("1-2", 30, 32), {**bare("1-3", 30, 32), "w": 600}]
engine.scale_by_doors({}, "none", q)
check("a sheet with few doors takes the scale of the sheets printed with it", [s["ppf"] for s in q] == [18, 18, None] and q[1].get("again") and "doors" in q[0]["notes"][0] and not any("leaves" in s for s in q), q)
sheet = lambda i, **k: {"id": i, "kind": "drawing", "file": 1, "w": 900, "h": 700, "ppf": 18.0, "scale": "1/4\" = 1'-0\"", "sheet_no": i, "vector": True, "notes": [], **k}
small = {"ppf": 9.0, "printed": 0.5}
q = [sheet("1-1", **small), sheet("1-2", **small), sheet("1-3"), sheet("1-4", w=600)]
engine.printed_alike({}, "none", q)
check("sheets printed at half size bring the others of that print along", [s["ppf"] for s in q] == [9, 9, 9, 18] and q[2]["printed"] == 0.5 and q[2].get("again") and not q[0].get("again"), q)
q = [sheet("1-1", **small), sheet("1-3")]
engine.printed_alike({}, "none", q)
check("one such sheet alone does not", q[1]["ppf"] == 18, q)
q = [sheet("1-1", **small), sheet("1-2", **small), sheet("1-3", doors={"ft": 2.6}), sheet("1-4", doors={"ft": 2.7})]
engine.printed_alike({}, "none", q)
check("nor when the doors of the others fit the scale as it is written", [s["ppf"] for s in q[2:]] == [18, 18], q)
engine.measure_again = again

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
