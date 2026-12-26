"""The building modeler: shapes, roofs, rooms, quantities, IFC in and out, drawings and its web routes.
Run: python tests/test_bim.py"""
import base64, io, json, math, os, random, re, struct, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_bim_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import bim, bimadopt, bimgeom as G, bimifc, bimmep, bimroof as R, bimsheets, engine, rvtfile, server, store  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


near = lambda a, b, tol=1e-6: abs(float(a) - float(b)) <= tol * max(1.0, abs(float(b)))
unpack = lambda s: struct.unpack(f"<{len(base64.b64decode(s)) // 4}f", base64.b64decode(s))

# ---- shapes
m, v = G.prism([(0, 0), (10, 0), (10, 10), (0, 10)], 0, 5, [[(2, 2), (4, 2), (4, 4), (2, 4)]])
check("A slab with an opening has its volume", near(v, 480) and near(G.mesh_volume(m), 480))
check("Corners on a straight side are dropped", len(G.straight([(0, 0), (5, 0), (10, 0), (10, 10), (0, 10)])) == 4)


# ---- roofs: every area below is worked out by hand from the outline and the slope
def roof(**e):
    s = R.surface(e, {}, 0)
    L = {}
    for k, _, _, n in s.lines():
        L[k] = L.get(k, 0) + n
    return s, sum(abs(G.area(c)) * math.sqrt(1 + p[0] ** 2 + p[1] ** 2) for c, p in s.faces), sum(abs(G.area(c)) for c, _ in s.faces), L


w, d, k6 = 24.0, 40.0, math.sqrt(1.25)     # 6 in 12
box = [[0, 0], [w, 0], [w, d], [0, d]]
for shape, ridge in (("gable", d), ("hip", d - w), ("shed", 0)):
    s, a, plan, L = roof(poly=box, shape=shape, pitch=6)
    check(f"{shape}: slope area is the footprint times 1.118", near(a, w * d * k6) and near(plan, w * d), round(a, 2))
    check(f"{shape}: ridge and eaves", near(L.get("ridge", 0), ridge) and near(L["eave"], {"gable": 2 * d, "hip": 2 * (w + d), "shed": d}[shape]), L)
s, a, plan, L = roof(poly=box, shape="hip", pitch=6)
check("hip: four hips of the right length", near(L["hip"], 4 * math.hypot(12 * math.sqrt(2), 6)))
s, a, plan, L = roof(poly=box, shape="gable", pitch=6, turn=True)
check("gable: the ridge turns", near(L["ridge"], w))
ELL = [[0, 0], [40, 0], [40, 20], [20, 20], [20, 50], [0, 50]]
s, a, plan, L = roof(poly=ELL, shape="hip", pitch=6)
check("hip on an L: one valley, whole outline is eave", near(a, 1400 * k6) and near(L["valley"], 15) and near(L["eave"], 180), L)
s, a, plan, L = roof(poly=ELL, shape="gable", pitch=6)
check("gable on an L: two gable ends", near(L["eave"], 140) and near(a, 1400 * k6), L)
s, a, plan, L = roof(poly=[[0, 0], [40, 0], [40, 10], [40, 20], [20, 20], [20, 50], [0, 50], [0, 20]], shape="hip", pitch=6)
check("a corner on a straight side changes nothing", near(a, 1400 * k6))
s, a, plan, L = roof(poly=box, shape="slope", pitch=3, dir=30)
check("one-way slope at an angle", near(a, w * d * math.sqrt(1 + 1 / 16)) and near(min(R.at(p, q) for c, p in s.faces for q in c), 0))
s, a, plan, L = roof(poly=box, shape="vault", rise=12)
check("half-round vault: area within 0.3% of the arc", abs(a / (math.pi * 12 * d) - 1) < .003, round(a, 1))
s, a, plan, L = roof(poly=box, shape="shaped", pts=[[12, 20, -2]])
check("a drain point makes four slopes to it", near(a, w * d / 2 * (math.sqrt(1 + 1 / 36) + math.sqrt(1 + .01))) and near(s.under((12, 20)), -2), round(a, 2))
s, a, plan, L = roof(poly=box, shape="hip", pitch=6, edges=[{"on": False}, {"pitch": 12}, {}, {"up": 2}])
check("each side keeps its own slope and eave height", near(s.under((0.0, 20)), 2, 1e-4) and near(s.under((w, 20)), 0, 1e-4) and near(s.under((w - 1, 20)), 1, 1e-4))
s, a, plan, L = roof(poly=box, shape="hip", pitch=6, cutoff=3)
check("a roof can stop at a height (Dutch gable base)", near(plan, w * d - (w - 12) * (d - 12)) and near(L["top"], 2 * (12 + 28)))
s, a, plan, L = roof(poly=box, shape="gable", pitch=9, dormers=[{"p": [20, 20], "w": 6, "h": 3}])
flat_a = w * d * 1.25
check("a dormer adds roof only by its own slope", s.dormers["count"] == 1 and near(plan, w * d) and near(a, flat_a, 1e-6) and not s.notes, s.notes)
check("dormer walls: front and two cheeks", near(s.dormers["wall"], 6 * 3 + .75 * 9 + 3 * 4), s.dormers["wall"])
s, *_ = roof(poly=box, shape="gable", pitch=6, dormers=[{"p": [20, 20], "w": 6, "h": 9}])
check("a dormer that does not fit is left out and said", s.dormers["count"] == 0 and "dormer" in s.notes[0].lower())
A, B = (R.surface({"poly": p, "shape": "gable", "pitch": 6}, {}, 0) for p in ([[0, 0], [40, 0], [40, 28], [0, 28]], [[12, -10], [28, -10], [28, 14], [12, 14]]))
import copy
A0, B0 = copy.copy(A), copy.copy(B)
hid = R.join(A, B0) + R.join(B, A0)
check("joined roofs hide each other where they overlap", near(hid, 16 * 14), hid)
random.seed(4)
bad = n = 0
for _ in range(120):
    c = random.randint(4, 11)
    ang = sorted(random.random() * 2 * math.pi for _ in range(c))
    po = [(r * math.cos(x), r * math.sin(x)) for x in ang for r in [random.uniform(5, 30)]]
    if not G.simple(po) or G.area(po) < 20:
        continue
    pl = [R._through(q, k, .5, 0) for q, k, _ in R._sides(po)]
    ru = R.rule(po)
    for _ in range(40):
        p = (random.uniform(-30, 30), random.uniform(-30, 30))
        z = R._value(ru, pl, p)
        n += 1
        bad += (z > 0) != G.inside(p, po) and abs(z) > 1e-6
check("random outlines: the roof is above its eaves exactly inside them", bad == 0, f"{n} points")

# ---- whole buildings
for args in (("house", 44, 28, 2), ("office", 120, 60, 3), ("warehouse", 200, 100, 1)):
    M = bim.start_building(*args)
    S = bim.solve(M)
    off = [i for i, r in S["els"].items() if r["kind"] in ("wall", "floor", "footing") and r.get("parts") and not near(sum(G.mesh_volume(unpack(p["m"])) for p in r["parts"]), r["q"]["volume"], .01)]
    check(f"{args[0]}: no warnings, solids match their volumes", not S["warnings"] and not off, (S["warnings"][:2], off[:3]))
    check(f"{args[0]}: every enclosed space has its room", S["spaces"] and all(s["room"] for s in S["spaces"]))
M = bim.start_building("house", 44, 28, 2)
S = bim.solve(M)
S2 = bim.solve(M, {i: r["sig"] for i, r in S["els"].items()})
check("Solids the window holds are not sent again", not any("parts" in r for r in S2["els"].values()))
box20 = bim.clean({"levels": [{"id": "L1", "elev": 0}, {"id": "L2", "elev": 10}], "els": [{"id": f"w{i}", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate([([0, 0], [20, 0]), ([20, 0], [20, 15]), ([20, 15], [0, 15]), ([0, 15], [0, 0])])]
                   + [{"id": "d", "kind": "door", "type": "D-HM-3070", "host": "w0", "at": 10}, {"id": "r", "kind": "room", "level": "L1", "p": [5, 5], "name": "Shop", "floor": "FLR-SEAL", "walls": "PNT-WALL"}]})
S = bim.solve(box20)
t = bim.types_of(box20)["W-CMU8"]["thick"] / 12
q = S["els"]["r"]["q"]
check("Room area is inside the wall faces", near(q["area"], (20 - t) * (15 - t), 1e-4), q["area"])
check("Room walls leave out the door", near(q["wall_area"], 2 * (35 - 2 * t) * 10 - 21, 1e-4), q["wall_area"])
check("Four walls hold the volume of the ring less the door", near(sum(S["els"][f"w{i}"]["q"]["volume"] for i in range(4)), (2 * 35 * 10 - 21) * t, 1e-4))
L = {x["code"]: x for x in bim.lines(box20, S)}
check("The takeoff carries block by net area", near(L["CMU-8"]["qty"], sum(S["els"][f"w{i}"]["q"]["area"] for i in range(4)), 1e-3))
for wrong, words in (({"levels": []}, "level"), ({"levels": [{"id": "a", "elev": 0}], "els": [{"id": "x", "kind": "wall", "type": "NOPE", "level": "a", "a": [0, 0], "b": [1, 0]}]}, "type"),
                     ({"levels": [{"id": "a", "elev": 0}], "els": [{"id": "x", "kind": "floor", "type": "F-SOG6", "level": "a", "poly": [[0, 0], [9, 9], [9, 0], [0, 9]]}]}, "crosses"), ({"levels": [{"id": "a", "elev": "tall"}]}, "number")):
    try:
        bim.clean(wrong)
        check(f"A bad model is refused ({words})", False)
    except bim.ModelError as e:
        check(f"A bad model is refused ({words})", words in str(e), str(e))
rv = bim.clean({"levels": [{"id": "a", "elev": 0}], "els": [{"id": "x", "kind": "roof", "type": "R-SHINGLE", "level": "a", "poly": box[::-1], "edges": [{"pitch": 1}, {"pitch": 2}, {"pitch": 3}, {"pitch": 4}]}]})["els"][0]
sides = {tuple(sorted(map(tuple, (box[::-1][i], box[::-1][(i + 1) % 4])))): i + 1 for i in range(4)}
check("Side slopes stay with their sides when an outline is turned around", all(sides[tuple(sorted(map(tuple, (rv["poly"][i], rv["poly"][(i + 1) % 4]))))] == rv["edges"][i]["pitch"] for i in range(4)))
clash = bim.solve(bim.clean({**{k: box20[k] for k in ("levels",)}, "els": [{"id": "b", "kind": "beam", "type": "B-W12X26", "level": "L1", "a": [0, 5], "b": [20, 5], "offset": 9.5}, {"id": "u", "kind": "duct", "type": "M-DUCT-2414", "level": "L1", "path": [[10, 0], [10, 10]], "z": 9}]}))["warnings"]
check("A duct through a beam is reported", len(clash) == 1 and clash[0].get("clash"))

# ---- IFC, drawings, Excel
M = bim.start_building("house", 44, 28, 2)
S = bim.solve(M)
text = bimifc.write(M, S, bim.types_of(M), bim.marks(M), "2026-01-01T00:00:00")
back = bimifc.read(text.encode())
vol = lambda els, k: sum(e["q"].get("volume", 0) for e in els if e["kind"] == k)
check("The model comes back from its own IFC", near(vol(back["els"], "Wall"), sum(r["q"]["volume"] for r in S["els"].values() if r["kind"] == "wall"), .005) and not any("check" in e for e in back["els"]), len(back["els"]))
import pymupdf
pdf = pymupdf.open(stream=bimsheets.pdf(M, {"name": "House"}, "tabloid"))
words = " ".join(p.get_text() for p in pdf)
check("The PDF has plans, rooms and schedules", len(pdf) >= 4 and "Bedroom" in words and "Level 1" in words and "Doors" in words, len(pdf))
check("The Excel file opens", bimsheets.xlsx(M)[:2] == b"PK")

# ---- Revit files: only what BidLine reads by itself (the building reader is an optional package)
for t, want in (("2' - 6 1/2\"", 2.5417), ('6"', .5), ("762.00", 2.5), ("400 mm", 1.3123), ("wide", None)):
    got = rvtfile._feet(t, "mm")
    check(f"A size written {t!r}", got is None if want is None else near(got, want, 1e-4), got)
fake = os.path.join(os.environ["BIDLINE_HOME"], "x.rvt")
open(fake, "wb").write(b"not a revit file" * 100)
try:
    rvtfile.info(fake)
    check("A file that is not Revit is refused", False)
except ValueError as e:
    check("A file that is not Revit is refused", "not a Revit file" in str(e))

# ---- the web routes
c = server.app.test_client()
pid = c.post("/api/projects", json={"name": "Model test", "state": "NJ"}).get_json()["id"]
u = f"/api/projects/{pid}/model"
check("The window and its files are served", all(c.get(f"/modeler/{f}").status_code == 200 for f in ("", "app.js", "view3d.js", "modeler.css")))
j = c.put(u, json={"model": M}).get_json()
check("A model saves and solves", len(j["sol"]["els"]) == len(M["els"]) and j["sol"]["schedules"])
check("A bad model is refused with its reason", c.put(u, json={"model": {"levels": []}}).status_code == 400)
check("The model is kept with the project", len(c.get(u).get_json()["model"]["els"]) == len(M["els"]))
e = c.get(u + "/estimate/model").get_json()
check("The model is priced", e["total"] > 50000 and e["hours"] > 100, e["total"])
x = c.post(u + "/send/model").get_json()
p = store.load_project(pid)
check("Sent lines are in the takeoff", x["lines"] == len([y for y in p["takeoff"] if y.get("bim") == "model"]) and near(sum(y["total"] for y in p["takeoff"]), e["total"], .001))
c.post(u + "/send/model")
check("Sending again replaces them", len(store.load_project(pid)["takeoff"]) == x["lines"])
check("A fresh send differs from the model in nothing", e.get("differ") == 0 and c.get(u + "/estimate/model").get_json()["differ"] == 0)
w0_ = next(y for y in M["els"] if y["kind"] == "wall")
c.put(u, json={"model": {**M, "els": M["els"] + [{"id": "zzw", "kind": "wall", "type": w0_["type"], "level": w0_["level"], "a": [300, 300], "b": [320, 300]}]}})
check("After the model changes, the estimate says how many lines the project no longer matches", c.get(u + "/estimate/model").get_json()["differ"] > 0)
c.post(u + "/send/model")
check("Sending again clears that", c.get(u + "/estimate/model").get_json()["differ"] == 0)
c.put(u, json={"model": M})
c.post(u + "/send/model")
c.delete(u + "/send/model")
check("They can be taken out", not store.load_project(pid)["takeoff"])
for f in ("export.ifc", "sheets.pdf", "schedules.xlsx"):
    check(f"Export {f}", c.get(f"{u}/{f}").status_code == 200)
r = c.post(u + "/open", data={"file": (io.BytesIO(text.encode()), "house.ifc")})
for _ in range(100):
    s = c.get(u + "/open").get_json()
    if s["state"] != "running":
        break
    time.sleep(.1)
check("An IFC file opens", s["state"] == "done", s.get("error"))
rid = s["ref"]
ref = c.get(f"{u}/ref/{rid}").get_json()
check("Its solids are served", len(c.get(f"{u}/ref/{rid}.pos").data) == ref["meta"]["triangles"] * 36)
check("Its plan is cut", "Wall" in c.get(f"{u}/ref/{rid}/plan?z=4").get_json()["lines"])
picks = {g["key"]: g["suggest"] for g in ref["groups"] if g["suggest"]}
c.put(f"{u}/picks/{rid}", json={"picks": picks})
check("It is priced from the picks", c.get(f"{u}/estimate/{rid}").get_json()["total"] > 10000)
r = c.post(f"{u}/ref/{rid}/adopt", json={"model": bim.new_model()}).get_json()
E0 = [e for e in M["els"] if e["kind"] in ("wall", "door", "window")]
got = {k: len([e for e in r["model"]["els"] if e["kind"] == k]) for k in ("wall", "door", "window")}
check("Opened walls become editable, with their doors and windows", got == {k: len([e for e in E0 if e["kind"] == k]) for k in got}, (got, r["report"]))
sol = bim.solve(r["model"], geometry=False)
q = lambda x, k, m: sum(v["q"].get(m, 0) for v in x["els"].values() if v["kind"] == k)
check("Their areas and lengths are the ones they had", near(q(sol, "wall", "area"), q(S, "wall", "area"), .01 * q(S, "wall", "area")) and near(q(sol, "wall", "length"), q(S, "wall", "length"), 1.5), (q(sol, "wall", "area"), q(S, "wall", "area")))
check("Rooms they close come along", len([e for e in r["model"]["els"] if e["kind"] == "room"]) == len([e for e in M["els"] if e["kind"] == "room"]) and near(q(sol, "room", "area"), q(S, "room", "area"), 5), (q(sol, "room", "area"), q(S, "room", "area")))
walls0 = c.get(f"{u}/estimate/{rid}").get_json()["total"]
keep = c.get(u).get_json()["model"]
c.put(u, json={"model": r["model"]})
check("They are not counted twice", not [g for g in c.get(f"{u}/ref/{rid}/groups").get_json()["groups"] if g["kind"] in ("Wall", "Door", "Window")] and c.get(f"{u}/estimate/{rid}").get_json()["total"] < walls0)
check("The plan under the model leaves them out", "Wall" not in c.get(f"{u}/ref/{rid}/plan?z=4").get_json()["lines"])
again = c.post(f"{u}/ref/{rid}/adopt", json={"model": r["model"]}).get_json()["report"]
check("A second time finds nothing left", again["walls"] == 0 and not again["made"]["wall"], again)
c.put(u, json={"model": keep})
check("It goes away", c.delete(f"{u}/ref/{rid}").status_code == 200 and c.get(f"{u}/ref/{rid}").status_code == 404)
check("Other formats are refused", c.post(u + "/open", data={"file": (io.BytesIO(b"x"), "a.dwg")}).status_code == 400)
check("Paths outside the project are refused", c.get(f"{u}/ref/..%2F..%2Fx.pos").status_code == 404)

# ---- a drawing sheet BidLine has read
import geometry
doc = pymupdf.open(os.path.join(HERE, "sample_floor_plan.pdf"))
pg = doc[0]
seg = geometry.detect_walls(pg.get_drawings(), pg.rect, 18.0, [])
if seg:
    els = bim.from_sheet({"walls": seg, "ppf": 18.0, "h": pg.rect.height}, "L1")
    ws = [e for e in els if e["kind"] == "wall"]
    raw = sum(x["len_ft"] for x in seg)
    check("Walls on a sheet become model walls", ws and bim.clean({**bim.new_model(), "els": els}) and .8 < sum(math.dist(e["a"], e["b"]) for e in ws) / raw < 1.5, f"{len(seg)} lines, {len(ws)} walls, {raw:.0f} ft")
else:
    check("Walls on a sheet become model walls", False, "no wall lines found")

# a wall with a gable top, turned on the plan, a door on the upper level and a window bank
T0 = {**bim.new_model(), "els": [{"id": "w", "kind": "wall", "type": "W-WOOD6-FC", "level": "L1", "a": [3, 2], "b": [27, 20], "height": 24, "prof": [[0, 18], [.5, 24], [1, 18]]},
                                {"id": "d", "kind": "door", "type": "D-WD-3070", "host": "w", "at": 10, "sill": 10}, {"id": "n", "kind": "window", "type": "N-VINYL-4040", "host": "w", "at": 20}]}
s0 = bim.solve(bim.clean(T0))
qw = s0["els"]["w"]["q"]
check("A gable-topped wall", near(qw["area"], 30 * 21 - 21 - 16, .05), qw["area"])
check("A tall wall and its upper door are on the upper plan", s0["els"]["w"].get("on") == ["L1", "L2"] and s0["els"]["d"].get("on") == ["L2"] and not s0["els"]["n"].get("on"))
m2 = base64.b64decode(s0["els"]["w"]["parts"][0]["m"])
tri = [struct.unpack_from("<9f", m2, 36 * i) for i in range(len(m2) // 36)]
f = bimadopt.fit([[t[:3], t[3:6], t[6:]] for t in tri])
check("Its shape is read back from its triangles", not isinstance(f, str) and near(f["net"], qw["area"], .1) and len(f["holes"]) == 2 and near(f["th"], 6.75 / 12, 1e-3) and near(f["s"][1] - f["s"][0], 30, .01), f)
round_wall = G.prism([(10 * math.cos(a / 10), 10 * math.sin(a / 10)) for a in range(16)] + [(9.5 * math.cos(a / 10), 9.5 * math.sin(a / 10)) for a in range(15, -1, -1)], 0, 10)[0]
check("A curved wall is left alone, and says so", bimadopt.fit([[round_wall[i:i + 3], round_wall[i + 3:i + 6], round_wall[i + 6:i + 9]] for i in range(0, len(round_wall), 9)]) == "is curved")
box = lambda x0, x1, y0, y1, z0, z1: [[m[i:i + 3], m[i + 3:i + 6], m[i + 6:i + 9]] for m in [G.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1)[0]] for i in range(0, len(m), 9)]
import numpy as np
hole = bimifc.cut_box(np.array(box(0, 10, 0, .5, 0, 10), float), bimifc._as_box(np.array(box(4, 7, .01, .49, 0, 7), float)))
check("An opening a hair thinner than its wall still goes through", near(bimifc.volume(hole), .5 * (100 - 21), .01), bimifc.volume(hole))


# ---- floors, roofs and glass walls read back from triangles
tris = lambda m: np.array(m, float).reshape(-1, 3, 3)
part = lambda x: tris(unpack(x["m"]))
f = bimadopt._slab_fit(tris(G.prism([(0, 0), (30, 0), (30, 20), (0, 20)], -.5, 0, [[(5, 5), (9, 5), (9, 8), (5, 8)]])[0]), 294)
check("A floor gives back its outline, opening, top and thickness", not isinstance(f, str) and near(sum(abs(G.area(o)) - sum(abs(G.area(h)) for h in hs) for o, hs in f["parts"]), 588, 1e-3) and near(f["th"], .5, .01) and abs(f["z"]) < .01, f)
RT = next(t["id"] for t in bim.library()["types"] if t["kind"] == "roof")
for label, kw in (("flat", {"shape": "flat"}), ("shed", {"shape": "shed", "pitch": 3}), ("gable", {"shape": "gable", "pitch": 6}), ("hip", {"shape": "hip", "pitch": 5}), ("vault", {"shape": "vault"})):
    m0 = bim.clean({**bim.new_model(), "els": [{"id": "r", "kind": "roof", "type": RT, "level": "L1", "poly": [[0, 0], [40, 0], [40, 24], [0, 24]], **kw}]})
    a = bim.solve(m0)["els"]["r"]
    t = np.concatenate([part(x) for x in a["parts"]])
    f = bimadopt._roof_fit(t, bim.types_of(m0)[RT]["thick"] / 12)
    ok = not isinstance(f, str)
    if ok:
        r2 = bim.solve(bim.clean({**bim.new_model(), "els": [{"id": "r", "kind": "roof", "type": RT, "level": "L1", **f["e"]}]}), geometry=False)["els"]["r"]
    check(f"A {label} roof keeps its area when made editable", ok and near(r2["q"]["area"], a["q"]["area"], .01), f if not ok else (r2["q"]["area"], a["q"]["area"], f["e"]["shape"]))

obj = lambda kind, b, typ="Glass", mat="Glass": ({"kind": kind, "type": typ, "mat": mat, "a": .4 if typ == "Glass" else 1, "q": {}}, np.array(box(*b), float))
panes = [obj("Panel or plate", (x + .1, x + 4.9, .2, .3, z + .1, z + 4.9)) for x in (0, 5, 10, 15) for z in (0, 5)]
rods = [obj("Mullion or member", (x - .1, x + .1, 0, .5, 0, 10), "Mullion", "Aluminum") for x in (.1, 5, 10, 15, 19.9)] + [obj("Mullion or member", (0, 20, 0, .5, z - .1, z + .1), "Mullion", "Aluminum") for z in (.1, 5, 9.9)]
f = bimadopt._glass_fit(panes + rods)
check("A glass wall gives back its length, height and mullions", not isinstance(f, str) and near(f["s"][1] - f["s"][0], 20, .02) and near(max(p[1] for p in f["line"]) - f["lo"], 10, .03) and len({round(b[1]) for b in f["bars"] if b[0] == "v"}) == 5, f)
check("A louver screen is not taken for a glass wall", isinstance(bimadopt._glass_fit([obj("Panel or plate", (0, 9, 0, .2, 0, 9), "Louver", "Metal")] + rods), str))

# ---- outlines that follow walls, wall tops that follow levels, mullions, saved views
M = bim.start_building("house", 44, 28, 1)
F0 = [e for e in M["els"] if e.get("follow")]
check("A new building's floor and roof follow its walls", {e["kind"] for e in F0} == {"floor", "roof"})
bim.follow(M)
a0 = {e["id"]: abs(G.area(e["poly"])) for e in F0}
far = max(max(e["a"][0], e["b"][0]) for e in M["els"] if e["kind"] == "wall")
for e in M["els"]:
    if e["kind"] == "wall":
        for p in (e["a"], e["b"]):
            if abs(p[0] - far) < .01:
                p[0] += 6
check("Moving a wall moves them with it", bim.follow(M) == len(F0) and all(near(abs(G.area(e["poly"])) - a0[e["id"]], 6 * 28.5625, .001) for e in F0), [(e["kind"], abs(G.area(e["poly"])) - a0[e["id"]]) for e in F0])
check("Nothing moves the second time", bim.follow(M) == 0)
two = lambda up: bim.solve(bim.clean({"levels": [{"id": "L1", "elev": 0}, {"id": "L2", "elev": 10}, {"id": "L3", "elev": up}], "els": [{"id": "w", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": [0, 0], "b": [10, 0], "top": "L3"}]}))["els"]["w"]["q"]["area"]
check("A wall's top follows its level", near(two(20), 200) and near(two(24), 240), (two(20), two(24)))
SF = next(t["id"] for t in bim.library()["types"] if t["kind"] == "wall" and t.get("grid"))
g = bim.solve(bim.clean({**bim.new_model(), "els": [{"id": "w", "kind": "wall", "type": SF, "level": "L1", "a": [0, 0], "b": [20, 0], "height": 10, "grid": {"w": .2, "v": 5, "h": 5}}]}))["els"]["w"]["q"]
check("Mullions are measured from their spacing", 5 * 10 + 3 * 20 - 8 < g["mullion"] < 5 * 10 + 3 * 20 + 1 and near(g["area"], 200), g)
V = bim.clean({**bim.new_model(), "views": [{"id": "v", "name": "South", "level": "L1", "cam": {"t": [0, 0, 0], "yaw": 1, "pitch": 0, "dist": 50}, "hid": ["w"]}]})["views"]
check("A saved view is kept", V[0]["name"] == "South" and V[0]["cam"]["dist"] == 50 and V[0]["hid"] == ["w"])
DT = {t["id"]: t["sys"] for t in bim.library()["types"] if t["kind"] == "pipe" and t.get("sys")}
A1 = next(iter(DT))
B1 = next(k for k in DT if DT[k] != DT[A1])
MM = bim.clean({**bim.new_model(), "els": [{"id": f"u{i}", "kind": "pipe", "type": t, "level": "L1", "path": [[0, i * 3], [10, i * 3]], "z": 9} for i, t in enumerate((A1, A1, B1))]})
y = {x["name"]: x for t in bim.schedules(MM, bim.solve(MM)) for x in t.get("systems") or []}
check("Pipes are totaled by system", near(y[DT[A1]]["length"], 20) and y[DT[A1]]["runs"] == 2 and near(y[DT[B1]]["length"], 10), y)

# ---- a wall whose layers are drawn as separate solids counts once
one = bim.clean({**bim.new_model(), "els": [{"id": "w", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": [0, 0], "b": [10, 0], "height": 10}]})
text = bimifc.write(one, bim.solve(one), bim.types_of(one), bim.marks(one), "2026-01-01T00:00:00")
half = lambda no, y0, y1: (f"#{no}=IFCCARTESIANPOINT((0.,0.,0.));#{no + 1}=IFCAXIS2PLACEMENT3D(#{no},$,$);#{no + 2}=IFCCARTESIANPOINT((5.,{(y0 + y1) / 2}));#{no + 3}=IFCAXIS2PLACEMENT2D(#{no + 2},$);"
                           f"#{no + 4}=IFCRECTANGLEPROFILEDEF(.AREA.,$,#{no + 3},10.,{y1 - y0});#{no + 5}=IFCDIRECTION((0.,0.,1.));#{no + 6}=IFCEXTRUDEDAREASOLID(#{no + 4},#{no + 1},#{no + 5},10.);\n")
text = re.sub(r"#\d+=IFCRELDEFINESBYPROPERTIES.*\n", "", text)
text = re.sub(r"(IFCSHAPEREPRESENTATION\(#\d+,'Body',)'Tessellation',\(#\d+\)", r"\1'SweptSolid',(#9006,#9016)", text)
i = text.rindex("ENDSEC;")
text = text[:i] + half(9000, -.31771, 0.) + half(9010, 0., .31771) + text[i:]
wl = [e for e in bimifc.read(text.encode())["els"] if e["kind"] == "Wall"]
check("A wall drawn as one solid per layer has the area of one face", len(wl) == 1 and near(wl[0]["q"]["area"], 100, .01) and near(wl[0]["q"]["volume"], 63.5417, .01), wl and wl[0]["q"])
# ---- notes and dimensions on the plan
import json
M = bim.start_building("house", 44, 28, 2)
T = bim.types_of(M)
E1 = {e["id"]: e for e in M["els"]}
right = next(e for e in M["els"] if e["kind"] == "wall" and e["level"] == "L1" and not e.get("base") and e["a"][0] == e["b"][0] == 44)
left = next(e for e in M["els"] if e["kind"] == "wall" and e["level"] == "L1" and not e.get("base") and e["a"][0] == e["b"][0] == 0)
front = next(e for e in M["els"] if e["kind"] == "wall" and e["level"] == "L1" and not e.get("base") and e["a"][1] == e["b"][1] == 0)
dr = next(e for e in M["els"] if e["kind"] == "door" and e["host"] == front["id"])
hf = T[right["type"]]["thick"] / 24
dw = (dr.get("w") or T[dr["type"]]["w"]) / 2
M["marks_on"] = [{"id": "d", "kind": "dim", "level": "L1", "pts": [{"p": [-hf, 5]}, {"p": [dr["at"] - dw, 0]}, {"p": [dr["at"] + dw, 0]}, {"p": [44 + hf, 5]}], "u": [1, 0], "off": -12, "total": True},
                 {"id": "n", "kind": "note", "level": "L1", "p": [50, 9], "text": "Match the siding", "tip": {"p": [44, 6]}},
                 {"id": "f", "kind": "dim", "level": "L1", "pts": [{"p": [60, 60]}, {"p": [70, 60]}], "u": [2, 0], "off": 3}, {"id": "x", "kind": "note", "level": "gone", "p": [0, 0], "text": "lost"}]
M = bim.clean(json.loads(json.dumps(M)))
bim.settle(M)
A = {a["id"]: a for a in bim.annotations(M, None, "L1")}
val = lambda a, n=0: [round(x["ft"], 3) for x in a["rows"][n]["parts"]]
check("A dimension reads the walls and the door", val(A["d"]) == [round(dr["at"] - dw + hf, 3), round(2 * dw, 3), round(44 + hf - dr["at"] - dw, 3)] and near(val(A["d"], 1)[0], 44 + 2 * hf, 1e-3), (val(A["d"]), val(A["d"], 1)))
D0 = next(m for m in M["marks_on"] if m["id"] == "d")
check("Its points are tied to the walls that stand there, not to the foundation under them", [q.get("el") for q in D0["pts"]] == [left["id"], dr["id"], dr["id"], right["id"]], D0["pts"])
check("Its words are feet and inches", A["d"]["rows"][0]["parts"][1]["text"] == bim.bimnotes.feet(2 * dw) and [bim.bimnotes.feet(x) for x in (12.5, 3 + 1 / 192, .99999, -2)] == ["12'-6\"", "3'-0 1/16\"", "1'-0\"", "-2'-0\""])
check("A mark on a level that is gone is left out", "x" not in {m["id"] for m in M["marks_on"]})
for e in M["els"]:
    if e["kind"] == "wall" and e["level"] == "L1":
        for q in (e["a"], e["b"]):
            q[0] += 5 if q[0] == 44 else 0
next(e for e in M["els"] if e["id"] == dr["id"])["at"] += 2
M = bim.clean(M)
bim.settle(M)
B = {a["id"]: a for a in bim.annotations(M, None, "L1")}
check("It changes when a wall and a door move", [round(b - a, 3) for a, b in zip(val(A["d"]), val(B["d"]))] == [2, 0, 3] and near(val(B["d"], 1)[0] - val(A["d"], 1)[0], 5, 1e-3), val(B["d"]))
check("A note moves with what it points at", B["n"]["p"] == [55, 9] and B["n"]["tip"] == [49, 6], B["n"])
check("Points tied to nothing stay", val(B["f"]) == [10] and B["f"]["rows"][0]["a"] == [60, 63])
c0, s0 = math.cos(.5), math.sin(.5)
for e in M["els"]:
    if e["kind"] == "wall":
        e["a"], e["b"] = ([q[0] * c0 - q[1] * s0, q[0] * s0 + q[1] * c0] for q in (e["a"], e["b"]))
M = bim.clean(M)
bim.settle(M)
C1 = {a["id"]: a for a in bim.annotations(M, None, "L1")}
check("It stays square to its walls when the building is turned", all(near(a, b, 1e-3) for a, b in zip(val(B["d"]), val(C1["d"]))) and near(C1["d"]["u"][0], c0, 1e-6), (val(C1["d"]), C1["d"]["u"]))
M["els"] = [e for e in M["els"] if e["id"] not in (right["id"], dr["id"]) and e.get("host") != right["id"]]
M = bim.clean(M)
bim.settle(M)
check("Deleting what it measures leaves the dimension where it was", all(near(a, b, 1e-3) for a, b in zip(val(C1["d"]), val(next(a for a in bim.annotations(M, None, "L1") if a["id"] == "d")))))
words = " ".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(M, {"name": "Notes"}, "tabloid")))
check("Both print on the plan", "Match the siding" in words and bim.bimnotes.feet(2 * dw) in words)
j = c.put(u, json={"model": M}).get_json()
check("They are saved with the model", [m["id"] for m in j["model"]["marks_on"]] == ["d", "n", "f"])
bad = c.put(u, json={"model": {**M, "marks_on": [{"id": "q", "kind": "dim", "level": "L1", "pts": [{"p": [0, 0]}], "u": [1, 0]}]}})
check("A dimension without two points is refused", bad.status_code == 400 and "two points" in bad.get_json()["error"])

# ---- stairs and railings: sizes worked out by hand
import bimstair, bimsteps  # noqa: E402
M = bim.new_model("Stairs")
S1 = {"id": "s1", "kind": "stair", "type": "S-WOOD", "level": "L1", "p": [0, 0], "dir": 0}
M["els"] = [S1, {**S1, "id": "s2", "p": [0, 20], "shape": "L", "w": 4}, {**S1, "id": "s3", "p": [0, 40], "shape": "U", "turn": "right", "gap": 1, "type": "S-STEEL"},
            {**S1, "id": "s4", "p": [40, 0], "shape": "spiral", "type": "S-SPIRAL"}, {**S1, "id": "s5", "p": [40, 40], "shape": "straight", "rest": True, "first": 6, "landing": 5, "type": "S-PRECAST", "dir": 90}]
M = bim.clean(M)
z = bim.solve(M)
q = {i: r["q"] for i, r in z["els"].items()}
sl = lambda n, r, t=11: math.hypot((n - 1) * t / 12, (n - 1) * r / 12)
check("A 10 ft rise takes 16 risers of 7 1/2 in for wood and 18 of 6 2/3 in for steel", q["s1"]["risers"] == 16 and near(q["s1"]["riser_in"], 7.5) and q["s3"]["risers"] == 18 and near(q["s3"]["riser_in"], 20 / 3, 1e-4))
check("A straight stair runs 15 treads of 11 in, with two sides of guardrail on its slope", near(q["s1"]["run"], 13.75) and near(q["s1"]["guard"], 2 * sl(16, 7.5), 1e-4), q["s1"])
check("An L has a square landing and one tread less", near(q["s2"]["landing"], 16) and near(q["s2"]["run"], 14 * 11 / 12, 1e-4))
check("Its outer guardrail goes around the landing, its inner one does not", near(q["s2"]["guard"], 4 * sl(8, 7.5) + 8, 1e-4), q["s2"]["guard"])
check("A U's landing is as wide as both flights and the space between", near(q["s3"]["landing"], 4 * 9) and near(q["s3"]["guard"], 4 * sl(9, 20 / 3) + 1 + 4 + 9 + 4, 1e-4), q["s3"])
check("A stair stays clear of the floor plan's outline rules", all(G.simple(r["plan"]["poly"]) for r in z["els"].values()) and near(abs(G.area(z["els"]["s3"]["plan"]["poly"])), 2 * 4 * 8 * 11 / 12 + 36, 1e-4))
check("A spiral around a post uses taller steps", q["s4"]["risers"] == 13 and q["s4"]["riser_in"] < 9.5)
check("A landing halfway splits the flights where told", near(q["s5"]["landing"], 20) and near(q["s5"]["run"], 16 * 11 / 12, 1e-4) and q["s5"]["flights"] == 2)
box = lambda i: [[f(v[k::3]) for k in range(3)] for v in [[x for p in z["els"][i]["parts"] for x in unpack(p["m"])]] for f in (min, max)]
b = box("s2")
check("Its steps end at the level above", near(max(p[2] for p in bimstair.side(bimstair.layout(M["els"][1], bim.types_of(M)["S-WOOD"], 10), True)), 10), b)
b = box("s5")
check("It climbs the way it is turned", near(b[1][1], 40 + 16 * 11 / 12 + 5, 1e-3) and near(b[0][0], 38, 1e-3) and near(b[1][0], 42, 1e-3), b)
solid = {"color": "#888888", "w": 4, "build": "solid", "waist": 12}
pt, _, qq, _ = bimstair.stair({"p": [0, 0], "w": 4}, solid, 1.25, 0)
check("A two-riser concrete step is a block one tread deep", near(qq["volume"], 4 * 11 / 12 * .625) and near(G.mesh_volume(pt[0]["m"]), qq["volume"]), qq["volume"])

R1 = {"kind": "railing", "type": "H-PICKET", "level": "L1"}
M["els"] += [{**R1, "id": "h1", "stair": "s3", "side": "left"}, {**R1, "id": "h2", "path": [[0, 80], [30, 80], [30, 90]]}, {**R1, "id": "h3", "type": "H-GLASS", "path": [[0, 100], [12, 100]], "rise": [0, 5]}, {**R1, "id": "h4", "type": "H-HAND", "stair": "s1", "side": "right"}]
M = bim.clean(M)
z = bim.solve(M)
q2 = {i: r["q"] for i, r in z["els"].items()}
check("A railing's length follows its slope", near(q2["h2"]["length"], 40) and near(q2["h3"]["length"], 13) and near(q2["h4"]["length"], sl(16, 7.5), 1e-4), q2["h4"])
check("Posts stand at most 5 ft apart, with one at each corner", q2["h2"]["posts"] == 9)
check("Balusters leave less than 4 in clear", q2["h2"]["balusters"] >= 40 * 12 / 4.625 - 2 and 40 * 12 / (q2["h2"]["balusters"] + 2) - .625 < 4, q2["h2"]["balusters"])
check("A stair's own guardrail leaves out the side that has a railing", near(q2["s3"]["guard"], q["s3"]["guard"] - bimstair.length(bimstair.side(bimstair.layout(M["els"][2], bim.types_of(M)["S-STEEL"], 10), True, 0)), 1e-4) and q2["s3"]["guard"] < q["s3"]["guard"])
rows = {}
for l in bim.lines(M, z):
    rows[l["code"]] = rows.get(l["code"], 0) + l["qty"]
check("Both are priced once", near(rows["STL-GUARD"], sum(q2[i]["guard"] for i in ("s3", "s4", "s5")) + q2["h1"]["length"] + q2["h2"]["length"], 1e-3) and near(rows["WD-STAIR"], 32), rows)
tabs = {t["kind"]: t for t in bim.schedules(M, z)}
check("They have schedules", len(tabs["stair"]["rows"]) == 5 and len(tabs["railing"]["rows"]) == 4 and tabs["railing"]["rows"][0]["mark"] == "H1")
M2 = bim.clean({**M, "els": [e for e in M["els"] if e["id"] != "s3"]})
check("A railing goes with its stair", "h1" not in {e["id"] for e in M2["els"]})
moved = json.loads(json.dumps(M))
next(e for e in moved["els"] if e["id"] == "s3")["p"] = [100, 40]
check("And moves with it", near(min(p[0] for p in bim.solve(bim.clean(moved), geometry=False)["els"]["h1"]["plan"]["path"]) - min(p[0] for p in z["els"]["h1"]["plan"]["path"]), 100, 1e-6))
steep = bim.clean({**M, "els": [{**S1, "risers": 12}]})
check("Risers over the usual limit are pointed out", any("risers" in w["text"] for w in bim.solve(steep, geometry=False)["warnings"]))
try:
    bim.clean({**M, "els": [{**R1, "id": "x", "path": [[0, 0]]}]})
    check("A railing without two points is refused", False)
except bim.ModelError as e:
    check("A railing without two points is refused", "two points" in str(e))
words = " ".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(M, {"name": "Stairs"}, "tabloid")))
check("They print on the plan and in the schedules", "UP 18R" in words and "Railings" in words)

# written as IFC, read back and measured from the triangles alone
ref = bimifc.read(bimifc.write(M, z, bim.types_of(M), bim.marks(M), "2026-01-01T00:00:00").encode())
ref["id"] = "r00000001"
pos = np.asarray(ref["pos"]).reshape(-1, 3, 3)
out = bimadopt.adopt(ref, pos, bim.new_model())
back = bim.solve(out["model"], geometry=False)["els"]
st = [r["q"] for r in back.values() if r["kind"] == "stair"]
check("Every stair comes back from its shape", out["report"]["made"]["stair"] == 5 and sorted(x["risers"] for x in st) == sorted(q[i]["risers"] for i in q), out["report"]["why"])
check("With its treads and landings, and the width between its stringers", all(any(abs(x["width"] - y["width"]) < .3 and near(x["landing"], y["landing"], .08) and near(x["run"], y["run"], .03) for x in st) for y in q.values()), [(x["risers"], x["width"], round(x["landing"], 2), round(x["run"], 2)) for x in st])
rl = [r["q"]["length"] for r in back.values() if r["kind"] == "railing"]
check("Every railing comes back at its length", len(rl) == 4 and all(near(a, b, .03) for a, b in zip(sorted(rl), sorted(q2[i]["length"] for i in ("h1", "h2", "h3", "h4")))), (sorted(rl), sorted(q2[i]["length"] for i in ("h1", "h2", "h3", "h4"))))
check("Railings on a stair are tied to it again", sum(1 for e in out["model"]["els"] if e.get("stair")) == 2)
check("What was made editable leaves the opened model", set(out["model"]["taken"]["r00000001"]) == {i for i, e in enumerate(ref["els"]) if e["kind"] in ("Stair", "Railing")})
g = {x["type"]: x for x in bim.groups(ref)}
check("An opened model counts its risers and prices them", sum(x["q"].get("risers", 0) for x in g.values()) == sum(x["risers"] for x in q.values()))

# ---------------------------------------------------------------- curved walls
import bimarc  # noqa: E402
W4 = "W-WOOD4"
t4 = bim.types_of(bim.new_model())[W4]["thick"] / 12
first = lambda k: next(t["id"] for t in bim.library()["types"] if t["kind"] == k)
wall = lambda i, a, b, bulge=0, t=W4: {"id": i, "kind": "wall", "type": t, "level": "L1", "a": a, "b": b, **({"bulge": bulge} if bulge else {})}
built = lambda els: bim.clean({**bim.new_model(), "els": els})
quarter = math.tan(math.pi / 8)
M = built([wall("c", [10, 0], [0, 10], quarter), wall("x", [0, 0], [10, 0]), wall("y", [0, 10], [0, 0]),
           {"id": "d", "kind": "door", "type": first("door"), "host": "c", "at": 5}, {"id": "w", "kind": "window", "type": first("window"), "host": "c", "at": 11}, {"id": "r", "kind": "room", "level": "L1", "p": [3, 3]}])
z = bim.solve(M)
e = z["els"]
mesh = lambda r: sum(G.mesh_volume(unpack(p["m"])) for p in r["parts"])
check("A curved wall is measured along its curve", near(e["c"]["q"]["radius"], 10) and near(e["c"]["q"]["length"], 5 * math.pi, 2e-3), e["c"]["q"])
check("Its solid holds the volume it is priced for", near(mesh(e["c"]), e["c"]["q"]["volume"], 3e-3), (mesh(e["c"]), e["c"]["q"]["volume"]))
inner = 10 - t4 / 2
check("A room follows the curve", near(e["r"]["q"]["area"], math.pi * inner ** 2 / 4 - inner * t4 + t4 ** 2 / 4, 5e-3) and not z["warnings"], e["r"]["q"])
M2 = built([wall("a", [10, 0], [-10, 0], 1), wall("b", [-10, 0], [10, 0], 1), {"id": "r", "kind": "room", "level": "L1", "p": [3, 3]}])
z2 = bim.solve(M2)
check("Two half circles close a round room", near(z2["els"]["r"]["q"]["area"], math.pi * inner ** 2, 5e-3) and len(z2["shells"]) == 1, z2["els"]["r"]["q"])
arc = bimarc.Arc((0, 0), (10, 0), -2.0)
check("Points go to the curve and back", all(all(near(a, b, 1e-6) or abs(a - b) < 1e-6 for a, b in zip(arc.flat(arc.at(*q)), q)) for q in ((3, .2), (arc.L - 1, -.3), (1, .1))))
try:
    built([wall("c", [0, 0], [.4, 0], 1)])
    check("A curve tighter than the wall is thick is refused", False)
except bim.ModelError:
    check("A curve tighter than the wall is thick is refused", True)

W6 = "W-WOOD6-FC"
M = built([wall("c", [10, 0], [0, 10], quarter, W6), wall("x", [0, 0], [10, 0], 0, W6), wall("y", [0, 10], [0, 0], 0, W6),
           {"id": "d", "kind": "door", "type": first("door"), "host": "c", "at": 5}, {"id": "w", "kind": "window", "type": first("window"), "host": "c", "at": 11}, wall("s", [40, 0], [60, 0], -1.8, W6)])
z = bim.solve(M)
ref = bimifc.read(bimifc.write(M, z, bim.types_of(M), bim.marks(M), "2026-01-01T00:00:00").encode())
ref["id"] = "r00000002"
out = bimadopt.adopt(ref, np.asarray(ref["pos"]).reshape(-1, 3, 3), bim.new_model())
back = bim.solve(out["model"], geometry=False)["els"]
got = sorted((round(r["q"]["radius"], 1), round(r["q"]["length"], 1)) for r in back.values() if r["kind"] == "wall" and r["q"].get("radius"))
want = sorted((round(z["els"][i]["q"]["radius"], 1), round(z["els"][i]["q"]["length"], 1)) for i in "cs")
check("Curved walls come back from their shape", out["report"]["made"]["wall"] == 4 and len(got) == 2 and all(near(a, b, .02) for g, w in zip(got, want) for a, b in zip(g, w)), (got, want, out["report"]["why"]))
check("With their door and window", sum(1 for r in back.values() if r["kind"] in ("door", "window")) == 2)

# a 30 x 20 room over a 30 x 20 room, with a 12 x 3 stair opening between them
def two(hole, *more):
    els = [{**wall(f"{l}{i}", a, b), "level": l} for l in ("L1", "L2") for i, (a, b) in enumerate([([0, 0], [30, 0]), ([30, 0], [30, 20]), ([30, 20], [0, 20]), ([0, 20], [0, 0])])]
    els.append({"id": "f", "kind": "floor", "type": first("floor"), "level": "L2", "poly": [[0, 0], [30, 0], [30, 20], [0, 20]], "holes": [hole] if hole else []})
    m = built(els + [{"id": f"r{l}", "kind": "room", "level": l, "p": [25, 3], "name": "Hall", "floor": "FLR-LVT", "ceiling": "CLG-GWB"} for l in ("L1", "L2")] + list(more))
    s = bim.solve(m, geometry=False)
    return s["els"], {x["code"]: x["qty"] for x in bim.lines(m, s) if x["code"] in ("FLR-LVT", "CLG-GWB")}


well, split = [[8, 5], [20, 5], [20, 8], [8, 8]], {**wall("in", [15, 0], [15, 20]), "level": "L2"}
(whole, l0), (cut, l1) = two(None), two(well)
q0, q1, q2 = whole["rL2"]["q"], cut["rL1"]["q"], cut["rL2"]["q"]
check("A stair opening is not floor of the room around it", near(q0["area"] - q2["area"], 36) and near(q2["ceiling"], q0["ceiling"]), (q0["area"], q2["area"]))
check("Nor ceiling of the room under it", near(q0["area"], q1["area"]) and near(q0["area"] - q1["ceiling"], 36), q1)
check("Flooring and ceiling are each priced without it", near(l0["FLR-LVT"] - l1["FLR-LVT"], 36, .01) and near(l0["CLG-GWB"] - l1["CLG-GWB"], 36, .01), (l0, l1))
a, b = two(None, split)[0]["rL2"]["q"]["area"], two(well, split)[0]["rL2"]["q"]["area"]
check("Only the part of an opening inside the room is left out", 12 < a - b < 15.01, a - b)

for rise in (9, 10.04, 12):
    M = built([{"id": "s", "kind": "stair", "type": "S-WOOD", "level": "L1", "p": [0, 0], "w": 3, "shape": "straight"}])
    M["levels"][1]["elev"] = rise
    r = bim.solve(M, geometry=False)["els"]["s"]
    x, n = min(p[0] for p in r["plan"]["well"]), r["q"]["risers"]
    clear = rise - 1.1 - rise / n * (x / (r["q"]["tread_in"] / 12) + 1)
    check(f"The opening over a straight stair leaves 6'-8\" at {rise} ft", clear >= 6.66, round(clear, 2))

# ---------------------------------------------------------------- winding steps
wound = {}
for name, k in {"L": {"shape": "L", "wind": 3}, "Lr": {"shape": "L", "wind": 3, "turn": "right"}, "U": {"shape": "U", "wind": 6, "type": "S-PRECAST"}}.items():
    M = built([{"id": "s", "kind": "stair", "type": "S-WOOD", "level": "L1", "p": [0, 0], "w": 3, **k}])
    r = bim.solve(M)
    lay = bimstair.layout(M["els"][0], bim.types_of(M)[M["els"][0]["type"]], 10)
    wound[name] = (r["els"]["s"], lay, r["warnings"], M)
check("Winding steps are counted", [wound[k][0]["q"]["winders"] for k in ("L", "Lr", "U")] == [3, 3, 6])
flat = {n: bim.solve(built([{"id": "s", "kind": "stair", "type": "S-WOOD", "level": "L1", "p": [0, 0], "w": 3, "shape": "L", **k}]), geometry=False)["els"]["s"]["q"] for n, k in {"landing": {}, "wound": {"wind": 3}}.items()}
check("They climb the same height in the same risers", flat["landing"]["risers"] == flat["wound"]["risers"] and flat["wound"]["run"] < flat["landing"]["run"], flat)
for k, (r, lay, warn, m) in wound.items():
    a, b = (sum(abs(G.area(w)) for l in lay["land"] for w in l["wind"]), sum((l["box"][1] - l["box"][0]) * (l["box"][3] - l["box"][2]) for l in lay["land"]))
    check(f"The wedges fill the turn ({k})", near(a, b, 1e-6), (a, b))
    check(f"Both sides climb to the top ({k})", all(near(bimstair.side(lay, s)[-1][2], 10, .08) for s in (True, False)) and all(p[2] <= q[2] + 1e-6 for s in (True, False) for p, q in zip(bimstair.side(lay, s), bimstair.side(lay, s)[1:])))
    check(f"Steps that come to a point are pointed out ({k})", any("point" in w["text"] for w in warn), warn)
m = wound["L"][3]
ref = bimifc.read(bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00").encode())
ref["id"] = "r00000003"
out = bimadopt.adopt(ref, np.asarray(ref["pos"]).reshape(-1, 3, 3), bim.new_model())
r = [x["q"] for x in bim.solve(out["model"], geometry=False)["els"].values() if x["kind"] == "stair"]
check("A stair with winding steps comes back with them", len(r) == 1 and r[0].get("winders") == 3 and r[0]["risers"] == wound["L"][0]["q"]["risers"], (r, out["report"]["why"]))

# ---------------------------------------------------------------- ducts, pipes and sprinklers
def runs(*els):
    m = built([{"id": f"q{i}", "level": "L1", **e} for i, e in enumerate(els)])
    return m, bim.solve(m)


pipe = lambda path, **k: {"kind": "pipe", "type": "P-SPR", "path": path, "z": 9, **k}
duct = lambda path, **k: {"kind": "duct", "type": "M-DUCT-2414", "path": path, "z": 9, **k}
fits = lambda s, n=0: s["mep"]["systems"][n]["fittings"]
solid = lambda s, i: sum(G.mesh_volume(unpack(p["m"])) for p in s["els"][i]["parts"])
m, s = runs(pipe([[0, 0], [20, 0]], size="4 in"), pipe([[5, 0], [5, 8]], size="1 in"), pipe([[12, -5], [12, 5]], size="1-1/2 in"), pipe([[20, 0], [30, 0]], size="2 in"))
check("Pipes that touch get a tee, a cross and a reducer", sorted(fits(s).values()) == [1, 1, 1] and {k.split()[-1] for k in fits(s)} == {"tee", "cross", "reducer"}, fits(s))
check("Ends with nothing on them are listed", len(s["mep"]["open"]) == s["mep"]["systems"][0]["open"] == 5, s["mep"]["open"])
m, s = runs(pipe([[0, 0], [20, 0]]), pipe([[5, -5], [5, 8]], z=10))
check("A pipe that passes over another is not joined", not fits(s))
m, s = runs(pipe([[0, 0], [20, 0]]), pipe([[5, 0], [5, 8]], type="P-CU-CW"))
check("Two systems are not joined", len(s["mep"]["systems"]) == 2 and not fits(s) and not fits(s, 1))
m, s = runs(pipe([[0, 0], [10, 0], [10, 0], [10, 8]], zs=[9, 9, 19, 19], size="2 in"))
r = s["els"]["q0"]
check("A riser counts in the length, with an elbow at each end", near(r["q"]["length"], 28) and near(r["q"]["rise"], 10) and fits(s) == {"90 degree elbow": 2}, r["q"])
check("A riser shows on both floors", r["on"] == ["L1", "L2"] and len(r["plan"]["rise"]) == 1, r["on"])
check("The pipe is drawn as long as it is counted", near(solid(s, "q0"), math.pi * (2.375 / 24) ** 2 * 28, .12), solid(s, "q0"))
m, s = runs(duct([[0, 0], [20, 0], [20, 15]]), duct([[20, 15], [20, 30]], w=1, d=10 / 12), duct([[10, 0], [10, -10]], w=1, d=10 / 12))
check("Ducts get an elbow, a transition and a takeoff", {k: v for k, v in fits(s).items()} == {"90 degree elbow": 1, "transition": 1, "takeoff": 1}, fits(s))
check("A duct is weighed by its own size", near(s["els"]["q1"]["q"]["surface"], 2 * (1 + 10 / 12) * 15) and s["els"]["q0"]["q"]["surface"] > 200)
names = [r["type"] for x in bim.schedules(m, s) if x["kind"] == "duct" for r in x["rows"]]
check("A duct is named by the size it is drawn at", "Supply duct, insulated, 12 x 10 in" in names, names)
m, s = runs(pipe([[0, 0], [30, 0]], size="6 in"), pipe([[0, 9], [30, 9]], size="1 in"), duct([[0, 20], [20, 20], [20, 30]], type="M-SPIRAL-SA", size="10 in"))
L = {x["code"]: x["qty"] for x in bim.lines(m, s)}
check("Each size is priced as its own size", near(L.get("FP-SCH10-6", 0), 30) and near(L.get("FP-SCH40-1", 0), 30) and near(L.get("HV-SPIRAL10", 0), 30) and near(L.get("HV-SPIRALFTG", 0), 1), L)
import trades  # noqa: E402
A, of = {a["code"]: a for a in store.load_data("assemblies.json")} if isinstance(store.load_data("assemblies.json"), list) else store.load_data("assemblies.json"), trades.csi_index()
want = {"HV": "23-hvac", "PL": "22-plumbing", "FP": "21-fire", "EL": "26-electrical", "FU": "11-equipment"}      # fuel lines stay with the pumps they feed
bad = [(t["id"], x[0]) for t in bim.library()["types"] if t["kind"] in ("duct", "pipe") or t.get("head") for z in t.get("sizes") or [t] for x in z.get("cost", []) if trades.trade_of_line({"code": x[0]}, A, of) != want.get(x[0][:2])]
check("Every duct, pipe and head goes to its own trade", not bad, bad)

# ---------------------------------------------------------------- ducts and pipes of an opened building become runs
def stick(kind, a, b, w, d=None, **k):
    d = d or w
    t = np.array(bimmep._stick(a, b, {"w": w / 12, "d": d / 12, "round": k.pop("round", False)})[0], float).reshape(-1, 3, 3)
    p = t.reshape(-1, 3)
    return {"kind": kind, "name": kind, "type": k.pop("type", f"{kind} Types:Standard"), "level": 0, "c": "#888888", "src": "file", "q": {"length": math.dist(a, b)} if "fitting" not in kind else {}, "box": [p.min(axis=0).tolist(), p.max(axis=0).tolist()], "tri": t, **k}


def opened(els):
    n = 0
    for i, e in enumerate(els):
        e |= {"i": i + 1, "cls": "", "t0": n, "tn": len(e["tri"])}
        n += len(e["tri"])
    return {"id": "r00000004", "els": els, "levels": [{"id": 0, "name": "Level 1", "elev": 0}]}, np.concatenate([e.pop("tri") for e in els])


def made_of(els, **k):
    out = bimadopt.adopt(*opened(els), bim.new_model(), **k)
    return out, [e for e in out["model"]["els"] if e["kind"] in ("duct", "pipe")], bim.solve(out["model"])


SA = {"name": "Mechanical Supply Air 1", "type": "Supply Air", "kind": "ventilation"}
def elbow(ports=True):          # a duct, an elbow, a duct, a reducer and a smaller duct, with a tap for a branch in the first one
    P = lambda *x: {"ends": [list(q) for q in x], "sys": SA} if ports else {"sys": SA}
    return [stick("Duct", (0, 0, 9), (9, 0, 9), 24, 12, **P([0, 0, 9, None], [9, 0, 9, 1], [4, 0, 9, 5])),
            stick("Duct fitting", (9, 0, 9), (10.9, 1, 9), 12, 12, **P([9, 0, 9, 0], [10, 1, 9, 2])),
            stick("Duct", (10, 1, 9), (10, 10, 9), 24, 12, **P([10, 1, 9, 1], [10, 10, 9, 3])),
            stick("Duct fitting", (10, 10, 9), (10, 11, 9), 20, 12, **P([10, 10, 9, 2], [10, 11, 9, 4])),
            stick("Duct", (10, 11, 9), (10, 20, 9), 16, 12, **P([10, 11, 9, 3], [10, 20, 9, None])),
            stick("Duct fitting", (4, 1, 9), (4, 1.4, 9), 12, 10, **P([4, 1, 9, 0], [4, 1.4, 9, 6])),
            stick("Duct", (4, 1.4, 9), (4, 8, 9), 12, 10, **P([4, 1.4, 9, 5], [4, 8, 9, 7])),
            stick("Air outlet", (4, 8, 8.5), (4, 8, 9), 24, 24, type="Supply Diffuser:24x24", ends=[[4, 8, 9, 6]] if ports else [])]


for how in (True, False):
    out, R, s = made_of(elbow(how))
    say = "with" if how else "without"
    g = next(x for x in s["mep"]["systems"] if x["kind"] == "duct")
    check(f"Opened ducts become joined runs ({say} connections in the file)", len(R) == 3 and g["runs"] == 3 and g["fittings"] == {"90 degree elbow": 1, "transition": 1, "takeoff": 1}, (len(R), g["fittings"]))
    main = max(R, key=lambda e: len(e["path"]))
    check(f"An elbow becomes the corner of one run ({say})", len(main["path"]) == 3 and near(main["path"][1][0], 10, .01) and near(main["path"][1][1], 0, .01), main["path"])
    check(f"Their length runs through the fittings ({say})", near(g["length"], 10 + 20 + 8, .02), g["length"])
    check(f"They keep their size, height and system ({say})", (main["w"], main["d"], main["z"], g["name"]) == (2, 1, 9, "Supply air"), main)
    check(f"All of it leaves the opened building ({say})", out["model"]["taken"]["r00000004"] == list(range(8)), out["model"]["taken"])
check("An end on an outlet is not an open end", len(bim.solve(made_of(elbow())[0]["model"])["mep"]["open"]) == 2)
L = {x["code"]: x["qty"] for x in bim.lines(out["model"], s)}
check("Opened ducts are priced by weight, insulation and outlet", L.get("HV-DUCT", 0) > 100 and L.get("HV-DUCT-INS", 0) > 150 and L.get("HV-DIFF") == 1, L)
one = made_of(elbow(), only={0})[0]
check("One duct alone can be made editable, and its elbow stays until both sides are", one["model"]["taken"]["r00000004"] == [0], one["model"]["taken"])
CW = {"name": "Domestic Cold Water 1", "type": "Domestic Cold Water", "kind": "domesticcoldwater"}
for od, how in ((1.05, "outside"), (.75, "nominal")):
    out, R, s = made_of([stick("Pipe", (0, 0, 9), (9.9, 0, 9), od, round=True, sys=CW, ends=[[0, 0, 9, None], [9.9, 0, 9, 1]]), stick("Pipe fitting", (9.9, 0, 9), (10, 0, 9.1), 1, sys=CW, ends=[[9.9, 0, 9, 0], [10, 0, 9.1, 2]]),
                         stick("Pipe", (10, 0, 9.1), (10, 0, 15), od, round=True, sys=CW, ends=[[10, 0, 9.1, 1], [10, 0, 15, 3]]), stick("Plumbing fixture", (10, 0, 15), (10, 0, 16), 12)])
    check(f"A pipe turns up into a riser, sized by its {how} diameter", len(R) == 1 and R[0].get("size") == "3/4 in" and near(s["els"][R[0]["id"]]["q"]["length"], 16, .01) and near(s["els"][R[0]["id"]]["q"]["rise"], 6, .01), R)
    check("Its fixture end is not open", len(s["mep"]["open"]) == 1 and bim.types_of(out["model"])[R[0]["type"]]["sys"] == "Cold water", s["mep"]["open"])
odd = made_of([stick("Duct", (0, 0, 9), (9, 0, 9), 24, 12), {**stick("Duct", (0, 5, 9), (9, 5, 9), 24, 12), "tri": np.array(G.prism([(0, 5), (9, 5), (0, 9)], 8, 9)[0], float).reshape(-1, 3, 3)}])[0]
check("A duct that is not one stays, with the reason", odd["report"]["made"]["duct"] == 1 and odd["report"]["left"][0]["why"] == "is neither round nor rectangular", odd["report"]["left"])
m = built([{"id": "a", "kind": "pipe", "type": "P-SPR", "level": "L1", "path": [[0, 0], [10, 0]], "z": 9}, {"id": "b", "kind": "pipe", "type": "P-SPR", "level": "L1", "path": [[11, 0], [20, 0]], "z": 9}])
txt = bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00")
seg = re.findall(r"#(\d+)=\s*IFCPIPESEGMENT\(", txt)
port = "".join(f"#{n}=IFCCARTESIANPOINT(({x},0.,9.));#{n + 1}=IFCAXIS2PLACEMENT3D(#{n},$,$);#{n + 2}=IFCLOCALPLACEMENT($,#{n + 1});#{n + 3}=IFCDISTRIBUTIONPORT('p{n}',$,'P',$,$,#{n + 2},$,.SOURCE.,.PIPE.,$);" for n, x in ((900000, "10."), (900010, "11.")))
port += f"#900020=IFCRELNESTS('n1',$,$,$,#{seg[0]},(#900003));#900021=IFCRELNESTS('n2',$,$,$,#{seg[1]},(#900013));#900022=IFCRELCONNECTSPORTS('c1',$,$,$,#900003,#900013,$);#900023=IFCDISTRIBUTIONSYSTEM('s1',$,'Fire 1',$,'Fire Protection Wet',$,.FIREPROTECTION.);#900024=IFCRELASSIGNSTOGROUP('g1',$,$,$,(#{seg[0]},#{seg[1]}),$,#900023);"
k = txt.rindex("ENDSEC;")
back = [e for e in bimifc.read((txt[:k] + port + "\n" + txt[k:]).encode())["els"] if e["kind"] == "Pipe"]
check("Connections and systems are read from the file", [e["ends"][0][3] is not None and near(e["ends"][0][0], x, .01) and e["sys"]["type"] == "Fire Protection Wet" for e, x in zip(back, (10, 11))] == [True, True], [(e.get("ends"), e.get("sys")) for e in back])

T = {t["id"]: t for t in bim.library()["types"]}
for name, poly, table, most in (("office", [[0, 0], [40, 0], [40, 28], [0, 28]], "light", 225), ("shop", [[0, 0], [40, 0], [40, 28], [0, 28]], "ordinary", 130), ("L-shaped", [[0, 0], [60, 0], [60, 20], [30, 20], [30, 45], [0, 45]], "light", 225)):
    els, dx, dy = bimmep.fill([tuple(p) for p in poly], T["I-HEAD-P"], T["P-SPR"], "L1", 9.5, table)
    H = [e["p"] for e in els if e["kind"] == "item"]
    check(f"Heads cover the {name}", all(G.inside(p, poly) for p in H) and dx * dy <= most + 1e-6 and max(dx, dy) <= 15 + 1e-6 and len(H) * most >= abs(G.area(poly)), (len(H), dx, dy))
    far = max(min(math.dist((x + .5, y + .5), h) for h in H) for x in range(60) for y in range(45) if G.inside((x + .5, y + .5), poly))
    check(f"No spot of the {name} is far from a head", far <= math.hypot(7.5, 7.5) + .01, round(far, 2))
    s = bim.solve(built([{**e, "id": f"f{i}"} for i, e in enumerate(els)]))
    check(f"Its heads all sit on pipe ({name})", s["mep"]["systems"][0]["outlets"] == len(H) and not any("sprinkler" in w["text"].lower() for w in s["warnings"]), [w["text"] for w in s["warnings"]])
m, s = runs(pipe([[0, 0], [20, 0]]), {"kind": "item", "type": "I-HEAD-P", "p": [5, 0]}, {"kind": "item", "type": "I-HEAD-P", "p": [8, 0]})
check("Heads closer than 6 feet are pointed out", any("6" in w["text"] for w in s["warnings"]), [w["text"] for w in s["warnings"]])
m, s = runs(pipe([[0, 0], [20, 0]]), {"kind": "item", "type": "I-HEAD-P", "p": [5, 0]}, pipe([[0, 30], [20, 30]]), {"kind": "item", "type": "I-HEAD-P", "p": [5, 30]})
m2, s2 = runs(pipe([[0, 0], [20, 0]]), {"kind": "item", "type": "I-HEAD-P", "p": [5, 0]}, pipe([[0, 30], [20, 30]]), {"kind": "item", "type": "I-HEAD-P", "p": [5, 30]}, pipe([[0, 0], [0, 30]]))
check("Sprinkler pipe left on its own is pointed out until it is joined", any("2 pieces" in w["text"] for w in s["warnings"]) and not any("pieces" in w["text"] for w in s2["warnings"]))
s = bim.solve(bim.start_building("office", 90, 60, 3), geometry=False)
check("The starter office has one sprinkler system on a riser", not s["warnings"] and s["mep"]["systems"][1]["rise"] > 20, ([w["text"] for w in s["warnings"]], s["mep"]["systems"][1]))
box = [wall("a", [0, 0], [40, 0]), wall("b", [40, 0], [40, 28]), wall("c", [40, 28], [0, 28]), wall("d", [0, 28], [0, 0])]
m = built(box)
q = {"model": m, "level": "L1", "at": [20, 14], "head": "I-HEAD-P", "pipe": "P-SPR", "z": 9.5, "hazard": "light"}
r = c.post("/api/modeler/heads", json=q)
check("A room is filled from the window", r.status_code == 200 and r.get_json()["spaces"][0]["heads"] == 6, r.get_json())
check("Outside any room is refused", c.post("/api/modeler/heads", json={**q, "at": [90, 90]}).status_code == 400)
m["els"] += [{**e, "id": f"h{i}"} for i, e in enumerate(r.get_json()["els"])]
check("A room with heads is left alone", c.post("/api/modeler/heads", json={**q, "model": m, "at": None}).get_json()["skipped"] == 1)
words = [p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(bim.clean(m), {"name": "Pipes"}, "tabloid"))]
check("Pipes get a sheet of their own", "Level 1 services plan" in words[1] and '1"' in words[1] and '1"' not in words[0].splitlines(), words[1][:200])

# heating and chilled water pipe has its own price at every size up to 12 in, and nothing is priced a size down before that
import bimruns
asm = engine.assemblies()
for tid in ("P-HWS", "P-HWR"):
    S = {x["n"]: [c[0] for c in x["cost"]] for x in T[tid]["sizes"]}
    check(f"{tid} sizes", {n: c[0] for n, c in S.items()} == {"1 in": "HV-CU1", "2 in": "HV-STL2", "4 in": "HV-STL4", "6 in": "HV-STL6", "8 in": "HV-STL8",
                                                             "10 in": "HV-STL10", "12 in": "HV-STL12"} and all(k in asm for c in S.values() for k in c), S)
    got = {n: (z["n"], small) for n in ("5 in", "6 in", "10 in", "12 in", "14 in") for z, small in [bimruns._near(T[tid]["sizes"], float(n[:-3]), n)]}
    check(f"{tid} takes the same or the next larger size", got == {"5 in": ("6 in", False), "6 in": ("6 in", False), "10 in": ("10 in", False),
                                                                "12 in": ("12 in", False), "14 in": ("12 in", True)}, got)

# ---- a whole system laid out by itself, sized by its flow
import bimlayout
check("Duct sizes", 12.2 < bimlayout.round_duct(700) < 13 and bimlayout.duct_size(700, 14)[1] <= 14 and abs(bimlayout.same_as(20, 14) - 18.2) < .2, (bimlayout.round_duct(700), bimlayout.duct_size(700)))
check("A shallower duct is wider", bimlayout.duct_size(3000, 10)[0] > bimlayout.duct_size(3000, 20)[0] and bimlayout.duct_size(3000, 10)[1] <= 10)
check("Demand levels off as fixtures are added", bimlayout.demand(40, False) < 40 * .8 and bimlayout.demand(10, True) > bimlayout.demand(10, False), bimlayout.demand(40, False))


def laid(m, sysn, start, turn=0, **k):
    m = bim.clean(m)
    T = bim.types_of(m)
    r = bimlayout.lay(m, bim.solve(m, geometry=False), T, "L1", sysn, start, **k)
    new = bim.clean({**m, "els": [{**e, **({"cfm": r["set"][e["id"]]} if e["id"] in r["set"] else {})} for e in m["els"] if e["id"] not in r["drop"]] + [{**e, "id": f"{sysn}{len(m['els'])}_{i}"} for i, e in enumerate(r["els"])]})
    return r, new, bim.solve(new)


def reached(r, m, to):          # every outlet or fixture has a run that ends at it, and every run hangs on the rest
    tips = [p for e in r["els"] if e["kind"] in ("duct", "pipe") for p in (e["path"][0], e["path"][-1])]
    return all(any(math.dist(p, q) < .35 for q in tips) for p in to)


def shrinks(r, T):              # nothing gets larger further along
    size = lambda e: (lambda s: s["w"] * s["d"])(bimmep.part(e, T[e["type"]]))
    R = [e for e in r["els"] if e["kind"] in ("duct", "pipe") and not T[e["type"]].get("flex")]
    return all(size(b) <= size(a) + 1e-6 for a in R for b in R if a is not b and math.dist(a["path"][-1], b["path"][0]) < .01 and math.dist(a["path"][0], a["path"][-1]) > .1 and math.dist(b["path"][0], b["path"][-1]) > .1)


import bimmep
TT = bim.types_of({"types": []})
a = 25
rot = lambda p: [round(p[0] * math.cos(math.radians(a)) - p[1] * math.sin(math.radians(a)), 4), round(p[0] * math.sin(math.radians(a)) + p[1] * math.cos(math.radians(a)), 4)]
straight = [wall("a", [0, 0], [60, 0]), wall("b", [60, 0], [60, 40]), wall("c", [60, 40], [0, 40]), wall("d", [0, 40], [0, 0]), wall("e", [0, 20], [60, 20])]
for name, W, at in (("square", straight, [30, 20]), ("turned", [{**w, "a": rot(w["a"]), "b": rot(w["b"])} for w in straight], rot([30, 20]))):
    r, m, z = laid(built(W), "supply", at, place=True, comes="up")
    out = [e["p"] for e in r["els"] if e["kind"] == "item"]
    q = r["report"]
    sy = next(g for g in z["mep"]["systems"] if g["name"] == "Supply air")
    check(f"Supply air in a {name} building reaches every outlet", len(out) >= 8 and reached(r, m, out) and not [x for x in z["mep"]["open"] if x["sys"] == "Supply air"] and sy["outlets"] == len(out), (len(out), sy, z["mep"]["open"][:3]))
    check(f"Its airflow is the floor's in a {name} building", 2200 < q["total"] < 2500 and q["out"] == 0, q)
    check(f"Its ducts get smaller away from the unit in a {name} building", shrinks(r, TT) and q["placed"] == len(out))
    if name == "square":
        keep, length, j_ok = m, sy["length"], q
check("The layout is the same building turned", abs(sy["length"] - length) < 2.5 and len(out) == sum(e["kind"] == "item" for e in keep["els"]), (sy["length"], length))
high = bim.clean({**keep, "levels": [{**l, "elev": l["elev"] * 1.4} for l in keep["levels"]]})
r, m, z = laid(high, "return", [33, 20], place=True, comes="up")
check("Return ducts clear the supply ducts", not r["report"]["meets"] and not [w for w in z["warnings"]] and r["report"]["z"] > 0, (r["report"], [w["text"] for w in z["warnings"]]))
try:
    laid(keep, "supply", [30, 20], place=True)
    check("A finished system is left alone", False)
except bimlayout.LayoutError as e:
    check("A finished system is left alone", "already connected" in str(e), e)
r, m, z = laid(keep, "supply", [2, 20], place=True, replace=True)
check("Take out first lays it out again", len(r["drop"]) == sum(e["kind"] == "duct" for e in keep["els"]) and not r["report"]["placed"] and shrinks(r, TT), r["report"])
one = next(e["id"] for e in keep["els"] if e["kind"] == "item")
keep["els"] = [{**e, "cfm": 900} if e["id"] == one else e for e in keep["els"]]
r, m, z = laid(keep, "supply", [2, 20], only={one}, replace=True)
check("Only what is selected, at the airflow typed on it", r["report"]["outlets"] == 1 and r["report"]["total"] == 900, r["report"])

fix = [("I-WC", [5, 2]), ("I-LAV", [9, 2]), ("I-SHOWER", [5, 8]), ("I-SINK", [50, 2]), ("I-WH", [56, 38])]
m0 = built(straight + [{"id": f"f{i}", "kind": "item", "type": t, "level": "L1", "p": p, "rot": 0} for i, (t, p) in enumerate(fix)])
r, m, z = laid(m0, "cold", [59, 39])
check("Cold water reaches the fixtures and the heater", r["report"]["outlets"] == 5 and reached(r, m, [p for _, p in fix]) and shrinks(r, TT), r["report"])
r, m, z = laid(m0, "hot", [56, 38])
check("Hot water goes only where it is used", r["report"]["outlets"] == 3, r["report"])
r, m, z = laid(m0, "waste", [5, 12], comes="down")
W = [e for e in r["els"] if e["kind"] == "pipe"]
up = [e for e in W if math.dist(e["path"][0], e["path"][-1]) > 3]
check("Waste falls toward the stack, and a toilet gets 3 in", all(e["zs"][-1] > e["zs"][0] for e in up) and any(e.get("size") == "3 in" for e in W) and max(e["zs"][0] for e in up) < 0 and not z["mep"]["open"], (r["report"], z["mep"]["open"]))
r2, _, _ = laid(m0, "cold", [59, 39], public=True)
check("Flush valves need larger pipe", r2["report"]["gpm"] > 25, r2["report"])

r, m, z = laid(built(straight), "supply", [30, 20], place=True, rate=12, deep=8)
check("Too much air for one duct is pointed out", "wide" in r["report"] and "wide" not in j_ok, r["report"].get("wide"))

pid2 = c.post("/api/projects", json={"name": "Layout", "state": "NJ"}).get_json()["id"]
q = {"model": built(straight), "pid": pid2, "level": "L1", "system": "supply", "start": [30, 20], "place": True, "comes": "up"}
r = c.post("/api/modeler/layout", json=q)
j = r.get_json()
check("The window gets the layout with its price", r.status_code == 200 and j["report"]["cost"]["total"] > 5000 and j["report"]["lb"] > 300 and not any("id" in e for e in j["els"]), j.get("report") or j)
for wrong in ({"system": "steam"}, {"level": "L9"}, {"start": None}, {"rate": 500}, {"system": "waste"}):
    w = c.post("/api/modeler/layout", json={**q, **wrong})
    check(f"Refused with words: {list(wrong)[0]}", w.status_code == 400 and len(w.get_json()["error"]) > 10, w.get_json())


# ---- sections and elevations placed with a line
import bimcut
import bimgeom


def ring_area(v, key=None):
    n = {i for i, (k, _) in enumerate(v["els"]) if key is None or k == key}
    return sum(sum((1 if i == 0 else -1) * abs(bimgeom.area(r)) for i, r in enumerate(sorted(c["rings"], key=lambda r: -abs(bimgeom.area(r))))) for c in v["cut"] if c["n"] in n)


def seen_from(m, a, b, **k):
    m = bim.clean({**m, "cuts": [{"id": "c", "name": "A", "a": a, "b": b, **k}]})
    s = bim.solve(m)
    return bimcut.view(bimcut.own(s), m["cuts"][0], m["levels"], m["grids"], bim.cut_rooms(m, s), picture=False), s


box = [wall("a", [0, 0], [40, 0]), wall("b", [40, 0], [40, 28]), wall("c", [40, 28], [0, 28]), wall("d", [0, 28], [0, 0]), wall("e", [0, 14], [40, 14])]
m = built(box + [{"id": "r1", "kind": "room", "level": "L1", "p": [10, 20], "name": "Back"}, {"id": "r2", "kind": "room", "level": "L1", "p": [10, 5], "name": "Front"}])
m["grids"] = [{"id": "g1", "name": "1", "a": [0, -5], "b": [0, 33]}, {"id": "g2", "name": "2", "a": [40, -5], "b": [40, 33]}, {"id": "g3", "name": "B", "a": [-5, 28], "b": [45, 28]}]
v, s = seen_from(m, [-3, 7], [43, 7])
thick = T[next(e for e in m["els"] if e["id"] == "d")["type"]]["thick"] / 12
high = s["els"]["d"]["z"][1] - s["els"]["d"]["z"][0]
check("A section cuts the walls it goes through, at their real size", v["sees"] and {v["els"][c["n"]][0] for c in v["cut"]} == {"b", "d"} and abs(ring_area(v, "d") - thick * high) < .02, (ring_area(v, "d"), thick * high))
check("It shows the wall behind and hides what that wall hides", "e" in {v["els"][x[0]][0] for x in v["lines"]} and not any(v["els"][x[0]][0] == "c" and 4 < x[1] < 42 and 4 < x[3] < 42 and 1 < min(x[2], x[4]) and max(x[2], x[4]) < high - 1 for x in v["lines"]), [(v["els"][x[0]][0], *x[1:]) for x in v["lines"]])
check("Grid lines, levels and the room it goes through are named", [(g["name"], g["u"]) for g in v["grids"]] == [("1", 3.0), ("2", 43.0)] and [r["name"] for r in v["rooms"]] == ["Front"] and v["levels"][0]["z"] == 0, (v["grids"], v["rooms"], v["levels"]))
w, _ = seen_from(m, [43, 7], [-3, 7])
check("Turned around it looks the other way, mirrored", [g["u"] for g in w["grids"]] == [43.0, 3.0] and "a" in {w["els"][x[0]][0] for x in w["lines"]} and "e" not in {k for k, _ in w["els"]}, w["grids"])
w, _ = seen_from(m, [-3, -6], [43, -6])
check("Outside the building it is an elevation", not w["sees"] and bimcut.title({"name": "A"}, w) == "Elevation A" and {w["els"][x[0]][0] for x in w["lines"]} >= {"a"} and not {w["els"][x[0]][0] for x in w["lines"]} & {"e", "c"}, sorted({w["els"][x[0]][0] for x in w["lines"]}))
w, _ = seen_from(m, [-3, 7], [43, 7], depth=3)
check("It sees only as far as asked", not any(w["els"][x[0]][0] == "e" for x in w["lines"]) and w["cut"], len(w["lines"]))
w, _ = seen_from(m, [10, 7], [30, 7])
check("It is as wide as its line", not w["cut"] and all(-.01 <= x[k] <= 20.01 for x in w["lines"] for k in (1, 3)), w["box"])
w, _ = seen_from(m, [5, 3], [30, 28])
check("A slanted line cuts a wall longer", abs(ring_area(w, "e") - T[m["els"][4]["type"]]["thick"] / 12 * high * math.sqrt(2)) < .02, ring_area(w, "e"))
sq = np.array([[[0, 0], [2, 0]], [[2, 0], [2, 2]], [[2, 2], [0, 2]], [[0, 2], [0, 0]], [[2, 0], [4, 0]], [[4, 0], [4, 2]], [[4, 2], [2, 2]], [[2, 2], [2, 0]], [[9, 9], [9, 12]]], float)
shut, loose = bimcut.rings(sq)
check("Solids of one object that touch are drawn as one", len(shut) == 1 and abs(abs(bimgeom.area(shut[0])) - 8) < 1e-6 and len(loose) == 1, (shut, loose))
for name, rows in (("repeats an id", [{"id": "x", "a": [0, 0], "b": [9, 0]}] * 2), ("too short", [{"id": "x", "a": [0, 0], "b": [.2, 0]}]), ("no end", [{"id": "x", "a": [0, 0]}])):
    try:
        bim.clean({**m, "cuts": rows})
        check(f"A section line that is wrong is refused: {name}", False)
    except bim.ModelError as e:
        check(f"A section line that is wrong is refused: {name}", len(str(e)) > 10, e)

home = bim.start_building("house", 44, 28, 2)
home["cuts"] = [{"id": "c1", "name": "A", "a": [-4, 10], "b": [48, 10]}, {"id": "c2", "name": "B", "a": [-4, -6], "b": [48, -6], "title": "Front of the house"}]
home = bim.clean(home)
pages = [p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(home, {"name": "Cuts"}, "tabloid"))]
check("Sections and elevations are sheets of the PDF, to scale", any("Section A" in t and "Level 2" in t and "9'-6\"" in t and "Scale 1/4" in t for t in pages) and any("Front of the house" in t for t in pages), [t[:30] for t in pages])
r = c.post("/api/modeler/cut", json={"model": home, "id": "c1"})
j = r.get_json()
check("The window gets the view and its picture", r.status_code == 200 and j["sees"] and len(j["cut"]) > 8 and len(j["img"]) > 1000 and len(j["ids"]) > 500, r.status_code)
r = c.post("/api/modeler/cut", json={"model": home, "id": "c1", "hid": [j["els"][j["cut"][0]["n"]][0]], "pdf": True})
check("One view prints alone", r.status_code == 200 and r.data[:4] == b"%PDF")
check("A line that is gone is said so", c.post("/api/modeler/cut", json={"model": home, "id": "zz"}).status_code == 400)

ifc = bimifc.read(bimifc.write(m, bim.solve(bim.clean(m)), bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00").encode())
R = bimcut.opened({"id": "r1", "els": ifc["els"]}, ifc["pos"].reshape(-1, 3, 3), ifc["lines"].reshape(-1, 2, 3), (100, 0, 0))
w = bimcut.view(R, {"a": [97, 7], "b": [143, 7]}, picture=False)
check("An opened building is cut the same way, where it was moved to", w["sees"] and abs(ring_area(w) - 2 * thick * high) < .05, (ring_area(w), 2 * thick * high))

# ---------------------------------------------------------------- tags, and notes and dimensions on sections
import bimnotes, bimtags  # noqa: E402
home = bim.start_building("house", 44, 28, 2)
home["cuts"] = [{"id": "c1", "name": "A", "a": [-4, 10], "b": [48, 10]}, {"id": "c2", "name": "B", "a": [-4, -6], "b": [48, -6]}]
door, wide = next(e["id"] for e in home["els"] if e["kind"] == "door"), next(e["id"] for e in home["els"] if e["kind"] == "wall")
home["tags"] = {"door": "mark", "window": "size", "room": "full", "off": [door, wide, "gone"], "moved": {door: [1, 2], "gone": [1, 1]}, "junk": 1}
h = bim.clean(home)
check("Tag settings keep only what is there to tag", h["tags"] == {"door": "mark", "window": "size", "room": "full", "off": [door], "moved": {door: [1, 2]}}, h["tags"])
check("No kind tagged means no tags", "tags" not in bim.clean({**home, "tags": {"off": [door]}}) and "tags" not in bim.clean({**home, "tags": "x"}))
h["tags"] = {"door": "mark", "window": "size", "room": "full"}
pages = [p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(h, {"name": "Tags"}, "tabloid"))]
n = {k: sum(e["kind"] == k for e in h["els"]) for k in ("door", "window", "room")}
mk = bim.marks(h)
plans = " ".join(pages[:2]).split()
check("Every door, window and room is tagged once on the plans", all(plans.count(mk[e["id"]]) == 1 for e in h["els"] if e["kind"] in n), [mk[e["id"]] for e in h["els"] if e["kind"] in n and plans.count(mk[e["id"]]) != 1])
check("A tag gives the size and a room its ceiling", "4'-0\" x 4'-0\"" in pages[0] and "Ceiling" in pages[0])
front = next(t for t in pages if "Elevation B" in t).split()
check("An elevation tags what faces it and is not hidden", "D1" in front and sum(t.startswith("N") and t[1:].isdigit() for t in front) == 8 and "D2" not in front, front)
h["tags"]["off"] = [door]
check("A hidden tag is not printed", mk[door] not in pymupdf.open(stream=bimsheets.pdf(h, {"name": "Tags"}))[0].get_text().split())

rnd = random.Random(4)
tags, walls = [], [[(0, 100), (900, 100), (900, 106), (0, 106)], [(0, 200), (900, 200), (900, 206), (0, 206)]]
for i in range(20):
    tags.append({"id": f"d{i}", "w": 24, "h": 12, "fixed": None, "c": (40 + i * 42, 103 if i % 2 else 203), "u": (1, 0), "hw": 12, "ht": 3, "leaf": 24, "swing": rnd.choice((1, -1)), "first": 1})
tags.append({"id": "m", "w": 24, "h": 12, "fixed": (300, 150), "c": (300, 103), "u": (1, 0), "hw": 9, "ht": 3, "leaf": 0, "swing": 1, "first": 1})
tags += [{"id": f"r{i}", "w": 60, "h": 40, "small": (30, 12), "fixed": None, "p": (x + 5, 150), "poly": [(x, 106), (x + w, 106), (x + w, 200), (x, 200)]} for i, (x, w) in enumerate(((0, 300), (300, 300), (600, 40)))]
at = bimtags.lay(tags, walls, [])
size = lambda t: t["small"] if at[t["id"]][2] else (t["w"], t["h"])
box = lambda t: (*at[t["id"]][:2], size(t)[0] / 2, size(t)[1] / 2)
check("Tags stand clear of one another and of walls", not any(bimtags._over(box(a), box(b)) > .01 for i, a in enumerate(tags) for b in tags[:i]) and not any(bimtags._hit(box(t), [(bimtags.bounds(w), w) for w in walls]) for t in tags))
check("One that was moved stays, and a small room says less", at["m"][:2] == (300, 150) and at["r2"][2] and not at["r0"][2], at["r2"])

w1 = [e for e in home["els"] if e["kind"] == "wall" and e["level"] == "L1" and e["a"][0] == e["b"][0] == 44][0]
face = 44 + T[w1["type"]]["thick"] / 24
home["marks_on"] = [{"id": "h", "kind": "dim", "cut": "c1", "way": "z", "off": 3, "total": True, "pts": [{"p": [-4, 10, l["elev"]]} for l in home["levels"]]},
                    {"id": "x", "kind": "dim", "cut": "c1", "way": "x", "off": -6, "pts": [{"p": [0, 10, 3], "el": "grid:" + home["grids"][0]["id"]}, {"p": [face, 10, 3], "el": w1["id"]}]},
                    {"id": "n", "kind": "note", "cut": "c1", "p": [20, 10, 30], "text": "Read me", "tip": {"p": [face, 10, 4], "el": w1["id"]}},
                    {"id": "gone", "kind": "note", "cut": "c9", "p": [20, 10, 30], "text": "Left out"}]
h = bim.clean(home)
bimnotes.tie_cuts(h, bim.solve(h))
D0 = {d["id"]: d for d in bimnotes.drawn(h, "c1")}
z = [l["elev"] for l in h["levels"]]
check("Heights between levels on a section", [p["ft"] for p in D0["h"]["rows"][0]["parts"]] == [round(b - a, 4) for a, b in zip(z, z[1:])] and D0["h"]["rows"][1]["parts"][0]["ft"] == z[-1], D0["h"]["rows"])
check("A mark goes with its section line", set(D0) == {"h", "x", "n"} and not bimnotes.drawn(h, "c2") and not bimnotes.drawn(h, "L1"))
check("Across, from a grid line to a wall's face", abs(D0["x"]["rows"][0]["parts"][0]["ft"] - face) < .001, D0["x"]["rows"])
h["levels"][1]["elev"] += 1
for e in h["els"]:
    if e["id"] == w1["id"]:
        e["a"][0] += 2
        e["b"][0] += 2
h = bim.clean(h)
bimnotes.tie_cuts(h, bim.solve(h))
D1 = {d["id"]: d for d in bimnotes.drawn(h, "c1")}
check("They follow the level and the wall, and a note its object", abs(D1["h"]["rows"][0]["parts"][0]["ft"] - z[1] - 1) < .001 and abs(D1["x"]["rows"][0]["parts"][0]["ft"] - face - 2) < .001 and abs(D1["n"]["p"][0] - D0["n"]["p"][0] - 2) < .001, (D1["x"]["rows"], D1["n"]["p"]))
h["cuts"][0]["a"], h["cuts"][0]["b"] = h["cuts"][0]["b"], h["cuts"][0]["a"]
D2 = {d["id"]: d for d in bimnotes.drawn(h, "c1")}
check("Turned around, a note stands mirrored and lengths stay", abs(D2["n"]["p"][0] + D1["n"]["p"][0] - 52) < .001 and D2["x"]["rows"][0]["parts"][0]["ft"] == D1["x"]["rows"][0]["parts"][0]["ft"])
r = c.post("/api/modeler/cut", json={"model": h, "id": "c1", "pdf": True})
t = pymupdf.open(stream=r.data)[0].get_text()
check("They print on the section's sheet", "Read me" in t and D1["x"]["rows"][0]["parts"][0]["text"] in t, t[:300])
r = c.post("/api/modeler/solve", json={"model": home})
check("The window gets the tied points back", r.status_code == 200 and all(q.get("lev") for q in r.get_json()["model"]["marks_on"][0]["pts"]))
for name, q in (("no height", {"p": [1, 2]}), ("not numbers", {"p": ["a", 1, 2]})):
    try:
        bim.clean({**home, "marks_on": [{"id": "q", "kind": "note", "cut": "c1", "text": "x", **q}]})
        check(f"A wrong mark on a section is refused: {name}", False)
    except bim.ModelError as e:
        check(f"A wrong mark on a section is refused: {name}", len(str(e)) > 10, e)

# ---------------------------------------------------------------- ceilings as objects
import bimflow
import bimphase

box = lambda w, d, **k: bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 12}], "els": [
    *({"id": f"w{i}", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate((([0, 0], [w, 0]), ([w, 0], [w, d]), ([w, d], [0, d]), ([0, d], [0, 0])))),
    {"id": "r", "kind": "room", "level": "L1", "p": [w / 2, d / 2], "ceiling": "CLG-ACT", "floor": "FLR-LVT", "height": 9, **k}]})
LID = {"id": "lid", "kind": "ceiling", "type": "L-ACT22", "level": "L1", "poly": [[1, 1], [2, 1], [2, 2]], "p": [10, 8]}


def priced(m):                  # {code: quantity}, all lines of a code together
    out = {}
    for r in bim.lines(m, bim.solve(m)):
        out[r["code"]] = out.get(r["code"], 0) + r["qty"]
    return out


m = box(20, 16)
half = bim.types_of(m)["W-STUD4"]["thick"] / 12        # two half walls
inner = (20 - half) * (16 - half)
A0 = priced(m)
m["els"].append(json.loads(json.dumps(LID)))
m = bim.clean(m)
bim.follow(m)
s = bim.solve(m)
check("A ceiling fills its room to the walls", abs(s["els"]["lid"]["q"]["area"] - inner) < .02, (s["els"]["lid"]["q"]["area"], inner))
A1 = priced(m)
check("A drawn ceiling takes the place of the room's own, once", abs(A1["CLG-ACT"] - A0["CLG-ACT"]) < .1 and abs(A0["CLG-ACT"] - inner) < .1, (A0, A1))
check("Its height is the room's height", s["els"]["r"]["q"]["height"] == 9 and s["els"]["r"]["lids"] and s["els"]["lid"]["z"][0] == 9)
for e in m["els"]:
    if e["id"] == "w1":
        e["a"][0] = e["b"][0] = 24
    elif e["id"] == "w0":
        e["b"][0] = 24
    elif e["id"] == "w2":
        e["a"][0] = 24
bim.follow(m)
check("It follows when a wall moves", abs(bim.solve(m)["els"]["lid"]["q"]["area"] - (24 - half) * (16 - half)) < .02)
lid = next(e for e in m["els"] if e["id"] == "lid")
lid["holes"] = [[[5, 5], [7, 5], [7, 8], [5, 8]]]
check("An opening comes off its area", abs(bim.solve(m)["els"]["lid"]["q"]["area"] - (24 - half) * (16 - half) + 6) < .02)
lid["z"] = 13
check("A ceiling above the next floor is pointed out", any("above the next level" in w["text"] if isinstance(w, dict) else "above the next level" in str(w) for w in bim.solve(m)["warnings"]))
lid["z"] = 8.5
t = next(t for t in bim.schedules(m, bim.solve(m)) if t["kind"] == "ceiling")
check("The schedule gives its height and area", t["rows"][0]["vals"][0] == 8.5 and t["cols"][0] == "Height, ft", t)
pages = [p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(m, {"name": "Ceilings"}))]
check("Ceilings print on a plan of their own", any("eiling plan" in p and "8'-6" in p for p in pages), [p[:60] for p in pages])
check("Ceilings go out to IFC", "IFCCOVERING(" in str(bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), time.time())))

# ---------------------------------------------------------------- phases of a remodel
m = box(20, 16)
m["els"] += [{"id": "d", "kind": "door", "type": "D-HM-3070", "host": "w0", "at": 4}, {"id": "q", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [12, 0], "b": [12, 16]}, {"id": "qd", "kind": "door", "type": "D-HM-3070", "host": "q", "at": 8}]
m = bim.clean(m)
for e in m["els"]:
    e["phase"] = "old"
check("An existing building costs nothing", not priced(bim.clean(m)), priced(m))
by = {e["id"]: e for e in m["els"]}
by["q"]["phase"] = "demo"
s = bim.solve(m)
P = priced(m)
qa = s["els"]["q"]["q"]
check("What comes out with a wall is out too", s["els"]["qd"]["ph"] == "demo" and bimphase.phases(m["els"])["qd"] == "demo")
check("Taking out a partition is priced by its removal line only", P and all(k.startswith(("DEMO", "SEL-DEMO", "X")) or "DEMO" in k for k in P), P)
check("The room is one again after the work", len([x for x in s["spaces"] if x["level"] == "L1"]) == 1 and abs(s["els"]["r"]["q"]["area"] - inner) < .05, s["spaces"])
by["d"]["phase"] = "demo"
n = len(bim.lines(m, bim.solve(m)))
P2 = priced(m)
check("A door taken out of a wall that stays leaves a hole to close", s["els"]["w0"]["ph"] == "old" and set(P2) - set(P), (P, P2))
by["d"]["phase"] = "old"
m["els"].append({"id": "nw", "kind": "window", "type": next(t for t, v in bim.types_of(m).items() if v["kind"] == "window"), "host": "w2", "at": 10})
m = bim.clean(m)
P3 = priced(m)
check("A new window in a standing wall is bought, and its opening cut", P3["WIN-VINYL"] == 1 and abs(P3["DEMO-PART"] - P["DEMO-PART"] - bim.solve(m)["els"]["nw"]["q"]["area"]) < .02, (P, P3))
by = {e["id"]: e for e in m["els"]}
by["r"].update(phase="old", strip=["floor", "ceiling"])
P4 = priced(bim.clean(m))
check("Floor and ceiling taken out of a room, nothing new put in", abs(P4.get("DEMO-FLR", 0) - inner) < .1 and P4.get("DEMO-CLG") and "FLR-LVT" not in P4 and "CLG-ACT" not in P4, P4)
by["r"].pop("phase")
P5 = priced(bim.clean(m))
check("New finishes after the old ones", abs(P5["FLR-LVT"] - inner) < .1 and abs(P5["DEMO-FLR"] - inner) < .1, P5)
t = next(t for t in bim.schedules(m, bim.solve(m)) if t["kind"] == "wall")
ph = {k: v[0] for k, v in t["phases"]}
check("The wall schedule adds up each phase by itself", set(ph) == {"old", "demo"} and abs(ph["demo"] - qa["length"]) < .01, t["phases"])
check("No phase column without a remodel", not next(t for t in bim.schedules(home, bim.solve(home)) if t["kind"] == "wall").get("phases"))
pages = [p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(m, {"name": "Remodel"}))]
check("The removal plan is the first plan", any("emoval" in p for p in pages) and next(i for i, p in enumerate(pages) if "emoval" in p) == 0, [p[:80] for p in pages])
T = bim.types_of(m)
check("A type's own removal lines win", bimphase.removal({**T["W-STUD4"], "demo": [["DEMO-CLG", "area", 2]]})[0] == ("DEMO-CLG", "area", 2) and bimphase.removal(T["W-STUD4"]))
try:
    bim.clean({**m, "els": [{**by["w0"], "phase": "later"}]})
    odd = bim.clean({**m, "els": [{**by["w0"], "phase": "later"}]})["els"][0].get("phase")
    check("An unknown phase is not kept", odd is None, odd)
except bim.ModelError:
    check("An unknown phase is not kept", True)

# ---------------------------------------------------------------- drawn runs sized by flow
def feed(*xs, **k):             # a main along y = 10 with an outlet of 400 CFM on a branch at each x
    return bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 14}], "els": [
        {"id": "m", "kind": "duct", "type": "M-DUCT-2414", "level": "L1", "path": [[0, 10], [xs[-1], 10]], "z": 10, **k},
        *({"id": f"b{i}", "kind": "duct", "type": "M-DUCT-1210", "level": "L1", "path": [[x, 10], [x, 4]], "z": 10} for i, x in enumerate(xs)),
        *({"id": f"o{i}", "kind": "item", "type": "I-DIFF", "level": "L1", "p": [x, 4], "cfm": 400, "z": 9} for i, x in enumerate(xs))]})


def flown(m, run="m", **k):
    r = bimflow.size(m, bim.solve(m, geometry=False), bim.types_of(m), run, **k)
    put = {e["id"]: e for e in r["put"]}
    return r["report"], bim.clean({**m, "els": [put.get(e["id"], e) for e in m["els"]] + [{**e, "id": f"y{i}"} for i, e in enumerate(r["add"])]})


T = bim.types_of(feed(20, 40, 60))
m = feed(20, 40, 60)
r, n = flown(m, start=[0, 10])
main = sorted((e for e in n["els"] if e["kind"] == "duct" and e["path"][0][1] == e["path"][-1][1] == 10), key=lambda e: e["path"][0][0])
check("The main is cut where its flow drops", r["outlets"] == 3 and r["total"] == 1200 and [e["path"][0][0] for e in main] == [0, 20, 40] and r["split"] == 2, (r, main))


def loss(q, w, d):              # friction in inches of water in 100 ft, from the usual formula for galvanized duct
    w, d = w * 12, d * 12
    e = 1.30 * (w * d) ** .625 / (w + d) ** .25
    return .109136 * q ** 1.9 / e ** 5.02


L = [loss(q, e["w"], e["d"]) for q, e in zip((1200, 800, 400), main)]
check("Every stretch keeps to the friction rate, and none is far too big", all(.03 < x <= .088 for x in L), L)
length = lambda m: sum(math.dist(a, b) for e in m["els"] if e["kind"] == "duct" for a, b in zip(e["path"], e["path"][1:]))
check("Not a foot is lost or added", abs(length(n) - length(m)) < .001 and abs(sum(x[1] for x in r["sizes"]) - sum(x[2] for x in r["sizes"])) < .3, r["sizes"])
check("Sizing again changes nothing", flown(n, start=[0, 10])[0]["changed"] == 0)
r, n = flown(feed(20, 40, 60, phase="old", w=.5, d=.5), start=[0, 10])
check("An existing main keeps its size and is reported as too small", next(e for e in n["els"] if e["id"] == "m")["w"] == .5 and [x[0] for x in r["small"]] == ["m"], r["small"])
m = feed(20, 40)
m["els"].append({"id": "loop", "kind": "duct", "type": "M-DUCT-1210", "level": "L1", "path": [[5, 10], [5, 20], [15, 20], [15, 10]], "z": 10})
m["els"][0]["path"] = [[0, 10], [40, 10]]
for name, args, word in (("a loop", (bim.clean(m), "m"), "loop"), ("nothing on it", (bim.clean({**feed(20), "els": [e for e in feed(20)["els"] if e["kind"] == "duct"]}), "m"), "no air outlets"), ("a wall", (box(9, 9), "w0"), "duct or pipe")):
    try:
        flown(*args)
        check(f"Sizing refuses with a reason: {name}", False)
    except bimflow.FlowError as e:
        check(f"Sizing refuses with a reason: {name}", word in str(e), e)
off = bim.start_building("office", 120, 70, 2)
pipe = next(e["id"] for e in off["els"] if e["kind"] == "pipe" and bim.types_of(off)[e["type"]].get("sys") == "Fire protection")
r, n = flown(off, pipe)
r2, _ = flown(off, pipe, table="ordinary")
inch = lambda s: sum(float(x.split("/")[0]) / float(x.split("/")[1]) if "/" in x else float(x) for x in s.split(" in")[0].replace("Steel ", "").split("-"))
check("Sprinkler pipe runs from the riser down to 1 inch, larger to smaller", r["why"] == "riser" and r["sizes"][-1][0].startswith("1 in") and [inch(x[0]) for x in r["sizes"]] == sorted((inch(x[0]) for x in r["sizes"]), reverse=True), r["sizes"])
check("More hazard, no smaller pipe", sum(inch(x[0]) * x[2] for x in r2["sizes"]) > sum(inch(x[0]) * x[2] for x in r["sizes"]))
a = c.post("/api/modeler/flow", json={"model": feed(20, 40, 60), "run": "m", "start": [0, 10]})
j = a.get_json()
check("The window gets runs to replace, runs to add and pounds", a.status_code == 200 and len(j["add"]) == 2 and j["report"]["lb"][0] != j["report"]["lb"][1], j)
check("And a plain answer when it cannot", c.post("/api/modeler/flow", json={"model": feed(20), "run": "o0"}).status_code == 400)
check("The type library says what removal costs", c.get("/api/modeler/library").get_json()["removal"]["L-ACT22"][0][0] == "DEMO-CLG")

# ---------------------------------------------------------------- custom shapes
import bimshape


def made(ty="Z-CONC", **k):
    m = bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 12}], "els": [{"id": "s", "kind": "shape", "type": ty, "level": "L1", **k}]})
    s = bim.solve(m)
    return m, s, s["els"]["s"]["q"]


near = lambda q, tol=.002, **want: all(abs(q[k] - v) < max(tol, tol * abs(v)) for k, v in want.items())
BOX = [[0, 0], [4, 0], [4, 3], [0, 3]]
SQ = [[0, 0], [.5, 0], [.5, 1], [0, 1]]
q = made(poly=BOX, h=2)[2]
check("A pulled outline", near(q, volume=24, side=28, top=12, under=12, plan=12), q)
q = made(poly=BOX[::-1], h=2, taper=.5)[2]          # foot, middle and top areas by the prismoidal rule
check("Sides that lean in", near(q, volume=2 / 6 * (12 + 4 * 3.5 * 2.5 + 6), top=6, under=12, side=(4 + 3 + 3 + 2) * math.hypot(2, .5)), q)
q = made(poly=BOX, h=2.5, fall=2.5, dir=0)[2]
check("A ramp", near(q, volume=15, top=3 * math.hypot(4, 2.5), side=3 * 2.5 + 2 * 4 * 2.5 / 2), q)
q = made(poly=BOX, h=2, holes=[[[1, 1], [2, 1], [2, 2], [1, 2]]])[2]
check("An opening through it", near(q, volume=22, side=36, top=11), q)
m, s, q = made(poly=BOX, h=2, taper=2)
check("Sides that would meet are said so", near(q, volume=24) and any("lean in so far" in w["text"] for w in s["warnings"]), s["warnings"])
P = [[0, 0], [10, 0], [10, 10]]
q = made(form="sweep", path=P, prof=SQ)[2]           # to the right of the path is the outside of this left turn
check("A section along a path, with a mitered corner", near(q, length=20, volume=10.25, top=10.25, side=20 + 21 + 1), q)
q = made(form="sweep", path=[*P, [0, 10], [0, 0]], prof=SQ, loop=True)[2]
check("Closed into a loop", near(q, length=40, volume=21, side=40 + 44), q)
m, s, q = made(form="sweep", path=P, prof=[[-12, 0], [0, 0], [0, 1], [-12, 1]])
check("A section too wide for its corner is said so", any("too wide" in w["text"] for w in s["warnings"]), s["warnings"])
m, s, q = made(form="turn", p=[5, 5], prof=[[0, 0], [2, 0], [2, 3], [0, 3]])
check("A cylinder", near(q, volume=12 * math.pi, side=12 * math.pi, top=4 * math.pi), q)
body = [struct.unpack(f"<{len(b) // 4}f", b) for b in (base64.b64decode(p["m"]) for p in s["els"]["s"]["parts"])]
check("Its picture holds what is counted", abs(sum(G.mesh_volume(b) for b in body) - 12 * math.pi) < .01)
q = made(form="turn", p=[0, 0], prof=[[0, 0], [3, 0], [0, 4]])[2]
check("A cone", near(q, volume=12 * math.pi, surface=(9 + 15) * math.pi), q)
q = made(form="turn", p=[0, 0], prof=[[9, 0], [10, 0], [10, 1], [9, 1]], deg=90)[2]
check("A quarter ring", near(q, volume=19 * math.pi / 4, side=19 * math.pi / 2 + 2, top=19 * math.pi / 4), q)
for name, k in (("a section over its center", {"form": "turn", "p": [0, 0], "prof": [[-1, 0], [1, 0], [1, 1]]}), ("a crossed section", {"form": "sweep", "path": P, "prof": [[0, 0], [1, 1], [1, 0], [0, 1]]}), ("no outline", {"form": "pull"}), ("a top that falls too far", {"poly": BOX, "h": 1, "fall": 2})):
    try:
        made(**k)
        check(f"A shape is refused: {name}", False)
    except bim.ModelError as e:
        check(f"A shape is refused: {name}", len(str(e)) > 10, e)
m, s, q = made(poly=BOX, h=2)
L = {r["code"]: r["qty"] for r in bim.lines(m, s)}
check("A concrete shape is priced by volume, forms and finish", near(L, tol=.01, **{"CONC-PLACE": 24 / 27, "FORM-SFCA": 28, "REBAR": 2400 / 27, "CONC-FINISH": 12}), L)
m, s, q = made("Z-BLANK", poly=BOX, h=2)
check("A shape without a price is pointed out", not bim.lines(m, s) and any("no price lines" in w["text"] for w in s["warnings"]))
import engine
A = engine.assemblies()
check("Every starter shape uses assemblies and measures BidLine has", all(c in A and x in bim.MEASURES for t in bimshape.TYPES for c, x, _ in t["cost"]))
m = made(form="turn", p=[5, 5], prof=[[1, 0], [2, 0], [2, 3], [1, 3]], z=1)[0]
t = next(t for t in bim.schedules(m, bim.solve(m)) if t["kind"] == "shape")
check("Shapes have a schedule", t["title"] == "Custom shapes" and t["rows"][0]["mark"] == "Z1" and abs(t["rows"][0]["vals"][2] - 9 * math.pi) < .01, t)
check("They print and go out to IFC", len(pymupdf.open(stream=bimsheets.pdf(m, {"name": "Shapes"}))) >= 2 and "IFCBUILDINGELEMENTPROXY(" in bimifc.write(m, bim.solve(m), bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00") and len(bimsheets.xlsx(m)) > 2000)
check("The window's library has them", {x["id"] for x in c.get("/api/modeler/library").get_json()["types"]} >= {x["id"] for x in bimshape.TYPES})

# removals priced only by assemblies that are there
T, codes = bim.types_of(off), bimphase._codes
try:
    bimphase._codes = lambda: codes() - {"DEMO-STEEL", "LT-DEMO", "DEMO-RAIL"}
    old = [bimphase.removal(T[x]) for x in ("C-W10X33", "I-TROFFER")]
    bimphase._codes = lambda: codes() | {"DEMO-STEEL", "LT-DEMO", "DEMO-RAIL", "DEMO-STAIRST", "DEMO-STAIRWD", "DEMO-STAIRCO", "PL-PIPEDEMO2", "PL-PIPEDEMO4", "PL-PIPEDEMO8", "PL-PIPEDEMO12", "HV-INSDEMO", "EL-CONDDEMO", "EL-TRAYDEMO", "HV-DIFFDEMO"}
    of = lambda x, *a: [r[0] for r in bimphase.removal(T[x], *a)]
    check("Without the new removal prices the old ones stay", old[0] == () and [r[0] for r in old[1]] == ["EL-DEMO"], old)
    check("With them, each kind has its own", [of(x) for x in ("C-W10X33", "I-TROFFER", "S-WOOD", "S-STEEL", "S-PRECAST", "E-EMT", "E-TRAY", "I-DIFF")] == [["DEMO-STEEL"], ["LT-DEMO"], ["DEMO-STAIRWD"], ["DEMO-STAIRST"], ["DEMO-STAIRCO"], ["EL-CONDDEMO"], ["EL-TRAYDEMO"], ["HV-DIFFDEMO"]], [of(x) for x in ("C-W10X33", "S-STEEL", "E-TRAY")])
    check("Pipe goes by its size, and insulation beside it", of("P-CW") == ["PL-PIPEDEMO2", "HV-INSDEMO"] and [of("P-SAN", d)[0] for d in (2.375, 4.5, 8.625, 12.75)] == ["PL-PIPEDEMO2", "PL-PIPEDEMO4", "PL-PIPEDEMO8", "PL-PIPEDEMO12"], (of("P-CW"), of("P-SAN")))
finally:
    bimphase._codes = codes
m = json.loads(json.dumps(off))
one = {"id": "bm", "kind": "beam", "type": next(x for x, y in T.items() if y["kind"] == "beam" and y.get("plf")), "level": "L1", "a": [1, 1], "b": [21, 1], "offset": 9, "phase": "demo"}
m["els"].append(one)
s = bim.solve(bim.clean(m))
check("A beam that comes out weighs what its shape says, and its shoring is pointed out", abs(s["els"]["bm"]["q"]["volume"] * 490 - 20 * T[one["type"]]["plf"]) < .1 and any("DEMO-SHORE" in w["text"] for w in s["warnings"]))

# a house starts with the finishes a house is priced with
m = bim.clean(bim.start_building("house", 40, 28, 1))
s, R = bim.solve(m), {e["name"]: e for e in m["els"] if e["kind"] == "room"}
check("House rooms start with house finishes", [R[n]["floor"] for n in ("Living and kitchen", "Bedroom 1", "Bath")] == ["FLR-LAM", "FLR-BROADLOOM", "FLR-PT"])
L = {r["code"]: r["qty"] for r in bim.lines(m, s)}
beds = sum(s["els"][R[n]["id"]]["q"]["area"] for n in ("Bedroom 1", "Bedroom 2"))
check("Carpet by the square yard is counted that way", A["FLR-BROADLOOM"]["unit"] == "SY" and abs(L["FLR-BROADLOOM"] - beds / 9) < .1, (L["FLR-BROADLOOM"], beds))
lib = c.get("/api/modeler/library").get_json()
check("The window offers them, and only ones with a price", lib["house"]["floor"] == "FLR-LAM" and all(not x or x in A for x, _ in lib["finishes"]["floor"] + lib["finishes"]["walls"]) and lib["house"]["walls"] in [x for x, _ in lib["finishes"]["walls"]])
check("The old wall paint stands in where the house price is missing", lib["house"]["walls"] == ("PNT-WALL-RES" if "PNT-WALL-RES" in A else "PNT-WALL"))

fx = lambda n, *c: bimlayout.fixture({"id": "x", "kind": "item", "name": n, "cost": [[a, "count", 1] for a in c]})
check("Grab bars at a toilet get no water", [fx(n) for n in ("Grab bars at the toilet", "Toilet partition", "Sink base cabinet", "Shower door", "Toilet paper holder")] == [None] * 5)
check("Fixtures still do", fx("Toilet") == "wc" and fx("Shower stall with seat", "PL-SHOWER") and fx("Sink with cabinet", "PL-SINK") and all(bimlayout.fixture(bim.types_of({})[i]) for i in ("I-WC", "I-LAV", "I-SINK", "I-SHOWER", "I-WH", "I-FD")))

# ---------------------------------------------------------------- what shapes share with other objects is counted once
def among(*els):
    m = bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 12}], "els": [{"level": "L1", **e} for e in els]})
    return m, bim.solve(m)


sq = lambda a, b, c, d: [[a, b], [c, b], [c, d], [a, d]]
wall_ = {"id": "w", "kind": "wall", "type": "W-WOOD6-FC", "a": [0, 0], "b": [20, 0], "height": 8}
slab_ = {"id": "f", "kind": "floor", "type": "F-SOG6", "poly": sq(-10, -10, 10, 10)}
Z = lambda i, ty="Z-CONC", **k: {"id": i, "kind": "shape", "type": ty, **k}
vol = lambda s, i: sum(G.mesh_volume(struct.unpack(f"<{len(b) // 4}f", b)) for b in (base64.b64decode(p["m"]) for p in s["els"][i]["parts"]))
m0, s0 = among(wall_, slab_)
W0, F0 = s0["els"]["w"]["q"], s0["els"]["f"]["q"]
pier = Z("z", poly=sq(4, -1, 7, 1), h=3)
m, s = among(wall_, pier)
q, z = s["els"]["w"]["q"], s["els"]["z"]["q"]
th = bim.types_of(m)["W-WOOD6-FC"]["thick"] / 12
check("A pier through a wall takes 3 x 3 ft out of it", near({"a": W0["area"] - q["area"], "g": W0["area_gross"] - q["area_gross"], "cut": q["cut"], "v": W0["volume"] - q["volume"]}, a=9, g=9, cut=9, v=9 * th), q)
check("The drawn wall loses the same", abs(vol(s0, "w") - vol(s, "w") - 9 * th) < .01, vol(s, "w"))
check("The pier is whole, and its sides inside the wall are not formed", near(z, volume=18, side=30 - 2 * 3 * th, top=6 - 3 * th), z)
L0, L1 = ({r["code"]: r["qty"] for r in bim.lines(*x)} for x in ((m0, s0), (m, s)))
check("The estimate follows", near({"x": L0["PNT-EXT"] - L1["PNT-EXT"]}, x=9), (L0, L1))
m, s = among(wall_, {**pier, "meets": "whole"})
check("Left whole when asked", s["els"]["w"]["q"]["area"] == W0["area"] and m["els"][1]["meets"] == "whole")
m, s = among(wall_, Z("z", "Z-CROWN", form="sweep", path=[[0, 0], [10, 0]], prof=[[0, 0], [.4, 0], [.4, .4], [0, .4]], z=7))
check("A molding never cuts its wall", s["els"]["w"]["q"]["area"] == W0["area"])
m, s = among(slab_, Z("z", poly=sq(0, 0, 3, 4), h=5, z=-2))
q = s["els"]["f"]["q"]
check("A shape through a slab", near(q, area=400 - 12, plan=388, volume=194) and abs(vol(s, "f") - 194) < .01, q)
m, s = among(slab_, Z("z", poly=sq(0, 0, 3, 4), h=5), Z("y", poly=sq(3, 0, 5, 4), h=5))
check("Standing on a slab cuts nothing; two side by side share a face", s["els"]["f"]["q"] == F0 and near(s["els"]["z"]["q"], under=0, side=70 - 20, volume=60) and near(s["els"]["y"]["q"], side=60 - 20), (s["els"]["z"]["q"], s["els"]["y"]["q"]))
m, s = among(Z("a", poly=sq(0, 0, 4, 4), h=2), Z("b", poly=sq(2, 2, 6, 6), h=2), Z("c", poly=sq(3, 3, 5, 5), h=3))
check("Three shapes in one place fill it once", near({"v": sum(s["els"][i]["q"]["volume"] for i in "abc")}, v=32 + 24 + 4), [s["els"][i]["q"] for i in "abc"])
ring = [[0, 0], [20, 0], [20, 12], [0, 12]]
found = [{**wall_, "id": f"w{i}", "type": "W-CONC8", "a": ring[i], "b": ring[(i + 1) % 4], "height": 4} for i in range(4)] if "W-CONC8" in bim.types_of({}) else [{**wall_, "id": f"w{i}", "a": ring[i], "b": ring[(i + 1) % 4], "height": 4} for i in range(4)]
m, s = among(*found, Z("z", "Z-FILL", poly=ring, h=3))
th = bim.types_of(m)[found[0]["type"]]["thick"] / 12
check("Fill drawn to the middle of the walls stops at their faces", near(s["els"]["z"]["q"], volume=(20 - th) * (12 - th) * 3) and s["els"]["w0"]["q"].get("cut") is None and abs(vol(s, "z") - (20 - th) * (12 - th) * 3) < .02, s["els"]["z"]["q"])
foot = {"id": "g", "kind": "footing", "type": "G-STRIP24", "a": [0, 0], "b": [10, 0], "offset": -3}
g0 = among(foot)[1]["els"]["g"]["q"]
m, s = among(foot, Z("z", "Z-DIG", poly=sq(5, -10, 30, 10), h=8, z=-8), Z("y", "Z-DIG", poly=sq(20, -10, 40, 10), h=4, z=-4))
check("Soil is dug once", near(s["els"]["g"]["q"], dig=g0["dig"] / 2, volume=g0["volume"]) and near(s["els"]["z"]["q"], volume=4000) and near(s["els"]["y"]["q"], volume=1600 - 800), (g0, s["els"]["g"]["q"], s["els"]["y"]["q"]))
col = {"id": "c", "kind": "column", "p": [5, 0], "height": 8}
s1, s2 = (among({**col, "type": ty}, pier)[1]["els"]["c"]["q"] for ty in ("C-W10X33", "C-CONC16"))
check("Steel stays whole in concrete, a concrete column does not count twice", near(s1, volume=33 / 490 * 8) and near(s2, volume=(16 / 12) ** 2 * 5), (s1, s2))
gl = next(i for i, x in bim.types_of({}).items() if x.get("glass"))
m, s = among({**wall_, "type": gl}, pier)
check("A glass wall is left alone and pointed out", any("glass wall" in w["text"] for w in s["warnings"]))
m, s = among({**wall_, "phase": "old"}, pier)
check("Cutting into what stands is pointed out", any("stands already" in w["text"] for w in s["warnings"]))
m, s = among(wall_, {**pier, "phase": "demo"})
check("A shape that comes out cuts nothing", near(s["els"]["w"]["q"], area=W0["area"]))
for name, k in (("round", {"form": "turn", "p": [6, .3], "prof": [[.5, 0], [2, 0], [2, 3], [.5, 4]]}), ("leaning in, with a corner", {"poly": [[4, -1], [8, -1], [8, 1], [6, 1], [6, .2], [4, .2]], "h": 5, "taper": .1}), ("on a path", {"form": "sweep", "path": [[3, -3], [3, 2], [9, 2], [9, -3]], "prof": [[0, 0], [.8, 0], [.5, 1], [0, 1]], "z": 2})):
    for host in ({**wall_, "bulge": .03}, {"id": "w", "kind": "roof", "type": "R-SHINGLE", "poly": sq(0, -6, 14, 6)}):
        (_, a), (_, b) = among(host), among(host, Z("z", **k))
        q = b["els"]["w"]["q"]
        lost = a["els"]["w"]["q"]["volume"] - q["volume"]
        check(f"Counted and drawn alike: {name}, {host['kind']}", lost > .3 and abs(vol(a, "w") - vol(b, "w") - lost) < .02 * lost + .005, (lost, vol(a, "w") - vol(b, "w")))

# ---------------------------------------------------------------- structure of an opened file made editable
prof = [[-.5, -.5], [.5, -.5], [.5, -.4], [.05, -.4], [.05, .4], [.5, .4], [.5, .5], [-.5, .5], [-.5, .4], [-.05, .4], [-.05, -.4], [-.5, -.4]]
own = [{"id": "U-I", "kind": "column", "name": "Steel 8 x 10", "w": 8, "d": 10, "prof": prof, "part": .28, "cost": [["STL-STRUCT", "volume", .245]]},
       {"id": "U-B", "kind": "beam", "name": "Steel 6 x 12", "w": 6, "d": 12, "prof": prof, "part": .28, "cost": [["STL-STRUCT", "volume", .245]]},
       {"id": "U-R", "kind": "column", "name": "Round concrete, 18 in", "w": 18, "d": 18, "round": True, "cost": []}, {"id": "U-T", "kind": "beam", "name": "Timber 4 x 10", "w": 4, "d": 10, "cost": []},
       {"id": "U-P", "kind": "footing", "name": "Pad, 4 x 6 ft", "w": 48, "l": 72, "d": 12, "strip": False, "cost": []}]
model = bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 10}], "types": own, "els": [
    {"id": "c1", "kind": "column", "type": "U-I", "level": "L1", "p": [0, 0], "height": 10}, {"id": "c2", "kind": "column", "type": "U-I", "level": "L1", "p": [12, 0], "height": 9, "rot": 90},
    {"id": "c3", "kind": "column", "type": "U-I", "level": "L1", "p": [24, 5], "height": 10, "rot": 30, "offset": -1}, {"id": "c4", "kind": "column", "type": "U-R", "level": "L1", "p": [30, 5], "height": 10},
    {"id": "b1", "kind": "beam", "type": "U-B", "level": "L2", "a": [0, 0], "b": [12, 0]}, {"id": "b2", "kind": "beam", "type": "U-B", "level": "L2", "a": [24, 5], "b": [0, 0], "offset": .5},
    {"id": "b3", "kind": "beam", "type": "U-T", "level": "L1", "a": [0, 0], "b": [9, 12], "tilt": 8, "offset": 1}, {"id": "g1", "kind": "footing", "type": "U-P", "level": "L1", "p": [0, 0], "rot": 30, "offset": -2},
    {"id": "g2", "kind": "footing", "type": "G-STRIP24", "level": "L1", "a": [0, 0], "b": [30, 5], "offset": -2}]})
was = bim.solve(model)
check("A sloping beam is as long as it is, and its section keeps its area", near(was["els"]["b3"]["q"], length=17, volume=17 * 40 / 144) and near(was["els"]["b1"]["q"], volume=12 * .28 * .5) and abs(vol(was, "b1") - 12 * .28 * .5) < .001 and near(was["els"]["c3"]["q"], volume=10 * .28 * 80 / 144) and abs(vol(was, "c3") - 10 * .28 * 80 / 144) < .001, was["els"]["b1"]["q"])
check("A pad longer than it is wide", near(was["els"]["g1"]["q"], volume=24, dig=8 * 6 * 3), was["els"]["g1"]["q"])
ref = {**bimifc.read(bimifc.write(model, was, bim.types_of(model), bim.marks(model), "2026-01-01T00:00:00").encode()), "id": "r0a1b2c3d"}
out = bimadopt.adopt(ref, np.asarray(ref["pos"]).reshape(-1, 3, 3), bim.new_model())
got = bim.solve(out["model"])
rows = sorted((e["kind"], round(got["els"][e["id"]]["q"]["volume"], 2)) for e in out["model"]["els"])
check("Columns, beams and footings come back as they were", all(a[0] == b[0] and abs(a[1] - b[1]) < .01 + .002 * b[1] for a, b in zip(rows, sorted((e["kind"], was["els"][e["id"]]["q"]["volume"]) for e in model["els"]), strict=True)) and not out["report"]["left"], (rows, out["report"]["left"]))
box = lambda s: sorted([round(float(f(v[:, k])), 1) + 0.0 for f in (np.min, np.max) for k in range(3)] for v in (np.concatenate([np.frombuffer(base64.b64decode(p["m"]), "<f4").reshape(-1, 3) for p in r["parts"]]) for r in s["els"].values()))
check("Each stands where it stood", np.abs(np.array(box(was)) - np.array(box(got))).max() < .11, (box(was), box(got)))
names = [t for t in out["model"]["types"] if t["kind"] in ("column", "beam")]
check("Turned columns share one type", len(names) == 4 and sorted(e.get("rot", 0) % 180 for e in out["model"]["els"] if e["kind"] == "column" and any(t["id"] == e["type"] and t.get("prof") for t in names)) in ([0, 30, 90], [0, 90, 120]), [(t["name"], t["w"], t["d"]) for t in names])
check("The report compares them with the file", out["report"]["made"]["beam"] == 3 and all(abs(a - b) < .05 * a + .1 for a, b in out["report"]["frame"]["cf"].values()), out["report"]["frame"])
again = bimadopt.adopt(ref, np.asarray(ref["pos"]).reshape(-1, 3, 3), out["model"])
check("Once is enough", again["report"]["made"]["column"] == 0 and len(again["model"]["els"]) == len(out["model"]["els"]))
import bimframe
arc = [[10 * math.cos(x / 20), 10 * math.sin(x / 20)] for x in range(20)]
bent = np.array(G.prism([[p[0] * 1.05, p[1] * 1.05] for p in arc] + arc[::-1], 0, 1)[0]).reshape(-1, 3, 3)
check("A curved beam is left alone with a reason", isinstance(bimframe.member(bent), str), bimframe.member(bent))
check("A mitered footing keeps its area", near(bimframe.footing({"parts": [([[0, 0], [20, 0], [17, 3], [0, 3]], [])], "th": 1, "z": 0}, "Wall footing"), w=3, vol=55.5) and isinstance(bimframe.footing({"parts": [([[0, 0], [9, 0], [9, 3], [3, 3], [3, 9], [0, 9]], [])], "th": 1, "z": 0}, "x"), str))
check("An open-web steel joist is priced by the foot", bim.groups({"els": [{"kind": "Beam", "type": "K-Series Bar Joist:8K1", "q": {"length": 10, "volume": 9}, "mat": ""}]})[0]["suggest"][:2] == ["STL-JOIST", "length"])

tri = lambda *a, **k: np.array(G.prism(*a, **k)[0]).reshape(-1, 3, 3)
bodies = [("Pile Cap-Rectangular:3 x 3 x 3 ft", tri(sq(0, 0, 3, 3), -3, 0)), ("Pile-Steel Pipe:12 in", tri(G.circle(1.5, 1.5, .5), -23, -3)), ("Floor:Slab 6 in", tri(sq(0, 0, 20, 20), -.5, 0))]
els_, at_ = [], 0
for n, (ty, b) in enumerate(bodies):
    els_.append({"i": n, "cls": "IFCSLAB", "kind": "Floor or slab", "name": ty, "type": ty, "level": 0, "c": "#C0C0C0", "a": 1, "q": {"volume": bimifc.volume(b), "area": 9}, "src": "file", "lay": [], "mat": "Concrete", "t0": at_, "tn": len(b), "l0": 0, "ln": 0, "box": [b.min((0, 1)).tolist(), b.max((0, 1)).tolist()]})
    at_ += len(b)
o = bimadopt.adopt({"id": "r0a1b2c3e", "els": els_, "levels": [{"id": 0, "name": "Ground", "elev": 0}]}, np.concatenate([b for _, b in bodies]), bim.new_model())
L = {r["code"]: r["qty"] for r in bim.lines(o["model"], bim.solve(o["model"]))}
check("A pile cap and a pile kept with the slabs are a footing and a pile", o["report"]["made"]["footing"] == 2 and o["report"]["made"]["floor"] == 1 and near(L, **{"PILE-PIPE": 20, "CONC-FTG": 1}), (L, o["report"]["left"]))
check("Every pile price is in BidLine", all(c in A and A[c]["unit"] == "LF" for _, c in bimframe.PILES) and "CONC-FTG" in A and "EXC-STRUC" in A)

# fixtures, equipment and furniture of an opened model
import bimfix
codes = {r[2] for r in bimfix.RULES if isinstance(r[2], str)} - {"case", "tall", "top"}
check("Every fixture price is in BidLine", all(c in A for c in codes) and all(c in A for c in ("HV-RTU3", "HV-RTU", "HV-RTU10", "HV-RTU25", "EL-PANEL100", "EL-PANEL", "EL-PANEL400", "EL-XFMR15", "EL-XFMR", "EL-XFMR75", "EL-XFMR112", "HV-TOWER", "HV-CHILLER", "HV-SPLIT", "HV-BOILER", "HV-AHU", "EL-SWBD", "EL-ATS", "EL-GEN", "CW-PLAM", "CW-CTOP")), [c for c in codes if c not in A])
fx = lambda kind, name, *s: bimfix.costs({"kind": kind, "type": name}, *s)[1]
O, F_ = "Other object", "Fixture or outlet"
check("Fixtures go by their names", [fx(k, n)[:1] and fx(k, n)[0][0] for k, n in ((F_, "Water Closet - Wall Mounted:Public"), (F_, "Toilet-Domestic:Tank"), (F_, "Urinal - Wall Hung:Std"), (F_, "Lavatory - Wall:Std"), (F_, "Tub-Rectangular:60 in"), (O, "Toilet Paper Holder:Std"), (O, "Fire Extinguisher Cabinet:Std"), (O, "Duplex Receptacle:GFCI"), (O, "Duplex Receptacle:Standard"), (O, "Lighting Switches:Single Pole"))]
      == ["PL-WC-WALL", "PL-WC-TANK", "PL-URINAL", "PL-LAV", "PL-TUB", "SP-DISP", "SP-FE", "EL-GFCI", "EL-RECEP", "EL-SWITCH"])
check("Equipment is priced by the size in its name", [fx(O, n) for n in ("Rooftop Unit:7.5 Ton", "Rooftop Unit:3 ton", "Panelboard - Surface:125 A", "Dry Type Transformer:500 kVA", "Dry Type Transformer:30 kVA", "Cooling Tower:176 kW", "Chiller - Air Cooled:Std", "Boiler:1,200 MBH")]
      == [[["HV-RTU10", "count", 1]], [["HV-RTU3", "count", 1]], [["EL-PANEL", "count", 1]], [], [["EL-XFMR", "count", 1]], [["HV-TOWER", "count", 50.0426]], [], [["HV-BOILER", "count", 1200]]], [fx(O, "Cooling Tower:176 kW")])
check("Cabinets are measured by their run, an L along both legs", fx("Furniture", "Base Cabinet-Sink Unit:36 in", 3, 2, 3) == [["CW-PLAM", "width", 1], ["CW-CTOP", "width", 1]] and fx("Furniture", "Kitchen L", 10, 8, 3, .6)[0] == ["CW-PLAM", "width", 1.6] and fx("Furniture", "Upper Cabinet", 3, 1, 2.5) == [["CW-PLAM", "width", 1]] and fx("Furniture", "Chair-Breuer") == [])
check("Voids, people and symbols are left", all(bimfix.leave(n) for n in ("Rectangular Void:A", "RPC Male:Alex", "WallSweep-1922", "Model Text:Logo")) and not any(bimfix.leave(n) for n in ("RPC Tree - Deciduous:Red Ash", "Water Closet:Std", "Air Handling Unit")))
leg = lambda x, y: tri(sq(x, y, x + .1, y + .1), 0, 1.4)
chair = np.concatenate([leg(0, 0), leg(1.4, 0), leg(0, 1.9), leg(1.4, 1.9), tri(sq(0, 0, 1.5, 2), 1.4, 1.5), tri(sq(0, 1.9, 1.5, 2), 1.5, 3), tri(G.circle(.75, 1, .4, 60), 1.5, 1.7), tri(G.circle(.75, 1, .2, 60), 1.7, 1.8)])
spin = lambda b, deg, p: np.stack([b[..., 0] * math.cos(math.radians(deg)) - b[..., 1] * math.sin(math.radians(deg)) + p[0], b[..., 0] * math.sin(math.radians(deg)) + b[..., 1] * math.cos(math.radians(deg)) + p[1], b[..., 2] + p[2]], axis=-1)
bodies = [("Furniture", "Chair:A", spin(chair, d, p)) for d, p in ((0, (5, 5, 0)), (90, (12, 5, 0)), (217, (20, 9, 10)))] + [(O, "Panelboard:400 A", spin(tri(sq(0, 0, 1.7, .5), 2, 6), 90, (30, 5, 0))), (O, "Void Rect:A", tri(sq(0, 0, 1, 1), 0, 1)), (O, "RPC Tree:Oak 25'", tri(sq(40, 0, 60, 20), 0, 25))]
els_, at_ = [], 0
for n, (kind, ty, b) in enumerate(bodies):
    els_.append({"i": n, "cls": "IFCFURNITURE", "kind": kind, "name": ty, "type": ty, "level": int(b[..., 2].min() > 9), "c": "#C0C0C0", "a": 1, "q": {}, "src": "file", "lay": [], "mat": None, "t0": at_, "tn": len(b), "l0": 0, "ln": 0, "box": [b.min((0, 1)).tolist(), b.max((0, 1)).tolist()]})
    at_ += len(b)
ref_ = {"id": "r0a1b2c3f", "els": els_, "levels": [{"id": 0, "name": "Ground", "elev": 0}, {"id": 1, "name": "Upper", "elev": 10}]}
pos_ = np.concatenate([b for *_, b in bodies])
o = bimadopt.adopt(ref_, pos_, bim.new_model())
m, R_ = o["model"], o["report"]
s = bim.solve(m)
it = [e for e in m["els"] if e["kind"] == "item"]
check("Turned copies of one chair are one type, on their own levels", len(it) == 5 and len({e["type"] for e in it[:3]}) == 1 and it[2]["level"] != it[0]["level"] and abs((it[1].get("rot", 0) - it[0].get("rot", 0)) % 360 - 90) < .1 and abs((it[2].get("rot", 0) - it[0].get("rot", 0)) % 360 - 217) < .1, [(e["type"], e.get("rot"), e["level"]) for e in it])


def reach(e):
    P = np.concatenate([np.frombuffer(base64.b64decode(p["m"]), "<f4").reshape(-1, 3) for p in s["els"][e["id"]]["parts"]])
    b = els_[int(e["id"].split("-")[1])]["box"]
    return max(np.abs(P.min(0) - b[0]).max(), np.abs(P.max(0) - b[1]).max())


check("Fixtures sit where the file has them", max(reach(e) for e in it[:4]) < .05, [round(float(reach(e)), 3) for e in it])
T_ = {t["id"]: t for t in m["types"]}
check("A heavy shape is kept in few triangles", all(len(bimfix.unpack(t["look"])) <= bimfix.MOST for t in m["types"] if t.get("look")) and T_[it[0]["type"]].get("look") and T_[it[4]["type"]].get("look") and not T_[it[3]["type"]].get("look"))
L = {r["code"]: r["qty"] for r in bim.lines(m, s)}
check("The panel and the tree are priced, the chairs are not", L == {"EL-PANEL400": 1, "TREE-PLANT": 1} and R_["fix"]["loose"] == 3 and R_["why"] == [["Other object", "is a cut or an edge, not a thing to place", 1]], (L, R_["fix"], R_["why"]))
check("Converting twice adds nothing", not any(bimadopt.adopt(ref_, pos_, m)["report"]["made"].values()))
try:
    bim.clean_type({**T_[it[0]["type"]], "look": "AAAA"})
    check("An unreadable shape is refused", False)
except bim.ModelError:
    check("An unreadable shape is refused", True)

far = copy.deepcopy(bim.sample("house")) if hasattr(bim, "sample") else copy.deepcopy(M)
near_ = pymupdf.open(stream=bimsheets.pdf(far, {"name": "Yard"}, "tabloid"))[0].get_text()
far["els"].append({"id": "tree1", "kind": "item", "type": "I-WH", "level": far["levels"][0]["id"], "p": [400, 400]})
page = pymupdf.open(stream=bimsheets.pdf(far, {"name": "Yard"}, "tabloid"))[0].get_text()
check("A tree in the yard does not shrink the plan", "1 object away from the building is not drawn" in page and re.search(r"Scale [^\n]+", page)[0] == re.search(r"Scale [^\n]+", near_)[0], page[:200])

# a ceiling diffuser is priced with 8 ft of flexible duct, so only the rest of its runout is priced
m = bim.new_model()
lv_ = m["levels"][0]["id"]
m["els"] = [{"id": "d1", "kind": "item", "type": "I-DIFF", "level": lv_, "p": [12, 0]}, {"id": "d2", "kind": "item", "type": "I-DIFF", "level": lv_, "p": [5, 20]}, {"id": "g1", "kind": "item", "type": "I-GRILLE", "level": lv_, "p": [12, 40]},
            {"id": "f1", "kind": "duct", "type": "M-FLEX", "size": "8 in", "level": lv_, "path": [[0, 0], [12, 0]], "z": 9.5}, {"id": "f2", "kind": "duct", "type": "M-FLEX", "size": "8 in", "level": lv_, "path": [[0, 20], [5, 20]], "z": 9.5},
            {"id": "f3", "kind": "duct", "type": "M-FLEX", "size": "8 in", "level": lv_, "path": [[0, 40], [12, 40]], "z": 9.5}]
flex = lambda x: sum(r["qty"] for r in bim.lines(x, bim.solve(x)) if r["code"] == "HV-FLEX8")
check("Flexible duct in a diffuser's price is not priced again", abs(flex(m) - 16) < .01, flex(m))
check("The basis says so", any("beyond what the diffusers' price includes" in r["basis"] for r in bim.lines(m, bim.solve(m))))
for e in m["els"][:2]:
    e["phase"] = "old"
check("A diffuser that is already there pays for none of it", abs(flex(m) - 29) < .01, flex(m))

# ---------------- colors by what an estimator asks
import bimcolor, bimdetail  # noqa: E402
m = bim.clean(bim.start_building("office", 60, 40, 2))
s = bim.solve(m)
for way in bimcolor.WAYS:
    c = bimcolor.sort(m, s, way)
    check(f"Colors by {way}: every object is counted once", sum(g["n"] for g in c["groups"]) == len(c["own"]) and len({g["name"] for g in c["groups"]}) == len(c["groups"]), c["groups"])
rows, track = bim.lines(m, s), {}
check("Following the lines to their objects does not change them", bim.lines(m, bim.solve(m), track=track) == rows)
c, tot = bimcolor.sort(m, s, "cost"), sum(r["total"] for r in bim.price({"info": {}}, rows))
check("The colored costs add up to the estimate", abs(sum(g["cost"] for g in c["groups"]) - tot) < .002 * tot, (sum(g["cost"] for g in c["groups"]), tot))
old = copy.deepcopy(m)
wall_ = next(e for e in old["els"] if e["kind"] == "wall")
wall_["phase"] = "demo"
c = bimcolor.sort(old, bim.solve(old), "phase")
check("A wall that comes out has its own color", c["groups"][c["own"][wall_["id"]]]["name"] == "Coming out", c["groups"])
try:
    bimcolor.sort(m, s, "mood")
    check("An unknown way to color is refused", False)
except bim.ModelError:
    check("An unknown way to color is refused", True)

# ---------------- stepped sections
A_, B_ = {"id": "a", "name": "A", "a": [-5, 10], "b": [65, 10], "jogs": [[17.5, 12], [35, 20]]}, {"id": "b", "name": "B", "a": [65, 30], "b": [-5, 30], "jogs": [[35, 8], [52.5, 20]]}
check("A stepped section looked at from the other side has the same path", [[round(x, 6) for x in p] for p in bimcut.way(A_)] == [[round(x, 6) for x in p] for p in bimcut.way(B_)[::-1]], bimcut.way(A_))


def cut_area(line, k=None):
    d = {}
    v = bimcut.view(bimcut.own(s), line, m["levels"], m["grids"])
    for c in v["cut"]:
        d[v["els"][c["n"]][0]] = d.get(v["els"][c["n"]][0], 0) + sum(bimcut._size(r) for r in c["rings"])
    return d


a, b = cut_area(A_), cut_area(B_)
check("Both sides of a stepped section cut the same", a.keys() == b.keys() and all(abs(a[k] - b[k]) < .02 for k in a), {k: (a.get(k), b.get(k)) for k in a.keys() | b.keys()})
square = lambda x, y, d=0.0: [[[x, y], [x + 1, y]], [[x + 1 + d, y], [x + 1, y + 1]], [[x + 1, y + 1], [x, y + 1 + d]], [[x, y + 1], [x, y]]]
shut, rest = bimcut.rings(np.array(square(.002, .002, 1e-9) + square(3.002, 0, -1e-9)))
check("An outline closes when its corners differ in the last digits", (len(shut), len(rest), round(sum(map(bimcut._size, shut)), 4)) == (2, 0, 2.0), (shut, rest))
shut, rest = bimcut.rings(np.array(square(0, 0) + square(1, 1)))
check("Two outlines that touch at a corner stay two", (len(shut), len(rest), [round(bimcut._size(p), 4) for p in shut]) == (2, 0, [1.0, 1.0]), (shut, rest))
flat = cut_area({"id": "q", "a": [-5, 10], "b": [65, 10]})
check("A section with steps of no depth is the straight one", cut_area({"id": "q", "a": [-5, 10], "b": [65, 10], "jogs": [[30, 0]]}) == flat)
m2 = bim.clean({**copy.deepcopy(m), "cuts": [A_]})
check("The steps are kept with the model", len(m2["cuts"][0]["jogs"]) == 2, m2["cuts"])

# ---------------- enlarged details
m2["details"] = [{"id": "d1", "box": [-1, -1, 8, 7], "level": m2["levels"][0]["id"], "title": "Corner office"}, {"id": "d2", "box": [1.8, -4, 9, 5], "cut": "a", "title": "Footing and wall"}, {"id": "d3", "box": [0, 0, 5, 5], "cut": "gone"}]
m2 = bim.clean(m2)
check("A detail of a section that is gone goes with it", [d["id"] for d in m2["details"]] == ["d1", "d2"], m2["details"])
doc = pymupdf.open(stream=bimsheets.pdf(m2, {"name": "Yard"}, only={"d1", "d2"}))
t_ = " ".join(p.get_text() for p in doc)
check("The details print on a sheet with their names and a scale", len(doc) == 1 and "Corner office" in t_ and "Footing and wall" in t_ and "1'-0\"" in t_ and "from Section A" in t_, t_[:300])
check("What is in a detail is named", any(T_["name"][:18] in t_ for T_ in bim.library()["types"] if T_["kind"] == "wall"), t_[:500])
check("Two details use more of the sheet than nine", bimdetail.size(m2["details"][0], 1, 2)[0] >= bimdetail.size(m2["details"][0], 1, 9)[0])
check("The whole set draws them too", "Corner office" in " ".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(m2, {"name": "Yard"}))))

# ---------------- stairs that taper
ST = {t["id"]: t for t in bim.library()["types"] if t["kind"] == "stair"}
solid = lambda parts: G.mesh_volume([c for a in parts for c in a["m"]])
for tid in ("S-PRECAST", "S-WOOD", "S-STEEL", "S-MONO"):
    v = [bimstair.stair({"p": [0, 0], "w": w, **k}, ST[tid], 10, 0) for w, k in ((6, {}), (4, {}), (6, {"w2": 4}), (6, {"w2": 4, "flush": "left"}), (6, {"w2": 6}))]
    check(f"{tid}: a tapered stair is between the wide and the narrow one", solid(v[1][0]) < solid(v[2][0]) < solid(v[0][0]) and abs(solid(v[2][0]) - v[2][2]["volume"]) < .1, [solid(x[0]) for x in v])
    check(f"{tid}: one straight side takes the same concrete", abs(solid(v[2][0]) - solid(v[3][0])) < .05, [solid(x[0]) for x in v])
    check(f"{tid}: the same width at both ends is a plain stair", abs(solid(v[0][0]) - solid(v[4][0])) < 1e-6 and "width_top" not in v[4][2])
for tid in ("S-PRECAST", "S-STEEL"):
    for e in ({"w": 6, "w2": 4}, {"w": 6, "w2": 3.5, "flush": "left"}, {"w": 4, "w2": 7, "flush": "right", "shape": "L", "turn": "right"}, {"w": 5, "w2": 4, "shape": "U"}, {"w": 4, "shape": "legs", "legs": [{"x": 0, "y": 0, "a": 0, "n": 7, "t": 13}, {"x": 10, "y": 0, "a": 0, "n": 8, "t": 11}]}):
        e = {"p": [3, 4], "dir": 25, **e}
        parts = bimstair.stair(e, ST[tid], 10, 0)[0]
        f = bimsteps.fit_stairs(np.concatenate([np.array(x["m"]).reshape(-1, 3, 3) for x in parts if len(x["m"])]))
        got = f[0]["e"].get("legs", [{}]) if not isinstance(f, str) else []
        good = len(got) and (abs((got[0].get("w2") or 0) - e["w2"]) < .32 if e.get("w2") else got[1].get("t") == 11)
        check(f"{tid}: an opened stair of widths or treads that change is read back, {e.get('shape', 'straight')}", good, f if isinstance(f, str) else got)
m = bim.new_model()
m["els"] = [{"id": "s1", "kind": "stair", "type": "S-PRECAST", "level": m["levels"][0]["id"], "p": [0, 0], "w": 7, "w2": 4, "flush": "left"}, {"id": "s2", "kind": "stair", "type": "S-PRECAST", "level": m["levels"][0]["id"], "p": [0, 20], "w": 7}]
m = bim.clean(m)
s = bim.solve(m)
check("A tapered stair keeps its widths with the model", m["els"][0]["w2"] == 4 and m["els"][0]["flush"] == "left", m["els"][0])
priced = lambda i: sorted((r["code"], round(r["qty"], 2)) for r in bim.lines({**m, "els": [m["els"][i]]}, bim.solve({**m, "els": [m["els"][i]]})) if r["code"].startswith("STAIR") or "RISER" in r["code"])
check("Stairs are still priced by the riser", priced(0) == priced(1), (priced(0), priced(1)))

# ---------------- a contractor's walk from an empty start
import finish
web = server.app.test_client()
LT = {t["id"]: t for t in bim.library()["types"]}
check("House types use only priced assemblies", all(x[0] in A for t in LT.values() if t.get("use") == "house" for x in t["cost"]) and sum(t.get("use") == "house" for t in LT.values()) > 25)
check("A house starts with house types", {e["type"] for e in bim.start_building("house")["els"] if e["kind"] in ("door", "window")} <= {t for t in LT if LT[t].get("use") == "house"})
L1 = {"level": "L1"}
def box_house(roof=True):
    m = bim.new_model()
    m["use"] = "house"
    P = [(0, 0), (36, 0), (36, 26), (0, 26)]
    m["els"] = [{"id": f"w{i}", "kind": "wall", "type": "W-H-FC", **L1, "a": P[i], "b": P[(i + 1) % 4]} for i in range(4)] + [{"id": "f", "kind": "floor", "type": "F-H-SLAB", **L1, "poly": P},
        {"id": "r", "kind": "room", **L1, "p": [10, 10], "name": "Bedroom", **bim.house_room("Bedroom", True)}]
    return bim.clean(m)
m = box_house()
s = bim.solve(m)
rows = bim.lines(m, s)
check("A model says what kind of building it is", m["use"] == "house" and "use" not in bim.clean({**m, "use": "castle"}))
miss = [x[0] for x in bim.missing(m, rows)]
check("The estimate names what is not drawn yet", {"Roof", "Smoke alarms", "Receptacles", "Water heater", "Electric service"} <= set(miss) and not any(x.startswith(("Floor", "Rooms")) for x in miss), miss)
check("An empty model or a remodel is not nagged about footings", bim.missing(bim.new_model(), []) == [] and not any("Footings" in x[0] for x in bim.missing({**m, "els": [{**e, "phase": "old"} if e["kind"] == "wall" else e for e in m["els"]]}, rows)))
stand = lambda name: bim.clean({**m, "types": [{"id": "X-OLD", "kind": "wall", "name": name, "custom": True, "ext": True, "layers": [{"name": "Masonry", "t": 8}], "cost": []}], "els": [{**e, "type": "X-OLD"} if e["kind"] == "wall" else e for e in m["els"]]})
nag = lambda name: {"Footings and foundation walls", "Roof"} & {x[0] for x in bim.missing(stand(name), rows)}
check("a space fitted into a building that stands needs no footings and no roof", nag("Existing masonry wall") == set() and len(nag("Masonry wall")) == 2, (nag("Existing masonry wall"), nag("Masonry wall")))
ceil = [r for r in rows if "ceiling area" in r["basis"]]
check("A house ceiling is board on the joists and its paint", {r["code"] for r in ceil} == {"DRY-WOOD", "PNT-CLG"}, ceil)
p = {"id": "x", "info": {"kind": "gc", "name": "House", "state": "NJ"}, "takeoff": []}
bim.apply(p, rows, floors=bim.storeys(m, s))
F = {r["code"]: r for r in finish.lines(p, "house")}
check("Finish the estimate does not add a second ceiling or second floors", not F["DRY-WOOD"]["on"] and not any(F[c]["on"] for c in F if c.startswith("FLR-")), [(c, F[c]["on"]) for c in F if c.startswith(("FLR-", "DRY-"))])
q = {**p, "takeoff": [x for x in p["takeoff"] if "ceiling area" not in x["basis"]]}
check("It still adds the ceilings when the model has none", {r["code"]: r for r in finish.lines(q, "house")}["DRY-WOOD"]["on"])
words = " ".join(pg.get_text() for pg in pymupdf.open(stream=bimsheets.pdf(m, {"name": "House"})))
check("The sheet measures outside walls to their outside faces", "36'-6 3/4" in words.replace("\u2019", "'") or "36'-7" in words and "26'-7" in words, [x for x in words.split() if "'" in x])
many = bim.clean({**m, "els": m["els"] + [{"id": f"i{k}", "kind": "item", "type": "I-RECEP", **L1, "p": [2 + k, 2]} for k in range(20)]})
short, long_ = (next(t for t in bimsheets.schedule_tables(many, bim.solve(many), x) if t[0] == "Placed items") for x in (True, False))
check("Printed schedules count what is alike", short[1][0] == "Count" and short[2][0][0] == "20" and len(short[2]) == 2 and len(long_[2]) == 21, short[2])
# sprinkler pipe of several rooms joined to one riser
m = bim.new_model()
W_ = [((0, 0), (60, 0)), ((60, 0), (60, 40)), ((60, 40), (0, 40)), ((0, 40), (0, 0)), ((0, 17), (60, 17)), ((0, 23), (60, 23)), ((20, 0), (20, 17)), ((40, 0), (40, 17)), ((30, 23), (30, 40))]
m["els"] = [{"id": f"w{i}", "kind": "wall", "type": "W-STUD4", **L1, "a": a, "b": b} for i, (a, b) in enumerate(W_)]
r = web.post("/api/modeler/heads", json={"model": m, "level": "L1", "head": "I-HEAD-P", "pipe": "P-SPR", "z": 9.5}).get_json()
m["els"] += [{**e, "id": f"h{i}"} for i, e in enumerate(r["els"])]
heads = sum(e["kind"] == "item" for e in r["els"])
for at in ([58, 20], [2, 2], [30, 20], [50, 39], [20.5, 38]):
    j = web.post("/api/modeler/heads/join", json={"model": m, "level": "L1", "start": at})
    d = j.get_json()
    if j.status_code != 200:
        check(f"Rooms join to a riser at {at}", False, d)
        continue
    put = {e["id"]: e for e in d["put"]}
    n = bim.clean({**m, "els": [put.get(e["id"], e) for e in m["els"]] + [{**e, "id": f"n{i}"} for i, e in enumerate(d["add"])]})
    z = bim.solve(n)
    check(f"Rooms join to a riser at {at}", d["report"]["heads"] == heads and d["report"]["pieces"] == 6 and not any("do not touch" in w["text"] for w in z["warnings"]), (d["report"], z["warnings"]))
bad = web.post("/api/modeler/heads/join", json={"model": bim.new_model(), "level": "L1", "start": [0, 0]})
check("Nothing to join is said in words", bad.status_code == 400 and "sprinkler" in bad.get_json()["error"], bad.get_json())

# ---------------- two floors, and a remodel
two = box_house()
two["levels"] = [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 9}, {"id": "L3", "name": "Level 3", "elev": 18}]
P = [(0, 0), (36, 0), (36, 26), (0, 26)]
two["els"] += [{"id": "in", "kind": "wall", "type": "W-H-PART", "level": "L1", "a": (18, 0), "b": (18, 26)}, {"id": "f2", "kind": "floor", "type": "F-WOOD", "level": "L2", "poly": P},
    *({"id": f"u{i}", "kind": "wall", "type": "W-H-FC", "level": "L2", "a": P[i], "b": P[(i + 1) % 4]} for i in range(4)), {"id": "r2", "kind": "room", "level": "L1", "p": [28, 10], "name": "Den"}, {"id": "r3", "kind": "room", "level": "L2", "p": [10, 10], "name": "Bedroom 2"}]
two = bim.clean(two)
z = bim.solve(two)
under = 9 - bim.types_of(two)["F-WOOD"]["thick"] / 12
check("An inside wall stops under the floor above, an outside wall does not", abs(z["els"]["in"]["q"]["height"] - under) < .01 and z["els"]["w0"]["q"]["height"] == 9, (z["els"]["in"]["q"]["height"], under))
check("So does a room", z["els"]["r"]["q"]["height"] <= under + .01 and z["els"]["r2"]["q"]["height"] <= under + .01, (z["els"]["r"]["q"], under))
n = bim.marks(two)
check("Rooms are numbered by floor", [n[i] for i in ("r", "r2", "r3")] == ["101", "102", "201"], n)

old = {"phase": "old"}
fin_ = {"floor": "FLR-CPT", "ceiling": "CLG-ACT", "base_f": "BASE-RB", "walls": "PNT-WALL"}
def office(more=(), a=None, b=None, mid=None):
    m = bim.new_model()
    P = [(0, 0), (40, 0), (40, 20), (0, 20)]
    m["els"] = [{"id": f"w{i}", "kind": "wall", "type": "W-STUD4", **L1, **old, "a": P[i], "b": P[(i + 1) % 4]} for i in range(4)] + [{"id": "mid", "kind": "wall", "type": "W-STUD4", **L1, **old, "a": (20, 0), "b": (20, 20), **(mid or {})},
        {"id": "d", "kind": "door", "type": "D-WD-3070", "host": "mid", "at": 10, **old}, {"id": "a", "kind": "room", **L1, **old, "p": [10, 10], "name": "Office", **fin_, **(a or {})}, {"id": "b", "kind": "room", **L1, **old, "p": [30, 10], "name": "Store", **fin_, **(b or {})}, *more]
    m = bim.clean(m)
    s = bim.solve(m)
    return m, s, {(r["code"], r["basis"].split(", ", 1)[-1]): r["qty"] for r in bim.lines(m, s)}
m, s, r = office()
check("An existing building costs nothing until something changes", not r, r)
m, s, r = office(a={"redo": ["floor"], "strip": ["floor"], "floor": "FLR-LVT"})
check("One new finish in an existing room is priced, and the rest stay", sorted(k[0] for k in r) == ["DEMO-FLR", "FLR-LVT"] and len(set(r.values())) == 1, r)
row = next(t for t in bim.schedules(m, s) if t["kind"] == "room")["rows"][0]
check("The room schedule says what stays", row["fin"][0] == "Luxury vinyl tile" and all(x.endswith(", existing") for x in row["fin"][1:]), row["fin"])
check("Only the rooms with work in them go to Finish the estimate", [x[0] for f in bim.touched(m, s) for x in f["rooms"]] == ["Office"] and bim.phased(m) and not bim.phased(two), bim.touched(m, s))
check("A new finish needs an existing room that has that finish", all("redo" not in e for e in bim.clean({**m, "els": [{**e, "phase": None} if e["id"] == "a" else {**e, "redo": ["roof"]} for e in m["els"]]})["els"]))
new = {"id": "nw", "kind": "wall", "type": "W-STUD4", **L1, "a": (0, 12), "b": (20, 12)}
m, s, r = office([new])
q = s["els"]["a"]["q"]
check("An existing room is painted on a new wall, and only there", abs(q["patch_base"] - (20 - 4.875 / 12)) < .01 and abs(q["patch_wall"] - q["patch_base"] * q["height"]) < .5 and r[("PNT-WALL", next(k[1] for k in r if k[0] == "PNT-WALL"))] == round(q["patch_wall"], 2), (q, r))
m, s, r = office()
m = bim.clean({**m, "els": [{**e, "phase": "demo"} if e["id"] == "d" else e for e in m["els"]]})
s = bim.solve(m)
check("Closing a door is painted on both sides", [s["els"][i]["q"].get("patch_wall") for i in "ab"] == [21, 21] and [s["els"][i]["q"].get("patch_base") for i in "ab"] == [3, 3], [s["els"][i]["q"] for i in "ab"])
m, s, r = office(mid={"phase": "demo"})
said = [w["text"] for w in s["warnings"]]
check("Two names in one space are named in the warning", len(said) == 1 and "Office" in said[0] and "Store" in said[0], said)
check("A remodel is not told that services are missing", bim.missing(m, bim.lines(m, s)) == [])
m, s, r = office([new], a={"redo": ["floor"], "floor": "FLR-LVT"})
p = {"id": "x", "info": {"kind": "gc", "name": "Office", "state": "NJ"}, "takeoff": []}
bim.apply(p, bim.lines(m, s), floors=bim.touched(m, s), remodel=bim.phased(m))
for x in p["takeoff"]:
    x["lab_hours"] = 100 / x["qty"] / len(p["takeoff"])
on = {x["code"] for x in finish.lines(p, "fitout") if x["on"]}
check("A drawn remodel does not get a whole new fit-out", {"GEN-SUPER", "GEN-PERMIT", "GEN-DUMPSTER"} <= on and all(c.startswith("GEN-") or c in finish._BRINGS for c in on), on)
check("Its time comes from its labor hours", finish.measured(p, "fitout")["weeks"]["value"] == 2, finish.measured(p, "fitout")["weeks"])

print("Stairs that fit and floors that open over them")
for use, w, d, floors in (("house", 44, 28, 2), ("house", 44, 28, 3), ("house", 32, 24, 2), ("house", 24, 40, 3), ("house", 20, 22, 2), ("office", 60, 46, 2), ("office", 80, 50, 2), ("office", 120, 60, 3)):
    sm = bim.start_building(use, w, d, floors)
    ss = bim.solve(sm, geometry=False)
    st = [e for e in sm["els"] if e["kind"] == "stair"]
    low = []
    for e in st:
        z0, z1 = ss["els"][e["id"]]["z"]
        slabs = [(i, r["z"][0], r["plan"]["poly"], r["plan"]["holes"]) for i, r in ss["els"].items() if r["kind"] == "floor" and z0 + 3 < r["z"][0] < z1]
        low.append(bimstair.clearance(e, bim.types_of(sm)[e["type"]], z1 - z0, z0, slabs))
    rim = [e for e in sm["els"] if e.get("rim")]
    check(f"A {w} x {d} ft {use} of {floors} floors: a stair on each, 80 in clear, railings, no notes", len(st) == floors - 1 and all(x is None or x[0] >= 6.65 for x in low) and all(any(r.get("stair") == e["id"] for r in sm["els"]) for e in st)
          and any(r["rim"] == st[-1]["id"] for r in rim) and not ss["warnings"], (len(st), low, len(rim), ss["warnings"][:2]))
sm = bim.start_building("house", 44, 28, 2)
st = next(e for e in sm["els"] if e["kind"] == "stair")
fl = next(e for e in sm["els"] if e["kind"] == "floor" and e["level"] == "L2")
hole = fl["holes"][0]
says = lambda: [w["text"] for w in bim.solve(sm, geometry=False)["warnings"] if w["id"] == st["id"]]
x0 = min(p[0] for p in hole)
fl["holes"] = [[[p[0] + 3.2 if abs(p[0] - x0) < .01 else p[0], p[1]] for p in hole]]
check("An opening that is too short for headroom is said, with the height", len(says()) == 1 and "62 in" in says()[0] and "80 in" in says()[0], says())
fl["holes"] = []
check("A floor that is closed over a stair is said", len(says()) == 1 and "closed over this stair" in says()[0], says())
st["phase"] = "old"
check("A stair that is already there is left alone", not says(), says())
L23 = bimstair.layout({"shape": "U", "w": 4}, {"rmax": 7}, 13)
ue = {"id": "u", "kind": "stair", "type": "S-STEEL", "level": "L1", "p": [0, 0], "dir": 0, "w": 4, "shape": "U"}
uw = bimstair.stair(ue, bim.types_of(sm)["S-STEEL"], 13, 0)[3]["well"]
end = L23["legs"][1]["x"] - L23["legs"][1]["run"]
check("The floor meets the last step of a stair that turns back, also when its upper flight is shorter", end > .5 and any(abs(p[0] - end) < .01 and p[1] > 4 for p in uw) and abs(min(p[0] for p in uw)) < .01, (end, uw))
rim = bimstair.around(ue, bim.types_of(sm)["S-STEEL"], 13, uw, [((-5, -2.5), (20, -2.5), .4)])
check("No railing where a wall stands beside the opening or the stair arrives", rim and all(p[1] > -2.01 for r in rim for p in r[1:-1]) and not any(all(abs(q[0] - end) < .2 and q[1] > 2.6 for q in (a, b)) for r in rim for a, b in zip(r, r[1:])), rim)
um = bim.clean({"levels": [{"id": "a", "elev": 0}, {"id": "b", "elev": 9.5}], "els": [{"id": "s", "kind": "stair", "type": "S-WOOD", "level": "a", "p": [0, 0], "dir": 0}, {"id": "f", "kind": "floor", "type": "F-SOG6", "level": "a", "poly": [[-9, -9], [30, -9], [30, 9], [-9, 9]]}]})
want = lambda m: [r[0] for r in bim.missing(m, bim.lines(m, bim.solve(m, geometry=False)))]
check("A wood stair without a railing is on the list of what is missing", "Railings on the stairs" in want(um) and "Railings on the stairs" not in want(bim.clean({**um, "els": um["els"] + [{"id": "h", "kind": "railing", "type": "H-WOOD", "level": "a", "stair": "s", "side": "left"}]})), want(um))

print("System layout says what is missing")
lm = bim.clean({"levels": [{"id": "L1", "elev": 0}], "els": [{"id": f"w{i}", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": a, "b": b, "height": 10} for i, (a, b) in enumerate([([0, 0], [40, 0]), ([40, 0], [40, 30]), ([40, 30], [0, 30]), ([0, 30], [0, 0])])]})


def refused(sysn, m=lm, **k):
    try:
        bimlayout.lay(m, bim.solve(m), bim.types_of(m), "L1", sysn, [2, 2], **k)
        return ""
    except bimlayout.LayoutError as x:
        return str(x)


check("Exhaust air asks for toilets, waste is called waste", "toilet" in refused("exhaust", place=True) and "for waste." in refused("waste"), (refused("exhaust", place=True), refused("waste")))
check("Air without outlets names the list to change", "Add where a room has none" in refused("supply", place=False), refused("supply", place=False))
check("Air without a closed room says so", "No walls close a room" in refused("supply", {**lm, "els": lm["els"][:3]}, place=True), refused("supply", {**lm, "els": lm["els"][:3]}, place=True))

print("Joists and beams")
import bimjoist
import bimroof
def framed(use, w, d, floors, pick=0, bare=True, **k):
    """A starter building with the framing of one floor or roof laid out in it."""
    m = bim.clean(bim.start_building(use, w, d, floors))
    if bare:
        m["els"] = [e for e in m["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
    return again(m, pick, **k)


def again(m, pick=0, **k):
    s, T = bim.solve(m, geometry=False), bim.types_of(m)
    t = bimjoist.targets(m, s, T)[pick]
    r = bimjoist.lay(m, s, T, t["id"], **{"across": True, "oc": None, "span": None, "reach": None, "live": None, "dead": None, "edge": "auto", "inside": None, "pads": True, **k})
    have = {x["id"] for x in m.get("types") or []}
    out = {**m, "types": [*(m.get("types") or []), *(x for x in r["types"] if x["id"] not in have)],
           "els": [{**e, "frame": r["frame"]} if e["id"] == t["id"] and r["frame"] else e for e in m["els"] if e["id"] not in r["drop"]] + [{**e, "id": f"z{len(m['els'])}_{i}"} for i, e in enumerate(r["add"])]}
    return bim.clean(out), r, t


def sums(m):
    out = {}
    for x in bim.lines(m, bim.solve(m, geometry=False)):
        out[x["code"]] = out.get(x["code"], 0) + x["qty"]
    return out


base = bim.clean(bim.start_building("warehouse", 200, 120, 1))
base["els"] = [e for e in base["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
m, r, t = framed("warehouse", 200, 120, 1)
a, b = sums(base), sums(m)
js = [e for e in m["els"] if e["kind"] == "beam" and bim.types_of(m)[e["type"]].get("web")]
feet = sum(math.dist(e["a"], e["b"]) for e in js)
check("Roof joists are priced by the foot that is drawn", js and abs(b["STL-JOIST"] - a.get("STL-JOIST", 0) - feet) < .5, (b.get("STL-JOIST"), feet))
check("The deck and the walls keep their quantities", all(abs(b[c] - q) < .01 for c, q in a.items() if c not in ("CONC-FTG", "EXC-STRUC")), [(c, q, b.get(c)) for c, q in a.items()])
big = [e for e in m["els"] if e["kind"] in ("beam", "column") and e not in js]
S = bim.solve(m, geometry=False)["els"]
tons = sum(next(c[2] for c in bim.types_of(m)[e["type"]]["cost"] if c[0] == "STL-STRUCT") * S[e["id"]]["q"]["length"] for e in big)
check("Beams and columns go into the estimate as tons of steel, once", abs(b["STL-STRUCT"] - tons) < .02 * tons, (b["STL-STRUCT"], tons))
check("No joist or beam is longer than asked", r["report"]["span"] >= max(math.dist(e["a"], e["b"]) for e in js) - .01 and r["report"]["reach"] >= max(math.dist(e["a"], e["b"]) for e in big if e["kind"] == "beam") - .01)
gaps = sorted({round(e["a"][0], 2) for e in js})
check("Joists are never farther apart than the spacing", len(gaps) > 5 and max(y - x for x, y in zip(gaps, gaps[1:])) <= r["report"]["oc"] + .02, gaps[:5])
check("Laying it out again replaces its own pieces only", (lambda q: len(q[0]["els"]) == len(m["els"]) and sums(q[0]) == b)(again(m)))
wide = again(m, oc=8)[0]
check("A wider spacing takes fewer joists", sums(wide)["STL-JOIST"] < b["STL-JOIST"])
heavy = again(m, live=90)[1]["report"]
check("More snow takes more steel", heavy["lb"] > r["report"]["lb"], (heavy["lb"], r["report"]["lb"]))
own = {"id": "mine", "kind": "beam", "type": next(x for x, y in bim.types_of(base).items() if y["kind"] == "beam" and y.get("plf")), "level": next(e["level"] for e in m["els"] if e["id"] == t["id"]), "a": [0, 60], "b": [200, 60]}
q = again(bim.clean({**base, "els": [*base["els"], own]}))[0]
check("A beam drawn by hand stays", any(e["id"] == "mine" for e in q["els"]))
gone = bim.clean({**m, "els": [{**e, "phase": "demo"} if e["id"] == js[0]["id"] else e for e in m["els"]]})
L = math.dist(js[0]["a"], js[0]["b"])
check("Taking a joist out goes by its weight", abs(sums(gone).get("DEMO-STEEL", 0) - bim.types_of(m)[js[0]["type"]]["plf"] * L) < 2, sums(gone).get("DEMO-STEEL"))
h, r, t = framed("house", 40, 28, 2, across=False)
plain = bim.clean(bim.start_building("house", 40, 28, 2))
a, b = sums(plain), sums(h)
check("Joists of a wood floor are counted but not priced twice", r["report"]["joists"] > 40 and b["WD-IJOIST"] == a["WD-IJOIST"] and b.get("WD-LVL", 0) > 0 and not any("web" in x for x in r["types"]), (a.get("WD-IJOIST"), b.get("WD-IJOIST")))
check("The floor keeps which way its joists run", next(e for e in h["els"] if e["id"] == t["id"])["frame"]["dir"] in (0, 90))
text = "".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(h, {"name": "Framed"}, "tabloid"), filetype="pdf"))
check("The PDF has a framing plan with sizes and joists", "framing plan" in text and "Wood joists" in text and "LVL 3-1/2" in text)
check("A model without framing has no framing plan", "framing plan" not in "".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(plain, {"name": "Plain"}, "tabloid"), filetype="pdf")))
try:
    bimjoist.lay(plain, bim.solve(plain, geometry=False), bim.types_of(plain), "nothing")
    check("Framing something that is not there is refused", False)
except Exception as e:
    check("Framing something that is not there is refused", isinstance(e, bimjoist.FrameError), repr(e))

print("Columns carry the levels above them")
tall = bim.clean(bim.start_building("office", 120, 80, 3))
tall["els"] = [e for e in tall["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
for i in range(3):
    tall, _, _ = again(tall, i)
tels = [dict(e) for e in tall["els"]]
tcol = lambda L: sorted({e["type"] for e in tels if e["kind"] == "column" and e["level"] == L})
check("Each laid-out column keeps the load of its own floor", all(e.get("load", 0) > 1000 for e in tels if e["kind"] == "column" and e.get("set")) and len([e for e in tels if e["kind"] == "column"]) == 18)
before_ = (tcol("L1"), tcol("L2"), tcol("L3"))
tt, grew, padsup = bimjoist.stack(tels, tall["levels"], bim.types_of(tall))
rank_ = {"C-" + s[0].upper().replace("/", "-"): n for n, s in enumerate(bimjoist.POSTS)}
check("Columns under two more levels grow, the top ones stay", grew == 12 and tcol("L3") == before_[2] and min(rank_[x] for x in tcol("L1")) > max(rank_[x] for x in tcol("L2")) >= min(rank_[x] for x in tcol("L2")) > max(rank_[x] for x in before_[1]), (grew, tcol("L1"), tcol("L2"), tcol("L3")))
check("Their pads grow with them and the new sizes come as types", padsup == 6 and {t["id"] for t in tt} >= set(tcol("L1")) - set(bim.types_of(tall)) and any(t["kind"] == "footing" for t in tt), (padsup, [t["id"] for t in tt]))
again_ = [dict(e) for e in tels]
check("Sizing them twice changes nothing more", bimjoist.stack(again_, tall["levels"], {**bim.types_of(tall), **{t["id"]: t for t in tt}})[1:] == (0, 0))
lone = [dict(e) for e in m["els"]]
check("A building of one story is left alone", bimjoist.stack(lone, m["levels"], bim.types_of(m))[1:] == (0, 0))

print("Joists under sloped roofs")


def sloped(shape, pitch, use="warehouse", w=200, d=120):
    b = bim.clean(bim.start_building(use, w, d, 1))
    b["els"] = [e for e in b["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
    rf = next(e for e in b["els"] if e["kind"] == "roof")
    rf["shape"], rf["pitch"] = shape, pitch
    return bim.clean(b), rf["id"]


for shape, pitch, tilts in (("shed", 1, {0, 3.33}), ("gable", 2, {-5, 0, 5})):
    sm, rid = sloped(shape, pitch)
    sm2, sr, st = again(sm)
    s2 = bim.solve(sm2, geometry=False)
    roofz = s2["els"][rid]["z"]
    bz = [s2["els"][e["id"]]["z"] for e in sm2["els"] if e["kind"] == "beam"]
    check(f"Under a {shape} roof the joists tilt with the slope", {round(e.get("tilt", 0), 2) for e in sm2["els"] if e["kind"] == "beam"} == tilts and st["id"] == rid, {round(e.get("tilt", 0), 2) for e in sm2["els"] if e["kind"] == "beam"})
    check(f"Under a {shape} roof every piece stays under the roof and reaches up to it", max(z[1] for z in bz) <= roofz[1] + .01 and max(z[1] for z in bz) > roofz[1] - 1.5 and min(z[0] for z in bz) > roofz[0] - 3, (roofz, min(z[0] for z in bz), max(z[1] for z in bz)))
    hs = sorted({round(e["height"], 1) for e in sm2["els"] if e["kind"] == "column"})
    check(f"Under a {shape} roof columns are taller toward the high side", len(hs) > 1 and hs[-1] - hs[0] > 2, hs)
    if shape == "gable":
        mid = [e for e in sm2["els"] if e["kind"] == "beam" and not e.get("infill") and abs(e["a"][1] - 60) < .1 and abs(e["b"][1] - 60) < .1]
        check("A beam runs under the ridge", len(mid) >= 4 and any("ridge" in x for x in sr["report"]["notes"]), (len(mid), sr["report"]["notes"]))
        feet3 = sum(math.hypot(math.dist(e["a"], e["b"]), e.get("tilt", 0)) for e in sm2["els"] if e.get("infill"))
        check("Sloping joists are priced by their true length", abs(sums(sm2)["STL-JOIST"] - feet3) < 1 and feet3 > sr["report"]["feet"] + 20, (sums(sm2)["STL-JOIST"], feet3, sr["report"]["feet"]))
hm, hid = sloped("gable", 6, "house", 40, 28)
check("A roof on trusses is offered as trusses", next(t["family"] for t in bimjoist.targets(hm, bim.solve(hm, geometry=False), bim.types_of(hm)) if t["id"] == hid) == "truss")
before = sums(hm)
hm2, hr, ht = again(hm)
roof2 = next(e for e in hm2["els"] if e["id"] == hid)
check("Trusses go from wall to wall at 2 ft, across the ridge", hr["report"]["joists"] == 21 and hr["report"]["longest"] == 28 and roof2.get("frame", {}).get("oc") == 2 and roof2["frame"]["dir"] % 180 == 90 and not hr["report"]["columns"], (hr["report"]["joists"], hr["report"]["longest"], roof2.get("frame")))
check("Trusses are counted, not priced again", sums(hm2) == before and not [e for e in hm2["els"] if e.get("set") == hid])
hp, pid_ = sloped("hip", 2)
hp2, pr, pt = again(hp)
s2 = bim.solve(hp2, geometry=False)
he = next(e for e in hp2["els"] if e["id"] == pid_)
hroof = bimroof.surface(he, bim.types_of(hp2)[he["type"]], 24)
gap = lambda x: [hroof.under(tuple(p)) - (24 + x["offset"] + k * x.get("tilt", 0)) for p, k in ((x["a"], 0), ([(x["a"][j] + x["b"][j]) / 2 for j in (0, 1)], .5), (x["b"], 1))]
pieces = [e for e in hp2["els"] if e["kind"] == "beam" and e.get("set") == pid_]
check("Under a hip roof every piece follows one side of the roof", pieces and all(max(gap(x)) - min(gap(x)) < .02 for x in pieces), max(max(gap(x)) - min(gap(x)) for x in pieces))
diag = [x for x in pieces if not x.get("infill") and abs(abs(x["b"][0] - x["a"][0]) - abs(x["b"][1] - x["a"][1])) < .2 and abs(x["b"][0] - x["a"][0]) > 3]
ends = {(round(p[0]), round(p[1])) for x in diag for p in (x["a"], x["b"])}
check("A beam runs under each of the four hips, from the corners to the ends of the ridge", len(diag) >= 8 and {(0, 0), (200, 0), (200, 120), (0, 120), (60, 60), (140, 60)} <= ends and any("hip" in x for x in pr["report"]["notes"]), (len(diag), sorted(ends)[:12]))
check("Columns stand under the ends of the ridge", all(any(e["kind"] == "column" and math.dist(e["p"], p) < 1 for e in hp2["els"]) for p in ((60, 60), (140, 60))))
def ell(shape="hip", pitch=2, rtype=None, dormers=None):
    """A 200 x 120 ft warehouse with a 100 x 60 ft corner left out, walls and all."""
    b, rid = sloped(shape, pitch)
    P = [[0, 0], [200, 0], [200, 60], [100, 60], [100, 120], [0, 120]]
    w0 = next(e for e in b["els"] if e["kind"] == "wall")
    hosts = {e["id"] for e in b["els"] if e["kind"] == "wall"}
    b["els"] = [e for e in b["els"] if e["kind"] != "wall" and e.get("host") not in hosts]
    b["els"] += [{**w0, "id": f"lw{i}", "a": p, "b": q} for i, (p, q) in enumerate(zip(P, P[1:] + P[:1]))]
    for e in b["els"]:
        if e["kind"] in ("roof", "floor") and "poly" in e:
            e["poly"] = [list(p) for p in P]
        if e["kind"] == "roof":
            e["type"] = rtype or e["type"]
            if dormers:
                e["dormers"] = dormers
    return bim.clean(b), rid


print("Joists under hip roofs on L shapes, and round dormers")
lp, lid = ell()
lp2, lr, lt = again(lp, across=False)
le = next(e for e in lp2["els"] if e["id"] == lid)
lroof = bimroof.surface(le, bim.types_of(lp2)[le["type"]], 24)
lgap = lambda x: [lroof.under(tuple(p)) - (24 + x["offset"] + k * x.get("tilt", 0)) for p, k in ((x["a"], 0), ([(x["a"][j] + x["b"][j]) / 2 for j in (0, 1)], .5), (x["b"], 1))]
lpieces = [e for e in lp2["els"] if e["kind"] == "beam" and e.get("set") == lid]
check("Under a hip roof on an L every piece follows one side of the roof", len(lpieces) > 150 and all(max(lgap(x)) - min(lgap(x)) < .02 for x in lpieces), max(max(lgap(x)) - min(lgap(x)) for x in lpieces))
lj = [x for x in lpieces if x.get("infill")]
dirs = {(round(abs(x["b"][0] - x["a"][0]) / math.dist(x["a"], x["b"])), round(abs(x["b"][1] - x["a"][1]) / math.dist(x["a"], x["b"]))) for x in lj}
check("Joists run down every side, both ways on plan, uphill", dirs == {(1, 0), (0, 1)} and all(x.get("tilt", 0) > 0 for x in lj) and lr["report"]["joists"] == len(lj), (dirs, len(lj)))
lb = [x for x in lpieces if not x.get("infill")]
lends = {(round(p[0]), round(p[1])) for x in lb for p in (x["a"], x["b"])}
flat_ = [x for x in lb if abs(x.get("tilt", 0)) < .01 and math.dist(x["a"], x["b"]) > 5]
check("Beams run under both ridges", any(abs(x["a"][1] - 30) < .1 and abs(x["b"][1] - 30) < .1 for x in flat_) and any(abs(x["a"][0] - 50) < .1 and abs(x["b"][0] - 50) < .1 for x in flat_), [(x["a"], x["b"]) for x in flat_][:6])
check("Beams run under the hips and the valley, from the corners", {(0, 0), (200, 0), (200, 60), (0, 120), (100, 120), (100, 60)} <= lends and min(math.dist(x["a"], x["b"]) for x in lb) > 2, sorted(lends)[:30])
lc = [e for e in lp2["els"] if e["kind"] == "column" and e.get("set") == lid]
check("Columns stand under the ridge ends and not at the walls", lc and all(any(math.dist(e["p"], p) < 1 for e in lc) for p in ((50, 50), (50, 70), (70, 30), (170, 30))) and all(4 < e["p"][0] < 196 and 4 < e["p"][1] < 116 for e in lc), sorted((round(e["p"][0]), round(e["p"][1])) for e in lc))
check("Joists longer than the longest allowed get a beam across them", lr["report"]["longest"] <= 40.9 and any("every side" in x for x in lr["report"]["notes"]), lr["report"]["longest"])
gp, gid = ell("gable", 3)
gp2, gr, gt = again(gp, across=False)
check("A gable roof on an L is laid out too", gr["report"]["joists"] > 100 and gr["report"]["columns"] > 0, (gr["report"]["joists"], gr["report"]["columns"]))
wp, wid = ell("hip", 4, "R-EPDM")
wp2, wr, wt = again(wp, across=False)
wf = next(e for e in wp2["els"] if e["id"] == wid).get("frame") or {}
check("Wood joists under such a roof are kept as lines for the drawings", wr["report"]["family"] == "wood" and len(wf.get("lines") or []) == wr["report"]["joists"] > 300 and not [e for e in wp2["els"] if e.get("infill")], (wr["report"]["family"], len(wf.get("lines") or []), wr["report"]["joists"]))
wpdf = pymupdf.open(stream=bimsheets.pdf(wp2, {"name": "L"}, "tabloid"))
check("The framing plan says how many, down each side", any("down each side" in pg.get_text() for pg in wpdf), [pg.get_text()[:30] for pg in wpdf])
dm, did = sloped("gable", 6, "warehouse", 80, 40)
next(e for e in dm["els"] if e["id"] == did)["dormers"] = [{"p": [20, 8], "w": 8}, {"p": [55, 32], "w": 10, "shape": "shed"}]
dm = bim.clean(dm)
check("A roof with dormers can be framed", did in [t["id"] for t in bimjoist.targets(dm, bim.solve(dm, geometry=False), bim.types_of(dm))])
dm2, dr, dt = again(dm, across=False)
dp = [e for e in dm2["els"] if e["kind"] == "beam" and e.get("set") == did]
trim = [x for x in dp if not x.get("infill") and abs(x["a"][0] - x["b"][0]) < .01 and round(x["a"][0]) in (16, 24) and max(x["a"][1], x["b"][1]) <= 16.1]
check("The joists cut by a dormer end on beams beside it", len(trim) == 2 and all(abs(abs(x.get("tilt", 0)) - 4) < .05 for x in trim) and not any(x.get("infill") and min(x["a"][1], x["b"][1]) < 7 and max(x["a"][1], x["b"][1]) > 17 and 16.5 < x["a"][0] < 23.5 for x in dp), [(x["a"], x["b"], x.get("tilt")) for x in trim])
inside_d = [x for x in dp if x.get("infill") and 16 < (x["a"][0] + x["b"][0]) / 2 < 24 and 8 < (x["a"][1] + x["b"][1]) / 2 < 14 and abs(x["a"][1] - x["b"][1]) < .01]
main_z = lambda p: 24 + .5 * p[1]
check("The dormer's own roof gets joists, above the main roof", inside_d and all(24 + x["offset"] > main_z(x["a"]) + 1 for x in inside_d), [(x["a"], x["b"], x["offset"]) for x in inside_d][:3])
dc = [e for e in dm2["els"] if e["kind"] == "column" and e.get("set") == did]
check("Dormers add no columns: only the ridge beam stands on them", dr["report"]["columns"] == len(dc) and all(abs(e["p"][1] - 20) < .5 for e in dc) and any("dormer" in x for x in dr["report"]["notes"]), [e["p"] for e in dc])
fl, fid = ell("hip", 4)
next(e for e in fl["els"] if e["id"] == fid)["cutoff"] = 6
fl = bim.clean(fl)
fl2, fr_, ft_ = again(fl, across=False)
fb = [e for e in fl2["els"] if e["kind"] == "beam" and e.get("set") == fid]
ftop = [x for x in fb if not x.get("infill") and abs(x.get("tilt", 0)) < .01 and abs(24 + x["offset"] - 30) < 1]
on_cut = lambda p: any(abs(p[0] - v) < .1 for v in (18, 82, 182)) or any(abs(p[1] - v) < .1 for v in (18, 42, 102))
check("A roof cut off flat gets a beam round the cut", len(ftop) >= 8 and all(on_cut(x["a"]) and on_cut(x["b"]) for x in ftop) and abs(sum(math.dist(x["a"], x["b"]) for x in ftop) - 2 * (164 + 84)) < 1, (len(ftop), sum(math.dist(x["a"], x["b"]) for x in ftop)))
check("Its joists stop at the cut and none is above it", all(24 + x["offset"] + max(0, x.get("tilt", 0)) <= 30.01 for x in fb) and fr_["report"]["longest"] < 19 and any("cut off" in x for x in fr_["report"]["notes"]), (max(24 + x["offset"] + max(0, x.get("tilt", 0)) for x in fb), fr_["report"]["longest"]))
check("Columns stand under the corners of the cut", all(any(e["kind"] == "column" and math.dist(e["p"], p) < 1 for e in fl2["els"]) for p in ((18, 18), (182, 18), (182, 42), (82, 42), (82, 102), (18, 102))))
gc_, gcid = sloped("gable", 6, "warehouse", 80, 40)
next(e for e in gc_["els"] if e["id"] == gcid)["cutoff"] = 5
gc2, gcr, _ = again(bim.clean(gc_), across=False)
check("A gable cut off flat is framed the same way, with no beam where the ridge would be", not any(e["kind"] == "beam" and e.get("set") == gcid and abs(e["a"][1] - 20) < .1 and abs(e["b"][1] - 20) < .1 for e in gc2["els"]) and gcr["report"]["longest"] < 11, gcr["report"]["longest"])

print("Flat roofs with raised and lowered points")
pm_ = bim.clean(bim.start_building("warehouse", 200, 120, 1))
pm_["els"] = [e for e in pm_["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
pr_ = next(e for e in pm_["els"] if e["kind"] == "roof")
flat_r = bimjoist.lay(pm_, bim.solve(pm_, geometry=False), bim.types_of(pm_), pr_["id"])
pr_["shape"], pr_["pts"] = "shaped", [[100, 60, 1.5], [50, 30, -.5]]
pm_ = bim.clean(pm_)
ps_ = bim.solve(pm_, geometry=False)
check("Such a roof can be framed", pr_["id"] in [t["id"] for t in bimjoist.targets(pm_, ps_, bim.types_of(pm_))] and ps_["els"][pr_["id"]]["z"][0] < 24 - .4, ps_["els"][pr_["id"]]["z"])
shaped_r = bimjoist.lay(pm_, ps_, bim.types_of(pm_), pr_["id"])
tops_ = {round(24 + x["offset"] + max(0, x.get("tilt", 0)), 2) for x in shaped_r["add"] if x.get("infill")}
check("Its frame is level, under the roof's lowest point, and as large as a flat roof's", len(tops_) == 1 and abs(tops_.pop() - ps_["els"][pr_["id"]]["z"][0]) < .01 and not any(x.get("tilt") for x in shaped_r["add"]) and shaped_r["report"]["joists"] == flat_r["report"]["joists"] and any("level" in x for x in shaped_r["report"]["notes"]), (shaped_r["report"]["joists"], flat_r["report"]["joists"], shaped_r["report"]["notes"]))

print("Ramps")
import bimaccess as _ba
rb_ = bim.clean(bim.start_building("office", 80, 50, 1))
def ramp_(L, w, rise, rails, mark=True):
    x = json.loads(json.dumps(rb_))
    lv = x["levels"][0]["id"]
    x["els"].append({"id": "rp", "kind": "shape", "type": "Z-CONC", "level": lv, "form": "pull", "poly": [[-L - 5, 0], [-5, 0], [-5, w], [-L - 5, w]], "h": rise, "fall": rise, "dir": 180, **({"ramp": True} if mark else {})})
    rt = next(t["id"] for t in bim.types_of(x).values() if t["kind"] == "railing")
    x["els"] += [{"id": "rr%d" % k, "kind": "railing", "type": rt, "level": lv, "path": [[-L - 5, k * w], [-5, k * w]], "rise": [0, rise]} for k in range(rails)]
    x = bim.clean(x)
    s = bim.solve(x, geometry=False)
    return s["els"]["rp"]["q"], [r for r in _ba.check(x, s, bim.types_of(x))["rows"] if "rp" in r["ids"]], _ba.check(x, s, bim.types_of(x))["looked"]
q_, rows_, lk_ = ramp_(30, 4, 2.5, 2)
check("A ramp is a wedge: half the volume of its block, and it knows its run, rise and width", abs(q_["volume"] - 150) < .01 and abs(q_["run"] - 30) < 1e-6 and abs(q_["rise"] - 2.5) < 1e-6 and abs(q_["across"] - 4) < 1e-6 and abs(q_["top"] - 4 * math.hypot(30, 2.5)) < .01, q_)
check("At 1 in 12, 30 in of rise, 4 ft wide with two railings, the access list has nothing to say and counts it", rows_ == [] and lk_["ramps"] == 1, (rows_, lk_))
q_, rows_, lk_ = ramp_(20, 4, 2.5, 2)
check("A steeper ramp is listed with the length it would need", len(rows_) == 1 and rows_[0]["rule"] == "405.2" and "1 in 8.0" in rows_[0]["text"] and "30 ft long" in rows_[0]["text"], rows_)
q_, rows_, lk_ = ramp_(48, 2.5, 4, 1)
check("Too much rise in one run, too narrow and a railing on one side only are all said", len(rows_) == 1 and all(k in rows_[0]["text"] for k in ("405.6", "405.5", "405.8")) and "405.2" not in rows_[0]["text"], rows_)
q_, rows_, lk_ = ramp_(6, 4, .5, 0)
check("A ramp that rises 6 in needs no railings", rows_ == [], rows_)
q_, rows_, lk_ = ramp_(20, 4, 2.5, 0, mark=False)
check("A shape with a sloping top that is not a ramp is left alone", rows_ == [] and lk_["ramps"] == 0 and "run" not in q_, (rows_, lk_))

print("Footings under a basement that a pad already dug out")
bm_ = bim.clean(bim.start_building("house", 36, 26, 1))
bl_ = bm_["levels"][0]["id"]
bm_["levels"].insert(0, {"id": "LB", "name": "Basement", "elev": -9})
bm_["els"] = [e for e in bm_["els"] if e["kind"] != "footing"]
bm_["els"].append({"id": "bf", "kind": "footing", "type": "G-STRIP24", "level": "LB", "a": [0, 0], "b": [0, 26], "offset": -.333})
bm_ = bim.clean(bm_)
dig0_ = bim.solve(bm_, geometry=False)["els"]["bf"]["q"]["dig"]
bm_["els"].append({"id": "bp", "kind": "shape", "type": "Z-PAD", "level": "LB", "form": "pull", "poly": [[-2, -2], [38, -2], [38, 28], [-2, 28]], "h": .333, "z": -.667})
bm_ = bim.clean(bm_)
dig1_ = bim.solve(bm_, geometry=False)["els"]["bf"]["q"]["dig"]
check("Without a pad a basement footing is dug from the ground floor's height", abs(dig0_ - 26 * 4 * 10.333) < 1, dig0_)
check("Under a pad it is dug only from the pad's bottom, so the hole is not counted twice", abs(dig1_ - 26 * 4 * 1.0) < 1 and dig1_ < dig0_ / 8, (dig0_, dig1_))

print("A room's name in an enlarged part")
dn_ = bim.clean(bim.start_building("house", 44, 28, 1))
dl_ = dn_["levels"][0]["id"]
dn_["els"] = [e for e in dn_["els"] if e["kind"] != "room"] + [{"id": "rq", "kind": "room", "level": dl_, "p": [9.0, 7.5], "name": "Long living room name"}]
def words_(box, tags=None):
    m_ = bim.clean({**dn_, "tags": tags or {}, "details": [{"id": "q1", "box": box, "level": dl_}]})
    with pymupdf.open(stream=bimsheets.pdf(m_, {"name": "Names"}, only={"q1"})) as d_:
        pg_ = next(q for q in d_ if q.get_text().startswith("Enlarged"))
        return [w for w in pg_.search_for("Long living room name")], pg_.rect
for tg_ in ({}, {"room": "name"}):
    got_, page_ = words_([1, 1, 9.5, 9.5], tg_)
    check(f"A name whose own place is at the edge of the part is moved in whole ({'tags' if tg_ else 'no tags'})", len(got_) == 1, got_)
check("A part too narrow for the name leaves it out", words_([1, 1, 2, 12])[0] == [], words_([1, 1, 2, 12])[0])

print("Two existing rooms once the wall between them comes out")
rm_ = bim.new_model()
rv_ = rm_["levels"][0]["id"]
rm_["els"] = [{"id": "w%d" % i, "kind": "wall", "type": "W-WOOD6-FC", "level": rv_, "a": a, "b": b, "phase": "old"} for i, (a, b) in enumerate([([0, 0], [30, 0]), ([30, 0], [30, 20]), ([30, 20], [0, 20]), ([0, 20], [0, 0])])]
rm_["els"] += [{"id": "wp", "kind": "wall", "type": "W-WOOD4", "level": rv_, "a": [15, 0], "b": [15, 20], "phase": "old"},
               {"id": "ra", "kind": "room", "level": rv_, "p": [7, 10], "name": "Den", "phase": "old"}, {"id": "rb", "kind": "room", "level": rv_, "p": [22, 10], "name": "Study", "phase": "old"}]
rm_ = bim.clean(rm_)
check("With the wall standing both rooms count and nothing is said", not [w for w in bim.solve(rm_, geometry=False)["warnings"] if "space" in w["text"]])
next(e for e in rm_["els"] if e["id"] == "wp")["phase"] = "demo"
said_ = [w["text"] for w in bim.solve(rm_, geometry=False)["warnings"] if "space" in w["text"]]
check("With the wall marked to come out, the note says why the second name is not counted", len(said_) == 1 and "once the wall between them is out" in said_[0] and "Den" in said_[0] and "Study" in said_[0], said_)
next(e for e in rm_["els"] if e["id"] == "wp")["phase"] = "old"; rm_["els"].append({"id": "rc", "kind": "room", "level": rv_, "p": [8, 5], "name": "Nook"})
said_ = [w["text"] for w in bim.solve(bim.clean(rm_), geometry=False)["warnings"] if "space" in w["text"]]
check("Two names in one space with no wall coming out keep the plain note", len(said_) == 1 and "draw a wall between them" in said_[0], said_)

print("Ramps in runs with landings")
x_ = json.loads(json.dumps(rb_))
lv_ = x_["levels"][0]["id"]
rt_ = next(t["id"] for t in bim.types_of(x_).values() if t["kind"] == "railing")
x_["els"] += [{"id": "r1", "kind": "shape", "type": "Z-CONC", "level": lv_, "form": "pull", "poly": [[-70, 0], [-40, 0], [-40, 4], [-70, 4]], "h": 2.5, "fall": 2.5, "dir": 180, "ramp": True},
              {"id": "ld", "kind": "shape", "type": "Z-CONC", "level": lv_, "form": "pull", "poly": [[-40, 0], [-35, 0], [-35, 4], [-40, 4]], "h": 2.5},
              {"id": "r2", "kind": "shape", "type": "Z-CONC", "level": lv_, "form": "pull", "poly": [[-35, 0], [-5, 0], [-5, 4], [-35, 4]], "h": 5, "fall": 2.5, "dir": 180, "ramp": True}]
x_["els"] += [{"id": "rl%d" % k, "kind": "railing", "type": rt_, "level": lv_, "path": [[-70, k * 4], [-40, k * 4], [-35, k * 4], [-5, k * 4]], "rise": [0, 2.5, 2.5, 5]} for k in (0, 1)]
x_ = bim.clean(x_)
s_ = bim.solve(x_, geometry=False)
a_ = _ba.check(x_, s_, bim.types_of(x_))
check("The upper run stands on a block: it rises 30 in over 30 ft and holds the block under it", abs(s_["els"]["r2"]["q"]["rise"] - 2.5) < 1e-6 and abs(s_["els"]["r2"]["q"]["run"] - 30) < 1e-6 and abs(s_["els"]["r2"]["q"]["volume"] - (30 * 4 * 2.5 + 150)) < .01, s_["els"]["r2"]["q"])
check("Two runs of 30 in with a landing between, under railings that run on over both, are not listed", [r for r in a_["rows"] if set(r["ids"]) & {"r1", "r2"}] == [] and a_["looked"]["ramps"] == 2, [r["text"] for r in a_["rows"] if set(r["ids"]) & {"r1", "r2"}])
x_["els"] = [e for e in x_["els"] if e["id"] != "rl1"]
a_ = _ba.check(x_, bim.solve(x_, geometry=False), bim.types_of(x_))
check("Without the railing on one side both runs are listed", sorted(i for r in a_["rows"] for i in r["ids"] if i in ("r1", "r2")) == ["r1", "r2"] and all("405.8" in r["text"] for r in a_["rows"] if set(r["ids"]) & {"r1", "r2"}), [r["text"] for r in a_["rows"]][-2:])

print("Schedules of your own for an opened file")
import bimlists as _bl, openpyxl
om_ = bim.clean(bim.start_building("office", 80, 50, 2))
orf_ = bimifc.read(bimifc.write(om_, bim.solve(om_), bim.types_of(om_), bim.marks(om_), "2026-01-01T00:00:00").encode())
ol1_ = orf_["levels"][0]["id"]
nd_ = [n for n, e in enumerate(orf_["els"]) if e["kind"] == "Door"]
nw_ = [e for e in orf_["els"] if e["kind"] == "Wall"]
asks_ = _bl.ref_clean([{"id": "a1", "name": "Doors", "kind": "Door", "by": ["type", "level"]}, {"id": "a2", "name": "Doors", "kind": "Door", "by": [], "level": ol1_},
                       {"id": "a3", "name": "Walls", "kind": "Wall", "by": ["level"], "level": "nope", "find": "  "}, {"id": "a4", "name": "x", "kind": "Spaceship"}, {"id": "a1", "name": "again", "kind": "Wall"}], orf_)
check("An opened file's schedules are checked: a kind or level the file lacks and a repeated id go, a repeated name is numbered", [(a["id"], a["name"], a.get("level")) for a in asks_] == [("a1", "Doors", None), ("a2", "Doors (2)", ol1_), ("a3", "Walls", None)], asks_)
tb_ = {t["id"]: t for t in _bl.ref_tables(orf_, asks_)}
check("Doors by type and level count every door of the file once", tb_["a1"]["head"][:3] == ["Type", "Level", "Count"] and sum(r["cells"][2] for r in tb_["a1"]["rows"]) == len(nd_) == tb_["a1"]["total"][2] and sorted(i for r in tb_["a1"]["rows"] for i in r["ids"]) == nd_, (tb_["a1"]["head"], tb_["a1"]["total"], len(nd_)))
check("One level only lists that level's doors, a row each, and says so", len(tb_["a2"]["rows"]) == sum(1 for n in nd_ if orf_["els"][n].get("level") == ol1_) > 0 and tb_["a2"]["head"][:3] == ["Name", "Type", "Level"] and "only" in tb_["a2"]["note"], (len(tb_["a2"]["rows"]), tb_["a2"]["note"]))
wl_ = tb_["a3"]
li_ = wl_["head"].index("Length, ft")
check("Walls by level add up to the file's wall length", [r["cells"][0] for r in wl_["rows"]] == [l["name"] for l in orf_["levels"] if any(e.get("level") == l["id"] for e in nw_)] and abs(wl_["total"][li_] - sum(e["q"].get("length") or 0 for e in nw_)) < .05 and abs(sum(r["cells"][li_] for r in wl_["rows"]) - wl_["total"][li_]) < .05, (wl_["head"], wl_["total"]))
tk_ = _bl.ref_tables(orf_, asks_, nd_[:3])
check("Objects that became editable are left out", tk_[0]["total"][2] == len(nd_) - 3, tk_[0]["total"])
fw_ = _bl.ref_tables(orf_, _bl.ref_clean([{"id": "f", "name": "None", "kind": "Wall", "by": ["type"], "find": "zzzz"}], orf_))[0]
check("Words no type holds give an empty schedule, not an error", fw_["rows"] == [] and fw_["total"][1] == 0, fw_)
bk_ = openpyxl.load_workbook(io.BytesIO(bimsheets.ref_xlsx(orf_, [("Doors: by/type?", t["head"], [r["cells"] for r in t["rows"]] + [t["total"]]) for t in [tb_["a1"]]] + [("By type", ["a"], [[1]])])))
check("They come first in the file's Excel sheet, with a name a sheet can carry", bk_.sheetnames[0] == "Doors  by type" and len(bk_.sheetnames) == 4 and len(set(n.lower() for n in bk_.sheetnames)) == 4 and bk_[bk_.sheetnames[0]].max_row == len(tb_["a1"]["rows"]) + 2, bk_.sheetnames)

print("Revisions and their clouds")
import bimrevs
rv_ = bim.clean(bim.start_building("office", 80, 50, 2))
L1_, L2_ = rv_["levels"][0]["id"], rv_["levels"][1]["id"]
rv_["revs"] = [{"id": "ra", "name": "  Owner   moved the break room ", "date": "Dec 1, 2026"}, {"id": "rb", "name": "", "date": ""}]
rv_["clouds"] = [{"id": "c1", "level": L1_, "a": [30, 20], "b": [10, 5], "rev": "ra"}, {"id": "c2", "level": L2_, "a": [0, 0], "b": [8, 8], "rev": "rb"},
                 {"id": "c3", "level": L1_, "a": [0, 0], "b": [8, 8], "rev": "gone"}, {"id": "c4", "level": "gone", "a": [0, 0], "b": [8, 8], "rev": "ra"}, {"id": "c5", "level": L1_, "a": [0, 0], "b": [.2, 8], "rev": "ra"}]
rv_ = bim.clean(rv_)
check("Revisions are kept in order, tidied, and a nameless one is named by its number", [(r["id"], r["name"], r["date"]) for r in rv_["revs"]] == [("ra", "Owner moved the break room", "Dec 1, 2026"), ("rb", "Revision 2", "")], rv_["revs"])
check("A cloud keeps its two corners in order; one without its level or revision, or too thin, is dropped", [(c["id"], c["a"], c["b"]) for c in rv_["clouds"]] == [("c1", [10, 5], [30, 20]), ("c2", [0, 0], [8, 8])], rv_["clouds"])
check("The table counts each revision's clouds, and a plan gets its own clouds with their numbers", [(r["no"], r["clouds"]) for r in bimrevs.rows(rv_)] == [(1, 1), (2, 1)] and [(c["id"], c["no"]) for c in bimrevs.drawn(rv_, L2_)] == [("c2", 2)], bimrevs.rows(rv_))
check("Cleaning again changes nothing", bim.clean(rv_) == rv_)
o_ = bimrevs.outline(100, 100, 200, 160, 5)
check("A cloud's outline closes, and bulges out of its box by less than one arc", o_[0] == o_[-1] and min(p[0] for p in o_) < 100 and min(p[0] for p in o_) > 94 and max(p[1] for p in o_) > 160 and max(p[1] for p in o_) < 166, (min(p[0] for p in o_), max(p[1] for p in o_)))
d_ = pymupdf.open(stream=bimsheets.pdf(rv_, {"name": "Revision job"}), filetype="pdf")
t_ = [pg.get_text() for pg in d_]
check("Every sheet prints the revisions in its title strip", all("Revisions" in x and "Owner moved the break room" in x and "Dec 1, 2026" in x for x in t_), [x[-200:] for x in t_ if "Revisions" not in x][:1])
nb_ = bim.clean(bim.start_building("office", 80, 50, 2))
t0_ = [pg.get_text() for pg in pymupdf.open(stream=bimsheets.pdf(nb_, {"name": "Revision job"}), filetype="pdf")]
check("A model without revisions prints none, and has the same sheets", len(t0_) == len(t_) and not any("Revisions" in x for x in t0_), (len(t0_), len(t_)))
p1_ = next(i for i, x in enumerate(t_) if x.lstrip().startswith(rv_["levels"][0]["name"] + " plan") or (rv_["levels"][0]["name"] + " plan") in x)
dr_ = lambda doc, i: sum(len(g["items"]) for g in doc[i].get_drawings())
d0_ = pymupdf.open(stream=bimsheets.pdf(nb_, {"name": "Revision job"}), filetype="pdf")
check("The plan of a level with a cloud has more line work than without it", dr_(d_, p1_) > dr_(d0_, p1_), (dr_(d_, p1_), dr_(d0_, p1_)))
rv_["revs"] += [{"id": "r%d" % i, "name": "Change %d" % i, "date": ""} for i in range(3, 6)]
t5_ = pymupdf.open(stream=bimsheets.pdf(bim.clean(rv_), {"name": "Revision job"}), filetype="pdf")[0].get_text()
check("With five revisions a sheet shows the newest three and says so", "the newest 3 of 5" in t5_ and "Change 5" in t5_ and "Change 3" in t5_ and "Owner moved" not in t5_, t5_[-300:])

print("Openings in roofs")
same_ = lambda a, b, tol=.01: abs(a - b) <= tol * max(1.0, abs(b))
om, oid = ell("hip", 4)
oe = next(e for e in om["els"] if e["id"] == oid)
q0 = bim.solve(om, geometry=False)["els"][oid]["q"]
oe["holes"] = [[[120, 10], [130, 10], [130, 22], [120, 22]], [[20, 30], [20, 14], [34, 14], [34, 30]], [[190, 50], [230, 50], [230, 55], [190, 55]], [[60, 5], [70, 5], [65, 8], [70, 11], [60, 11]]]
om = bim.clean(om)
os_ = bim.solve(om, geometry=False)
q1 = os_["els"][oid]["q"]
k4 = math.sqrt(1 + (4 / 12) ** 2)
check("An opening comes out of the roof's area, and its edge is no eave", q1["openings"] == 2 and same_(q0["plan"] - q1["plan"], 120 + 224) and same_(q0["area"] - q1["area"], 344 * k4) and same_(q1["eave"], q0["eave"]) and same_(q1["rake"], q0["rake"]) and q1["opening"] > 2 * (10 + 16), (q1["openings"], q0["plan"] - q1["plan"], q1["opening"], q0["eave"], q1["eave"]))
check("An opening past the edge or with a notch is left out, and says so", sum("opening" in x["text"].lower() for x in os_["warnings"] if x["id"] == oid) == 2, [x for x in os_["warnings"] if x["id"] == oid])
whole_ = sums({**om, "els": [{k: v for k, v in e.items() if k != "holes"} for e in om["els"]]})
less = {c: round(whole_[c] - v, 1) for c, v in sums(om).items() if abs(whole_.get(c, v) - v) > .5}
check("The roof's price lines go down by the opened area", less and all(abs(v - 344 * k4) < 2 or abs(v - 344) < 2 for v in less.values()), less)
om2, orr, _ = again(om, across=False)
ob = [e for e in om2["els"] if e["kind"] == "beam" and e.get("set") == oid]
mid_ = lambda x: [(x["a"][j] + x["b"][j]) / 2 for j in (0, 1)]
check("No joist crosses an opening", not any(x.get("infill") and (120.5 < mid_(x)[0] < 129.5 and 10.5 < mid_(x)[1] < 21.5 or 20.5 < mid_(x)[0] < 33.5 and 14.5 < mid_(x)[1] < 29.5) for x in ob))
rim_ = [x for x in ob if not x.get("infill") and all(119.9 < p[0] < 130.1 and 9.9 < p[1] < 22.1 for p in (x["a"], x["b"]))]
check("A beam goes round the opening, in the slope", len(rim_) == 4 and same_(sum(math.dist(x["a"], x["b"]) for x in rim_), 44) and sorted(round(abs(x.get("tilt", 0)), 2) for x in rim_) == [0, 0, 4, 4], [(x["a"], x["b"], x.get("tilt")) for x in rim_])
rim2 = [x for x in ob if not x.get("infill") and all(19.9 < p[0] < 34.1 and 13.9 < p[1] < 30.1 for p in (x["a"], x["b"])) and not (abs(x["a"][0] - x["a"][1]) < .1 and abs(x["b"][0] - x["b"][1]) < .1)]
check("Where an opening crosses a hip its beams follow each side of the roof", len(rim2) == 6 and same_(sum(math.dist(x["a"], x["b"]) for x in rim2), 60), [(x["a"], x["b"], x.get("tilt")) for x in rim2])
oc_ = [e for e in om2["els"] if e["kind"] == "column" and e.get("set") == oid]
check("The beams round an opening stand on no columns of their own", not any(math.dist(e["p"], p) < 1 for e in oc_ for p in ((120, 10), (130, 10), (130, 22), (120, 22), (34, 14), (20, 14), (34, 30))) and any("opening" in x for x in orr["report"]["notes"]), [e["p"] for e in oc_])

print("Skylights and roof hatches")
km_, kid_ = ell("hip", 4)
kl = next(e for e in km_["els"] if e["id"] == kid_)["level"]
kq0 = bim.solve(km_, geometry=False)["els"][kid_]["q"]
before_ = sums(km_)
km_["els"] += [{"id": "sk1", "kind": "item", "type": "I-SKYLIGHT", "level": kl, "p": [125, 15]}, {"id": "sk2", "kind": "item", "type": "I-HATCH", "level": kl, "p": [40, 60], "rot": 90}, {"id": "sk3", "kind": "item", "type": "I-SKYLIGHT-2", "level": kl, "p": [150, 100]}]
km_ = bim.clean(km_)
ks = bim.solve(km_, geometry=False)
kq = ks["els"][kid_]["q"]
check("A skylight and a hatch each open the roof they stand on, by their own size", kq["openings"] == 2 and same_(kq0["plan"] - kq["plan"], 16 + 7.5), (kq["openings"], kq0["plan"] - kq["plan"]))
check("They sit on the roof where they stand", same_(ks["els"]["sk1"]["z"][0], 24 + 15 / 3 + bim.types_of(km_)[next(e for e in km_["els"] if e["id"] == kid_)["type"]]["thick"] / 12, .001), ks["els"]["sk1"]["z"])
check("One that is not on a roof says so", [w["id"] for w in ks["warnings"] if "opens nothing" in w["text"]] == ["sk3"], [w for w in ks["warnings"] if w["id"].startswith("sk")])
after_ = sums(km_)
check("Each is priced by count at a price BidLine already had", after_.get("SKYLIGHT") == 2 and after_.get("ROOF-HATCH") == 1 and {"SKYLIGHT", "ROOF-HATCH"} <= set(A), (after_.get("SKYLIGHT"), after_.get("ROOF-HATCH")))
km2, kr, _ = again(km_, across=False)
krim = [e for e in km2["els"] if e["kind"] == "beam" and not e.get("infill") and all(122.9 < p[0] < 127.1 and 12.9 < p[1] < 17.1 for p in (e["a"], e["b"]))]
check("The joists are framed round a skylight as round a drawn opening", len(krim) == 4 and same_(sum(math.dist(e["a"], e["b"]) for e in krim), 16), [(e["a"], e["b"]) for e in krim])
moved = bim.clean({**km_, "els": [{**e, "p": [60, 20]} if e["id"] == "sk1" else e for e in km_["els"]]})
check("Moving the skylight moves its opening", not any(bimgeom.inside((125, 15), h) for h in bimroof.cuts(next(e for e in moved["els"] if e["id"] == kid_), moved["els"], bim.types_of(moved))) and any(bimgeom.inside((60, 20), h) for h in bimroof.cuts(next(e for e in moved["els"] if e["id"] == kid_), moved["els"], bim.types_of(moved))))

print("Wheelchair access")
import bimaccess


def plan(rooms, doors=()):
    """Rooms as boxes of stud walls on one level: [(name, x0, y0, x1, y1)], doors as [(type, wall number, at)]."""
    els, n = [], 0
    for name, x0, y0, x1, y1 in rooms:
        for a, b in (((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))):
            n += 1
            els.append({"id": f"w{n}", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": a, "b": b})
        els.append({"id": "r" + name, "kind": "room", "level": "L1", "p": ((x0 + x1) / 2, (y0 + y1) / 2), "name": name})
    els += [{"id": f"d{i}", "kind": "door", "type": t, "host": f"w{w}", "at": at} for i, (t, w, at) in enumerate(doors)]
    m = bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Roof", "elev": 10}], "els": els})
    return m, bimaccess.check(m, bim.solve(m, geometry=False), bim.types_of(m))


m, r = plan([("Corridor", 0, 0, 30, 3.2), ("Toilet", 40, 0, 45, 5), ("Restroom", 50, 0, 57.5, 8), ("Hall", 60, 0, 80, 5.5), ("Office", 0, 20, 12, 32)],
            [("D-WD-3070", 1, 5), ("D-H-IN24", 5, 2.5), ("D-H-IN24", 9, 3), ("D-HM-6070", 17, 6), ("D-WD-2868", 13, 5)])
by = {x["ids"][0]: x for x in r["rows"]}
check("A hall under 36 in is listed, a wider one is not", "rCorridor" in by and by["rCorridor"]["rule"] == "403.5.1" and "rHall" not in by, r["rows"])
check("A toilet room too small to turn in is listed", "rToilet" in by and "rRestroom" not in by and "rOffice" not in by, r["rows"])
slim = [x for x in r["rows"] if x["rule"] == "404.2.3"]
check("Doors under 32 in clear are listed by type, and 3 ft doors and pairs pass", sorted(len(x["ids"]) for x in slim) == [1, 2] and not any(i in ("d0", "d3") for x in slim for i in x["ids"]), slim)
check("It says how much it looked at", r["looked"] == {"doors": 5, "halls": 2, "toilets": 2, "ramps": 0}, r["looked"])
check("A circle is measured", abs(bimaccess.circle([(0, 0), (6, 0), (6, 4), (0, 4)]) - 4) < .03 and abs(bimaccess.narrowest([(0, 0), (10, 0), (10, 3), (4, 3), (4, 9), (0, 9)]) - 3) < .01)
h = bim.clean(bim.start_building("house", 40, 28, 1))
check("A house is told that the ADA does not cover it", bimaccess.check(h, bim.solve(h, geometry=False), bim.types_of(h))["house"] and "access" not in h and bim.clean({**h, "access": 1})["access"] is True)

print("The ground, pads, cut and fill")
import bimsite
close = lambda a, b, tol=.01: abs(a - b) <= tol

flat = bimsite.surface({"poly": [[0, 0], [100, 0], [100, 50], [0, 50]], "edge": [2, 2, 2, 2], "spots": [[50, 25, 2]]}, 0)
c, f, share = bimsite.earthwork([flat], [[10, 10], [30, 10], [30, 30], [10, 30]], [], 0)
check("A pad 2 ft under flat ground is all cut", close(c, 800, .5) and f == 0 and share == 1, (c, f, share))
c, f, share = bimsite.earthwork([flat], [[90, 10], [110, 10], [110, 30], [90, 30]], [], 3)
check("A pad half off the ground is measured only where there is ground", close(f, 200, .5) and c == 0 and close(share, .5, .01), (c, f, share))
slope = bimsite.surface({"poly": [[0, 0], [100, 0], [100, 50], [0, 50]], "edge": [0, 10, 10, 0]}, 0)
c, f, share = bimsite.earthwork([slope], [[0, 10], [20, 10], [20, 30], [0, 30]], [], 1)
check("On a slope the low half fills and the high half cuts", close(c, 100, .5) and close(f, 100, .5), (c, f))
check("A height is read anywhere on the ground", close(bimsite.height(slope, 35, 20), 3.5, .001) and bimsite.height(slope, 150, 20) is None)
lines = bimsite.contours(slope, 1)
check("Lines of equal height run where they should", sorted(lines) == [float(i) for i in range(1, 10)] and all(close(p[0], h * 10, .001) for h, segs in lines.items() for s in segs for p in s), sorted(lines))
hill = bimsite.surface({"poly": [[0, 0], [60, 0], [60, 60], [0, 60]], "edge": [0, 0, 0, 0], "spots": [[30, 30, 6], [10, 10, 1]]}, 100)
check("Spot heights shape the ground between the corners", close(bimsite.height(hill, 30, 30), 106, .001) and close(bimsite.height(hill, 10, 10), 101, .001) and 100 < bimsite.height(hill, 45, 30) < 106)
m = bim.start_building("office", 80, 60, 1)
m["els"] += [{"id": "g", "kind": "shape", "type": "Z-GROUND", "level": "L1", "poly": [[-40, -40], [140, -40], [140, 110], [-40, 110]], "edge": [0, -2, 3, 5], "spots": [[40, 30, 1], [100, 80, 4], [300, 0, 9]]},
             {"id": "p", "kind": "shape", "type": "Z-PAD", "level": "L1", "poly": [[0, 0], [80, 0], [80, 60], [0, 60]], "h": .5, "z": -1, "from": "nothing"},
             {"id": "v", "kind": "shape", "type": "Z-PAVE", "level": "L1", "poly": [[85, 0], [135, 0], [135, 60], [85, 60]], "h": .83, "z": 1}]
m = bim.clean(m)
s = bim.solve(m)
g, p, v = (s["els"][i] for i in "gpv")
E_ = {e["id"]: e for e in m["els"]}
check("The ground keeps its heights and drops a spot outside it", E_["g"]["form"] == "ground" and E_["g"]["edge"] == [0, -2, 3, 5] and len(E_["g"]["spots"]) == 2 and "h" not in E_["g"], E_["g"])
check("The ground has no price and no warning of its own", close(g["q"]["plan"], 27000, .1) and g["q"]["top"] > 27000 and g["plan"]["ground"] and g["plan"]["lines"] and not any("g" in (w.get("ids") or []) for w in s["warnings"]), g["q"])
check("Pads get their cut and fill from the ground", p["q"]["cut"] > 0 and v["q"]["fill"] > 0 and close(p["q"]["plan"], 4800, 80), (p["q"], v["q"]))
L = {(x["code"]): x for x in bim.lines(m, s) if x["code"] in ("EXC-BULK", "FILL-ONSITE", "PAVE-HMA")}
check("Cut and fill are priced by the cubic yard", close(sum(x["qty"] for x in bim.lines(m, s) if x["code"] == "EXC-BULK"), (p["q"]["cut"] + v["q"]["cut"]) / 27, .2) and close(L["PAVE-HMA"]["qty"], 3000, 1) and L["FILL-ONSITE"]["qty"] > 0, L)
check("More cut than fill is said", any("more cut than fill" in w["text"] for w in s["warnings"]), [w["text"] for w in s["warnings"]])
bare = bim.clean({**m, "els": [e for e in m["els"] if e["id"] != "g"]})
check("A pad with no ground under it says so and prices no earthwork", any("ground" in w["text"] for w in bim.solve(bare)["warnings"]) and not any(x["code"] == "EXC-BULK" and "pad" in x.get("how", "").lower() for x in bim.lines(bare, bim.solve(bare))), [w["text"] for w in bim.solve(bare)["warnings"]])
doc = pymupdf.open(stream=bimsheets.pdf(m, {"name": "Lot"}, "tabloid"))
text = [pg.get_text() for pg in doc]
check("The sheets start with a site plan, and the floor plan leaves the ground off", "Site plan" in text[0] and "cut" in text[0] and "Building pad" in text[0] and sum("Site plan" in t for t in text) == 1, text[0][:300])
back = bimifc.read(bimifc.write(m, s, bim.types_of(m), bim.marks(m), "2026-01-01T00:00:00").encode())
check("A model with ground still saves as IFC", back is not None)

print("Solid panels in a glass wall, sheets laid out by hand")
import bimpaper

gm = bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Roof", "elev": 12}], "cuts": [{"id": "c1", "name": "A", "a": [-5, 5], "b": [35, 5]}], "els": [
    {"id": "w1", "kind": "wall", "type": "W-CURTAIN", "level": "L1", "a": [0, 0], "b": [30, 0], "grid": {"w": .17, "v": 5, "h": 4}, "panels": [[0, 0], [1, 0], [2, 0], [9, 9], [2, 2], [1, 0], ["a", 1]]},
    {"id": "d1", "kind": "door", "type": "D-AL-3070", "host": "w1", "at": 12.5},
    {"id": "w2", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [0, 10], "b": [30, 10], "panels": [[0, 0]]}],
    "layouts": [{"id": "s1", "name": "Plan and section", "views": [{"kind": "plan", "ref": "L1", "x": 0, "y": 0, "scale": .1}, {"kind": "cut", "ref": "c1", "x": 3, "y": .5, "scale": 1 / 16}, {"kind": "plan", "ref": "gone"}, {"kind": "3d", "ref": "L1"}]}]})
ge = {e["id"]: e for e in gm["els"]}
gs = bim.solve(gm)
gq = gs["els"]["w1"]["q"]
check("Only a glass wall keeps solid panels, each once", ge["w1"]["panels"] == [[0, 0], [1, 0], [2, 0], [2, 2], [9, 9]] and "panels" not in ge["w2"], ge["w1"].get("panels"))
check("The wall says how it is divided", gs["els"]["w1"]["plan"]["bays"] == [6, 3] and "bays" not in gs["els"]["w2"]["plan"], gs["els"]["w1"]["plan"])
check("Solid panels are measured less the door in them, and one off the wall is skipped", close(gq["solid"], 66.59, .1) and close(gq["area"], 339, .01), gq)
gl = {x["code"]: x["qty"] for x in bim.lines(gm, gs)}
check("They add the panel price and leave the wall's own alone", close(gl["GLZ-SPANDREL"], gq["solid"], .01) and close(gl["CURTAIN-WALL"], 339, .01), gl)
check("A sheet keeps the views that exist, inside the sheet, at a scale BidLine prints", [(v["kind"], v["ref"], v["x"], v["scale"]) for v in gm["layouts"][0]["views"]] == [("plan", "L1", 0.0, 3 / 32), ("cut", "c1", 1.0, 1 / 16)], gm["layouts"])
gm["layouts"][0]["views"][1]["x"] = .5
gd = pymupdf.open(stream=bimsheets.pdf(gm, {"name": "Glass"}, "tabloid"))
gt = [pg.get_text() for pg in gd]
own = [t for t in gt if "Plan and section" in t]
check("The sheet prints once, with both views named and their scales", len(own) == 1 and "Level 1 plan" in own[0] and "Elevation A" in own[0] and '3/32" = 1' in own[0] and "as noted" in own[0], own[:1])
check("A model without such sheets prints as before", len(pymupdf.open(stream=bimsheets.pdf(bim.clean({**gm, "layouts": []}), {"name": "Glass"}, "tabloid"))) == len(gd) - 1)
bx = bimpaper.plan_box(gm, gs, gm["levels"][0])
check("A plan's box holds the level with room around it", bx[0] < -4 and bx[2] > 34 and bx[1] < -4 and bx[3] > 14, bx)

print("What a part of the building costs")
cm = bim.clean(bim.start_building("office", 60, 40, 1))
cp = {"info": {}}
whole = sum(r["total"] for r in bim.price(cp, bim.lines(cm, bim.solve(cm, geometry=False))))
cw = max((e for e in cm["els"] if e["kind"] == "wall"), key=lambda e: sum(x.get("host") == e["id"] for x in cm["els"]))
kids = [x for x in cm["els"] if x.get("host") == cw["id"]]
part = bim.part(cp, cm, [cw["id"]])
less = bim.clean({**cm, "els": [e for e in cm["els"] if e["id"] != cw["id"] and e.get("host") != cw["id"]]})
rest = sum(r["total"] for r in bim.price(cp, bim.lines(less, bim.solve(less, geometry=False))))
check("A wall is priced with its doors and windows", part["count"] == 1 + len(kids) and len(kids) > 0, (part["count"], len(kids)))
check("Its price is the building with it less the building without it", close(part["total"], whole - rest, .05) and close(part["all"], whole, .05) and 0 < part["total"] < whole, (part["total"], whole - rest))
check("The lines add up to the total, largest first", close(sum(r["total"] for r in part["rows"]), part["total"], .02) and [abs(r["total"]) for r in part["rows"]] == sorted((abs(r["total"]) for r in part["rows"]), reverse=True) and all(r["desc"] and r["unit"] for r in part["rows"]), part["rows"][:2])
every = bim.part(cp, cm, [e["id"] for e in cm["els"]])
check("Everything selected comes to the whole estimate", close(every["total"], whole, .05), (every["total"], whole))
try:
    bim.part(cp, cm, ["no such id"])
    said = ""
except bim.ModelError as x:
    said = str(x)
check("Nothing selected is said plainly", "Select something" in said, said)
check("Pricing a part leaves the model as it was", bim.clean(cm) == cm)

print("Alternates saved with the estimate")
roof_id = next(e["id"] for e in cm["els"] if e["kind"] == "roof")
am = bim.clean({**cm, "alts_print": "yes", "alts": [
    {"id": "a1", "name": "Leave out the long wall", "kind": "deduct", "ids": [cw["id"], "gone"]},
    {"id": "a2", "name": "", "kind": "add", "ids": [roof_id]},
    {"id": "a1", "name": "Twice", "ids": [roof_id]}, {"id": "a3", "name": "Nothing left", "ids": ["gone"]}, "junk"]})
check("Alternates keep objects that exist, once each, and print only when switched on", [(a["id"], a["name"], a["kind"], a["ids"]) for a in am["alts"]] == [("a1", "Leave out the long wall", "deduct", [cw["id"]]), ("a2", "Alternate", "add", [roof_id])] and "alts_print" not in am, am.get("alts"))
check("The switch is kept when it is on", bim.clean({**am, "alts_print": True}).get("alts_print") is True and "alts_print" not in bim.clean({**cm, "alts_print": True}))
ab = bim.base(am)
check("The base bid leaves out what an alternate adds", roof_id not in {e["id"] for e in ab["els"]} and cw["id"] in {e["id"] for e in ab["els"]} and bim.base(cm) is cm)
base_total = sum(r["total"] for r in bim.price(cp, bim.lines(ab, bim.solve(ab, geometry=False))))
roof_cost = bim.part(cp, cm, [roof_id])["total"]
check("So the base bid is lower by the roof", close(base_total, whole - roof_cost, 1) and roof_cost > 1000, (base_total, whole, roof_cost))
al = {a["id"]: a for a in bim.alternates(cp, am)}
check("An alternate that adds is priced above zero, against the base bid", close(al["a2"]["amount"], roof_cost, 1) and al["a2"]["count"] == 1 and al["a2"]["hours"] > 0, al["a2"])
wall_less = bim.part(cp, ab, [cw["id"]])["total"]
check("An alternate that leaves out is priced below zero, with its doors and windows", close(al["a1"]["amount"], -wall_less, 1) and al["a1"]["count"] == 1 + len(kids) and al["a1"]["hours"] < 0, (al["a1"], wall_less))
import billing
import engine
bp = {"id": "alt-job", "info": {"name": "Alt job"}, "takeoff": bim.takeoff_lines(bim.lines(ab, bim.solve(ab, geometry=False)))}
engine.compute(bp)
bp["bim_alts"] = {"print": False, "rows": [{"id": "a1", "desc": "Leave out the long wall", "amount": -1234.5}, {"id": "a2", "desc": "Roof", "amount": 0}]}
check("With the switch off the proposal has no model alternates", billing.estimate_basis(bp)["alternates"] == [], billing.estimate_basis(bp)["alternates"])
bp["bim_alts"]["print"] = True
check("With the switch on it lists those with an amount", billing.estimate_basis(bp)["alternates"] == [{"desc": "Leave out the long wall", "amount": -1234.5}], billing.estimate_basis(bp)["alternates"])
check("And the proposal prints it as a deduct", "Leave out the long wall" in billing.proposal_defaults(bp)["alternates"][0]["desc"] and "Deduct $1,234" in str(billing._proposal_html(bp)) and "Leave out the long wall" in str(billing._proposal_html(bp)), str(billing._proposal_html(bp))[-600:])

print("Schedules and details on sheets of your own")
pm = bim.clean({**gm, "details": [{"id": "k1", "box": [-2, -3, 10, 4], "level": "L1", "title": "Door in the glass wall"}, {"id": "k2", "box": [8, -1, 20, 13], "cut": "c1"}],
                "layouts": [{"id": "s2", "name": "Details and lists", "views": [
                    {"kind": "detail", "ref": "k1", "x": .02, "y": .02, "scale": 3}, {"kind": "detail", "ref": "k2", "x": .5, "y": .02}, {"kind": "detail", "ref": "gone", "x": 0, "y": 0},
                    {"kind": "table", "ref": "Walls", "x": .02, "y": .6, "size": .7}, {"kind": "table", "ref": "No such list", "x": .5, "y": .8}, {"kind": "table", "ref": "", "x": 0, "y": 0}]}]})
pv = pm["layouts"][0]["views"]
check("A sheet keeps details that exist and schedules by name", [(v["kind"], v["ref"]) for v in pv] == [("detail", "k1"), ("detail", "k2"), ("table", "Walls"), ("table", "No such list")] and "scale" not in pv[0] and pv[2]["size"] == .65 and pv[3]["size"] == 1, pv)
ptabs = bimsheets.schedule_tables(pm, bim.solve(pm), True)
check("The model has a wall schedule to put on it", any(t[0] == "Walls" for t in ptabs), [t[0] for t in ptabs])
pd = pymupdf.open(stream=bimsheets.pdf(pm, {"name": "Glass"}, "tabloid"))
pt = [pg.get_text() for pg in pd]
mine = [t for t in pt if "Details and lists" in t]
check("The sheet prints both details with their titles and lists, and the schedule", len(mine) == 1 and "Door in the glass wall" in mine[0] and "Part of Elevation A" in mine[0] and "Walls" in mine[0] and "Solid panels SF" in mine[0] and "No such list" not in mine[0], mine[:1])
check("BidLine's own detail and schedule sheets still print", sum("Enlarged details" in t for t in pt) == 1 and sum("Schedules" in t for t in pt) >= 1, [t[:40] for t in pt])
long = ("Many", ["Mark", "Type"], [[str(j), "A type"] for j in range(150)] + [["Total", "150"]])
X, W, H, n = bimpaper.table_size(long)
check("A long schedule is cut to what a sheet holds, and says so", n == bimpaper.ROWS and H < 900 and bimpaper.table_size(long, .65)[2] < H * .66, (n, H))
one = pymupdf.open()
bimpaper.table_draw(one.new_page(width=W + 300, height=H), long, 1, (0, 0, 0), (.5, .5, .5), (.4, .4, .4))
PARTS_TEXT = one[0].get_text()
check("The first part says which rows it holds and where the rest are", "part 1 of 3" in PARTS_TEXT and "Rows 1 to 60 of 150. Rows 61 to 150 and the total are in parts 2 to 3." in PARTS_TEXT and "Total" not in PARTS_TEXT.replace("the total", ""), PARTS_TEXT[-120:])
check("A long schedule goes on in parts, and the total closes the last one", bimpaper.table_parts(long) == [(0, 60, False), (60, 60, False), (120, 30, True)], bimpaper.table_parts(long))
X3, W3, H3, n3 = bimpaper.table_size(long, 1, 3)
last = pymupdf.open(); bimpaper.table_draw(last.new_page(width=W3 + 300, height=H3), long, 1, (0, 0, 0), (.5, .5, .5), (.4, .4, .4), 3)
check("The last part holds the rest and the total, in the same columns", n3 == 31 and X3 == X and W3 == W and H3 < H and "part 3 of 3" in last[0].get_text() and "Total" in last[0].get_text() and "\n120\n" in last[0].get_text() and "\n119\n" not in last[0].get_text() and "This is the last part." in last[0].get_text(), (n3, H3, last[0].get_text()[:200]))
full = ("Full", ["Mark", "n"], [[f"W{i}", i] for i in range(1, 61)] + [["Total", 60]])
check("A schedule that fills a part exactly puts its total on the next", bimpaper.table_parts(full) == [(0, 60, False), (60, 0, True)] and bimpaper.table_parts(("S", ["a"], [["x"], ["Total"]])) == [(0, 1, True)], bimpaper.table_parts(full))
lp = bimpaper.clean([{"id": "s1", "name": "Long", "views": [{"kind": "table", "ref": "Walls", "x": 0, "y": 0, "part": 2}, {"kind": "table", "ref": "Walls", "x": .5, "y": 0, "part": True}, {"kind": "table", "ref": "Walls", "x": .5, "y": .5, "part": 99}]}], set(), set())
check("A sheet keeps which part of a schedule it shows", [v.get("part") for v in lp[0]["views"]] == [2, None, None], lp)
pc = bimpaper.choices(pm, bim.solve(pm), {}, (), ptabs, [(pm["details"][0], 300, 200)])
check("The window is offered details and schedules with their size on paper", pc[0]["kind"] == "detail" and pc[0]["name"] == "Detail 1: Door in the glass wall" and pc[0]["pw"] == 300 and any(c["kind"] == "table" and c["ref"] == "Walls" and c["pw"] > 100 for c in pc), pc[:3])
print("Schedules of your own")
import bimlists
ym = bim.clean({**bim.start_building("office", 120, 80, 2), "lists": [
    {"id": "y1", "name": "Walls by type and level", "kind": "wall", "by": ["level", "type"], "cols": ["Length, ft", "Height, ft", "Net SF", "No such column"]},
    {"id": "y2", "name": "Doors", "kind": "door", "by": [], "level": "L2", "find": "wood"},
    {"id": "y3", "name": "walls", "kind": "wall", "by": ["type"], "level": "nowhere"},
    {"id": "y1", "name": "Twice", "kind": "wall"}, {"id": "y5", "name": "Bad kind", "kind": "spaceship"}, "junk"]})
check("A schedule of your own is kept with a title no other schedule has", [(x["id"], x["name"], x["by"]) for x in ym["lists"]] == [("y1", "Walls by type and level", ["type", "level"]), ("y2", "Doors (2)", []), ("y3", "walls (2)", ["type"])] and "level" not in ym["lists"][2] and ym["lists"][1]["level"] == "L2", ym.get("lists"))
ys = bim.solve(ym, geometry=False)
ysch = bim.schedules(ym, ys)
yt = {t["id"]: t for t in bimlists.tables(ym, ysch)}
wall_s = next(s for s in ysch if s["kind"] == "wall")
ci = wall_s["cols"].index("Net SF")
check("Counted by type and level it adds up to BidLine's own wall schedule", yt["y1"]["head"] == ["Type", "Level", "Count", "Length, ft", "Height, ft", "Net SF"] and yt["y1"]["total"][2] == len(wall_s["rows"]) and abs(yt["y1"]["total"][5] - wall_s["total"][ci]) < .01 and abs(sum(r["cells"][5] for r in yt["y1"]["rows"]) - wall_s["total"][ci]) < .05 and sum(r["cells"][2] for r in yt["y1"]["rows"]) == len(wall_s["rows"]), (yt["y1"]["head"], yt["y1"]["total"]))
brick = [r for r in yt["y1"]["rows"] if "Brick" in r["cells"][0]]
check("A height shows where a row's objects share it and is not added up", [r["cells"][1] for r in brick] == ["Level 1", "Level 2"] and all(r["cells"][4] == 13 and len(r["ids"]) == r["cells"][2] == 4 for r in brick) and yt["y1"]["total"][4] is None, [r["cells"] for r in brick])
door_s = next(s for s in ysch if s["kind"] == "door")
want = [r["id"] for r in door_s["rows"] if r["level"] == "Level 2" and "wood" in r["type"].lower()]
check("One level and some words keep only those objects, a row each", want and [r["ids"][0] for r in yt["y2"]["rows"]] == want and yt["y2"]["total"][:2] == ["Total", len(want)] and "Level 2 only" in yt["y2"]["note"], (len(want), yt["y2"]["total"], yt["y2"]["note"]))
yp = {t[0]: t for t in bimsheets.schedule_tables(ym, ys, True)}
check("They print first, each closed by its total, and can go on a sheet of your own", list(yp)[:3] == ["Walls by type and level", "Doors (2)", "walls (2)"] and yp["Walls by type and level"][2][-1][0] == "Total" and yp["Walls by type and level"][2][0][2] == "4" and "Walls by type and level" in [c["ref"] for c in bimpaper.choices(ym, ys, {}, (), list(yp.values())) if c["kind"] == "table"], list(yp)[:4])
import openpyxl
yb = openpyxl.load_workbook(io.BytesIO(bimsheets.xlsx(ym)))
check("The Excel file has them as its first sheets, with numbers as numbers", yb.sheetnames[:2] == ["Walls by type and level", "Doors (2)"] and isinstance(yb["Walls by type and level"].cell(2, 4).value, (int, float)), yb.sheetnames[:3])
check("A schedule of a kind the model has none of is empty, not an error", bimlists.tables({**ym, "lists": [{"id": "z", "name": "Stairs", "kind": "stair", "by": ["type"]}]}, [s for s in ysch if s["kind"] != "stair"])[0]["rows"] == [])

print("3D pictures on sheets of your own")
import base64
shot_ = pymupdf.open(); shot_.new_page(width=200, height=120).draw_rect((20, 20, 180, 100), fill=(.2, .4, .8))
jpg = shot_[0].get_pixmap().tobytes("jpeg")
km = bim.clean({**pm, "pictures": [{"id": "p1", "name": "From the south", "w": 200, "h": 120}, {"id": "p1", "name": "Twice", "w": 5, "h": 5}, {"id": "bad id!", "w": 50, "h": 50}, "junk"],
                "layouts": [{"id": "s9", "name": "With a picture", "views": [{"kind": "picture", "ref": "p1", "x": .05, "y": .05, "size": 1.4}, {"kind": "picture", "ref": "gone", "x": 0, "y": 0}]}]})
check("The model keeps a picture's name and size, and a sheet keeps where it goes", km["pictures"] == [{"id": "p1", "name": "From the south", "w": 200, "h": 120}] and km["layouts"][0]["views"] == [{"kind": "picture", "ref": "p1", "x": .05, "y": .05, "size": 1.5}], (km.get("pictures"), km["layouts"]))
kc = [x for x in bimpaper.choices(km, bim.solve(km), {}) if x["kind"] == "picture"]
check("The window is offered the picture with its size on paper", len(kc) == 1 and kc[0]["name"] == "From the south" and kc[0]["pw"] == 454 and abs(kc[0]["ph"] - (454 * .6 + 14)) < .1, kc)
kd = pymupdf.open(stream=bimsheets.pdf(km, {"name": "Pic"}, "tabloid", picture=lambda i: jpg if i == "p1" else None))
kp = next(pg for pg in kd if pg.get_text().startswith("With a picture"))
box = kp.get_image_rects(kp.get_images()[0][0])[0] if kp.get_images() else None
check("The sheet prints the picture at its size with its name under it", box is not None and abs(box.width - 454 * 1.5) < 1 and abs(box.height - 454 * 1.5 * .6) < 1 and "From the south" in kp.get_text(), box)
kd2 = pymupdf.open(stream=bimsheets.pdf(km, {"name": "Pic"}, "tabloid"))
kp2 = next(pg for pg in kd2 if pg.get_text().startswith("With a picture"))
check("A picture whose file is gone says so and the sheets still print", not kp2.get_images() and "file is missing" in kp2.get_text())
kpid = web.post("/api/projects", json={"name": "Pictures", "kind": "gc"}).get_json()
kpid = kpid.get("id") or kpid["project"]["id"]
url = "data:image/jpeg;base64," + base64.b64encode(jpg).decode()
ok_ = web.post(f"/api/projects/{kpid}/model/picture", json={"id": "p1", "jpeg": url})
check("A picture is kept beside the project and read back", ok_.status_code == 200 and web.get(f"/api/projects/{kpid}/model/picture/p1").data == jpg)
bad = [web.post(f"/api/projects/{kpid}/model/picture", json=j).status_code for j in ({"id": "p2", "jpeg": "data:image/jpeg;base64," + base64.b64encode(b"<html>").decode()}, {"id": "../p3", "jpeg": url}, {"id": "p4", "jpeg": "data:text/html;base64,AAAA"}, {"id": "p5", "jpeg": "data:image/jpeg;base64,!!!"})]
check("Anything that is not a JPEG, or has a bad name, is refused", bad == [400, 400, 400, 400] and web.get(f"/api/projects/{kpid}/model/picture/p2").status_code == 404, bad)
web.put(f"/api/projects/{kpid}/model", json={"model": km})
sp = web.get(f"/api/projects/{kpid}/model/sheets.pdf")
check("The project's PDF holds the kept picture", sp.status_code == 200 and any(pg.get_images() for pg in pymupdf.open(stream=sp.data) if pg.get_text().startswith("With a picture")), sp.status_code)


print("The terrain of an opened model becomes ground")


def site_body(name, tris):
    t = np.array(tris, float)
    p = t.reshape(-1, 3)
    return {"kind": "Site object", "name": name, "type": name, "level": 0, "c": "#888888", "a": 1, "src": "file", "q": {}, "lay": [], "mat": None, "box": [p.min(axis=0).tolist(), p.max(axis=0).tolist()], "tri": t}


def top_grid(x0, y0, x1, y1, nx, ny, fz):
    out = []
    for i in range(nx):
        for k in range(ny):
            a, b, c, d = ((x0 + (x1 - x0) * u / nx, y0 + (y1 - y0) * v / ny) for u, v in ((i, k), (i + 1, k), (i + 1, k + 1), (i, k + 1)))
            q = [(x, y, fz(x, y)) for x, y in (a, b, c, d)]
            out += [[q[0], q[1], q[2]], [q[0], q[2], q[3]]]
    return out


hillf = lambda x, y: x / 10 + (2 if 40 < x < 60 and 20 < y < 40 else 0)
so, sp = bimadopt.adopt(*opened([site_body("Toposolid:Lot", top_grid(0, 0, 100, 60, 20, 12, hillf)), site_body("Toposolid:Pad Fill", top_grid(20, 10, 50, 40, 1, 1, lambda x, y: 2.0)),
                                  site_body("Toposolid:Asphalt Paving", top_grid(60, 10, 90, 40, 2, 2, lambda x, y: 6 + (x - 60) / 30))]), bim.new_model()), None
sh = {e["type"]: e for e in so["model"]["els"] if e["kind"] == "shape"}
check("Terrain, pad and paving all come over", so["report"]["made"]["ground"] == 3 and so["report"]["grounds"] == 3 and set(sh) == {"Z-GROUND", "Z-PAD", "Z-PAVE"}, (so["report"]["made"], list(sh)))
gr = sh["Z-GROUND"]
gsurf = bimsite.surface(gr, 0)
off = [abs(bimsite.height(gsurf, x, y) - hillf(x, y)) for x in range(3, 100, 6) for y in range(3, 60, 6) if not (38 <= x <= 62 and 18 <= y <= 42)]
check("The ground follows the terrain's heights", len(gr["poly"]) == 4 and len(gr["spots"]) > 10 and max(off) < .3 and close(bimsite.height(gsurf, 50, 30), 7, .3), (len(gr["spots"]), max(off)))
check("A flat slab keeps its top, a sloping one is drawn at its average and said", close(sh["Z-PAD"]["z"] + sh["Z-PAD"]["h"], 2, .01) and close(sh["Z-PAVE"]["z"] + sh["Z-PAVE"]["h"], 6.5, .05) and so["report"]["sloped"] == 1, (sh["Z-PAD"], so["report"]["sloped"]))
ss = bim.solve(so["model"])
pq = ss["els"][sh["Z-PAD"]["id"]]["q"]
check("The pad is cut into the ground it came with", close(pq["plan"], 900, 1) and 1800 < pq["cut"] < 2300 and pq["fill"] == 0, pq)
only = bimadopt.adopt(*opened([site_body("Toposolid:Lot", top_grid(0, 0, 100, 60, 4, 4, lambda x, y: x / 10))]), bim.new_model(), parts=["other"])
check("With ground unticked the terrain stays a plain site object", only["report"]["made"].get("ground", 0) == 0 and not any(e.get("form") == "ground" for e in only["model"]["els"]))

# section 219: site pieces that follow the ground, lawn on the rest, retaining walls round a pad
P9 = lambda i, t, x0, y0, x1, y1, h, **k: {"id": i, "kind": "shape", "type": t, "level": "L1", "form": "pull", "poly": [[x0, y0], [x1, y0], [x1, y1], [x0, y1]], "h": h, **k}
lot = {"id": "g", "kind": "shape", "type": "Z-GROUND", "level": "L1", "form": "ground", "poly": [[0, 0], [100, 0], [100, 80], [0, 80]], "edge": [0, 0, 8, 8]}
slo = lambda *els: bim.clean({"name": "Lot", "levels": [{"id": "L1", "name": "Level 1", "elev": 0}], "grids": [], "types": [], "els": [lot, *els]})
sq9 = lambda m: bim.solve(m)["els"]
dr = sq9(slo(P9("v", "Z-PAVE", 10, 0, 22, 40, .8, z=0, lies=True)))["v"]
check("A drive that lies on the ground is dug out by its thickness only, and climbs with it", close(dr["q"]["cut"], 480 * .8, .5) and dr["q"]["fill"] == 0 and close(dr["z"][1], 4, .01) and close(dr["z"][0], -.8, .01), (dr["q"], dr["z"]))
fl9 = sq9(slo(P9("v", "Z-PAVE", 10, 0, 22, 40, .8, z=0)))["v"]["q"]
check("Laid flat it is cut and filled as before", close(fl9["cut"], 480 * 2, 30) and fl9["fill"] == 0, fl9)
house9 = {"id": "f", "kind": "floor", "type": next(t["id"] for t in bim.library()["types"] if t["kind"] == "floor"), "level": "L1", "poly": [[40, 20], [70, 20], [70, 40], [40, 40]]}
ms9 = slo(P9("v", "Z-PAVE", 10, 0, 22, 40, .8, lies=True), P9("p", "Z-PAD", 34, 14, 76, 46, 1 / 3, z=-2 / 3), house9, P9("l", "Z-LAWN", 0, 0, 100, 80, 1 / 3, lies=True, over="g"))
ls9 = sq9(ms9)["l"]
check("Lawn on the rest of the lot leaves out the building and the drive, exactly", close(ls9["q"]["plan"], 8000 - 480 - 600, .5), ls9["q"])
check("and it is not dug again where the pad already is", close(ls9["q"]["cut"], (8000 - 480 - 42 * 32) / 3, 1), ls9["q"])
check("Lying on the ground is kept when a model is saved, and only by site pieces", next(e for e in ms9["els"] if e["id"] == "l")["over"] == "g" and next(e for e in ms9["els"] if e["id"] == "v")["lies"] and "lies" not in slo(P9("c", "Z-CONC", 0, 0, 5, 5, 1, lies=True))["els"][1])
T9, S9 = bim.types_of(ms9), bim.solve(ms9)
rw, rp = bimsite.retain(ms9["els"], S9, T9, {l["id"]: l for l in ms9["levels"]}, "p", "W-RET-SRW")
check("Retaining walls stand on the uphill side of a pad and step with the ground", rp["bank"] > 40 and rp["below"] == 0 and close(rp["high"], 4.6 + 1 / 3, .05) and all(w["holds"] == "p" and max(w["a"][1], w["b"][1]) > 20 for w in rw) and len({w["height"] for w in rw}) > 1, rp)
held9 = [(w, max(bimsite.height(bimsite.surface(lot, 0), *q) or 0 for q in (w["a"], w["b"]))) for w in rw]
check("Each piece reaches the ground behind it and is buried 8 in or more", all(w["base"] + w["height"] >= h - .1 and w["base"] <= -1 / 3 - 2 / 3 + .01 for w, h in held9), held9[:3])
check("They are built in whole courses of 8 in", all(close(w["height"] / (2 / 3), round(w["height"] / (2 / 3)), .01) for w in rw))
low9 = slo(P9("p", "Z-PAD", 34, 14, 76, 46, 1 / 3, z=7))
rw2, rp2 = bimsite.retain(low9["els"], bim.solve(low9), T9, {l["id"]: l for l in low9["levels"]}, "p", "W-RET-CMU")
check("A pad above the ground gets walls that hold it up", rp2["below"] > 100 and rp2["bank"] == 0 and all(close(w["base"] + w["height"], 7 + 1 / 3, .68) for w in rw2), rp2)
way9 = slo(P9("p", "Z-PAD", 34, 14, 76, 46, 1 / 3, z=-2 / 3), P9("k", "Z-WALK", 50, 40, 56, 80, .6, lies=True))
_, rp3 = bimsite.retain(way9["els"], bim.solve(way9), T9, {l["id"]: l for l in way9["levels"]}, "p", "W-RET-SRW")
check("The wall stays open where a walk comes in", rp3["way"] > 4, rp3)
wall9 = bim.clean({**ms9, "els": ms9["els"] + [{**w, "id": f"h{i}"} for i, w in enumerate(rw)]})
so9 = bim.solve(wall9)
check("Retaining walls close no room or outline and are priced by their face", so9["shells"] == S9["shells"] and so9["rooms"] == S9["rooms"] and any(r["code"] == "SRW-WALL" and close(r["qty"], rp["face"], .6) for r in bim.lines(wall9, so9)), rp)
check("They go on the site plan, not on the floor plans", {f"h{i}" for i in range(len(rw))} <= bimsite.on_site(so9, bim.types_of(wall9)))
check("The site sheet lists them", "etaining wall" in "".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(wall9, {}, "tabloid"), filetype="pdf")))
check("Asphalt paving prices one stone base", [c[0] for c in T9["Z-PAVE"]["cost"]].count("PAVE-BASE") == 0 and T9["Z-WALK"]["cost"][-1][0] == "CONC-WALK")
rt9 = {n: bimsite.clear_spot([[0, 0], [100, 0], [100, 80], [0, 80]], [[[30, 10], [80, 10], [80, 50], [30, 50]]]) for n in "a"}["a"]
check("A number never sits on another piece", not (30 <= rt9[0] <= 80 and 10 <= rt9[1] <= 50), rt9)

# section 227: what stands on a lot, sloping slabs of opened files
import bimlot
lot27 = lambda *els: bim.clean({"name": "Lot", "levels": [{"id": "L1", "name": "Level 1", "elev": 0}], "grids": [], "types": [], "els": [{**lot, "poly": [[0, 0], [200, 0], [200, 160], [0, 160]], "edge": [0, 0, 8, 8]}, *els]})
I7 = lambda i, t, x, y, **k: {"id": i, "kind": "item", "type": t, "level": "L1", "p": [x, y], **k}
yard7 = lot27(P9("v", "Z-PAVE", 20, 20, 120, 82, .8, lies=True, curb="concrete"), P9("d", "Z-PAVE", 60, 0, 84, 20, .8, lies=True), I7("s", "I-STALL-STOP", 70, 73, row=10), I7("a", "I-STALL-ACC", 40, 29, rot=180), I7("t", "I-TREE", 150, 80), {"id": "n", "kind": "railing", "type": "H-FENCE-CL", "level": "L1", "path": [[5, 5], [5, 155], [195, 155]]})
s7 = bim.solve(yard7)["els"]
check("Curb runs round the paving and stays open where the drive comes in", close(s7["v"]["q"]["curb"], 324 - 24, .1), s7["v"]["q"])
check("A tree stands on the ground, not on the floor's level", close(s7["t"]["z"][0], 4, .01), s7["t"]["z"])
check("A fence follows the ground and is priced by its length along it", close(s7["n"]["z"][0], .25, .02) and close(s7["n"]["z"][1], 7.75 + 6, .02) and close(s7["n"]["q"]["length"], 190 + math.hypot(150, 7.5), .05), (s7["n"]["z"], s7["n"]["q"]["length"]))
l7 = {}
for r in bim.lines(yard7, {"els": s7, "rooms": {}, "spaces": [], "shells": [], "warnings": [], "mep": {}}):
    l7[r["code"]] = l7.get(r["code"], 0) + r["qty"]
check("A row of ten stalls is ten stalls and ten wheel stops", l7["STRIPE-STALL"] == 11 and l7["WHEEL-STOP"] == 10 and l7["CONC-CURB"] == 300 and l7["TREE-PLANT"] == 1 and close(l7["FENCE-CL"], 340.2, .2), l7)
check("What stands on the lot goes on the site plan", {"s", "a", "t", "n"} <= bimsite.on_site(bim.solve(yard7), bim.types_of(yard7)))
tx7 = "".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(yard7, {}, "tabloid"), filetype="pdf"))
check("and is counted there", "Standing on the lot" in tx7 and "10  Parking stalls" in tx7, tx7[:300])
check("A fence has crosses every 20 ft or so on a site plan", len(bimlot.ticks([[0, 0], [4, 0], [8, 0], [100, 0]], 2)) == 10 and not bimlot.ticks([[0, 0], [3, 0]], 2))
few7 = bimaccess.check(lot27(I7("s", "I-STALL", 70, 73, row=30), I7("a", "I-STALL-ACC", 150, 29)), bim.solve(lot27(I7("s", "I-STALL", 70, 73, row=30), I7("a", "I-STALL-ACC", 150, 29))), bim.types_of(yard7))
check("Too few accessible stalls are said", [r["rule"] for r in few7["rows"]] == ["208.2"] and "at least 2" in few7["rows"][0]["text"] and few7["looked"]["stalls"] == 31, few7)
check("Every price on the lot is one BidLine has", all(c[0] in bim.engine_codes() if hasattr(bim, "engine_codes") else True for t in bimlot.TYPES for c in t["cost"]) and all(r["unit"] for r in bim.lines(yard7, bim.solve(yard7))))
own7 = bim.clean_type({**next(t for t in bim.library()["types"] if t["id"] == "I-STALL-STOP"), "id": "my-stall", "w": 8.5})
check("A stall type of your own keeps its drawing", own7["draw"] == "stall" and own7["site"] and own7["stop"] and own7["w"] == 8.5)
rw7, rp7 = bimsite.retain(ms9["els"], S9, T9, {l["id"]: l for l in ms9["levels"]}, "p", "W-RET-SRW", rail="H-PICKET")
rail7 = [x for x in rw7 if x["kind"] == "railing"]
check("A railing goes on the walls that hold more than 30 in, on their tops", len(rail7) == 1 and rp7["railing"] > 30 and len(rail7[0]["path"]) == len(rail7[0]["rise"]) and max(rail7[0]["rise"]) == max(round(w["base"] + w["height"], 3) for w in rw7 if w["kind"] == "wall"), rp7)
hill7 = bimadopt.adopt(*opened([site_body("Toposolid:Lot", top_grid(0, 0, 100, 60, 20, 12, lambda x, y: x / 10)), site_body("Toposolid:Asphalt Paving", top_grid(30, 10, 90, 40, 6, 2, lambda x, y: x / 10 + .2))]), bim.new_model())
check("Paving of an opened file that slopes with the terrain lies on it", hill7["report"]["lies"] == 1 and hill7["report"]["sloped"] == 0 and next(e for e in hill7["model"]["els"] if e.get("type") == "Z-PAVE")["lies"], hill7["report"]["sloped"])

# section 234: rooms that repeat
import bimunits
apt = {"name": "Flats", "levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 10}], "grids": [], "types": [], "units": [{"id": "u1", "name": "Type A", "copies": [{"id": "c1", "no": "101"}, {"id": "c2", "no": "102"}, {"id": "c9", "no": "109"}]}], "els": []}
wl = lambda i, t, a, b, **k: {"id": i, "kind": "wall", "type": t, "level": "L1", "a": a, "b": b, **k}
apt["els"] += [wl("s", "W-WOOD6-FC", [0, 0], [48, 0]), wl("e", "W-WOOD6-FC", [48, 0], [48, 26]), wl("n", "W-WOOD6-FC", [48, 26], [0, 26]), wl("w", "W-WOOD6-FC", [0, 26], [0, 0]), wl("c", "W-A-CORR", [0, 20], [48, 20]), wl("p", "W-A-PARTY2", [24, 0], [24, 20])]
for u, x, s in (("c1", 0, 1), ("c2", 48, -1)):       # the second is the first one mirrored
    apt["els"] += [wl(u + "a", "W-WOOD4", [x + s * 12, 0], [x + s * 12, 20], u=u, uk="p1"), {"id": u + "l", "kind": "room", "level": "L1", "name": "Living", "p": [x + s * 18, 10], "u": u, "uk": "p2"}, {"id": u + "b", "kind": "room", "level": "L1", "name": "Bedroom", "p": [x + s * 6, 10], "u": u, "uk": "p3"},
                   {"id": u + "d", "kind": "door", "type": "D-WD-3070", "host": "c", "at": x + s * 18, "flip": 0, "u": u, "uk": "p4"}, {"id": u + "i", "kind": "door", "type": "D-WD-2868", "host": u + "a", "at": 10, "flip": 0, "u": u, "uk": "p5"}]
apt["els"].append({"id": "hall", "kind": "room", "level": "L1", "name": "Corridor", "p": [24, 23]})
ap = bim.clean(apt)
check("A unit's copy without rooms is dropped, the others stay", [c["id"] for c in ap["units"][0]["copies"]] == ["c1", "c2"], ap["units"])
check("Objects keep the unit they belong to through a save", sum(e.get("u") == "c1" for e in ap["els"]) == 5 and bim.clean(ap) == ap)
gone = bim.clean({**apt, "els": [e for e in apt["els"] if e["id"] not in ("c2l", "c2b")]})
check("What is left of a unit without rooms stands on its own", [c["id"] for c in gone["units"][0]["copies"]] == ["c1"] and not any(e.get("u") == "c2" or "uk" in e and "u" not in e for e in gone["els"]))
check("Without units the model has no list of them", "units" not in bim.clean({**apt, "units": []}) and not any("u" in e for e in bim.clean({**apt, "units": "x"})["els"]))
sap = bim.solve(ap)
sch = bim.schedules(ap, sap)[0]
check("The unit list has a row for each, with rooms, doors and net area", sch["title"] == "Units" and [r["mark"] for r in sch["rows"]] == ["101", "102"] and sch["rows"][0]["vals"][:2] == [2, 2] and close(sch["rows"][0]["vals"][2], sch["rows"][1]["vals"][2], .5) and close(sch["total"][2], sum(r["vals"][2] for r in sch["rows"]), .02), sch)
mk = bim.marks(ap)
check("The same room has the same last figure in each", mk["c1l"] == "101-1" and mk["c2l"] == "102-1" and mk["c1b"] == "101-2", mk)
check("A corridor does not take the number of an apartment", mk["hall"] == "103", mk["hall"])
tg = bimunits.tags(ap, sap)
check("A unit's number stands in the corridor beside its door", [t["no"] for t in tg] == ["101", "102"] and all(20.2 < t["p"][1] < 25.8 for t in tg), tg)
check("and prints on the plan", "102" in pymupdf.open(stream=bimsheets.pdf(ap, {}, "tabloid"), filetype="pdf")[0].get_text().split())
T34 = bim.types_of(ap)
two34 = bim.clean({**ap, "els": ap["els"] + [{"id": "up", "kind": "room", "level": "L2", "name": "Bedroom", "p": [4, 4]}, {"id": "fl", "kind": "floor", "type": "F-A-WOOD", "level": "L2", "poly": [[0, 0], [48, 0], [48, 26], [0, 26]]}]})
ms34 = [x[0] for x in bim.missing(two34, [])]
check("The estimate says when a level has no floor, no stair goes up or apartments lack alarms and sprinklers", {"Floor or slab on Level 1", "Stairs between the floors", "Smoke alarms", "Fire sprinklers"} <= set(ms34), ms34)
check("Walls and a floor between apartments are priced", all(c[0] in {a["code"] for a in json.load(open(os.path.join(os.path.dirname(bim.__file__), "data", "assemblies.json")))} for t in ("W-A-PARTY", "W-A-PARTY2", "W-A-CORR", "W-A-PARTY-M", "F-A-WOOD") for c in T34[t]["cost"]) and T34["W-A-PARTY2"]["thick"] == 10.5)

# section 238: the rest of an apartment building, floor over floor
sq = lambda w, d: [[0, 0], [w, 0], [w, d], [0, d]]
well = [[7, 10], [20, 10], [20, 14], [7, 14]]
def tower(n, walls=False, more=()):
    L = [{"id": f"L{i + 1}", "name": f"Level {i + 1}", "elev": 12 * i} for i in range(n + 1)]
    els = [{"id": "s1", "kind": "floor", "type": "F-SOG6", "level": "L1", "poly": sq(60, 40)}, {"id": "st1", "kind": "stair", "type": "S-STEEL", "level": "L1", "p": [1.67, 12], "dir": 0, "w": 4},
           {"id": "lift", "kind": "item", "type": "I-ELEV", "level": "L1", "p": [40, 20]}]
    els += [{"id": f"f{i}", "kind": "floor", "type": "F-DECK", "level": f"L{i}", "poly": sq(60, 40), "holes": [well]} for i in range(2, n + 1)]
    els += [{"id": f"w{i}", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate([([36, 16.6], [44, 16.6]), ([44, 16.6], [44, 23.4]), ([44, 23.4], [36, 23.4])]) if walls]
    return bim.clean({**bim.new_model("tower"), "levels": L, "els": els + list(more)})
T38 = bim.types_of(tower(2))
q3, q2 = (bim.solve(tower(n))["els"]["lift"]["q"]["stops"] for n in (3, 2))
lines38 = [{x["code"]: x["qty"] for x in bim.lines(tower(n), bim.solve(tower(n)))} for n in (2, 4)]
check("An elevator stops at every floor over it", (q3, q2) == (3, 2), (q3, q2))
check("and the stops past the two in its price are added", "ELEV-STOP" not in lines38[0] and lines38[1]["ELEV-STOP"] == 2 and lines38[1]["ELEV-HYD"] == 1, lines38[1].get("ELEV-STOP"))
one38 = bim.solve(tower(3))["els"]["st1"]["plan"]["rim"]
two38 = bim.solve(tower(3, more=[{"id": "st2", "kind": "stair", "type": "S-STEEL", "level": "L2", "p": [1.67, 12], "dir": 0, "w": 4}]))["els"]["st1"]["plan"]["rim"]
lens = lambda R: sum(math.dist(a, b) for r in R for a, b in zip(r, r[1:]))
check("Under a stair that climbs on, the opening keeps its railing where a person could step under the flight", len(one38) == 1 and len(two38) == 2 and 8 < lens(two38) < lens(one38), (one38, two38))
lowp = bimstair.foot({"p": [0, 0], "dir": 0, "w": 4}, T38["S-STEEL"], 12)
check("and none beside its foot, where the steps are in the way", len(lowp) == 1 and 5 < max(p[0] for p in lowp[0]) < 7.5, lowp)
check("The estimate says when an elevator has no walls round it", "Walls round the elevator shaft" in [x[0] for x in bim.missing(tower(2), [])] and "Walls round the elevator shaft" not in [x[0] for x in bim.missing(tower(2, True), [])])
dl = [{"id": "dl", "kind": "door", "type": "D-LIFT", "host": "w0", "at": 4}, {"id": "do", "kind": "door", "type": "D-OPEN-3070", "host": "w1", "at": 3.4}]
am = tower(2, True, dl)
check("An elevator door and an opening without a door are as wide as they are drawn", not any("dl" in r["ids"] or "do" in r["ids"] for r in bimaccess.check(am, bim.solve(am), T38)["rows"]))

# section 239: a clinic
import drawsheets
def ward(walls=(), more=(), z=None):
    els = [{"id": f"o{i}", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate([([0, 0], [100, 0]), ([100, 0], [100, 50]), ([100, 50], [0, 50]), ([0, 50], [0, 0])])]
    els += [{"id": f"p{i}", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate(walls)]
    return bim.clean({**bim.new_model("ward"), "levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Roof", "elev": 12}], "els": els + [{"id": "rf", "kind": "roof", "type": "R-TPO", "level": "L2", "shape": "flat", "poly": [[0, 0], [100, 0], [100, 50], [0, 50]]}] + list(more)})
def posts39(m):
    r = bimjoist.lay(m, bim.solve(m, geometry=False), bim.types_of(m), "rf", span=40, reach=30)
    return sorted(e["p"] for e in r["add"] if e["kind"] == "column"), r
free39, _ = posts39(ward())
in39, r39 = posts39(ward([([30, 18], [30, 30]), ([70, 0], [70, 50]), ([0, 30], [70, 30])]))
check("Roof columns stand in the middle of a bay when nothing is below", len(free39) == 2 and all(abs(p[1] - 25) < .5 for p in free39), free39)
check("and in the partitions below where one is near", len(in39) == 2 and all(abs(p[1] - 30) < .1 or abs(p[0] - 70) < .1 for p in in39), in39)
dr39, _ = posts39(ward([([30, 18], [30, 30]), ([70, 0], [70, 50]), ([0, 30], [70, 30])], [{"id": "dd", "kind": "door", "type": "D-HM-3070", "host": "p1", "at": 25}]))
check("but never in a doorway", all(math.dist(p, (70, 25)) > 1.9 for p in dr39), dr39)
sc39 = {"els": {"b": {"z": [10.2, 11.7], "kind": "beam"}, "j": {"z": [10.2, 11.7], "kind": "beam"}}}
mb39 = {"levels": [{"id": "L1", "elev": 0}], "els": [{"id": "b", "kind": "beam", "type": "B", "a": [30, 0], "b": [30, 50]}, {"id": "j", "kind": "beam", "type": "J", "a": [40, 0], "b": [40, 50]}]}
run39 = [((0, 20), (60, 20), [0], "main", {"type": "D", "w": 2, "d": 14 / 12})]
check("A duct sees the beam in its way and not the open-web joist", bimlayout._beams(mb39, sc39, {"B": {}, "J": {"web": True}}, "L1", run39, 10.0) == (1, 10.2) and bimlayout._beams(mb39, sc39, {"B": {}, "J": {"web": True}}, "L1", run39, 9.5) is None)
check("Marks sort by their number", sorted(["D10", "D2", "D1"], key=drawsheets.in_order) == ["D1", "D2", "D10"])
class Set39: pass
b39 = Set39(); w39 = lambda sill=None, **k: {"kind": "window", "type": "N", **({"sill": sill} if sill else {}), **k}
b39.E = {"a": w39(), "b": w39(), "c": w39(5), "d": w39(), "e": w39(mark="A")}; b39.marks = {"a": "N1", "b": "N2", "c": "N3", "d": "N4", "e": "A"}; b39.T = {"N": {"sill": 3}}
b39.R = {i: {"kind": "window", "type": "N", "q": {"width": 5, "height": 5}} for i in b39.E}
check("Equal windows are one line of the schedule, and a mark of your own keeps its line", [k[0] for k, _ in drawsheets.window_kinds(b39)] == ["A", "N1, N2, N4", "N3"], [k[0] for k, _ in drawsheets.window_kinds(b39)])
one39 = bim.clean({**bim.new_model("one"), "units": [{"id": "u1", "name": "Exam", "copies": [{"id": "c1", "no": "101"}, {"id": "c2", "no": "102"}]}], "els": [{"id": "r1", "kind": "room", "level": "L1", "p": [5, 5], "u": "c1", "uk": "p1"}, {"id": "r2", "kind": "room", "level": "L1", "p": [15, 5], "u": "c2", "uk": "p1"}]})
check("A unit of one room gives the room its number", bim.marks(one39)["r1"] == "101" and bim.marks(one39)["r2"] == "102", bim.marks(one39))

# section 244: retaining walls from a plan's heights, and the work behind them
import bimretain
def job(els, **more):
    return bim.clean({**bim.new_model("walls"), "levels": [{"id": "L1", "name": "Level 1", "elev": 0}], "els": els, **more})
def rw44(i, a, b, typ="W-RET-SRW", **k):
    return {"id": i, "kind": "wall", "type": typ, "level": "L1", "a": a, "b": b, "base": -.667, "height": 4.667, **k}
two44 = job([rw44("a", [0, 0], [60, 0]), rw44("b", [100, 30], [60, 0]), rw44("c", [0, 50], [30, 50]), rw44("d", [30, 50], [30, 80], "W-RET-CMU")])
T44, s44 = bim.types_of(two44), bim.solve(two44)
ch44 = bimretain.chains(two44["els"], T44, s44["els"])
check("Walls whose ends meet are one line, whichever way they were drawn, and another type is another line", sorted(sorted(c["ids"]) for c in ch44) == [["a", "b"], ["c"], ["d"]], ch44)
line44 = next(c for c in ch44 if "a" in c["ids"])
R44 = [[0, 416, 412], [40, 420, 412], [40, 418, 412], [110, 418, 412]]
def built44(m, line, rows, **k):
    a = {"typ": "W-RET-SRW", "zero": 412, "bury": .667, "rail": "", "work": None, "slope": 1, "drain": False, "design": False, **k}
    els, drop, rep = bimretain.build(line, m["els"], T44, a["typ"], rows, line["path"], a["zero"], a["bury"], a["rail"], a["work"], a["slope"], a["drain"], a["design"], bim.ModelError)
    for n, x in enumerate(els):
        x["id"] = f"n{n}"
    return bim.clean({**m, "els": [e for e in m["els"] if e["id"] not in drop] + els}), els, rep
m44, e44, r44 = built44(two44, line44, R44, work="cut", drain=True, design=True, rail="H-PICKET")
w44 = [e for e in e44 if e["kind"] == "wall"]
check("The line is built in level pieces of 8 ft at most where it slopes, and in one where it is level", len(w44) == 7 and abs(r44["length"] - 110) < .1 and [round(e["base"] + e["height"], 2) for e in w44] == [4.8, 5.6, 6.4, 7.2, 8.0, 6.0, 6.0], [round(e["base"] + e["height"], 2) for e in w44])
check("in whole courses, in the ground by a tenth of what it holds and a course at least", all(abs(e["height"] / (2 / 3) - round(e["height"] / (2 / 3))) < .01 and -e["base"] >= max(.666, (e["base"] + e["height"]) / 10 - .071) for e in w44))
check("with a railing where it holds more than 30 in", abs(r44["railing"] - 110) < .1 and any(e["kind"] == "railing" for e in e44), r44)
S44 = bim.solve(m44); L44 = bim.lines(m44, S44); q44 = {l["code"]: l["qty"] for l in L44}
hand = sum((1 + max(4, .7 * h)) * (h + .5) * n + (h + .5) ** 2 / 2 * n for e in w44 for h, n in [(e["height"], math.dist(e["a"], e["b"]))]) / 27
check("Digging is the width behind the wall and the bank cut back", abs(q44["WALL-EXC"] - hand) < .2, (q44["WALL-EXC"], hand))
check("Backfill leaves out the wall and the fill its price holds", 0 < q44["WALL-BACKFILL"] < q44["WALL-EXC"] - r44["face"] / 27, q44)
check("The drain runs along it with an outlet every 50 ft, and one design", abs(q44["UNDERDRAIN-6"] - 110) < .1 and q44["SRW-OUTLET"] == 3 and q44["WALL-DESIGN"] == 1, q44)
again = bimretain.start(next(c for c in bimretain.chains(m44["els"], T44, S44["els"]) if "n0" in c["ids"]), m44["els"], S44["els"])
check("The heights typed for a wall come back when it is opened again", again["rows"] == R44 and again["zero"] == 412 and again["work"] == "cut" and again["rail"] == "H-PICKET", again)
moved = job([{**e, "a": [e["a"][0], e["a"][1] + 5], "b": [e["b"][0], e["b"][1] + 5]} for e in m44["els"] if e["id"] in {x["id"] for x in w44}])
Sm = bim.solve(moved); st44 = bimretain.start(bimretain.chains(moved["els"], T44, Sm["els"])[0], moved["els"], Sm["els"])
check("A line that was moved starts from the walls as they stand", st44["zero"] is None and abs(st44["rows"][0][1] - 4.8) < .01 and abs(st44["rows"][-1][0] - 110) < .1, st44)
check("Building it twice does not double it", built44(m44, next(c for c in bimretain.chains(m44["els"], T44, S44["els"]) if "n0" in c["ids"]), R44, rail="H-PICKET")[2]["length"] == r44["length"] and len(built44(m44, next(c for c in bimretain.chains(m44["els"], T44, S44["els"]) if "n0" in c["ids"]), R44, rail="H-PICKET")[0]["els"]) == len(m44["els"]))
for bad, why in (([[0, 412, 413]], "not above the ground"), ([[0, 416, 412], [300, 416, 412]], "ft long")):
    try:
        built44(two44, line44, bad); said = ""
    except bim.ModelError as x:
        said = str(x)
    check(f"Heights that cannot be are refused ({why})", why in said, said)
ring = job([rw44(f"r{i}", p, q) for i, (p, q) in enumerate(zip([[0, 0], [20, 0], [20, 20], [0, 20]], [[20, 0], [20, 20], [0, 20], [0, 0]]))])
check("A closed line is one line", [len(c["ids"]) for c in bimretain.chains(ring["els"], T44)] == [4])
rd44 = bimretain.reading(m44, S44, T44, "now")
check("The wall window gets one wall for each line, with its length, heights and system", [w["id"] for w in rd44["walls"]] == ["RW-1", "RW-2", "RW-3"] and {(w["type"], w["cond"], w["length"]) for w in rd44["walls"]} >= {("SRW / Geogrid (MSE)", "Cut", 110.0)} and all(w["rail"] == "No" for w in rd44["walls"]) and any("no prices" in q["question"] for q in rd44["questions"]), rd44["walls"])
check("Walls read from the plans come before those drawn", bimretain.handed({"walls": {"walls": [1]}, "bim": {"walls": rd44}}) == {"walls": [1]} and bimretain.handed({"walls": None, "bim": {"walls": rd44}})["walls"] == rd44["walls"] and bimretain.handed({"bim": {}}) is None)
ms44 = [a for a, _ in bim.missing(two44, L44)]
check("A job of walls alone is not asked for a roof or lights, but for what goes with walls", not any(re.search("Roof|Lights|Rooms|slab", a) for a in ms44) and any("Digging" in a for a in ms44), ms44)
only44 = job([e for e in m44["els"] if e["id"].startswith("n")])
check("and for nothing once it has them", bim.missing(only44, L44) == [], bim.missing(only44, L44))
import pymupdf as pm44
b44 = bimsheets.pdf(m44, {"name": "Walls"}); d44 = pm44.open(stream=b44 if isinstance(b44, bytes) else b44.getvalue(), filetype="pdf")
t44 = next((p.get_text() for p in d44 if "unrolled" in p.get_text()), "")
check("The sheets show each wall unrolled in the plan's own heights", "420.00" in t44 and "RW-1" in t44 and "0+40.0" in t44, t44[:300])
hill44 = bimretain.start({"ids": ["n0"], "path": [(0, 0), (40, 0)], "type": "W-RET-SRW", "level": "L1"}, [rw44("n0", [0, 0], [40, 0], hold={"low": .667})], {"n0": {"z": [-.667, 4]}}, lambda x, y: 4 + y / 10)
free44 = bimretain.start({"ids": ["n0"], "path": [(0, 0), (40, 0)], "type": "W-RET-SRW", "level": "L1"}, [rw44("n0", [0, 0], [40, 0])], {"n0": {"z": [-.667, 4]}}, lambda x, y: 1 + y / 10)
check("A wall BidLine put in front of a bank keeps the ground at its foot, a hand-drawn one takes the lower side of the ground", [r[2] for r in hill44["rows"]] == [0, 0] and [r[2] for r in free44["rows"]] == [.8, .8], (hill44["rows"], free44["rows"]))
sh44 = bim.schedules(m44, S44)[0]
check("A schedule has one row for each line of wall, with its digging and drain", sh44["title"] == "Retaining walls" and [r["mark"] for r in sh44["rows"]] == ["RW-1", "RW-2", "RW-3"] and any(abs((r["vals"][4] or 0) - q44["WALL-EXC"]) < .2 and r["vals"][6] == 110 for r in sh44["rows"]) and not any(s["title"] == "Retaining walls" for s in bim.schedules(ward(), bim.solve(ward()))), sh44["rows"])
own44 = bim.clean({**m44, "lists": [{"id": "ls1", "name": "My walls", "kind": "retain", "by": ["type"]}, {"id": "ls2", "name": "My units", "kind": "unit", "by": []}]})
check("A schedule of your own can start from the retaining walls and from the units", [x["kind"] for x in own44["lists"]] == ["retain", "unit"] and bimlists.tables(own44, bim.schedules(own44, S44))[0]["rows"], own44.get("lists"))

# section 249: an addition to a house that stands
check("What is left of an outline", [[tuple(round(c, 2) for c in p) for p in r] for r in map(bimgeom.ccw, bimgeom.minus([[0, 0], [30, 0], [30, 10], [0, 10]], [[[0, 0], [20, 0], [20, 10], [0, 10]]]))] and abs(sum(bimgeom.area(r) for r in bimgeom.minus([[0, 0], [30, 0], [30, 10], [0, 10]], [[[0, 0], [20, 0], [20, 10], [0, 10]]])) - 100) < .1 and bimgeom.minus([[0, 0], [30, 0], [30, 10], [0, 10]], [[[0, 0], [30, 0], [30, 10], [0, 10]]]) == [])
hs49 = bim.start_building("house", 44, 28)
for e in hs49["els"]:
    e["phase"] = "old"
fl49, rf49 = [next(e for e in hs49["els"] if e["kind"] == k) for k in ("floor", "roof")]
was49 = [bimgeom.area(e["poly"]) for e in (fl49, rf49)]
lv49 = fl49["level"]
add49 = [{"id": f"ad{i}", "kind": "wall", "type": "W-H-FC", "level": lv49, "a": a, "b": b} for i, (a, b) in enumerate([([44, 0], [62, 0]), ([62, 0], [62, 28]), ([62, 28], [44, 28])])]
big49 = bim.clean({**hs49, "els": hs49["els"] + add49}); bim.follow(big49)
A49 = {e["id"]: e for e in big49["els"]}
check("The floor and roof that stand do not grow over an addition", [round(bimgeom.area(A49[e["id"]]["poly"])) for e in (fl49, rf49)] == [round(abs(x)) for x in was49], [bimgeom.area(A49[e["id"]]["poly"]) for e in (fl49, rf49)])
S49 = bim.solve(big49); sh49 = next(s for s in S49["shells"] if s["level"] == lv49)
check("The tools get the part that has no floor and no roof yet", [round(sum(bimgeom.area(r) for r in sh49[k])) for k in ("floor", "roof")] == [514, 514], [sh49.get("floor"), sh49.get("roof")])
new49 = bim.clean({**big49, "els": big49["els"] + [{"id": "nf", "kind": "floor", "type": fl49["type"], "level": lv49, "poly": sh49["floor"][0], "follow": lv49, "part": True}, {"id": "nr", "kind": "room", "level": lv49, "p": [53, 14], "name": "Bedroom 3"}]})
for e in new49["els"]:
    if e["id"] in ("ad0", "ad2"):
        e["b" if e["id"] == "ad0" else "a"][0] = 66
    if e["id"] == "ad1":
        e["a"][0] = e["b"][0] = 66
bim.follow(new49); check("and the addition's floor moves with its walls", abs(bimgeom.area(next(e for e in new49["els"] if e["id"] == "nf")["poly"]) - 22 * 28.5625) < 1)
E49 = bim.solve(new49); east = next(e for e in new49["els"] if e["kind"] == "wall" and e.get("phase") == "old" and abs(e["a"][0] - 44) < .1 and abs(e["b"][0] - 44) < .1)
check("An outside wall that now stands indoors is named, with its siding", any(w.get("id") == east["id"] and "stands indoors" in w["text"] and "window" in w["text"] for w in E49["warnings"]) and E49["els"][east["id"]]["q"]["between"] > 150, E49["warnings"])
in49 = copy.deepcopy(new49)
for e in in49["els"]:
    if e["id"] == east["id"]:
        e["indoors"] = True
    if e.get("host") == east["id"]:
        e["phase"] = "demo"
in49 = bim.clean(in49); I49 = bim.solve(in49); rows49 = bim.lines(in49, I49)
off49 = [l for l in rows49 if "siding taken off" in json.dumps(l)]; on49 = [l for l in rows49 if "board on that side" in json.dumps(l)]
hole49 = [l for l in rows49 if "Openings closed" in json.dumps(l)]
check("Making it an inside wall prices the siding off and the board on, once", len(off49) == 1 and len(on49) == 1 and abs(on49[0]["qty"] - off49[0]["qty"] - 30) < 1 and not any("stands indoors" in w["text"] for w in I49["warnings"]), (off49, on49))
check("and its closed windows get no siding", hole49 and not any(l["code"] in ("FC-SIDING", "WRB", "PNT-EXT") for l in hole49), [l["code"] for l in hole49])
ms49 = [a for a, _ in bim.missing(in49, rows49)]
check("New rooms on an old house still need heat, outlets, lights and a smoke alarm, and the addition its foundation", len(ms49) == 5 and sum("new" in a for a in ms49) == 4 and "addition" in ms49[0], ms49)
flat49 = bimroof.surface({"poly": [[0, 0], [18, 0], [18, 28], [0, 28]], "shape": "gable", "pitch": 4, "overhang": 1.5, "turn": True, "edges": [None, None, None, {"over": 0}]}, {}, 10)
check("A roof side that meets another roof has no overhang", abs(min(p[0] for p in flat49.outline)) < 1e-6 and abs(max(p[0] for p in flat49.outline) - 19.5) < 1e-6, flat49.outline)

# section 258: a deck or porch, its posts on piers and a roof that joins the house
sums58 = lambda m: {r["code"]: sum(x["qty"] for x in rows if x["code"] == r["code"]) for rows in [bim.lines(m, bim.solve(m))] for r in rows}
porch = bim.start_building("house", 44, 28, 1)
old_ids = {e["id"] for e in porch["els"]}; top58 = next(e for e in porch["els"] if e["kind"] == "roof")
base58 = sums58(bim.clean(copy.deepcopy(porch)))
d58 = [{"id": "dk", "kind": "floor", "type": "F-DECK", "poly": [[12, -8.3], [32, -8.3], [32, -.3], [12, -.3]], "made": {"floor": "F-DECK", "g": 2, "w": 4, "steps": "front", "rail": "sometimes", "roof": 1, "x": "<b>"}},
       *[{"id": f"dp{i}", "kind": "footing", "type": "G-PIER12", "p": [x, -8], "offset": -2} for i, x in enumerate((12.25, 18.75, 25.25, 31.75))],
       *[{"id": f"dc{i}", "kind": "column", "type": "C-WOOD66", "p": [x, -8], "offset": -2, "height": 9.07} for i, x in enumerate((12.25, 18.75, 25.25, 31.75))],
       {"id": "dr", "kind": "roof", "type": "R-PORCH", "poly": [[12, -8.3], [32, -8.3], [32, 4], [12, 4]], "shape": "slope", "pitch": 3, "dir": 90, "offset": 8, "overhang": 1, "edges": [{}, {"over": 1}, {"over": 0}, {"over": 1}], "join": [top58["id"]]}]
porch["els"] += [{"level": "L1", "deck": "dk", **e} for e in d58]
porch = bim.clean(porch); S58 = bim.solve(porch); p58 = sums58(porch); by58 = {e["id"]: e for e in porch["els"]}
check("The parts of a deck keep the id of its floor", all(by58[e["id"]].get("deck") == "dk" for e in d58) and not any(by58[i].get("deck") for i in old_ids if i in by58))
check("What was asked for is kept, cleaned", by58["dk"]["made"] == {"floor": "F-DECK", "g": 2, "w": 4, "steps": "front", "rail": "", "roof": True}, by58["dk"].get("made"))
pier = S58["els"]["dp0"]["q"]; hole = math.pi / 4 * 3.5
check("A round pier holds round concrete in a hole of its own size", abs(pier["volume"] - hole) < 1e-3 and abs(pier["dig"] - hole) < 1e-3, pier)
check("Posts are counted one by one, the deck by area", abs(p58.get("WD-POST", 0) - base58.get("WD-POST", 0) - 4) < 1e-6 and abs(p58["WD-DECK"] - 160) < .5, [p58.get("WD-POST"), p58.get("WD-DECK")])
r58, h58 = S58["els"]["dr"]["q"], S58["els"][top58["id"]]["q"]
check("The line where the porch roof runs into the old roof is flashed once", 20 <= r58["valley"] <= 23 and h58["valley"] == 0 and r58["hidden"] > 0, [r58["valley"], h58["valley"], r58["hidden"]])
check("A porch roof has rafters and a panel ceiling, no trusses and no insulation", p58.get("WD-RAFTER", 0) > 150 and p58.get("SOFFIT", 0) > base58.get("SOFFIT", 0) and p58["WD-TRUSS"] <= base58["WD-TRUSS"] and p58["INS-BLOWN"] <= base58["INS-BLOWN"], [p58.get(c) for c in ("WD-RAFTER", "SOFFIT", "WD-TRUSS", "INS-BLOWN")])

# section 259: new roofing, siding and windows on a house that stands
old59 = bim.start_building("house", 44, 28, 1)
for e in old59["els"]:
    e["phase"] = "old"
rf59 = next(e for e in old59["els"] if e["kind"] == "roof"); ws59 = [e for e in old59["els"] if e["kind"] == "wall" and e["type"] == "W-H-FC"]
rf59["skin"], ws59[0]["skin"], ws59[1]["skin"] = "R-METAL", "W-H-VINYL", "W-CMU8"       # block is no siding
wn59 = next(e for e in old59["els"] if e["kind"] == "window" and e["host"] == ws59[0]["id"]); wn59["phase"] = "demo"
old59["els"].append({**{k: v for k, v in wn59.items() if k not in ("id", "phase", "mark")}, "id": "nw59"})
old59 = bim.clean(old59); S59 = bim.solve(old59); q59 = sums58(old59); at59 = {e["id"]: e for e in old59["els"]}
roof59, wall59 = S59["els"][rf59["id"]]["q"], S59["els"][ws59[0]["id"]]["q"]
check("Only a covering can go on what stands", at59[ws59[0]["id"]].get("skin") == "W-H-VINYL" and "skin" not in at59[ws59[1]["id"]])
check("New roofing takes the old off and puts the new on, and leaves the trusses", abs(q59["RF-TEARSHG"] - roof59["area"] / 100) < .02 and abs(q59["ROOF-METAL"] - roof59["area"]) < .1 and abs(q59["GUTTER"] - roof59["eave"]) < .1 and not {"WD-TRUSS", "WD-SHEATH-ROOF", "INS-BLOWN", "ROOF-SHINGLE"} & set(q59), sorted(q59))
check("New siding takes the old off and puts wrap and siding on, and leaves the wall", abs(q59["DEMO-INT"] - wall59["area"]) < .1 and abs(q59["VINYL-SIDING"] - wall59["area"]) < .1 and abs(q59["WRB"] - wall59["area"]) < .1 and not {"WD-WALL-2X6", "INS-BATT", "DRY-WOOD", "FC-SIDING"} & set(q59), sorted(q59))
check("A new window in the place of an old one needs no new opening", q59.get("DEMO-DOOR") == 1 and "WD-HEADER" not in q59 and "DEMO-PART" not in q59 and S59["els"]["nw59"]["q"].get("fits") == 1 and any(c.startswith("WIN-") for c in q59), sorted(q59))
big59 = copy.deepcopy(old59); next(e for e in big59["els"] if e["id"] == "nw59")["w"] = 9; big59 = bim.clean(big59)
check("and a wider one does", sums58(big59).get("WD-HEADER") == 1 and sums58(big59).get("DEMO-PART", 0) > 5)
gone59 = copy.deepcopy(old59); gone59["els"] = [e for e in gone59["els"] if e["id"] != "nw59"]; g59 = sums58(gone59)
check("New siding runs over a closed window once", abs(g59["VINYL-SIDING"] - bim.solve(gone59)["els"][ws59[0]["id"]]["q"]["area"]) < .1 and "FC-SIDING" not in g59 and g59["WD-WALL-2X6"] > 5, [g59.get("VINYL-SIDING"), g59.get("WD-WALL-2X6")])
new59 = copy.deepcopy(old59); [e.pop("phase", None) for e in new59["els"]]
check("On new work there is no covering of its own", not any(e.get("skin") for e in bim.clean(new59)["els"]))
check("The schedule names the new roofing", "new roofing: Standing seam" in json.dumps(S59["schedules"]) if "schedules" in S59 else True)

# section 264: a remodel of an opened building
text63 = " ".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(old59, {"name": "Remodel"}, "tabloid")))
check("The removal plan names the old roofing and siding that come off", "Old roofing off 1 roof that stays" in text63 and "Old siding off 1 wall that stays" in text63, text63[-200:])
own64 = bim.new_model()
own64["types"] = [{"id": f"X-{k}", "kind": "wall", "name": k, "custom": True, "layers": [{"name": "Wall", "t": 6}]} for k in ("Out", "In", "Yard")]
ends64 = [((0, 0), (30, 0), "X-Out"), ((30, 0), (30, 20), "X-Out"), ((30, 20), (0, 20), "X-Out"), ((0, 20), (0, 0), "X-Out"), ((15, 0), (15, 20), "X-In"), ((50, 0), (50, 20), "X-Yard")]
own64["els"] = [{"id": f"w{i}", "kind": "wall", "type": t, "level": own64["levels"][0]["id"], "a": list(a), "b": list(b), "height": 9} for i, (a, b, t) in enumerate(ends64)]
own64 = bim.clean(own64)
bimadopt._outside(own64, bim.solve(own64, geometry=False)["spaces"])
check("The outside walls of an opened building are told from its partitions and garden walls", [t["id"] for t in own64["types"] if t.get("ext")] == ["X-Out"], own64["types"])
high64 = lambda **k: [n["text"] for n in bim.solve(bim.clean({**own64, "els": [{"id": "s", "kind": "stair", "type": "S-WOOD", "level": own64["levels"][0]["id"], "p": [0, 0], "dir": 0, "height": 13.6, **k}]}), geometry=False)["warnings"] if "one flight" in n["text"]]
check("A stair of over 12 ft in one flight is told of, one with a landing or one that stands already is not", len(high64()) == 1 and "13.6 ft" in high64()[0] and not high64(rest=True) and not high64(phase="old"), high64())

# section 265: a kitchen, a bath and a basement in a house that stands
cell = bim.new_model()
lv65 = cell["levels"][0]["id"]
P65 = [(0, 0), (30, 0), (30, 24), (0, 24)]
cell["els"] = [{"id": f"c{i}", "kind": "wall", "type": "W-CONC10", "level": lv65, "a": list(P65[i]), "b": list(P65[(i + 1) % 4]), "height": 8, "phase": "old"} for i in range(4)] + [
    {"id": "p", "kind": "wall", "type": "W-H-PART", "level": lv65, "a": [15, 0], "b": [15, 24], "height": 8},
    {"id": "w", "kind": "window", "type": "N-H-3030", "host": "c0", "at": 7, "phase": "old"},
    {"id": "r", "kind": "room", "level": lv65, "p": [5, 5], "name": "Family", "walls": "PNT-WALL-RES", "liner": "wood"},
    {"id": "u", "kind": "room", "level": lv65, "p": [20, 5], "name": "Bedroom", "walls": "PNT-WALL-RES"}]
cell = bim.clean(cell)
S65 = bim.solve(cell)
run65 = {k: S65["els"][k]["q"].get("liner", 0) for k in ("c0", "c1", "c2", "c3")}
clear65 = 15 - 5 / 12 - 4.5 / 12 - bim.types_of(cell)["W-H-PART"]["thick"] / 24
check("Studs and board go on the concrete walls of the one room that asks for them, openings out", abs(run65["c0"] - (clear65 * 8 - 9)) < .2 and run65["c1"] == 0 and abs(run65["c2"] - clear65 * 8) < .2, run65)
check("The room is smaller by the studs and board", abs(S65["els"]["r"]["q"]["area"] - clear65 * (24 - 2 * 9.5 / 12)) < .2 and S65["els"]["r"]["q"]["area"] < S65["els"]["u"]["q"]["area"], S65["els"]["r"]["q"])
told65 = [w["text"] for w in S65["warnings"]]
check("A bedroom without a window to climb out of and one with bare concrete walls are told of", sum("climb out" in x and x.startswith("Bedroom") for x in told65) == 1 and sum("bare concrete" in x for x in told65) == 1, told65)
rows65 = {}
for x in bim.lines(cell, S65):
    if "Inside of bare walls" in x["source"]:
        rows65[x["code"]] = rows65.get(x["code"], 0) + x["qty"]
lined65 = sum(run65.values())
check("The studs, insulation and board are priced once by that area", sorted(rows65) == ["DRY-WOOD", "INS-BATT", "WD-WALL-2X4"] and all(abs(v - lined65) < .5 for v in rows65.values()), rows65)
both65 = bim.solve(bim.clean({**cell, "els": [{**e, "liner": "strips"} if e["id"] == "c1" else e for e in cell["els"]]}), geometry=False)["els"]["c1"]
check("A wall can have its own kind of board in every room", both65.get("lined", {}).keys() == {"strips"} and both65["q"]["liner"] > 170, both65)
kit = bim.clean({**bim.new_model(), "els": [{"id": "a", "kind": "item", "type": "I-H-BASE", "level": lv65, "p": [0, 0], "w": 8, "phase": "demo"}, {"id": "b", "kind": "item", "type": "I-H-BASE", "level": lv65, "p": [0, 0], "w": 8},
    {"id": "c", "kind": "item", "type": "I-H-APPL", "level": lv65, "p": [5, 0]}, {"id": "s", "kind": "item", "type": "I-H-KSINK", "level": lv65, "p": [0, 0]}]})
told65 = [w["text"] for w in bim.solve(kit, geometry=False)["warnings"]]
check("Old cabinets have a price to come out, and a range that stands into the new ones is told of, a sink in them is not", not any("has no price" in x for x in told65) and sum(" in into " in x for x in told65) == 1, told65)
for size65 in ((24, 24), (30, 24), (44, 28), (70, 36)):
    m65 = bim.start_building("house", *size65, 1)
    check(f"The fixtures of a new {size65[0]} x {size65[1]} ft house stand clear of each other", not [w["text"] for w in bim.solve(m65, geometry=False)["warnings"] if " in into " in w["text"]])

# section 272: a detached garage
G = bim.start_building("garage", 32, 24, 3)
gs = bim.solve(G)
gr = bim.lines(G, gs)
codes = {r["code"] for r in gr}
check("A garage is one floor of garage walls with the doors that fit its width", len(G["levels"]) == 2 and [e["type"] for e in G["els"] if e["kind"] == "door"] == ["D-H-GAR16", "D-H-GAR9", "D-H-ENTRY"]
      and [e["type"] for e in bim.start_building("garage", 14, 22)["els"] if e["kind"] == "door"] == ["D-H-GAR9", "D-H-ENTRY"], [e["type"] for e in G["els"] if e["kind"] == "door"])
check("Its roof is shingles on trusses without attic insulation", "ROOF-SHINGLE" in codes and "WD-TRUSS" in codes and "INS-BLOWN" not in codes, sorted(codes))
check("A garage is asked for its electric feed, not for heat, toilets or smoke alarms", [x[0] for x in bim.missing(G, gr)] == ["Electric feed from the house, or a service of its own"], bim.missing(G, gr))
G2 = copy.deepcopy(G)
next(e for e in G2["els"] if e["kind"] == "room")["name"] = "Bedroom"
check("With a bedroom in it, it is asked for what a house has", any("Smoke" in x[0] for x in bim.missing(G2, gr)) and any("Heating" in x[0] for x in bim.missing(G2, gr)), bim.missing(G2, gr))
base = lambda t: sorted(map(tuple, (c for c in next(x for x in bim.library()["types"] if x["id"] == t)["cost"] if c[0] != "INS-BLOWN")))
check("The garage roof costs what the house roof costs, less its insulation", base("R-SHINGLE") == base("R-SHINGLE-G"))

# section 275: row houses
ends = lambda m: [w["text"] for w in bim.solve(m, geometry=False)["warnings"] if " ends in the middle of " in w["text"]]
for use75, size75 in (("house", (24, 24)), ("house", (44, 28)), ("house", (70, 36)), ("office", (44, 28)), ("office", (120, 60))):
    m75 = bim.start_building(use75, *size75, 2)
    lay = {}
    for e in m75["els"]:
        if e["kind"] in ("door", "window"):
            lay.setdefault(e["host"], []).append((e["at"], bim.types_of(m75)[e["type"]]["w"] / 2))
    close = [1 for v in lay.values() for a, b in zip(sorted(v), sorted(v)[1:]) if b[0] - a[0] < a[1] + b[1] - .01]
    check(f"No partition of a new {size75[0]} x {size75[1]} ft {use75} ends in a window, and no window stands in another", not ends(m75) and not close, (ends(m75), len(close)))
R75 = {"name": "Row", "use": "house", "levels": [{"id": "A", "name": "Level 1", "elev": 0}, {"id": "B", "name": "Level 2", "elev": 9}, {"id": "C", "name": "Roof", "elev": 18}], "grids": [], "types": [], "els": [
    *({"id": f"{lv}{i}", "kind": "wall", "type": "W-H-FC", "level": lv, "a": a, "b": b} for lv in "AB" for i, (a, b) in enumerate((([0, 0], [40, 0]), ([40, 0], [40, 30]), ([40, 30], [0, 30]), ([0, 30], [0, 0])))),
    *({"id": f"{lv}p", "kind": "wall", "type": "W-A-PARTY2", "level": lv, "a": [20, 0], "b": [20, 30]} for lv in "AB"),
    {"id": "s", "kind": "stair", "type": "S-WOOD", "level": "A", "p": [2.32, 4], "dir": 90},
    {"id": "f", "kind": "floor", "type": "F-WOOD", "level": "B", "poly": [[0, 0], [40, 0], [40, 30], [0, 30]], "holes": [[[.5, 5], [4.1, 5], [4.1, 17], [.5, 17]]]},
    {"id": "q", "kind": "wall", "type": "W-H-PART", "level": "B", "a": [4.4, 0], "b": [4.4, 17]}, {"id": "w", "kind": "window", "type": "N-H-3050", "host": "B0", "at": 5},
    {"id": "g", "kind": "door", "type": "D-H-PATIO", "host": "A2", "at": 10}]}
R75 = bim.clean(R75)
check("A partition that ends in a window is listed to check, and not after the window moves", len(ends(R75)) == 1 and not ends({**R75, "els": [{**e, "at": 9} if e["id"] == "w" else e for e in R75["els"]]}), ends(R75))
pdf75 = pymupdf.open(stream=bimsheets.pdf(R75, {"name": "Row"}, "tabloid"))
up75 = next(p.get_text() for p in pdf75 if "Level 2 plan" in p.get_text())
check("The upper plan names the stair that arrives from below", "DN " in up75 and "UP " not in up75, up75[-200:])

# section 280: a metal shop building
import bimmetal
M80 = bim.start_building("metal", 100, 60)
s80, T80 = bim.solve(M80), bim.types_of(M80)
r80 = {}
for x in bim.lines(M80, s80):
    r80[x["code"]] = r80.get(x["code"], 0) + x["qty"]
count80 = lambda m, t: sum(e.get("type") == t for e in m["els"])
check("A metal shop building has a frame every 25 ft, a pier under each column and nothing to check", count80(M80, "C-SHELL") == count80(M80, "G-SHELL") == 10 and count80(M80, "B-SHELL") == 10 and not s80["warnings"], s80["warnings"])
check("Its shell is priced once by the floor, with drawings, crane days, piers and a framed opening for each door", abs(r80["PEMB"] - 100.77 * 60.77) < 2 and (r80["PEMB-ENG"], r80["PEMB-CRANE"], r80["PEMB-FDN"], r80["PEMB-DOOR"]) == (1, 5, 10, 3)
      and not any(c.startswith("STL-") for c in r80), r80)
roof80 = next(e for e in M80["els"] if e["kind"] == "roof")
check("Rafters meet at the ridge under the roof", all(abs(s80["els"][e["id"]]["z"][1] - s80["els"][roof80["id"]]["z"][1]) < 1.5 for e in M80["els"] if e.get("type") == "B-SHELL"),
      [s80["els"][e["id"]]["z"] for e in M80["els"] if e.get("type") == "B-SHELL"][:2] + [s80["els"][roof80["id"]]["z"]])
up80 = {**M80, "levels": [{**l, "elev": 20} if l["elev"] == 16 else l for l in M80["levels"]]}
check("A higher roof says its frames no longer fit", [w["id"] for w in bim.solve(up80, geometry=False)["warnings"]] == [roof80["id"]])
in80 = {**M80, "els": [{**e, "at": 50} if e.get("type") == "D-OH-1212" else e for e in M80["els"]]}
check("A door across a frame is listed to check", any("frame column stands in the way of an overhead" in w["text"] for w in bim.solve(in80, geometry=False)["warnings"]))
none80 = {**M80, "els": [e for e in M80["els"] if e.get("set") != roof80["id"]]}
check("A metal roof without frames is asked for its piers", any("Piers" in x[0] for x in bim.missing(none80, bim.lines(none80, bim.solve(none80)))) and not any("Piers" in x[0] for x in bim.missing(M80, bim.lines(M80, s80))))
two80 = {**M80, "els": M80["els"] + [{**roof80, "id": "second", "poly": [[x + 200, y] for x, y in roof80["poly"]], "follow": None}]}
two80 = bim.clean({**two80, "els": [{k: v for k, v in e.items() if v is not None} for e in two80["els"]]})
check("Two roofs of one building bring one set of drawings", sum(x["qty"] for x in bim.lines(two80, bim.solve(two80)) if x["code"] == "PEMB-ENG") == 1)
turned = bimmetal.frames(M80, T80, {**roof80, "turn": True}, 30)
check("Frames follow a turned ridge and the distance typed", sum(e["kind"] == "column" for e in turned) == 6, len(turned))
try:
    bimmetal.frames(M80, T80, {**roof80, "poly": [[0, 0], [40, 0], [40, 20], [20, 20], [20, 40], [0, 40]]})
    said80 = ""
except ValueError as x:
    said80 = str(x)
check("An L-shaped metal roof says what to do", "each rectangle" in said80, said80)
check("Every price of the metal building exists", all(c[0] in {a["code"] for a in json.load(open(os.path.join(os.path.dirname(bim.__file__), "data", "assemblies.json")))} for t in T80.values() if t.get("shell") for c in t.get("cost") or []))
text80 = " ".join(p.get_text() for p in pymupdf.open(stream=bimsheets.pdf(M80, {"name": "Shop"}, "tabloid")))
check("Its frames print on a framing plan, and the roof's sheet is called Roof plan", "Roof framing plan" in text80 and "Roof plan" in text80 and "Roof roof" not in text80)

# section 285: what the types of an opened building are priced as
import bimopened
O85 = lambda kind, typ, z, mat="", box=(0, 0, 50, 40), t=1.0, **k: {"kind": kind, "type": typ, "name": typ, "level": k.pop("level", round(z)), "mat": mat, "tn": 1, "src": "file", "box": [[box[0], box[1], z], [box[2], box[3], z + t]],
                                                              "q": {"area": (box[2] - box[0]) * (box[3] - box[1]), "volume": (box[2] - box[0]) * (box[3] - box[1]) * t}, **k}
ref85 = {"id": "r1", "name": "Opened", "levels": [{"id": 0, "name": "1", "elev": 0}, {"id": 12, "name": "2", "elev": 12}, {"id": 24, "name": "3", "elev": 24}], "els": [
    O85("Floor or slab", "Floor:STB 30.0", -1, "Stahlbeton - Ortbeton", level=0), O85("Floor or slab", "Floor:STB 30.0", 11, "Stahlbeton - Ortbeton", level=12), O85("Floor or slab", "Floor:STB 30.0", 23, "Stahlbeton - Ortbeton", level=24),
    O85("Floor or slab", "Floor:Patio slab", 11, "Concrete", (60, 0, 70, 10), level=12), O85("Floor or slab", "M_Pile Cap-600", -3, "Concrete", (0, 0, 2, 2), 3), O85("Floor or slab", "M_Pile-Steel Pipe:600mm", -20, "Concrete", (0, 0, 2, 2), 17),
    {**O85("Stair", "Cast-In-Place Stair", 0, "Concrete", (0, 0, 4, 12), 11)}, {**O85("Stair", "Pan Stair", 0, "Steel", (8, 0, 12, 12), 11), "q": {"risers": 20}},
    O85("Floor or slab", "Monolithic Landing:7in", 6, "Concrete", (0, 12, 4, 16), .6, of=6), O85("Floor or slab", "Non-Monolithic Landing:2in", 6, "Concrete", (8, 12, 12, 16), .2, of=7),
    O85("Floor or slab", "Floor:Hollow Core Plank - Concrete Topping", 11, "Carpet", level=12), O85("Floor or slab", "Floor:FB 10 - Fliesen", 12, "Decke - Fliesen 15 x 15", t=.3, level=12), O85("Floor or slab", "3\" LW Concrete on 2\" Metal Deck", 11, "Concrete", level=12),
    O85("Wall", "Basic Wall:MW 11.5", 0, "Mauerwerk - Ziegel", (0, 0, 40, 10), 11.5 / 30.48), O85("Wall", "Basic Wall:Mauerwerk - Stein Bestand 800", 0, "Mauerwerk", (0, 0, 40, 10), 2.6), O85("Wall", "Basic Wall:Lamelle 11.5", 0, "Mauerwerk - Lamellen")]}
g85 = bim.groups(ref85)
s85 = {g["type"]: g["suggest"] and g["suggest"][0] for g in g85}
check("A concrete floor type is on grade where it lies on the ground and an elevated slab over a story", s85["Floor:STB 30.0"] == "CONC-SOG" and s85["Floor:STB 30.0" + bim.UPPER] == "CONC-ELEV" and next(g for g in g85 if g["type"] == "Floor:STB 30.0" + bim.UPPER)["count"] == 2, s85)
check("A slab with nothing under it stays on grade, whatever its level", s85["Floor:Patio slab"] == "CONC-SOG")
check("Pile caps are footings, piles are left to the person", (s85["M_Pile Cap-600"], s85["M_Pile-Steel Pipe:600mm"]) == ("CONC-FTG", None))
check("A landing is priced only when its stair is of concrete", (s85["Monolithic Landing:7in"], s85["Non-Monolithic Landing:2in"]) == ("CONC-PLACE", None))
check("Plank, deck and tile floors keep their own prices", (s85["Floor:Hollow Core Plank - Concrete Topping"], s85["3\" LW Concrete on 2\" Metal Deck"], s85["Floor:FB 10 - Fliesen"]) == ("PC-HOLLOWCORE", "CONC-SLAB-DECK", "FLR-PT"), s85)
check("German masonry is priced by its thickness, and a wall that stands already is not", (s85["Basic Wall:MW 11.5"], s85["Basic Wall:Mauerwerk - Stein Bestand 800"], s85["Basic Wall:Lamelle 11.5"]) == ("CMU-4", None, None), s85)
old85 = {bimopened.key(ref85["els"][0]): ["CONC-SOG", "area", 1]}
qty85 = lambda picks: {x["code"]: x["qty"] for x in bim.ref_lines(ref85, picks)}
check("A pick made before holds for the slabs above the ground too, until they get their own", qty85(old85) == {"CONC-SOG": 6000} and qty85({**old85, bimopened.key(ref85["els"][1], True): ["CONC-ELEV", "volume", 1 / 27]}) == {"CONC-SOG": 2000, "CONC-ELEV": round(4000 / 27, 2)}, qty85(old85))
all85 = {a["code"] for a in json.load(open(os.path.join(os.path.dirname(bim.__file__), "data", "assemblies.json")))}
named85 = set(re.findall(r'"([A-Z]{2,}[A-Z0-9]*-[A-Z0-9-]+)"', open(bimopened.__file__).read()))
check("Every price it suggests exists", len(named85) > 12 and named85 <= all85, named85 - all85)

# section 290: offices with a mezzanine inside a metal shop
import bimedge, copy as copy90
M90 = bim.start_building("metal", 100, 60)
M90["levels"].append({"id": "LM", "name": "Mezzanine", "elev": 10})
M90["levels"].sort(key=lambda l: l["elev"])
M90["els"] += [
    {"id": "p1", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [70, 40], "b": [100, 40], "height": 10},
    {"id": "p2", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [70, 40], "b": [70, 60], "height": 10},
    {"id": "ro", "kind": "room", "level": "L1", "p": [85, 50], "name": "Office", "walls": "PNT-WALL-RES", "liner": "steel"},
    {"id": "mz", "kind": "floor", "type": "F-COMP", "level": "LM", "poly": [[70.2, 40.2], [99.6, 40.2], [99.6, 59.6], [70.2, 59.6]]},
    {"id": "st", "kind": "stair", "type": "S-STEEL", "level": "L1", "p": [54.62, 57.5], "dir": 0}]
M90 = bim.clean(M90)
s90, T90 = bim.solve(M90), bim.types_of(M90)
open90 = s90["els"]["mz"]["plan"].get("open") or []
said90 = " ".join(w["text"] for w in s90["warnings"])
check("The two open sides of a mezzanine are found, less the way in from the stair", len(open90) == 1 and len(open90[0]) == 3 and 42 < sum(math.dist(a, b) for a, b in zip(open90[0], open90[0][1:])) < 47, open90)
check("They are listed to check", "of this floor's edge is open" in said90 and "last step" not in said90, said90)
R90 = copy90.deepcopy(M90)
R90["els"].append({"id": "ra", "kind": "railing", "type": "H-PICKET", "level": "LM", "path": open90[0]})
r90 = bim.solve(bim.clean(R90))
check("With a railing along them nothing is left to say", "open" not in r90["els"]["mz"]["plan"] and not any("edge is open" in w["text"] for w in r90["warnings"]))
W90 = copy90.deepcopy(M90)
next(e for e in W90["els"] if e["id"] == "st").update(p=[68, 42], dir=90)
check("A stair that ends beside the floor above is listed", any(w["id"] == "st" and "last step" in w["text"] for w in bim.solve(W90)["warnings"]))
check("No building BidLine starts has an open floor edge", not any("edge is open" in w["text"] or "last step" in w["text"] for u in bim.STARTS for n in (1, 2, 3) for w in bim.solve(bim.start_building(u, 60, 40, n), geometry=False)["warnings"]))
shell90 = [e["id"] for e in M90["els"] if e["kind"] == "wall" and T90[e["type"]].get("shell")]
check("Metal walls that rise past a mezzanine to the roof are on its plan too", all("LM" in (s90["els"][i].get("on") or []) for i in shell90))
check("The open shop beside a mezzanine is no room of that level", not any(x["level"] == "LM" for x in s90["spaces"]))
check("An office against metal walls can get studs and board there", sum(s90["els"][i]["q"].get("liner", 0) for i in shell90) > 400 and "shows its girts" not in said90, [s90["els"][i]["q"].get("liner") for i in shell90])
import bimmetal as metal90
check("Frames laid out again stand on Level 1, not on the mezzanine", all(e["level"] == "L1" for e in metal90.frames(M90, T90, next(e for e in M90["els"] if e["kind"] == "roof"), 25) if e["kind"] == "column"))
pdf90 = pymupdf.open(stream=bimsheets.pdf(M90, {"name": "Shop"}, "tabloid"))
pg90 = next(p for p in pdf90 if "Mezzanine plan" in p.get_text())
check("The mezzanine's sheet shows the walls round it and the stair down", "DN 18R" in pg90.get_text() and "100'-" in pg90.get_text())
check("Grid lines stay inside the drawing area of a sheet", bimsheets._within((-50, 10), (150, 10), (0, 0, 100, 100)) == ((0, 10), (100, 10)) and bimsheets._within((-50, 200), (150, 200), (0, 0, 100, 100)) is None)

# section 302: a strip of stores with a parking lot and no ground drawn
import bimsite as site302, drawsheets as sheets302, drawlearn as learn302
M302 = bim.start_building("office", 80, 40)
M302["els"] += [
    {"id": "wk", "kind": "shape", "type": "Z-WALK", "level": "L1", "form": "block", "h": .33, "z": 0, "poly": [[0, -8], [80, -8], [80, -2], [0, -2]]},
    {"id": "lt", "kind": "shape", "type": "Z-PAVE", "level": "L1", "form": "block", "h": .83, "z": 0, "poly": [[0, -70], [80, -70], [80, -8], [0, -8]]},
    {"id": "sl", "kind": "item", "type": "I-STALL", "level": "L1", "p": [40, -61], "rot": 180, "row": 8}]
M302 = bim.clean(M302)
s302, T302 = bim.solve(M302), bim.types_of(M302)
told302 = [w["text"] for w in s302["warnings"] if "no ground under" in w["text"]]
check("Paving and walks without any ground are listed in one line", len(told302) == 1 and "have no ground under them" in told302[0], told302)
check("A parking lot counts as a lot of its own and takes its stalls along", site302.lot(s302, T302) and {"wk", "lt", "sl"} <= site302.on_site(s302, T302))
pdf302 = pymupdf.open(stream=bimsheets.pdf(M302, {"name": "Strip"}, "tabloid"))
first302, plan302 = pdf302[0].get_text(), next(p.get_text() for p in pdf302 if "Level 1 plan" in p.get_text())
check("It has a site plan at an engineer's scale, with no cut and fill", "Site plan" in first302 and "1\" = " in first302 and "not counted" in first302 and "CY" not in first302, first302[:300])
check("The building's own plan is no longer shrunk by it", any(x in plan302 for x in ('3/32"', '1/8"')), plan302[:80])
patio302 = copy90.deepcopy(M302)
patio302["els"] = [e for e in patio302["els"] if e["id"] not in ("lt", "sl")]
check("A walk along the building stays on its plan's sheet", not site302.lot(bim.solve(patio302), T302))
set302 = pymupdf.open(stream=sheets302.pdf(M302, learn302.habits(), {"project": "Strip", "lines": [], "draft": True}, {})[0])
check("The construction drawings get a site plan for it too", any("C-101" in p.get_text() and "No ground is drawn" in p.get_text().replace("\n", " ") for p in set302))

# section 303: a plan laid under a level to trace
import io as io303
import bimtrace
def raises303(f):
    try:
        f()
    except bim.ModelError as e:
        return str(e)
    return ""
row303 = {"id": "t1", "level": "L1", "name": "A-101", "w": 4200, "h": 2800, "k": .0342857, "at": [0, 96], "turn": 370, "fade": .6, "box": [900, 700, 100, -50], "scaled": True, "off": 0, "junk": 1}
M303 = bim.clean({**bim.start_building("house", 44, 28), "trace": [row303, {**row303, "id": "../x"}, {**row303, "id": "t2", "level": "none"}, "x"]})
check("A plan to trace is kept with its model, tidied", M303["trace"] == [{"id": "t1", "level": "L1", "name": "A-101", "w": 4200, "h": 2800, "k": .0342857, "at": [0, 96], "turn": 10, "fade": .6, "scaled": True, "box": [100, 0, 900, 700]}], M303.get("trace"))
check("Too many plans, or one with no scale number, are refused in plain words", "24 plans" in raises303(lambda: bim.clean({**M303, "trace": [{**row303, "id": f"t{i}"} for i in range(25)]})) and "scale" in raises303(lambda: bim.clean({**M303, "trace": [{**row303, "k": "wide"}]})))
bare303 = {k: v for k, v in M303.items() if k != "trace"}
check("A traced plan is not counted: the lines to price stay the same", bim.solve(M303)["els"].keys() == bim.solve(bare303)["els"].keys() and len(bim.schedules(M303, bim.solve(M303))) == len(bim.schedules(bare303, bim.solve(bare303))))
doc303 = pymupdf.open()
pg303 = doc303.new_page(width=1296, height=864)
pg303.draw_rect((100, 100, 460, 370), width=1)
pg303.draw_line((200, 100), (200, 100.5))
pg303.insert_text((100, 420), "FIRST FLOOR PLAN")
pg303.insert_text((100, 440), "SCALE: 1/8\" = 1'-0\"")
jpeg303, q303, lines303, _, _ = bimtrace.page(doc303[0])
z303 = 4200 / 1296
check("A PDF page becomes a picture at the scale printed on it", jpeg303[:3] == b"\xff\xd8\xff" and q303["w"] == 4200 and q303["scaled"] and abs(q303["k"] - 1 / (9 * z303)) < 1e-9 and "1/8" in q303["scale"], q303)
check("The ends of its lines are kept in the picture's dots, without specks", len(lines303) == 16 and [round(v) for v in lines303[:4]] in ([round(100 * z303), round(100 * z303), round(460 * z303), round(100 * z303)], [round(460 * z303), round(370 * z303), round(100 * z303), round(370 * z303)]), lines303)
_, k303, _, _, _ = bimtrace.page(doc303[0], 18)
check("A scale already set on the sheet comes before the printed one", abs(k303["k"] - 1 / (18 * z303)) < 1e-9)
from PIL import Image as Image303
b303 = io303.BytesIO()
Image303.new("RGBA", (600, 300), (0, 0, 0, 0)).save(b303, "PNG")
j303, p303, none303, _, _ = bimtrace.photo(b303.getvalue())
check("A photo comes in without a scale, and a clear background turns white", not p303["scaled"] and none303 == [] and (p303["w"], p303["h"]) == (600, 300) and min(Image303.open(io303.BytesIO(j303)).getpixel((5, 5))) > 250, p303)
try:
    bimtrace.photo(b"not a picture")
    told303 = ""
except ValueError as e:
    told303 = str(e)
check("A file that is no picture is refused in plain words", "PDF, PNG or JPG" in told303)
place303 = []
sheet303 = {"ppf": 18, "h": 1000, "walls": [{"o": "h", "c": 200, "a": 100, "b": 460, "thick_in": 6}, {"o": "h", "c": 470, "a": 100, "b": 460, "thick_in": 6}, {"o": "v", "c": 100, "a": 200, "b": 470, "thick_in": 6}, {"o": "v", "c": 460, "a": 200, "b": 470, "thick_in": 6}]}
els303 = bim.from_sheet(sheet303, place=place303)
low303 = min((e["a"] for e in els303 if e["kind"] == "wall"), key=lambda p: p[0] + p[1])
check("Walls taken from a sheet say where the sheet lies under them", abs(place303[0] + 100 / 18 - low303[0]) < .01 and abs(place303[1] - 470 / 18 - low303[1]) < .01, (place303, low303))

# section 310: an addition traced from its permit plan
doc310 = pymupdf.open()
pg310 = doc310.new_page(width=1296, height=864)
pg310.draw_rect((100, 100, 460, 370), width=1)
for at310, said310 in (((130, 200), "LIVING ROOM"), ((300, 200), "BED 2"), ((300, 300), "12'-6\""), ((120, 420), "FIRST FLOOR PLAN"), ((130, 340), "MUD")):
    pg310.insert_text(at310, said310)
names310 = bimtrace.page(doc310[0])[3]
check("The room names printed on a traced plan come along with their places, without dimensions and titles", {str(n[-1]).upper() for n in names310} == {"LIVING ROOM", "BED 2", "MUD"} or {str(n[0]).upper() for n in names310} == {"LIVING ROOM", "BED 2", "MUD"}, names310)
box310 = lambda x0, y0, x1, y1: [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]
def ring310(pre, P, lv, type_, sides, **more):
    return [{"id": f"{pre}{i}", "kind": "wall", "type": type_, "level": lv, "a": P[i], "b": P[(i + 1) % 4], **more} for i in sides]
old310, new310 = box310(0, 0, 25, 38), box310(25, 3, 43, 31)
flat310 = {"kind": "roof", "type": "R-EPDM", "level": "L2", "shape": "flat", "overhang": 0}
M310 = {"use": "house", "levels": [{"id": "L0", "name": "Basement", "elev": -9}, {"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Roof", "elev": 10}], "els": [
    *ring310("o", old310, "L1", "W-H-FC", range(4), phase="old"), *ring310("n", new310, "L1", "W-H-FC", (0, 1, 2)),
    {"id": "ro", **flat310, "poly": old310, "phase": "old"}, {"id": "rn", **flat310, "poly": new310, "follow": "L1", "part": True},
    {"id": "fn", "kind": "floor", "type": "F-H-SLAB", "level": "L1", "poly": new310}]}
c310 = bim.clean(M310)
bim.follow(c310)
kept310 = next(e for e in c310["els"] if e["id"] == "rn")
check("The roof of an addition stays off the existing roof when it follows its walls", abs(bim.G.area(kept310["poly"])) < 560 and min(p[0] for p in kept310["poly"]) > 24, kept310["poly"])
s310 = bim.solve(bim.clean(M310))
q310 = s310["els"]["rn"]["q"]
check("A flat roof gets no coping along the flat roof it goes on from", abs(q310["perimeter"] - 64) < .1 and abs(q310["beside"] - 28) < .1, q310)
low310 = copy90.deepcopy(M310)
next(e for e in low310["els"] if e["id"] == "ro")["offset"] = -3
check("Beside a lower roof the coping runs all the way round", abs(bim.solve(bim.clean(low310))["els"]["rn"]["q"]["perimeter"] - 92) < .1)
says310 = lambda m: [x[0] for x in bim.missing(bim.clean(m), [])]
check("An addition without a foundation is told so", any("Footings" in x for x in says310(M310)) and not any("Digging" in x for x in says310(M310)), says310(M310))
deep310 = copy90.deepcopy(M310)
deep310["els"] += [{"id": "fb", "kind": "floor", "type": "F-H-SLAB", "level": "L0", "poly": new310}]
check("A basement whose pit is not measured is listed", any("Digging the basement out" in x for x in says310(deep310)))
deep310["els"] += [{"id": "pb", "kind": "shape", "type": "Z-PAD", "level": "L0", "form": "pull", "poly": box310(25, 1, 45, 33), "h": .333, "z": -.667, "from": "fb"}]
check("It is not once a pad lies under the slab", not any("Digging" in x for x in says310(deep310)))
deep310["els"][-1]["phase"] = "demo"
check("The existing part's own basement is no digging", not any("Digging" in x for x in says310({**M310, "els": M310["els"] + [{"id": "fb", "kind": "floor", "type": "F-H-SLAB", "level": "L0", "poly": old310, "phase": "old"}]})))

# section 317: services for the new rooms only, and doors as a traced plan draws them
doc317 = pymupdf.open()
pg317 = doc317.new_page(width=1296, height=864)
import math as math317
def swing317(cx, cy, r, a0, a1, n=0):       # an arc of a door, as one curve or as n straight pieces
    P = lambda t: (cx + r * math317.cos(t), cy + r * math317.sin(t))
    if n:
        for i in range(n):
            pg317.draw_line(P(a0 + (a1 - a0) * i / n), P(a0 + (a1 - a0) * (i + 1) / n))
        return
    k = 4 / 3 * math317.tan((a1 - a0) / 4) * r
    p, q = P(a0), P(a1)
    pg317.draw_bezier(p, (p[0] - k * math317.sin(a0), p[1] + k * math317.cos(a0)), (q[0] + k * math317.sin(a1), q[1] - k * math317.cos(a1)), q)
swing317(300, 300, 27, 0, math317.pi / 2)
swing317(500, 300, 27, 0, math317.pi / 4, 9)
swing317(700, 300, 27, 0, 1.95 * math317.pi, 40)      # a round table is no door
pg317.draw_rect((100, 100, 200, 150))
arcs317 = bimtrace.page(doc317[0])[4]
got317 = [[v / (4200 / 1296) for v in arcs317[i:i + 4]] for i in range(0, len(arcs317), 4)]
ends317 = lambda x, y, r, t: sorted([(round(x + r), y), (round(x + r * math317.cos(t)), round(y + r * math317.sin(t)))])
check("The arcs doors swing through are read from a plan, as curves or as short pieces", len(got317) == 2 and [sorted([(round(a[0]), round(a[1])), (round(a[2]), round(a[3]))]) for a in got317] == [ends317(300, 300, 27, math317.pi / 2), ends317(500, 300, 27, math317.pi / 4)], got317)
pair317 = bim.types_of(bim.new_model())["D-H-PAIR"]
check("A pair of doors in a house counts two doors in one opening", pair317["leaf"] == 2 and dict((c[0], c[2]) for c in pair317["cost"])["DOOR-RES"] == 2 and dict((c[0], c[2]) for c in pair317["cost"])["WD-HEADER"] == 1, pair317["cost"])
import bimlayout as layout317
rooms317 = [{"room": "a", "poly": box310(0, 0, 20, 15), "area": 300, "level": "L1"}, {"room": "b", "poly": box310(20, 0, 36, 15), "area": 240, "level": "L1"}]
air317 = lambda *ph: {round(x["p"][0] // 20) for x in layout317.outlets("supply", rooms317, {"els": [{"id": i, "kind": "room", "level": "L1", "name": n, **({"phase": p} if p else {})} for i, n, p in zip("ab", ("Den", "Bedroom"), ph)]}, bim.types_of(bim.new_model()), "L1")}
check("Air outlets go into the new rooms and leave the existing ones", air317("old", "") == {1} and air317("", "") == {0, 1} and air317("old", "old") == {0, 1}, (air317("old", ""), air317("", ""), air317("old", "old")))

# a plan traced by clicks: a partition that stops short, bare walls told once, a bath fan that is no heating
part317 = lambda x0: bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 9}], "use": "house", "els": [
    {"id": f"o{i}", "kind": "wall", "type": "W-CONC10", "level": "L1", "a": a, "b": b, "phase": "old"} for i, (a, b) in enumerate(zip(box310(0, 0, 30, 20), box310(0, 0, 30, 20)[1:] + box310(0, 0, 30, 20)[:1]))] + [
    {"id": "p", "kind": "wall", "type": "W-H-PART", "level": "L1", "a": [x0, 10], "b": [30, 10]},
    {"id": "r1", "kind": "room", "level": "L1", "name": "Den", "p": [15, 5], "walls": "PNT-WALL-RES"}, {"id": "r2", "kind": "room", "level": "L1", "name": "Study", "p": [15, 15], "walls": "PNT-WALL-RES"}]})
warn317 = lambda x0: bim.solve(part317(x0))["warnings"]
check("A partition that stops short of the next wall is pointed out, one that reaches it or leaves a way through is not", [sum(w["id"] == "p" and "This wall stops" in w["text"] for w in warn317(x)) for x in (0, 1.6, 4)] == [0, 1, 0], [warn317(x) for x in (0, 1.6, 4)])
bare317 = [w for w in warn317(0) if "bare concrete" in w["text"]]
check("Rooms with bare walls are told of in one line that selects them all", len(bare317) == 1 and sorted(bare317[0].get("ids") or []) == ["r1", "r2"] and bare317[0]["text"].startswith("Den and Study have"), bare317)
fan317 = {**part317(0), "els": [{**e, "liner": "wood"} if e["kind"] == "room" else e for e in part317(0)["els"]]}
heat317 = lambda *codes: any("Heating" in x[0] for x in bim.missing(fan317, [{"code": c} for c in codes]))
check("A bath fan and a hood duct are not taken for heating", heat317("HV-EF-CEIL", "HV-RANGEVENT") and not heat317("HV-EF-CEIL", "HV-HEATPUMP"))
doc317b = pymupdf.open()
for i, t in enumerate(["LIVING", "NEW TILE FLOOR", "W/ ELEC. RADIANT HEAT", "KITCHEN/DINING", "ELEC PANELS"]):
    (pg317b if i else (pg317b := doc317b.new_page(width=900, height=600))).insert_text((80 + 150 * i, 100 + 60 * i), t, fontsize=9)
names317 = [n[0] for n in bimtrace.page(doc317b[0])[3]]
check("Notes on a plan are not taken for rooms", names317[:1] == ["Living"] and len(names317) == 2 and "itchen" in names317[1], names317)

# section 326: a restaurant's kitchen in the modeler
import restaurant as rest326
lib326 = {t["id"]: t for t in bim.library()["types"]}
same326 = [t["id"] for t in rest326.TYPES if t["id"] in lib326 and (lib326[t["id"]]["cost"], lib326[t["id"]].get("w")) != (t["cost"], t.get("w"))]
check("The modeler's kitchen items are the ones Make drawings prices", not same326 and sum(i.startswith("RS-") for i in lib326) >= 28 and lib326["RS-HOOD"]["long"] and lib326["RS-RANGE"]["cook"], same326)
js326 = open(os.path.join(os.path.dirname(os.path.abspath(bim.__file__)), "static", "modeler", "kitchen.js"), encoding="utf-8").read()
draw326 = {k: int(v) for k, v in re.findall(r"'(RS-[A-Z]+)': (\d+)", js326.split("\n")[3])}
check("Put a hood over it works its air out as Make drawings does", draw326 == {k: v[1] for k, v in rest326.DUTY.items()} and f"FANMAX = {rest326.FAN}" in js326 and f"BRINGBACK = {str(rest326.BACK).lstrip('0')}" in js326, draw326)
fit326 = lambda *items: bim.clean({"levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Level 2", "elev": 12}], "els": [
    {"id": f"o{i}", "kind": "wall", "type": "W-CMU8", "level": "L1", "a": a, "b": b, "phase": "old"} for i, (a, b) in enumerate(zip(box310(0, 0, 30, 20), box310(0, 0, 30, 20)[1:] + box310(0, 0, 30, 20)[:1]))] + [
    {"id": "p", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [15, 0], "b": [15, 20]}, {"id": "d", "kind": "door", "type": "D-HM-3070" if "D-HM-3070" in lib326 else next(i for i, t in lib326.items() if t["kind"] == "door" and t.get("w") == 3), "host": "p", "at": 10},
    {"id": "r1", "kind": "room", "level": "L1", "name": "Kitchen", "p": [5, 5]}, {"id": "r2", "kind": "room", "level": "L1", "name": "Restroom", "p": [25, 5]},
    *[{"id": f"i{n}", "kind": "item", "type": t, "level": "L1", "p": p, "rot": 0} for n, (t, p) in enumerate(items)]]})
says326 = lambda m, *codes: [x[0] for x in bim.missing(m, [{"code": c} for c in codes])]
line326 = fit326(("RS-RANGE", [5, 17]))
bare326, hood326 = says326(line326, "FS-ITEM"), says326(line326, "FS-ITEM", "HV-HOOD", "HV-EF-ROOF", "HV-MAU", "PL-GREASE-HM", "FS-SINK", "PL-GAS", "PL-WC")
check("A cook line without its hood, sinks, interceptor and gas is told so, and a kitchen fan is no heating", sum(k in x for x in bare326 for k in ("hood", "interceptor", "three-compartment", "hand sink", "Gas pipe", "restrooms", "Heating")) == 7
      and [x for x in hood326 if "hood" in x or "Gas" in x or "restrooms" in x] == [] and any("Heating" in x for x in hood326), (bare326, hood326))
told326 = lambda y: [w["text"] for w in bim.solve(fit326(("RS-PREP", [13.4, y])))["warnings"] if "way of a door" in w["text"]]
check("A sink in front of a door is told of, one beside it is not", len(told326(10)) == 1 and not told326(14), (told326(10), told326(14)))
kit326 = next(v for r, v in bim.library()["rooms"]["other"] if re.search(r, "Kitchen", re.I))
check("A commercial kitchen starts with washable finishes, a kitchenette does not", (kit326["floor"], kit326["walls"]) == ("FLR-QUARRY", "FRP") and next(v for r, v in bim.library()["rooms"]["other"] if re.search(r, "Kitchenette", re.I))["floor"] != "FLR-QUARRY", kit326)

# 333: walking through the building in 3D is in the window, and the window script loads once with names of its own
mod333 = os.path.join(os.path.dirname(os.path.abspath(bim.__file__)), "static", "modeler")
page333 = open(os.path.join(mod333, "index.html"), encoding="utf-8").read()
src333 = {f: open(os.path.join(mod333, f), encoding="utf-8").read() for f in os.listdir(mod333) if f.endswith(".js")}
tops333 = {f: set(re.findall(r"^(?:async )?(?:function\*?|const|let|class) ([A-Za-z_$][\w$]*)", s, re.M)) for f, s in src333.items()}
twice333 = [(f, n) for f in src333 if f != "walk.js" and f != "view3d.js" for n in tops333["walk.js"] & tops333[f]]
check("The walk script is loaded once, after the 3D view, with names no other script uses", page333.count("walk.js") == 1 and page333.index("view3d.js") < page333.index("walk.js") and not twice333, twice333)
check("The window has a Walk button and marks the walker on the plan", 'id="walk"' in src333["app.js"] and "walkMark()" in src333["app.js"])

# 334: a room taken out to the framing, and rooms left dark
sh334 = [{"id": f"w{i}", "kind": "wall", "type": "W-H-2X6" if "W-H-2X6" in lib326 else next(k for k, t in lib326.items() if t["kind"] == "wall" and t.get("ext") and "House" in t["name"]), "level": "L1", "a": a, "b": b, "height": 9, "phase": "old"} for i, (a, b) in enumerate((([0, 0], [24, 0]), ([24, 0], [24, 12]), ([24, 12], [0, 12]), ([0, 12], [0, 0])))]
in334 = next(k for k, t in lib326.items() if t["kind"] == "wall" and "partition" in t["name"].lower() and "House" in t["name"])
def gut334(part="old", **room):
    pw = {"id": "p", "kind": "wall", "type": in334, "level": "L1", "a": [12, 0], "b": [12, 12], "height": 9, **({"phase": part} if part else {})}
    return bim.clean({**bim.new_model("G"), "use": "house", "els": sh334 + [pw, {"id": "k", "kind": "room", "level": "L1", "name": "Kitchen", "p": [6, 6], "height": 9, "phase": "old", "floor": "FLR-LAM", "walls": "PNT-WALL-RES", **room},
        {"id": "b", "kind": "room", "level": "L1", "name": "Bedroom", "p": [18, 6], "height": 9, "phase": "old"},
        {"id": "l1", "kind": "item", "type": "I-TROFFER", "level": "L1", "p": [18, 6]}, {"id": "l2", "kind": "item", "type": "I-TROFFER", "level": "L1", "p": [6, 6], "phase": "demo"}]})
all334 = {"strip": ["floor", "ceiling", "walls"], "rebuild": ["board", "insul"], "redo": ["floor", "walls"]}
m334 = gut334(**all334); s334 = bim.solve(m334); q334 = s334["els"]["k"]["q"]
got334 = lambda m, s: {(l["code"], "removal" in l["how"]): l["qty"] for l in [{"code": c, "how": h, "qty": g["qty"]} for (k, c, h), g in _agg334(m, s).items()]}
def _agg334(m, s):
    keep = {}; bim.lines(m, s, track=keep); out = {}
    for i, L in keep.items():
        for lid, code, qty in L:
            out.setdefault((i, code, "removal" if code.startswith("DEMO") else ""), {"qty": 0})["qty"] += qty
    return out
line334 = got334(m334, s334)
check("A room taken out to the framing pays for its wall board, new board and insulation in the outside walls", abs(line334[("DEMO-PLASTER", True)] - q334["wall_area"]) < .1 and abs(line334[("DRY-WOOD", False)] - q334["wall_area"]) < .1
      and .6 * q334["wall_area"] < line334[("INS-BATT", False)] < .8 * q334["wall_area"] and ("DEMO-FLR", True) in line334 and ("DEMO-CLG", True) in line334, (line334, q334))
n334 = bim.solve(gut334(part=None, **all334))["els"]["k"]["q"]
check("A new wall round it has no old board to take off", abs(n334["wall_area"] - n334["wall_old"] - n334["patch_wall"]) < .1 and n334["patch_wall"] > 90, n334)
check("New board needs old board that came off", "rebuild" not in next(e for e in gut334(strip=["floor"], rebuild=["board"])["els"] if e["id"] == "k"))
check("A room whose light comes out is named while another has one", bim.unlit(m334, s334) == [["Lights in Kitchen", "Item tool, In every room"]], bim.unlit(m334, s334))
o334 = bim.clean(bim.start_building("office", 120, 60, 2)); so334 = bim.solve(o334, geometry=False)
check("Every room, corridor and stair of the starter office has light, about one for each 100 to 150 SF", bim.unlit(o334, so334) == [] and 100 < 120 * 60 * 2 / sum(e.get("type") == "I-TROFFER" for e in o334["els"]) < 150 and not so334["warnings"], (bim.unlit(o334, so334), so334["warnings"][:3]))

# 338: what finishes the rim of a flat roof, its drains, and roofs over entrances
def rim338(edge=None, glass=False, **kw):
    P = [[0, 0], [50, 0], [50, 40], [0, 40]]
    W = [{"id": f"w{i}", "kind": "wall", "type": "W-SF-ALUM" if glass and not i and "W-SF-ALUM" in lib326 else "W-CMU8" if "W-CMU8" in lib326 else next(k for k, t in lib326.items() if t["kind"] == "wall" and "Concrete block, 8 in" in t["name"]), "level": "L1", "a": P[i], "b": P[(i + 1) % 4], "roof": "r"} for i in range(4)]
    return bim.clean({**bim.new_model("R"), "els": W + [{"id": "in", "kind": "wall", "type": "W-STUD4", "level": "L1", "a": [20, .4], "b": [20, 39.6], "roof": "r"}, {"id": "r", "kind": "roof", "type": "R-TPO", "level": "L2", "poly": P, **({"edge": edge} if edge else {}), **kw}]})
def cost338(m):
    out = {}
    s = bim.solve(m)
    keep = {}
    bim.lines(m, s, track=keep)
    for _, code, q in keep.get("r", []):
        out[code] = round(out.get(code, 0) + q, 1)
    return s["els"], out
p0, c0 = cost338(rim338()); p1, c1 = cost338(rim338("parapet")); p2, c2 = cost338(rim338("metal")); p3, _ = cost338(rim338("parapet", rim=1.5))
check("A parapet carries the outside walls 3 ft past the roof, or as high as typed, and no inside wall", all(abs(p1[f"w{i}"]["z"][1] - p1["r"]["z"][1] - 3) < .01 for i in range(4)) and abs(p3["w0"]["z"][1] - p3["r"]["z"][1] - 1.5) < .01
      and abs(p1["in"]["z"][1] - p0["in"]["z"][1]) < .01 and p1["w0"]["q"]["area"] > p0["w0"]["q"]["area"] + 150, (p1["w0"]["z"], p1["r"]["z"], p1["in"]["z"]))
check("The roof stops inside it and is flashed up its face", p1["r"]["q"]["area"] < p0["r"]["q"]["area"] - 50 and abs(c1["COPING"] - c0["COPING"]) < .1 and 170 < c1["ROOF-BASEFL"] < 180, (c0, c1))
check("Edge metal takes the place of coping", "COPING" not in c2 and abs(c2["RF-GRAVSTOP"] - c0["COPING"]) < .1 and abs(c2["ROOF-NAILER"] - c0["COPING"]) < .1 and "ROOF-BASEFL" not in c2, c2)
check("A sloped roof takes no edge, and a wall with a height of its own is no parapet", "edge" not in next(e for e in rim338("parapet", shape="hip", pitch=4)["els"] if e["id"] == "r")
      and abs(bim.solve(bim.clean({**rim338("parapet"), "els": [{**e, "height": 9} if e["id"] == "w0" else e for e in rim338("parapet")["els"]]}))["els"]["w0"]["z"][1] - 10) < .01)
m338 = rim338(); said338 = lambda m, *c: [x[0] for x in bim.missing(m, [{"code": k} for k in c])]
check("A flat roof without drains is told so", any("Roof drains" in x for x in said338(m338, "ROOF-TPO")) and not any("Roof drains" in x for x in said338(m338, "ROOF-TPO", "PL-RD")))
col338 = lambda *more: bim.clean({**m338, "els": m338["els"] + [{"id": "c", "kind": "column", "type": "C-W10X33", "level": "L1", "p": [60, 10]}, *more]})
check("A column with nothing under it is told of", any("under 1 column" in x for x in said338(col338(), "PL-RD")) and not any("column" in x for x in said338(col338({"id": "f", "kind": "footing", "type": "G-PAD6", "level": "L1", "p": [60, 10], "offset": -1}), "PL-RD")))
check("Canopies and awnings are priced by their square feet, from existing prices", [lib326[k]["cost"][0][0] for k in ("I-CANOPY", "I-AWNING", "R-CANOPY", "I-ROOFDRAIN")] == ["CANOPY", "SP-AWNING", "PEMB-CANOPY", "PL-RD"] and lib326["I-CANOPY"]["cost"][0][2] == lib326["I-CANOPY"]["d"])

# 339: a motel: walkway posts and steps on the plan below, rooms without a door, wall units
P339 = [[0, 0], [26, 0], [26, 26], [0, 26]]
deck339 = [{"id": "f2", "kind": "floor", "type": "F-DECK", "level": "L2", "poly": [[0, -5], [26, -5], [26, 0], [0, 0]]}, {"id": "p1", "kind": "column", "type": "C-WOOD66", "level": "L2", "p": [1, -4.75], "offset": -10.5, "height": 9.75},
           {"id": "s1", "kind": "stair", "type": "S-WOOD", "level": "L2", "p": [-18, -2.5], "dir": 0, "offset": -10.5, "height": 10.5, "w": 4, "risers": 17}, {"id": "h1", "kind": "railing", "type": "H-WOOD42", "level": "L2", "stair": "s1", "side": "left"}]
W339 = [{"id": f"w{i}", "kind": "wall", "type": "W-WOOD6-FC", "level": "L1", "a": P339[i], "b": P339[(i + 1) % 4]} for i in range(4)]
m339 = bim.clean({**bim.new_model("M"), "els": [*W339, {"id": "wm", "kind": "wall", "type": "W-WOOD4", "level": "L1", "a": [13, 0], "b": [13, 26]}, {"id": "d1", "kind": "door", "type": "D-HM-3070", "host": "w0", "at": 4}, {"id": "ra", "kind": "room", "level": "L1", "name": "Guest room", "p": [6, 10]}, {"id": "rb", "kind": "room", "level": "L1", "name": "Closet", "p": [20, 10]}, *deck339]})
s339 = bim.solve(m339)
check("Posts, steps and their railing that hang from an upper deck are on the ground floor plan too", all(s339["els"][i].get("on") == ["L1", "L2"] for i in ("p1", "s1", "h1")) and not s339["els"]["f2"].get("on"), [s339["els"][i].get("on") for i in ("p1", "s1", "h1")])
check("A room no door leads to is named, and not once it has one", bim.shut(m339, s339) == [["Doors to Closet", "Door tool"]]
      and bim.shut(*(lambda m: (m, bim.solve(m)))(bim.clean({**m339, "els": m339["els"] + [{"id": "d2", "kind": "door", "type": "D-WD-3070", "host": "wm", "at": 8}]}))) == [], bim.shut(m339, s339))
check("The wall unit and the 42 in railing use prices that are there", lib326["I-PTAC"]["cost"] == [["HV-PTAC", "count", 1]] and lib326["H-WOOD42"]["cost"] == lib326["H-WOOD"]["cost"] and lib326["H-WOOD42"]["h"] == 3.5)

# 346: a ceiling that slopes with the roof over it
def nave346(shape="gable", vault=3.0, z=9.9, poly=None, **kw):
    P = [[0, 0], [60, 0], [60, 40], [0, 40]]
    W = [{"id": f"w{i}", "kind": "wall", "type": "W-WOOD6-FC", "level": "L1", "a": P[i], "b": P[(i + 1) % 4], "roof": "r"} for i in range(4)]
    return bim.clean({**bim.new_model("N"), "els": W + [{"id": "r", "kind": "roof", "type": "R-SHINGLE", "level": "L2", "poly": P, "shape": shape, "pitch": 6, **kw}, {"id": "a", "kind": "room", "level": "L1", "name": "Sanctuary", "p": [30, 20], "walls": "PNT-WALL"},
                                             {"id": "c", "kind": "ceiling", "type": "L-H-GWB", "level": "L1", "poly": poly or [[.5, .5], [59.5, .5], [59.5, 39.5], [.5, 39.5]], "z": z, **({"p": [30, 20]} if not poly else {}), **({"vault": vault} if vault else {})}]})
el346 = lambda m: (lambda s: (s["els"]["c"], s["els"]["a"], s))(bim.solve(m))
c1, r1, s1 = el346(nave346()); c0, r0, _ = el346(nave346(vault=None))
half = (max(p[1] for p in c1["plan"]["poly"]) - min(p[1] for p in c1["plan"]["poly"])) / 2
check("A ceiling under a gable rises to the ridge at the slope typed, and is counted along it", abs(c1["q"]["peak"] - 9.9 - half / 4) < .02 and abs(c1["q"]["area"] - c0["q"]["area"] * (1 + 1 / 16) ** .5) < .5 and len(c1["plan"]["tilt"]) == 2 and len(c1["plan"]["ridges"]) == 1, c1["q"])
b, d = 60 - 2 * (30 - (max(p[0] for p in c1["plan"]["poly"]) - min(p[0] for p in c1["plan"]["poly"])) / 2), 2 * half
check("The walls of its room are painted up to it, gable ends too", abs(r1["q"]["height"] - (9.9 + (2 * d * half / 8) / (2 * b + 2 * d))) < .05 and r1["q"]["wall_area"] > r0["q"]["wall_area"] + 100, (r1["q"]["height"], r0["q"]["height"]))
c2, _, _ = el346(nave346(vault=12)); check("It is never steeper than the roof", abs(c2["q"]["peak"] - 9.9 - half / 2) < .02, c2["q"]["peak"])
c3, _, _ = el346(nave346("hip")); check("Under a hip roof it slopes on four sides", len(c3["plan"]["tilt"]) == 4 and abs(c3["q"]["area"] - c1["q"]["area"]) < .5, len(c3["plan"]["tilt"]))
flat, _, sf = el346(nave346("flat", type="R-TPO")); check("Under a flat roof it stays flat and says so", "tilt" not in flat["plan"] and any("No sloped roof" in w["text"] for w in sf["warnings"]))
_, _, s4 = el346(nave346(z=13)); check("A ceiling higher than the roof's low side is told of, with the height that fits", any("into the roof at its low side" in w["text"] for w in s4["warnings"]) and not any("into the roof" in w["text"] for w in s1["warnings"]), [w["text"] for w in s4["warnings"]])
hall = [[.5, .5], [59.5, .5], [59.5, 39.5], [30, 39.5], [30, 15], [.5, 15]]
c5, _, _ = el346(nave346(poly=hall)); check("An L-shaped one is cut at the ridge and its corners", abs(c5["q"]["plan"] - bim.G.area(hall)) < .5 and abs(c5["q"]["area"] - c5["q"]["plan"] * (1 + 1 / 16) ** .5) < .5, (c5["q"]["plan"], abs(bim.G.area(hall))))
check("Rooms for the public in a wood building have their finishes", [next(v for k, v in bim.OTHER_ROOMS if not k or __import__("re").search(k, n, 2))["floor"] for n in ("Women", "Men's", "Sanctuary", "Gymnasium", "Development")] == ["FLR-PT", "FLR-PT", "FLR-CPT", "FLR-WOOD", "FLR-LVT"])

# 350: things that look like themselves, the rooms from inside, and what the estimate says is missing
import bimlook  # noqa: E402
L350 = {t["id"]: t for t in bim.library()["types"]}
bad350 = []
for t in L350.values():
    if not t.get("fig"):
        continue
    parts, edges, plan = bimlook.place(t["fig"], (10, 5), t["w"], t["d"], t["h"], 90, 2, t["color"])
    P = [c for x in parts for c in zip(x["m"][0::3], x["m"][1::3], x["m"][2::3])]
    reach = 1.75 if t["fig"] in ("desk", "stations", "table") else .1            # chairs stand outside the table
    if not parts or not plan or any(len(x["m"]) % 9 for x in parts) or len(edges) % 6 or min(p[2] for p in P) < 1.99 or max(p[2] for p in P) > 2 + t["h"] + .5 or any(
            abs(p[0] - 10) > t["d"] / 2 + reach or abs(p[1] - 5) > t["w"] / 2 + .1 for p in P):
        bad350.append(t["id"])
check("Every figure stands on its floor inside the size of its type, turned with it", sum("fig" in t for t in L350.values()) >= 55 and not bad350, bad350)
fx350 = bim.clean({**bim.new_model("X"), "els": [{"id": "i", "kind": "item", "type": "I-H-WC", "level": "L1", "p": [5, 5]}, {"id": "s", "kind": "item", "type": "I-H-WC", "level": "L1", "p": [9, 5], "w": .4}]})
sx350 = bim.solve(fx350)["els"]
check("A toilet is drawn with its bowl, and stays a box where it is made too small for one", len(sx350["i"]["plan"]["sym"]) == 3 and len(sx350["i"]["parts"]) > 1 and "sym" not in sx350["s"]["plan"] and len(sx350["s"]["parts"]) == 1)
check("Its count and price are what they were", sx350["i"]["q"]["count"] == 1 and sx350["i"]["q"]["width"] == 1.6)
own350 = bim.clean({**bim.new_model("X"), "types": [{**L350["FT-DESK"], "id": "my1", "name": "My desk", "fig": "desk"}, {**L350["FT-DESK"], "id": "my2", "name": "Odd", "fig": "castle"}], "els": []})["types"]
check("A type of your own keeps the figure, and an unknown one is dropped", [t.get("fig") for t in own350] == ["desk", None], own350)

h350 = bim.clean({**bim.start_building("house", 40, 28, 1)})
s350 = bim.solve(h350, geometry=False)
in350 = bimlook.lining(h350, s350, bim.types_of(h350))
flat350 = lambda want: sum(bim.G.mesh_area(m) for c, m, _ in in350 if c in want)
rooms350 = [(e, s350["els"][e["id"]]["q"]) for e in h350["els"] if e["kind"] == "room"]
check("The floors seen inside are the floors of the rooms", abs(flat350(set(bimlook.FLOORS.values())) - sum(q["area"] for e, q in rooms350 if e.get("floor"))) < 2, (flat350(set(bimlook.FLOORS.values())), sum(q["area"] for _, q in rooms350)))
paint350, wall350 = flat350(set(bimlook.WALLS.values())), sum(q["wall_area"] for e, q in rooms350 if e.get("walls"))
check("The paint seen inside is the paint counted, less the trim round doors and windows", .93 * wall350 < paint350 <= wall350 * 1.01, (paint350, wall350))
check("A room without finishes shows none", not bimlook.lining(b350 := bim.clean({**h350, "els": [{k: v for k, v in e.items() if k not in ("floor", "walls", "ceiling", "base_f")} for e in h350["els"] if e["kind"] in ("wall", "room") and e["id"]]}),
      bim.solve(b350, geometry=False), {k: {**t, "layers": [], "ext": False} for k, t in bim.types_of(b350).items()})[1:], "one color of corner lines at most")

rt350 = lambda shape, pitch=None: [w["text"] for w in bim.solve(bim.clean({**bim.new_model("R"), "els": [{"id": "r", "kind": "roof", "type": "R-TPO", "level": "L2", "poly": [[0, 0], [60, 0], [60, 40], [0, 40]], "shape": shape, **({"pitch": pitch} if pitch else {})},
                                                                        {"id": "u", "kind": "item", "type": "I-RTU", "level": "L2", "p": [30, 10], "z": .6}]}))["warnings"] if "slopes" in w["text"]]
check("A rooftop unit on a steep roof is named, on a flat or a nearly flat one it is not", len(rt350("gable", 6)) == 1 and "6 in 12" in rt350("gable", 6)[0] and not rt350("flat") and not rt350("gable", 1), rt350("gable", 6))
w350 = {**bim.new_model("W"), "els": [{"id": f"w{i}", "kind": "wall", "type": "W-BRICK-CMU", "level": "L1", "a": a, "b": b} for i, (a, b) in enumerate((((0, 0), (40, 0)), ((40, 0), (40, 30)), ((40, 30), (0, 30)), ((0, 30), (0, 0))))]}
miss350 = lambda *t: [x[0] for x in bim.missing(bim.clean({**w350, "els": w350["els"] + [{"id": f"i{n}", "kind": "item", "type": k, "level": "L1", "p": [5 + 4 * n, 5]} for n, k in enumerate(t)]}), [{"code": c[0]} for k in t for c in L350[k]["cost"]])]
check("Sinks without a water heater are named", "Water heater" in miss350("I-LAV") and "Water heater" not in miss350("I-LAV", "I-WH") and "Water heater" not in miss350("I-RECEP"), miss350("I-LAV"))
r350 = web.post("/api/modeler/lining", json={"model": h350}).get_json()
check("The window gets the rooms from inside", len(r350.get("parts") or []) == len(in350) and all(set(x) == {"c", "tri", "line"} for x in r350["parts"]), list(r350))
aids350 = open(os.path.join(os.path.dirname(bim.__file__), "static", "modeler", "aids.js"), encoding="utf-8").read()
ids350 = set(re.findall(r"'((?:I|RS)-[A-Z0-9-]+)'", next(x for x in aids350.split("\n") if x.startswith("const LACKS"))))
check("Every item the list of missing things opens is in the library", ids350 and ids350 <= set(L350), ids350 - set(L350))

# 358: a gas station: a canopy over the drive, fuel pumps, and restrooms at one click
E358 = [{"id": "p", "kind": "shape", "form": "pull", "type": "Z-PAVE", "level": "L1", "poly": [[0, 0], [60, 0], [60, 60], [0, 60]], "h": .5, "z": -.5}, {"id": "k", "kind": "roof", "type": "R-CANOPY", "level": "L2", "offset": 3, "poly": [[10, 10], [50, 10], [50, 34], [10, 34]]},
        *({"id": i, "kind": "column", "type": "C-W10X33", "level": "L1", "p": p, **more} for i, p, more in (("in", [20, 22], {}), ("out", [55, 50], {}), ("own", [40, 22], {"height": 9}))),
        {"id": "f", "kind": "item", "type": "I-FUELPUMP", "level": "L1", "p": [20, 22]}, {"id": "t", "kind": "item", "type": "I-FUELTANK", "level": "L1", "p": [80, 20], "rot": 90}]
m358 = bim.clean({**bim.new_model("Fuel"), "els": E358})
s358 = bim.solve(m358)["els"]
up358 = m358["levels"][1]["elev"]
check("The columns of a canopy end at its underside, others at the next level, and a typed height stays", [round(s358[i]["z"][1], 3) for i in ("in", "out", "own")] == [up358 + 3, up358, 9], [s358[i]["z"] for i in ("in", "out", "own")])
check("A fuel pump and a tank have their figures on the lot, and count one each", all(s358[i]["plan"].get("sym") and s358[i]["q"]["count"] == 1 for i in ("f", "t")) and abs(max(p[1] for _, r in s358["t"]["plan"]["sym"] for p in r) - 31) < .01)
miss358 = lambda *codes: [x[0] for x in bim.missing(bim.clean({**w350, "els": w350["els"] + [{"id": "r", "kind": "room", "level": "L1", "p": [20, 15], "name": "Sales"}]}), [{"code": c} for c in codes])]
check("Pumps without tank, pipe and gauge are named", len([x for x in miss358("FUEL-DISP") if re.search("fuel|tank", x, re.I)]) == 3 and not any(re.search("fuel|tank", x, re.I) for x in miss358()) and not any(re.search("fuel|tank", x, re.I) for x in miss358("FUEL-DISP", "FUEL-TANKAG", "FUEL-PIPE", "FUEL-LEAK")), miss358("FUEL-DISP"))
check("Exit signs are named in a building for the public", "Exit signs and emergency lights" in miss358() and "Exit signs and emergency lights" not in miss358("LT-EXIT"))
import bimsheets as sheets358  # noqa: E402
pdf358 = __import__("pymupdf").open("pdf", sheets358.pdf(m358, {"name": "Fuel"}, "tabloid"))
check("The site plan prints with them", "Fuel pump on an island" in " ".join(p.get_text() for p in pdf358))
js358 = open(os.path.join(os.path.dirname(bim.__file__), "static", "modeler", "restroom.js"), encoding="utf-8").read()
ids358 = set(re.findall(r"'(I-[A-Z0-9-]+)'", js358))
check("Everything the restroom button places is in the library", {"I-WC", "I-LAV", "I-TOILACC", "I-WCSTALL-ACC", "I-URINAL"} <= ids358 <= set(L350), ids358 - set(L350))
need358 = {k: float(v) for k, v in re.findall(r"(\w+): ([\d.]+)[,}]", js358.split("const NEED")[1].split("\n")[0].replace(" }", "}"))}
check("Its distances are the ones the wheelchair list asks for", need358["turn"] * 2 >= bimaccess.TURN and need358["stall"] - .18 >= bimaccess.WC_WIDE and "clear: [5, 4.67]" in js358 and bimaccess.WC_WIDE == 5 and bimaccess.WC_DEEP <= 4.67, need358)

print(f"\n{'ALL PASSED' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
sys.exit(1 if FAILS else 0)
