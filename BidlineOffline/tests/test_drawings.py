"""Generated drawing sets: the layouts, the sheets, what is learned and its removal, and the web routes.
Run: python tests/test_drawings.py"""
import io, math, os, re, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_drawings_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import bim, drawair, drawclear, drawgen, drawlearn, drawmep, drawroof, drawsheets, drawsite, fitout, server, store  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


INFO = {"project": "Test house", "lines": ["Sample town"], "draft": True}
want = drawlearn.sizes()

# ---- what a description asks for
b, cannot = drawgen.read_brief("4 bed, 3 bath brick house, 1,900 sf, 2-car garage, hip roof")
check("A description is read", (b.get("beds"), b.get("baths"), b.get("sf"), b.get("garage"), b.get("roof"), b.get("walls")) == (4, 3, 1900, 2, "hip", "brick"), b)
check("What it cannot draw yet is named", drawgen.read_brief("three-story house")[1] == ["more than two stories"])
check("Two stories are read from the description", [drawgen.read_brief(t)[0].get("stories") for t in ("4 bed two-story house", "2 story, 3 bed", "3 bed ranch house", "3 bed house")] == [2, 2, 1, None])
ask = [drawgen.read_brief(t)[0] for t in ("two-story house with a basement", "two-story, 1-car garage, bonus room over the garage", "2 story house with a room above the garage", "two-story house, no basement")]
check("A basement and rooms over the garage are read", [(bool(a.get("basement")), bool(a.get("over")), a.get("garage")) for a in ask] == [(True, False, None), (False, True, 1), (False, True, 1), (False, False, None)], ask)

# ---- every kind of house: rooms, windows, a way in that crosses no one else's room
bad, n = [], 0
for beds in range(1, 6):
    for baths in (1, 2, 3):
        for garage in (0, 1, 2):
            for seed in (0, 2):
                brief = drawgen.clean_brief({"beds": beds, "baths": baths, "garage": garage, "seed": seed, "mirror": bool(seed)})
                m, i = drawgen.build(brief, want)
                n += 1
                bad += [(beds, baths, garage, seed, t) for ok, t in drawgen.checks(m) if not ok]
                names = [e["name"] for e in m["els"] if e["kind"] == "room"]
                if sum(bool(re.match(r"Bedroom|Primary bed", x)) for x in names) != beds or ("Garage" in names) != bool(garage):
                    bad.append((beds, baths, garage, seed, names))
check(f"All {n} houses hold their rooms and pass the checks", not bad, bad[:3])

m, i = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2}), want)
E = {e["id"]: e for e in m["els"]}
sol = bim.solve(m, geometry=False)
hall = next(s for s in sol["spaces"] if s["room"] and E[s["room"]]["name"] == "Hall")
bed3 = next(s for s in sol["spaces"] if s["room"] and E[s["room"]]["name"] == "Bedroom 3")
shared = {o for o in hall["open"] if E[o]["kind"] == "door"} & set(bed3["open"])
check("Bedroom 3 opens to the hall", len(shared) == 1)
cut = bim.clean({**m, "els": [e for e in m["els"] if e["id"] not in shared]})
check("A bedroom with no door to the hall is caught", any(not ok and "Bedroom 3" in t for ok, t in drawgen.checks(cut)))
_, big = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "sf": 1800}), want)
check("The floor area asked for is met within 8%", abs(big["heated"] / 1800 - 1) < .08, big["heated"])

# ---- two stories around a stair
bad, n = [], 0
for beds in (2, 3, 4, 5):
    for baths in (1, 2, 3):
        for garage in (0, 1, 2):
            for sf in ("", 1900, 3100):
                n += 1
                brief = drawgen.clean_brief({"stories": 2, "beds": beds, "baths": baths, "garage": garage, "sf": sf, "seed": n % 4, "mirror": n % 2, "walls": ("siding", "brick", "vinyl")[n % 3], "roof": ("gable", "hip")[n // 2 % 2]})
                h, k = drawgen.build(brief, want)
                bad += [(beds, baths, garage, sf, t) for ok, t in drawgen.checks(h) if not ok]
                names = [e["name"] for e in h["els"] if e["kind"] == "room"]
                if sum(bool(re.match(r"Bedroom|Primary bed", x)) for x in names) != beds or sum(bool(re.match(r"Bath", x)) for x in names) != baths or ("Garage" in names) != bool(garage):
                    bad.append((beds, baths, garage, sf, names))
                if sf and abs(k["heated"] / sf - 1) > .08:
                    bad.append((beds, baths, garage, sf, k["heated"]))
check(f"All {n} two-story houses hold their rooms and pass the checks", not bad, bad[:3])
m2, i2 = drawgen.build(drawgen.clean_brief({"stories": 2, "beds": 4, "baths": 2, "garage": 2}), want)
s2 = bim.solve(m2, geometry=False)
st = next(r for r in s2["els"].values() if r["kind"] == "stair")
check("The stair climbs one floor in risers and treads a house allows", abs(st["q"]["height"] - m2["levels"][1]["elev"]) < .01 and st["q"]["riser_in"] <= 7.75 and st["q"]["tread_in"] >= 10, st["q"])
check("Headroom over the stair is 6'-8\" or more", drawgen.headroom(m2, s2, next(e["id"] for e in m2["els"] if e["kind"] == "stair")) >= 6.665)
low = bim.clean({**m2, "els": [{**e, "holes": [[[x, y + (1.5 if y < 12 else 0)] for x, y in h] for h in e["holes"]]} if e.get("holes") else e for e in m2["els"]]})
check("An opening too short for headroom is caught", any(not ok and "Headroom" in t for ok, t in drawgen.checks(low)))
gone = bim.clean({**m2, "els": [e for e in m2["els"] if e["kind"] != "stair"]})
check("Bedrooms upstairs with no stair to them are caught", any(not ok and "Bedroom 3" in t for ok, t in drawgen.checks(gone)))
up = {e["number"] for e in m2["els"] if e["kind"] == "room" and e["level"] == "L2"}
check("Rooms upstairs are numbered from 201", min(up) == "201" and all(x[0] == "2" for x in up))
stack = {lv: sorted((round(w["a"][0], 2), round(w["b"][0], 2)) for w in m2["els"] if w["kind"] == "wall" and w["type"] == drawgen.INN and w["level"] == lv and w["a"][0] == w["b"][0] and abs(w["b"][1] - w["a"][1]) > 25) for lv in ("L1", "L2")}
check("The hall walls stand over each other", stack["L1"] == stack["L2"] and len(stack["L1"]) == 2, stack)
kinds = lambda lv: {t: sum(e["kind"] == "item" and e["type"] == t and e["level"] == lv for e in m2["els"]) for t in ("DG-SMOKE", "DG-SMCO", "DG-SW")}
check("Alarms on both floors, one in every bedroom", kinds("L2")["DG-SMOKE"] == 4 and kinds("L1")["DG-SMCO"] == kinds("L2")["DG-SMCO"] == 1)
p2, r2 = drawsheets.pdf(m2, drawlearn.habits(), INFO, {})
D2 = pymupdf.open("pdf", p2)
F2 = {q["no"]: re.sub(r"\s+", " ", D2[j].get_text()) for j, q in enumerate(r2["sheets"])}
check("Twenty-seven sheets, with both floors", [q["no"] for q in r2["sheets"]] == ["G-001", "G-002", "C-101", "C-102", "A-101", "A-102", "A-103", "A-201", "A-301", "A-302", "A-401", "A-501", "A-502", "A-601", "A-602", "S-101", "S-102", "S-103", "E-101", "E-102", "E-601", "P-101", "P-102", "P-601", "M-101", "M-102", "M-601"], list(F2))
check("Every two-story sheet is marked not for construction", all("NOT FOR CONSTRUCTION" in t for t in F2.values()))
check("Each plan holds its own rooms and the stair", all(x in F2["A-101"] for x in ("LIVING ROOM", "KITCHEN AND DINING", "UP 17 R")) and "BEDROOM" not in F2["A-101"] and all(x in F2["A-102"] for x in ("PRIMARY BEDROOM", "BEDROOM 4", "DN 17 R")) and "KITCHEN" not in F2["A-102"])
check("The sections name rooms of both floors", all(x in F2["A-301"] for x in ("STAIR HALL", "PRIMARY BEDROOM", "Section up the stair", "Section from side to side", "Second floor")))
B2 = drawsheets.Building(m2)
got = sum(math.prod((B2.box_on(l)[2] - B2.box_on(l)[0], B2.box_on(l)[3] - B2.box_on(l)[1])) for l in B2.floors[1:]) * 2
check("The cover's floor area is the one laid out", f"{i2['heated']:,}" in F2["G-001"] and abs(got - i2["heated"]) < 3, (i2["heated"], got))
seen = sum(sum(B2.R[j]["kind"] == "window" and abs(V.f(drawsheets.np.array([[*B2.R[j]["plan"]["u"], 0.0]]))[0][0]) > .9 and (V.who == V.name.index(j)).sum() * V.RES ** 2 > .5 * B2.R[j]["q"]["width"] * B2.R[j]["q"]["height"] for j in V.name) for V in (drawsheets.Look(B2, a, keep=lambda j, r: j in B2.ext or r["kind"] in ("window", "door", "roof")) for a in ("+y", "-y", "+x", "-x")))
check("The four elevations show every window once", seen == sum(e["kind"] == "window" for e in m2["els"]), seen)

# ---- framing plan, basement, rooms over the garage
FT = lambda v: int(v.split("'")[0]) + (int(re.search(r"-(\d+)", v).group(1)) + (.5 if "1/2" in v else 0)) / 12
check("The framing plan says its sizes are placeholders", all(x in F2["S-102"] for x in ("PLACEHOLDER SIZES", "No load was calculated", "J1", "STAIR OPENING", "NOT FOR CONSTRUCTION")))
spans = [FT(v) for v in re.findall(r"span (\d+'-\d+(?: 1/2)?\")", F2["S-102"])]
check("Joists span no more than 20 ft between supports", spans and max(spans) <= 20, spans)
bad, n = [], 0
for beds in range(2, 6):
    for gar, over in ((0, False), (1, True), (2, True), (2, False)):
        for base in (False, True):
            if not (base or over):
                continue
            q = drawgen.clean_brief({"stories": 2, "beds": beds, "baths": 2, "garage": gar, "basement": base, "over": over, "roof": ("gable", "hip")[beds % 2], "walls": ("siding", "brick")[gar % 2], "mirror": beds > 3})
            mm, ii = drawgen.build(q, want)
            n += 1
            sol = bim.solve(mm, geometry=False)
            names = {e["name"] for e in mm["els"] if e["kind"] == "room"}
            no = [t for ok, t in drawgen.checks(mm, sol, q) if not ok]
            if no or base != ("Basement" in names) or over != ("Bonus room" in names):
                bad.append((beds, gar, over, base, no[:2]))
check(f"All {n} houses with a basement or rooms over the garage pass the checks", not bad, bad[:3])
q3 = drawgen.clean_brief({"stories": 2, "beds": 4, "baths": 2, "garage": 2, "basement": True, "over": True})
m3, i3 = drawgen.build(q3, want)
s3 = bim.solve(m3, geometry=False)
blind = bim.clean({**m3, "els": [e for e in m3["els"] if e.get("type") != "DG-N-3040"]})
check("A basement with no way out by a window is caught", any(not ok and "basement has no window" in t for ok, t in drawgen.checks(blind)))
shut = bim.clean({**m3, "els": [e for e in m3["els"] if e.get("type") != "DG-S-BASE"]})
check("A basement with no stair is caught", any(not ok and "Basement" in t for ok, t in drawgen.checks(shut)))
check("Both stairs keep the headroom", all(drawgen.headroom(m3, s3, i) >= 6.665 for i, x in s3["els"].items() if x["kind"] == "stair" and x["type"] in ("DG-S-HOUSE", "DG-S-BASE")))
p3, r3 = drawsheets.pdf(m3, drawlearn.habits(), INFO, {})
D3 = pymupdf.open("pdf", p3)
F3 = {q["no"]: re.sub(r"\s+", " ", D3[j].get_text()) for j, q in enumerate(r3["sheets"])}
check("Thirty-two sheets with a basement", [q["no"] for q in r3["sheets"]] == ["G-001", "G-002", "C-101", "C-102", "A-100", "A-101", "A-102", "A-103", "A-201", "A-301", "A-302", "A-401", "A-501", "A-502", "A-601", "A-602", "S-101", "S-102", "S-103", "S-104", "E-100", "E-101", "E-102", "E-601", "P-100", "P-101", "P-102", "P-601", "M-100", "M-101", "M-102", "M-601"], list(F3))
check("Every one of them is marked not for construction", all("NOT FOR CONSTRUCTION" in t for t in F3.values()))
check("Both framing plans say their sizes are placeholders", all("PLACEHOLDER SIZES" in F3[x] for x in ("S-102", "S-103")))
check("Beams and columns are on the framing plans", "W10x22" in F3["S-102"] and "Columns, 3" in F3["S-102"] and "W12x26" in F3["S-103"])
check("The basement and garage rooms are on their plans", all(x in F3["A-100"] for x in ("BASEMENT", "UP 15 R")) and all(x in F3["A-102"] for x in ("BONUS ROOM", "STUDY", "PASSAGE")) and "DN 15 R" in F3["A-101"])
check("No text runs off these sheets", all(0 < w[0] and w[2] < p.rect.width and 0 < w[1] and w[3] < p.rect.height for p in D3 for w in p.get_text("words")))
_, r4 = drawsheets.pdf(m3, drawlearn.habits(), INFO, {"off": ["framing", "roofframe", "site", "grading"]})
check("The framing plans can be left out", [q["no"] for q in r4["sheets"] if q["no"][0] in "SC"] == ["S-101"])

# ---- basements under one-story houses, finished ones and ones that open to the back
ask = [drawgen.clean_brief(drawgen.read_brief(t)[0]) for t in ("ranch, 3 bedrooms, basement", "ranch with a finished basement", "two-story house, unfinished walk-out basement", "3 bed ranch, finished walkout basement", "house with a bedroom in the basement", "ranch, no basement")]
check("Finished and walk-out basements are read", [(a["basement"], a["finish"], a["walkout"]) for a in ask] == [(True, False, False), (True, True, False), (True, False, True), (True, True, True), (True, True, False), (False, False, False)], ask)
check("Finished or walk-out means nothing without a basement", not any(drawgen.clean_brief({"finish": True, "walkout": True})[k] for k in ("basement", "finish", "walkout")))
bad, n = [], 0
for q in [{"beds": b, "garage": g, "finish": f, "walkout": w, "mirror": b == 2, "roof": ("gable", "hip")[b % 2]} for b, g in ((2, 0), (3, 2)) for f in (False, True) for w in (False, True)] + [{"stories": 2, "beds": 4, "baths": 3, "garage": 2, "finish": f, "walkout": w} for f, w in ((True, False), (False, True), (True, True))]:
    q = drawgen.clean_brief({"baths": 2, "basement": True, **q})
    mm, ii = drawgen.build(q, want)
    sol = bim.solve(mm, geometry=False)
    kinds = [e.get("type") for e in mm["els"]]
    names = {e["name"] for e in mm["els"] if e["kind"] == "room"}
    amount = {}
    for x in bim.lines(mm, sol):
        amount[x["code"]] = amount.get(x["code"], 0) + x["qty"]
    n += 1
    no = [t for ok, t in drawgen.checks(mm, sol, q) if not ok]
    f, w = q["finish"], q["walkout"]
    if (no or sol["mep"].get("open") or ("Basement bedroom" in names) != f or ("Recreation room" in names) != f or kinds.count("DG-EJECT") != f or kinds.count("DG-MINI") != 2 * f or kinds.count("DG-MINO") != 2 * f
            or round(amount.get("HV-MINISPLIT", 0)) != 2 * f or round(amount.get("PL-SUMP", 0)) != f + (not w) or (amount.get("DRY-SOFFIT", 0) > 10) != f or kinds.count("DG-PATIO") != w or round(amount.get("DOOR-PATIO", 0)) != w or round(amount.get("WD-DECK", 0)) != 120 * w or kinds.count("DG-WELL") != (not w)):
        bad.append((q["stories"], q["beds"], f, w, no[:2]))
check(f"All {n} houses with these basements pass the checks, with their parts in the estimate", not bad, bad[:3])
q5 = drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2, "basement": True, "finish": True, "walkout": True})
m5, i5 = drawgen.build(q5, want)
p5, r5 = drawsheets.pdf(m5, drawlearn.habits(), INFO, {})
D5 = pymupdf.open("pdf", p5)
F5 = {q["no"]: re.sub(r"\s+", " ", D5[j].get_text()) for j, q in enumerate(r5["sheets"])}
check("Twenty-seven sheets for one story and a basement", list(F5) == ["G-001", "G-002", "C-101", "C-102", "A-100", "A-101", "A-102", "A-201", "A-301", "A-302", "A-401", "A-501", "A-502", "A-601", "A-602", "S-101", "S-102", "S-103", "E-100", "E-101", "E-601", "P-100", "P-101", "P-601", "M-100", "M-101", "M-601"], list(F5))
check("Every one of those is marked not for construction", all("NOT FOR CONSTRUCTION" in t for t in F5.values()))
check("The finished rooms, the deck and the pump are on their sheets", all(x in F5["A-100"] for x in ("RECREATION ROOM", "BASEMENT BEDROOM", "BASEMENT BATH")) and "DECK" in F5["A-101"] and "Sewage pump" in F5["P-100"] and "WU-2" in F5["M-100"] and "Bath heater" in F5["E-601"] and "unfinished" not in F5["G-001"] + F5["A-100"])
check("The site sheet says that the ground falls", "falls to the back" in F5["C-101"] and "flat ground" not in F5["C-101"])
check("No text runs off those sheets", all(0 < w[0] and w[2] < p.rect.width and 0 < w[1] and w[3] < p.rect.height for p in D5 for w in p.get_text("words")))
import finish
def told(m, **k):
    """What Finish the estimate starts from when these floors were sent to the estimate."""
    f = bim.storeys(m, bim.solve(m, geometry=False))
    got = finish.measured({"id": "none", "sheets": [], "bim_sent": {"model": {"floors": f, "windows": 1}}}, "house")
    return round(got["floor_sf"]["value"]), round(got["ground_sf"]["value"]), finish.base_of({"id": "none", "sheets": [], "bim_sent": {"model": {"floors": f}}})
a, b = told(m5), told(m3)
done = sum(x["q"]["area"] for i, x in bim.solve(m5, geometry=False)["els"].items() if x["kind"] == "room" and next(e for e in m5["els"] if e["id"] == i)["name"] in ("Recreation room", "Basement bedroom", "Basement bath"))
check("Finish the estimate counts the finished rooms of a basement, not its bare part or the deck", i5["heated"] + done < a[0] < i5["heated"] + done * 1.2 and abs(a[1] - i5["size"][0] * i5["size"][1]) < 60 and a[2] == "basement", (a, i5["heated"], done, i5["size"]))
check("An unfinished basement is no finished floor", b[0] < 1.05 * i3["heated"] and b[2] == "basement", (b, i3["heated"]))
B5 = drawsheets.Building(m5)
check("The ground falls a story from front to back", B5.falls and 7.5 < B5.ground(0) - B5.ground(B5.box[3]) < 8.5)
check("A line is cut where it goes into sloping ground", [tuple(round(v, 2) for v in p) for p in drawsheets._above((0, 1), (10, 1), lambda u: u / 5)[0]] == [(0, 1), (5, 1)])

# ---- roof framing plan and site plan
def bare(B, i, p, step=1.5):
    """Places of a roof more than 24 in from every truss and jack."""
    poly = B.R[i]["plan"]["poly"]
    x0, y0, x1, y1 = (f(q[j] for q in poly) for f, j in ((min, 0), (min, 1), (max, 0), (max, 1)))
    def off(c, t):
        a, d = t["a"], (t["b"][0] - t["a"][0], t["b"][1] - t["a"][1])
        L = math.hypot(*d)
        u = ((c[0] - a[0]) * d[0] + (c[1] - a[1]) * d[1]) / L ** 2
        return abs(d[0] * (a[1] - c[1]) - (a[0] - c[0]) * d[1]) / L if -.05 <= u <= 1.05 else 99
    at = [(x0 + .3 + a * step, y0 + .3 + b * step) for a in range(int((x1 - x0) / step)) for b in range(int((y1 - y0) / step))]
    return [c for c in at if bim.G.inside(c, poly) and min(off(c, t) for t in p["sticks"]) > 2.05]


SITE = lambda M, t: [e for e in M["els"] if e.get("type") == "DG-SITE-" + t]
bad, n = [], 0
for q in ({"beds": 2, "roof": "gable", "garage": 0}, {"beds": 3, "roof": "hip", "garage": 2, "mirror": True}, {"stories": 2, "beds": 4, "garage": 2, "roof": "hip", "over": True}, {"stories": 2, "beds": 3, "garage": 1, "roof": "gable", "basement": True}):
    mm, _ = drawgen.build(drawgen.clean_brief(q), want)
    B, n = drawsheets.Building(mm), n + 1
    P = drawroof.plans(B)
    if not P or None in P.values() or any(bare(B, i, p) for i, p in P.items()):
        bad.append(("a bare place on the roof", q))
    if sum(r[3] for r in drawroof.rows(B)) != sum(len(p["sticks"]) for p in P.values()):
        bad.append(("the schedule", q))
    f = drawsite.facts(mm["els"], B.T, B.sol["els"], [z["poly"] for z in B.sol["shells"] if z["level"] == B.main[0]["id"]])
    lawn = sum(B.sol["els"][e["id"]]["q"]["area"] for e in SITE(mm, "LAWN"))
    steps = sum(abs(bim.G.area(r["plan"]["poly"])) for r in B.sol["els"].values() if r.get("type") in ("DG-STOOP", "DG-S-OUT"))
    if abs(lawn + f["paved"] + f["foot"] + steps - f["area"]) > 2:
        bad.append(("the areas of the lot", q))
    if len(SITE(mm, "WATER")) != 1 or len(SITE(mm, "SEWER")) != 1:
        bad.append(("the lines to the street", q))
check(f"{n} houses: no place on a roof is more than 24 in from a truss, the schedule counts every one, and the lot adds up", not bad, bad)
L3 = {}
for l in bim.lines(m3, s3):
    L3[l["code"]] = L3.get(l["code"], 0) + l["qty"]
check("The estimate holds the framing and the site", all(L3.get(c, 0) > 0 for c in ("WD-TRUSS", "WD-HEADER", "WD-HARDWARE", "ROOF-RIDGE", "PAVE-HMA", "CONC-WALK", "TOPSOIL-SEED", "WATER-SVC", "SAN-LATERAL")), L3)
check("The roof framing sheet shows the amounts of the estimate", all(f"{L3[c]:,.0f}" in F3["S-104"] and c in F3["S-104"] for c in ("WD-TRUSS", "WD-SHEATH-ROOF", "WD-HARDWARE", "ROOF-RIDGE", "WD-HEADER")), {c: L3.get(c) for c in ("WD-TRUSS", "WD-SHEATH-ROOF", "WD-HARDWARE", "ROOF-RIDGE", "WD-HEADER")})
flat3 = bim.clean({**m3, "els": [e for e in m3["els"] if not str(e.get("type") or "").startswith("DG-SITE-")]})
check("Finish the estimate does not take the lawn for a floor", bim.storeys(m3, s3) == bim.storeys(flat3, bim.solve(flat3, geometry=False)))
site3 = drawsite.priced(drawsheets.Building(m3))
check("The site plan shows the amounts of the estimate", len(site3) >= 7 and all(c in F3["C-101"] and v in F3["C-101"] for _, c, v, _ in site3), site3)
T3 = bim.types_of(m3)
on = {w["id"]: T3[w["type"]] for w in m3["els"] if w["kind"] == "wall"}
outs = sum(e["kind"] in ("window", "door") and bool(on[e["host"]].get("ext")) and "CONC" not in on[e["host"]]["id"] and not e["type"].startswith("D-WD-") for e in m3["els"])
check("A header is counted for every window and outside door of a wood wall", L3["WD-HEADER"] == outs, (L3["WD-HEADER"], outs))
check("The site plan says the lot is assumed", "ASSUMED LOT, NO SURVEY" in F3["C-101"] and "STREET" in F3["C-101"])
rd = drawgen.read_brief("3 bed 2 bath house on an 80 x 140 ft lot, 30 ft front setback and 12 ft side yard")
rd = drawgen.clean_brief(rd.get("brief", rd) if isinstance(rd, dict) else rd[0])
check("The lot and the setbacks are read from the description", (rd["lot_w"], rd["lot_d"], rd["yard_front"], rd["yard_side"], rd["yard_rear"]) == (80, 140, 30, 12, 30), rd)
mr, _ = drawgen.build(rd, want)
BR = drawsheets.Building(mr)
fr = drawsite.facts(mr["els"], BR.T, BR.sol["els"], [z["poly"] for z in BR.sol["shells"] if z["level"] == BR.main[0]["id"]])
check("The house stands on that lot behind its setbacks", abs(fr["area"] - 80 * 140) < 1 and abs(fr["has"]["front"] - 30) < .1 and min(fr["has"]["left"], fr["has"]["right"]) >= 11.95, fr)
try:
    drawgen.build(drawgen.clean_brief({"beds": 4, "lot_w": 40, "lot_d": 60}), want)
    small = ""
except drawgen.DrawError as e:
    small = str(e)
check("A lot that is too small gets a message", "needs a lot at least" in small, small)
tight = bim.clean({**mr, "types": [{**t, "w": 60} if t["id"] == "DG-SITE-LAWN" else t for t in mr["types"]]})
check("A yard under its setback is caught", any(not ok and "front yard" in t for ok, t in drawgen.checks(tight)))
mn, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "site": False}), want)
check("No site is drawn or counted when it is turned off", not any(str(e.get("type")).startswith("DG-SITE-") for e in mn["els"]) and not {l["code"] for l in bim.lines(mn, bim.solve(mn, geometry=False))} & {"PAVE-HMA", "TOPSOIL-SEED", "WATER-SVC", "SAN-LATERAL"})

# ---- the ground: heights, walls beside a walk-out, drains
import json  # noqa: E402
import drawgrade  # noqa: E402
W = {"beds": 3, "baths": 2, "garage": 2, "basement": True, "walkout": True}
SURVEY = {"lot_w": 110, "lot_d": 130, "h_fl": 214.6, "h_fr": 213.1, "h_bl": 205.2, "h_br": 203.8, "k_fl": 213.4, "k_fr": 212.6, "k_bl": 209.9, "k_br": 208.4}
check("Retaining walls are read from the description", [drawgen.read_brief(t)[0].get("wings") for t in ("ranch, walkout basement with retaining walls", "ranch, walkout basement, no retaining walls", "ranch, walkout basement")] == ["yes", "no", None])
hold = lambda **k: drawgen.clean_brief({**W, **k})["held"]
check("Walls are drawn when asked for, or when the surveyed ground does not fall enough", (hold(), hold(wings="yes"), hold(wings="yes", site=False), hold(**SURVEY), hold(**SURVEY, wings="no"), hold(wings="yes", walkout=False), hold(**{**SURVEY, "k_bl": 205.5, "k_br": 204.7})) == (False, True, False, True, False, False, False))
try:
    drawgen.clean_brief({"beds": 3, "h_fl": 100})
    short = ""
except drawgen.DrawError as e:
    short = str(e)
check("Heights at only some corners get a message", "all four corners" in short, short)
bad = []
for q in ({"beds": 3, "garage": 2}, {"beds": 2, "basement": True}, W, {**W, "wings": "yes"}, {**W, **SURVEY}, {"stories": 2, "beds": 4, "baths": 3, "garage": 2, "basement": True, "walkout": True, "wings": "yes", "mirror": True}):
    b = drawgen.clean_brief(q)
    g, _ = drawgen.build(b, want)
    gs = bim.solve(g, geometry=False)
    L = drawgrade.of_model(g, gs)
    bad += [(q, t) for ok, t in drawgen.checks(g, gs, b) if not ok] + ([(q, "no ground")] if not L else [])
    qty = {}
    for x in bim.lines(g, gs):
        if x["id"].startswith("BM-DG-SITE-"):
            qty[x["code"]] = qty.get(x["code"], 0) + x["qty"]
    cut, fill = (round(v) for v in L.soil())
    if (qty.get("EXC-BULK", 0), qty.get("FILL-ONSITE", 0)) != (cut, fill):
        bad.append((q, "the soil", cut, fill, qty))
    ring = [(a - 5, y) for a, b_, c, d_ in L.rects[:1] for y in (b_ + 6, d_ - 6)] if len(L.rects) == 1 else []
    if any(L.new(x, y) > L.new(x + 4.9, y) - .2 for x, y in ring):
        bad.append((q, "the ground does not fall from the house"))
    S_ = L.sides()
    if bool(S_) != b["held"]:
        bad.append((q, "the walls"))
    if S_:
        face = sum((v - u) * (t - f) for _, _, R in S_ for u, v, _, _, f, t in R)
        long = sum(v - u for _, _, R in S_ for u, v, *_ in R)
        if abs(face - qty["SRW-WALL"]) > .5 or abs(long - qty["SRW-CAP"]) > .1 or abs(long - qty["WALL-SWALE"]) > .1 or qty["WALL-DESIGN"] != 1:
            bad.append((q, "the walls in the estimate", face, long, qty))
        if any(t < hi or f > lo - .6 for _, _, R in S_ for _, _, hi, lo, f, t in R):
            bad.append((q, "a wall too low or not deep enough"))
    drain = sum(gs["els"][e["id"]]["q"]["length"] for e in SITE(g, "DRAIN"))
    if bool(drain) != b["basement"] or abs(drain - qty.get("UNDERDRAIN-6", 0)) > .5 or len(SITE(g, "PIT")) != (b["basement"] and not b["walkout"]):
        bad.append((q, "the footing drain", drain, qty.get("UNDERDRAIN-6"), len(SITE(g, "PIT"))))
    if b["held"] and any(e.get("type") in ("DG-SLABW", "DG-STRIPS") for e in g["els"]):
        bad.append((q, "the basement is dug for a slope"))
    bare_ = bim.clean({**g, "els": [e for e in g["els"] if not str(e.get("type") or "").startswith("DG-SITE-")]})
    if bim.storeys(g, gs) != bim.storeys(bare_, bim.solve(bare_, geometry=False)):
        bad.append((q, "the floor area changed"))
check("Six houses: the ground falls away, and walls, soil and drains are in the estimate as drawn", not bad, bad)
g, _ = drawgen.build(drawgen.clean_brief({**W, **SURVEY}), want)
L = drawgrade.of_model(g, bim.solve(g, geometry=False))
at = drawgrade.floor_at(g["els"])
check("The surveyed heights come back at the corners of the lot", [round(at + float(L.exist(*p)), 1) for p in ((L.lot[0], L.lot[1]), (L.lot[2], L.lot[1]), (L.lot[0], L.lot[3]), (L.lot[2], L.lot[3]))] == [214.6, 213.1, 205.2, 203.8])
gp, gr = drawsheets.pdf(g, drawlearn.habits(), INFO, {})
gd = pymupdf.open("pdf", gp)
GT = {q["no"]: re.sub(r"\s+", " ", gd[j].get_text()) for j, q in enumerate(gr["sheets"])}
BG = drawsheets.Building(g)
rows = drawsite.priced(BG, True)
check("The grading plan shows the heights and the amounts of the estimate", all(v in GT["C-102"] for v in ("214.6", "213.1", "205.2", "203.8", f"{at:.2f}")) and len(rows) >= 11 and all(c in GT["C-102"] and v in GT["C-102"] for _, c, v, _ in rows), rows)
check("It says where the heights are from, and shows the wall's section", "TYPED IN FROM A SURVEY" in GT["C-102"] and "Retaining wall section" in GT["C-102"] and "Geogrid" in GT["C-102"] and "NOT FOR CONSTRUCTION" in GT["C-102"] and "ASSUMED GROUND" in F5["C-102"])
check("The walls show on the back of the house", "Retaining wall" in GT["A-201"] and "Retaining wall" not in F5["A-201"])
check("No text runs off the grading plan", all(0 < w[0] and w[2] < p.rect.width and 0 < w[1] and w[3] < p.rect.height for p in gd for w in p.get_text("words")))
check("The checks can be sent to the window", json.loads(json.dumps(drawgen.checks(g))))
flat_, _ = drawgen.build(drawgen.clean_brief({**W, "lot_w": 110, "lot_d": 130, "h_fl": 100, "h_fr": 100, "h_bl": 100, "h_br": 100}), want)
check("A walk-out basement on a flat lot is caught", any(not ok and "water would stand" in t for ok, t in drawgen.checks(flat_)))

# ---- the sheets
H = drawlearn.habits()
pdf, r = drawsheets.pdf(m, H, INFO, {})
doc = pymupdf.open("pdf", pdf)
T = [p.get_text() for p in doc]
flat = [re.sub(r"\s+", " ", t) for t in T]
check("Twenty sheets, 36 x 24 in", len(doc) == 20 and (doc[0].rect.width, doc[0].rect.height) == (2592, 1728))
check("Every sheet says it is not for construction", all("NOT FOR CONSTRUCTION" in t and "licensed professional has reviewed" in t for t in flat))
check("Every sheet carries its number", all(s["no"] in t for s, t in zip(r["sheets"], T)))
check("The plan names every room", all(e["name"].upper().split()[0] in T[4] for e in m["els"] if e["kind"] == "room"))
box = drawsheets.Building(m).box
ft = lambda t: sum(float(x) / d for x, d in zip(re.match(r"(\d+)'-(\d+)", t).groups(), (1, 12))) + (1 / 24 if "1/2" in t else 0)
dims = [ft(x) for x in re.findall(r"\d+'-\d+(?: 1/2)?\"", T[4])]
check("The overall length and depth are dimensioned", all(any(abs(d - v) < .03 for d in dims) for v in (box[2] - box[0], box[3] - box[1])))
# drawn to scale: the printed outline at 1/4 in = 1 ft measures the building
lines = [q for d in doc[12].get_drawings() for q in d["items"] if q[0] == "l"]
wide = max(abs(q[1].x - q[2].x) for q in lines if abs(q[1].y - q[2].y) < .01 and q[1].y < 1650 and abs(q[1].x - q[2].x) < 2000 and 300 < q[1].x < 1800)
check("The foundation plan measures true at its scale", abs(wide / 18 - (box[2] - box[0])) < 1.7, round(wide / 18, 2))
doors = sum(e["kind"] == "door" for e in m["els"])
check("The door schedule has a row for each door", all(f"{k:02d}" in T[10] for k in range(1, doors + 1)))
check("No text runs off a sheet", all(0 < s[0] and s[2] < p.rect.width and 0 < s[1] and s[3] < p.rect.height for p in doc for s in p.get_text("words")))
small, r2 = drawsheets.pdf(m, H, INFO, {"size": "11x17", "off": ["electrical"], "notes_off": ["permits"], "own_notes": ["Match the porch next door."]})
t2 = pymupdf.open("pdf", small)
check("Sheets, size and notes can be chosen", len(t2) == 19 and t2[0].rect.width == 17 * 72 and "Match the porch next door." in re.sub(r"\s+", " ", t2[0].get_text()) and "obtains the permits" not in t2[0].get_text())
o = bim.clean(bim.start_building("office"))
_, ro = drawsheets.pdf(o, H, {"project": "Office", "lines": []}, {})
check("Any building model can be drawn, not only a laid-out house", len(ro["sheets"]) >= 7 and any(s["title"] == "Building section" for s in ro["sheets"]))

# ---- stores and offices inside an existing building
b, c = drawgen.read_brief("Retail store 25 x 80 ft with two fitting rooms, sprinklered")
check("A store description is read", (b["use"], b["width"], b["depth"], b["fitting"], b["sprinklers"]) == ("store", 25, 80, 2, True) and not c, b)
b, _ = drawgen.read_brief("2,400 sf office suite, 4 private offices and a conference room")
check("An office description is read", (b["use"], b["sf"], b["offices"], b["confs"]) == ("office", 2400, 4, 1), b)
check("A house with a home office stays a house", drawgen.read_brief("3 bed house with a home office")[0]["use"] == "house")
check("What it does not lay out is named", bool(drawgen.read_brief("coffee shop, 1,500 sf")[1]))
bad, n = [], 0
jobs = [{"use": "store", "sf": sf, "fitting": f, "seed": s, "mirror": bool(s)} for sf in (1300, 2000, 3000, 4500, 6000) for f in (0, 3) for s in (0, 2)] + [{"use": "office", "sf": sf, "offices": o, "seed": s, "mirror": bool(s)} for sf in (1500, 2100, 2800, 3400) for o in (0, 3) for s in (0, 2)]
for q in jobs:
    fm, fi = drawgen.build(q, want)
    n += 1
    bad += [(q, t) for ok, t in drawgen.checks(fm) if not ok]
    if abs(fi["heated"] / q["sf"] - 1) > .03:
        bad.append((q, fi["heated"]))
check(f"All {n} stores and offices pass their checks at the size asked for", not bad, bad[:3])
sm, si = drawgen.build({"use": "store", "width": 34, "depth": 70, "fitting": 2}, want)
g = fitout.egress(sm)
check("People are counted by floor area", g["people"][0][3] == math.ceil(g["people"][0][1] / 60) and abs(sum(q[1] for q in g["people"]) - 34 * 70) < .5, g["people"])
walk = sum(math.dist(a, z) for a, z in zip(g["path"], g["path"][1:]))
straight = min(math.dist(g["path"][0], e["c"]) for e in g["exits"])
check("The walk to an exit is as long as its line and no shorter than straight", abs(walk - g["far"]) < .2 and straight - 1 <= g["far"], (g["far"], round(straight, 1)))
W = [q["plan"]["poly"] for q in bim.solve(sm, geometry=False)["els"].values() if q["kind"] == "wall"]
D = [q["plan"] for q in bim.solve(sm, geometry=False)["els"].values() if q["kind"] == "door"]
steps = [(a[0] + (z[0] - a[0]) * t / 40, a[1] + (z[1] - a[1]) * t / 40) for a, z in zip(g["path"], g["path"][1:]) for t in range(41)]
check("The walk goes through doors, never through walls", not [q for q in steps if any(bim.G.inside(q, w) for w in W) and min(math.dist(q, x["c"]) for x in D) > 1.6])
rear = next(e["id"] for e in g["exits"] if e["room"] == "Back hall")
one = fitout.egress(bim.clean({**sm, "els": [e for e in sm["els"] if e["id"] != rear]}))
check("Without the rear door the walk is longer", len(one["exits"]) == 1 and one["far"] > g["far"] + 5, (g["far"], one["far"]))
big, _ = drawgen.build({"use": "store", "sf": 5500}, want)
shut = bim.clean({**big, "els": [e for e in big["els"] if e["id"] != next(x["id"] for x in fitout.egress(big)["exits"] if x["room"] == "Back hall")]})
check("Too few exits for the people is caught", any(not ok and "2 exits" in t for ok, t in drawgen.checks(shut)))
try:
    drawgen.build({"use": "office", "sf": 3000, "width": 36, "offices": 5, "confs": 2}, want)
    check("Too many people for the restrooms is explained", False)
except drawgen.DrawError as e:
    check("Too many people for the restrooms is explained", "More than 50 need four toilet rooms" in str(e) and "about 40 ft" in str(e), str(e))
fp, fr = drawsheets.pdf(sm, H, {**INFO, "project": "Test store"}, {})
doc = pymupdf.open("pdf", fp)
FT = [re.sub(r"\s+", " ", q.get_text()) for q in doc]
check("A store set has its own sixteen sheets, all marked", [s["key"] for s in fr["sheets"]] == ["cover", "exits", "plan", "ceiling", "storefront", "restroom", "counter", "typdet", "schedules", "hardware", "power", "panel", "plumbing", "riser", "air", "airsched"] and all("NOT FOR CONSTRUCTION" in t for t in FT))
lights = sum(e.get("type") == "I-TROFFER" for e in sm["els"])
check("The ceiling plan counts the lights in the model", f"LED light, 2 x 4, in the ceiling grid {lights}" in FT[3], lights)
check("No text runs off a store sheet", all(0 < s[0] and s[2] < p.rect.width and 0 < s[1] and s[3] < p.rect.height for p in doc for s in p.get_text("words")))
check("House words stay off a store set", not re.search(r"bedroom|smoke alarm|garage", " ".join(FT), re.I))

# ---- what comes out first, and sprinklers
import json  # noqa: E402
import bimmep, bimphase, drawfire, drawold  # noqa: E402
b, c = drawgen.read_brief("Store in a former office, 2,400 sf, with sprinklers")
check("A store in a former office is a store with an old office to take out", (b["use"], b["old"], b["sprinklers"]) == ("store", "office", True) and not c, b)
b, _ = drawgen.read_brief("Convert an old store into an office suite, 2,000 sf")
check("An office in an old store is an office", (b["use"], b.get("old")) == ("office", "store"), b)
check("Demolition is read, and an empty shell has none", drawgen.read_brief("office suite with demolition, 2,000 sf")[0]["old"] == "office" and drawgen.read_brief("store in a vanilla box, 2,000 sf")[0].get("old") == "" and "old" not in drawgen.read_brief("store, 2,000 sf")[0])
bad, n, fires = [], 0, []
jobs = [{"use": u, "sf": sf, "old": o, "seed": s, "mirror": bool(s), "sprinklers": True, **({"fitting": 2} if u == "store" else {"offices": 4})} for u, sizes in (("store", (1300, 2400, 5300)), ("office", (1800, 3000))) for sf in sizes for o, s in (("store", 0), ("office", 1))]
for q in jobs:
    fm, _ = drawgen.build(q, want)
    fs = bim.solve(fm, geometry=False)
    T, n = bim.types_of(fm), n + 1
    bad += [(q, t) for ok, t in drawgen.checks(fm, fs, q) if not ok] + ([(q, "open pipe")] if fs["mep"].get("open") else [])
    plain = drawgen.build({**q, "old": "", "sprinklers": False}, want)[0]
    skip = lambda e: e.get("phase") == "demo" or T.get(e.get("type"), {}).get("sys") == "Fire protection"
    flat = lambda M: sorted(json.dumps({k: v for k, v in e.items() if k not in ("id", "host", "zs", "z", "path", "shut")}, sort_keys=True) for e in M["els"] if not skip(e) and e["kind"] not in ("duct", "pipe"))
    if flat(fm) != flat(plain):
        bad.append((q, "the new work changed"))
    fires.append((fm, fs))
check(f"All {n} fit-outs with old rooms and sprinklers pass, and the new rooms stay as they were", not bad, bad[:3])
for fm, fs in fires[:1] + fires[-1:]:
    T, B = bim.types_of(fm), drawsheets.Building(fm)
    gone = drawold.gone(fm)
    rows, _ = drawold.rows(B, gone)
    L = bim.lines(fm, fs)
    out = {}
    for r in L:
        if r["id"].startswith("BM-X-"):
            out[r["code"]] = out.get(r["code"], 0) + r["qty"]
    key = {}
    for r in rows:
        key[r[3]] = key.get(r[3], 0) + float(r[4].replace(",", ""))
    check("The key of the demolition plan holds what the estimate prices", set(out) == set(key) and all(abs(out[c] - key[c]) < .3 for c in out) and sum(int(r[2] or 0) for r in rows) == len(gone), (out, key))
    lights = sum(e["type"] == "FT-X-LIGHT" for e in gone)
    check("Every old light is one light taken out", out["LT-DEMO"] == lights and lights == next(int(r[2]) for r in rows if r[1] == "Old ceiling light"))
    check("Every old part has a removal price", not [t for t in {e["type"] for e in gone} if not bimphase.removal(T[t])])
    HD = [e for e in fm["els"] if e.get("type") == drawfire.HEAD]
    R = drawfire.table(fm, fs)
    check("The heads by room add up to the heads priced", sum(r["heads"] for r in R) == len(HD) == sum(r["qty"] for r in L if r["code"] == "FP-PEND-QR") and all(r["heads"] for r in R))
    P = [e for e in fm["els"] if e["kind"] == "pipe" and e["type"] == drawfire.PIPE]
    tips = [(*e["path"][-1], (e.get("zs") or [e["z"]])[-1]) for e in P]
    check("A pipe ends at every head", all(any(math.dist(e["p"], t[:2]) < .02 and abs(t[2] - e["z"] - .3) < .02 for t in tips) for e in HD))
    big = max(float(bimmep.part(e, T[e["type"]])["w"] * 12) for e in P)
    check("The main is sized for all the heads", next(e for e in T[drawfire.PIPE]["sizes"] if abs(e["dia"] - big) < .02)["feeds"] >= bimmep.feed_size(len(HD), "ordinary" if any(e.get("name") == "Sales floor" for e in fm["els"]) else "light"))
    fp, fr = drawsheets.pdf(fm, drawlearn.habits(), {**INFO, "project": "Test"}, {})
    keys = [s["key"] for s in fr["sheets"]]
    dd = pymupdf.open("pdf", fp)
    TX = {k: re.sub(r"\s+", " ", q.get_text()) for k, q in zip(keys, dd)}
    check("The set gains a demolition plan and two sprinkler sheets", len(keys) == 19 + ("inside" in keys) and {"demo", "fireplan", "firesched"} <= set(keys) and all("NOT FOR CONSTRUCTION" in t for t in TX.values()), keys)
    check("Old parts stay off the other sheets", not [k for k, t in TX.items() if k not in ("demo", "cover") and re.search(r"\bOld ", t)])
    check("No text runs off them", all(0 < s[0] and s[2] < p.rect.width and 0 < s[1] and s[3] < p.rect.height for p in dd for s in p.get_text("words")))
    check("The sprinkler sheets show what is priced", all(r["code"] in TX["firesched"] for r in L if r["code"].startswith("FP-")) and f"quick response {len(HD)}" in TX["fireplan"])
mv = json.loads(json.dumps(fires[0][0]))
head = next(e for e in mv["els"] if e.get("type") == drawfire.HEAD and bim.G.inside(e["p"], next(s["poly"] for s in fires[0][1]["spaces"] if s["area"] > 500)))
mv["els"].remove(head)
check("A head taken away is noticed", any(not ok and "sprinkler head" in t for ok, t in drawgen.checks(mv)))
hm = bim.start_building("house")
hw = next(e for e in hm["els"] if e["kind"] == "wall" and not next(t for t in bim.types_of(hm).values() if t["id"] == e["type"]).get("ext"))
hw["phase"] = "demo"
_, hr = drawsheets.pdf(bim.clean(hm), drawlearn.habits(), {"project": "Remodel", "lines": []}, {})
check("A remodel drawn by hand gets a demolition plan too", "demo" in [s["key"] for s in hr["sheets"]])

# ---- electrical and plumbing: the sheets, the estimate and the model hold the same counts
def supplied(mm, sol):
    """What is wrong with the pipes and circuits of a model, in words."""
    T, no = bim.types_of(mm), []
    C = drawmep.circuits(mm, sol)
    if sol["mep"].get("open"):
        no.append("open pipe ends")
    if any(k != "p" and i not in C["of"] for i, k in C["dev"].items()):
        no.append("a device with no circuit")
    lit = {i for _, v in C["legs"] for i in v}
    if any(k in "lwtf" and i not in lit for i, k in C["dev"].items()):
        no.append("a light with no switch")
    used = [x for r in C["rows"] for x in r["no"]]
    if len(used) != len(set(used)):
        no.append("two circuits on one space")
    ends = {s: [p for e in mm["els"] if e["kind"] == "pipe" and T[e["type"]].get("sys") == s for p in e["path"]] for s in ("Cold water", "Sanitary")}
    for e in mm["els"]:
        f = drawmep.fixture(T[e["type"]]) if e["kind"] == "item" else None
        if f and f != "heater":
            for s in ("Cold water",) if f in ("ice", "hose") else ("Cold water", "Sanitary"):
                if not any(math.dist(e["p"], p[:2]) < 4 for p in ends[s]):
                    no.append(f"{e['type']} without {s.lower()}")
    return no


def differ(mm, sol, words, shown):
    """The table on the sheets against BidLine's own estimate lines, and the devices drawn against the estimate."""
    B, T, lines, out = drawsheets.Building(mm), bim.types_of(mm), bim.lines(mm, sol), []
    for kinds in (drawmep.ELEC, drawmep.PLUMB, drawair.AIRS):
        got, real = {}, {}
        for _, code, q, _ in drawmep.priced(B, kinds):
            got[code] = got.get(code, 0) + float(q.replace(",", ""))
        names = {t["name"] for t in T.values() if kinds(t)}
        for r in lines:
            if any(r["source"] == x or r["source"].startswith(x + ", ") for x in names):
                real[r["code"]] = real.get(r["code"], 0) + r["qty"]
        out += [c for c in real if abs(real[c] - got.get(c, 0)) > .25 or c not in words]
        if set(got) != set(real) or not real:
            out.append("other lines")
    for t, c in shown.items():
        n, q = sum(e["kind"] == "item" and e["type"] == t for e in mm["els"]), sum(r["qty"] for r in lines if r["code"] == c)
        if n != q:
            out.append(f"{t}: {n} drawn, {q} priced")
    return out


DEV = {"DG-RECEP": "EL-RECEP", "DG-GFCI": "EL-GFCI", "DG-SW": "EL-SWITCH", "DG-FAN": "HV-EF-CEIL", "DG-240": "EL-240", "DG-APPL": "EL-RES-APPL", "I-WC": "PL-WC-TANK", "I-LAV": "PL-LAV-RES", "DG-REG": "HV-RESREG", "DG-RET": "HV-GRILLE", "DG-TSTAT": "HV-TSTAT"}
words = " ".join(F3.values())
off = differ(m3, s3, words, DEV)
check("The house sheets show the counts BidLine prices", not off, off)
off = differ(sm, bim.solve(sm, geometry=False), " ".join(FT), {"I-TROFFER": "LT-TROFFER", "FT-DATA": "DATA-DROP", "I-DIFF": "HV-DIFF", "I-GRILLE": "HV-GRILLE", "DG-TSTAT": "HV-TSTAT"})
check("The store sheets show the counts BidLine prices", not off, off)
C3 = drawmep.circuits(m3, s3)
gone = [r["name"] for r in C3["rows"] if re.sub(r"\s+", " ", r["name"]) not in F3["E-601"]]
check("Every circuit of the house is in its panel schedule", C3["rows"] and not gone, gone)
cut = next(e["id"] for e in m3["els"] if e.get("type") == "DG-RECEP")
less = bim.clean({**m3, "els": [e for e in m3["els"] if e["id"] != cut]})
q0, q1 = (sum(r["qty"] for r in bim.lines(x, bim.solve(x, geometry=False)) if r["code"] == "EL-RECEP") for x in (m3, less))
check("Taking out one outlet takes one off the estimate", q0 - q1 == 1 and not differ(less, bim.solve(less, geometry=False), words, DEV), (q0, q1))


def aired(mm, sol):
    """What is wrong with the heating and cooling of a model, in words."""
    T, no = bim.types_of(mm), []
    on = lambda *types: [e for e in mm["els"] if e.get("type") in types]
    units, sup, ret = on(*drawair.UNITS), on("DG-REG", "I-DIFF"), on("DG-RET", "I-GRILLE")
    house = any(e["type"].startswith("DG-AH") for e in units)
    names = {e["id"]: e.get("name") or "" for e in mm["els"] if e["kind"] == "room"}
    for s in sol["spaces"] if house else ():
        lv = next(l for l in mm["levels"] if l["id"] == s["level"])
        if s["room"] and lv["elev"] > -1 and s["area"] > 24 and not drawair.DRY.search(names[s["room"]]) and not any(e["level"] == s["level"] and bim.G.inside(e["p"], s["poly"]) for e in sup):
            no.append(f"no air in {names[s['room']]}")
    if not units or len(on("DG-TSTAT")) != len(units) or len(ret) < len(units) or house and len(on("DG-OUT")) != len(units):
        no.append("a unit without a thermostat, a return or an outdoor unit")
    a, b = (sum(e.get("cfm") or 0 for e in q) for q in (sup, ret))
    tons = sum(float(re.search(r"([\d.]+) ton", T[e["type"]]["name"]).group(1)) for e in units)
    if not a or abs(a - b) > .03 * a + 15 or a > tons * drawair.AIR * 1.1:
        no.append(f"{a} CFM out, {b} back, {tons} tons")
    for e in sup + ret:                                               # each outlet has the end of a duct on it
        sys_ = "Supply air" if e in sup else "Return air"
        if not any(d["kind"] == "duct" and T[d["type"]]["sys"] == sys_ and min(math.dist(e["p"], p) for p in d["path"]) < .1 for d in mm["els"]):
            no.append("an outlet with no duct")
    no += [w["text"] for w in sol["warnings"] if w.get("clash")]
    return no


turned, SETTLE = [], drawclear.settle                                 # (crossings before the bends, after them, drains left alone)


def settled(k, *a):
    falls = lambda: [(e["id"], e["path"], e.get("zs")) for e in k.m["els"] if e["kind"] == "pipe" and k.T[e["type"]].get("sys") == "Sanitary"]
    was, before = str(falls()), len(drawclear.Runs(k).clashes())
    left = SETTLE(k, *a)
    turned.append((before, len(drawclear.Runs(k).clashes()), was == str(falls())))
    return left


drawclear.settle = settled
bad, n = [], 0
for q in [{"beds": b, "baths": t, "garage": g, "mirror": b % 2 == 0} for b in (1, 2, 3, 4, 5) for t, g in ((1, 0), (2, 1), (3, 2)) if t <= b + 1] + \
         [{"stories": 2, "beds": b, "baths": t, "garage": g, "basement": s, "over": o, "mirror": s} for b in (2, 3, 4, 5) for t, g, s, o in ((2, 0, False, False), (3, 2, True, True), (1, 1, True, False))] + \
         [{"use": u, "sf": s, "mirror": s > 2000} for u in ("store", "office") for s in (1600, 2400, 3200)]:
    try:
        mm, _ = drawgen.build(q, want)
    except drawgen.DrawError:
        continue
    n += 1
    sol = bim.solve(mm, geometry=False)
    no = supplied(mm, sol) + aired(mm, sol)
    if no:
        bad.append((q, no[:3]))
check(f"In {n} layouts every fixture has water and a drain, every device a circuit, every light a switch and every room its air", n > 25 and not bad, bad[:4])
drawclear.settle = SETTLE
before, after = (sum(t[i] for t in turned) for i in (0, 1))
check("Ducts and pipes step past each other: at most one crossing left in five layouts", before > after and after * 5 <= len(turned), (before, after, len(turned)))
check("No drain is bent for a duct", all(t[2] for t in turned))
kinds_ = bim.types_of(m3)
drains = [e for e in m3["els"] if e["kind"] == "pipe" and kinds_[e["type"]].get("sys") == "Sanitary"]
long_ = max(drains, key=lambda e: sum(math.dist(a, b) for a, b in zip(e["path"], e["path"][1:])))["id"]
torn = bim.clean({**m3, "els": [e for e in m3["els"] if e["id"] != long_]})
check("A missing drain is caught", "open pipe ends" in supplied(torn, bim.solve(torn, geometry=False)))
_, r5 = drawsheets.pdf(m3, drawlearn.habits(), INFO, {"off": ["plumbing", "riser", "panel", "air"]})
check("The new sheets can be left out", [q["no"] for q in r5["sheets"] if q["no"][0] in "PEM"] == ["E-100", "E-101", "E-102", "M-601"])
check("Every fixture is on the riser sheet", all(x in F3["P-601"] for x in ("WC", "LAV", "SINK", "WASH")), F3["P-601"][:200])

lost = bim.clean({**m3, "els": [e for e in m3["els"] if e["id"] != next(x["id"] for x in m3["els"] if x.get("type") == "DG-REG")]})
check("A room that loses its register is caught, and the estimate drops one", any("no air" in x or "CFM" in x for x in aired(lost, bim.solve(lost, geometry=False))) and sum(r["qty"] for r in bim.lines(m3, s3) if r["code"] == "HV-RESREG") - sum(r["qty"] for r in bim.lines(lost, bim.solve(lost, geometry=False)) if r["code"] == "HV-RESREG") == 1)
check("The schedule has every unit and the air of every served room", all(x in F3["M-601"] for x in ("AH-1", "AH-2", "OU-1", "OU-2", "Attic")) and all(r["name"] in F3["M-601"] for r in m3["els"] if r["kind"] == "room" and "edroom" in r["name"]))
check("The store has rooftop units with a circuit each", {e["mark"] for e in sm["els"] if e.get("type", "").startswith("FT-RTU")} == {r["name"] for r in drawmep.circuits(sm, bim.solve(sm, geometry=False))["rows"] if r["name"].startswith("RTU")})

# ---- learning: measured numbers and corrections, all of it removable
C = server.app.test_client()
pid = C.post("/api/projects", json={"name": "Drawing test", "location": "Sample town", "kind": "gc"}).get_json()["id"]
U = f"/api/projects/{pid}/drawings"
d = C.get(U).get_json()
check("A new project has no drawings and says so", d["source"] is None and len(d["learned"]["start_sets"]) == 5)
check("The noncommercial room sizes are labeled", "noncommercial" in drawlearn.base()["rooms_about"].lower())
d = C.post(U + "/make", json={"brief": {"beds": 3, "baths": 2, "rooms": {"living": 420}}}).get_json()
check("Making a set gives sheets and passing checks", d["source"] == "draft" and len(d["sheets"]) == 20 and all(c[0] for c in d["checks"]))
s0 = drawlearn.sizes()["living"]
j = C.post(U + "/teach", json={"what": "rooms"}).get_json()
s1 = drawlearn.sizes()["living"]
check("A taught room size moves the next one toward it", j["taught"] == 1 and s0 < s1 <= 420, (round(s0), round(s1)))
j = C.delete("/api/drawings/learned/" + j["learned"]["lessons"][0]["id"]).get_json()
check("Taking the lesson out puts it back", j["removed"] and abs(drawlearn.sizes()["living"] - s0) < 1e-6)
C.post(U + "/teach", json={"what": "keep"})
L = C.get("/api/drawings/learned").get_json()
taste = dict(drawlearn.mine()["taste"])
C.delete("/api/drawings/learned/" + L["lessons"][0]["id"])
check("A kept plan moves the choice of plans, and can be undone", any(abs(v) > 0 for v in taste.values()) and all(abs(v) < 1e-9 for v in drawlearn.mine()["taste"].values()), taste)
d = C.put(U + "/options", json={"off": ["electrical"], "learn": True}).get_json()
d2 = C.post(U + "/make", json={"brief": {"beds": 2, "baths": 1}}).get_json()
check("A sheet left out from now on stays out", "electrical" not in [s["key"] for s in d["sheets"] + d2["sheets"]])
C.delete("/api/drawings/learned/" + d2["learned"]["lessons"][0]["id"])
check("and comes back when that is taken out", "electrical" in [s["key"] for s in C.get(U).get_json()["sheets"]])


def learn(data, name):
    j = C.post("/api/drawings/sets", data={"file": (io.BytesIO(data), name)}).get_json()
    for _ in range(600):
        s = C.get("/api/drawings/sets/" + j["job"]).get_json()
        if s["state"] != "running":
            return s
        time.sleep(.1)
    return s


before = set(os.listdir(tempfile.gettempdir()))
s = learn(pdf, "My set.pdf")
mine = drawlearn.mine()["sets"]
check("A plan set is measured", s["state"] == "done" and mine[0]["sheets"] >= 6 and mine[0]["size"] == [36, 24], s.get("error") or mine[0]["size"])
kept = open(drawlearn.PATH, encoding="utf-8").read()
check("Only numbers are kept from it, no drawing text", "Outside walls" not in kept and "obtains the permits" not in kept and len(kept) < 20000)
check("The PDF itself is not kept", not [f for f in set(os.listdir(tempfile.gettempdir())) - before if f.endswith(".pdf")])
C.delete("/api/drawings/learned/" + mine[0]["id"])
check("The set can be taken out", not drawlearn.mine()["sets"])
check("A file that is not a PDF is refused", C.post("/api/drawings/sets", data={"file": (io.BytesIO(b"x"), "a.txt")}).status_code == 400 and learn(b"not a pdf", "a.pdf")["state"] == "failed")

d = C.post(U + "/make", json={"brief": {"use": "office", "sf": 2400, "offices": 4, "rooms": {"office": 150}}}).get_json()
check("An office is made in the window too", d.get("source") == "draft" and all(c[0] for c in d["checks"]) and "ceiling" in [s["key"] for s in d["sheets"]], d.get("error"))
j = C.post(U + "/teach", json={"what": "rooms"}).get_json()
check("An office size can be taught and taken out", j["taught"] == 1 and drawlearn.sizes()["office"] > 125 and C.delete("/api/drawings/learned/" + j["learned"]["lessons"][0]["id"]).get_json()["removed"])
d = C.put(U + "/options", json={"off": ["restroom"], "notes_off": ["landlord"]}).get_json()
check("Fit-out sheets and notes can be left out", "restroom" not in [s["key"] for s in d["sheets"]] and "landlord" not in [n["key"] for n in d["notes"]])
C.put(U + "/options", json={})
C.post(U + "/make", json={"brief": {"beds": 2, "baths": 1}})

# ---- the building model
j = C.post(U + "/source", json={"copy": True})
check("The draft goes to the building model window", j.status_code == 200 and j.get_json()["source"] == "model" and store.load_project(pid)["bim"]["model"]["els"])
check("A model already there is not replaced without asking", C.post(U + "/source", json={"copy": True}).status_code == 409)
p = store.load_project(pid)
M = p["bim"]["model"]
key = {v: k for k, v in p["drawings"]["made"]["keys"].items()}
check("No change yet, nothing to learn from the model", C.get(U).get_json()["changes"] == [])
check("A page of the set comes as a picture and as a PDF", C.get(U + "/sheet/1.png?w=600").data[:4] == b"\x89PNG" and C.get(U + "/sheets.pdf").data[:4] == b"%PDF")
check("Bad requests answer plainly", C.get("/api/projects/none/drawings").status_code == 404 and C.get(U + "/sheet/99.png").status_code == 404 and C.post(U + "/make", json={"brief": {"beds": 5, "baths": 3, "sf": 500}}).status_code == 400)
page = C.get("/drawings/").get_data(as_text=True)
check("The window opens and the menu links to it", "app.js" in page and "/drawings/" in C.get("/").get_data(as_text=True))

# ---- section 153: what the modeler gained since, and the thin sheets
print("Buildings from the modeler: ground, laid framing, curved walls, alternates, own sheets")
import copy  # noqa: E402
import bimjoist, drawmodel  # noqa: E402
FTIN = re.compile(r"\d+'-\d+")


def _lay(m, rid):
    s_, T_ = bim.solve(m, geometry=False), bim.types_of(m)
    r = bimjoist.lay(m, s_, T_, rid, across=True)
    have = {x["id"] for x in m.get("types") or []}
    return bim.clean({**m, "types": [*(m.get("types") or []), *(x for x in r["types"] if x["id"] not in have)],
                      "els": [{**e, "frame": r["frame"]} if e["id"] == rid and r["frame"] else e for e in m["els"] if e["id"] not in r["drop"]] + [{**e, "id": f"z{len(m['els'])}_{i}"} for i, e in enumerate(r["add"])]})


def _sheets(m, opts=None):
    data, made = drawsheets.pdf(m, drawlearn.habits(), {"project": "Modeler test", "lines": [], "date": "2026-12-25"}, opts or {})
    doc = pymupdf.open(stream=data, filetype="pdf")
    return doc, {q["key"]: (q["no"], doc[j].get_text()) for j, q in enumerate(made["sheets"])}, made


mh = bim.clean(bim.start_building("house", 44, 28, 1))
plain_doc, plain, _ = _sheets(mh)
for e in mh["els"]:
    if e["kind"] == "roof":
        e["shape"], e["pitch"] = "hip", 6
    if e["kind"] == "wall" and e["a"] == [44.0, 0.0] and e["b"] == [44.0, 28.0]:
        e["bulge"] = .12
mh = bim.clean(mh)
curved_doc, curved, _ = _sheets(mh)
check("A curved wall no longer stops the set, and the plan gives its radius and length", len(curved_doc) == len(plain_doc) and "TO CENTER LINE" in curved["plan"][1] and "along the curve" in curved["plan"][1] and "TO CENTER LINE" not in plain["plan"][1])
L1 = mh["levels"][0]["id"]
mh["els"] += [{"id": "g", "kind": "shape", "type": "Z-GROUND", "level": L1, "poly": [[-30, -40], [74, -40], [74, 68], [-30, 68]], "edge": [0, -1, 2, 3], "spots": [[22, -20, -.5]]},
              {"id": "pd", "kind": "shape", "type": "Z-PAD", "level": L1, "poly": [[0, 0], [44, 0], [44, 28], [0, 28]], "h": .5, "z": -.5},
              {"id": "pv", "kind": "shape", "type": "Z-PAVE", "level": L1, "poly": [[48, -38], [68, -38], [68, 10], [48, 10]], "h": .5, "z": -.5}]
wins = [e["id"] for e in mh["els"] if e["kind"] == "window"][:2]
mh["alts"] = [{"id": "a1", "name": "Leave out two windows", "kind": "deduct", "ids": wins}, {"id": "a2", "name": "Pave the drive", "kind": "add", "ids": ["pv"]}]
mh["layouts"] = [{"id": "s1", "name": "Plan beside the wall list", "views": [{"kind": "plan", "ref": L1, "x": .02, "y": .02, "scale": 1 / 8}, {"kind": "table", "ref": "Walls", "x": .6, "y": .1}]}]
mh = bim.clean(mh)
before = copy.deepcopy(mh)
full_doc, full, made = _sheets(mh)
check("Making the set leaves the model as it was", mh == before)
check("The modeler's ground gets a site plan, the alternates a sheet, and a sheet laid out by hand joins the set", [full[q][0] for q in ("msite", "alts", "own")] == ["C-101", "G-002", "X-101"] and len(full_doc) == len(plain_doc) + 3, [(q["no"], q["key"]) for q in made["sheets"]])
check("Every sheet of it carries the mark", all(drawsheets.STAMP in pg.get_text() for pg in full_doc))
sol = bim.solve(mh, geometry=False)
cut, fill = sum(sol["els"][i]["q"].get("cut", 0) for i in ("pd", "pv")) / 27, sum(sol["els"][i]["q"].get("fill", 0) for i in ("pd", "pv")) / 27
check("The site plan gives the cut and fill the model measures", f"Cut {cut:,.0f} CY and fill {fill:,.0f} CY" in full["msite"][1].replace("\n", " ") and "Asphalt paving" in full["msite"][1] and cut > 1, (cut, fill))
check("The ground stays off the floor plan's dimensions", [t for t in FTIN.findall(full["plan"][1])] == [t for t in FTIN.findall(curved["plan"][1])])
check("The alternates sheet lists each one with what it covers", all(t in full["alts"][1] for t in ("A1", "A2", "Leave out two windows", "Deduct", "Pave the drive", "Add", "Asphalt paving")) and "$" not in full["alts"][1])
check("The sheet laid out by hand keeps its views", "Level 1 plan" in full["own"][1] and "Walls" in full["own"][1] and "Laid out by hand" in full["own"][1])
less_doc, less, _ = _sheets(mh, {"off": ["msite", "alts", "own"]})
check("Each of the three can be left out", len(less_doc) == len(plain_doc) and not {"msite", "alts", "own"} & set(less))
gone = bim.clean({**mh, "alts": [{"id": "a1", "name": "Nothing left", "kind": "add", "ids": ["no such"]}], "layouts": []})
check("An alternate with nothing in it makes no sheet", not {"alts", "own"} & set(_sheets(gone)[1]))

wh = bim.clean(bim.start_building("warehouse", 200, 120, 1))
wh["els"] = [e for e in wh["els"] if e["kind"] not in ("beam", "column") and not (e["kind"] == "footing" and "p" in e)]
rf = next(e for e in wh["els"] if e["kind"] == "roof")
rf["shape"], rf["pitch"] = "hip", 2
wh = _lay(bim.clean(wh), rf["id"])
wdoc, wsh, wmade = _sheets(wh)
T_ = bim.types_of(wh)
n16 = sum(1 for e in wh["els"] if e["kind"] == "beam" and e.get("set") and T_[e["type"]]["name"] == "Open-web steel joist, 16 in deep")
txt = wsh.get("mframe", ("", ""))[1]
check("Joists and beams laid out in the modeler get a framing plan", wsh.get("mframe", ("",))[0] == "S-102" and "Roof framing plan" in txt and "SLOPED" in txt and " AT " in txt, [(q["no"], q["key"]) for q in wmade["sheets"]])
check("Its list counts the pieces the model holds", re.search(r"Open-web steel joist, 16 in deep\s+" + str(n16) + r"\s", txt) is not None and n16 > 20 and "Steel in all" in txt, n16)
check("A building with no laid framing has no such sheet", "mframe" not in plain)

print("The thin sheets: roof plan and foundation plan")
m, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2, "basement": True}), want)
hdoc, hs, _ = _sheets(m)
rt, ft = hs["roof"][1], hs["foundation"][1]
check("The roof plan names the ridge and the gutters, marks downspouts and vents, and dimensions the overhangs", all(t in rt for t in ("RIDGE", "GUTTER", "places for downspouts", "VTR")) and len(FTIN.findall(rt)) >= 10, len(FTIN.findall(rt)))
check("The foundation plan dimensions the walls between and the pads, marks the footings and points to the wall section", all(t in ft for t in ("F1", "F2", "Mark", "Cut 1 is the wall section")) and len(FTIN.findall(ft)) >= 10, len(FTIN.findall(ft)))
vtr = sum(1 for e in m["els"] if e.get("type") == "DG-VTR")
check("The vents on the roof plan are the model's", vtr >= 1 and f"VTR marks {vtr} plumbing vent" in rt.replace("\n", " "), vtr)

# ---- section 159: line work on the roof, foundation and basement plans
import drawbelow  # noqa: E402
hl = drawroof.hatch([[0, 0], [10, 0], [10, 4], [0, 4]], (1, 0), 1.0)
ell = drawroof.hatch([[0, 0], [10, 0], [10, 10], [6, 10], [6, 4], [4, 4], [4, 10], [0, 10]], (1, 0), 2.0, 1.0)
check("Hatch lines cross a shape a step apart and stop at its notches", len(hl) == 3 and all(abs(math.dist(a_, b_) - 10) < 1e-6 for a_, b_ in hl) and sorted(round(math.dist(a_, b_)) for a_, b_ in ell) == [4, 4, 4, 4, 4, 4, 10, 10], ell)
inked = lambda t: sum(len(d["items"]) for d in t.get_drawings())
ri, fi = next(j for j, q in enumerate(_sheets(m)[2]["sheets"]) if q["key"] == "roof"), None
check("The roof plan draws the roofing in courses", inked(hdoc[ri]) > 120, inked(hdoc[ri]))
check("The foundation plan marks the outside doors above and the garage door notch", "DOOR ABOVE, SLAB NOTCHED" in ft and "outside doors above" in ft.replace("\n", " "))
bt = hdoc[next(j for j, q in enumerate(_sheets(m)[2]["sheets"]) if q["no"] == "A-100")].get_text()
check("The basement plan shows the beam overhead, the house past the basement and the window well", all(t in bt for t in ("OVERHEAD", "NO BASEMENT HERE", "WINDOW WELL WITH LADDER")) and len(FTIN.findall(bt)) >= 14, len(FTIN.findall(bt)))
slab, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2}), want)
st_ = _sheets(slab)[1]["foundation"][1]
check("A slab house's foundation plan says the partitions above are dashed in", "partitions of the floor above" in st_.replace("\n", " ") and "OVERHEAD" not in st_)

# ---- section 167: the site plan and the grading plan
sp, gp = hs["site"][1], hs["grading"][1]
check("The site plan is drawn at 1/8 in where the lot fits, and gives the size of the house and the driveway", "1/8\" = 1'-0\"" in sp and "PROPERTY LINE" in sp and "EDGE OF STREET PAVING" in sp and len(FTIN.findall(sp)) >= 9, len(FTIN.findall(sp)))
check("A nearly flat lot gets a line of equal height each half foot", "a line for each 0.5 ft" in gp.replace("\n", " ") and re.search(r"\b9\d\.5\b", gp) is not None)
big, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2, "lot_w": 200, "lot_d": 300}), want)
check("A large lot still falls back to a smaller scale", "1/8\" = 1'-0\"" not in _sheets(big)[1]["site"][1])

# ---- section 170: typical details, levels on the wall section, more on the framing plans
import drawdetail  # noqa: E402
dt_ = hs["typdet"][1].replace("\n", " ")
Bh = drawsheets.Building(m)
fx = drawdetail._facts(Bh)
check("A house set has a sheet of typical details: the eave, a window's head and sill, the wall on its foundation", hs["typdet"][0] == "A-501" and all(t in dt_ for t in ("Eave", "Window head and sill", "Vented soffit", "Head flashing", "Sill pan", "Anchor bolt", "3\" = 1'-0\"", "NOT FOR CONSTRUCTION")), hs["typdet"][0])
check("The details name the model's studs, siding, roof slope and overhang", fx and fx["stud"] in dt_ and fx["side"] in dt_ and f"{fx['pitch']:g} in 12" in dt_ and drawsheets.feet(fx["over"] / 12) in dt_, fx)
check("A slab house's wall detail is at the slab edge, a basement's on the basement wall", "Wall at the slab edge" in _sheets(slab)[1]["typdet"][1] and "Wall on the basement wall" in dt_)
check("The sheet of details can be left out", "typdet" not in _sheets(m, {"off": ["typdet"]})[1])
ws_ = hs["details"][1].replace("\n", " ") if "details" in hs else hs["section"][1].replace("\n", " ")
check("The wall section names the levels with their heights", all(t in ws_ for t in ("Top of wall plate", "0'-0\"")) and len(FTIN.findall(ws_)) >= 3, len(FTIN.findall(ws_)))
fr_ = next(t for q, (n_, t) in hs.items() if q == "framing")
check("A framing plan gives the stair opening's size and says which walls carry the floor", "CLEAR" in fr_ and "RB" in fr_ and len(FTIN.findall(fr_)) >= 8, len(FTIN.findall(fr_)))

# ---- section 172: what real sets carry that these did not
import drawinside  # noqa: E402
sc_ = hs["schedules"][1].replace("\n", " ")
ndoor = len({(e["type"]) for e in m["els"] if e["kind"] == "door"})
check("Each kind of door and window is drawn once beside the schedules", "DOOR TYPES" in sc_ and "WINDOW TYPES" in sc_ and sc_.count("No. ") >= ndoor + 1 and "to the sill" in sc_, ndoor)
pn_ = hs["panel"][1].replace("\n", " ")
two = sum(1 for no_, r_ in drawmep.of(Bh)["slot"].items() if r_["no"][0] == no_ and r_["poles"] > 1)
check("The panel sheet has a one-line diagram with the panel's own large circuits", "ONE-LINE DIAGRAM" in pn_ and "METER" in pn_ and "GROUND" in pn_ and pn_.count(" pole") >= two + 1 and two >= 3, two)
iw = drawinside.all_walls(Bh)
it_ = hs["inside"][1].replace("\n", " ")
check("Kitchen and bath walls are drawn from inside, with the model's cabinets and fixtures", hs["inside"][0] == "A-401" and 2 <= len(iw) <= 6 and any("Kitchen" in v[0] for v in iw) and any("ath" in v[0] for v in iw) and all(t in it_ for t in ("Base cabinets", "Range", "Refrigerator", "Water closet", "Lavatory")), [(v[0], v[1]) for v in iw])
check("Nothing in those views is outside the model", all(any(e.get("type") == t_["id"] for e in m["els"]) for v in iw for *_, t_ in v[2]) and all(0 <= a_ <= b_ <= v[4] + .01 for v in iw for a_, b_, *_ in v[2]))
check("The wall section points to the details, and the detail sheet lists what walls, floors and roof are made of", "A-501" in ws_ and "WALLS, FLOORS AND ROOF" in dt_ and fx["stud"] in dt_)
check("The views of kitchen and bath walls can be left out", "inside" not in _sheets(m, {"off": ["inside"]})[1])
sm, _ = drawgen.build(drawgen.clean_brief({"use": "store", "sf": 2400}), want)
ss_ = _sheets(sm)[1]
fd_ = ss_["typdet"][1].replace("\n", " ")
check("A store set has partition and door details and the clear floor at a door", ss_["typdet"][0] == "A-501" and all(t in fd_ for t in ("Partition at the ceiling", "Partition at the floor", "Door frame in a partition", "Clear floor at a hinged door", "404.2.4", "steel studs")) and "inside" not in ss_, ss_["typdet"][0])
check("A store's panel sheet shows the service as existing", "ONE-LINE DIAGRAM" in ss_["panel"][1] and "EXISTING FEEDER" in ss_["panel"][1] and "DOOR TYPES" in ss_["schedules"][1])
check("Every new sheet says it is not for construction", all("NOT FOR CONSTRUCTION" in t for t in (it_, dt_, fd_)))

# ---- section 174: wall cabinets, and the sheet for the engineer and the energy review
import drawnotes  # noqa: E402
wc_ = [e for e in m["els"] if e.get("type") == "I-H-WALL"]
base_ = [e for e in m["els"] if e.get("type") == "I-CASE"]
check("The kitchen has wall cabinets over the base cabinets, clear of the window and the range", 2 <= len(wc_) <= 4 and all(e["w"] >= 1.5 for e in wc_) and sum(e["w"] for e in wc_) < sum(e["w"] for e in base_), [e["w"] for e in wc_])
check("They are in the views of the kitchen walls and in the list of fixtures", "Kitchen wall cabinets" in hs["inside"][1] and "Kitchen wall cabinets" in hs["schedules"][1])
wl_ = [l_ for l_ in bim.lines(m, bim.solve(m, geometry=False)) if l_["code"] == "WD-CAB"]
check("They are priced with the cabinet price BidLine already had, by their length", abs(sum(l_["qty"] for l_ in wl_) - sum(e["w"] for e in wc_ + base_)) < .1, [(l_["code"], l_["qty"]) for l_ in wl_])
rv_ = hs["review"][1].replace("\n", " ")
check("A house set has a sheet for the engineer and the energy review, with blanks for what the town decides", hs["review"][0] == "G-002" and all(t in rv_ for t in ("FOR REVIEW", "DESIGN LOADS", "IRC Table R301.5", "Roof snow load", "Climate zone", "The code asks (fill in)", "Nothing on it is a design")) and rv_.count(drawnotes.BLANK) >= 10, rv_.count(drawnotes.BLANK))
env_ = dict((q[0], q) for q in drawnotes.envelope(Bh))
nwin = sum(1 for e in m["els"] if e["kind"] == "window")
check("Its energy table counts the model's own windows and names its studs", env_["Windows"][1].startswith(f"{nwin} windows") and fx["stud"] in env_["Outside walls"][1] and f"{nwin} windows" in rv_, env_["Windows"])
check("It lists what BidLine drew as placeholders", all(Bh.T[r_["type"]]["name"] in rv_ for r_ in Bh.R.values() if r_["kind"] in ("footing", "beam", "roof")))
check("The review sheet can be left out, and a store set has none", "review" not in _sheets(m, {"off": ["review"]})[1] and "review" not in ss_)

# ---- section 179: offices and buildings from the modeler against real sets
import drawdetail, drawinside  # noqa: E402
def _bare(m):
    """A starter building with its stairs, their rails and the openings over them taken out."""
    return bim.clean({**m, "els": [{k: v for k, v in e.items() if k not in ("holes", "follow")} if e["kind"] == "floor" else e for e in m["els"] if e["kind"] not in ("stair", "railing")]})


ob_ = _bare(bim.start_building("office", 80, 50, 2))
od_, os_, om_ = _sheets(ob_)
Bo = drawsheets.Building(ob_)
ff_ = drawdetail.flat_facts(Bo)
ws2_ = os_["wallsec"][1].replace("\n", " ")
check("A flat-roofed building from the modeler has a wall section sheet after its building sections", os_["wallsec"][0] == "A-302" and os_["section"][0] == "A-301" and "NOT FOR CONSTRUCTION" in ws2_, [q["no"] for q in om_["sheets"]])
check("It names the wall and roof types the model holds, and gives levels", Bo.T[ff_[0]["type"]]["name"].upper() in ws2_.upper() and Bo.T[ff_[1]["type"]]["name"].upper() in ws2_.upper() and len(FTIN.findall(ws2_)) >= 3, ws2_[:300])
rv2_ = os_["review"][1].replace("\n", " ")
check("Its review sheet lists building code live loads and not the house table", "IBC Table 1607.1" in rv2_ and "Offices, live load" in rv2_ and "IRC" not in rv2_ and "blower door" not in rv2_.lower() and "FOR REVIEW" in rv2_)
check("And still leaves snow, wind, frost, soil and every energy value blank", rv2_.count("____") >= 8)
check("The warehouse and the modeler house keep their sets, and a pitched roof has no flat-roof wall section", ("wallsec" in wsh) == drawdetail.flat_has(drawsheets.Building(wh)) and "wallsec" not in full and "review" in full and "IRC" in full["review"][1])
check("The wall section can be left out", "wallsec" not in _sheets(ob_, {"off": ["wallsec"]})[1])
om2, _ = drawgen.build(drawgen.clean_brief({"use": "office", "sf": 2800, "offices": 4, "confs": 1}), drawlearn.sizes())
of_ = _sheets(om2)[1]
check("An office set shows the break room cabinets against their wall", "inside" in of_ and "Cabinet walls" in [q["title"] for q in _sheets(om2)[2]["sheets"]] and "Break room" in of_["inside"][1] and "Base cabinets" in of_["inside"][1], sorted(of_))
check("A store without cabinets has no such sheet, and no sheet for the reviewers", "inside" not in ss_ and "review" not in ss_ and "wallsec" not in ss_)

# ---- section 187: exits and occupants, and the panel schedule, for buildings from the modeler
import drawexit  # noqa: E402
ex_ = drawexit.study(Bo)
check("An office building from the modeler has an exits and occupants sheet", os_["mexits"][0] == "G-002" and os_["review"][0] == "G-003" and "NOT FOR CONSTRUCTION" in os_["mexits"][1] and "PEOPLE BY FLOOR AREA" in os_["mexits"][1].upper())
lv_ = {v["level"]["name"]: v for v in ex_["levels"]}
slab_ = sum(r["q"]["area"] for r in Bo.R.values() if r["kind"] == "floor" and r["level"] == "L1")
check("People are the floor's area over 150 SF each for offices", lv_["Level 1"]["people"] == math.ceil(max(slab_, sum(r["q"]["area"] for _, r in Bo.rooms(Bo.floors[0]))) / 150) and ex_["total"] == sum(v["people"] for v in ex_["levels"]), (lv_["Level 1"]["people"], slab_))
nd_ = [e for e in ob_["els"] if e["kind"] == "door" and e["type"] == "D-AL-3070"]
check("The ways out of the ground floor are the model's outside doors, by their clear width", len(lv_["Level 1"]["exits"]) == len(nd_) == 2 and all(e["clear"] == 34 and e["serves"] == 170 for e in lv_["Level 1"]["exits"]) and "EXIT 1" in os_["mexits"][1] and "EXIT 2" in os_["mexits"][1])
check("The walk to an outside door is measured and under the limit", ex_["walk"] and 20 < ex_["walk"]["far"] < 120 and f"Farthest walk {ex_['walk']['far']:.0f} ft" in os_["mexits"][1], ex_["walk"] and ex_["walk"]["far"])
so_ = drawexit.study(drawsheets.Building(bim.clean(bim.start_building("office", 80, 50, 2))))
sl_ = next(v for v in so_["levels"] if v["level"]["name"] == "Level 2")
check("The stair of an office from the modeler is the way out of its second floor", len(sl_["exits"]) == 1 and not any(not ok and t.startswith("Level 2") and "0 stairs" in t for ok, t in so_["checks"]), sl_["exits"])
# ob_ is the bare office: no stair in it
check("A second floor without a stair in the model is flagged", not next(v for v in ex_["levels"] if v["level"]["name"] == "Level 2")["exits"] and any(not ok and t.startswith("Level 2") and "0 stairs" in t for ok, t in ex_["checks"]) and "Fix" in _sheets(ob_)[1]["mexits"][1])
wx_ = drawexit.study(drawsheets.Building(wh))
check("A warehouse counts 500 SF a person and its overhead doors are not ways out", wx_["main"] == "warehouse" and wx_["levels"][0]["rows"][0][2] == 500 and len(wx_["levels"][0]["exits"]) == 2 and "mexits" in wsh, (wx_["main"], len(wx_["levels"][0]["exits"])))
check("A house from the modeler and a store fit-out have no such sheet, and it can be left out", "mexits" not in full and "mexits" not in ss_ and "mexits" not in _sheets(ob_, {"off": ["mexits"]})[1])
check("Thresholds for the number of ways out", [drawexit.needed(n) for n in (1, 49, 50, 500, 501, 1001)] == [1, 1, 2, 2, 3, 4])
obp_ = bim.clean({**ob_, "els": ob_["els"] + [{"id": "pnl", "kind": "item", "type": "I-PANEL", "level": "L1", "p": [40.0, 22.5], "rot": 0}]})
pp_ = _sheets(obp_)[1]
pt_ = pp_["panel"][1].replace("\n", " ")
check("With a panel placed, an office building gets a panel schedule that reads as a new 120/208 V panel, not a home's load center", "Panel P-1, 225 A, 120/208 V".upper() in pt_.upper() and "LOAD CENTER" not in pt_.upper() and "range, dryer" not in pt_ and "SERVICE CONDUCTORS" in pt_ and "panel" not in os_)
cc_ = drawmep.circuits(obp_, bim.solve(obp_, geometry=False))
check("Its circuits carry no arc-fault mark, and a house keeps them", not cc_["home"] and not any(r["arc"] for r in cc_["rows"]) and drawmep.circuits(m, bim.solve(m, geometry=False))["home"] and "LOAD CENTER" in hs["panel"][1].upper())

# ---- section 191: the light fixture schedule
fxr_ = drawmep.fixtures(Bh)
lt_ = sum(1 for e in m["els"] if e["kind"] == "item" and any(str(c[0]).startswith("LT-") for c in Bh.T[e["type"]].get("cost") or []))
check("A house's panel sheet has a light fixture schedule that counts the model's own lights", "LIGHT FIXTURE SCHEDULE" in hs["panel"][1].upper() and lt_ > 10 and sum(int(r[3]) for r in fxr_) == lt_ and all(r[1] in hs["panel"][1] for r in fxr_), (lt_, fxr_))
check("It gives marks and price codes and leaves watts blank", [r[0] for r in fxr_] == [f"L{j}" for j in range(1, len(fxr_) + 1)] and all(r[4] == "" and r[5].startswith("LT-") for r in fxr_) and "no watts" in hs["panel"][1].replace("\n", " "))
fxo_ = drawmep.fixtures(drawsheets.Building(om2))
check("An office set has it too, with troffers, exit signs and emergency lights", "LIGHT FIXTURE SCHEDULE" in of_["panel"][1].upper() and {"LT-TROFFER", "LT-EXIT", "LT-EM"} <= {r[5] for r in fxo_}, fxo_)
check("And an office building from the modeler with a panel placed", "LIGHT FIXTURE SCHEDULE" in pp_["panel"][1].upper() and "LED troffer" in pp_["panel"][1])

# ---- section 206: door hardware sets, stair and roof edge details, sales counters
import drawcounter, drawhard, drawstair, drawwell, fitsheets  # noqa: E402
flat_ = lambda q: re.sub(r"\s+", " ", q[1])
hq_, ho_ = drawhard.sets(Bh)
leafs_ = [i for i, r in Bh.R.items() if r["kind"] == "door" and Bh.T[r["type"]].get("leaf")]
check("Every door with a leaf has one hardware set, and every set lists parts and doors", set(leafs_) <= set(ho_) and sum(len(q["doors"]) for q in hq_) == len(ho_) and all(q["parts"] and q["doors"] for q in hq_), [(q["id"], q["doors"]) for q in hq_])
check("The door schedule names each door's set and the next sheet lists them", all(f"{q['id']} {q['name']}".upper() in flat_(hs["hardware"]).upper() and q["id"] in hs["schedules"][1] for q in hq_) and hs["hardware"][0] == "A-602" and "NOT FOR CONSTRUCTION" in hs["hardware"][1])
hing_ = [(q, p_) for q in hq_ for p_ in q["parts"] if p_[0].startswith("Hinges")]
check("Parts are counted for the doors that take them", hing_ and all(p_[2] == p_[1] * len(q["doors"]) for q, p_ in hing_), hing_)
check("A bedroom or bath locks for privacy, a closet does not", {q["key"] for q in hq_} >= {"entrance", "privacy", "passage"} and "Deadbolt" in hs["hardware"][1])
check("With that sheet left out the door schedule has no column for it", "Hdwe." in hs["schedules"][1] and "Hdwe." not in _sheets(m, {"off": ["hardware"]})[1]["schedules"][1])
Bs6_ = drawsheets.Building(sm)
sq_ = {q["key"]: q for q in drawhard.sets(Bs6_)[0]}
check("A store's sets follow what each door is for", {"entrance", "exit", "restroom", "storage"} <= set(sq_) and any("closer" in p_[0].lower() for p_ in sq_["restroom"]["parts"]) and "404.2" in ss_["hardware"][1], list(sq_))
cs_ = drawcounter.counters(Bs6_)
check("A store has a sales counter sheet: from above, both sides, a cut and the back counter", ss_["counter"][0] == "A-402" and all(t in flat_(ss_["counter"]) for t in ("from above", "customers' side", "clerk's side", "cut through", "Back counter", "CW-PLAM", "16 LF")), flat_(ss_["counter"])[:300])
check("The counter is 36 in high, its clerk has 36 in behind it, and customers have the clear floor", len(cs_) == 1 and all(c[0] for c in drawcounter.checks(Bs6_, cs_[0])) and cs_[0]["back"]["gap"] >= 3, drawcounter.checks(Bs6_, cs_[0]))
Bf6_ = drawsheets.Building(om2)
cr_ = drawcounter.counters(Bf6_)
check("An office has its reception desk drawn with a low section", "low section" in flat_(of_["counter"]) and "42 in" in flat_(of_["counter"]) and cr_[0]["low"] and all(c[0] for c in drawcounter.checks(Bf6_, cr_[0])) and of_["counter"][0] == "A-403", drawcounter.checks(Bf6_, cr_[0]))
check("A house set has neither a counter nor a flat roof sheet, and a stair sheet only when it has a stair", "counter" not in hs and "edge" not in hs and ("stairs" in hs) == drawstair.has(Bh))
m2s_, _ = drawgen.build(drawgen.clean_brief({"beds": 3, "stories": 2}), drawlearn.sizes())
st_ = _sheets(m2s_, {"off": ["plumbing", "riser", "air", "airsched", "electrical", "panel"]})[1]
Bt_ = drawsheets.Building(m2s_)
ck_ = drawstair.checks(Bt_)
sr_ = drawstair.stairs(Bt_)[0][1]["q"]
check("A two-story house has stair details at the model's own rise and run", st_["stairs"][0] == "A-502" and f"{sr_['riser_in']:.2f} in" in flat_(st_["stairs"]) and all(t in flat_(st_["stairs"]) for t in ("Handrail on a wall", "Top of the stair", "Guard at the opening", "R311.7")))
check("Its stair keeps the usual limits: rise, tread, width, headroom, rails", ck_ and all(c[0] is not False for c in ck_) and {"Riser", "Tread", "Headroom", "Rail on the stair", "Openings in the rail"} <= {c[2] for c in ck_}, ck_)
eb_ = json.loads(json.dumps(ob_))
l0_, l1_ = [v["id"] for v in eb_["levels"][:2]]
eb_["els"] += [{"id": "st1", "kind": "stair", "type": "S-STEEL", "level": l0_, "p": [24, 20], "dir": 0, "w": 4}]
for e in eb_["els"]:
    if e["kind"] == "wall" and e["level"] == l1_ and Bo.T[e["type"]].get("ext"):
        e.pop("top", None)
        e["height"] = round(Bo.R[ff_[1]["id"]]["z"][1] - Bo.R[e["id"]]["z"][0] + 2.5, 3)
    if e.get("type") == "I-RTU":
        e["p"] = [6, 6]
eb_ = bim.clean(eb_)
Be_ = drawsheets.Building(eb_)
eo_ = _sheets(eb_)[1]
check("A flat-roofed building has roof edge details, with no parapet where the model has none", drawstair.parapet(Bo) == 0 and "none" in flat_(os_["edge"]) and "not in the model or the price" in flat_(os_["edge"]) and "RF-FASCIA" in os_["edge"][1] and os_["edge"][0] == "A-501")
check("Walls that stand above the roof are drawn as the parapet they are", abs(drawstair.parapet(Be_) - 30) < .2 and "from the model" in flat_(eo_["edge"]) and "RF-FASCIA" not in eo_["edge"][1], drawstair.parapet(Be_))
check("A rooftop unit near the edge is named, one far from it is not", drawstair.near_edge(Be_) and drawstair.near_edge(Be_)[0][1] < 10 and not drawstair.near_edge(Bo) and "stands" in flat_(eo_["edge"]) and "No equipment in the model stands" in flat_(os_["edge"]))
eck_ = {c[2]: c for c in drawstair.checks(Be_)}
check("A steel stair in one run of 13 ft is told to have a landing, by the building code", eck_["Rise between landings"][0] is False and eck_["Tread"][0] and "1011" in eo_["stairs"][1] and eo_["stairs"][0] == "A-502", eck_)
check("The new sheets can be left out", not {"edge", "stairs", "hardware"} & set(_sheets(eb_, {"off": ["edge", "stairs", "hardware"]})[1]))
sd6_ = _sheets(sm, {"size": "11x17"})[0]
check("On a small sheet nothing runs off, and a detail's title says it was shrunk", all(0 < w[0] and w[2] < p_.rect.width and 0 < w[1] and w[3] < p_.rect.height for p_ in sd6_ for w in p_.get_text("words")) and any("shrunk to 50%" in re.sub(r"\s+", " ", p_.get_text()) for p_ in sd6_))

# ---- section 210: fixture marks on the plans, storefront sizes, the walk from upper floors, rooftop unit circuits
lm_ = drawmep.light_marks(Bh)
check("Each light on a house's plans carries its mark from the fixture schedule and its circuit", set(lm_.values()) == {r[0] for r in drawmep.fixtures(Bh)} and re.search(r"\bL1-\d+\b", "".join(v[1] for k_, v in hs.items() if k_ == "electrical")) and "light fixture schedule on sheet E-601" in flat_(hs["electrical"]), lm_)
nop_ = _sheets(m, {"off": ["panel"]})[1]["electrical"][1]
check("With no panel sheet there is no mark to look up", not re.search(r"\bL1\b", nop_))
tro_ = drawmep.light_marks(Bs6_)["I-TROFFER"]
check("A store's ceiling plan marks every light", len(re.findall(rf"^{tro_}$", ss_["ceiling"][1], re.M)) == sum(e.get("type") == "I-TROFFER" for e in sm["els"]), tro_)
gl_ = fitsheets.glass(Bs6_)
front_ = [r for r in Bs6_.R.values() if r["kind"] == "window" and Bs6_.T[r["type"]]["id"] == "FT-SFW"]
check("The storefront sheet lists the glass in the front by the model's own sizes", "GLASS IN THE FRONT" in ss_["storefront"][1] and sum(int(r[1]) for r in gl_ if r[0] != "Door") == len(front_) and abs(sum(float(r[3].replace(",", "")) for r in gl_ if r[0] != "Door") - sum(r["plan"]["w"] * (r["z"][1] - r["z"][0]) for r in front_)) < 1.5, gl_)
check("Glass in a door, beside one, or large and low is named as safety glass", next(r for r in gl_ if r[0] == "Door")[4] == "in a door" and "large and low" in gl_[0][4] and "within 24 in of a door" in gl_[0][4])
Bs9_ = drawsheets.Building(drawgen.build(drawgen.clean_brief({"use": "store", "sf": 6000}), drawlearn.sizes())[0])
check("Openings of one mark share one row of the glass table", len({r[0] for r in fitsheets.glass(Bs9_)}) == len(fitsheets.glass(Bs9_)), fitsheets.glass(Bs9_))
check("The glass table is on a small sheet too", "GLASS IN THE FRONT" in _sheets(sm, {"size": "24x18", "off": ["plan", "ceiling", "power", "plumbing", "air"]})[1]["storefront"][1])
check("The openings of the front are dimensioned", all(drawsheets.feet(r["plan"]["w"]) in ss_["storefront"][1] for r in front_))
w3_ = json.loads(json.dumps(_bare(bim.start_building("office", 80, 50, 3))))
lv3_ = [v["id"] for v in w3_["levels"]]
for n_ in (0, 1):
    w3_["els"] += [{"id": f"st{n_}", "kind": "stair", "type": "S-STEEL", "level": lv3_[n_], "p": [14, 25], "dir": 0, "w": 4}, {"id": f"rl{n_}", "kind": "railing", "type": "H-HAND", "level": lv3_[n_], "stair": f"st{n_}", "side": "left"}]
    for e in w3_["els"]:
        if e["kind"] == "floor" and e["level"] == lv3_[n_ + 1]:
            e["holes"] = [[[13, 23], [34.4, 23], [34.4, 27], [13, 27]]]
w3_ = bim.clean(w3_)
B3_ = drawsheets.Building(w3_)
g3_ = drawexit.study(B3_)
wk_ = [v["walk"] for v in g3_["levels"]]
st_q = B3_.R["st0"]["q"]
slope_ = math.hypot(st_q["run"], st_q["height"])
foot_ = drawexit.ends(B3_.R["st0"])[0][0]
check("The walk from a floor above goes down the stair and on to an outside door", all(wk_) and wk_[0]["steps"] == 0 and abs(wk_[1]["steps"] - slope_ - foot_) < 2 and wk_[1]["far"] > wk_[1]["steps"] > slope_, [(w["far"], w["steps"]) for w in wk_ if w])
check("From the third floor it takes both stairs", wk_[2]["steps"] > wk_[1]["steps"] + slope_ + 15 and wk_[2]["far"] > wk_[1]["far"] and any("Level 3: the farthest walk" in t for ok, t in g3_["checks"]))
check("A floor no stair reaches says its walk was not measured", drawexit.study(Bo)["levels"][1]["walk"] is None and "The walk from Level 2 was not measured" in flat_(os_["mexits"]))
up_ = bim.clean({**w3_, "els": [e for e in w3_["els"] if e["id"] not in ("st1", "rl1")]})
check("With one stair gone the floor above it has no walk, and the one below keeps its own", [bool(v["walk"]) for v in drawexit.study(drawsheets.Building(up_))["levels"]] == [True, True, False])
rt_ = [r for r in drawmep.of(drawsheets.Building(obp_))["rows"] if r["name"].startswith("RTU-")]
check("A rooftop unit of a building from the modeler has a three-pole circuit in its panel", len(rt_) == sum(e.get("type") == "I-RTU" for e in obp_["els"]) == 1 and rt_[0]["poles"] == 3 and rt_[0]["amp"] == 35 and "RTU-1, 5 ton rooftop unit" in flat_(pp_["panel"]), rt_)

# ---- section 216: stair plans and section, turned stairs, the modeler's truss spacing, hand-laid sheets at their own scales
ws_ = bim.clean(bim.start_building("office", 80, 50, 3))
Bw_ = drawsheets.Building(ws_)
_, sw_, mw_ = _sheets(ws_, {"off": ["electrical", "plumbing", "air", "review", "framing"]})
stk_ = drawwell.stacks(Bw_)
turn_ = stk_[0][0][1]
pg_ = flat_(sw_["stairplan"])
nr_ = [g["n"] for g in drawwell.frame(Bw_, *stk_[0][0])[0]["legs"]]
check("Stairs over each other share one sheet, with a plan of every floor and a section", len(stk_) == 1 and len(stk_[0]) == 2 and turn_["q"]["flights"] == 2 and all(f"Level {n}" in pg_ for n in (1, 2, 3)) and "Section up the stair" in pg_)
check("Its section counts the risers of each flight, all the stair's risers together", sum(nr_) == turn_["q"]["risers"] and all(f"{n} risers at" in pg_ or f"{n} R =" in pg_ for n in nr_) and all(f"{n - 1} treads at 11 in" in pg_ for n in nr_), nr_)
check("The floor plans say where the stair is drawn larger", f"See {sw_['stairplan'][0]}" in sw_["plan"][1])
check("The walk on a stair that turns counts its landing", drawwell.walk(turn_) > math.hypot(turn_["q"]["run"], turn_["q"]["height"]) + 3 and abs(drawwell.walk(B3_.R["st0"]) - slope_) < .01, drawwell.walk(turn_))
hw_ = drawsheets.Building(bim.clean(bim.start_building("house", 24, 40, 2)))
(ih_, rh_), = drawstair.stairs(hw_)
hr_ = drawwell.headroom(hw_, ih_, rh_)
check("Headroom of a stair that turns is measured, and is the modeler's own figure", hr_ and hr_[0] * 12 >= 80 and abs(hr_[0] - bim.bimstair.clearance(hw_.E[ih_], hw_.T[rh_["type"]], rh_["q"]["height"], rh_["z"][0], [(j, f["z"][0], f["plan"]["poly"], f["plan"].get("holes") or []) for j, f in hw_.R.items() if f["kind"] == "floor" and f["z"][0] > rh_["z"][0] + 3])[0]) < .01, hr_)
shut_ = json.loads(json.dumps(ws_))
for e in shut_["els"]:
    if e["kind"] == "floor":
        e["holes"] = []
shut_ = _sheets(bim.clean({**shut_, "els": [e for e in shut_["els"] if e["kind"] != "railing"]}), {"off": ["electrical", "plumbing", "air", "review", "framing", "plan"]})[1]
check("A floor closed over the stair is named on both stair sheets", "This floor has no opening over the stair" in flat_(shut_["stairplan"]) and "the floor above is not open" in flat_(shut_["stairs"]))
bad = []
for nm, o in {"L": {"shape": "L"}, "right": {"shape": "L", "turn": "right"}, "rest": {"shape": "straight", "rest": True}, "winding": {"shape": "L", "wind": 3}, "one": {"shape": "straight"}, "skew": {"shape": "U", "dir": 37}, "spiral": {"shape": "spiral", "w": 3}}.items():
    m_ = json.loads(json.dumps(bim.start_building("office", 80, 50, 2)))
    st_ = next(e for e in m_["els"] if e["kind"] == "stair")
    st_.pop("shape", None)
    st_.update({"p": [34, 20], "dir": 0, **o})
    m_ = bim.clean({**m_, "els": [e for e in m_["els"] if e["kind"] != "railing"]})
    q_ = _sheets(m_, {"off": ["electrical", "plumbing", "air", "review", "framing", "plan", "schedules", "hardware", "edge", "mexits", "elevations", "section", "roof", "foundation"]})[1]
    if ("stairplan" in q_) == (nm == "spiral"):
        bad.append(nm)
check("Stairs of every shape are drawn on the sheet, and a spiral is left out", not bad, bad)
rm_ = bim.clean(bim.start_building("house", 44, 28, 1))
rf_ = next(e for e in rm_["els"] if e["kind"] == "roof")
rf_.update({"shape": "gable", "pitch": 6})
rm_ = bim.clean(rm_)
got_ = {}
for oc_ in (None, 2.0, 1.6):
    m_ = json.loads(json.dumps(rm_))
    if oc_:
        lay_ = bimjoist.lay(m_, bim.solve(m_, geometry=False), bim.types_of(m_), rf_["id"], oc=oc_)
        next(e for e in m_["els"] if e["id"] == rf_["id"])["frame"] = lay_["frame"]
    m_ = bim.clean(m_)
    p_ = drawroof.plan(drawsheets.Building(m_), rf_["id"])
    got_[oc_] = (len(p_["sticks"]), lay_["report"]["joists"] if oc_ else None)
check("The roof framing plan uses the truss spacing typed in the modeler, and counts the same trusses", got_[None][0] == got_[2.0][0] == got_[2.0][1] and got_[1.6][0] == got_[1.6][1] > got_[2.0][1], got_)
rs_ = _sheets(m_, {"off": ["electrical", "plumbing", "air", "review", "plan", "schedules"]})[1]
check("And says so", "AT 19.2 IN OC" in rs_["roofframe"][1] and "trusses 19.2 in on center" in flat_(rs_["roofframe"]))
own_ = {**m_, "layouts": [{"id": "s1", "name": "Mine", "views": [{"kind": "plan", "ref": m_["levels"][0]["id"], "x": .02, "y": .02, "scale": 1 / 8}, {"kind": "table", "ref": "Walls", "x": .6, "y": .1}]}]}
ow_ = _sheets(bim.clean(own_), {"off": ["electrical", "plumbing", "air", "review", "plan", "schedules", "roof"]})[1]["own"]
check("A sheet laid out by hand prints at the scales under its views, with nothing cut off", "Scales are as noted under each view." in flat_(ow_) and "times 0" not in ow_[1] and "Mullions, ft" in ow_[1], ow_[1][-300:])
full_ = {**own_, "layouts": [{"id": "s1", "name": "Mine", "views": [{"kind": "plan", "ref": m_["levels"][0]["id"], "x": .02 + .3 * (n % 3), "y": .02 + .45 * (n // 3), "scale": 1 / 4} for n in range(6)]}]}
fw_ = _sheets(bim.clean(full_), {"off": ["electrical", "plumbing", "air", "review", "plan", "schedules", "roof"]})[1]["own"]
check("One too full for that is shrunk whole and says by how much", re.search(r"times 0\.\d\d for this sheet size", flat_(fw_)), flat_(fw_)[-200:])

# ---- section 223: headroom under the next flight, the whole building around a suite
hd_ = drawwell.headroom(Bw_, *stk_[0][0])
lb_ = drawsheets.Building(ws_)
ls_ = drawwell.stacks(lb_)[0]
lb_.R[ls_[1][0]]["tri"][..., 2] -= 6                                  # the upper stair 6 ft lower than its floor
lh_ = drawwell.headroom(lb_, *ls_[0])
under_ = lambda B, i, x, y, z: min((float(sum(w * v for w, v in zip(b, t[:, 2]))) - z for t in B.R[i]["tri"] for b in [drawwell_bary(t, x, y)] if b and sum(w * v for w, v in zip(b, t[:, 2])) > z + .5), default=None)
def drawwell_bary(t, x, y):
    (x0, y0), (x1, y1), (x2, y2) = (tuple(p[:2]) for p in t)
    d = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
    if abs(d) < 1e-6:
        return None
    a, b = ((y1 - y2) * (x - x2) + (x2 - x1) * (y - y2)) / d, ((y2 - y0) * (x - x2) + (x0 - x2) * (y - y2)) / d
    return (a, b, 1 - a - b) if min(a, b, 1 - a - b) >= -1e-6 else None
by_ = under_(Bw_, stk_[0][1][0], *hd_[1], hd_[2])
check("A stair under another is measured up to that flight, not called open", hd_[3] == "stair" and 10 < hd_[0] < 13 and abs(hd_[0] - by_) < .01 and f"{hd_[0] * 12:.0f} in clear" in pg_, (hd_, by_))
check("The top stair has nothing over it", drawwell.headroom(Bw_, *stk_[0][1]) is None and any(c[2] == "Headroom" and c[3] == "open above" for c in drawstair.checks(Bw_)))
check("Two stairs too close over each other are marked to fix", lh_[3] == "stair" and lh_[0] * 12 < 80 and any(c[0] is False and c[2] == "Headroom" and "next flight" in c[3] for c in drawstair.checks(lb_)), (lh_, drawstair.checks(lb_)))
rd_ = lambda t: drawgen.read_brief(t)[0]
a_, b_, c_ = rd_("Store, 30 x 80 ft, in a 180 ft wide strip mall, 60 ft from the left end"), rd_("2,400 sf office, 4 private offices, right end of a 60 ft long building"), rd_("Store, 40 ft wide, in an old building, two fitting rooms")
check("A sentence can name the whole building and the place in it", (a_["width"], a_["bldg"], a_["bldg_left"]) == (30, 180, 60) and (b_["bldg"], b_["bldg_at"]) == (60, "right") and "bldg" not in c_, (a_, b_, c_))
def whole_(b, **o):
    b = drawgen.clean_brief(b)
    m, i = drawgen.build(b, drawlearn.sizes(b["rooms"]), {})
    return m, i, drawsheets.pdf(m, drawlearn.habits(), {"project": "T", "lines": [], "building": i["building"]}, {"off": ["electrical", "panel", "air", "airsched", "plumbing", "riser", "schedules", "ceiling", "power", "restroom", "exits", *o.get("off", [])]})
def text_(d, key):
    j = next((j for j, q in enumerate(d[1]["sheets"]) if q["key"] == key), None)
    return "" if j is None else flat_((0, pymupdf.open("pdf", d[0])[j].get_text()))
wm_, wi_, wd_ = whole_(a_)
wt_ = text_(wd_, "whole")
check("The sheet of the whole building gives its width, the suite's and what is on both sides", wi_["building"] == {"w": 180, "left": 60, "sure": True} and all(t in wt_ for t in ("Whole front, from the street", "Where the suite is", "Rear of the suite", "180'-0\"", "30'-0\"", "60'-0\"", "90'-0\"", "17%", "OTHER TENANTS", "NOT FOR CONSTRUCTION")) and "not given" not in wt_, wt_[:400])
check("The rear wall has its own name, not the front's", "Existing masonry, left in place" in wt_ and "cleaned" not in wt_)
wm2_, wi2_, wd2_ = whole_({**a_, "bldg": "", "bldg_left": ""})
check("Without a width there is no such sheet, and the suite is the same", not text_(wd2_, "whole") and wm2_["els"] == wm_["els"] and not text_(whole_(a_, off=["whole"])[2], "whole"))
check("A place that was not given is said to be a guess", "not given, so it is drawn in the middle" in text_(whole_({**a_, "bldg_left": ""})[2], "whole"))
said = []
for q in ({"bldg": 25}, {"bldg": 80, "bldg_left": 60}):
    try:
        whole_({**a_, **q})
    except drawgen.DrawError as e:
        said.append(str(e))
check("A suite wider than its building is refused in plain words", len(said) == 2 and "25 ft wide" in said[0] and "60 ft from the left end" in said[1], said)
nm_, ni_, _ = whole_({"use": "store", "sf": 2000, "bldg": 26})
check("A suite with no width given stays within its building", ni_["size"][0] == 26 and ni_["building"]["left"] == 0, ni_["size"])

box_ = open(os.path.join(os.path.dirname(drawsheets.__file__), "static", "drawings", "app.js"), encoding="utf-8").read()
ask_ = {k for q in re.findall(r"const (?:ALL|FIT) = (.*)", box_) for k in re.findall(r"\['(\w+)'", q)}
pid3 = C.post("/api/projects", json={"name": "Sheet choice test"}).get_json()["id"]
C.put(f"/api/projects/{pid3}/model", json={"model": ws_})
C.put(f"/api/projects/{pid3}/drawings/options", json={"off": sorted(ask_)})
kept_ = (store.load_project(pid3).get("drawings") or {}).get("options", {}).get("off") or []
check("Every sheet the window offers to leave out can be left out", len(ask_) > 30 and ask_ == set(kept_), sorted(ask_ - set(kept_)))

pid2 = C.post("/api/projects", json={"name": "Modeler drawing test", "location": "Sample town", "kind": "gc"}).get_json()["id"]
p2 = store.load_project(pid2)
p2["bim"] = {"model": mh}
store.save_project(p2)
U2 = f"/api/projects/{pid2}/drawings"
d2 = C.get(U2).get_json()
check("The window lists the modeler's sheets for a project's model", {"msite", "alts", "own"} <= {q["key"] for q in d2.get("sheets") or []}, [q["key"] for q in d2.get("sheets") or []] or d2)
d2 = C.put(U2 + "/options", json={"off": ["alts", "own"]}).get_json()
check("And leaves out the ones switched off", {"msite"} == {"msite", "alts", "own"} & {q["key"] for q in d2.get("sheets") or []}, [q["key"] for q in d2.get("sheets") or []] or d2)

# ---- section 229: two-story houses of 1,500 to 1,850 SF
import smalltwo
rd_ = lambda t: drawgen.read_brief(t)
a_, b_, c_ = rd_("1,600 sf two-story house, 3 bed 2 bath"), rd_("1,600 sf two-story house, 4 bedrooms"), rd_("1,300 sf two-story house, 2 bedrooms")
check("A small two-story house is read, and what it cannot hold is said", not any("SF" in t for t in a_[1]) and any("1,850 SF" in t for t in b_[1]) and any("1,500 SF" in t for t in c_[1]), (a_[1], b_[1], c_[1]))
cl_ = lambda **k: drawgen.clean_brief({"stories": 2, "beds": 3, "baths": 2, **k})
check("A small house keeps its size, one with more in it starts at 1,850 SF", [q["sf"] for q in (cl_(sf=1600), cl_(sf=1200), cl_(sf=1600, beds=4), cl_(sf=1600, garage=1, over=True), cl_(sf=1600, baths=3), cl_(sf=1600, basement=True))][:3] == [1600, 1500, 1850] and cl_(sf=1600, baths=3)["sf"] == 1850 and cl_(sf=1600, garage=1, over=True)["sf"] > 1850 and cl_(sf=1600, basement=True)["sf"] == 1600)
bad_ = []
sm_ = {}
for n_, (bd_, ba_, sf_, g_) in enumerate(((2, 1, 1500, 0), (2, 2, 1640, 1), (3, 1, 1720, 2), (3, 2, 1849, 0), (3, 2, 1700, 0), (3, 2, 1800, 2))):
    q = cl_(beds=bd_, baths=ba_, sf=sf_, garage=g_, walls=("siding", "brick", "vinyl")[n_ % 3], mirror=bool(n_ % 2), roof=("gable", "hip")[n_ == 2])
    m_, i_ = sm_[n_] = drawgen.build(q, drawlearn.sizes())
    c = bim.clean(m_)
    s = bim.solve(c)
    names = [e["name"] for e in c["els"] if e["kind"] == "room" and e["level"] == "L2"]
    fail = [t for ok, t in drawgen.checks(m_) if not ok]
    st = [e for e in c["els"] if e["kind"] == "stair"]
    hole = [h for e in c["els"] if e["kind"] == "floor" and e["level"] == "L2" for h in e.get("holes") or []]
    shell = [x["poly"] for x in s["shells"] if x["level"] == "L1"]
    over = lambda p: any(min(x for x, _ in h) < p[0] < max(x for x, _ in h) and min(y for _, y in h) < p[1] < max(y for _, y in h) for h in hole)
    hang = [e["type"] for e in c["els"] if e["kind"] == "item" and e.get("level") == "L1" and e["type"] in ("DG-LIGHT", "DG-SMCO", "DG-REG", "DG-RET") and over(e["p"])]
    mids = [((a[0] * (4 - j) + b[0] * j) / 4, (a[1] * (4 - j) + b[1] * j) / 4) for e in c["els"] if e["kind"] == "duct" and e["level"] == "L1" for a, b in zip(e["path"], e["path"][1:]) for j in (1, 2, 3)]
    out = [p for p in mids if over(p) or not any(bim.G.inside(p, P) for P in shell)]
    turned = len(st) == 1 and st[0].get("shape") == "U"
    if fail or hang or out or not hole or not turned or sum(x.startswith(("Bedroom", "Primary")) and "loset" not in x for x in names) != bd_ or abs(i_["heated"] - sf_) > 120 or i_["size"][0] - (0 if not g_ else 30) > 30:
        bad_.append((q["sf"], bd_, ba_, g_, fail, hang, out[:2], names, i_["heated"], i_["size"]))
check("Small two-story houses hold their rooms, pass the checks and keep lights, outlets and ducts off the open stair", not bad_, bad_[:2])
d_ = drawsheets.pdf(sm_[4][0], drawlearn.habits(), {"project": "T", "lines": []}, {})
pg_ = [p.get_text() for p in pymupdf.open("pdf", d_[0])]
check("A small house gets the full two-story set, each sheet marked not for construction", len(pg_) >= 28 and all("NOT FOR CONSTRUCTION" in t for t in pg_) and {"A-102", "A-402", "S-102", "M-102"} <= {q["no"] for q in d_[1]["sheets"]}, [q["no"] for q in d_[1]["sheets"]])

# ---- section 233: gas heating, hot water and cooking
import drawgas, finish
tab_ = {50: (72, 151, 284, 583), 60: (65, 137, 257, 528), 70: (60, 126, 237, 486)}
check("Gas pipe carries what the published table says, within 1.5%", all(abs(drawgas.capacity(n, L) - v) < .015 * v for L, V in tab_.items() for n, v in zip(("1/2 in", "3/4 in", "1 in", "1-1/4 in"), V)), {L: [round(drawgas.capacity(n, L)) for n in ("1/2 in", "3/4 in", "1 in", "1-1/4 in")] for L in tab_})
check("The kind of heat is read from a sentence, and electric stands without one", [drawgen.clean_brief(drawgen.read_brief(t)[0])["heat"] for t in ("3 bed 2 bath house with gas heat", "3 bed 2 bath house", "3 bed 2 bath all electric house")] == ["gas", "electric", "electric"])
bad_, gas_ = [], {}
for n_, q in enumerate(({"beds": 3, "baths": 2, "garage": 2}, {"beds": 3, "baths": 2, "walls": "brick"}, {"stories": 2, "beds": 3, "baths": 2, "sf": 1700, "garage": 2}, {"stories": 2, "beds": 4, "baths": 3, "garage": 2, "basement": True}, {"stories": 2, "beds": 5, "baths": 3, "sf": 3000, "garage": 2, "over": True})):
    m_, i_ = gas_[n_] = drawgen.build(drawgen.clean_brief({**q, "heat": "gas"}), drawlearn.sizes())
    B_ = drawsheets.Building(m_)
    s_ = drawgas.study(B_)
    lo_ = B_.main[0]["id"]
    sh_ = [x["poly"] for x in B_.sol["shells"] if x["level"] == lo_]
    it_ = lambda y: [e for e in B_.m["els"] if e.get("type") == y]
    fl_, gm_ = it_("DG-FLUE"), it_("DG-GMETER")
    fail = [t for ok, t in drawgen.checks(m_) if not ok]
    out_ = len(fl_) == len(gm_) == 1 and not any(bim.G.inside(p, P) for p in (fl_[0]["path"][-1], gm_[0]["p"]) for P in sh_) and math.dist(fl_[0]["path"][-1], gm_[0]["p"]) > 3
    names = [r["name"].split()[0] for r in s_["rows"]]
    small = [r["name"] for r in s_["rows"] if drawgas.capacity(r["size"], s_["run"]) < r["mbh"]]
    if fail or not out_ or s_["lost"] or small or any(r["gap"] > .1 or not r["where"] for r in s_["rows"]) or not {"Range", "Dryer", "Water", "Furnace"} <= set(names) or it_("DG-240") and any((e.get("mark") or "").startswith(("Range", "Dryer", "Water")) for e in it_("DG-240")):
        bad_.append((q, fail, out_, s_["lost"], small, names))
check("Every gas appliance is reached by pipe that carries its load, with the meter and the vent outside and apart", not bad_, bad_[:2])
d_ = drawsheets.pdf(gas_[0][0], drawlearn.habits(), {"project": "T", "lines": []}, {})
no_ = [q["no"] for q in d_[1]["sheets"]]
pg_ = [p.get_text() for p in pymupdf.open("pdf", d_[0])]
check("A gas house has its gas piping sheet, no air handler in its words, and the mark on every sheet", "P-602" in no_ and "GAS APPLIANCES" in pg_[no_.index("P-602")] and all("NOT FOR CONSTRUCTION" in t and "air handler" not in t for t in pg_), [n for n, t in zip(no_, pg_) if "air handler" in t])
el_ = drawgen.build(drawgen.clean_brief({"beds": 3, "baths": 2, "garage": 2}), drawlearn.sizes())[0]
check("An electric house has no gas in it and no gas sheet", not any(e.get("type") in ("DG-GAS", "DG-FLUE", "DG-GMETER", "DG-GCONN") for e in el_["els"]) and "P-602" not in [q["no"] for q in drawsheets.pdf(el_, drawlearn.habits(), {"project": "T", "lines": []}, {})[1]["sheets"]])
fin_ = {}
for n_ in ("electric", "gas"):
    pid_ = C.post("/api/projects", json={"name": f"Heat {n_}", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
    C.post(f"/api/projects/{pid_}/drawings/make", json={"brief": {"beds": 3, "baths": 2, "garage": 2, "heat": n_}})
    C.post(f"/api/projects/{pid_}/drawings/source", json={"copy": True})
    C.post(f"/api/projects/{pid_}/model/send/model", json={})
    p_ = store.load_project(pid_)
    fin_[n_] = ({x["code"] for x in p_["takeoff"]}, {x["code"]: x["on"] for x in finish.state(p_)["lines"]})
G_ = ("HV-FURNACE", "PL-GAS", "PL-GASCONN")
check("Finish the estimate adds no gas furnace or gas pipe to an electric house, and none twice to a gas house", not set(G_) & fin_["electric"][0] and not any(fin_["electric"][1].get(c) for c in G_) and set(G_) <= fin_["gas"][0] and not any(fin_["gas"][1].get(c) for c in (*G_, "HV-DIFF")), {k: [(c, v[1].get(c)) for c in G_] for k, v in fin_.items()})
# ---- section 241: small restaurants
import collections, drawkitchen, drawexit, drawhard, restaurant
said_ = {t: drawgen.read_brief(t) for t in ("restaurant, 2,400 sf, 60 seats", "taqueria with a patio, seats 40, order at the counter", "bistro in an old office, table service, two restrooms", "store with a small cafe", "house with a breakfast bar", "coffee shop", "former restaurant turned into an office", "sports bar and grill")}
got_ = [said_[t][0] for t in said_]
check("A sentence about a restaurant is read: size, seats, service, what stood there", got_[0] == {"use": "restaurant", "sf": 2400, "seats": 60} and got_[1] == {"use": "restaurant", "seats": 40, "service": "counter"} and got_[2] == {"use": "restaurant", "service": "table", "baths": 2, "old": "office"}
      and [q["use"] for q in got_[3:]] == ["store", "house", "restaurant", "office", "restaurant"], got_)
no_ = [said_[t][1] for t in said_]
check("What a restaurant set does not hold is said: a patio, a bar, a counter without cooking, a cafe in a store, an old kitchen", not no_[0] and "outdoor seating" in no_[1] and not no_[2] and any("cafe" in t for t in no_[3]) and any("little or no cooking" in t for t in no_[5]) and any("old kitchen" in t for t in no_[6]) and "a bar" in no_[7], no_)
bad_, rest_ = [], {}
for n_, q in enumerate(({}, {"sf": 1200, "service": "counter", "mirror": True, "sprinklers": True, "seed": 1}, {"sf": 4000, "sprinklers": True, "mirror": True}, {"seats": 40, "service": "counter"}, {"width": 32, "depth": 73, "old": "store"})):
    b_ = drawgen.clean_brief({"use": "restaurant", **q})
    m_, i_ = rest_[n_] = drawgen.build(b_, drawlearn.sizes())
    B_ = drawsheets.Building(m_)
    fail = [t for ok, t in drawgen.checks(m_, None, b_) if not ok]
    it_ = lambda *y: [e for e in B_.m["els"] if e.get("type") in y]
    ends = lambda e: (e["p"], B_.T[e["type"]])
    x_ = restaurant.exhaust(B_.m)
    s_ = drawgas.study(B_)
    c_ = drawmep.circuits(B_.m, B_.sol)
    nm_ = [r["name"] for r in c_["rows"]]
    grease = [e for e in B_.m["els"] if e["kind"] == "pipe" and B_.T[e["type"]].get("sys") == "Grease waste"]
    say = []
    if fail:
        say.append(fail)
    if len(it_("RS-HOOD")) != 1 or x_["cfm"] < x_["per"] * (float(it_("RS-HOOD")[0]["w"]) - .3) or x_["per"] != 400 or sum(e["cfm"] for e in it_("RS-EF")) < x_["cfm"] * .99 or not .7 < it_("RS-MAU")[0]["cfm"] / x_["cfm"] < .9:
        say.append(("air", {k: v for k, v in x_.items() if k != "line"}, [e.get("cfm") for e in it_("RS-EF", "RS-MAU")]))
    if s_["lost"] or any(r["gap"] > .6 or drawgas.capacity(r["size"], s_["run"]) < r["mbh"] for r in s_["rows"]) or not {"Range", "Water", "Fryer"} <= {r["name"].split()[0] for r in s_["rows"]}:
        say.append(("gas", s_["rows"]))
    if any(sum(n.startswith(k) for n in nm_) < (1 if k in ("Ice machine", "Makeup air unit", "Hood controls and lights", "Cook line controls", "Water heater controls", "Exhaust fan") else 0) for k in restaurant.POWER) or any(n.startswith("Workst") for n in nm_):
        say.append(("circuits", nm_))
    if not grease or len(it_("RS-GI")) != 1 or not any(math.dist(e["path"][-1], it_("RS-GI")[0]["p"]) < 1 or math.dist(e["path"][0], it_("RS-GI")[0]["p"]) < 1 for e in grease):
        say.append(("grease", [(e["path"][0], e["path"][-1]) for e in grease]))
    people = fitout.egress(B_.m, B_.sol)["total"]
    if (people >= 50) != bool(it_("RS-EXIT")):
        say.append(("rear exit", people))
    if say:
        bad_.append((q, say))
check("Five restaurants pass every check, with the hood's air, the gas, the circuits, the grease line and the rear exit as they should be", not bad_, bad_[:2])
one_ = drawgen.clean_brief({"use": "restaurant", "sf": 3600})
two_ = drawgen.build(one_, drawlearn.sizes())[0]
check("Over 100 people without sprinklers does not pass", any(not ok and "sprinklers from 100" in t for ok, t in drawgen.checks(two_, None, one_)) and not any(not ok and "sprinklers from 100" in t for ok, t in drawgen.checks(rest_[2][0], None, {"sprinklers": True})))
bad_ = []
for n_ in (0, 1, 4):
    d_ = drawsheets.pdf(rest_[n_][0], drawlearn.habits(), {"project": "T", "lines": []}, {})
    no_ = [q["no"] for q in d_[1]["sheets"]]
    pg_ = dict(zip(no_, (p.get_text() for p in pymupdf.open("pdf", d_[0]))))
    B_ = drawsheets.Building(rest_[n_][0])
    want_ = {"K-101": ("KITCHEN EQUIPMENT", "Three-compartment sink with drainboards"), "K-102": ("UNDER THE HOOD", "Makeup air unit"), "P-602": ("GAS APPLIANCES", "vents up through the roof"), "A-601": ("Quarry tile", "Fiberglass panels"), "P-101": ("grease interceptor",), "M-101": ("The kitchen has no return",), "G-002": ("FE-K",)}
    for no, words in want_.items():
        if no not in pg_ or any(" ".join(w.split()) not in " ".join(pg_[no].split()) for w in words):
            bad_.append((n_, no, [w for w in words if no not in pg_ or w not in " ".join(pg_[no].split())]))
    bad_ += [(n_, no, "no mark") for no, t in pg_.items() if "NOT FOR CONSTRUCTION" not in t] + [(n_, "D-101")] * (n_ == 4 and "D-101" not in pg_)
    fur_ = [no for no, t in pg_.items() if re.search(r"\bfurnace", t, re.I)]
    bad_ += [(n_, fur_, "furnace")] * bool(fur_)
check("A restaurant's sheets show its kitchen, hood, gas, finishes and grease line, each with the mark", not bad_, bad_[:4])
pid_ = C.post("/api/projects", json={"name": "Diner", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
C.post(f"/api/projects/{pid_}/drawings/make", json={"brief": {"use": "restaurant"}})
C.post(f"/api/projects/{pid_}/drawings/source", json={"copy": True})
C.post(f"/api/projects/{pid_}/model/send/model", json={})
p_ = store.load_project(pid_)
q_ = collections.Counter()
for x in p_["takeoff"]:
    q_[x["code"]] += float(x["qty"])
B_ = drawsheets.Building(p_["bim"]["model"])
n_ = lambda *y: sum(e.get("type") in y for e in B_.m["els"])
on_ = {x["code"] for x in finish.state(p_)["lines"] if x["on"]}
check("The estimate holds what the restaurant's sheets show, all of it priced, and adds no break room, second fans or second plumbing", q_["FS-ITEM"] == n_("RS-RANGE", "RS-GRID", "RS-CHAR", "RS-FRY", "RS-ICE", "RS-REACH1", "RS-REACH2") and q_["HV-EF-ROOF"] == n_("RS-EF") and q_["PL-FLRSINK"] == n_("RS-FS") and q_["PL-GASCONN"] == n_("DG-GCONN") and q_["HW-PANIC"] == 1 and q_["FS-HOODFIRE"] == 1
      and all(float(x.get("total") or 0) > 0 for x in p_["takeoff"]) and not on_ & {"CW-PLAM", "CW-CTOP", "PL-SINK", "HV-EF", "PL-WC", "PL-SAN", "PL-WH", "HV-RTU", "EL-EQUIP-CONN"}, (dict(q_), sorted(on_)))

# ---- section 255: small clinics
import clinic, drawclinic
said_ = {t: drawgen.read_brief(t) for t in ("clinic, 2,400 sf, 4 exam rooms", "doctor's office with five exam rooms, a procedure room and two provider offices", "urgent care, 3,000 sf, 6 exam rooms and an x-ray room", "dental office 2,100 sf", "store in an old clinic, 2,000 sf", "store next to a clinic", "3 bed house near a clinic", "2,400 sf office, 4 private offices", "office with 3 exam rooms, no offices, 30 x 72 ft", "restaurant in a former doctor's office", "clinic in a former store, 8 exam rooms")}
got_ = [said_[t][0] for t in said_]
check("A sentence about a clinic is read: rooms, size and what stood there; a store near one stays a store", got_[0] == {"use": "clinic", "sf": 2400, "exams": 4} and got_[1] == {"use": "clinic", "exams": 5, "offices": 2, "procedure": True}
      and [q["use"] for q in got_] == ["clinic"] * 4 + ["store", "store", "house", "office", "clinic", "restaurant", "clinic"] and got_[4]["old"] == "office" and got_[8]["offices"] == 0 and got_[8]["width"] == 30 and got_[10]["old"] == "store", got_)
no_ = [said_[t][1] for t in said_]
check("What a clinic set does not hold is said: x-ray rooms, dental chairs, more than six exam rooms", not no_[0] and not no_[1] and "x-ray" in no_[2][0] and "dental" in no_[3][0] and "more than 6 exam rooms" in no_[10], no_)
bad_, care_ = [], {}
for n_, q in enumerate(({}, {"exams": 6, "offices": 2, "mirror": True, "sprinklers": True, "seed": 1}, {"sf": 3400, "procedure": 1}, {"exams": 2, "offices": 0, "old": "office"}, {"sf": 2600})):
    b_ = drawgen.clean_brief({"use": "clinic", **q})
    m_, i_ = care_[n_] = drawgen.build(b_, drawlearn.sizes())
    B_ = drawsheets.Building(m_)
    say = [t for ok, t in drawgen.checks(m_, None, b_) if not ok]
    X_ = clinic.exam_rooms(B_.m, B_.sol)
    if q.get("exams") and sum(x["name"].startswith("Exam") for x in X_) != q["exams"] or bool(q.get("procedure")) != any(x["name"].startswith("Proc") for x in X_):
        say.append([x["name"] for x in X_])
    if any(not x["sink"] or x["clear"] < 2.66 or x["sf"] < 80 for x in X_) or not drawclinic.turning(B_, max(X_, key=lambda x: x["wide"])):
        say.append([(x["name"], x["sf"], x["clear"]) for x in X_])
    a_ = drawclinic.air(B_)
    if any(float(r[5].replace(",", "")) < float(r[4]) for r in a_ if r[5] != "Its fan") or {r[0] for r in a_ if r[5] == "Its fan"} != {r[0] for r in a_ if r[0].startswith(("Restroom", "Soiled"))}:
        say.append(a_)
    P_ = [(B_.E[i]["p"], r["type"]) for i, r in B_.R.items() if r["type"] in ("DG-RECEP", "DG-GFCI")]
    if any(not any(y == "DG-GFCI" and bim.G.inside(p, x["poly"]) for p, y in P_) for x in X_):
        say.append("no protected outlet at an exam sink")
    c_ = drawmep.circuits(B_.m, B_.sol)["rows"]
    if any(len(r["ids"]) > 8 for r in c_ if "eceptacles" in r["name"]):
        say.append([(r["name"], len(r["ids"])) for r in c_])
    if say:
        bad_.append((q, say))
check("Five clinics pass every check: rooms asked for, clear floor at the tables, a place to turn, sinks, air, fans, outlets and circuits", not bad_, bad_[:2])
why_ = []
for q in ({"width": 36, "depth": 62}, {"sf": 1800, "exams": 6}, {"width": 24, "depth": 90}):
    try:
        drawgen.build(drawgen.clean_brief({"use": "clinic", **q}), drawlearn.sizes())
        why_.append("")
    except drawgen.DrawError as e:
        why_.append(str(e))
m_ = re.search(r"need ([\d.]+) to ([\d.]+) ft of depth", why_[0])
check("Rooms that do not fit are refused with the sizes that do", m_ and "SF, for example" in why_[1] and "front of 28" in why_[2], why_)
check("and a size it names does fit", m_ and drawgen.build(drawgen.clean_brief({"use": "clinic", "width": 36, "depth": float(m_[1])}), drawlearn.sizes())[1]["size"] == [36, float(m_[1])], why_[0])
bad_ = []
for n_ in (0, 2, 3):
    d_ = drawsheets.pdf(care_[n_][0], drawlearn.habits(), {"project": "T", "lines": []}, {})
    ti_ = {q["title"]: q["no"] for q in d_[1]["sheets"]}
    pg_ = {q["title"]: " ".join(p.get_text().split()) for q, p in zip(d_[1]["sheets"], pymupdf.open("pdf", d_[0]))}
    want_ = {"Exam rooms": ("AIR CHANGES AN HOUR", "with room for a wheelchair", *(["Procedure room"] if n_ == 2 else [])), "Exits and occupants": ("Waiting room",), "Schedules": ("Sheet flooring, welded seams",), "Power and data plan": ("two paths to ground",), "Heating and cooling plan": ("Soiled holding has no return",), "Floor plan": (f"drawn larger on sheet {ti_.get('Exam rooms')}",), "Cabinet walls": ("Exam room 1", "Lab"), "Reception desk": ("36 in",)}
    for t, words in want_.items():
        if t not in pg_ or any(w not in pg_[t] for w in words):
            bad_.append((n_, t, [w for w in words if w not in pg_.get(t, "")]))
    if "Exam hall," in pg_["Cabinet walls"]:
        bad_.append((n_, "the hall shows the cabinets of the rooms"))
    bad_ += [(n_, t, "no mark") for t, x in pg_.items() if "NOT FOR CONSTRUCTION" not in x] + [(n_, "D-101")] * (n_ == 3 and "D-101" not in ti_.values())
check("A clinic's sheets show its exam rooms, air, people, floors and ground wires, each with the mark", not bad_, bad_[:4])
pid_ = C.post("/api/projects", json={"name": "Clinic", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
C.post(f"/api/projects/{pid_}/drawings/make", json={"brief": {"use": "clinic"}})
C.post(f"/api/projects/{pid_}/drawings/source", json={"copy": True})
C.post(f"/api/projects/{pid_}/model/send/model", json={})
p_ = store.load_project(pid_)
q_ = collections.Counter()
for x in p_["takeoff"]:
    q_[x["code"]] += float(x["qty"])
B_ = drawsheets.Building(p_["bim"]["model"])
n_ = lambda *y: sum(e.get("type") in y for e in B_.m["els"])
on_ = {x["code"] for x in finish.state(p_)["lines"] if x["on"]}
check("The estimate holds what the clinic's sheets show, all of it priced, and counts no sinks, cabinets, fans or outlets twice", q_["PL-SINK"] == n_("I-SINK") == 8 and q_["HV-EF-CEIL"] == n_("DG-FAN") and q_["EL-GFCI"] == n_("DG-GFCI") and q_["DATA-DROP"] == n_("FT-DATA") and q_["FLR-SHEET"] > 700
      and all(float(x.get("total") or 0) > 0 for x in p_["takeoff"]) and not on_ & {"CW-PLAM", "CW-CTOP", "PL-SINK", "HV-EF", "PL-WC", "PL-SAN", "PL-WH", "HV-RTU", "EL-RECEP", "DATA-DROP", "EL-EQUIP-CONN"}, (dict(q_), sorted(on_)))
# a clinic drawn by hand in the modeler
w_ = lambda i, t, a, b: {"id": i, "kind": "wall", "type": t, "level": "L1", "a": a, "b": b}
els_ = [w_("o0", "W-CMU8", [0, 0], [36, 0]), w_("o1", "W-CMU8", [36, 0], [36, 30]), w_("o2", "W-CMU8", [36, 30], [0, 30]), w_("o3", "W-CMU8", [0, 30], [0, 0]), w_("p0", "W-STUD4", [0, 14], [36, 14]), w_("p1", "W-STUD4", [12, 0], [12, 14]), w_("p2", "W-STUD4", [24, 0], [24, 14])]
for j, (nm, x, y) in enumerate((("Waiting", 18, 22), ("Exam 1", 6, 7), ("Exam 2", 18, 7), ("Restroom", 30, 7))):
    els_ += [{"id": f"m{j}", "kind": "room", "level": "L1", "p": [x, y], "name": nm}, {"id": f"d{j}", "kind": "item", "type": "I-DIFF", "level": "L1", "p": [x + 2, y]}, {"id": f"s{j}", "kind": "item", "type": "I-WC" if j == 3 else "I-SINK", "level": "L1", "p": [x, 1.5], "rot": 180}]
els_ += [{"id": "rf", "kind": "roof", "type": "R-TPO", "level": "L2", "shape": "flat", "poly": [[0, 0], [36, 0], [36, 30], [0, 30]]}]


def hand_(more=()):
    m = bim.clean({**bim.new_model("hand"), "levels": [{"id": "L1", "name": "Level 1", "elev": 0}, {"id": "L2", "name": "Roof", "elev": 12}], "els": els_ + list(more)})
    import bimlayout
    for sysn in ("supply", "waste", "cold"):
        r = bimlayout.lay(m, bim.solve(m, geometry=False), bim.types_of(m), "L1", sysn, [18, 18])
        m = bim.clean({**m, "els": [{**e, **({"cfm": r["set"][e["id"]]} if e["id"] in r["set"] else {})} for e in m["els"] if e["id"] not in r["drop"]] + [{**e, "id": f"{sysn}{i}"} for i, e in enumerate(r["els"])]})
    d = drawsheets.pdf(m, drawlearn.habits(), {"project": "T", "lines": [], "draft": False}, {})
    return {q["no"]: " ".join(p.get_text().split()) for q, p in zip(d[1]["sheets"], pymupdf.open("pdf", d[0]))}


pg_ = hand_()
house_ = r"attic|sleeping|dryer|range hood|Hose bibb|tub near|furnace|split heat pump"
check("A clinic drawn in the modeler gets no house notes on its duct and pipe sheets", {"M-101", "M-601", "P-101"} <= set(pg_) and not any(re.search(house_, pg_[n], re.I) for n in ("M-101", "M-601", "P-101")) and "under the roof" in pg_["M-101"] and "No heating or cooling unit" in pg_["M-101"], [(n, re.findall(house_, pg_.get(n, ""), re.I)) for n in ("M-101", "M-601", "P-101")])
pg_ = hand_([{"id": "ru", "kind": "item", "type": "I-RTU", "level": "L2", "p": [18, 18]}])
check("and its rooftop unit is marked on the plan and in the schedule", "RTU-1" in pg_["M-101"] and "RTU-1" in pg_["M-601"] and "No heating or cooling unit" not in pg_["M-101"], pg_["M-601"][:300])

# ---- section 269: offices for more than 50 people, and the return air
bad_, big_ = [], {}
for n_, q in enumerate(({"sf": 5500, "offices": 8, "confs": 2}, {"sf": 6500, "offices": 3, "mirror": True, "sprinklers": True}, {"sf": 4200, "offices": 0, "confs": 2, "old": "office"}, {"sf": 6000, "offices": 10, "confs": 1, "seed": 2})):
    b_ = drawgen.clean_brief({"use": "office", **q})
    m_, i_ = big_[n_] = drawgen.build(b_, want)
    B_ = drawsheets.Building(m_)
    say = [t for ok, t in drawgen.checks(m_, None, b_) if not ok]
    names = [B_.E[s["room"]]["name"] for s in B_.sol["spaces"] if s["room"]]
    people = fitout.egress(m_)["total"]
    if not 50 < people <= 100 or sum(x.startswith("Restroom") for x in names) != 4 or sum(re.match(r"Office \d", x) is not None for x in names) != q["offices"]:
        say.append((people, names))
    # the hall keeps 44 in beside the drinking fountain
    hall = next(s["poly"] for s in B_.sol["spaces"] if s["room"] and B_.E[s["room"]]["name"] == "Back hall")
    if max(p[0] for p in hall) - min(p[0] for p in hall) - 1.6 < 44 / 12 - .02:
        say.append(("hall", hall))
    if sum(e.get("type") == "I-WC" for e in m_["els"]) != 4 or sum(e.get("type") == "DG-FAN" for e in m_["els"]) != 4:
        say.append("fixtures")
    if say:
        bad_.append((q, say))
check("Offices of 51 to 100 people have four restrooms with fans, the offices asked for and a hall wide enough, and pass every check", not bad_, bad_[:2])
b_ = drawgen.read_brief("6,000 sf office, 8 private offices, two conference rooms and four restrooms")
check("Four restrooms in a sentence are read, and three become four", b_[0] == {"use": "office", "sf": 6000, "offices": 8, "confs": 2, "baths": 4} and drawgen.clean_brief({"use": "office", "baths": 3})["baths"] == 4 and drawgen.clean_brief({"use": "store", "baths": 4})["baths"] == 2, b_)
one_ = drawgen.build(drawgen.clean_brief({"use": "office", "sf": 3000, "offices": 1, "confs": 0}), want)[0]
check("One private office in a deep suite leaves open desks behind it", sum(e.get("name") == "Office 1" for e in one_["els"]) == 1 and not [t for ok, t in drawgen.checks(one_) if not ok])
bad_ = []
for m_ in (big_[0][0], big_[1][0], drawgen.build({"use": "store", "sf": 4500}, want)[0], one_):
    sol_ = bim.solve(m_, geometry=False)
    at_ = lambda e: next((i for i, s in enumerate(sol_["spaces"]) if bim.G.inside(e["p"], s["poly"])), None)
    ret_ = [e for e in m_["els"] if e.get("type") == "I-GRILLE"]
    given_ = collections.Counter()
    for e in m_["els"]:
        if e.get("type") == "I-DIFF":
            given_[at_(e)] += e["cfm"]
    wide_ = max((sum(r["cfm"] for r in ret_ if at_(r) == i), i) for i in {at_(r) for r in ret_})
    if any(r["cfm"] > 1100 for r in ret_) or wide_[1] != given_.most_common(1)[0][0]:
        bad_.append(([r["cfm"] for r in ret_], given_))
check("Return air is shared by what each room is given, and no grille takes more than 1,100 CFM", not bad_, bad_[:2])
d_ = drawsheets.pdf(big_[0][0], drawlearn.habits(), {"project": "T", "lines": []}, {})
pg_ = {q["no"]: " ".join(p.get_text().split()) for q, p in zip(d_[1]["sheets"], pymupdf.open("pdf", d_[0]))}
check("The sheets say so: four toilet rooms on the exits sheet, the others turned around, four closets on the plumbing sheet, each with the mark", "4 toilet rooms for" in pg_["G-002"] and "Restrooms 2 to 4 are the same room again" in pg_["A-401"] and re.search(r"P-1 Water closet 4\b", pg_["P-101"]) and all("NOT FOR CONSTRUCTION" in t for t in pg_.values()), pg_["P-101"][:400])

for sp_ in (False, True):
    pid_ = C.post("/api/projects", json={"name": "Office", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
    C.post(f"/api/projects/{pid_}/drawings/make", json={"brief": {"use": "office", "sf": 5500, "offices": 8, "confs": 2, "sprinklers": sp_}})
    C.post(f"/api/projects/{pid_}/drawings/source", json={"copy": True})
    C.post(f"/api/projects/{pid_}/model/send/model", json={})
    p_ = store.load_project(pid_)
    q_ = collections.Counter()
    for x in p_["takeoff"]:
        q_[x["code"]] += float(x["qty"])
    B_ = drawsheets.Building(p_["bim"]["model"])
    n_ = lambda *y: sum(e.get("type") in y for e in B_.m["els"])
    L_ = {x["code"]: x for x in finish.state(p_)["lines"]}
    on_ = {c for c, x in L_.items() if x["on"]}
    check(f"The estimate of a large office {'with' if sp_ else 'without'} sprinklers holds what its sheets show and counts no drains, fixtures or heads twice", q_["PL-WC"] == n_("I-WC") == 4 and q_["PL-LAV"] == 4 and q_["HV-GRILLE"] == n_("I-GRILLE") and q_["HV-EF-CEIL"] == 4 and bool(q_["FP-PEND-QR"]) == sp_
          and all(float(x.get("total") or 0) > 0 for x in p_["takeoff"]) and not on_ & {"PL-SAN", "PL-DW", "PL-WC", "PL-LAV", "FP-HEAD", "FP-DESIGN", "HV-DUCT", "HV-EF"} and (sp_ or "without sprinklers" in L_["FP-HEAD"]["how"]), (dict(q_), sorted(on_)))

# ---- section 279: basements under two-story houses of 1,500 to 1,850 SF
import collections, drawdetail, finish, smalltwo  # noqa: E402
low_ = lambda **k: drawgen.clean_brief({"stories": 2, "beds": 3, "baths": 2, "basement": True, **k})
r_ = drawgen.read_brief("1,700 sf two-story house with a finished walk-out basement")
check("A small house with a basement is read, without a complaint", r_[0].get("basement") and r_[0].get("finish") and r_[0].get("walkout") and not r_[1], r_)
bad_, deep_ = [], {}
for n_, k_ in enumerate(({}, {"finish": True}, {"walkout": True, "garage": 1}, {"finish": True, "walkout": True, "garage": 2, "mirror": True}, {"finish": True, "walls": "brick", "sf": 1649, "heat": "gas"})):
    b_ = low_(**{"sf": 1700, **k_})
    m_, i_ = deep_[n_] = drawgen.build(b_, drawlearn.sizes())
    c_, say = bim.clean(m_), [t for ok, t in drawgen.checks(m_) if not ok]
    s_ = bim.solve(c_)
    st = [e for e in c_["els"] if e["kind"] == "stair" and e["type"] in ("DG-S-BASE", "DG-S-HOUSE")]
    if len(st) != 2 or st[0]["p"] != st[1]["p"] or {e.get("shape") for e in st} != {"U"}:
        say.append([e["p"] for e in st])
    names = {e["name"] for e in c_["els"] if e["kind"] == "room" and e["level"] == "L0"}
    if b_["finish"] != ({"Recreation room", "Basement bedroom", "Basement bath", "Mechanical and storage"} <= names) or not b_["finish"] and names != {"Basement"}:
        say.append(sorted(names))
    hole = next(h for e in c_["els"] if e["kind"] == "floor" and e["level"] == "L1" for h in e.get("holes") or [])
    lo_, hi_ = [f([p[j] for p in hole]) for f in (min, max) for j in (0, 1)][:2], [f([p[j] for p in hole]) for f in (min, max) for j in (0, 1)][2:]
    at_stair = lambda p: lo_[0] < p[0] < hi_[0] and lo_[1] < p[1] < hi_[1]
    say += [e["type"] + " at the stair" for e in c_["els"] if e["kind"] == "item" and at_stair(e["p"]) and (e["level"] == "L0" and e["type"] in ("DG-MINI", "DG-HEAT", "I-WH", "DG-AHU", "DG-PANEL", "DG-EJECT", "DG-RECEP", "DG-GFCI", "DG-LIGHT") or e["level"] == "L1" and e["type"] in ("DG-REG", "DG-RET"))]
    box = (min(p[0] for x in s_["shells"] if x["level"] == "L1" for p in x["poly"]), max(p[0] for x in s_["shells"] if x["level"] == "L1" for p in x["poly"]))
    for e in c_["els"]:
        if e["kind"] == "duct" and e["level"] == "L1":
            for a, b in zip(e["path"], e["path"][1:]):
                mid = [[a[j] + (b[j] - a[j]) * t / 8 for j in (0, 1)] for t in range(1, 8)]
                if sum(at_stair(p) for p in mid) > 1 or any(not box[0] < p[0] < box[1] or p[1] < 0 for p in mid):
                    say.append(("duct", a, b))
    if say:
        bad_.append((k_, say))
check("Small houses hold a basement: bare, finished or open to the back, its stair right under the main one, nothing in the opening", not bad_, bad_[:2])
try:
    drawgen.build(low_(sf=1500, finish=True, walls="brick"), drawlearn.sizes())
    check("A size too small for a finished basement is refused with one that does", False)
except drawgen.DrawError as e:
    n_ = int(re.search(r"About ([\d,]+) SF", str(e))[1].replace(",", ""))
    check("A size too small for a finished basement is refused with one that does", 1500 < n_ < 1850 and drawgen.build(low_(sf=n_, finish=True, walls="brick"), drawlearn.sizes())[1]["heated"] > 1500, str(e))
d_ = drawsheets.pdf(deep_[3][0], drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
pg_ = {q["no"]: p.get_text() for q, p in zip(d_[1]["sheets"], pymupdf.open("pdf", d_[0]))}
check("A small house with a basement gets its basement sheets, the door beside the front hall and the mark on each", {"A-100", "S-101", "E-100", "P-100", "M-100"} <= set(pg_) and all("NOT FOR CONSTRUCTION" in t for t in pg_.values()) and "beside the front hall" in " ".join(pg_["A-101"].split()) and "Recreation" in pg_["A-100"], (list(pg_), pg_["A-101"][:300]))
for k_ in ({}, {"finish": True, "garage": 2}):
    pid_ = C.post("/api/projects", json={"name": "Small house", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
    C.post(f"/api/projects/{pid_}/drawings/make", json={"brief": low_(sf=1700, **k_)})
    C.post(f"/api/projects/{pid_}/drawings/source", json={"copy": True})
    C.post(f"/api/projects/{pid_}/model/send/model", json={})
    p_ = store.load_project(pid_)
    m_, q_ = p_["bim"]["model"], collections.Counter()
    for x in p_["takeoff"]:
        q_[x["code"]] += float(x["qty"])
    n_ = lambda *y: sum(e.get("type") in y for e in m_["els"])
    on_ = {x["code"] for x in finish.state(p_)["lines"] if x["on"]}
    check(f"The estimate of a small house over a {'finished' if k_ else 'bare'} basement holds both stairs, one water heater and the concrete once", q_["WD-STAIR"] >= smalltwo.RISERS + smalltwo.RISERS0 and q_["PL-WC-TANK"] == n_("I-WC") == (4 if k_ else 3) and n_("I-WH", "DG-WHG") == 1 and q_["CONC-WALL"] > 20 and not on_ & {"PL-WH", "PL-WC", "PL-WC-TANK", "PL-LAV", "PL-LAV-RES", "WD-STAIR", "CONC-WALL", "CONC-SOG"} and all(float(x.get("total") or 0) > 0 for x in p_["takeoff"]), (dict(q_), sorted(on_)))

# ---- section 295: the furnace's vent and air pipe, and offices with a free way to the back hall
bad_, sets_ = [], {}
for n_, q in enumerate(({"beds": 3, "baths": 2, "garage": 2}, {"beds": 3, "baths": 2, "basement": True, "finish": True}, {"stories": 2, "beds": 3, "baths": 2, "sf": 1700}, {"stories": 2, "beds": 4, "baths": 2, "garage": 2, "basement": True})):
    m_, _ = sets_[n_] = drawgen.build(drawgen.clean_brief({**q, "heat": "gas"}), drawlearn.sizes())
    s_ = bim.solve(m_)
    of_ = lambda *y: [e for e in m_["els"] if e.get("type") in y]
    vent, air, units = of_("DG-FVENT"), of_("DG-FAIR"), of_("DG-AHU", "DG-AHA")
    say = [t for ok, t in drawgen.checks(m_) if not ok]
    if not len(vent) == len(air) == len(units) > 0:
        say.append((len(vent), len(air), len(units)))
    low_ = [x["poly"] for x in s_["shells"] if x["level"] == "L1"]
    for v, a in zip(vent, air):
        up = [math.dist(x["path"][0], x["path"][-1]) < .1 for x in (v, a)]
        if up[0] != up[1] or not .3 < math.dist(v["path"][-1], a["path"][-1]) < 4 or up[0] and not v["zs"][-1] > a["zs"][-1] - 2:
            say.append(("pair", v["path"], a["path"]))
        for x in (v, a):
            if not up[0] and (any(bim.G.inside(x["path"][-1], p) for p in low_) or any(math.dist(x["path"][-1], y) < 2.4 for y in [of_("DG-GMETER")[0]["p"], of_("DG-FLUE")[0]["path"][-1]])):
                say.append(("end", x["path"][-1]))
    if say:
        bad_.append((q, say))
check("Each gas furnace has a vent and an air pipe that end outside, clear of the meter and the water heater's vent", not bad_, bad_[:2])
d_ = drawsheets.pdf(sets_[0][0], drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
pg_ = {q["no"]: " ".join(p.get_text().split()) for q, p in zip(d_[1]["sheets"], pymupdf.open("pdf", d_[0]))}
check("The gas sheet and the roof plan show them, with the mark on each", 'vent and air up' in pg_["P-602"] and "FURNACE VENT AND AIR" in pg_["A-102"] and all("NOT FOR CONSTRUCTION" in t for t in pg_.values()), pg_["P-602"][:300])
got_ = bim.types_of(sets_[0][0])
check("The furnace's price covers them, so they add nothing", not got_["DG-FVENT"]["cost"] and not got_["DG-FAIR"]["cost"])
bad_ = []
for q in ({"sf": 1500, "seed": 0}, {"sf": 1500, "offices": 2, "width": 26}, {"sf": 1800, "offices": 3, "seed": 2, "mirror": True}, {"sf": 2200, "offices": 5}):
    m_, _ = drawgen.build(drawgen.clean_brief({"use": "office", **q}), drawlearn.sizes())
    s_ = bim.solve(m_)
    for i, r in s_["els"].items():
        if r["kind"] == "door" and r["type"] == "FT-OPEN5":
            c_, w_ = r["plan"]["c"], r["plan"]["w"] / 2
            for e in m_["els"]:
                if e["kind"] == "wall" and abs(e["a"][0] - e["b"][0]) < .05 and abs(e["a"][0] - c_[0]) < w_ + .15 and min(abs(e["a"][1] - c_[1]), abs(e["b"][1] - c_[1])) < .4:
                    bad_.append((q, c_, e["a"], e["b"]))
check("No partition of an office ends in the opening to the back hall", not bad_, bad_[:2])

# ---- section 305: one home of a row
sets_ = []
for q in ({"row": "middle"}, {"row": "end", "basement": True, "heat": "gas", "walls": "brick", "mirror": True}, {"row": "middle", "basement": True, "finish": True, "beds": 2}, {"row": "middle", "heat": "gas", "mirror": True, "sf": 1800}):
    m_, i_ = drawgen.build(drawgen.clean_brief(q), drawlearn.sizes())
    sets_.append((q, m_, i_, bim.solve(m_)))
bad_ = []
for q, m_, i_, s_ in sets_:
    by_ = {e["id"]: e for e in m_["els"]}
    ps_ = [e for e in m_["els"] if e.get("type") == "DG-PARTY"]
    bad_ += [t for ok, t in drawgen.checks(m_) if not ok]
    if len(ps_) != (4 if q["row"] == "middle" else 2) or i_["stories"] != 2 or i_["garage"]:
        bad_.append((q, len(ps_)))
    xs_ = [p[0] for w in by_.values() if w["kind"] == "wall" for p in (w["a"], w["b"])]
    left_, right_ = (any(abs(w["a"][0] - v) < .4 for w in ps_) for v in (min(xs_), max(xs_)))
    for e in m_["els"]:
        if e["kind"] in ("door", "window") and by_[e["host"]].get("type") == "DG-PARTY":
            bad_.append((q, e["type"], "in a shared wall"))
        for p in ([e["p"]] if e.get("p") else []) + (e.get("path") or []):
            if left_ and p[0] < min(xs_) - .1 or right_ and p[0] > max(xs_) + .1:
                bad_.append((q, e["type"], p))
        if e.get("type") == "DG-OUT" and e["p"][1] < 0:
            bad_.append((q, "a unit in front"))
check("A townhouse has nothing in or past the walls it shares, and its outdoor units are not in front", not bad_, bad_[:3])
q, m_, i_, s_ = sets_[0]
r_ = next(r for r in s_["els"].values() if r["kind"] == "roof")["q"]
gab_ = [r["q"]["area"] for i, r in s_["els"].items() if r["kind"] == "wall" and r["type"] == "DG-PARTY" and r["level"] == "L2"]
check("Its roof slopes to the street and the yard, and the shared walls run up to it", r_["rake"] > r_["eave"] and all(a > i_["size"][1] * 9 + 100 for a in gab_), (r_, gab_))
own_, _ = drawgen.build(drawgen.clean_brief({"stories": 2, "sf": 1650}), drawlearn.sizes())
side_ = lambda m: sum(x["qty"] for x in bim.lines(m, bim.solve(m, geometry=False)) if x["code"] == "FC-SIDING")
two_ = sum(x["qty"] for x in bim.lines(m_, bim.solve(m_, geometry=False)) if x["code"] == "DRY-2LAYER")
check("Siding is priced on the front and back only, and each shared wall has this home's half", side_(m_) < .4 * side_(own_) and abs(two_ - sum(r["q"]["area"] for i, r in s_["els"].items() if r["kind"] == "wall" and r["type"] == "DG-PARTY")) < 2, (side_(m_), side_(own_), two_))
for n_ in (0, 1):
    d_ = drawsheets.pdf(sets_[n_][1], drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
    pg_ = {q["no"]: " ".join(p.get_text().split()) for q, p in zip(d_[1]["sheets"], pymupdf.open("pdf", d_[0]))}
    say_ = ("The left and right walls are shared", "Both sides") if n_ == 0 else ("The left wall is shared", "Left side, the home at the end")
    check(f"The sheets of a townhouse name its shared walls ({sets_[n_][0]['row']})", say_[0] in pg_["A-101"] and say_[1] in pg_["G-001"] and "Shared with the next home" in pg_["A-201"] and "Wall between homes" in pg_["A-302"] and "Exterior wood" not in pg_["A-201"] and all("NOT FOR CONSTRUCTION" in t for t in pg_.values()), {k: v[:200] for k, v in pg_.items() if k in ("A-101", "A-201", "A-302")})
got_ = [drawgen.read_brief(t) for t in ("3 bed end townhouse, 1700 sf, gas heat", "a townhouse with a two-car garage", "two-story house, 3 bed", "row house, 4 bed")]
check("A description can ask for one", got_[0][0].get("row") == "end" and got_[0][0].get("stories") == 2 and not got_[0][1] and got_[1][0].get("row") == "middle" and got_[1][1] and not got_[2][0].get("row") and got_[3][1], got_)
b_ = drawgen.clean_brief({"row": "end", "beds": 5, "baths": 3, "garage": 2, "over": True, "roof": "hip", "basement": True, "walkout": True, "sf": 2600})
check("What does not fit a row is turned off", (b_["stories"], b_["beds"], b_["baths"], b_["garage"], b_["over"], b_["roof"], b_["walkout"], b_["sf"], b_["site"]) == (2, 3, 2, 1, False, "gable", False, 1850, False), b_)
import finish
pr_ = C.post("/api/projects", json={"name": "Row", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
C.post(f"/api/projects/{pr_}/drawings/make", json={"brief": {"row": "middle"}})
C.post(f"/api/projects/{pr_}/drawings/source", json={"copy": True})
C.post(f"/api/projects/{pr_}/model/send/model", json={})
fl_ = {x["code"]: x for x in finish.state(store.load_project(pr_))["lines"]}
check("Finish the estimate leaves the lot of a row off, for the user to tick", all(c in fl_ and not fl_[c]["on"] and "row" in fl_[c]["how"] for c in ("PAVE-HMA", "TOPSOIL-SEED", "WATER-SVC", "SAN-LATERAL")) and fl_["GEN-SUPER"]["on"] and not any(fl_[c]["on"] for c in ("DRY-WOOD", "INS-SOUND") if c in fl_), {c: fl_.get(c) for c in ("PAVE-HMA", "DRY-WOOD")})

# ---- section 316: sprinklers in houses and townhouses
import drawhomefire as dhf_
check("Sprinklers are read from a description of a house", [drawgen.read_brief(t)[0].get("sprinklers") for t in ("3 bed house with sprinklers", "townhouse, no sprinklers", "3 bed ranch")] == [True, False, None])
check("A house has none unless they are asked for", not dhf_.has(drawgen.build(drawgen.clean_brief({}), want)[0]) and not any(s_["no"].startswith("FP") for s_ in drawsheets.pdf(drawgen.build(drawgen.clean_brief({}), want)[0], drawlearn.habits(), INFO)[1]["sheets"]))
for nm_, q_, sheets_ in (("one-story house", {"garage": 2}, ["FP-101", "FP-601"]), ("townhouse with a basement", {"stories": 2, "row": "middle", "basement": True}, ["FP-100", "FP-101", "FP-102", "FP-601"]), ("gas house with a finished basement", {"stories": 2, "sf": 1700, "heat": "gas", "basement": True, "finish": True, "mirror": True}, ["FP-100", "FP-101", "FP-102", "FP-601"])):
    m_, _ = drawgen.build(drawgen.clean_brief({**q_, "sprinklers": True}), want)
    sol_ = bim.solve(m_, geometry=False)
    R_ = dhf_.table(m_, sol_)
    check(f"Sprinklers, {nm_}: every check passes", not [t for ok, t in drawgen.checks(m_) if not ok], [t for ok, t in drawgen.checks(m_) if not ok])
    check(f"Sprinklers, {nm_}: a head in each room that needs one, none in small baths, closets and the garage", all(bool(r["heads"]) != bool(r["why"]) for r in R_) and all(r["heads"] == 0 for r in R_ if "arage" in r["name"]) and all(r["bare"] < 2 for r in R_), [(r["name"], r["heads"], r["why"], r["bare"]) for r in R_])
    lv_ = {l["id"]: l["elev"] for l in m_["levels"]}
    N_ = [[(*p, z + lv_[e["level"]]) for p, z in zip(e["path"], e.get("zs") or [e["z"]] * len(e["path"]))] for e in m_["els"] if e.get("type") == dhf_.PIPE]

    def off_(p, a, b):
        d = [b[j] - a[j] for j in range(3)]
        t = max(0, min(1, sum((p[j] - a[j]) * d[j] for j in range(3)) / (sum(x * x for x in d) or 1)))
        return math.dist(p, [a[j] + t * d[j] for j in range(3)])
    v_ = next(e for e in m_["els"] if e.get("type") == dhf_.VALVES)
    on_ = {j for j, P in enumerate(N_) if min(math.dist(p[:2], v_["p"]) for p in P) < .1}
    go_ = list(on_)
    while go_:
        j_ = go_.pop()
        for j, P in enumerate(N_):
            if j not in on_ and (any(off_(p, a, b) < .13 for p in (P[0], P[-1]) for a, b in zip(N_[j_], N_[j_][1:])) or any(off_(p, a, b) < .13 for p in (N_[j_][0], N_[j_][-1]) for a, b in zip(P, P[1:]))):
                on_.add(j)
                go_.append(j)
    H_ = [(*e["p"], e["z"] + lv_[e["level"]] + (.15 if e.get("mark") == "Wall" else .3)) for e in m_["els"] if e.get("type") == dhf_.HEAD]
    check(f"Sprinklers, {nm_}: one system of pipe from the valves to every head", len(on_) == len(N_) and all(min(off_(h, a, b) for P in N_ for a, b in zip(P, P[1:])) < .12 for h in H_), (len(on_), len(N_)))
    d_, r_ = drawsheets.pdf(m_, drawlearn.habits(), INFO)
    D_ = pymupdf.open("pdf", d_)
    got_ = {s_["no"]: p_.get_text() for s_, p_ in zip(r_["sheets"], D_) if s_["no"].startswith("FP")}
    check(f"Sprinklers, {nm_}: a plan for each floor and the schedule, marked not for construction", sorted(got_) == sheets_ and all("NOT FOR CONSTRUCTION" in t for t in got_.values()) and str(len(H_)) in got_["FP-601"], sorted(got_))
    dry_ = sum(e.get("type") == dhf_.DRY for e in m_["els"])
    check(f"Sprinklers, {nm_}: a dry head only over a furnace in the attic", dry_ == int(q_.get("heat") == "gas"), dry_)
    if q_.get("row"):
        X_ = [p[0] for i, r in sol_["els"].items() if r["kind"] == "wall" and r["type"] == "DG-PARTY" for p in r["plan"]["poly"]]
        mid_ = (min(X_) + max(X_)) / 2
        lo_, hi_ = max(x for x in X_ if x < mid_), min(x for x in X_ if x > mid_)
        check("Sprinklers: no pipe or head in a wall between homes", all(lo_ < p[0] < hi_ for P in N_ for p in P) and all(lo_ < h[0] < hi_ for h in H_), (lo_, hi_))
        text_ = " ".join(D_[[s_["no"] for s_ in r_["sheets"]].index("A-302")].get_text().split())
        check("The shared wall notes say where the sprinkler pipe goes", "Keep sprinkler pipe out of this wall" in text_ and "None are drawn or priced" not in text_)
pr_ = C.post("/api/projects", json={"name": "Sprinklers", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
m_, _ = drawgen.build(drawgen.clean_brief({"garage": 2, "sprinklers": True}), want)
p_ = store.load_project(pr_)
L_ = bim.price(p_, bim.lines(m_, bim.solve(m_, geometry=False)))
fp_ = {x["code"]: x for x in L_ if x["code"].startswith("FP-")}
c_ = dhf_.count(m_)
check("The estimate counts the heads and the pipe the sheets show, and no whole-system price beside them", fp_["FP-RESHEAD"]["qty"] == c_["heads"] and abs(fp_["FP-CPVC1"]["qty"] - c_["feet"]) < 1 and set(fp_) == {"FP-RESHEAD", "FP-CPVC1", "FP-ITC", "FP-TEST", "FP-DESIGN"} and all(x["total"] > 0 for x in fp_.values()), {k: (x["qty"], x["total"]) for k, x in fp_.items()})

# ---- section 323: a townhouse with a garage under its front rooms
got_ = [drawgen.read_brief(t) for t in ("townhouse with a garage, 1700 sf", "end townhouse, one-car garage and a basement", "townhouse, no garage")]
check("A townhouse with a garage can be asked for in words", got_[0][0].get("garage") == 1 and got_[0][0].get("row") == "middle" and not got_[0][1] and any("basement" in t for t in got_[1][1]) and got_[2][0].get("garage") == 0 and not got_[2][1], got_)
b_ = drawgen.clean_brief({"row": "end", "garage": 1, "basement": True, "finish": True})
check("With a garage it has no basement", (b_["garage"], b_["basement"], b_["finish"]) == (1, False, False), b_)
for nm_, q in (("middle", {"stories": 2, "row": "middle", "garage": 1, "sprinklers": True}), ("end, gas, brick", {"stories": 2, "row": "end", "garage": 1, "heat": "gas", "walls": "brick", "mirror": True, "sf": 1800})):
    m_, i_ = drawgen.build(drawgen.clean_brief(q), want)
    s_ = bim.solve(m_, geometry=False)
    E_ = {e["id"]: e for e in m_["els"]}
    N_ = {E_[z["room"]]["name"]: z for z in s_["spaces"] if z["room"]}
    bad_ = [t for ok, t in drawgen.checks(m_) if not ok]
    check(f"Garage townhouse, {nm_}: every check passes", not bad_, bad_)
    P_ = N_["Garage"]["poly"]
    w_, d_ = (max(p[j] for p in P_) - min(p[j] for p in P_) for j in (0, 1))
    F_ = min(e["a"][1] for e in E_.values() if e["kind"] == "wall")
    dr_ = [e for e in E_.values() if e["kind"] == "door" and e["type"] == "DG-OH-0907"]
    check(f"Garage townhouse, {nm_}: a car fits, and its door is at the street", w_ > 11.4 and d_ > 19.9 and len(dr_) == 1 and abs(E_[dr_[0]["host"]]["a"][1] - F_) < .5 and abs(E_[dr_[0]["host"]]["b"][1] - F_) < .5, (w_, d_, len(dr_)))
    in_ = [e for e in E_.values() if e["kind"] == "door" and e["id"] in N_["Garage"]["open"] and e["type"] != "DG-OH-0907"]
    check(f"Garage townhouse, {nm_}: one door to the house, into the hall, in the wall with the board and insulation", len(in_) == 1 and in_[0]["type"] == "DG-ENTRY" and in_[0]["id"] in N_["Stair hall"]["open"] and E_[in_[0]["host"]]["type"] == "DG-GARAGE", in_)
    fl_ = [r["q"]["area"] for r in s_["els"].values() if r["kind"] == "floor" and r["type"] == "DG-F-GARAGE"]
    check(f"Garage townhouse, {nm_}: the floor over the garage covers it, once", len(fl_) == 1 and fl_[0] >= N_["Garage"]["area"] - 1 and abs(sum(r["q"]["area"] for r in s_["els"].values() if r["kind"] == "floor" and r["level"] == "L2") - (i_["size"][0] * i_["size"][1])) < .12 * i_["size"][0] * i_["size"][1], fl_)
    two_ = sum(x["qty"] for x in bim.lines(m_, s_) if x["code"] == "DRY-2LAYER")
    check(f"Garage townhouse, {nm_}: the second layer of board is priced on the shared walls and the garage ceiling", abs(two_ - fl_[0] - sum(r["q"]["area"] for r in s_["els"].values() if r["kind"] == "wall" and r["type"] == "DG-PARTY")) < 2, two_)
    check(f"Garage townhouse, {nm_}: the area leaves the garage out", abs(i_["heated"] - (2 * i_["size"][0] * i_["size"][1] - w_ * d_)) < 40 and abs(i_["heated"] - i_["brief"]["sf"]) < .06 * i_["heated"], (i_["heated"], i_["size"]))
    D_ = drawsheets.pdf(m_, drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
    pg_ = {q_["no"]: " ".join(p.get_text().split()) for q_, p in zip(D_[1]["sheets"], pymupdf.open("pdf", D_[0]))}
    check(f"Garage townhouse, {nm_}: the sheets show the garage and what keeps it apart", "Garage wall and ceiling" in pg_["A-302"] and "Self-closing" in pg_["A-601"] and "Fill the floor over the garage" in pg_["A-102"] and "GARAGE SLAB" in pg_["S-101"] and "Garage" in pg_["G-001"] and all("NOT FOR CONSTRUCTION" in t for t in pg_.values()), {k: v[:200] for k, v in pg_.items() if k in ("A-302", "A-102")})
m_, _ = drawgen.build(drawgen.clean_brief({"stories": 2, "beds": 4, "garage": 2, "over": True}), want)
s_ = bim.solve(m_, geometry=False)
fl_ = sum(r["q"]["area"] for r in s_["els"].values() if r["kind"] == "floor" and r["type"] == "DG-F-GARAGE")
check("Rooms over the garage of a house get the same insulation and second layer of board", fl_ > 400 and abs(sum(x["qty"] for x in bim.lines(m_, s_) if x["code"] == "DRY-2LAYER") - fl_) < 1, fl_)
for nm_, q, n_ in (("townhouse", {"stories": 2, "row": "middle", "garage": 1}, 1.0), ("house for two cars", {"garage": 2}, 16 / 9)):
    pr_ = C.post("/api/projects", json={"name": "Garage", "location": "New Jersey", "kind": "gc"}).get_json()["id"]
    C.post(f"/api/projects/{pr_}/drawings/make", json={"brief": q})
    C.post(f"/api/projects/{pr_}/drawings/source", json={"copy": True})
    C.post(f"/api/projects/{pr_}/model/send/model", json={})
    p_ = store.load_project(pr_)
    in_ = {x["code"]: x["qty"] for x in p_["takeoff"] if x["code"].startswith(("DOOR-GARAGE", "DOOR-OH"))}
    check(f"The garage door of a {nm_} is priced once", set(in_) == {"DOOR-GARAGE"} and abs(in_["DOOR-GARAGE"] - n_) < .02 and not any(x["on"] for x in finish.state(p_)["lines"] if x["code"] in ("DOOR-GARAGE", "DOOR-OH-SECT")), in_)

# the attic: nothing but the vents reaches the roof, and the check sees it when something does
import drawair as dair_
for q in ({"garage": 2, "pitch": 3, "heat": "gas"}, {"stories": 2, "beds": 5, "garage": 2, "pitch": 9, "heat": "gas"}, {"stories": 2, "beds": 5, "garage": 1, "pitch": 4, "roof": "hip", "walls": "brick", "mirror": True}):
    m_, _ = drawgen.build(drawgen.clean_brief(q), want)
    check(f"Ducts and pipes stay under the roof: {q}", not dair_.through_roof(m_), dair_.through_roof(m_))
e_ = next(e for e in m_["els"] if e["kind"] == "duct" and not e["type"].startswith("DG-FLEX") and e["level"] == "L2")
e_["zs"] = [30.0] * len(e_["path"])
check("A duct lifted out of the roof is reported", any("reach the roof" in t for ok, t in drawgen.checks(m_) if not ok), dair_.through_roof(m_))
js_ = open(os.path.join(os.path.dirname(drawgen.__file__), "static", "drawings", "app.js"), encoding="utf-8").read()
check("The window opens a set on its first floor plan", "s.no === 'A-101'" in js_ and "S.d?.source ? S.n : -1" in js_)

# ---- section 341: the slab is thicker under the inside walls that carry the second floor
for nm_, q, n_ in (("house", {"stories": 2, "beds": 4, "garage": 2, "mirror": True}, 2), ("small house", {"stories": 2, "sf": 1700, "heat": "gas"}, 1), ("townhouse with a garage", {"stories": 2, "row": "end", "garage": 1}, 1)):
    m_, _ = drawgen.build(drawgen.clean_brief(q), want)
    B_ = drawsheets.Building(m_)
    bx_ = lambda r: [f(p[j] for p in r["plan"]["poly"]) for f in (min, max) for j in (0, 1)]
    F_ = [bx_(r) for r in B_.R.values() if r["type"] == "DG-THICK"]
    on_ = {w for _, r in drawsheets.framed(B_, B_.main[1]) for w in drawsheets.joists(B_, r)["on"] if B_.R[w]["kind"] == "wall" and w not in B_.ext and B_.E[w]["level"] == "L1"}
    W_ = [bx_(B_.R[w]) for w in on_]
    check(f"Footings under inside walls, {nm_}: each wall that carries joists stands on one, end to end", len(F_) == n_ and W_ and all(any(f[0] <= w[0] and w[2] <= f[2] and f[1] < w[1] + .8 and w[3] - .8 < f[3] for f in F_) for w in W_), (F_, W_))
    cy_ = sum(r["q"]["volume"] for r in B_.R.values() if r["type"] == "DG-THICK") / 27
    ln_ = {x["code"]: x["qty"] for x in bim.lines(m_, B_.sol)}
    check(f"Footings under inside walls, {nm_}: their concrete is in the price", abs(ln_["CONC-FTG"] - cy_) < .02, (ln_["CONC-FTG"], cy_))
    D_ = drawsheets.pdf(m_, drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
    t_ = next(" ".join(p.get_text().split()) for q_, p in zip(D_[1]["sheets"], pymupdf.open("pdf", D_[0])) if q_["no"] == "S-101")
    check(f"Footings under inside walls, {nm_}: the foundation plan marks, explains and details them", "F2" in t_ and "Thickened slab" in t_ and "Slab under a bearing wall" in t_ and "NOT FOR CONSTRUCTION" in t_)
m_, _ = drawgen.build(drawgen.clean_brief({"stories": 2, "basement": True}), want)
check("A house with a basement has none in its first floor", not any(e.get("type") == "DG-THICK" for e in m_["els"]))

# ---- section 345: rooms with little window glass get another window
for q in ({"beds": 4, "baths": 1, "sf": 1900}, {"beds": 1, "sf": 1500, "garage": 2, "walls": "brick"}, {"beds": 3, "sf": 1900, "garage": 2}, {"beds": 5, "baths": 3, "sf": 2400, "garage": 2}):
    m_, _ = drawgen.build(drawgen.clean_brief(q), want)
    bad_ = [t for ok, t in drawgen.checks(m_) if not ok]
    check(f"Enough window glass in every room: {q}", not bad_, bad_)

# ---- section 354: the sheets of buildings drawn by hand: a gallery with its stair, a large room, tall walls
import drawexit  # noqa: E402


def hand_(L, W, tops, rooms, doors=(), cross=(), more=()):
    """A wood building of one or two floors, as a person draws it in the modeler."""
    lv = [{"id": f"L{j + 1}", "name": f"Level {j + 1}", "elev": z} for j, z in enumerate([0.0, *tops])]
    els, c = [], [[0.0, 0.0], [L, 0.0], [L, W], [0.0, W]]
    for j, l in enumerate(lv[:-1]):
        up = lv[j + 1]["elev"] - l["elev"]
        els += [{"id": f"w{j}{n}", "kind": "wall", "type": "W-H-FC", "level": l["id"], "a": a, "b": b, "height": up} for n, (a, b) in enumerate(zip(c, c[1:] + c[:1]))]
        els += [{"id": f"x{j}{n}", "kind": "wall", "type": "W-H-PART", "level": l["id"], "a": [x, 0.0], "b": [x, W], "height": up} for n, x in enumerate(cross)]
        els += [{"id": f"d{j}{n}", "kind": "door", "type": "D-H-ENTRY", "level": l["id"], "host": f"w{j}0", "at": x} for n, x in enumerate(doors)]
        els += [{"id": f"r{j}{n}", "kind": "room", "level": l["id"], "name": nm, "p": q} for n, (nm, q) in enumerate(rooms)]
        els.append({"id": f"f{j}", "kind": "floor", "type": "F-A-WOOD" if j else "F-SOG6", "level": l["id"], "poly": c})
    els.append({"id": "roof", "kind": "roof", "type": "R-SHINGLE", "level": lv[-1]["id"], "poly": c, "overhang": 1.5, "shape": "gable"})
    return {**bim.clean({"levels": lv, "els": els + list(more)}), "types": {}}


def seen_(m, no):
    d, r = drawsheets.pdf(m, drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})
    D = pymupdf.open("pdf", d)
    return D[next(j for j, q in enumerate(r["sheets"]) if q["no"] == no)]


dk_ = [{"id": "dk", "deck": "dk", "kind": "floor", "type": "F-DECK", "level": "L2", "poly": [[40.0, 0.0], [0.0, 0.0], [0.0, -5.0], [40.0, -5.0]]},
       *({"id": f"p{x}", "deck": "dk", "kind": "column", "type": "C-WOOD66", "level": "L2", "p": [x + .25 - x / 80, -4.75], "height": 11.75, "offset": -12.5} for x in (0, 10, 20, 30, 40)),
       {"id": "st", "deck": "dk", "kind": "stair", "type": "S-WOOD", "level": "L2", "p": [-20.5, -2.5], "dir": 0.0, "height": 12.5, "offset": -12.5, "risers": 20, "rest": True, "w": 4.0},
       {"id": "rl", "deck": "dk", "kind": "railing", "type": "H-WOOD", "level": "L2", "path": [[39.85, 0.0], [39.85, -4.85], [0.15, -4.85], [0.15, -4.425]]}]
hm_ = hand_(40.0, 24.0, [12.0, 24.0], [("Guest room 1", [10.0, 12.0]), ("Guest room 2", [30.0, 12.0])], doors=(5.0, 25.0), cross=(20.0,), more=dk_)
HB_ = drawsheets.Building(hm_)
check("Posts of a walkway do not count as the outside of the building", HB_.box[1] > -.5 and HB_.box_on(HB_.floors[1])[1] > -.5, (HB_.box, HB_.box_on(HB_.floors[1])))
check("An outside stair counts in the width of the front view", HB_.reach(0)[0] < -18 and HB_.reach(0)[1] < 42 and HB_.reach(1)[0] < -4.9, (HB_.reach(0), HB_.reach(1)))
check("Dimensions step out past a walkway, only on its side", drawsheets.stoops(HB_, HB_.floors[1]).get("bottom", 0) > 3 and set(drawsheets.stoops(HB_, HB_.floors[1])) == {"bottom"}, drawsheets.stoops(HB_, HB_.floors[1]))
t2_ = seen_(hm_, "A-102").get_text()
check("The plan of the upper floor names the walkway and sends its stair down", "WOOD DECK" in t2_ and "DN 20 R" in t2_ and "UP 20 R" not in t2_, t2_[:200])
t2_ = [q["no"] for q in drawsheets.pdf(hm_, drawlearn.habits(), {"project": "T", "lines": [], "draft": True}, {})[1]["sheets"] if q["title"].startswith("Stair plans")]
pg_ = seen_(hm_, t2_[0])
check("The larger plans of an outside stair stay on their sheet and ask for no opening over it", max(q["rect"].x1 for q in pg_.get_drawings()) <= pg_.rect.width and "no opening over the stair" not in " ".join(pg_.get_text().split()), t2_)
pg_ = seen_(hm_, "A-201")
bx_ = [q["rect"] for q in pg_.get_drawings()]
fr_ = {w[4]: w for w in pg_.get_text("words") if w[4] in ("Front", "Rear")}
check("The four outside views stay on the sheet", min(r.x0 for r in bx_) >= 0 and max(r.x1 for r in bx_) <= pg_.rect.width and len(fr_) == 2 and (abs(fr_["Front"][3] - fr_["Rear"][3]) > 60 or abs(fr_["Front"][0] - fr_["Rear"][0]) > 60 * .1875 * 72), fr_)
ws_ = " ".join(seen_(hm_, "A-302").get_text().split())
check("The typical outside wall names the real heights of a tall wall", "Top of wall plate 24'-0\"" in ws_ and "Level 2 12'-0\"" in ws_, ws_[:300])
ex_ = drawexit.study(HB_)
e2_ = next(v for v in ex_["levels"] if v["level"]["id"] == "L2")
check("An outside stair is a way down from the floor of its deck, and the walk along the deck is measured", len(e2_["exits"]) == 1 and e2_["exits"][0]["out"] and e2_["walk"] and 40 < e2_["walk"]["far"] < 100, (e2_["exits"], e2_["walk"]))
check("Sleeping rooms count 200 SF a person, and a floor of them has one way out up to 10 people", ex_["main"] == "sleep" and e2_["rows"][0][2] == 200 and [drawexit.needed(n, "sleep") for n in (10, 11)] == [1, 2], ex_["main"])
t2_ = " ".join(seen_(hm_, "G-003").get_text().split())
check("The engineer's sheet lists the loads of the rooms the building has", "Guest rooms and the halls that serve them, live load 40 psf" in t2_ and "Stores, first floor" not in t2_ and "Assembly" not in t2_, t2_[:300])
nr_ = lambda m: len(seen_(m, "A-201").get_drawings())
check("The railing of a walkway shows in the outside views", nr_(hm_) > nr_({**hm_, "els": [e for e in hm_["els"] if e["id"] != "rl"]}) + 40)
hc_ = hand_(70.0, 36.0, [12.0], [("Office", [7.0, 18.0]), ("Sanctuary", [42.0, 18.0])], doors=(20.0, 60.0), cross=(14.0,), more=[{"id": "cl", "kind": "ceiling", "type": "L-H-GWB", "level": "L1", "p": [42.0, 18.0], "poly": [[14.5, .6], [69.5, .6], [69.5, 35.4], [14.5, 35.4]], "z": 11.95}])
hc_["els"] = [{**e, "vault": 3.0} if e["id"] == "cl" else e for e in hc_["els"]]
CB_ = drawsheets.Building(hc_)
check("The building section goes through the middle of the largest room", 32 < drawsheets.section_at(CB_) < 52, drawsheets.section_at(CB_))
ws_ = " ".join(seen_(hc_, "A-301").get_text().split())
check("A sloped ceiling shows in the typical wall, and its plate at the real height", "Top of wall plate 12'-0\"" in ws_ and "Scissor trusses" in ws_ and "3 in 12 below" in ws_, ws_[:300])
ex_ = drawexit.study(CB_)
sa_ = next(r["q"]["area"] for i, r in CB_.rooms(CB_.floors[0]) if CB_.E[i]["name"] == "Sanctuary")
check("A room of chairs counts 7 SF a person", any(q[2] == 7 and q[3] == math.ceil(sa_ / 7) for q in ex_["levels"][0]["rows"]) and ex_["levels"][0]["need"] == 2, ex_["levels"][0]["rows"])

print(f"\n{len(FAILS)} failed" if FAILS else "\nAll passed")
sys.exit(bool(FAILS))
