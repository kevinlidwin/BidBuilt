"""Tags on the plans, sections and elevations of the building model. Nothing is placed by hand: model["tags"] says what is
tagged, and every door, window and room gets its tag, also those drawn later.
  {"door": "mark" | "size" or absent, "window": the same, "room": "name" | "full" or absent,
   "off": [ids without a tag], "moved": {id: [feet right, feet up] from the opening's middle or the room's point}}
lay() finds each tag a clear spot on the page. static/modeler/tags.js does the same on the screen: keep the two alike."""
import math

import bimgeom as G

SHOW = {"door": ("mark", "size"), "window": ("mark", "size"), "room": ("name", "full")}


def clean(t, els, num):
    """The tag settings with every field checked, or None when nothing is tagged. els: the model's clean objects."""
    if not isinstance(t, dict):
        return None
    out = {k: t[k] for k, v in SHOW.items() if t.get(k) in v}
    if not out:
        return None
    ids = {e["id"] for e in els if e["kind"] in SHOW}
    off = sorted({i for i in t.get("off") or [] if isinstance(i, str) and i in ids}) if isinstance(t.get("off"), list) else []
    moved = {i: [round(num(x, "A tag's place", -1e4, 1e4), 3) for x in p] for i, p in t["moved"].items() if i in ids and isinstance(p, list) and len(p) == 2} if isinstance(t.get("moved"), dict) else {}
    return out | ({"off": off} if off else {}) | ({"moved": moved} if moved else {})


def words(kind, how, mark, q, feet, name=""):
    """What a tag says: its mark, then the lines under it."""
    if kind == "room":
        return mark, [name, f"{q['area']:,.0f} SF"] + ([f"Ceiling {feet(q['height'])}"] if how == "full" and q.get("height") else [])
    return mark, [f"{feet(q['width'])} x {feet(q['height'])}"] if how == "size" else []


def _over(a, b):
    """How much of two boxes (middle x, middle y, half width, half height) is shared."""
    w, h = min(a[0] + a[2], b[0] + b[2]) - max(a[0] - a[2], b[0] - b[2]), min(a[1] + a[3], b[1] + b[3]) - max(a[1] - a[3], b[1] - b[3])
    return w * h if w > 0 and h > 0 else 0


def _hit(box, walls):
    """The share of a tag that covers walls."""
    n = 0
    near = [w for b, w in walls if _over(box, b)]
    if near:
        for i in (-1, -.5, 0, .5, 1):
            for j in (-1, 0, 1):
                n += any(G.inside((box[0] + i * box[2], box[1] + j * box[3]), w) for w in near)
    return n / 15


def bounds(poly):
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    return (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (max(xs) - min(xs)) / 2, (max(ys) - min(ys)) / 2


def lay(tags, walls, taken, gap=2.0):
    """Places tags on the page, y down. tags: openings first, then rooms, each
      {"id", "w", "h": its size, "fixed": place or None, "small": (w, h) when it can say less} and for an opening
      "c": middle, "u": along the wall, "hw": half its width, "ht": half the wall, "leaf": how far it swings, "swing": 1 or -1 to
      the left of u, "first": the side to try first; for a room "p" and "poly".
    walls: outlines; taken: boxes to keep clear of. Gives {id: (x, y, whether it says less)}."""
    walls = [(bounds(w), w) for w in walls]
    full = list(taken)
    out = {}
    for t in tags:
        if t["fixed"]:
            out[t["id"]] = (*t["fixed"], False)
            full.append((*t["fixed"], t["w"] / 2, t["h"] / 2))
    for t in tags:
        if t["id"] in out:
            continue
        best = None
        for less, (w, h) in enumerate([(t["w"], t["h"])] + ([t["small"]] if t.get("small") else [])):
            for i, (x, y) in enumerate(_spots(t, w, h, gap)):
                b = (x, y, w / 2, h / 2)
                cost = i * .001 + less * .4 + sum(_over(b, o) for o in full) / (w * h) + 2 * _hit(b, walls)
                if "poly" in t:
                    cost += .5 * sum(not G.inside((x + a * w / 2, y + c * h / 2), t["poly"]) for a in (-1, 1) for c in (-1, 1))
                if best is None or cost < best[0]:
                    best = (cost, x, y, bool(less), b)
                if cost - i * .001 - less * .4 < 1e-9:
                    break
            if best[0] < .3:
                break
        out[t["id"]] = best[1:4]
        full.append(best[4])
    return out


def _spots(t, w, h, gap):
    """Where a tag may stand, the best place first."""
    if "poly" in t:
        x, y, a, b = bounds(t["poly"])
        c = sorted(((x + a * i / 5, y + b * j / 5) for i in range(-4, 5) for j in range(-4, 5)), key=lambda q: math.dist(q, t["p"]))
        return [tuple(t["p"])] + [q for q in c if G.inside(q, t["poly"])]
    (x, y), (ux, uy) = t["c"], t["u"]
    nx, ny = uy, -ux                       # left of u on a page whose y runs down
    out_, along = abs(nx) * w / 2 + abs(ny) * h / 2, abs(ux) * w / 2 + abs(uy) * h / 2
    near, side = t["ht"] + gap + out_, t["hw"] + gap + along
    at = lambda s, d, m=0: (x + nx * s * d + ux * m, y + ny * s * d + uy * m)
    s = t["first"]
    past = lambda k: near + (t["leaf"] if k == t["swing"] else 0)
    r = [at(s, past(s)), at(-s, past(-s))]
    for k in (s, -s):
        r += [at(k, near, side), at(k, near, -side)]
    for k in (s, -s):
        r += [at(k, past(k) + 2 * out_ + gap), at(k, past(k) + 4 * out_ + gap)]
    return r


def shape(kind, x, y, w, h):
    """The frame around a mark: round ends for a door, points for a window, a box for a room's number."""
    a, b = w / 2, h / 2
    if kind == "window":
        return [(x - a, y), (x - a + b, y - b), (x + a - b, y - b), (x + a, y), (x + a - b, y + b), (x - a + b, y + b)]
    if kind == "door":
        r = [(x + s * (a - b) + b * math.sin(k) * s, y - s * b * math.cos(k)) for s in (1, -1) for k in (math.pi * i / 10 for i in range(11))]
        return r
    return [(x - a, y - b), (x + a, y - b), (x + a, y + b), (x - a, y + b)]


def beside(q, hw, hh, wide, s, taken):
    """Where a room's name stands in a section: clear of the tags. The same as roomSpot() in tags.js."""
    for dy in (0, -2, 2, -3.5, 3.5):
        for dx in (0, .12, -.12, .24, -.24, .36, -.36):
            x, y = q[0] + dx * wide, q[1] + dy * s
            if abs(dx) * wide + hw <= wide / 2 and not any(_over((x, y, hw, hh), b) for b in taken):
                return x, y
    return q


def in_view(model, sol, v, line, marks, feet):
    """The tags of a section or elevation: doors and windows that face it and are not hidden. [{"id", "kind", "u", "z", "mark", "more"}]"""
    t = model.get("tags") or {}
    off = set(t.get("off") or [])
    W = math.dist(line["a"], line["b"])
    r = [(line["b"][k] - line["a"][k]) / W for k in (0, 1)]
    long = {}
    for n, a, b, c, d in v["lines"]:
        long[n] = long.get(n, 0) + math.hypot(c - a, d - b)
    out = []
    for n, (key, kind) in enumerate(v["els"]):
        if kind not in ("door", "window") or not t.get(kind) or not isinstance(key, str) or key in off:
            continue
        s = sol["els"].get(key)
        if not s or not s.get("plan") or "c" not in s["plan"]:
            continue
        c, face = s["plan"]["c"], abs(s["plan"]["u"][0] * r[0] + s["plan"]["u"][1] * r[1])
        u, w, h = (c[0] - line["a"][0]) * r[0] + (c[1] - line["a"][1]) * r[1], s["q"]["width"] * face, s["q"]["height"]
        if face < .35 or not 0 < u < W or long.get(n, 0) < w + h:
            continue
        m, more = words(kind, t[kind], marks.get(key, ""), s["q"], feet)
        out.append({"id": key, "kind": kind, "u": u, "z": s["z"][0] + h * (.5 if kind == "window" else .6), "w": w, "mark": m, "more": more})
    return out
