"""Takeoff plans of a building drawn in BidLine: the plans of its model, colored by what was measured, for the client's marked
plans (planmarks.py) and beside its drawings.

There is one sheet for each floor and part of the work (walls and openings, room finishes, plumbing ...). A color is one kind of
object. The legend says how much of it is on the sheet and which lines of the estimate it gives, with their quantities, so a
line's quantities over all sheets add up to the line. The quantities come from the same count the price was sent from
(bim.lines with its track), never from a second measurement. An opened Revit or IFC building gets the same sheets (refmarks.py).
"""
import math

import bim
import bimsheets
import refmarks

COLORS = [(0.84, 0.15, 0.16), (0.12, 0.40, 0.75), (0.13, 0.55, 0.25), (0.90, 0.50, 0.05), (0.48, 0.25, 0.68), (0.00, 0.58, 0.62), (0.76, 0.20, 0.52),
          (0.50, 0.36, 0.16), (0.42, 0.55, 0.05), (0.25, 0.28, 0.62), (0.70, 0.42, 0.40), (0.30, 0.42, 0.48)]      # as in planmarks.py
PARTS = [("lot", "On the lot"), ("out", "Removal"), ("frame", "Floors, footings, stairs and framing"), ("walls", "Walls, doors and windows"), ("finish", "Room finishes"), ("ceiling", "Ceilings"), ("roof", "Roof"),
         ("case", "Cabinets and equipment"), ("plumb", "Plumbing"), ("fire", "Fire protection"), ("air", "Heating and cooling"), ("power", "Power, lights and alarms")]
KIND = {"wall": "walls", "door": "walls", "window": "walls", "railing": "frame", "floor": "frame", "footing": "frame", "column": "frame", "beam": "frame", "stair": "frame", "shape": "frame", "ceiling": "ceiling", "roof": "roof",
        "duct": "air", "pipe": "plumb"}
SYSTEM = {"Roof openings": "roof", "On the lot": "lot", "Fire protection": "fire", "Standpipe": "fire", "Electrical": "power", "Power": "power", "Lighting": "power", "Life safety": "power", "Fire alarm": "power",
          "HVAC": "air", "Supply air": "air", "Return air": "air", "Outside air": "air", "Exhaust air": "air", "Refrigerant": "air", "Hydronic": "air", "Hydronic supply": "air", "Hydronic return": "air", "Condensate": "air",
          "Plumbing": "plumb", "Cold water": "plumb", "Hot water": "plumb", "Domestic water": "plumb", "Sanitary": "plumb", "Vent": "plumb", "Storm": "plumb", "Gas": "plumb"}
LEGEND = 300        # width of the legend on a tabloid sheet, points


def own_model(p):
    """The model the project's price was sent from, or None: its own building model, without what an alternate adds."""
    m = (p.get("bim") or {}).get("model")
    if not (m or {}).get("els") or not any(x.get("bim") == "model" for x in p.get("takeoff") or []):
        return None
    return bim.base(m)


def count(p):
    """{"model", "sol", "track", "said", "refs", "changed"} of the buildings behind the price, or None: the project's own model (None
    when the price is from opened files only) and the opened files. "changed": how many lines are no longer what was sent."""
    m, S = own_model(p), refmarks.sent(p)
    if not m and not S:
        return None
    off = refmarks.changed(p, S) if S else 0
    if not m:
        return {"model": None, "sol": {"els": {}}, "track": {}, "said": {}, "refs": S, "changed": off}
    sol, track = bim.solve(m, geometry=False), {}
    L = bim.lines(m, sol, track=track)
    now, said = {r["id"]: r["qty"] for r in L}, {r["id"]: r["source"] for r in L}
    held = {x["id"]: float(x.get("raw_qty", x.get("qty")) or 0) for x in p["takeoff"] if x.get("bim") == "model"}
    sent = ((p.get("bim_sent") or {}).get("model") or {}).get("lines") or len(held)
    new = max(0, len(set(now) - set(held)) - max(0, sent - len(held)))          # a line the person took out of the takeoff is no change
    return {"model": m, "sol": sol, "track": track, "said": said, "refs": S, "changed": off + new + sum(1 for i, q in held.items() if abs(q - now.get(i, 0)) > .005)}


def _part(e, t, r=None, elev=0.0):
    if str(e.get("type") or "").startswith("DG-SITE-") or t.get("ground") or t.get("pad"):
        return "lot"
    if e["kind"] == "wall" and r and r["z"][1] < elev + 1:             # a foundation wall under the floor
        return "frame"
    return SYSTEM.get(t.get("sys")) or KIND.get(e["kind"]) or "case"


def _marks(r):
    """What to color for an object: ("line", points, feet wide), ("area", points) or ("dot", point, radius on paper)."""
    q = r.get("plan") or {}
    if q.get("c") and q.get("u"):                       # a door or a window: the stretch of wall it takes
        c, u, w = q["c"], q["u"], (q.get("w") or 3) / 2
        return [("line", [(c[0] - u[0] * w, c[1] - u[1] * w), (c[0] + u[0] * w, c[1] + u[1] * w)], max(q.get("t") or 0, .5))]
    if q.get("a") and q.get("b"):                       # a beam
        return [("line", [q["a"], q["b"]], q.get("w") or .5)]
    if len(q.get("path") or []) > 1:
        way = [q["path"][0]] + [b for a, b in zip(q["path"], q["path"][1:]) if math.dist(a, b) > .05]
        return [("line", way, q.get("w") or .3)] if len(way) > 1 else [("dot", way[0], 2.2)]
    P = q.get("poly") or []
    if len(P) < 3:
        return []
    if r["kind"] == "item" and max(math.dist(a, b) for a in P for b in P) < 1.6:        # an outlet drawn to size is a speck
        return [("dot", (sum(x[0] for x in P) / len(P), sum(x[1] for x in P) / len(P)), 4.2)]
    return [("area", P)]


def sheets(p, C=None):
    """[{level, name, part, title, groups}] in the order they are printed; a group is one color: {name, n, marks, lines: {line id: quantity}}."""
    C = C or count(p)
    if not C:
        return []
    far = refmarks.sheets(p, C["refs"], PARTS) if C["refs"] else []
    if not C["model"]:
        return far
    m, sol, track = C["model"], C["sol"], C["track"]
    T, E, fin = bim.types_of(m), {e["id"]: e for e in m["els"]}, {c: n for v in bim.library()["finishes"].values() for c, n in v}
    has, out = {x["id"]: x for x in p["takeoff"] if x.get("bim") == "model"}, {}

    def put(level, part, key, name, marks, rows, n=1):
        rows = [r for r in rows if r[0] in has]
        if rows:
            g = out.setdefault((level, part), {}).setdefault(key, {"name": name, "n": 0, "marks": [], "lines": {}})
            g["n"] += n
            g["marks"] += marks
            for i, _, q in rows:
                g["lines"][i] = g["lines"].get(i, 0) + q
    lv = {l["id"]: l for l in m["levels"]}
    for i, rows in track.items():
        e, r = E[i], sol["els"][i]
        gone = [x for x in rows if x[0].startswith("BM-X-")]
        new = [x for x in rows if not x[0].startswith("BM-X-")]
        if e["kind"] == "room":
            top = [x for x in new if x[1] in (e.get("ceiling"), "PNT-CLG")]
            low = [x for x in new if x not in top]
            said = [fin.get(x[1], has.get(x[0], {}).get("desc") or x[1]).replace(", in a house", "") for x in low]
            put(r["level"], "finish", tuple(sorted(x[0] for x in low)), "Rooms with " + ", ".join(dict.fromkeys(s[0].lower() + s[1:] for s in said)) if said else "", _marks(r), low)
            put(r["level"], "ceiling", tuple(sorted(x[0] for x in top)), fin.get(e.get("ceiling"), "Ceiling"), _marks(r), top)
            put(r["level"], "out", "rooms", "Finishes that come out", _marks(r), gone)
            continue
        t = T[e["type"]]
        by = {}
        for x in new:                                   # on a building that stands a line says what it is for: new roofing, an opening closed
            by.setdefault(C["said"][x[0]] if r.get("ph") else t["name"], []).append(x)
        for say, some in by.items():
            put(r["level"], _part(e, t, r, lv[r["level"]]["elev"]), (t["id"], say), say, _marks(r), some)
        put(r["level"], "out", t["id"], f"{t['name']}, removed", _marks(r), gone)
    order = [k for k, _ in PARTS]
    return [{"level": a, "part": b, "title": f"{lv[a]['name']}: {dict(PARTS)[b][0].lower()}{dict(PARTS)[b][1:]}", "groups": sorted(g.values(), key=lambda x: -len(x["marks"]))}
            for (a, b), g in sorted(out.items(), key=lambda x: (lv[x[0][0]]["elev"], order.index(x[0][1])))] + far


def _shorter(text, wide, size, font="helv"):
    import pymupdf
    if pymupdf.get_text_length(text, fontname=font, fontsize=size) <= wide:
        return text
    while text and pymupdf.get_text_length(text + "...", fontname=font, fontsize=size) > wide:
        text = text[:-1]
    return text.rstrip(" ,") + "..."


def _wrapped(text, wide, size, font="helv", most=2):
    """The text on up to `most` lines."""
    import pymupdf
    out = [""]
    for w in text.split():
        if out[-1] and pymupdf.get_text_length(f"{out[-1]} {w}", fontname=font, fontsize=size) > wide:
            out.append("")
        out[-1] = f"{out[-1]} {w}".strip()
    return out if len(out) <= most else out[:most - 1] + [_shorter(" ".join(out[most - 1:]), wide, size, font)]


def pages(p, say=None, C=None):
    """(a PDF with the takeoff plans, {takeoff line id: [sheet names]}, their titles). say: a takeoff line's name for the client."""
    import pymupdf
    import planmarks
    C = C or count(p)
    S, doc, where = sheets(p, C), pymupdf.open(), {}
    titles = []
    if not S:
        return doc, where, titles
    m, sol, line = C["model"], C["sol"], {x["id"]: x for x in p["takeoff"]}
    say = say or (lambda x: x["desc"])
    fmt, unit = planmarks.fmt, lambda i: line[i]["unit"]
    base = lambda lid: [(i, r) for i, r in sol["els"].items() if r["kind"] in ("wall", "room") and lid in (r.get("on") or [r["level"]]) and r.get("plan") and not str(r.get("type") or "").startswith("DG-SITE-")]
    names = {e["id"]: e.get("name") or "" for e in (m or {"els": []})["els"]}
    allw = [q for _, r in sol["els"].items() if r["kind"] == "wall" and not str(r.get("type") or "").startswith("DG-SITE-") for q in (r.get("plan") or {}).get("poly") or []]
    for s in S:
        far = s.get("ref")                              # an opened building draws itself
        rooms = [] if far else base(s["level"])
        if far:
            x0, y0, x1, y1 = far.bounds(s)
        else:
            pts = [q for _, r in rooms if r["kind"] == "wall" for q in r["plan"]["poly"]] or (allw if s["part"] != "lot" else [])
            pts = pts + [q for g in s["groups"] for k in g["marks"] for q in ([k[1]] if k[0] == "dot" else k[1])]
            x0, y0, x1, y1 = min(q[0] for q in pts), min(q[1] for q in pts), max(q[0] for q in pts), max(q[1] for q in pts)
        rest, more = [(g, COLORS[n % len(COLORS)], n >= len(COLORS)) for n, g in enumerate(s["groups"])], 0
        while rest:                                     # a long legend goes on, with its own colors, on another sheet
            W, H = bimsheets.SIZES["tabloid"]
            pg = doc.new_page(width=W, height=H)
            no = f"T-{doc.page_count}"
            titles.append(f"{s['title']}{', continued' if more else ''}")
            top, low = 24, H - 24
            pg.draw_rect((24, top, W - 24, low), color=bimsheets.INK, width=1.2)
            pg.draw_line((24, low - 44), (W - 24, low - 44), color=bimsheets.INK, width=1.2)
            pg.draw_rect((W - 24 - LEGEND, top, W - 24, low - 44), color=None, fill=(0.975, 0.98, 0.985))
            pg.draw_line((W - 24 - LEGEND, top), (W - 24 - LEGEND, low - 44), color=bimsheets.INK, width=.8)
            pg.insert_text((36, low - 17), _shorter(titles[-1], 470, 14, "hebo"), fontsize=14, fontname="hebo", color=bimsheets.INK)
            pg.insert_text((540, low - 24), _shorter(str(p["info"].get("name") or "Project"), 480, 10.5), fontsize=10.5, fontname="helv", color=bimsheets.INK)
            pg.insert_text((540, low - 10), "Takeoff plan. Quantities are for this sheet only. Not for construction.", fontsize=8, fontname="helv", color=bimsheets.SOFT)
            pg.insert_text((W - 24 - 64, low - 15), no, fontsize=19, fontname="hebo", color=bimsheets.INK)
            area = (48, top + 24, W - 24 - LEGEND - 24, low - 44 - 34)
            k, _, X = bimsheets._fit((x0 - 1, y0 - 1, x1 + 1, y1 + 1), area)
            k2, _, X2 = bimsheets._fit((-y1 - 1, x0 - 1, 1 - y0, x1 + 1), area)
            if k2 > 1.2 * k:                            # a deep, narrow plan lies on its side
                k, X = k2, lambda q: X2((-q[1], q[0]))
            # the legend first: it settles how many colors this sheet takes
            lx, y, here = W - 24 - LEGEND + 12, top + 22, []
            pg.insert_text((lx, y), "TAKEOFF LEGEND", fontsize=12, fontname="hebo", color=(0.1, 0.23, 0.3))
            y += 14
            wide = LEGEND - 24
            while rest:
                g, color, dash = rest[0]
                head = _wrapped(g["name"], wide - 22, 9.2, "hebo", 3)
                got = {}
                for i, q in g["lines"].items():
                    key = (say(line[i]).replace(", with fittings and hangers", ""), unit(i))
                    got[key] = got.get(key, 0) + q
                tall = 8 + 11 * len(head) + 10.5 * len(got)
                if here and y + tall > low - 44 - 10:
                    break
                y += 8
                pg.draw_rect((lx, y, lx + 15, y + 10), color=color, fill=color, fill_opacity=.5, width=1.1, dashes="[4 2] 0" if dash else None)
                for x in head:
                    pg.insert_text((lx + 22, y + 8.6), x, fontsize=9.2, fontname="hebo", color=bimsheets.INK)
                    y += 11
                for (d, u), q in sorted(got.items()):
                    if y > low - 44 - 12:               # one kind of object with more lines than a sheet holds
                        break
                    r = f"{fmt(q)} {u}"
                    rw = pymupdf.get_text_length(r, fontname="helv", fontsize=8.2)
                    pg.insert_text((lx + 22, y + 8), _shorter(d, wide - 30 - rw, 8.2), fontsize=8.2, fontname="helv", color=bimsheets.INK)
                    pg.insert_text((lx + wide - rw, y + 8), r, fontsize=8.2, fontname="helv", color=bimsheets.INK)
                    y += 10.5
                here.append(rest.pop(0))
                for i in g["lines"]:
                    if no not in where.setdefault(i, []):
                        where[i].append(no)
            if rest:
                pg.insert_text((lx, low - 48), "The rest is on the next sheet.", fontsize=7.6, fontname="helv", color=bimsheets.SOFT)
            sh = pg.new_shape()
            if far:
                far.draw(pg, sh, s, here, area, X, k)
            for _, r in rooms:
                if r["kind"] == "wall":
                    sh.draw_polyline([X(q) for q in r["plan"]["poly"]])
                    sh.finish(color=(.62, .66, .70), fill=(.86, .88, .90), width=.4, closePath=True)
            for g, color, dash in [] if far else sorted(here, key=lambda x: -sum(1 for k in x[0]["marks"] if k[0] == "area")):
                D = "[4 2] 0" if dash else None
                for z in g["marks"]:
                    if z[0] == "dot":
                        sh.draw_circle(X(z[1]), z[2])
                        sh.finish(color=color, fill=color, fill_opacity=.5, width=.9, dashes=D)
                    elif z[0] == "area":
                        sh.draw_polyline([X(q) for q in z[1]])
                        sh.finish(color=color, fill=color, fill_opacity=.34, width=.9, closePath=True, dashes=D)
                    else:
                        w = max(1.8, min(z[2] * k, 9))
                        if s["part"] == "walls":        # a door is not tinted by the wall it stands in
                            sh.draw_polyline([X(q) for q in z[1]])
                            sh.finish(color=(1, 1, 1), width=w + 1, closePath=False, lineCap=0)
                        sh.draw_polyline([X(q) for q in z[1]])
                        sh.finish(color=color, width=w, stroke_opacity=.6, closePath=False, lineCap=0, dashes=D)
            for i, r in rooms:
                if r["kind"] == "room" and s["part"] not in ("frame", "roof", "lot"):
                    P = r["plan"]["poly"]
                    c = _middle(P)
                    room = max(X(q)[0] for q in P) - min(X(q)[0] for q in P)
                    size = min(7.5, 7.5 * room * .92 / max(1, pymupdf.get_text_length(names[i], fontname="helv", fontsize=7.5)))
                    if names[i] and size >= 3.4:
                        bimsheets._text_mid(sh, X(c), names[i], size, (.25, .29, .33))
            sh.commit()
            bimsheets._bar(pg, area, k, 1)
            more += 1
    return doc, where, titles


def _middle(P):
    """Where a room's name goes: its center, or for a room with a bend the point farthest from its walls."""
    a = x = y = 0
    for (x0, y0), (x1, y1) in zip(P, P[1:] + P[:1]):
        c = x0 * y1 - x1 * y0
        a, x, y = a + c, x + (x0 + x1) * c, y + (y0 + y1) * c
    c = (x / 3 / a, y / 3 / a) if abs(a) > 1e-6 else P[0]
    far = lambda q: min(_off(q, u, v) for u, v in zip(P, P[1:] + P[:1])) if _inside(q, P) else 0
    lo, hi = [min(q[j] for q in P) for j in (0, 1)], [max(q[j] for q in P) for j in (0, 1)]
    if far(c) > .3 * min(hi[0] - lo[0], hi[1] - lo[1]):
        return c
    grid = [(lo[0] + (hi[0] - lo[0]) * (i + .5) / 16, lo[1] + (hi[1] - lo[1]) * (j + .5) / 16) for i in range(16) for j in range(16)]
    return max(grid, key=lambda q: (round(far(q), 1), -math.dist(q, c)))


def _off(q, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    f = max(0, min(1, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / (dx * dx + dy * dy or 1)))
    return math.dist(q, (a[0] + f * dx, a[1] + f * dy))


def _inside(q, P):
    got = False
    for a, b in zip(P, P[1:] + P[:1]):
        if (a[1] > q[1]) != (b[1] > q[1]) and q[0] < a[0] + (q[1] - a[1]) / (b[1] - a[1]) * (b[0] - a[0]):
            got = not got
    return got
