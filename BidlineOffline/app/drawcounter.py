"""Sales counters and reception desks: each one drawn larger, from above, from the customer's side, from the clerk's side and cut
through, at the model's own size. How the drawers and shelves are divided is the cabinet maker's; BidLine draws them evenly."""
import math

LOW = 36.0           # inches: a counter's low section for a customer in a wheelchair, and its least length (2010 ADA Standards, 904.4.1)


def _made(t):
    return any(c[0] == "CW-PLAM" for c in t.get("cost") or []) and t.get("sys") != "Casework"


def counters(B):
    """[{id, name, w, d, h, low: does its type name a low section, back: the counter behind it or None, room}], customers' counters only."""
    all_ = [(i, r) for i, r in B.R.items() if r["kind"] == "item" and _made(B.T[r["type"]])]
    size = lambda i, r: (B.E[i].get("w") or B.T[r["type"]]["w"], B.E[i].get("d") or B.T[r["type"]]["d"], r["z"][1] - r["z"][0])
    backs = [(i, r) for i, r in all_ if "back counter" in B.T[r["type"]]["name"].lower()]
    out = []
    for i, r in all_:
        if (i, r) in backs or r["type"].startswith("CL-"):             # a nurse station is not for customers
            continue
        c = B.E[i]["p"]
        near = min(((math.dist(c, B.E[j]["p"]), j) for j, q in backs if q["level"] == r["level"]), default=(99, None))
        w, d, h = size(i, r)
        room = next((B.E[s["room"]].get("name") for s in B.sol["spaces"] if s["room"] and s["level"] == r["level"] and _in(c, s["poly"])), "")
        nm = B.T[r["type"]]["name"]
        q = {"id": i, "name": nm.split(" with ")[0].split(",")[0], "w": w, "d": d, "h": h, "low": "low section" in nm, "room": room, "back": None}
        if near[0] < 9:
            j = near[1]
            bw, bd, bh = size(j, B.R[j])
            q["back"] = {"id": j, "w": bw, "d": bd, "h": bh, "gap": _gap(r["plan"]["poly"], B.R[j]["plan"]["poly"])}
        out.append(q)
    return out


def _in(p, poly):
    import bimgeom as G
    return G.inside(p, poly)


def _gap(a, b):
    """Clear distance between two boxes square to the building."""
    bx = lambda q: [f(p[j] for p in q) for f in (min, max) for j in (0, 1)]
    A, C = bx(a), bx(b)
    dx, dy = max(A[0] - C[2], C[0] - A[2], 0), max(A[1] - C[3], C[1] - A[3], 0)
    return math.hypot(dx, dy)


def front_clear(B, q):
    """Free floor in front of the customers' side, in feet: to the nearest wall or thing on the floor within the counter's length."""
    r = B.R[q["id"]]
    c = B.E[q["id"]]["p"]
    a = math.radians(B.E[q["id"]].get("rot") or 0)
    u, v = (math.cos(a), math.sin(a)), (-math.sin(a), math.cos(a))
    side = 1.0
    if q["back"]:                                                     # customers stand away from the back counter
        b = B.E[q["back"]["id"]]["p"]
        side = -1.0 if (b[0] - c[0]) * v[0] + (b[1] - c[1]) * v[1] > 0 else 1.0
    else:                                                             # a desk faces the entrance
        ds = [B.R[i]["plan"]["c"] for i in B.R if B.R[i]["kind"] == "door" and B.R[i]["level"] == r["level"] and B.T[B.E[B.E[i]["host"]]["type"]].get("ext") and B.T[B.R[i]["type"]].get("glass")]
        if ds:
            e = min(ds, key=lambda p: math.dist(p, c))
            side = 1.0 if (e[0] - c[0]) * v[0] + (e[1] - c[1]) * v[1] > 0 else -1.0
    best = 12.0
    for j, o in B.R.items():
        if j == q["id"] or q["back"] and j == q["back"]["id"] or o["level"] != r["level"] or o["kind"] not in ("wall", "item", "column") or not (o.get("plan") or {}).get("poly") or o["z"][0] - r["z"][0] > 2.5 or o["z"][1] - r["z"][0] < .3 or o["kind"] == "item" and B.T[o["type"]].get("sys") in ("Power", "Lighting", "Life safety"):
            continue
        L = [((p[0] - c[0]) * u[0] + (p[1] - c[1]) * u[1], ((p[0] - c[0]) * v[0] + (p[1] - c[1]) * v[1]) * side) for p in o["plan"]["poly"]]
        if max(p[0] for p in L) < -q["w"] / 2 + .05 or min(p[0] for p in L) > q["w"] / 2 - .05:
            continue
        t = min(p[1] for p in L) - q["d"] / 2
        if -.05 < t < best:
            best = t
    return best, side


def has(B):
    return bool(counters(B))


def checks(B, q):
    f, _ = front_clear(B, q)
    low = q["h"] * 12 <= LOW + .05
    out = [(True if low or q["low"] else False, "Counter 36 in high or lower for 36 in of its length", f"all of it, {q['h'] * 12:.0f} in" if low else "low section at one end" if q["low"] else f"none, {q['h'] * 12:.0f} in"),
           (f >= 4 - .02, "Clear floor in front, 48 in by 30 in", "12 ft or more" if f >= 11.99 else f"{f * 12:.0f} in deep")]
    if q["back"]:
        out.append((q["back"]["gap"] >= 3 - .02, "Clear way behind the counter, 36 in", f"{q['back']['gap'] * 12:.3g} in"))
    return out


NOTES = ["The counters are drawn at the model's size and place. The cabinet maker divides the drawers and shelves; BidLine draws them evenly.",
         "A low section for a customer in a wheelchair is 36 in long and no higher than 36 in, as deep as the rest of the counter, and kept free of displays (2010 ADA Standards, 904.4).",
         "Choose the register, card reader, scanner and screens before the counter is made. Their holes, shelves and wire ways follow them.",
         "Power and data for the counter come up through the floor or down the wall behind it, as the power plan shows. New trenches in the slab are not in the price.",
         "The cabinet maker sends shop drawings to the designer before the counter is made."]


class _V:
    def __init__(self, X, p):
        self.X, self.p = X, p

    def __call__(self, q):
        return self.X(q[0], q[1])


def _box(sh, X, a, b, c, d, w="thin", fill=None):
    sh.rect(*X(a, d), *X(c, b), w, fill=fill)


def _front(sh, D, X, w, h, low):
    """The customers' side: panels over a recessed base."""
    parts = [(0, w - 3, h), (w - 3, w, 3.0)] if low else [(0, w, h)]
    for a, b, z in parts:
        _box(sh, X, a, .33, b, z - .125, "medium", D.WHITE)
        _box(sh, X, a + (.12 if a == 0 else 0), 0, b - (.12 if b == w else 0), .33, "thin", D.PALE)
        _box(sh, X, a - (.06 if a == 0 else 0), z - .125, b + (.06 if b == w else 0), z, "medium", D.PALE)
        n = max(1, round((b - a) / 2))
        for j in range(1, n):
            sh.line(X(a + (b - a) * j / n, .33), X(a + (b - a) * j / n, z - .125), "thin")


def _back(sh, D, X, w, h, low, doors=False):
    """The clerk's side, or a back counter's front: drawers over open shelves, or over doors."""
    parts = [(0, 3, 3.0), (3, w, h)] if low else [(0, w, h)]             # seen from the other side
    for a, b, z in parts:
        _box(sh, X, a, 0, b, z - .125, "medium", D.WHITE)
        _box(sh, X, a, 0, b, .33, "thin", D.PALE)
        _box(sh, X, a - (.06 if a == 0 else 0), z - .125, b + (.06 if b == w else 0), z, "medium", D.PALE)
        if low and a == 0:                                            # open knee space under the low end
            sh.line(X(a + .1, .33), X(b - .1, z - .125), "thin", D.LIGHT)
            continue
        n = max(1, round((b - a) / 2))
        for j in range(n):
            x, e = a + (b - a) * j / n, a + (b - a) * (j + 1) / n
            if j:
                sh.line(X(x, .33), X(x, z - .125), "medium")
            _box(sh, X, x + .08, z - .62, e - .08, z - .18)
            sh.line(X((x + e) / 2 - .2, z - .4), X((x + e) / 2 + .2, z - .4), "medium")
            if doors:
                sh.line(X((x + e) / 2, .33), X((x + e) / 2, z - .68), "thin")
            else:
                sh.line(X(x + .05, .33 + (z - 1.0) * .5), X(e - .05, .33 + (z - 1.0) * .5), "thin")


def _cut(sh, D, X, d, h, top_name, k):
    """An end cut: x = 0 the customers' face."""
    f = 1 / 12
    _box(sh, X, .06, .33, .06 + .75 * f, h - .125, "medium", D.PALE)
    _box(sh, X, .2, 0, .2 + .75 * f, .33, "thin", D.PALE)
    _box(sh, X, -.06, h - .125, d + .06, h, "medium", D.PALE)
    _box(sh, X, .06, .33, d - .1, .33 + .75 * f, "medium", D.WHITE)
    _box(sh, X, .13, .33 + (h - 1.0) * .5, d - .25, .33 + (h - 1.0) * .5 + .75 * f, "medium", D.WHITE)
    _box(sh, X, .35, h - .62, d - .04, h - .18, "thin", D.WHITE)
    sh.line(X(-.25, 0), X(d + .3, 0), "heavy")


def _plan(sh, D, B, q, cell, k, n):
    """The counter and what stands around it, from above."""
    x0, y0, x1, y1 = cell
    r = B.R[q["id"]]
    l = next(v for v in B.floors if v["id"] == r["level"])
    pts = list(r["plan"]["poly"]) + (list(B.R[q["back"]["id"]]["plan"]["poly"]) if q["back"] else [])
    b = [f(p[j] for p in pts) for f in (min, max) for j in (0, 1)]
    s, lab = (.5, '1/2" = 1\'-0"') if k > .999 else (.25, '1/4" = 1\'-0"')
    p = 72 * s
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    ox, oy = (x0 + x1) / 2, (y0 + y1 - 40 * k) / 2
    X = lambda a, c: (ox + (a - cx) * p, oy - (c - cy) * p)
    W, H = (x1 - x0) / 2 / p - .8, (y1 - y0 - 60 * k) / 2 / p - .3
    keep = (cx - W, cy - H, cx + W, cy + H)

    def clip(poly):
        """The part of a shape inside the window."""
        out = [tuple(v) for v in poly]
        for ax, lim, sg in ((0, keep[0], 1), (0, keep[2], -1), (1, keep[1], 1), (1, keep[3], -1)):
            src, out = out, []
            for a, c in zip(src, src[1:] + src[:1]):
                ia, ic = (a[ax] - lim) * sg >= 0, (c[ax] - lim) * sg >= 0
                if ia:
                    out.append(a)
                if ia != ic:
                    t = (lim - a[ax]) / (c[ax] - a[ax])
                    out.append((a[0] + (c[0] - a[0]) * t, a[1] + (c[1] - a[1]) * t))
            if not out:
                return []
        return out
    mine = {q["id"], q["back"] and q["back"]["id"]}
    for i, o in B.R.items():
        if o["level"] != l["id"] or o["kind"] not in ("wall", "item", "column") or not (o.get("plan") or {}).get("poly") or o["z"][0] - r["z"][0] > 6 or o["kind"] == "item" and B.T[o["type"]].get("sys") in ("Electrical", "Lighting", "Power", "Life safety", "HVAC"):
            continue
        s = clip(o["plan"]["poly"])
        if len(s) > 2:
            sh.path([X(*v) for v in s], "heavy" if i in mine else "medium" if o["kind"] == "wall" else "thin", D.BLACK if i in mine or o["kind"] == "wall" else D.MID, fill=D.PALE if o["kind"] == "wall" else D.WHITE, close=True)
    c = B.E[q["id"]]["p"]
    t = X(*c)
    tall = abs(r["plan"]["poly"][0][1] - r["plan"]["poly"][2][1]) > abs(r["plan"]["poly"][0][0] - r["plan"]["poly"][2][0])
    sh.text(t[0], t[1], q["name"].upper(), sh.S["small"], True, anchor="m", rot=90 if tall else 0)
    if q["back"]:
        t = X(*B.E[q["back"]["id"]]["p"])
        sh.text(t[0], t[1], "BACK COUNTER", sh.S["small"], True, anchor="m", rot=90 if tall else 0)
    f, side = front_clear(B, q)
    a = math.radians(B.E[q["id"]].get("rot") or 0)
    u, v = (math.cos(a), math.sin(a)), (-math.sin(a) * side, math.cos(a) * side)
    e = lambda m, o: X(c[0] + u[0] * m + v[0] * o, c[1] + u[1] * m + v[1] * o)
    hd = q["d"] / 2
    if f >= 2.5:                                                      # the clear floor a customer in a wheelchair needs, alongside
        right = 1 if u[0] * -v[1] + u[1] * v[0] > 0 else -1           # the low end is at the customer's right, as in the next view
        m = 0 if not q["low"] or q["h"] * 12 <= LOW + .05 else (q["w"] / 2 - 1.5) * right
        m = max(-q["w"] / 2 + 2, min(q["w"] / 2 - 2, m))
        sh.path([e(m - 2, hd), e(m + 2, hd), e(m + 2, hd + 2.5), e(m - 2, hd + 2.5)], "medium", dash="dash", close=True)
        t = e(m, hd + 1.25)
        sh.text(t[0], t[1] - 5 * k, "48 x 30 in", sh.S["small"], anchor="m")
        sh.text(t[0], t[1] + 6 * k, "clear floor", sh.S["small"], anchor="m")
    t = e(0, hd + (3.4 if f > 4 else 2.9))
    if f > 3.4:
        sh.text(t[0], t[1], "CUSTOMERS", sh.S["small"], True, anchor="m", box=True, rot=90 if tall else 0)
    if q["back"] and q["back"]["gap"] > .5:
        g = q["back"]["gap"]
        D.dim(sh, _V(X, p), _inv(c, u, v, -q["w"] / 2 + 1, -hd), _inv(c, u, v, -q["w"] / 2 + 1, -hd - g), 1e-6)
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, f"{q['name']}, from above", lab)


def _inv(c, u, v, m, o):
    return (c[0] + u[0] * m + v[0] * o, c[1] + u[1] * m + v[1] * o)


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    nw = 330 * k
    Q = counters(B)
    n = 1
    shown = Q[:2]
    H = (y1 - y0) / len(shown)
    w = (x1 - x0 - nw) / 3
    if len(shown) == 1:
        rows = 2
    else:
        rows = 1
    for m, q in enumerate(shown):
        top = y0 + m * H
        hh = H / 2 if rows == 2 else H
        views = [("plan", None), ("front", f"{q['name']}, customers' side"), ("clerk", f"{q['name']}, clerk's side"), ("cut", f"{q['name']}, cut through")] + ([("back", "Back counter")] if q["back"] else [])
        cells = [(x0 + (j % 3) * w, top + (j // 3) * hh, x0 + (j % 3 + 1) * w, top + (j // 3 + 1) * hh) for j in range(len(views))] if rows == 2 else [(x0 + (j % 3) * w, top + (j // 3) * hh / 2, x0 + (j % 3 + 1) * w, top + (j // 3 + 1) * hh / 2) for j in range(len(views))]
        low = q["low"] and q["h"] * 12 > LOW + .05 and q["w"] >= 5
        for (kind, title), cell in zip(views, cells):
            a0, b0, a1, b1 = cell
            if kind == "plan":
                _plan(sh, D, B, q, cell, k, n)
                n += 1
                continue
            ww, hh_ = (q["d"], q["h"]) if kind == "cut" else (q["back"]["w"], q["back"]["h"]) if kind == "back" else (q["w"], q["h"])
            pp, lab = D.fit(ww, hh_, a1 - a0 - (300 if kind == "cut" else 130) * k, b1 - b0 - 130 * k, 1.5 if kind == "cut" else 1)
            pp *= 72
            ox, oy = a0 + (60 * k if kind == "cut" else max(60 * k, (a1 - a0 - ww * pp) / 2)), (b0 + b1 - 40 * k) / 2 + hh_ * pp / 2
            X = lambda a, c, ox=ox, oy=oy, pp=pp: (ox + a * pp, oy - c * pp)
            V = _V(X, pp)
            if kind != "cut":
                sh.line(X(-.8, 0), X(ww + .8, 0), "heavy")
            if kind == "front":
                _front(sh, D, X, ww, hh_, low)
                D.dim(sh, V, (0, 0), (ww, 0), -28 * k / pp)
                D.dim(sh, V, (0, 0), (0, hh_), 45 * k / pp, f"{hh_ * 12:.0f} in")
                if low:
                    D.dim(sh, V, (ww, 0), (ww, 3), -28 * k / pp, "36 in")
                    D.dim(sh, V, (ww - 3, 3.0), (ww, 3.0), 16 * k / pp, "36 in")
            elif kind in ("clerk", "back"):
                _back(sh, D, X, ww, hh_, low and kind == "clerk", doors=kind == "back")
                D.dim(sh, V, (0, 0), (ww, 0), -28 * k / pp)
                D.dim(sh, V, (ww, 0), (ww, hh_), -45 * k / pp, f"{hh_ * 12:.0f} in")
            else:
                _cut(sh, D, X, ww, hh_, "", k)
                D.dim(sh, V, (0, 0), (ww, 0), -26 * k / pp, f"{ww * 12:.0f} in")
                D.dim(sh, V, (0, 0), (0, hh_), 27 * k / pp, f"{hh_ * 12:.0f} in")
                lx = X(ww, 0)[0] + 40 * k
                yy = 0
                for at, t in sorted((((ww * .8, hh_ - .06), "Solid surface top, 1-1/2 in at its edge"), ((.09, hh_ * .7), "Front panel, plastic laminate"), ((ww * .75, hh_ - .4), "Drawer"), ((ww * .6, .36 + (hh_ - 1.0) * .5), "Shelf that can be moved"), ((ww * .7, .36), "Bottom, on a toe base 4 in high")), key=lambda e: -e[0][1]):
                    c = X(*at)
                    yy = max(c[1], yy + 13 * k)
                    sh.circle(c, 1.6 * k, "thin", fill=D.BLACK)
                    sh.line(c, (lx - 4 * k, yy), "thin")
                    sh.text(lx, yy, t, S["small"])
            sh.view_title(a0 + 4 * k, b1 - 14 * k, n, title, lab)
            n += 1
    nx, w_ = x1 - nw + 10 * k, nw - 10 * k
    rows = []
    for q in Q:
        rows.append([q["name"], q["room"] or "-", f"{q['w']:g} ft x {q['d'] * 12:.0f} in x {q['h'] * 12:.0f} in"])
        if q["back"]:
            b = q["back"]
            rows.append(["Back counter", q["room"] or "-", f"{b['w']:g} ft x {b['d'] * 12:.0f} in x {b['h'] * 12:.0f} in"])
    y, _ = D.table(sh, nx, y0, w_, "Counters in the model", ["Counter", "Room", "Long, deep, high"], rows, [2, 1.6, 2.2], y1)
    lf = sum(q["w"] + (q["back"]["w"] if q["back"] else 0) for q in Q)
    y, _ = D.table(sh, nx, y + 16 * k, w_, "In the estimate", ["Line", "Amount"], [["Plastic laminate casework (CW-PLAM)", f"{lf:g} LF"], ["Solid surface top (CW-CTOP)", f"{lf:g} LF"]], [4, 1.3], y1)
    ck = [[q["name"] if j == 0 else "", t, v, "OK" if ok else "Fix"] for q in Q for j, (ok, t, v) in enumerate(checks(B, q))]
    y, _ = D.table(sh, nx, y + 16 * k, w_, "Checks", ["Counter", "Item", "As drawn", ""], ck, [1.5, 2.8, 1.6, .6], y1, S["small"])
    sh.notes(nx, y + 16 * k, w_, "Counter notes", NOTES + (["The model holds the desk as one box. BidLine drew the low section at the customer's right; move it where the plan asks."] if any(q["low"] and q["h"] * 12 > LOW + .05 for q in Q) else []) + ([f"Only the first {len(shown)} counters are drawn; the rest are in the table."] if len(Q) > len(shown) else []), bottom=y1)
