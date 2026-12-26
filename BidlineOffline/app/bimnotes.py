"""Notes and dimensions placed by hand on a plan of the building model. They live in model["marks_on"]:
  {"id", "kind": "dim", "level", "pts": [point, ...], "u": [x, y], "off": feet, "total": bool, "along": "pts" or absent}
  {"id", "kind": "note", "level", "p": [x, y], "text", "size": "small" | "large" or absent, "tip": point or absent}
A point is {"p": [x, y]} and, once it sits on something, what it is tied to: {"el": object id, ...where on that object}. Tied
points move with their object. "u" is the way a dimension measures; its line stands "off" feet to the left of its first point.
On a section or elevation a mark has "cut", the id of its line, in place of "level". Its points are [x, y, z] in the building, and a
dimension has "way" ("x" across, "z" up, "p" point to point) in place of "u". Its points are tied by {"el", "k": [side, feet, ...]
for x, y and z: the side of the object's box, 0 or 1, and how far from it} and by {"lev": level id} for the height."""
import math
import re

import bim
import bimarc

_ID = re.compile(r"^[\w.:-]{1,60}$")
NEAR = .03       # ft: how close a clicked point must be to a face, an end or a center to be tied to it
WRAP = 44        # letters on one line of a note
SIZES = ("small", "large")


def _point(q):
    out = {"p": bim._pt(q.get("p"), "A dimension or note")}
    if _ID.match(str(q.get("el") or "")) and q.get("at") in ("a", "b", "c", "g"):
        out |= {"el": str(q["el"]), "at": q["at"], "s": bim._f(q.get("s") or 0, "A tied point", -1e5, 1e5), "y": bim._f(q.get("y") or 0, "A tied point", -1e5, 1e5)}
        if q.get("n") in (1, -1):
            out["n"] = q["n"]
    return out


def _spot(q):
    """A point on a section or elevation, in the building."""
    p = q.get("p")
    if not isinstance(p, (list, tuple)) or len(p) != 3:
        raise bim.ModelError("A note or dimension on a section needs a place.")
    out = {"p": [bim._f(x, "A dimension or note", -1e6, 1e6) for x in p]}
    k = q.get("k")
    if _ID.match(str(q.get("el") or "")):
        if isinstance(k, list) and len(k) == 6 and all(k[i] in (0, 1) for i in (0, 2, 4)):
            out |= {"el": str(q["el"]), "k": [bim._f(x, "A tied point", -1e5, 1e5) for x in k]}
        elif str(q["el"]).startswith("grid:") or not k:
            out["el"] = str(q["el"])
    if _ID.match(str(q.get("lev") or "")):
        out["lev"] = str(q["lev"])
    return out


def clean(rows, levels, cuts=()):
    """The marks with every field checked. A mark whose level is gone goes with it."""
    out, ids = [], set()
    for r in rows[:5000] if isinstance(rows, list) else []:
        if not isinstance(r, dict) or (r.get("level") not in levels if not r.get("cut") else r["cut"] not in cuts):
            continue
        i = str(r.get("id") or "")
        if not _ID.match(i) or i in ids:
            raise bim.ModelError("A note or dimension repeats an id.")
        o = {"id": i, "kind": r.get("kind"), **({"cut": r["cut"]} if r.get("cut") else {"level": r["level"]})}
        if r.get("kind") == "dim" and r.get("cut"):
            o |= {"pts": [_spot(q) for q in (r.get("pts") or [])[:100] if isinstance(q, dict)], "way": r["way"] if r.get("way") in ("x", "z", "p") else "x", "off": bim._f(r.get("off") or 0, "A dimension's place", -1e5, 1e5)}
            if len(o["pts"]) < 2:
                raise bim.ModelError("A dimension needs two points and a direction.")
            if r.get("total"):
                o["total"] = True
        elif r.get("kind") == "dim":
            pts = [_point(q) for q in (r.get("pts") or [])[:100] if isinstance(q, dict)]
            u = bim._pt(r.get("u"), "A dimension's direction")
            L = math.hypot(*u)
            if len(pts) < 2 or L < 1e-6:
                raise bim.ModelError("A dimension needs two points and a direction.")
            o |= {"pts": pts, "u": [u[0] / L, u[1] / L], "off": bim._f(r.get("off") or 0, "A dimension's place", -1e5, 1e5)}
            if r.get("total"):
                o["total"] = True
            if r.get("along") == "pts":
                o["along"] = "pts"
        elif r.get("kind") == "note":
            o |= {"p": _spot(r)["p"] if r.get("cut") else bim._pt(r.get("p"), "A note"), "text": str(r.get("text") or "")[:2000].replace("\r\n", "\n").strip()}
            if not o["text"]:
                continue
            if r.get("size") in SIZES:
                o["size"] = r["size"]
            if isinstance(r.get("tip"), dict):
                o["tip"] = (_spot if r.get("cut") else _point)(r["tip"])
        else:
            continue
        ids.add(i)
        out.append(o)
    return out


# ---------------------------------------------------------------- what a point is tied to
class _Plan:
    """The objects a point can be tied to, with their places on the plan."""

    def __init__(self, model):
        self.T = bim.types_of(model)
        self.E = {e["id"]: e for e in model["els"]}
        self.G = {f"grid:{g['id']}": g for g in model["grids"]}
        self.levels = {l["id"]: l for l in model["levels"]}
        order = sorted(model["levels"], key=lambda l: l["elev"])
        self.above = bim._wall_tops(model, order)
        self.on = {}

    def here(self, level):
        """What shows on a level: its own objects, and walls that pass it."""
        if level not in self.on:
            z = self.levels[level]["elev"]
            out = []
            for e in self.E.values():
                w = self.E.get(e.get("host")) if e.get("host") else e
                if not w or w["kind"] not in ("wall", "column", "item"):
                    continue
                if w["level"] == level:
                    out.append(e)
                elif w["kind"] == "wall":
                    a, b = bim._stand(w, self.levels, self.above)
                    if a <= z + .5 and b >= z + 3:
                        out.append(e)
            self.on[level] = out
        return self.on[level]

    def axis(self, w):
        L = math.dist(w["a"], w["b"]) or 1e-9
        return w["a"], ((w["b"][0] - w["a"][0]) / L, (w["b"][1] - w["a"][1]) / L), L

    def half(self, e):
        """Half the size of a column or a placed item, in feet, and its turn."""
        t = self.T[e["type"]]
        k = 1 if e["kind"] == "item" else 1 / 12
        w = float(e.get("w") or t.get("w") or t.get("dia") or 1) * k
        d = float(e.get("d") or t.get("d") or t.get("w") or t.get("dia") or 1) * k
        a = math.radians(e.get("rot") or 0)
        return w / 2, d / 2, math.cos(a), math.sin(a)

    def opening(self, e):
        w = self.E[e["host"]]
        a, u, _ = self.axis(w)
        s = float(e.get("at") or 0)
        bow = bimarc.of(w)
        if bow:
            a, u = bow.at(s), bow.way_at(s)
            s = 0
        return (a[0] + u[0] * s, a[1] + u[1] * s), u, float(e.get("w") or self.T[e["type"]].get("w") or 3) / 2, self.T[w["type"]]["thick"] / 24

    def place(self, q):
        """Where a tied point is now, or None when its object is gone."""
        g = self.G.get(q["el"])
        e = self.E.get(q["el"])
        if g and q["at"] == "g":
            a, u, _ = self.axis(g)
            return [a[0] + u[0] * q["s"], a[1] + u[1] * q["s"]]
        if not e:
            return None
        if e["kind"] == "wall" and q["at"] in ("a", "b"):
            a, u, _ = self.axis(e)
            h = self.T[e["type"]]["thick"] / 24
            o = e[q["at"]]
            bow = bimarc.of(e)
            if bow:
                return list(bow.at(q["s"] + (bow.L if q["at"] == "b" else 0), q["y"] * h))
        elif e["kind"] in ("door", "window") and q["at"] == "c":
            if e["host"] not in self.E:
                return None
            o, u, w, h = self.opening(e)
            return [o[0] + u[0] * q["s"] * w - u[1] * q["y"] * h, o[1] + u[1] * q["s"] * w + u[0] * q["y"] * h]
        elif e["kind"] in ("column", "item") and q["at"] == "c":
            w, d, c, s = self.half(e)
            x, y = q["s"] * w, q["y"] * d
            return [e["p"][0] + x * c - y * s, e["p"][1] + x * s + y * c]
        else:
            return None
        return [o[0] + u[0] * q["s"] - u[1] * q["y"] * h, o[1] + u[1] * q["s"] + u[0] * q["y"] * h]

    def _wall(self, e, p):
        a, u, L = self.axis(e)
        h = self.T[e["type"]]["thick"] / 24
        bow = bimarc.of(e)
        if bow:
            s, y = bow.flat(p)
            return s, y, h, bow.L, bow.way_at(s)
        s, y = (p[0] - a[0]) * u[0] + (p[1] - a[1]) * u[1], -(p[0] - a[0]) * u[1] + (p[1] - a[1]) * u[0]
        return s, y, h, L, u

    def tie(self, p, level, u=None):
        """What a point sits on: with a direction u for a dimension, without one for a note's arrow. {} when nothing is there."""
        best = None

        def offer(rank, **q):
            nonlocal best
            if best is None or rank < best[0]:
                best = (rank, q)
        for e in self.here(level):
            if e["kind"] == "wall":
                s, y, h, L, w = self._wall(e, p)
                over = max(0, -s, s - L)
                if over > h + 1 or abs(y) > h + NEAR:
                    continue
                low = bim._stand(e, self.levels, self.above)[1] < self.levels[level]["elev"] + 1      # a foundation wall comes after the wall on it
                side = next((k for k in (-1, 0, 1) if abs(y - k * h) < NEAR), None)
                end = {"at": "a", "s": s} if s < L / 2 else {"at": "b", "s": s - L}
                if u is None:
                    if over < NEAR:
                        offer((3, low, abs(y)), el=e["id"], **end, y=y / h)
                elif side is not None:
                    turn = -w[1] * u[0] + w[0] * u[1]      # the wall's left side against the way it is measured
                    if abs(turn) > .9998:                  # a face or center line it is measured to
                        offer((0, low, over), el=e["id"], **end, y=side, n=1 if turn > 0 else -1)
                    else:
                        offer((5, low, over, abs(end["s"])), el=e["id"], **end, y=side)
            elif e["kind"] in ("door", "window"):
                if e["host"] not in self.E:
                    continue
                c, w, half, h = self.opening(e)
                s, y = (p[0] - c[0]) * w[0] + (p[1] - c[1]) * w[1], -(p[0] - c[0]) * w[1] + (p[1] - c[1]) * w[0]
                if abs(y) > h + NEAR:
                    continue
                if u is None:
                    if abs(s) <= half:
                        offer((1, abs(s)), el=e["id"], at="c", s=s / half, y=y / h)
                else:
                    k = next((k for k in (-1, 0, 1) if abs(s - k * half) < NEAR), None)
                    if k is not None and abs(w[0] * u[0] + w[1] * u[1]) > .05:
                        offer((1, abs(k)), el=e["id"], at="c", s=k, y=y / h)
            else:
                w, d, c, s = self.half(e)
                x, y = p[0] - e["p"][0], p[1] - e["p"][1]
                x, y = x * c + y * s, -x * s + y * c
                if u is None:
                    if abs(x) <= w + NEAR and abs(y) <= d + NEAR:
                        offer((2, abs(x) + abs(y)), el=e["id"], at="c", s=x / w, y=y / d)
                else:
                    kx, ky = (next((k for k in (-1, 0, 1) if abs(v - k * m) < NEAR), None) for v, m in ((x, w), (y, d)))
                    if kx is not None and ky is not None:
                        offer((2, abs(kx) + abs(ky)), el=e["id"], at="c", s=kx, y=ky)
        if u is not None:
            for i, g in self.G.items():
                a, w, L = self.axis(g)
                s, y = (p[0] - a[0]) * w[0] + (p[1] - a[1]) * w[1], -(p[0] - a[0]) * w[1] + (p[1] - a[1]) * w[0]
                if abs(y) < NEAR and -1 < s < L + 1 and abs(w[0] * u[0] + w[1] * u[1]) < .02:
                    offer((3, 0), el=i, at="g", s=s, y=0)
        return {k: round(v, 6) if isinstance(v, float) else v for k, v in best[1].items()} if best else {}


def tie(model):
    """Moves every tied point to where its object is now, and ties the points that are not tied yet to what they sit on."""
    rows = [m for m in model.get("marks_on") or [] if not m.get("cut")]
    if not rows:
        return
    P = _Plan(model)

    def renew(q, level, u):
        at = P.place(q) if q.get("el") else None
        if at:
            q["p"] = [round(at[0], 4), round(at[1], 4)]
            return
        for k in ("el", "at", "s", "y", "n"):
            q.pop(k, None)
        q.update(P.tie(q["p"], level, u))
    for m in rows:
        if m["kind"] == "note":
            if m.get("tip"):
                old = m["tip"]["p"]
                renew(m["tip"], m["level"], None)
                new = m["tip"]["p"]              # the words keep their place next to what they point at
                m["p"] = [round(m["p"][k] + new[k] - old[k], 4) for k in (0, 1)]
            continue
        for q in m["pts"]:
            renew(q, m["level"], m["u"])
        w = next((P.E[q["el"]] for q in m["pts"] if q.get("n")), None)
        if w:                                    # measured square to a wall: it stays square when the wall is turned
            n = next(q["n"] for q in m["pts"] if q.get("n"))
            _, d, _ = P.axis(w)
            u = [-d[1] * n, d[0] * n]
        elif m.get("along") == "pts":
            a, b = m["pts"][0]["p"], m["pts"][-1]["p"]
            L = math.dist(a, b)
            u = [(b[0] - a[0]) / L, (b[1] - a[1]) / L] if L > .01 else m["u"]
        else:
            continue
        m["u"] = [round(x, 9) for x in u]


# ---------------------------------------------------------------- on sections and elevations
def _box(r):
    """An object's box [[x0, x1], [y0, y1], [z0, z1]] from its place in bim.solve(), or None."""
    p, z = r.get("plan") or {}, r.get("z")
    if "c" in p:
        (x, y), (a, b), w, t = p["c"], p["u"], p["w"] / 2, p["t"] / 2
        i, j = abs(a) * w + abs(b) * t, abs(b) * w + abs(a) * t
        pts = [(x - i, y - j), (x + i, y + j)]
    else:
        pts = p.get("poly") or p.get("path") or ([p["a"], p["b"]] if "a" in p else None)
    if not pts or not z:
        return None
    return [[min(q[0] for q in pts), max(q[0] for q in pts)], [min(q[1] for q in pts), max(q[1] for q in pts)], list(z)]


def tie_cuts(model, sol):
    """Moves the points of the marks on sections and elevations with their objects, levels and grid lines, and ties new ones."""
    rows = [m for m in model.get("marks_on") or [] if m.get("cut")]
    if not rows:
        return
    cuts, G = {c["id"]: c for c in model.get("cuts") or []}, {f"grid:{g['id']}": g for g in model["grids"]}
    levels = {l["id"]: l["elev"] for l in model["levels"]}

    def renew(q, c):
        p, i = q["p"], q.get("el")
        if i in G:                                            # where the grid line crosses the section
            g = G[i]
            d, e = [c["b"][k] - c["a"][k] for k in (0, 1)], [g["b"][k] - g["a"][k] for k in (0, 1)]
            x = d[0] * e[1] - d[1] * e[0]
            if abs(x) > 1e-9:
                t = ((g["a"][0] - c["a"][0]) * e[1] - (g["a"][1] - c["a"][1]) * e[0]) / x
                p[0], p[1] = c["a"][0] + d[0] * t, c["a"][1] + d[1] * t
        elif i:
            b = _box(sol["els"].get(i) or {})
            if not b:
                q.pop("el"), q.pop("k", None)
            elif q.get("k"):
                q["p"] = p = [b[a][int(q["k"][2 * a])] + q["k"][2 * a + 1] for a in (0, 1, 2)]
            else:
                q["k"] = []
                for a in (0, 1, 2):
                    s = int(abs(p[a] - b[a][1]) < abs(p[a] - b[a][0]))
                    q["k"] += [s, round(p[a] - b[a][s], 4)]
        if q.get("lev") in levels:
            p[2] = levels[q["lev"]]
        else:
            q.pop("lev", None)
            n = None if q.get("el") else next((l for l, z in levels.items() if abs(z - p[2]) < .01), None)
            if n:                                             # on a level's own line
                q["lev"] = n
        q["p"] = [round(x, 4) for x in p]
    for m in rows:
        c = cuts[m["cut"]]
        for q in m.get("pts") or ():
            renew(q, c)
        if m.get("tip"):
            old = m["tip"]["p"]
            renew(m["tip"], c)
            m["p"] = [round(a + b - o, 4) for a, b, o in zip(m["p"], m["tip"]["p"], old)]


def _flat(m, c):
    """A mark of a section as it lies in the view: across and up."""
    W = math.dist(c["a"], c["b"])
    r = [(c["b"][k] - c["a"][k]) / W for k in (0, 1)]
    at = lambda p: [(p[0] - c["a"][0]) * r[0] + (p[1] - c["a"][1]) * r[1], p[2]]
    o = {**m, "level": m["cut"]}
    if m["kind"] == "note":
        return o | {"p": at(m["p"])} | ({"tip": {"p": at(m["tip"]["p"])}} if m.get("tip") else {})
    P = [at(q["p"]) for q in m["pts"]]
    L = math.dist(P[0], P[-1])
    u = [1.0, 0.0] if m["way"] == "x" or m["way"] == "p" and L < .01 else [0.0, 1.0] if m["way"] == "z" else [(P[-1][k] - P[0][k]) / L for k in (0, 1)]
    return o | {"pts": [{"p": p} for p in P], "u": u}


# ---------------------------------------------------------------- ready to draw
def feet(x):
    """12.5 -> 12'-6\" to the nearest 1/16 inch, as the modeler's window writes it."""
    n = round(abs(x) * 192)
    f, n = divmod(n, 192)
    i, n = divmod(n, 16)
    d = 16
    while n and n % 2 == 0:
        n, d = n // 2, d // 2
    return f"{'-' if x < 0 else ''}{f}'-{i}{f' {n}/{d}' if n else ''}\""


def lines(text):
    """A note's words on lines of about 44 letters, keeping the breaks it was typed with."""
    out = []
    for row in text.split("\n"):
        now = ""
        for word in row.split(" "):
            if now and len(now) + 1 + len(word) > WRAP:
                out.append(now)
                now = word
            else:
                now = f"{now} {word}" if now else word
        out.append(now)
    return out


def drawn(model, level, tied=False):
    """One level's marks, in feet on the plan, or one section's when level is the id of its line. A dimension: {"kind": "dim", "id", "u", "n", "rows": [{"a", "b", "parts": [{"a",
    "b", "ft", "text"}]}], "feet": [[point measured, its place on the line]]}; the second row is the overall one. A note:
    {"kind": "note", "id", "p" (the left end of its first line), "lines", "size", "tip" or None}."""
    if not tied:
        tie(model)
    out = []
    cuts = {c["id"]: c for c in model.get("cuts") or []}
    for m in model.get("marks_on") or []:
        if m.get("cut") == level and level in cuts:           # a section's own marks, across and up in its view
            m = _flat(m, cuts[level])
        if m.get("level") != level:
            continue
        if m["kind"] == "note":
            out.append({"kind": "note", "id": m["id"], "p": list(m["p"]), "lines": lines(m["text"]), "size": m.get("size") or "normal", "tip": list(m["tip"]["p"]) if m.get("tip") else None})
            continue
        u = m["u"]
        n = [-u[1], u[0]]
        o = m["pts"][0]["p"]
        S = sorted((((q["p"][0] - o[0]) * u[0] + (q["p"][1] - o[1]) * u[1], q["p"]) for q in m["pts"]), key=lambda x: x[0])
        at = lambda s, h: [round(o[k] + u[k] * s + n[k] * h, 4) for k in (0, 1)]
        part = lambda a, b, h: {"a": at(a, h), "b": at(b, h), "ft": round(b - a, 4), "text": feet(b - a)}
        rows = [{"a": at(S[0][0], m["off"]), "b": at(S[-1][0], m["off"]), "parts": [part(a[0], b[0], m["off"]) for a, b in zip(S, S[1:]) if b[0] - a[0] > .005]}]
        if m.get("total") and len(rows[0]["parts"]) > 1:
            h = m["off"] + (2 if m["off"] >= 0 else -2)
            rows.append({"a": at(S[0][0], h), "b": at(S[-1][0], h), "parts": [part(S[0][0], S[-1][0], h)]})
        out.append({"kind": "dim", "id": m["id"], "u": u, "n": n, "rows": rows, "feet": [[list(p), at(s, m["off"])] for s, p in S]})
    return out
