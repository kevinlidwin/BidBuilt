"""Sheets for what a person built in the modeler: the ground with its pads, joists and beams that were laid out, curved
walls, alternates and the sheets laid out by hand. Everything on them is read from the building model, so the drawings and
the estimate count the same things. Nothing here has a price of its own."""
import math
import statistics as st

import bimarc
import bimlot
import bimsite
import geometry as G

SHEETS = [("C-101", "Site plan from the modeler's ground", "msite"), ("S-102", "Framing plans laid out in the modeler", "mframe"), ("G-002", "Alternates", "alts"), ("X-101", "Sheets laid out by hand", "own")]


def yard(sol, T):
    """The modeler's ground and what is cut into it: {id: solved object}. They go on the site plan, not on the floor plans."""
    return {i: sol["els"][i] for i in bimsite.on_site(sol, T)}


def has_ground(B):
    """Whether the lot gets a sheet: ground was drawn, or paving and walks reach well past the building."""
    return any(B.T[r["type"]].get("ground") for r in B.yard.values()) or bimsite.lot(B.sol, B.T)


def _mid(P):
    return sum(p[0] for p in P) / len(P), sum(p[1] for p in P) / len(P)


def _ring(sh, c, n, k, r=8.5):
    sh.circle(c, r * k, "thin", fill=(1, 1, 1))
    sh.text(c[0], c[1], str(n), sh.S["small"], True, anchor="m", take=False)
    sh.taken.append((c[0] - r * k, c[1] - r * k, c[0] + r * k, c[1] + r * k))


# ---------------------------------------------------------------- the ground
def site_sheet(sh, B, S, info, l):
    """The site plan of a building whose ground was drawn in the modeler."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    grounds = [(i, r) for i, r in B.yard.items() if B.T[r["type"]].get("ground")]
    held = [r for r in B.yard.values() if r["kind"] == "wall"]           # retaining walls
    pads = sorted(((i, r) for i, r in B.yard.items() if r["kind"] == "shape" and not B.T[r["type"]].get("ground")), key=lambda q: -q[1]["q"].get("plan", 0))
    pts = [p for _, r in B.yard.items() for p in r["plan"].get("poly") or r["plan"]["path"]] + [B.box[:2], B.box[2:]]
    box = (min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts))
    X, label = D.plan_box(sh, B, nw, (9, 9, 9, 9), box)
    lev = {q["id"]: q for q in B.m["levels"]}
    lawn = [r for _, r in pads if B.T[r["type"]].get("rest")]
    busy = [[(B.box[0], B.box[1]), (B.box[2], B.box[1]), (B.box[2], B.box[3]), (B.box[0], B.box[3])]] + [r["plan"]["poly"] for _, r in pads if r not in lawn]

    def piece(r):
        t = B.T[r["type"]]
        rgb = tuple(1 - (1 - int(t["color"][j:j + 2], 16) / 255) * .28 for j in (1, 3, 5)) if str(t.get("color") or "").startswith("#") and len(t["color"]) == 7 else D.PALE
        sh.path([X(p) for p in r["plan"]["poly"]], "thin", fill=rgb, close=True)
        for hole in r["plan"].get("holes") or []:
            sh.path([X(p) for p in hole], "thin", fill=D.WHITE, close=True)

    for r in lawn:                                                   # under the lines of equal height
        piece(r)
    for i, r in grounds:
        e, pl = B.E[i], r["plan"]
        z = lev[e["level"]]["elev"] + float(e.get("z") or 0)
        tris = bimsite.surface(e, z)
        for h, segs in sorted(bimsite.contours(tris, pl["step"]).items()):
            major = abs(h / (pl["step"] * 5) - round(h / (pl["step"] * 5))) < 1e-6
            for a, b in segs:
                sh.line(X(a), X(b), "medium" if major else "thin", D.MID if major else D.LIGHT)
            a, b = max(segs, key=lambda s: math.dist(*s))
            if math.dist(a, b) * X.p > 34 * k:
                at = [(a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f) for f in (.5, .3, .7, .15, .85, .06, .94)]
                c = X(next((q for q in at if not any(bimsite.G.inside((q[0] + d, q[1]), o) for o in busy for d in (-2, 0, 2))), at[0]))
                sh.text(c[0], c[1], bimsite._ht(h - z).replace(" ft", ""), sh.S["small"], color=D.MID, anchor="m", box=True)
        sh.path([X(p) for p in pl["poly"]], "medium", dash="center", close=True)
    for _, r in pads:
        if r not in lawn:
            piece(r)
    for i in sorted(B.ext):
        sh.path([X(p) for p in B.R[i]["plan"]["poly"]], "thin", fill=D.MID, close=True)
    stands = [r for r in B.yard.values() if r["kind"] in ("item", "railing") and B.T[r["type"]].get("site")]      # stalls, trees, fences and the like (bimlot.py)
    for r in stands:
        pl, t = r["plan"], B.T[r["type"]]
        if r["kind"] == "railing":
            sh.path([X(p) for p in pl["path"]], "medium", dash="dash")
            for a, b in bimlot.ticks(pl["path"], 6 * k * 100 / max(math.dist(X((0, 0)), X((100, 0))), 1e-6)):
                sh.line(X(a), X(b), "thin")
        elif t.get("draw") == "stall":
            for a, b in pl["mark"]:
                sh.line(X(a), X(b), "thin")
        else:
            sh.path([X(p) for p in pl["poly"]], "thin", fill=tuple(1 - (1 - int(t["color"][j:j + 2], 16) / 255) * .5 for j in (1, 3, 5)), close=True)
    for r in held:
        sh.path([X(p) for p in r["plan"]["poly"]], "medium", fill=D.PALE, close=True)
    c = X(((B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2))
    sh.text(c[0], c[1] - 7 * k, "BUILDING", sh.S["note"], True, anchor="m", box=True)
    sh.text(c[0], c[1] + 6 * k, f"first floor {D.feet(B.base)}" if abs(B.base) > .01 else "first floor 0'-0\"", sh.S["small"], anchor="m", box=True)
    for n, (i, r) in enumerate(pads, 1):
        q = X(bimsite.clear_spot(r["plan"]["poly"], [x["plan"]["poly"] for j, x in pads if j != i] + [[(B.box[0], B.box[1]), (B.box[2], B.box[1]), (B.box[2], B.box[3]), (B.box[0], B.box[3])]]) if B.T[r["type"]].get("rest") else _mid(r["plan"]["poly"]))
        spots = [(q[0] + dx * k, q[1] + dy * k) for dx, dy in ((0, 0), (0, 26), (0, -26), (30, 0), (-30, 0), (30, 26), (-30, -26))]
        w = 9 * k
        free = next((s for s in spots if sh.free((s[0] - w, s[1] - w, s[0] + w, s[1] + w))), spots[0])
        _ring(sh, free, n, k)
    for i, r in grounds:                                             # spot heights at the corners and where a height was typed
        for s in r["plan"]["spots"]:
            c = X(s)
            sh.line((c[0] - 4 * k, c[1]), (c[0] + 4 * k, c[1]), "thin")
            sh.line((c[0], c[1] - 4 * k), (c[0], c[1] + 4 * k), "thin")
            left = c[0] > (x0 + x1 - nw) / 2
            sh.text(c[0] + (-7 if left else 7) * k, c[1] - 7 * k, bimsite._ht(s[2]), sh.S["small"], anchor="r" if left else "l", box=True)
    b = B.box
    D.dim(sh, X, (b[0], b[1]), (b[2], b[1]), -2.4)
    D.dim(sh, X, (b[0], b[1]), (b[0], b[3]), 2.4)
    if grounds:                                                      # from the building to the edge of the ground, each way
        g = [f(p[j] for _, r in grounds for p in r["plan"]["poly"]) for f in (min, max) for j in (0, 1)]
        mx, my = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for a, c in (((g[0], my), (b[0], my)), ((b[2], my), (g[2], my)), ((mx, g[1]), (mx, b[1])), ((mx, b[3]), (mx, g[3]))):
            if math.dist(a, c) > 3:
                D.dim(sh, X, a, c, 0)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, "Site plan", label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    D.north(sh, x0 + 520 * k, y1 - 24 * k)
    nx = x1 - nw + 18 * k
    cut, fill = sum(r["q"].get("cut", 0) for _, r in pads) / 27, sum(r["q"].get("fill", 0) for _, r in pads) / 27
    step = grounds[0][1]["plan"]["step"] if grounds else 1
    y, _, _ = sh.notes(nx, y0, x1 - nx, "Site notes", [
        *(["The ground is the one drawn in the modeler. Heights are in feet from its zero. A survey by a licensed surveyor replaces them before anything is built.",
            f"Lines of equal height are {step:g} ft apart. Every fifth line is heavier.",
            "Crosses mark the corners of the ground and the places where a height was typed.",
            "Numbered pieces are pads, paving, walks and lawn. Cut and fill run from the ground as drawn to the underside of each piece."] if grounds else [
            "No ground is drawn in the modeler, so there are no heights here and no cut or fill is counted.", "Numbered pieces are pads, paving, walks and lawn."]),
        *([f"Cut {cut:,.0f} CY and fill {fill:,.0f} CY in all" + (f", so about {abs(cut - fill):,.0f} CY " + ("is left over to place on the lot or haul away." if cut > fill else "has to be brought in.") if abs(cut - fill) >= 1 else ", which balance.")] if pads and grounds else []),
        "Property lines, setbacks, utilities and easements are not in the model. Add them from the survey.",
        "Slope finished ground away from the building at least 6 in within the first 10 ft."])
    rows = [[str(n), B.E[i].get("name") or B.T[r["type"]]["name"], f"{r['q'].get('plan', 0):,.0f}", f"{r['q'].get('cut', 0) / 27:,.0f}", f"{r['q'].get('fill', 0) / 27:,.0f}"] for n, (i, r) in enumerate(pads, 1)]
    if held:
        walls = {}
        for r in held:
            walls.setdefault(B.T[r["type"]]["name"].split(",")[0], []).append(r)
        y, _ = D.table(sh, nx, y + 14 * k, x1 - nx, "Retaining walls", ["Wall", "Feet", "SF of face", "Tallest"], [[w, f"{sum(r['q']['length'] for r in rs):,.0f}", f"{sum(r['q']['area'] for r in rs):,.0f}", D.feet(max(r["z"][1] - r["z"][0] for r in rs))] for w, rs in walls.items()], [3, 1, 1.2, 1], y1)
    if stands:
        tally = {}
        for r in sorted(stands, key=lambda r: list(B.T).index(r["type"])):
            n, ft = tally.get(r["type"], (0, 0.0))
            tally[r["type"]] = (n + r["q"].get("count", 1), ft + r["q"].get("length", 0))
        y, _ = D.table(sh, nx, y + 14 * k, x1 - nx, "Standing on the lot", ["What", "How much"], [[B.T[ty]["name"], f"{ft:,.0f} ft" if ft else f"{n:,.0f}"] for ty, (n, ft) in tally.items()], [4, 1], y1 - (120 * k if rows else 0))
    if rows:
        D.table(sh, nx, y + 14 * k, x1 - nx, "On the ground", *((["No.", "Piece", "SF", "Cut CY", "Fill CY"], rows + [["", "All pieces", "", f"{cut:,.0f}", f"{fill:,.0f}"]], [.6, 3, 1, 1, 1]) if grounds else (["No.", "Piece", "SF"], [q[:3] for q in rows], [.6, 4, 1.4])), y1)


# ---------------------------------------------------------------- joists and beams laid out in the modeler
def laid(B, l):
    """The beams, joists and columns a person laid out on a level with the Joists and beams tool."""
    beams = [(i, r) for i, r in B.R.items() if r["kind"] == "beam" and B.E[i].get("set") and r["level"] == l["id"] and r.get("plan")]
    sets = {B.E[i]["set"] for i, _ in beams}
    return beams + [(i, r) for i, r in B.R.items() if r["kind"] == "column" and B.E[i].get("set") in sets and r.get("plan")]


def frame_levels(B):
    return [l for l in B.m["levels"] if laid(B, l)]


def _short(name):
    return name.replace("Open-web steel joist, ", "").replace("Steel beam ", "").replace("Steel column ", "").replace(" deep", " joist")


def frame_sheet(sh, B, S, info, l):
    """One level's framing plan: the pieces laid out in the modeler, each run with its count and spacing."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    X, label = D.plan_box(sh, B, nw, (8.2, 8.2, 8.2, 8.2), most=S["plan_scale"])
    under = next((q for q in reversed(B.floors) if q["elev"] < l["elev"] - 1), l if l in B.floors else B.floors[-1])     # the walls that carry it
    for i, r in B.on(under):
        if r["kind"] == "wall" and r["level"] == under["id"]:
            sh.path([X(p) for p in r["plan"]["poly"]], "thin", D.LIGHT, fill=D.PALE, close=True)
    R = laid(B, l)
    sets = {B.E[i]["set"] for i, _ in R}
    pads = [(i, r) for i, r in B.R.items() if r["kind"] == "footing" and B.E[i].get("set") in sets and B.E[i].get("p")]
    for i, r in pads:
        sh.path([X(p) for p in r["plan"]["poly"]], "thin", D.MID, dash="dash", close=True)
    beams = [(i, r) for i, r in R if r["kind"] == "beam"]
    web = lambda r: bool(B.T[r["type"]].get("web"))
    js = []
    for i, r in beams:
        a, b = r["plan"]["a"], r["plan"]["b"]
        if web(r):
            sh.line(X(a), X(b), "thin", D.MID)
            ax = 0 if abs(a[0] - b[0]) >= abs(a[1] - b[1]) else 1
            lo, hi = sorted((a[ax], b[ax]))
            js.append((ax, r["type"], (a[1 - ax] + b[1 - ax]) / 2, lo, hi))
        else:
            sh.line(X(a), X(b), "heavy")
    gaps = sorted(q[2] - p[2] for p, q in zip(sorted(js), sorted(js)[1:]) if p[:2] == q[:2] and q[2] - p[2] > .5)
    oc0 = gaps[len(gaps) // 4] if gaps else 4.0                      # the usual spacing
    runs = []                                                         # joists side by side in one bay: [axis, type, [(across, low, high)]]
    for ax, ty, u, lo, hi in sorted(js):
        for run in runs:
            _, lo2, hi2 = run[2][-1]
            if run[0] == ax and run[1] == ty and .5 < u - run[2][-1][0] <= 1.6 * oc0 and min(hi, hi2) - max(lo, lo2) > .5 * min(hi - lo, hi2 - lo2):
                run[2].append((u, lo, hi))
                break
        else:
            runs.append([ax, ty, [(u, lo, hi)]])
    for ax, ty, v in sorted(runs, key=lambda q: -len(q[2]))[:60]:
        if len(v) < 3 or (v[-1][0] - v[0][0]) * X.p < 80 * k:
            continue
        oc = st.median(b[0] - a[0] for a, b in zip(v, v[1:]))
        lo, hi = max(q[1] for q in v), min(q[2] for q in v)
        if hi <= lo:
            lo, hi = v[len(v) // 2][1:]
        at = lo + (hi - lo) * .3
        p, q = ((at, v[0][0]), (at, v[-1][0])) if ax == 0 else ((v[0][0], at), (v[-1][0], at))
        a, b = X(p), X(q)
        sh.line(a, b, "medium")
        for c in (a, b):
            sh.circle(c, 2.2 * k, "thin", fill=D.BLACK)
        c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        sh.text(c[0], c[1], f"{len(v)} {_short(B.T[ty]['name']).upper()} AT {D.feet(oc)}", sh.S["small"], True, anchor="m", rot=90 if ax == 0 else 0, box=True)
    seen = set()
    for i, r in sorted(beams, key=lambda q: -q[1]["q"].get("length", 0)):
        if web(r):
            continue
        a, b = X(r["plan"]["a"]), X(r["plan"]["b"])
        if math.dist(a, b) < 60 * k:
            continue
        flat = abs(a[1] - b[1]) <= abs(a[0] - b[0])
        c = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        t = _short(B.T[r["type"]]["name"]).upper() + (" (SLOPED)" if abs(B.E[i].get("tilt") or 0) > .01 else "")
        w, h = sh.len(t, sh.S["small"], True) / 2 + 2 * k, 5 * k
        spot = (c[0], c[1] - 8 * k) if flat else (c[0] - 8 * k, c[1])
        bb = (spot[0] - w, spot[1] - h, spot[0] + w, spot[1] + h) if flat else (spot[0] - h, spot[1] - w, spot[0] + h, spot[1] + w)
        if not sh.free(bb) and (r["type"], flat) in seen:
            continue
        seen.add((r["type"], flat))
        ang = 0 if flat else 90
        if abs(a[1] - b[1]) > 12 * k and abs(a[0] - b[0]) > 12 * k:      # a hip or valley beam: lettered once, level
            ang = 0
        sh.text(spot[0], spot[1], t, sh.S["small"], True, anchor="m", rot=ang, box=True)
    cols = [(i, r) for i, r in R if r["kind"] == "column"]
    for i, r in cols:
        sh.path([X(p) for p in r["plan"]["poly"]], "medium", fill=D.BLACK, close=True)
    b = B.box
    D.dim(sh, X, (b[0], b[1]), (b[2], b[1]), -5.2)
    D.dim(sh, X, (b[0], b[1]), (b[0], b[3]), 5.2)
    for ax in (0, 1):                                                # the lines of columns, from outside wall to outside wall
        at = sorted({round(B.E[i]["p"][ax] * 2) / 2 for i, _ in cols if b[ax] + 1 < B.E[i]["p"][ax] < b[ax + 2] - 1})
        if not at or len(at) > 14:
            continue
        stops = [b[ax], *at, b[ax + 2]]
        for u, v in zip(stops, stops[1:]):
            if ax == 0:
                D.dim(sh, X, (u, b[1]), (v, b[1]), -3)
            else:
                D.dim(sh, X, (b[0], u), (b[0], v), 3)
    title = f"{l['name']} framing plan"
    sh.view_title(x0 + 4 * k, y1 - 14 * k, 1, title, label)
    D.bar(sh, x0 + 330 * k, y1 - 16 * k, X.p)
    D.north(sh, x0 + 520 * k, y1 - 24 * k)
    nx = x1 - nw + 18 * k
    rows = {}
    for i, r in R + pads:
        q = rows.setdefault(B.T[r["type"]]["name"], [0, 0.0, 0.0])
        q[0] += 1
        q[1] += r["q"].get("length", 0) or r["q"].get("height", 0) or 0
        q[2] += (r["q"].get("length", 0) or r["q"].get("height", 0) or 0) * float(B.T[r["type"]].get("plf") or 0)
    lb = sum(q[2] for q in rows.values())
    over = [B.E[s] for s in sets if s in B.E]
    y, _, _ = sh.notes(nx, y0, x1 - nx, "Framing notes", [
        "Every size on this sheet is a placeholder for pricing and layout. The modeler picks it by simple rules from the loads typed there, or it was picked by hand. A licensed engineer calculates the loads and sets the real sizes, connections and bracing.",
        "Heavy lines are beams. Thin gray lines are joists, lettered once for each run with their number and spacing. Black squares are columns, and dashed squares the pads under them.",
        *(["Beams marked SLOPED follow the roof. Pieces under a hip roof are cut where the roof changes side."] if any(abs(B.E[i].get("tilt") or 0) > .01 for i, _ in beams) else []),
        *([f"This framing carries {', '.join(sorted({B.T[e['type']]['name'].lower() for e in over}))}."] if over else []),
        "Bridging, bracing, deck fastening and openings in the deck are not drawn. Show them on the engineer's drawings.",
        f"Gray walls are the walls of {under['name']}, which carry this framing."])
    D.table(sh, nx, y + 14 * k, x1 - nx, "Pieces on this sheet", ["Piece", "No.", "Feet"], [[n, str(c), f"{f:,.0f}" if f else "-"] for n, (c, f, _) in sorted(rows.items(), key=lambda q: -q[1][1])] + ([["Steel in all, by the weights the modeler uses", "", f"{lb / 2000:,.1f} T"]] if lb else []), [3.2, .7, 1], y1)


# ---------------------------------------------------------------- curved walls
def curves(sh, X, B, l):
    """Radius and length along the curve beside each curved wall of a level."""
    out = 0
    for i, r in B.on(l):
        e = B.E.get(i) or {}
        if r["kind"] != "wall" or not e.get("bulge") or r["level"] != l["id"]:
            continue
        arc = bimarc.of(e)
        mid = arc.at(arc.L * .36)                                     # clear of what sits at the middle of the wall
        d = (mid[0] - arc.c[0], mid[1] - arc.c[1])
        g = math.hypot(*d) or 1
        d = (d[0] / g, d[1] / g)
        cx, cy = (B.box[0] + B.box[2]) / 2, (B.box[1] + B.box[3]) / 2
        way = -1 if (mid[0] - cx) * d[0] + (mid[1] - cy) * d[1] >= 0 else 1         # into the building, clear of the dimensions outside
        thick = B.T[r["type"]]["thick"] / 24
        a = X((mid[0] + d[0] * way * thick, mid[1] + d[1] * way * thick))
        b = X((mid[0] + d[0] * way * (thick + 3.2), mid[1] + d[1] * way * (thick + 3.2)))
        sh.line(a, b, "thin")
        sh.circle(a, 1.8 * sh.k, "thin", fill=(0, 0, 0))
        left = b[0] < a[0] - 1
        sh.text(b[0] + (-3 if left else 3) * sh.k, b[1] - 5 * sh.k, f"R {feet_of(arc.R)} TO CENTER LINE", sh.S["small"], True, anchor="r" if left else "l", box=True)
        sh.text(b[0] + (-3 if left else 3) * sh.k, b[1] + 5 * sh.k, f"{feet_of(arc.L)} along the curve", sh.S["small"], anchor="r" if left else "l", box=True)
        out += 1
    return out


def feet_of(x):
    import drawsheets as D
    return D.feet(x)


# ---------------------------------------------------------------- alternates
def alts(B):
    """The alternates saved with the model whose objects are still in it: [(number, alternate, [ids])]."""
    out = []
    for a in B.m.get("alts") or []:
        ids = [i for i in a.get("ids") or [] if i in B.R or i in B.yard]
        if ids:
            out.append((len(out) + 1, a, ids))
    return out


def _what(B, ids):
    n = {}
    for i in ids:
        r = B.R.get(i) or B.yard[i]
        name = B.T[r["type"]]["name"] if r.get("type") in B.T else r["kind"]
        n[name] = n.get(name, 0) + 1
    return "; ".join(f"{c} x {t}" if c > 1 else t for t, c in sorted(n.items(), key=lambda q: -q[1]))[:160]


def alts_sheet(sh, B, S, info, l):
    """The alternates as a list, with a key plan of each level that shows what belongs to them."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    A = alts(B)
    nw = min(640 * k, (x1 - x0) * .42)
    nx = x1 - nw
    rows = [[f"A{n}", a.get("name") or f"Alternate {n}", "Add" if a.get("kind") == "add" else "Deduct", _what(B, ids)] for n, a, ids in A]
    y, _ = D.table(sh, nx, y0, nw, "Alternates", ["Mark", "Alternate", "Kind", "What it covers"], rows, [.6, 2.4, .8, 3.6], y1 - 200 * k)
    sh.notes(nx, y + 16 * k, nw, "Notes on alternates", [
        "An alternate is a part of the work priced on its own, so the owner can take it or leave it. The amounts are in the estimate, not on the drawings.",
        "The other sheets show the building with every alternate in it. A deduct alternate takes its objects out of the work. An add alternate is left out of the base price until the owner takes it.",
        "Marks on the key plans show the objects of each alternate. An object on the site plan or the roof is listed here and not marked.",
        "State in the bid which alternates the price includes."])
    lv = [q for q in B.floors if any(i in B.R and q["id"] in (B.R[i].get("on") or [B.R[i]["level"]]) for _, _, ids in A for i in ids)][:4] or B.main[:1]
    cols = 1 if len(lv) == 1 else 2
    rws = math.ceil(len(lv) / cols)
    cw, ch = (nx - 24 * k - x0) / cols, (y1 - y0) / rws
    b = B.box
    s, label = D.fit(b[2] - b[0] + 12, b[3] - b[1] + 12, cw - 20 * k, ch - 60 * k, .25)
    for n, q in enumerate(lv):
        cx0, cy0 = x0 + (n % cols) * cw, y0 + (n // cols) * ch
        X = D.View(sh, s, cx0 + cw / 2 - (b[0] + b[2]) / 2 * s * 72, cy0 + (ch - 40 * k) / 2 + (b[1] + b[3]) / 2 * s * 72)
        D.shell(sh, X, B, q, walls="gray", tags=False)
        for no, a, ids in A:
            for i in ids:
                r = B.R.get(i)
                if not r or q["id"] not in (r.get("on") or [r["level"]]) or not r.get("plan"):
                    continue
                pl = r["plan"]
                P = pl.get("poly") or ([pl["a"], pl["b"]] if "a" in pl else None)
                if not P and "c" in pl and "u" in pl:                # a door or window: its width across the wall
                    (cx, cy), (ux, uy), hw, ht = pl["c"], pl["u"], pl["w"] / 2, pl.get("t", .5) / 2 + .15
                    P = [[cx + ux * a - uy * b_, cy + uy * a + ux * b_] for a, b_ in ((-hw, -ht), (hw, -ht), (hw, ht), (-hw, ht))]
                if not P:
                    continue
                if len(P) > 2:
                    sh.path([X(p) for p in P], "heavy", close=True)
                else:
                    sh.line(X(P[0]), X(P[1]), "heavy")
                c = X(_mid(P))
                spots = [(c[0] + dx * k, c[1] + dy * k) for dx, dy in ((0, -16), (0, 16), (18, 0), (-18, 0), (18, -16), (-18, 16), (0, -32), (0, 32))]
                w = 9 * k
                at = next((p for p in spots if sh.free((p[0] - w, p[1] - w, p[0] + w, p[1] + w))), spots[0])
                _ring(sh, at, f"A{no}", k, 9.5)
        sh.view_title(cx0 + 4 * k, cy0 + ch - 14 * k, n + 1, f"{q['name']} key plan" if len(B.floors) > 1 else "Key plan", label, width=cw - 30 * k)


# ---------------------------------------------------------------- sheets laid out by hand
def own_sheets(B):
    return [s for s in B.m.get("layouts") or [] if s.get("views")]


def own_pages(B, info):
    """The sheets a person laid out in the modeler, each as (name, one-page PDF, the part of it that holds the views, its views one by
    one: [(one-page PDF, the part it fills, x, y)] with x and y as fractions of the sheet)."""
    import pymupdf
    import bimsheets
    rows = own_sheets(B)
    if not rows:
        return []
    skip = {"kind": "table", "ref": "", "x": 0, "y": 0}               # keeps the numbers of the views, and draws nothing
    lone = [{**s, "id": f"{s.get('id')}_{n}", "views": [skip] * n + [{**v, "x": .01, "y": .01}]} for s in rows for n, v in enumerate(s["views"])]
    src = pymupdf.open(stream=bimsheets.pdf({**B.m, "alts": [], "layouts": rows + lone}, {"name": info.get("project") or "Project"}, "archd"), filetype="pdf")
    scratch = pymupdf.open()
    _, area, _ = bimsheets._sheet(scratch, "archd", "x", 1, 0, "x", "")
    scratch.close()
    names = [s["name"] for s in rows + lone]
    start = next((j for j in range(len(src) - len(names), -1, -1) if all(names[n] in src[j + n].get_text() for n in range(len(names)))), None)
    if start is None:
        src.close()
        return []

    def one(n):
        d = pymupdf.open()
        d.insert_pdf(src, from_page=start + n, to_page=start + n)
        return d
    out, at = [], len(rows)
    for n, s in enumerate(rows):
        parts = []
        for v in s["views"]:
            d = one(at)
            at += 1
            u = _used(d[0], area)
            if u is None:                                             # a view of something that is gone
                d.close()
            else:
                parts.append((d, u, v["x"], v["y"]))
        out.append((s["name"], one(n), area, parts))
    src.close()
    return out


def _used(pg, area):
    """The part of a page's drawing area that something is drawn on, or None."""
    import pymupdf
    clip = pymupdf.Rect(*area)
    out = None
    for q in [d["rect"] for d in pg.get_drawings()] + [pymupdf.Rect(b[:4]) for b in pg.get_text("blocks")] + [pymupdf.Rect(b["bbox"]) for b in pg.get_image_info()]:
        if q.width > clip.width and q.height > clip.height:           # the sheet's border
            continue
        q = (q + (-2, -2, 2, 2)) & clip
        if q.width > 4 and q.height > 4:
            out = q if out is None else out | q
    return out


def _place(parts, box):
    """Each view's corner on the sheet at its own scale, as near as it can be to where it was put, or None when they do not fit so."""
    x0, y0, x1, y1 = box
    out = []
    for _, u, x, y in parts:
        if u.width > x1 - x0 or u.height > y1 - y0:
            return None
        out.append((min(x0 + x * (x1 - x0), x1 - u.width), min(y0 + y * (y1 - y0), y1 - u.height)))
    q = [(a, b, a + p[1].width, b + p[1].height) for (a, b), p in zip(out, parts)]
    clash = any(min(a[2], b[2]) - max(a[0], b[0]) > 2 and min(a[3], b[3]) - max(a[1], b[1]) > 2 for i, a in enumerate(q) for b in q[:i])
    return None if clash else out


def own_sheet(sh, B, S, info, page):
    """One of those sheets set inside this set's border and title strip, its views at their own scales where they fit."""
    import pymupdf
    name, one, area, parts = page
    x0, y0, x1, y1 = sh.area
    k = sh.k
    y1 -= 30 * k
    at = _place(parts, (x0, y0, x1, y1)) if parts else None
    if at:
        def put(pg):
            for (d, u, _, _), (a, b) in zip(parts, at):
                pg.show_pdf_page(pymupdf.Rect(a, b, a + u.width, b + u.height), d, 0, clip=u)
                d.close()
            one.close()
        sh.over.append(put)
        f = 1.0
    else:                                                             # too full for that: the whole sheet, smaller
        w, h = area[2] - area[0], area[3] - area[1]
        f = min((x1 - x0) / w, (y1 - y0) / h)
        rect, clip = pymupdf.Rect(x0, y0, x0 + w * f, y0 + h * f), pymupdf.Rect(*area)
        sh.over.append(lambda pg: (pg.show_pdf_page(rect, one, 0, clip=clip), one.close(), [d.close() for d, *_ in parts]))
    sh.text(x0, y1 + 16 * k, "Laid out by hand in the modeler. Scales are as noted under each view" + ("." if abs(f - 1) < .02 else f", times {f:.2f} for this sheet size."), sh.S["note"], bold=abs(f - 1) >= .02)
