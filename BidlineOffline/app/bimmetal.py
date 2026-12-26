"""Metal building shells: steel frames across the building, girts and purlins between them, metal panels on the walls and the roof.

The shell is priced the way BidLine's metal building section prices it: one price per SF of floor holds the frames, girts, purlins,
panels and trim, so the frames, the walls and the roof panels drawn here carry no price of their own. Priced apart are the insulation
in the roof and the walls, a pier and footing under each column, a framed opening for each door and window, the drawings with their
engineer's seal and the crane. A type takes part through its flag "shell": "roof", "wall", "column" or "rafter"."""
import math

import bimgeom as G

BAY = 25.0              # frames stand at most this far apart, ft: the start value of the metal building section
CRANE = 1500.0          # SF of floor one crane day sets, the same section
COLUMN, RAFTER, PIER = "C-SHELL", "B-SHELL", "G-SHELL"


def extra(t, q, first=True):
    """The lines a shell roof brings that no measure gives: [(price code, quantity, how)]. A building has one set of drawings,
    which its first shell roof brings."""
    if t.get("shell") != "roof" or not q.get("plan"):
        return []
    return [("PEMB-ENG", 1, "one set for the building")][:first] + [("PEMB-CRANE", math.ceil(q["plan"] / CRANE - 1e-6), f"one day for each {CRANE:,.0f} SF of floor")]


def framed(host):
    """True for a wall whose doors and windows need a framed opening."""
    return bool(host) and host.get("shell") == "wall"


def _lay(model, T, roof):
    """How frames stand under a shell roof: its corner, the direction and length along the ridge, the same across it, the slope as a
    fraction, the eave's height and the level the columns stand on. Raises ValueError with what is in the way."""
    P = [tuple(p) for p in roof["poly"]]
    P = [p for i, p in enumerate(P) if abs(_turn(P[i - 1], p, P[(i + 1) % len(P)])) > 1e-3]
    if len(P) != 4 or any(abs(_turn(P[i - 1], P[i], P[(i + 1) % 4])) < .999 for i in range(4)):
        raise ValueError("Frames are placed under a roof with four square corners. Cover each rectangle of the building with a roof of its own.")
    t = T[roof["type"]]
    shape = roof.get("shape") or t.get("shape") or "flat"
    if shape not in ("gable", "flat"):
        raise ValueError("Frames are placed under a gable or a flat roof.")
    lv = {l["id"]: l for l in model["levels"]}
    top = lv[roof["level"]]["elev"] + (roof.get("offset") or 0)
    under = [l for l in model["levels"] if l["elev"] < top - 1]
    stood = {e["level"] for e in model["els"] if e["kind"] == "wall" and T[e["type"]].get("shell") == "wall"}      # a mezzanine is a level too, but its floor carries no frame
    low = min((l for l in under if l["id"] in stood), key=lambda l: l["elev"], default=None) or max(under, key=lambda l: l["elev"], default=None)
    if not low:
        raise ValueError("There is no level under this roof for the columns to stand on.")
    P = G.ccw(P)
    # the frames stand across the ridge, which runs along the longer side unless the roof is turned
    k = 0 if math.dist(P[0], P[1]) >= math.dist(P[1], P[2]) else 1
    if roof.get("turn"):
        k = 1 - k
    o, a, b = P[k], P[(k + 1) % 4], P[(k - 1) % 4]
    L, W = math.dist(o, a), math.dist(o, b)
    u, v = ((a[0] - o[0]) / L, (a[1] - o[1]) / L), ((b[0] - o[0]) / W, (b[1] - o[1]) / W)
    slope = (roof.get("pitch") if roof.get("pitch") is not None else t.get("pitch") or 0) / 12 if shape == "gable" else 0
    return o, u, v, L, W, slope, top, low


def frames(model, T, roof, bay=None):
    """The columns, rafters and piers under a shell roof: a list of new objects without ids. Raises ValueError with what is in the way."""
    o, u, v, L, W, slope, top, low = _lay(model, T, roof)
    at = lambda x, y: [round(o[0] + u[0] * x + v[0] * y, 3), round(o[1] + u[1] * x + v[1] * y, 3)]
    walls = [T[e["type"]] for e in model["els"] if e["kind"] == "wall" and T[e["type"]].get("ext") and e["level"] == low["id"]]
    skin = max((w["thick"] / 12 for w in walls if w.get("shell") == "wall"), default=.75)
    col = T[COLUMN]
    out_x, out_y = skin + col["w"] / 24, skin + col["d"] / 24
    if L < 2 * out_x + 4 or W < 2 * out_y + 8:
        raise ValueError("This roof is too small for steel frames.")
    n = max(1, math.ceil(L / (bay or BAY) - .04))        # an outline drawn to the outside of the walls adds no frame
    rise = lambda y: slope * min(y, W - y)
    turn = round(math.degrees(math.atan2(u[1], u[0])), 2)
    made = []
    for i in range(n + 1):
        x = min(max(L * i / n, out_x), L - out_x)
        for y in (out_y, W - out_y):
            made.append({"kind": "column", "type": COLUMN, "level": low["id"], "p": at(x, y), "rot": turn, "height": round(top - low["elev"] + rise(y) - .1, 3)})
            made.append({"kind": "footing", "type": PIER, "level": low["id"], "p": at(x, y), "rot": turn, "offset": -.5})
        for y0, y1 in ((out_y, W / 2), (W - out_y, W / 2)) if slope else ((out_y, W - out_y),):
            made.append({"kind": "beam", "type": RAFTER, "level": roof["level"], "a": at(x, y0), "b": at(x, y1),
                         "offset": round((roof.get("offset") or 0) + rise(y0) - .1, 3), **({"tilt": round(rise(y1) - rise(y0), 3)} if slope else {})})
    for e in made:
        e["set"] = roof["id"]
    return made


def loose(model, res, T, warn):
    """Notes a shell roof whose frames no longer fit it, since the roof, its slope or its level changed after they were placed."""
    for roof in model["els"]:
        if roof["kind"] != "roof" or not T[roof["type"]].get("shell") or roof["id"] not in res:
            continue
        C = [e for e in model["els"] if e["kind"] == "column" and e.get("set") == roof["id"] and e["id"] in res]
        if not C:
            continue
        try:
            o, u, v, L, W, slope, top, low = _lay(model, T, roof)
        except ValueError:
            continue
        far = 0
        for e in C:
            d = (e["p"][0] - o[0], e["p"][1] - o[1])
            x, y = d[0] * u[0] + d[1] * u[1], d[0] * v[0] + d[1] * v[1]
            off = max(-x, x - L, -y, y - W, 0)
            far = max(far, off, abs(res[e["id"]]["z"][1] - (top + slope * min(y, W - y) - .1)) if off < .01 else 0)
        X = [(e["p"][0] - o[0]) * u[0] + (e["p"][1] - o[1]) * u[1] for e in C]
        Y = [(e["p"][0] - o[0]) * v[0] + (e["p"][1] - o[1]) * v[1] for e in C]
        if far > .3 or min(X) > 5 or max(X) < L - 5 or min(Y) > 5 or max(Y) < W - 5:
            warn.append({"id": roof["id"], "text": "The steel frames no longer fit the metal building's roof. Select the roof and place the frames again."})


def blocked(els, res, T, warn):
    """Notes a frame column that stands in a door or a window."""
    C = [e for e in els if e["kind"] == "column" and T[e["type"]].get("shell") and e["id"] in res]
    for o in els if C else ():
        pl = res.get(o["id"], {}).get("plan") or {}
        if o["kind"] not in ("door", "window") or not pl.get("c") or o.get("phase") == "demo":
            continue
        (cx, cy), (ux, uy) = pl["c"], pl["u"]
        for e in C:
            t = T[e["type"]]
            dx, dy = e["p"][0] - cx, e["p"][1] - cy
            if res[e["id"]]["level"] == res[o["id"]]["level"] and abs(dy * ux - dx * uy) < pl["t"] / 2 + t["d"] / 12 + .3 and abs(dx * ux + dy * uy) < pl["w"] / 2 + t["w"] / 24 - .05:
                warn.append({"id": o["id"], "with": e["id"], "text": f"A frame column stands in the way of {'an' if T[o['type']]['name'][0].lower() in 'aeiou' else 'a'} {T[o['type']]['name'][0].lower()}{T[o['type']]['name'][1:]}. Move it along the wall, between two frames."})
                break


def _turn(a, b, c):
    """The sine of the corner at b."""
    p, q = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
    return (p[0] * q[1] - p[1] * q[0]) / ((math.hypot(*p) * math.hypot(*q)) or 1)
