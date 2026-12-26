"""Stair details, and the edge of a flat roof. Steps, rails and roof layers come from the model's own types and sizes; what the
model does not hold (a parapet, a drain, edge metal) is drawn dashed and named as not in the model or the price."""
import math

import bimgeom as G
import bimstair
import drawdetail
import drawwell
from drawdetail import _Pen, P, LABEL

SMALL = 9.0          # points for an inch: 1-1/2" = 1'-0"
SMALL_LABEL = '1 1/2" = 1\'-0"'


# ---------------------------------------------------------------- stairs
def stairs(B):
    """The stairs worth a detail: a storey or most of one, highest first. A stoop's few steps are left out."""
    out = [(i, r) for i, r in B.R.items() if r["kind"] == "stair" and r["q"]["height"] > 4 and bimstair.shape_of(B.E[i], B.T[r["type"]]) != "spiral"]
    return sorted(out, key=lambda q: (B.E[q[0]]["level"] in {l["id"] for l in B.below}, -q[1]["q"]["height"]))


def has(B):
    return bool(stairs(B))


def home(B):
    import drawhard
    return drawhard.is_home(B)


def rails(B, i):
    """The railings of a stair, and those around the floor opening it comes up through."""
    on = [r for j, r in B.R.items() if r["kind"] == "railing" and B.E[j].get("stair") == i]
    top = [r for j, r in B.R.items() if r["kind"] == "railing" and not B.E[j].get("stair") and abs(r["z"][0] - B.R[i]["z"][1]) < .2]
    return on, top


def checks(B):
    """[(ok or None, stair, what, as drawn, usual limit)] against the residential code for a house and the building code for the rest."""
    import drawsheets as D
    h = home(B)
    out = []
    for n, (i, r) in enumerate(stairs(B)[:3], 1):
        q, nm = r["q"], f"{n}"
        lim = (7.75, 10.0, 36.0) if h else (7.0, 11.0, 44.0)
        out.append((q["riser_in"] <= lim[0] + .005, nm, "Riser", f"{q['riser_in']:.2f} in", f"{drawdetail._inch(lim[0])} in at most"))
        out.append((q["tread_in"] >= lim[1] - .005, nm, "Tread", f"{q['tread_in']:.3g} in", f"{lim[1]:g} in at least"))
        w = q["width"] * 12
        out.append((w >= 36 - .01 if h else True if w >= 44 - .01 else None if w >= 36 - .01 else False, nm, "Width", f"{w:.3g} in", "36 in at least" if h else "44 in, or 36 in for fewer than 50 people"))
        if not h:
            up = q["height"] / max(1, q["flights"])
            out.append((up <= 12.005, nm, "Rise between landings", f"{up:.3g} ft", "12 ft at most"))
        hd = drawwell.headroom(B, i, r)
        hd, over = (hd[0], hd[3]) if hd else (None, "")
        out.append((True, nm, "Headroom", "open above", "80 in at least") if hd is None else (False, nm, "Headroom", "the floor above is not open", "80 in at least") if hd < 1 else (hd * 12 >= 80 - .05, nm, "Headroom", f"{hd * 12:.0f} in under the {over if over != 'stair' else 'next flight'}", "80 in at least"))
        on, top = rails(B, i)
        built = B.T[r["type"]]
        guard = built.get("cost") and any(c[0] == "STL-GUARD" for c in built["cost"]) and (B.E[i].get("guard") or "both") != "none"
        if on:
            hs = sorted({round(B.T[x["type"]]["h"] * 12, 1) for x in on})
            ok = all(34 - .05 <= v <= 38 + .05 for v in hs)
            out.append((ok or None, nm, "Rail on the stair", " and ".join(f"{v:g} in" for v in hs), "handrail 34 to 38 in" + ("" if h else ", both sides")))
        elif not guard:
            out.append((False, nm, "Rail on the stair", "none in the model", "handrail 34 to 38 in" + ("" if h else ", both sides")))
        else:
            out.append((None, nm, "Rail on the stair", "guardrail of the stair type", "handrail 34 to 38 in, both sides"))
        if top:
            hs = sorted({round(B.T[x["type"]]["h"] * 12, 1) for x in top})
            need = 36 if h else 42
            out.append((hs[0] >= need - .05, nm, "Guard at the opening", " and ".join(f"{v:g} in" for v in hs), f"{need} in at least"))
        gaps = sorted({B.T[x["type"]]["gap"] - B.T[x["type"]].get("bal_w", 0) for x in on + top if B.T[x["type"]].get("fill") == "balusters" and B.T[x["type"]].get("gap")})
        gaps += sorted({B.T[x["type"]]["h"] * 12 / (int(B.T[x["type"]].get("rails") or 1) + 1) for x in on + top if B.T[x["type"]].get("fill") == "rails"})
        if gaps:
            out.append((max(gaps) < 4, nm, "Openings in the rail", f"{max(gaps):.3g} in", "under 4 in"))
    return out


def _steps(sh, B, cell, n, i, r):
    """Three steps cut through, at the stair's own rise and run."""
    import drawsheets as D
    t, q = B.T[r["type"]], r["q"]
    k = sh.k
    x0, y0, x1, y1 = cell
    R, T = q["riser_in"], q["tread_in"]
    kind = t.get("build") or "closed"
    nose = 1.0
    pen = _Pen(sh, x0 + 6 * P * k, y0 + (y1 - y0) * .5 + R * P * k * .9, x0 + (6 + 2.75 * T + 3) * P * k)
    s = R / T
    end = 2.7 * T
    if kind in ("closed", "open"):                                    # wood: stringer behind, treads on it
        pen.poly([(-4, -4 * s - 10), (-4, -1.05), (0, -1.05), (0, 0)] + [p for j in range(3) for p in ((j * T, (j + 1) * R - 1.05 if j < 2 else 3 * R - 1.05), ((j + 1) * T if j < 2 else end, (j + 1) * R - 1.05))] + [(end, end * s - 10 + R * .3)], fill=D.PALE, w="thin")
        pen.box(-4, -1.05, 0, 0, w="medium", fill=D.WHITE)
        for j in range(3):
            x, z = j * T, (j + 1) * R
            pen.box(x - nose, z - 1.05, min(x + T, end), z, w="medium", fill=D.WHITE)
            if kind == "closed":
                pen.box(x, z - R, x + .75, z - 1.05, w="medium", fill=D.WHITE)
        pen.say((1.6 * T, 2 * R - .5), "Tread, 1 in stock or thicker, glued and screwed")
        pen.say((T + .4, R + (R - 1) * .45) if kind == "closed" else (T - .5, R + 2), "Riser board, nailed to the tread behind it" if kind == "closed" else "No riser: keep the open gap under 4 in")
        pen.say((.45 * T, -1.6), "Stringer, cut by the stair maker, three or more")
    elif kind == "solid":
        pts = [(-3, -3 * s - 7)]
        for j in range(3):
            pts += [(j * T, j * R), (j * T - .5, (j + 1) * R)]
        pen.poly(pts[:1] + [(-3, 0)] + pts[1:] + [(end, 3 * R), (end, end * s - 7 + R * .3)], fill=D.PALE, w="medium")
        pen.say((.5 * T, R * .1), f"Precast concrete, {t.get('waist') or 6:g} in at its thinnest, rebar by the maker")
        pen.say((T - .4, 2 * R - .3), "Rounded nosing with a grip strip")
    else:                                                             # steel pan filled with concrete, or a middle stringer
        pen.poly([(-4, -4 * s - 9), (-4, -4 * s + 3), (end, end * s + 3), (end, end * s - 9)], fill=D.PALE, w="medium")
        for j in range(3):
            x, z = j * T, (j + 1) * R
            pen.poly(([(x, z - R if j else 0)] if kind == "pan" else []) + [(x - .9, z), (x - .9, z - 1.9), (min(x + T, end), z - 1.9), (min(x + T, end), z - .4 if j < 2 else z - 1.9)], w="heavy", close=False)
            pen.box(x - .7, z - 1.75, min(x + T - .7, end), z, fill=D.WHITE, w="thin")
        pen.say((1.5 * T, 2 * R - .9), "Concrete fill in a bent steel pan" if kind == "pan" else "Tread and its steel plate")
        pen.say((T - .85, 2 * R - .9), "Nosing rounded, with a contrasting strip")
        pen.say((.5 * T, -2.2), "Steel stringer" + (" in the middle" if kind == "mono" else " each side") + ", size and welds by the stair engineer")
    pen.letter(y0 + 40 * k)
    V = _In(pen)
    D.dim(sh, V, (T, R), (T * 2, R), -(R + (13 if kind != "solid" else 10)) * .75, f"{T:.4g} in run")
    D.dim(sh, V, (-2.4, 0), (-2.4, R), 1e-6, f"{R:.2f} in")
    if kind in ("closed", "open"):
        a = pen((-nose, R))
        sh.text(a[0] - 4 * k, a[1] - 9 * k, "1 in nosing", sh.S["small"], anchor="r")
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Steps", sh.at(LABEL))


class _In:
    """What D.dim needs of a pen: inches to the sheet."""

    def __init__(self, pen):
        self.pen, self.p = pen, pen.p

    def __call__(self, q):
        return self.pen(q)


def _wallrail(sh, B, cell, n):
    """A handrail on a wall: its grip, its bracket and the room for fingers."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    pen = _Pen(sh, x0 + 9 * P * k, y0 + (y1 - y0) * .5, x0 + 17 * P * k)
    h = home(B)
    pen.box(-5.6, -11, -5.1, 9, fill=D.PALE)
    pen.box(-5.1, -11, -.5, 9)
    pen.box(-.5, -11, 0, 9, fill=D.PALE)
    pen.box(-5.0, -3.4, -.5, .1, fill=D.WHITE, cross=True)            # backing in the wall
    r = .75
    c = pen((1.5 + r, 1.6))
    sh.circle(c, r * P * k, "heavy", fill=D.PALE)
    pen.poly([(0, -2.6), (.25, -2.6), (.25, -.6), (0, -.6)], w="medium", fill=D.WHITE)
    pen.poly([(.25, -1.8), (1.9, -1.8), (2.25, -.9), (2.25, .85)], w="heavy", close=False)
    pen.say((1.5 + r + .4, 1.9), "Round rail, 1-1/4 to 2 in across, smooth its whole length")
    pen.say((2.2, -.6), "Bracket every 4 ft or as its maker says")
    pen.say((-2.8, -2.4), "Solid backing between the studs")
    pen.say((-.25, 6), "Wall finish")
    pen.letter(y0 + 40 * k)
    V = _In(pen)
    D.dim(sh, V, (0, 4.0), (1.5, 4.0), 1e-6, " ")
    a = pen((1.9, 4.0))
    sh.text(a[0], a[1], "1 1/2 in or more", sh.S["dim"])
    a = pen((6, -7.5))
    sh.text(a[0], a[1], "TOP OF RAIL 34 TO 38 IN ABOVE THE NOSINGS", sh.S["small"], True)
    sh.text(a[0], a[1] + 12 * k, "Ends turn back to the wall or a post." + ("" if h else " Past the top step 12 in, past the bottom one a tread."), sh.S["small"])
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Handrail on a wall", sh.at(LABEL))


def _guard(sh, B, cell, n, i, r):
    """The guard at the floor opening, seen from the side, from the model's own railing type."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    on, top = rails(B, i)
    t = B.T[(top or on)[0]["type"]] if top or on else None
    H = (t["h"] * 12) if t else (36 if home(B) else 42)
    p = SMALL * k
    ox, oy = x0 + 110 * k, y0 + (y1 - y0) * .5 + H * p / 2
    X = lambda a, b: (ox + a * p, oy - b * p)
    W = 48.0
    dash = None if t else "dash"
    sh.rect(*X(-8, 0), *X(W + 8, -1), "medium", fill=D.PALE)
    sh.rect(*X(-8, -1), *X(W + 8, -11), "thin")
    fill = t.get("fill") if t else "balusters"
    pw = t.get("post_w", 1.5) if t else 1.5
    rd = t.get("rail_d", 1.5) if t else 1.5
    for a in (0, W):
        cap = 1 if t and t.get("caps") else 0
        sh.path([X(a - pw / 2, H + cap), X(a + pw / 2, H + cap), X(a + pw / 2, 0), X(a - pw / 2, 0)], "medium", fill=D.WHITE, dash=dash, close=True)
    sh.path([X(pw / 2, H), X(W - pw / 2, H), X(W - pw / 2, H - rd), X(pw / 2, H - rd)], "medium", dash=dash, close=True)
    if fill == "balusters":
        gap, bw = (t.get("gap", 4.5), t.get("bal_w", .75)) if t else (4.5, .75)
        m = max(1, math.ceil((W - pw) / gap))
        sh.line(X(pw / 2, 3), X(W - pw / 2, 3), "medium")
        for j in range(1, m):
            a = pw / 2 + (W - pw) * j / m
            sh.path([X(a - bw / 2, H - rd), X(a + bw / 2, H - rd), X(a + bw / 2, 3), X(a - bw / 2, 3)], "thin", dash=dash, close=True)
        c = X(pw / 2 + (W - pw) * 2.5 / m, H * .5)
        sh.circle(c, 2 * p * .98, "medium", D.MID, dash="dash")
    elif fill == "rails":
        m = int(t.get("rails") or 1)
        for j in range(1, m + 1):
            sh.line(X(pw / 2, H * j / (m + 1)), X(W - pw / 2, H * j / (m + 1)), "medium")
    elif fill == "glass":
        sh.rect(*X(pw / 2 + .5, H - rd - .5), *X(W - pw / 2 - .5, 2), "thin")
        sh.line(X(W * .4, H * .4), X(W * .55, H * .65), "thin")
    V = _In2(X, p)
    D.dim(sh, V, (-4.5, 0), (-4.5, H), 1e-6, f"{H:g} in")
    lx = X(W + 11, 0)[0]
    rows = [(H - rd / 2, "Top rail, from the model's railing type: " + t["name"].split(",")[0] if t else "Guard: none in the model or the price. Add a railing in the modeler."),
            (H * .5, "A ball 4 in across does not pass anywhere" if fill == "balusters" else "Safety glass made for guards, by its maker" if fill == "glass" else f"Rails {H / (m + 1):.3g} in apart: the usual limit is under 4 in, also when pushed" if fill == "rails" else "Fill the guard so a ball 4 in across does not pass"), (4, "Post anchored to the floor framing for 200 lb pushed at the top, by the engineer"), (-6, "Edge of the floor opening, header by the engineer")]
    for z, s_ in rows:
        a = X(W + (4 if z < 0 else 0), z)
        sh.circle(a, 1.6 * k, "thin", fill=(0, 0, 0))
        sh.line(a, (lx - 4 * k, a[1]), "thin")
        for j, ln in enumerate(sh.wrap(s_, max(120 * k, x1 - lx - 10 * k), sh.S["small"])[:3]):
            sh.text(lx, a[1] + j * 11 * k, ln, sh.S["small"])
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Guard at the opening", sh.at(SMALL_LABEL))


class _In2:
    def __init__(self, X, p):
        self.X, self.p = X, p

    def __call__(self, q):
        return self.X(q[0], q[1])


def _top(sh, B, cell, n, i, r):
    """Where the stair meets the upper floor."""
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    t, q = B.T[r["type"]], r["q"]
    fl = next((f for f in B.R.values() if f["kind"] == "floor" and abs(f["z"][1] - r["z"][1]) < .12), None)
    if not fl:
        return False
    R, T = q["riser_in"], q["tread_in"]
    th = max(3.0, (fl["z"][1] - fl["z"][0]) * 12)
    wood = (t.get("build") or "closed") in ("closed", "open")
    pen = _Pen(sh, x0 + (1.9 * T + 5) * SMALL * k, y0 + (y1 - y0) * .42, x0 + (1.9 * T + 5 + 34) * SMALL * k)
    pen.p = SMALL * k
    s = R / T
    a = -1.9 * T
    tt = 1.05 if wood else 0 if t.get("build") == "solid" else 2.0        # how thick a tread is; precast steps are one piece
    pen.poly([(a, a * s - R - 9.5), (a, -2 * R - tt), (-T, -2 * R - tt), (-T, -R - tt), (0, -R - tt), (0, -R - 9.5 + 2)], fill=D.PALE, w="thin" if tt else "medium")       # the stringer
    for j in (1, 2):
        x, z = -j * T, -j * R
        if tt:
            pen.box(max(x, a) - (1 if x >= a else 0), z - tt, x + T, z, w="medium", fill=D.WHITE)
        if x >= a and wood and t.get("build") != "open":
            pen.box(x, z - R, x + .75, z - 1.05, w="medium", fill=D.WHITE)
        elif x >= a and t.get("build") == "pan":
            pen.poly([(x, z - R), (x - .9, z - tt)], w="heavy", close=False)
    if wood and t.get("build") != "open":
        pen.box(0, -R, .75, -1, w="medium", fill=D.WHITE)             # the last riser, against the header
    elif not wood:
        pen.box(0, -R, .8, 0, w="medium", fill=D.WHITE)               # the plate or edge that closes the last riser
    lay = B.T[fl["type"]].get("layers") or []
    z = 0.0
    for m_, L in enumerate(lay or [{"name": B.T[fl["type"]]["name"], "t": th}]):
        d = L["t"]
        pen.box(-1 if m_ == 0 and wood else .8, z - d, 28, z, fill=D.PALE if m_ == 0 else D.WHITE, w="medium")
        z -= d
    if wood:
        for j in (0, 1):
            pen.box(.8 + 1.75 * j, -th, .8 + 1.75 * (j + 1), -(lay[0]["t"] if len(lay) > 1 else .75), cross=True, w="medium")
        pen.say((2.2, -th * .6), "Doubled header, size by the engineer")
        pen.say((.3, -R + .4 - 1.4), "Stringer hung on the header with steel hangers")
    else:
        pen.box(.8, -th - 8, 5.8, -th, w="heavy", fill=D.PALE)
        pen.say((3.3, -th - 4.5), "Edge beam, size and connection by the engineer")
    pen.say((18, -.4), B.T[fl["type"]]["name"])
    pen.say((-.6 if wood else .4, -.3), "Top nosing in line with the others, level with the finished floor")
    pen.say((-1.4 * T, -2 * R + .0), "Every riser alike: 3/8 in is the most one may differ")
    pen.letter(y0 + 40 * k)
    D.dim(sh, _In(pen), (25, -th), (25, 0), 1e-6, f"{drawdetail._inch(th)} in floor")
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Top of the stair", sh.at(SMALL_LABEL))
    return True


STAIR_NOTES = ["Steps, widths and rails are drawn from the stairs in the model. Brackets, hangers, headers and anchors are typical and are sized by the stair maker and the engineer.",
               "Finish floors change the first and the last riser. Measure from finish to finish before the stair is ordered.",
               "Shop drawings of the stair come to the designer before it is made."]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    i, r = stairs(B)[0]
    w = (x1 - nw - x0) / 2
    ym = (y0 + y1) / 2
    _steps(sh, B, (x0, y0, x0 + w, ym), 1, i, r)
    _wallrail(sh, B, (x0 + w, y0, x0 + 2 * w - 10 * k, ym), 2)
    n = 3
    n += bool(_top(sh, B, (x0, ym, x0 + w, y1), 3, i, r))
    _guard(sh, B, (x0 + w, ym, x0 + 2 * w - 10 * k, y1), n, i, r)
    nx = x1 - nw + 10 * k
    w_ = nw - 10 * k
    L = stairs(B)[:3]
    rows = [[str(j), B.T[q["type"]]["name"], f"{int(q['q']['risers'])}", D.feet(q["q"]["height"], S["spaced"])] for j, (_, q) in enumerate(L, 1)]
    y, _ = D.table(sh, nx, y0, w_, "Stairs", ["No.", "Kind", "Risers", "Rise"], rows, [.6, 3.4, 1, 1.2], y1)
    ck = checks(B)
    y, _ = D.table(sh, nx, y + 16 * k, w_, "Against the usual limits", ["Stair", "Part", "As drawn", "Limit", ""], [[a, b, c, d, "OK" if ok else "Check" if ok is None else "Fix"] for ok, a, b, c, d in ck], [.7, 1.7, 1.5, 2.2, .8], y1, S["small"])
    law = "The limits are the residential code's as commonly adopted (IRC R311.7 and R312)." if home(B) else "The limits are the building code's as commonly adopted (IBC 1011, 1014 and 1015)."
    sh.notes(nx, y + 16 * k, w_, "Stair notes", [law + " The code in force where the building stands decides.", *STAIR_NOTES], bottom=y1)


# ---------------------------------------------------------------- the edge of a flat roof
def parapet(B):
    """How far the outside walls stand above the roof in the model, in inches; 0 when they stop at it."""
    f = drawdetail.flat_facts(B)
    if not f:
        return 0.0
    top = B.R[f[1]["id"]]["z"][1]
    up = max(B.R[i]["z"][1] for i in B.ext) - top
    return round(up * 12, 1) if up > .35 else 0.0


def held(B):
    """The price codes the model's roofs and roof drains carry, so the sheet lists as missing only what is missing."""
    import bimroof
    out = {c[0] for i, r in B.R.items() if r["kind"] == "roof" for c in bimroof.edge_cost(B.E[i], B.T[r["type"]].get("cost") or [])}
    return out | {c[0] for r in B.R.values() if r["kind"] == "item" for c in B.T[r["type"]].get("cost") or [] if c[0] == "PL-RD"}


def near_edge(B):
    """Equipment on the roof that stands within 10 ft of the roof's edge: [(name, feet)]."""
    out = []
    for r in (q for q in B.R.values() if q["kind"] == "roof"):
        P_ = r["plan"]["poly"]
        for j, q in B.R.items():
            if q["kind"] == "item" and q["z"][0] > r["z"][1] - .6 and B.T[q["type"]].get("sys") not in ("Roof openings",) and q.get("plan", {}).get("poly"):
                pts = q["plan"]["poly"]
                if not G.inside([sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)], P_):
                    continue
                d = min(_off(p, a, b) for p in pts for a, b in zip(P_, P_[1:] + P_[:1]))
                if d < 10:
                    out.append((B.T[q["type"]]["name"].split(",")[0], d))
    return out


def _off(p, a, b):
    L = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1e-9
    t = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L))
    return math.dist(p, (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))


def _roofcut(pen, D, B, w, rf, run, up=0.0, down=20.0, start=None):
    """The wall's head and the roof's layers on it, in inches: x = 0 the outside face, y = 0 the top of the deck's support."""
    t, rt = B.T[w["type"]], B.T[rf["type"]]
    lay = list(reversed(rt.get("layers") or [{"name": rt["name"], "t": 6}]))
    H = sum(q["t"] for q in lay)
    x = 0.0
    for q in t["layers"]:
        solid = any(v in q["name"].lower() for v in ("brick", "block", "concrete", "stone", "panel"))
        if q["t"] >= .1:
            pen.box(x, -down, x + q["t"], (H + up) if up else 0, fill=D.PALE if solid else D.WHITE, w="medium" if solid else "thin")
        x += q["t"]
    th = x
    z = 0.0
    s = th if up else (start if start is not None else 0)
    for q in lay:
        ins = "insul" in q["name"].lower()
        pen.box(s, z, run, z + q["t"], fill=D.PALE if ins else D.WHITE, w="medium")
        if ins:
            for j in range(int((run - s) / 6)):
                pen.poly([(s + j * 6, z), (s + j * 6 + 3, z + q["t"]), (s + j * 6 + 6, z)], close=False)
        z += q["t"]
    return th, H, lay


def _open_edge(sh, B, cell, n, w, rf):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    pen = _Pen(sh, x0 + 12 * SMALL * k, y0 + (y1 - y0) * .5, x0 + 66 * SMALL * k)
    pen.p = SMALL * k
    th, H, lay = _roofcut(pen, D, B, w, rf, 48, start=7.0)
    pen.box(.2, 0, 7, H - .4, w="medium", fill=D.WHITE, cross=True)   # wood nailers, up to the insulation's top
    pen.poly([(9, H + .35), (-.6, H + .35), (-.6, H + 1.6), (-.9, H + 1.6), (-.9, -4.2), (-1.7, -5)], w="heavy", close=False, dash="dash")
    pen.poly([(48, H + .15), (1, H + .15)], w="heavy", close=False)
    pen.say((40, H + .1), lay[-1]["name"] + ", carried over the nailer")
    pen.say((30, H * .62), next((q["name"] for q in lay if "insul" in q["name"].lower()), lay[0]["name"]))
    pen.say((36, .6), lay[0]["name"] + " on its beams, by the engineer")
    pen.say((3.6, H * .4), "Wood nailer, as thick as the insulation: not in the model")
    pen.say((-.9, -3.8), "Edge metal with a drip and a cleat: not in the model")
    pen.say((th / 2, -12), B.T[w["type"]]["name"])
    pen.letter(y0 + 40 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Roof edge without a parapet" + ("" if parapet(B) else ", as the model stands"), sh.at(SMALL_LABEL))


def _parapet(sh, B, cell, n, w, rf):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    up = parapet(B)
    hh = up or 30.0
    p = SMALL if (hh + 34) * SMALL * k < y1 - y0 - 80 * k else SMALL / 2
    pen = _Pen(sh, x0 + 12 * SMALL * k, y0 + (y1 - y0) * .62, x0 + 66 * SMALL * k)
    pen.p = p * k
    th, H, lay = _roofcut(pen, D, B, w, rf, 48 if p == SMALL else 90, up=up or .01, down=14)
    top = H + hh
    if not up:                                                        # the wall the designer may add
        pen.poly([(0, H), (0, top), (th, top), (th, H)], w="medium", dash="dash", close=False)
    pen.poly([(th + 14, H + .2), (th + 4, H + .2), (th + .3, H + 4), (th + .3, H + max(8, hh - 3))], w="heavy", close=False)
    pen.poly([(th, H), (th + 4, H), (th, H + 4)], fill=D.WHITE)       # cant
    pen.poly([(-1.2, top - 3), (-1.0, top + 1.9), (th + 1.0, top + 1.2), (th + 1.2, top - 3)], w="heavy", close=False, dash="dash")
    pen.say((th / 2, top + 1.5), "Metal coping sloped to the roof, with a cleat" + ("" if "COPING" in held(B) else ": not in the model"))
    pen.say((th * .5, H + hh * .75), "Parapet, as the model's walls stand" if up else "Parapet: not in the model or the price")
    pen.say((th + .3, H + min(10, hh * .5)), "Roofing turned up the wall 8 in or more, end sealed under the coping")
    pen.say((th + 1.4, H + 1.2), "Cant strip where the roofing asks for one")
    pen.say((th + 24, H / 2), next((q["name"] for q in lay if "insul" in q["name"].lower()), lay[0]["name"]))
    pen.letter(y0 + 40 * k)
    D.dim(sh, _In(pen), (-4, H), (-4, top), 1e-6, f"{hh:g} in" + ("" if up else ", for example"))
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Roof edge with a parapet" + (", from the model" if up else ", if one is wanted"), sh.at(SMALL_LABEL if p == SMALL else '3/4" = 1\'-0"'))


def _drain(sh, B, cell, n, w, rf):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    pen = _Pen(sh, x0 + 34 * SMALL * k, y0 + (y1 - y0) * .5, x0 + 66 * SMALL * k)
    pen.p = SMALL * k
    lay = list(reversed(B.T[rf["type"]].get("layers") or [{"name": B.T[rf["type"]]["name"], "t": 6}]))
    H = sum(q["t"] for q in lay)
    deck = lay[0]["t"]
    for s_ in (-1, 1):
        pen.box(min(s_ * 4.5, s_ * 27), 0, max(s_ * 4.5, s_ * 27), deck, w="medium", fill=D.WHITE)
        pen.poly([(s_ * 6, deck), (s_ * 27, deck), (s_ * 27, H), (s_ * 18, H), (s_ * 6, deck + 1.2)], fill=D.PALE, w="medium")
        pen.poly([(s_ * 27, H + .3), (s_ * 18, H + .3), (s_ * 5.2, deck + 1.5)], w="heavy", close=False)
    pen.poly([(-5.5, deck + 1.3), (-4, deck - 1), (-2, deck - 3.5), (-2, -14), (2, -14), (2, deck - 3.5), (4, deck - 1), (5.5, deck + 1.3)], w="heavy", close=False)
    pen.poly([(-3.6, deck + 1.5), (-3.2, deck + 5), (0, deck + 6.2), (3.2, deck + 5), (3.6, deck + 1.5)], w="medium", dash="dash", close=False)
    for a in (-2.2, -1.1, 0, 1.1, 2.2):
        pen.poly([(a, deck + 1.5), (a, deck + 5.4)], close=False)
    pen.say((2.4, deck + 5.3), "Strainer dome")
    pen.say((5, deck + 1.4), "Roofing clamped in the drain's ring")
    pen.say((12, deck + 1.5), "Insulation tapered to the drain, 1/4 in a foot or more over the roof")
    pen.say((2, -9), "Drain pipe, insulated under the roof: not in the model")
    pen.say((16, .4), lay[0]["name"] + ", framed around the drain by the engineer")
    pen.letter(y0 + 40 * k)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Roof drain, where one is placed", sh.at(SMALL_LABEL))


def _curb(sh, B, cell, n, w, rf):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = cell
    pen = _Pen(sh, x0 + 32 * SMALL * k, y0 + (y1 - y0) * .5, x0 + 66 * SMALL * k)
    pen.p = SMALL * k
    lay = list(reversed(B.T[rf["type"]].get("layers") or [{"name": B.T[rf["type"]]["name"], "t": 6}]))
    H = sum(q["t"] for q in lay)
    deck = lay[0]["t"]
    top = H + 14
    pen.box(-26, 0, 0, deck, w="medium", fill=D.WHITE)
    pen.box(-26, deck, -3.6, H, w="medium", fill=D.PALE)
    pen.poly([(0, deck), (0, top), (-1.6, top), (-1.6, deck)], w="medium", dash="dash")
    pen.box(-3.6, deck, -1.6, top - 2, fill=D.PALE)
    pen.poly([(-26, H + .2), (-7.8, H + .2), (-3.8, H + 4), (-3.8, top - 1)], w="heavy", close=False)
    pen.poly([(-4.6, top - 3), (-4.6, top + .5), (.4, top + .5)], w="heavy", dash="dash", close=False)
    pen.poly([(-7, top + .8), (24, top + .8), (24, top + 10)], w="medium", dash="dash", close=False)
    pen.poly([(-7, top + .8), (-7, top + 10)], w="medium", dash="dash", close=False)
    pen.box(0, 0, 4, deck, w="medium", cross=True, fill=D.WHITE)
    pen.say((14, top + .8), "Rooftop unit on a sealing strip")
    pen.say((-1.0, top - 1.2), "Curb, 14 in above the roof in this example")
    pen.say((-3.8, H + 7.5), "Roofing turned up the curb 8 in or more")
    pen.say((-2.6, H + 1.5), "Rigid insulation against the curb")
    pen.say((3, .8), "Frame under the curb, by the engineer")
    pen.letter(y0 + 40 * k)
    D.dim(sh, _In(pen), (-22, H), (-22, top), 1e-6, "14 in, for example")
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, "Curb under a rooftop unit", sh.at(SMALL_LABEL))


EDGE_NOTES = ["The wall and the roof are drawn from the model's own layers. Dashed lines, and every part named as not in the model, are not counted or priced.",
              "Some outside walls near a lot line need a parapet 30 in high or more for fire (IBC 705.11). The designer decides which.",
              "Each roof area needs a second way for water to leave when the drain is blocked: an overflow drain or an opening in the parapet, sized by the plumbing engineer.",
              "The edge metal and the roofing are held down for the wind at this place, by tested parts of one maker.",
              "Keep the roofing maker's instructions where they ask for more than is drawn."]


def edge_sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    w, rf = drawdetail.flat_facts(B)
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    cw = (x1 - nw - x0) / 2
    ym = (y0 + y1) / 2
    A, C = (x0, y0, x0 + cw, ym), (x0 + cw, y0, x0 + 2 * cw - 10 * k, ym)
    (_parapet if parapet(B) else _open_edge)(sh, B, A, 1, w, rf)
    (_open_edge if parapet(B) else _parapet)(sh, B, C, 2, w, rf)
    _drain(sh, B, (x0, ym, x0 + cw, y1), 3, w, rf)
    _curb(sh, B, (x0 + cw, ym, x0 + 2 * cw - 10 * k, y1), 4, w, rf)
    nx, w_ = x1 - nw + 10 * k, nw - 10 * k
    roofs = [r for r in B.R.values() if r["kind"] == "roof"]
    per, area = sum(r["q"].get("perimeter") or 0 for r in roofs), sum(r["q"].get("area") or 0 for r in roofs)
    y, _ = D.table(sh, nx, y0, w_, "Roof edge, from the model", ["Item", "Amount"], [["Length of the roof's edge", f"{per:,.0f} LF"], ["Roof area", f"{area:,.0f} SF"], ["Parapet in the model", f"{parapet(B):g} in above the roof" if parapet(B) else "none"]], [2.2, 2], y1)
    th = B.T[w["type"]]["thick"]
    units = sum(1 for q in B.R.values() if q["kind"] == "item" and "rooftop unit" in B.T[q["type"]]["name"].lower() and not any(c[0] in ("HV-CURB", "ROOF-CURB") for c in B.T[q["type"]].get("cost") or []))
    add = [["Edge metal, no parapet", "RF-FASCIA or RF-GRAVSTOP", f"{per:,.0f} LF"], ["Wood nailer", "ROOF-NAILER", f"{per:,.0f} LF"], ["Coping" if parapet(B) else "Coping, with a parapet", "RF-COPING12" if th <= 12 else "RF-COPING24", f"{per:,.0f} LF"], ["Drain with overflow", "PL-RD, ROOF-DRAINFL", "by the engineer"], ["Curb under a rooftop unit", "HV-CURB or ROOF-CURB", f"{units} EA" if units else "one a unit"]]
    has = held(B)
    add = [r for r in add if not (r[0].startswith("Edge metal") and (parapet(B) or "RF-GRAVSTOP" in has) or r[0] == "Wood nailer" and "ROOF-NAILER" in has or r[0].startswith("Coping") and "COPING" in has or r[0].startswith("Drain") and "PL-RD" in has)]
    y, _ = D.table(sh, nx, y + 16 * k, w_, "Not in the estimate", ["Part", "BidLine line to add", "Amount"], add, [2, 2.2, 1.3], y1)
    close = near_edge(B)
    wall = "None is in the model." if not parapet(B) else f"The parapet in the model is {parapet(B):g} in high" + (", tall enough." if parapet(B) >= 42 else ".")
    rows = [f"{nm} stands {d:.0f} ft from the roof's edge. Within 10 ft it usually needs a guard 42 in high along the edge, or a parapet that tall (IBC 1015.6). {wall}" for nm, d in close[:3]] if close else ["No equipment in the model stands within 10 ft of the roof's edge, where a guard 42 in high would usually be needed (IBC 1015.6)."]
    sh.notes(nx, y + 16 * k, w_, "Roof notes", rows + EDGE_NOTES, bottom=y1)
