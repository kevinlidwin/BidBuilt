"""The sheet of a clinic's exam rooms: the one a wheelchair turns in and a usual one, drawn larger with the clear floor around the
table; what each exam room measures; and the air each kind of room asks for beside what the ducts bring. Everything comes from the
objects of the model as it stands. drawsheets.pdf() calls sheet() for it."""
import math

import clinic
import drawkitchen

G = clinic.G
ROUGH = "All of this is laid out by rule for a first estimate. An architect who does clinics, the health department and the makers' cut sheets decide the real rooms."
WIDE = 5.0              # the circle a wheelchair turns in


def rooms_of(B):
    return clinic.exam_rooms(B.m, B.sol)


def has(B):
    return clinic.is_one(B.m) and bool(rooms_of(B))


def _shown(X):
    """The rooms to draw: the one with the widest side of the table, then a usual one, then a procedure room."""
    ok = [r for r in X if r["clear"] is not None]
    if not ok:
        return X[:1]
    big = max((r for r in ok if not r["name"].startswith("Proc")), key=lambda r: (r["wide"], r["sf"]), default=ok[0])
    out = [big] + [r for r in ok if r is not big and not r["name"].startswith("Proc")][:1] + [r for r in ok if r["name"].startswith("Proc") and r is not big][:1]
    return out


def _bb(P):
    return min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)


def turning(B, r):
    """Where a 5 ft circle fits on the floor of a room, close to the table; None where it does not."""
    P, b = r["poly"], _bb(r["poly"])
    solid = [_bb(B.R[i]["plan"]["poly"]) for i, q in B.R.items() if q["kind"] == "item" and q["type"] in ("CL-TABLE", "CL-CHAIR", "I-CASE") and G.inside(B.E[i]["p"], P)]
    t = r["box"]
    best = None
    R = WIDE / 2 - .01
    for i in range(int((b[2] - b[0] - 2 * R) / .1) + 1):
        for j in range(int((b[3] - b[1] - 2 * R) / .1) + 1):
            c = b[0] + R + i * .1, b[1] + R + j * .1
            if all(math.hypot(max(s[0] - c[0], 0, c[0] - s[2]), max(s[1] - c[1], 0, c[1] - s[3])) >= R - .02 for s in solid):
                d = math.dist(c, ((t[0] + t[2]) / 2, (t[1] + t[3]) / 2))
                if best is None or d < best[0]:
                    best = d, c
    return best and best[1]


def _room(sh, B, S, l, r, box, n, D):
    """One exam room at a larger scale with the clear floor beside its table."""
    k = sh.k
    x0, y0, x1, y1 = box
    b = _bb(r["poly"])
    bx = b[0] - .8, b[1] - .8, b[2] + .8, b[3] + .8
    s, label = D.fit(bx[2] - bx[0] + 4.4, bx[3] - bx[1] + 4.0, x1 - x0, y1 - y0 - 46 * k, .75)
    X = D.View(sh, s, (x0 + x1) / 2 - ((bx[0] + bx[2]) / 2 - .7) * s * 72, (y0 + y1 - 40 * k) / 2 + ((bx[1] + bx[3]) / 2 + .5) * s * 72)
    B2 = drawkitchen._part(B, l, bx)
    B2.R = {i: q for i, q in B2.R.items() if q["kind"] != "item" or G.inside(B.E[i]["p"], r["poly"])}
    D.shell(sh, X, B2, l, tags=False)
    t = r["box"]
    if t:
        ax, j = r["lies"], 1 - r["lies"]
        lo, hi = t[j] - b[j], b[j + 2] - t[j + 2]
        up = hi > lo                                                  # the wide side
        a = [0, 0, 0, 0]                                              # 30 x 48 in beside the table, where a person moves over from a chair
        mid = (t[ax] + t[ax + 2]) / 2
        a[ax], a[ax + 2] = mid - 2, mid + 2
        a[j], a[j + 2] = (t[j + 2], t[j + 2] + 2.5) if up else (t[j] - 2.5, t[j])
        sh.path([X(p) for p in ((a[0], a[1]), (a[2], a[1]), (a[2], a[3]), (a[0], a[3]))], "thin", D.MID, dash="dash", close=True)
        c = turning(B, r)
        if c:
            sh.path([X((c[0] + WIDE / 2 * math.cos(q * math.pi / 30), c[1] + WIDE / 2 * math.sin(q * math.pi / 30))) for q in range(60)], "thin", D.MID, dash="dash", close=True)
        # the three clear ways: both sides and the foot
        at = lambda u, v: (u, v) if ax == 0 else (v, u)
        near = b[j] if not any(_blocks(B, r, t, j, -1)) else max(_blocks(B, r, t, j, -1))
        far = b[j + 2] if not any(_blocks(B, r, t, j, 1)) else min(_blocks(B, r, t, j, 1))
        q = t[ax] + (t[ax + 2] - t[ax]) * .3
        D.dim(sh, X, at(q, near), at(q, t[j]), 1e-6)
        D.dim(sh, X, at(q, t[j + 2]), at(q, far), 1e-6)
        low = b[ax + 2] - t[ax + 2] > t[ax] - b[ax]
        m = (t[j] + t[j + 2]) / 2
        D.dim(sh, X, at(t[ax + 2] if low else b[ax], m), at(b[ax + 2] if low else t[ax], m), 1e-6)
    D.dim(sh, X, (b[0], b[3] + .5), (b[2], b[3] + .5), 1.2)
    D.dim(sh, X, (b[0] - .5, b[1]), (b[0] - .5, b[3]), 1.2)
    if t:
        c = X(((t[0] + t[2]) / 2, (t[1] + t[3]) / 2))
        sh.put([(c[0], c[1] + d * k) for d in (9, -9, 0)], "EXAM TABLE", S["small"], color=D.MID)
    c = X((b[0] + .3, b[1]))
    sh.view_title(x0 + 4 * k, y1 - 14 * k, n, r["name"] + (", with room for a wheelchair" if r["wide"] >= WIDE and n == 1 else ""), label)
    return X


def _blocks(B, r, t, j, way):
    """Edges of the cabinets between the table and a wall."""
    o, out = 1 - j, []
    for i, q in B.R.items():
        if q["type"] == "I-CASE" and G.inside(B.E[i]["p"], r["poly"]):
            s = _bb(q["plan"]["poly"])
            if min(t[o + 2], s[o + 2]) - max(t[o], s[o]) > .05 and (s[j] >= t[j + 2] - .01 if way > 0 else s[j + 2] <= t[j] + .01):
                out.append(s[j] if way > 0 else s[j + 2])
    return out


def air(B):
    """[[room, SF, air changes asked: outside, all, CFM for them, CFM drawn]] of the rooms with a figure."""
    out = []
    items = [(B.E[i], r["type"]) for i, r in B.R.items() if r["type"] in ("I-DIFF", "DG-FAN")]
    for s in B.sol["spaces"]:
        e = B.E.get(s["room"]) or {}
        nm = e.get("name") or ""
        q = next((v for f, v in clinic.AIR.items() if nm.startswith(f)), None)
        if not q or not s["room"]:
            continue
        h = B.R[s["room"]]["q"].get("height") or 9
        need = s["area"] * h * q[1] / 60
        fan = any(y == "DG-FAN" and G.inside(o["p"], s["poly"]) for o, y in items)
        got = sum(o.get("cfm") or 0 for o, y in items if y == "I-DIFF" and G.inside(o["p"], s["poly"]))
        out.append([nm, f"{s['area']:,.0f}", q[0] or "-", q[1], f"{need:,.0f}", "Its fan" if fan else f"{got:,.0f}"])
    return sorted(out, key=lambda r: (list(clinic.AIR).index(next(f for f in clinic.AIR if r[0].startswith(f))), len(r[0]), r[0]))


NOTES = [ROUGH,
         "The dashed circle is 5 ft across, for a wheelchair to turn. The dashed box is 30 x 48 in of clear floor beside the table. Keep both free of stools and carts.",
         "One accessible exam room can serve a small practice. Its table should lower to 17 to 19 in above the floor.",
         "The owner supplies the exam tables, lights, scales, monitors, dispensers and sharps boxes. They are not in the price. Put solid backing in the wall where one hangs.",
         "Each exam room has its own sink for washing hands, with a blade or sensor faucet. Clean supplies and soiled things stay in rooms of their own.",
         "Outlets and lights where patients are examined need two paths to ground: a metal raceway or cable listed for it, and a green insulated wire. The price holds ordinary wiring, so ask the electrician about it.",
         "Walls between exam rooms are insulated for privacy. Take them up to the roof deck, or lay insulation over the ceiling, where talk must not carry.",
         "A curtain at the table, a nurse call and medical gas are not drawn or priced.",
         "Air changes are common figures for outpatient rooms. The mechanical engineer calculates the real ones, with the outside air and the filters."]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    X = rooms_of(B)
    if not X:
        sh.notes(x0, y0, 400 * k, "Exam rooms", ["There is no exam room in this model."])
        return
    right = max(430 * k, (x1 - x0) * .33)
    X1 = x1 - right - 22 * k
    show = _shown(X)
    n = len(show)
    if n == 3:
        h = (y1 - y0) / 2
        boxes = [(x0, y0, (x0 + X1) / 2 - 8 * k, y0 + h - 8 * k), ((x0 + X1) / 2 + 8 * k, y0, X1, y0 + h - 8 * k), (x0, y0 + h + 8 * k, X1, y1)]
    else:
        h = (y1 - y0) / n
        boxes = [(x0, y0 + h * j + 6 * k * bool(j), X1, y0 + h * (j + 1) - 6 * k * (j < n - 1)) for j in range(n)]
    for j, (r, b) in enumerate(zip(show, boxes), 1):
        _room(sh, B, S, l, r, b, j, D)
    nx = x1 - right
    ft = lambda v: D.feet(v) if v is not None else "-"
    y, _ = D.table(sh, nx, y0, right, "Exam rooms", ["Room", "SF", "Sides of the table", "Foot", "Sink"], [[r["name"], f"{r['sf']:.0f}", " and ".join(ft(v) for v in r.get("sides") or []) or "-", ft(r.get("foot")), "Yes" if r["sink"] else "No"] for r in X], [2.1, .6, 2.6, 1.2, .7], y1)
    y = sh.para(nx, y + 7 * k, "2'-8\" at both sides and the foot is a common least. Clear distances are to the nearest wall or cabinet.", right, S["small"], color=D.MID) + 12 * k
    y, _ = D.table(sh, nx, y, right, "Air changes an hour", ["Room", "SF", "Outside", "All", "CFM asked", "CFM drawn"], air(B), [2.1, .6, .9, .6, 1.2, 1.2], y1)
    sh.notes(nx, y + 16 * k, right, "Exam room notes", NOTES, bottom=y1)
