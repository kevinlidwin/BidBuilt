"""Plan sheets of the building modeler that show one thing at a time: the ceiling plan of a level, with its lights, outlets and
sprinkler heads, and the removal plan of a remodel (bimphase.py). bimsheets.py prints them between the other plans."""
import math

import bimgeom as G

RED = (.72, .16, .12)


def tiles(poly, holes, size):
    """The grid lines of a tiled ceiling, centered on it and cut to its outline: [((x, y), (x, y))]."""
    X, Y = [p[0] for p in poly], [p[1] for p in poly]
    lo, hi = (min(X), min(Y)), (max(X), max(Y))
    rings = [poly, *holes]
    out = []
    for a in (0, 1):                            # lines at a fixed x, then at a fixed y
        b, step = 1 - a, size[a]
        mid = (lo[a] + hi[a]) / 2
        n = int((hi[a] - lo[a]) / 2 / step) + 1
        for k in range(-n, n + 1):
            c = mid + k * step + 1e-5           # off the corners, so each side is met once
            if not lo[a] < c < hi[a]:
                continue
            at = sorted(p[b] + (q[b] - p[b]) * (c - p[a]) / (q[a] - p[a]) for r in rings for p, q in zip(r, [*r[1:], r[0]]) if (p[a] > c) != (q[a] > c))
            for s, t in zip(at[::2], at[1::2]):
                if t - s > .05:
                    out.append(((c, s), (c, t)) if a == 0 else ((s, c), (t, c)))
    return out


def middle(poly):
    """A point well inside an outline, for its label."""
    A = x = y = 0.0
    for p, q in zip(poly, [*poly[1:], poly[0]]):
        c = p[0] * q[1] - q[0] * p[1]
        A, x, y = A + c, x + (p[0] + q[0]) * c, y + (p[1] + q[1]) * c
    m = (x / 3 / A, y / 3 / A) if abs(A) > 1e-9 else poly[0]
    if G.inside(m, poly):
        return m
    t = max(G.triangles(poly), key=lambda t: abs(G.cross(*t)))
    return tuple(sum(p[i] for p in t) / 3 for i in (0, 1))


def spot(poly, holes, at, w, h, busy):
    """Where a label w x h fits: inside the outline and off everything in busy [(x0, y0, x1, y1)], as near to `at` as it goes."""
    X, Y = [p[0] for p in poly], [p[1] for p in poly]
    n = 14
    tries = [at] + [(min(X) + (max(X) - min(X)) * (i + .5) / n, min(Y) + (max(Y) - min(Y)) * (j + .5) / n) for i in range(n) for j in range(n)]

    def bad(c):
        box = [(c[0] + a * w / 2, c[1] + b * h / 2) for a in (-1, 0, 1) for b in (-1, 0, 1)]
        out = sum(not G.inside(q, poly) or any(G.inside(q, g) for g in holes) for q in box)
        over = sum(c[0] - w / 2 < b[2] and c[0] + w / 2 > b[0] and c[1] - h / 2 < b[3] and c[1] + h / 2 > b[1] for b in busy)
        return (out * 2 + over, math.dist(c, at))
    return min(tries, key=bad)


def _box(R):
    P = [p for _, r in R for p in r["plan"].get("poly") or r["plan"].get("path") or []]
    return min(p[0] for p in P) - 4, min(p[1] for p in P) - 4, max(p[0] for p in P) + 4, max(p[1] for p in P) + 4


def _open(sh, r, X, k, color, dash=None):
    """A door or window as the gap it makes, with its jambs."""
    c, u, w, t = (r["plan"][x] for x in ("c", "u", "w", "t"))
    n = (-u[1], u[0])
    q = [X((c[0] + u[0] * s * w / 2 + n[0] * y * t / 2, c[1] + u[1] * s * w / 2 + n[1] * y * t / 2)) for s, y in ((-1, -1), (1, -1), (1, 1), (-1, 1))]
    sh.draw_polyline(q + q[:1])
    sh.finish(color=color, fill=(1, 1, 1), width=.5 * k, dashes=dash)


def _walls(sh, R, X, k, fill):
    for kind in ("wall", "column"):
        for _, r in R:
            if r["kind"] == kind:
                q = [X(p) for p in r["plan"]["poly"]]
                sh.draw_polyline(q + q[:1])
                sh.finish(color=(.42, .48, .53), fill=fill, width=.4 * k)
    for _, r in R:
        if r["kind"] in ("door", "window"):
            _open(sh, r, X, k, (.42, .48, .53))


def _page(B, doc, size, title, no, project, box, key):
    W, _ = B.SIZES.get(size, B.SIZES["tabloid"])
    k = W / 1224
    guess = (44 * k, 44 * k, W - 44 * k, B.SIZES.get(size, B.SIZES["tabloid"])[1] - 116 * k)
    p, label, X = B._fit(box, guess)
    pg, area, k = B._sheet(doc, size, title, no, 0, project, label)
    pg.insert_text((area[0], area[3] + 3 * k), key, fontsize=8.5 * k, fontname="helv", color=B.SOFT)
    return pg, p, X, k, area


def ceiling_page(B, doc, size, no, project, m, T, lv, R, E):
    """The ceilings of one level seen from below but drawn as on the plan, with what hangs in them."""
    pg, p, X, k, area = _page(B, doc, size, f"{lv['name']} ceiling plan", no, project, _box([x for x in R if x[1]["kind"] in ("wall", "ceiling")]), "Heights are from the floor to the underside of the ceiling. Tile lines are centered in each room.")
    sh = pg.new_shape()
    low = sorted((x for x in R if x[1]["kind"] == "ceiling"), key=lambda x: -x[1]["z"][0])       # the lowest is drawn last
    for _, r in low:
        t, pl = T[r["type"]], r["plan"]
        for ring in (pl["poly"], *pl["holes"]):
            q = [X(a) for a in ring]
            sh.draw_polyline(q + q[:1])
        c = [.35 * int(t["color"][j:j + 2], 16) / 255 + .65 for j in (1, 3, 5)]
        sh.finish(color=B.SOFT, fill=c, width=.6 * k, even_odd=True)
        for a, b in pl.get("ridges") or ():      # where a sloped ceiling turns
            sh.draw_line(X(a), X(b))
        if pl.get("ridges"):
            sh.finish(color=B.SOFT, width=.6 * k)
        if t.get("tile") and min(t["tile"]) * p > 3 * k:
            for a, b in tiles(pl["poly"], pl["holes"], t["tile"]):
                sh.draw_line(X(a), X(b))
            sh.finish(color=(.8, .83, .85), width=.35 * k)
    _walls(sh, R, X, k, (.24, .29, .33))
    busy = []
    for i, r in R:
        if r["kind"] != "item" or r["z"][0] < lv["elev"] + 6.5:
            continue
        P = r["plan"]["poly"]
        busy.append((min(a[0] for a in P) - .3, min(a[1] for a in P) - .3, max(a[0] for a in P) + .3, max(a[1] for a in P) + .3))
        t, q = T[r["type"]], [X(a) for a in r["plan"]["poly"]]
        if t.get("head"):
            c = [sum(a[j] for a in q) / len(q) for j in (0, 1)]
            sh.draw_circle(c, 2.4 * k)
            sh.finish(color=(.75, .12, .1), fill=(1, 1, 1), width=.8 * k)
            sh.draw_circle(c, .7 * k)
            sh.finish(color=(.75, .12, .1), fill=(.75, .12, .1), width=.2 * k)
            continue
        sh.draw_polyline(q + q[:1])
        sh.finish(color=B.INK, fill=(1, 1, 1), width=.6 * k)
        if t.get("feed") or "grille" in t["name"].lower():           # an air outlet: crossed corners
            sh.draw_line(q[0], q[2])
            sh.draw_line(q[1], q[3])
            sh.finish(color=B.INK, width=.4 * k)
    sh.commit()
    for i, r in low:
        t, at = T[r["type"]], E[i].get("p") if E[i].get("p") and G.inside(E[i]["p"], r["plan"]["poly"]) else middle(r["plan"]["poly"])
        room = next((e.get("name") for e in m["els"] if e["kind"] == "room" and e["level"] == lv["id"] and G.inside(e["p"], r["plan"]["poly"])), "") or ""
        X0, X1 = min(a[0] for a in r["plan"]["poly"]) * p, max(a[0] for a in r["plan"]["poly"]) * p
        rows = [x for x in (room, t["name"].replace(" ceiling", ""), B.feet(r["plan"]["h"]) + (f" to {B.feet(r['plan']['peak'])}, sloped" if r["plan"].get("peak") else "")) if x]
        fs = max(4.2 * k, min(7 * k, (X1 - X0) / max(map(len, rows)) / .52))
        w, h = max(len(a) for a in rows) * fs * .5, len(rows) * fs * 1.25
        c = spot(r["plan"]["poly"], r["plan"]["holes"], at, (w + 4) / p, h / p, busy)
        busy.append((c[0] - w / 2 / p, c[1] - h / 2 / p, c[0] + w / 2 / p, c[1] + h / 2 / p))
        x, y = X(c)
        y -= h / 2 - fs * .65
        pg.draw_rect((x - w / 2 - 2, y - fs * .7, x + w / 2 + 2, y + (len(rows) - .5) * fs * 1.25), color=None, fill=(1, 1, 1), fill_opacity=.85)
        for n, a in enumerate(rows):
            B._text_mid(pg, (x, y + n * fs * 1.25), a[:60], fs, B.INK if n != 1 else B.SOFT, "hebo" if n != 1 else "helv")
    B._bar(pg, area, p, k)


def removal_page(B, doc, size, no, project, m, T, lv, R, E, marks):
    """What comes out of one level: dashed and red over what stays, with a list of it."""
    out = [(i, r) for i, r in R if r.get("ph") == "demo"]
    stay = [(i, r) for i, r in R if r.get("ph") == "old"]
    strip = [(i, r) for i, r in R if r["kind"] == "room" and E[i].get("strip") and r["plan"].get("poly")]
    pg, p, X, k, area = _page(B, doc, size, f"{lv['name']} removal plan", no, project, _box([x for x in R if x[1]["plan"].get("poly") or x[1]["plan"].get("path")]), "Red and dashed comes out. Gray stays. New work is on the other plans.")
    sh = pg.new_shape()
    for i, r in strip:
        q = [X(a) for a in r["plan"]["poly"]]
        sh.draw_polyline(q + q[:1])
        sh.finish(color=None, fill=(.98, .92, .9), width=0)
    _walls(sh, stay, X, k, (.82, .85, .87))
    dash = f"[{4 * k} {2.5 * k}] 0"
    for kinds in (("floor", "ceiling", "roof"), ("wall", "column", "stair", "item", "shape", "footing"), ("door", "window"), ("beam", "railing", "duct", "pipe")):
        for i, r in out:
            pl = r["plan"]
            if r["kind"] not in kinds:
                continue
            if "c" in pl:
                _open(sh, r, X, k, RED, dash)
            elif pl.get("poly"):
                q = [X(a) for a in pl["poly"]]
                sh.draw_polyline(q + q[:1])
                sh.finish(color=RED, fill=(.97, .86, .84) if r["kind"] in ("wall", "column") else None, width=.8 * k, dashes=dash)
            else:
                q = [X(a) for a in pl.get("path") or [pl["a"], pl["b"]]]
                sh.draw_polyline(q)
                sh.finish(color=RED, width=1.2 * k, dashes=dash, closePath=False)
    skin = [(i, r) for i, r in stay if E[i].get("skin") and r["plan"].get("poly")]
    for i, r in skin:                       # it stays, and only its covering comes off
        q = [X(a) for a in r["plan"]["poly"]]
        sh.draw_polyline(q + q[:1])
        sh.finish(color=RED, width=.8 * k, dashes=dash)
    sh.commit()
    for i, r in strip:
        what = ", ".join({"floor": "floor finish", "ceiling": "ceiling", "walls": "wall board"}[x] for x in E[i]["strip"])
        x, y = X(E[i]["p"])
        B._text_mid(pg, (x, y - 5 * k), (E[i].get("name") or "Room")[:28], 7.5 * k, font="hebo")
        B._text_mid(pg, (x, y + 5 * k), f"Take out {what}", 6.5 * k, RED)
    sums = {}
    for i, r in out:
        key = (T[r["type"]]["name"], "SF" if r["kind"] in ("wall", "floor", "ceiling", "roof") else "ft" if r["q"].get("length") else "")
        n = sums.setdefault(key, [0, 0.0])
        n[0] += 1
        n[1] += r["q"].get("area" if key[1] == "SF" else "length", 0) if key[1] else 0
    rows = [f"{n} x {name}" + (f", {q:,.0f} {u}" if u else "") for (name, u), (n, q) in sorted(sums.items())]
    for kind, what, one in (("roof", "roofing", "roof"), ("wall", "siding", "wall")):
        got = [r["q"].get("area", 0) for i, r in skin if r["kind"] == kind]
        if got:
            rows.append(f"Old {what} off {len(got)} {one}{'s' if len(got) > 1 else ''} that stay{'' if len(got) > 1 else 's'}, {sum(got):,.0f} SF")
    if rows:
        w = min(330 * k, max(len(a) for a in rows) * 3.6 * k + 12 * k)
        h = (min(len(rows), 14) + 1.6) * 10 * k
        x, y = area[2] - w, area[3] - h
        pg.draw_rect((x, y, x + w, y + h), color=B.LINE, fill=(1, 1, 1), width=.6 * k)
        pg.insert_text((x + 6 * k, y + 11 * k), "To be removed", fontsize=8 * k, fontname="hebo", color=RED)
        for n, a in enumerate(rows[:13] + ([f"and {len(rows) - 13} more"] if len(rows) > 13 else [])):
            pg.insert_text((x + 6 * k, y + (22 + n * 10) * k), a[:88], fontsize=7 * k, fontname="helv", color=B.INK)
    B._bar(pg, area, p, k)
