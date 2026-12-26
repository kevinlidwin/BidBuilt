"""Kitchen and bath walls seen from inside the room, for a house: the cabinets, appliances and fixtures that stand against a wall,
with the windows and doors in it. Everything drawn is an object of the model, at its place and height; nothing is added."""
import math
import re

import bimgeom as G

P = 27.0          # points for a foot: 3/8" = 1'-0"
LABEL = '3/8" = 1\'-0"'
SIDES = (("south", 1, 0), ("north", 1, 1), ("west", 0, 0), ("east", 0, 1))      # name, the axis the wall is square to, low or high side


def _box(r):
    q = r.get("plan", {}).get("poly")
    return [f(p[j] for p in q) for f in (min, max) for j in (0, 1)] if q else None


def _within(p, poly):
    """In the room or on its edge, as thin things on the wall are."""
    return any(G.inside((p[0] + x, p[1] + y), poly) for x, y in ((0, 0), (.1, 0), (-.1, 0), (0, .1), (0, -.1)))


def walls(B, l):
    """The walls worth drawing on a floor: [(room name, side name, items [(u0, u1, z0, z1, type)], openings, length, height)]."""
    out = []
    for i, r in B.rooms(l):
        nm = B.E[i].get("name") or ""
        kit, bath = "itchen" in nm, "ath" in nm.lower()
        rb = _box(r)
        if not rb:
            continue
        mine, hollow = [], len(r["plan"]["poly"]) <= 4                # a room with more corners does not fill its box
        for j, q in B.R.items():
            if q["kind"] == "item" and q["level"] == l["id"] and B.T[q["type"]].get("sys") in ("Casework", "Plumbing", "Equipment", "Appliance", None) or q["kind"] == "item" and q["level"] == l["id"] and B.T[q["type"]].get("back"):
                b = _box(q)
                if b and (hollow or _within(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), r["plan"]["poly"])) and rb[0] - .1 < (b[0] + b[2]) / 2 < rb[2] + .1 and rb[1] - .1 < (b[1] + b[3]) / 2 < rb[3] + .1 and q["z"][1] - q["z"][0] > .3 and q["z"][1] - l["elev"] > .9:
                    mine.append((b, q))
        case_room = any(B.T[q["type"]].get("sys") == "Casework" for _, q in mine)
        if not (kit or bath or case_room):
            continue
        views = []
        for side, ax, hi in SIDES:
            at = rb[ax + 2 * hi]
            o = 1 - ax                                                # the axis along the wall
            flip = (side in ("south", "east"))                        # so that left on the sheet is left for someone facing the wall
            L = rb[o + 2] - rb[o]
            U = lambda v: (rb[o + 2] - v) if flip else (v - rb[o])
            its = []
            for b, q in mine:
                if abs(b[ax + 2 * hi] - at) < .45 and b[ax + 2] - b[ax] <= (b[o + 2] - b[o]) * 1.6:
                    u = sorted((U(b[o]), U(b[o + 2])))
                    its.append((max(0, u[0]), min(L, u[1]), q["z"][0] - l["elev"], q["z"][1] - l["elev"], B.T[q["type"]]))
            ops = []
            for j, q in B.R.items():
                if q["kind"] in ("door", "window") and q["level"] == l["id"] and q.get("plan", {}).get("c"):
                    c, w = q["plan"]["c"], q["plan"]["w"]
                    if abs(c[ax] - at) < .75 and rb[o] < c[o] < rb[o + 2]:
                        e = B.E[j]
                        sill = 0 if q["kind"] == "door" else (e["sill"] if e.get("sill") is not None else B.T[q["type"]].get("sill") or 0)
                        u = sorted((U(c[o] - w / 2), U(c[o] + w / 2)))
                        ops.append((u[0], u[1], sill, sill + q["q"]["height"], q["kind"], str(B.marks.get(j, ""))))
            case = sum(1 for it in its if it[4].get("sys") == "Casework")
            if its and (case if kit or not bath else True):
                views.append((len(its), (nm, side, sorted(its, key=lambda t: (t[4].get("sys") != "Casework", t[0])), ops, L, r["q"].get("height") or 8.0)))
        if kit or not bath:
            out += [v for _, v in views]
        elif views:
            out.append(max(views, key=lambda v: v[0])[1])
    return out


def all_walls(B):
    out, n = [], {}
    for v in (v for l in B.main for v in walls(B, l)):
        k = re.sub(r"\s*\d+$", "", v[0]) if v[0].startswith("Exam room") else None      # two exam rooms show what all of them have
        n[k] = n.get(k, 0) + 1
        if not k or n[k] <= 2:
            out.append(v)
    return out[:6]


def has(B):
    return bool(all_walls(B))


def _item(sh, X, u0, u1, z0, z1, t, D):
    nm = t["name"].lower()
    a, b = X(u0, z1), X(u1, z0)
    W = b[0] - a[0]
    R = lambda x0, y0, x1, y1, w="thin", fill=None: sh.rect(*X(x0, y1), *X(x1, y0), w, fill=fill)
    if t.get("sys") == "Casework" and z0 > 3:                         # wall cabinets: doors only
        R(u0, z0, u1, z1, "medium", D.WHITE)
        n = max(1, round((u1 - u0) / 1.4))
        for j in range(1, n):
            sh.line(X(u0 + (u1 - u0) * j / n, z0), X(u0 + (u1 - u0) * j / n, z1), "thin")
        return
    if t.get("sys") == "Casework":
        R(u0, z0 + .33, u1, z1 - .125, "medium", D.WHITE)
        R(u0 + .2, z0, u1, z0 + .33)                                  # toe space
        R(u0 - .06, z1 - .125, u1 + .06, z1, "medium", D.PALE)        # the top
        n = max(1, round((u1 - u0) / 1.6))
        for j in range(n):
            x = u0 + (u1 - u0) * j / n
            if j:
                sh.line(X(x, z0 + .33), X(x, z1 - .125), "thin")
            sh.line(X(x + .12, z1 - .7), X(x + (u1 - u0) / n - .12, z1 - .7), "thin")        # a drawer over a door
        return
    if "refrigerator" in nm:
        R(u0, z0, u1, z1, "medium", D.WHITE)
        sh.line(X(u0, z0 + (z1 - z0) * .36), X(u1, z0 + (z1 - z0) * .36), "thin")
        sh.line(X(u0 + .25, z0 + (z1 - z0) * .45), X(u0 + .25, z0 + (z1 - z0) * .8), "medium")
    elif "range" in nm:
        R(u0, z0, u1, z1, "medium", D.WHITE)
        R(u0 + .2, z0 + .5, u1 - .2, z1 - .75)
        sh.line(X(u0 + .25, z1 - .55), X(u1 - .25, z1 - .55), "medium")
        R(u0, z1, u1, z1 + .35)                                       # the back with its knobs
    elif "dishwasher" in nm or "washer" in nm or "dryer" in nm:
        R(u0, z0, u1, z1, "medium", D.WHITE)
        sh.line(X(u0, z1 - .45), X(u1, z1 - .45), "thin")
        if "dish" not in nm:
            sh.circle(X((u0 + u1) / 2, z0 + (z1 - z0) * .45), min(W, abs(b[1] - a[1])) * .28, "thin")
    elif "sink" in nm or "lavatory" in nm:
        c = (u0 + u1) / 2
        if "lavatory" in nm:
            R(u0, z0, u1, z1, "medium", D.WHITE)
            sh.path([X(c - .12, z0), X(c - .12, z0 - .7), X(c + .2, z0 - .7), X(c + .2, z0 - 1.1)], "thin")       # the trap
        else:
            sh.path([X(u0 + .15, z1), X(u0 + .15, z0), X(u1 - .15, z0), X(u1 - .15, z1)], "thin", dash="dash")
        sh.path([X(c, z1), X(c, z1 + .7), X(c + .35, z1 + .7), X(c + .35, z1 + .55)], "medium")                      # the faucet
    elif "water closet" in nm:
        c = (u0 + u1) / 2
        R(c - .75, z0 + 1.25, c + .75, z1, "medium", D.WHITE)         # tank
        sh.path([X(c - .6, z0 + 1.25), X(c - .45, z0), X(c + .45, z0), X(c + .6, z0 + 1.25)], "medium", fill=D.WHITE, close=True)
    elif "tub" in nm or "shower" in nm:
        R(u0, z0, u1, z0 + (1.5 if "tub" in nm else .33), "medium", D.WHITE)
        for j in range(1, 6):                                         # the tile above, to 6 ft
            sh.line(X(u0, z0 + j), X(u1, z0 + j), "thin", D.LIGHT)
        sh.rect(*X(u0, z0 + 6), *X(u1, z0), "thin")
        sh.path([X(u0 + .5, z0 + 6.4), X(u0 + .5, z0 + 6.6), X(u0 + 1.0, z0 + 6.6), X(u0 + 1.0, z0 + 6.4)], "medium") if "shower" in nm or True else None
    else:
        R(u0, z0, u1, z1, "medium", D.WHITE)


def view(sh, cell, n, v, D):
    nm, side, its, ops, L, H = v
    k = sh.k
    x0, y0, x1, y1 = cell
    p, label = (36.0 * k, '1/2" = 1\'-0"') if L * 36 * k < x1 - x0 - 150 * k and H * 36 * k < y1 - y0 - 170 * k else (P * k, LABEL)
    ox = x0 + max(46 * k, (x1 - x0 - L * p) / 2)
    oy = y0 + (y1 - y0) * .5 + H * p / 2
    X = lambda u, z: (ox + u * p, oy - z * p)
    sh.rect(*X(0, H), *X(L, 0), "medium")
    sh.line(X(-.6, 0), X(L + .6, 0), "heavy")
    for u0, u1, z0, z1, kind, mk in ops:                              # the openings in this wall
        sh.rect(*X(u0, z1), *X(u1, z0), "medium")
        if kind == "window":
            sh.rect(*X(u0 + .12, z1 - .12), *X(u1 - .12, z0 + .12), "thin")
            sh.line(X(u0 + .12, (z0 + z1) / 2), X(u1 - .12, (z0 + z1) / 2), "thin")
        if mk:
            c = X((u0 + u1) / 2, z1 + .45)
            sh.text(c[0], c[1], ("WINDOW " if kind == "window" else "DOOR ") + mk, sh.S["small"], anchor="m")
    for u0, u1, z0, z1, t in its:
        _item(sh, X, u0, u1, z0, z1, t, D)
    seen, yb = [], 0
    for u0, u1, z0, z1, t in its:                                     # names under the floor line, stepped down where they would touch
        c = (u0 + u1) / 2
        txt = t["name"].split(",")[0]
        wd = len(txt) * sh.S["small"] * .56 * k
        row = next(r_ for r_ in range(6) if all(r_ != q or abs(X(c, 0)[0] - xx) > (wd + ww) / 2 + 6 * k for xx, ww, q in seen))
        seen.append((X(c, 0)[0], wd, row))
        ty = X(c, 0)[1] + (14 + 12 * row) * k
        sh.line(X(c, 0), (X(c, 0)[0], ty - 6 * k), "thin", D.LIGHT)
        sh.text(X(c, 0)[0], ty, txt, sh.S["small"], anchor="m", box=True)
        yb = max(yb, row)
    top = next((z1 for _, _, z0, z1, t in its if t.get("sys") == "Casework" and z0 < 1), None)
    if top:
        u = next(u0 for u0, _, z0, _, t in its if t.get("sys") == "Casework" and z0 < 1)
        D.dim(sh, _V(X, p), (max(u, .0) - 0, 0), (max(u, 0), top), 1e-6 if u > 1.2 else -1.1)
    D.dim(sh, _V(X, p), (L, 0), (L, H), -1.1)
    D.dim(sh, _V(X, p), (0, 0), (L, 0), -(1.4 + .45 * yb))
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, f"{nm}, {side} wall", sh.at(label))


class _V:
    """What D.dim needs of a view: feet to the sheet, and points per foot."""

    def __init__(self, X, p):
        self.X, self.p = X, p

    def __call__(self, q):
        return self.X(q[0], q[1])


NOTES = ["These views show what the model holds against each wall, at its place and height. Mirrors, shelves and bath accessories are not in the model or the price: add them with the owner.",
         "Cabinet doors and drawers are drawn evenly to show a run of cabinets. The cabinet maker lays out the real boxes from the appliances chosen.",
         "Check each appliance's cut sheet for its width, its clear space and its outlet or water connection before cabinets are ordered.",
         "Tile at tubs and showers to 6 ft or more above the floor, on a board made for wet walls.",
         "Put solid backing in the wall for cabinets, grab bars that may come later, and towel bars."]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 250 * k
    V = all_walls(B)
    cols = 2 if len(V) <= 4 else 3
    rows = max(1, math.ceil(len(V) / cols))
    cw, ch = (x1 - x0 - nw) / cols, (y1 - y0) / rows
    for n, v in enumerate(V):
        c, r = n % cols, n // cols
        view(sh, (x0 + c * cw, y0 + r * ch, x0 + (c + 1) * cw, y0 + (r + 1) * ch), n + 1, v, D)
    sh.notes(x1 - nw + 10 * k, y0 + 6 * k, nw - 16 * k, "Notes", NOTES)
