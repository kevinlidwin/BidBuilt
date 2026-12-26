"""Enlarged details: a box on a plan, a section or an elevation, drawn again at a larger scale on the detail sheets, with what is
in it numbered and named beside it: the type of each object and what it is priced as.

model["details"] = [{"id", "no": its number, "title", "level" or "cut": where the box is, "box": [x0, y0, x1, y1] in feet (across
and up for a section), "scale": inches to a foot, or absent for the largest that suits the sheet}]."""
import math
import re

import bim
import bimcut
import bimgeom as G

SCALES = [(3, '3" = 1\'-0"'), (1.5, '1 1/2" = 1\'-0"'), (1, '1" = 1\'-0"'), (.75, '3/4" = 1\'-0"'), (.5, '1/2" = 1\'-0"'), (.375, '3/8" = 1\'-0"'), (.25, '1/4" = 1\'-0"'), (.1875, '3/16" = 1\'-0"'), (.125, '1/8" = 1\'-0"')]
MOST = 80
LIST = 168          # points for the names beside a detail, on a tabloid sheet
NAMED = 14


def clean(rows, levels, cuts, num):
    out, ids = [], set()
    for r in rows[:MOST] if isinstance(rows, list) else []:
        i = str(r.get("id") or "") if isinstance(r, dict) else ""
        if not re.match(r"^[\w.-]{1,40}$", i) or i in ids:
            continue
        b = r.get("box")
        if not isinstance(b, list) or len(b) != 4:
            raise bim.ModelError("A detail needs a box.")
        b = [round(num(x, "A detail's box", -1e6, 1e6), 3) for x in b]
        b = [min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])]
        if b[2] - b[0] < .25 or b[3] - b[1] < .25:
            raise bim.ModelError("A detail's box is at least 3 inches each way.")
        o = {"id": i, "no": str(r.get("no") or len(out) + 1)[:6], "box": b}
        if r.get("cut") in cuts:
            o["cut"] = r["cut"]
        elif r.get("level") in levels:
            o["level"] = r["level"]
        else:
            continue                    # its section or level is gone
        if r.get("title"):
            o["title"] = str(r["title"])[:60]
        if r.get("scale") in [s for s, _ in SCALES]:
            o["scale"] = r["scale"]
        ids.add(i)
        out.append(o)
    return out


def size(d, k, n=9):
    """(points a foot, scale label): the scale asked for, or less when the sheet cannot hold it. n: how many
    details there are, since one may fill the sheet and two may use its whole height."""
    w, h = d["box"][2] - d["box"][0], d["box"][3] - d["box"][1]
    mw, mh = ((1136 - LIST - 30) * k, 560 * k) if d.get("scale") or n == 1 else (370 * k, (560 if n == 2 else 262) * k)
    for s, label in SCALES:
        if s <= d.get("scale", 3) and w * s * 72 <= mw and h * s * 72 <= mh:
            return s * 72, label
    s = min(mw / w, mh / h)
    return s, "Not to scale"


def clip(poly, b):
    for f in (lambda q: q[0] - b[0], lambda q: b[2] - q[0], lambda q: q[1] - b[1], lambda q: b[3] - q[1]):
        poly = G.clip(poly, f) if len(poly) > 2 else []
    return [list(q) for q in poly]


def _strip(a, b, w):
    L = math.dist(a, b) or 1
    n = (-(b[1] - a[1]) / L * w / 2, (b[0] - a[0]) / L * w / 2)
    return [(a[0] + n[0], a[1] + n[1]), (b[0] + n[0], b[1] + n[1]), (b[0] - n[0], b[1] - n[1]), (a[0] - n[0], a[1] - n[1])]


def _spot(polys, b):
    """A point surely on what shows of an object in the box, and how much shows. An L keeps its point on itself."""
    best = (0, None)
    for p in polys:
        for t in G.triangles(p) if len(p) > 3 else [p]:
            c = clip([list(q) for q in t], b)
            a = abs(G.area(c)) if len(c) > 2 else 0
            if a > best[0]:
                best = (a, [sum(q[j] for q in c) / len(c) for j in (0, 1)])
    return best


def on_plan(R, b, z):
    """[(object id, how much shows, where to point)] for a plan of the level at z. R: [(id, solved object)]."""
    out = []
    gaps = [_strip(*([c[j] + s * u[j] * w / 2 for j in (0, 1)] for s in (-1, 1)), t + .5) for c, u, w, t in ((r["plan"]["c"], r["plan"]["u"], r["plan"]["w"], r["plan"]["t"]) for _, r in R if r["kind"] in ("door", "window"))]
    for i, r in R:
        pl, k = r["plan"], r["kind"]
        if k in ("floor", "room", "roof", "ceiling", "footing") or k == "wall" and r["z"][1] < z + 1:
            continue
        if k in ("door", "window"):
            u, c = pl["u"], pl["c"]
            polys = [_strip([c[j] - u[j] * pl["w"] / 2 for j in (0, 1)], [c[j] + u[j] * pl["w"] / 2 for j in (0, 1)], max(pl["t"], .3))]
        elif pl.get("poly"):
            polys = [pl["poly"]]
        elif pl.get("path"):
            polys = [_strip(p, q, max(pl.get("w") or .1, .1)) for p, q in zip(pl["path"], pl["path"][1:]) if math.dist(p, q) > .02]
        elif pl.get("a"):
            polys = [_strip(pl["a"], pl["b"], max(pl.get("w") or .1, .1))]
        else:
            continue
        a, p = _spot(polys, b)
        if p and k == "wall" and any(G.inside(p, g) for g in gaps):         # a place beside its openings
            x = sorted(((q, math.dist(q, p)) for q in ([b[0] + (b[2] - b[0]) * s / 24, b[1] + (b[3] - b[1]) * t / 24] for s in range(1, 24) for t in range(1, 24)) if G.inside(q, polys[0]) and not any(G.inside(q, g) for g in gaps)), key=lambda q: q[1])
            p = x[len(x) // 2][0] if x else p
        if p:
            out.append((i, a, p))
    return out


def on_cut(v, b):
    """The same for a section: what is cut, and what shows behind by the lines it has in the box."""
    got = {}
    for c in v["cut"]:
        a, p = _spot(c["rings"], b)
        if p and a > got.get(c["n"], (0, 0))[0]:
            got[c["n"]] = (a, p)
    long = {}
    for n, x0, y0, x1, y1 in v["lines"]:
        if n in got:
            continue
        x, y = (x0 + x1) / 2, (y0 + y1) / 2
        if b[0] < x < b[2] and b[1] < y < b[3] and not any(G.inside((x, y), r) for c in v["cut"] for r in c["rings"]):
            d = math.hypot(x1 - x0, y1 - y0)
            s = long.setdefault(n, [0, 0, None])
            s[0] += d
            if d > s[1]:
                s[1:] = [d, [x, y]]
    for n, (total, _, p) in long.items():
        if total > .15 * (b[2] - b[0]):
            got[n] = (total * .01, p)
    return [(v["els"][n][0], a, p) for n, (a, p) in got.items()]


def names(hits, m, refs=None):
    """One row for each type in the box, the largest first: {"n", "name", "lines": [what it is priced as], "p": where}."""
    import engine
    A, T, E = engine.assemblies(), bim.types_of(m), {e["id"]: e for e in m["els"]}
    rows = {}
    for key, a, p in hits:
        if isinstance(key, str):
            e = E.get(key)
            if not e or not e.get("type"):
                continue
            t, old = T[e["type"]], e.get("phase") == "old"
            name = t["name"] + (f", {e['size']}" if e.get("size") else "")
            says = ["Existing, stays"] if old else list(dict.fromkeys(A[c]["desc"] for c, _, _ in t["cost"] if c in A)) or ["No price line"]
            k = (name, old)
        else:
            e = ((refs or {}).get(key[0]) or {"els": []})["els"][key[1]]
            name, k = e["type"] or e["kind"], (e["type"], e["kind"])
            says = [", ".join(f"{x['name']}" + (f" {x['t']:.4g} in" if x.get("t") else "") for x in e["lay"][:6])] if e.get("lay") else [e["mat"]] if e.get("mat") else [e["kind"]]
        r = rows.setdefault(k, {"name": name, "lines": says, "area": 0, "p": p, "a": 0})
        r["area"] += a
        if a > r["a"]:
            r["a"], r["p"] = a, p
    out = sorted(rows.values(), key=lambda r: -r["area"])[:NAMED]
    out.sort(key=lambda r: (-r["p"][1], r["p"][0]))         # numbered from the top down
    return [{"n": n + 1, **r} for n, r in enumerate(out)]


def flags(rows, X, w, h, k):
    """Where the numbers stand on the drawing: near what they point at, clear of one another and inside the edges."""
    out = []
    at = [X(r["p"]) for r in rows]
    for i, r in enumerate(rows):
        best = None
        for d in (20, 32, 46):
            for n in range(12):
                x, y = at[i][0] + math.cos(n * math.pi / 6 - .8) * d * k, at[i][1] + math.sin(n * math.pi / 6 - .8) * d * k
                cost = d * .02 + sum(3 for q in out if math.dist(q, (x, y)) < 17 * k) + sum(1 for q in at if math.dist(q, (x, y)) < 12 * k) + 5 * (not (9 * k < x < w - 9 * k and 9 * k < y < h - 9 * k))
                if best is None or cost < best[0]:
                    best = (cost, x, y)
        out.append(best[1:])
    return list(zip(at, out))
