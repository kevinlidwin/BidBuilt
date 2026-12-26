"""Retaining walls the way a civil plan gives them: heights along the wall. A drawn line of retaining wall gets the top of the wall
and the ground in front of it at any number of distances, and is built in level pieces that step with them, each with its foot in
the ground. What goes on behind it is measured with it: the bank dug out, the earth put back, the drain and its outlets.

A piece carries "hold": {"low": feet of it under the ground in front, "work": "cut" (dug into a bank) or "fill" (new earth is
placed behind it), "slope": how far the bank is cut back for each foot of height, "drain": true, "design": true}. The first piece
of a line also keeps what was typed: {"rows": [[distance, top, ground]], "path": the line it was typed for, "zero": the height
of the wall's level in the plan's own heights, "bury": the least it goes into the ground, "rail": a railing type}."""
import math

COURSE = 2 / 3          # built in courses of 8 in
STEP = 8.0              # longest piece between two steps, ft
OUTLET = 50.0           # a drain outlet for each of these feet of wall, a BidLine assumption
WORK = {"cut": "Cut into the bank", "fill": "New earth behind it"}
# wall quotes and the wall window know these systems by other names
SYSTEM = {"SRW-WALL": "SRW / Geogrid (MSE)"}
HIGH = 4.0              # holding more than about this usually takes an engineer's sealed design


def _codes(t):
    return {c[0] for c in t.get("cost") or []}


def back(t, h):
    """(width dug or filled behind the face's far side, depth under the foot, cubic feet a foot of wall already prices as fill), for
    a wall h ft tall. BidLine assumptions: a segmental wall's grid reaches 0.7 of its height and 4 ft at least; the others get
    2 ft to work in, a block wall past the heel of its footing."""
    c = _codes(t)
    if "SRW-WALL" in c:
        return max(4.0, .7 * h), .5, 5.66 * h + 1        # its price holds stone and select fill, 0.21 CY for each SF of face
    if "CONC-FTG" in c:
        return 4.0, 1.0, 4.0
    return 2.0, .5, 0.0


def clean(e, o, _f, _pt, error):
    h = e.get("hold")
    if not isinstance(h, dict):
        return
    out = {}
    if h.get("low") not in (None, ""):
        out["low"] = _f(h["low"], "What stands in the ground", 0, 60)
    if h.get("work") in WORK:
        out["work"] = h["work"]
        out["slope"] = _f(h.get("slope") if h.get("slope") not in (None, "") else 1, "How far the bank is cut back", 0, 4)
    for k in ("drain", "design"):
        if h.get(k):
            out[k] = True
    if h.get("rows") and h.get("path"):
        out["rows"] = rows_of(h["rows"], _f, error)
        out["path"] = [_pt(p, "The wall") for p in list(h["path"])[:400]]
        out["zero"] = _f(h.get("zero") or 0, "The floor's height", -20000, 40000)
        out["bury"] = _f(h.get("bury") or 0, "The depth in the ground", 0, 30)
        if h.get("rail"):
            out["rail"] = str(h["rail"])[:60]
    if out:
        o["hold"] = out


def rows_of(rows, _f, error):
    out = []
    for r in list(rows)[:200]:
        if not isinstance(r, (list, tuple)) or len(r) < 3:
            raise error("Each row needs a distance, the top of the wall and the ground in front.")
        out.append([_f(r[0], "A distance along the wall", 0, 100000), _f(r[1], "The top of the wall", -20000, 40000), _f(r[2], "The ground in front", -20000, 40000)])
    out.sort(key=lambda r: r[0])                      # two rows at one distance are a step there: they stay as typed
    return out


def chains(els, T, res=None):
    """The retaining walls of a model as lines: walls of one type on one level whose ends meet. [{"ids", "path", "type", "level"}]"""
    ws = [e for e in els if e["kind"] == "wall" and T[e["type"]].get("retain") and not e.get("phase") and (res is None or e["id"] in res)]
    left, out = {e["id"]: e for e in ws}, []
    ends = {}
    key = lambda e, p: (e["type"], e["level"], round(p[0] / .05), round(p[1] / .05))

    def near(e, p):
        k = key(e, p)
        return [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in ends.get((k[0], k[1], k[2] + dx, k[3] + dy), ()) if i in left]
    for e in ws:
        for p in (e["a"], e["b"]):
            ends.setdefault(key(e, p), []).append(e["id"])
    order = sorted(ws, key=lambda e: min(len(set(near(e, e["a"])) - {e["id"]}), len(set(near(e, e["b"])) - {e["id"]})) if e["id"] in left else 9)
    for e in order:
        if e["id"] not in left:
            continue
        del left[e["id"]]
        ids, path = [e["id"]], [tuple(e["a"]), tuple(e["b"])]
        at = {x["id"]: x for x in ws}
        for tail in (True, False):
            while True:
                p = path[-1] if tail else path[0]
                n = near(e, p)
                if len(n) != 1:                       # its end, or a place where three walls meet
                    break
                x = at[n[0]]
                del left[n[0]]
                q = tuple(x["b"] if math.dist(x["a"], p) <= math.dist(x["b"], p) else x["a"])
                if tail:
                    path.append(q)
                    ids.append(x["id"])
                else:
                    path.insert(0, q)
                    ids.insert(0, x["id"])
        out.append({"ids": ids, "path": path, "type": e["type"], "level": e["level"]})
    return out


def corners(path):
    """The line without the points where it goes straight on."""
    P = [path[0]]
    for i in range(1, len(path) - 1):
        a, b, c = P[-1], path[i], path[i + 1]
        if abs((b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])) > .002 * max(1, math.dist(a, b) * math.dist(b, c)) or math.dist(b, c) < 1e-6:
            P.append(b)
    return P + [path[-1]]


def _at(rows, d, k, after):
    """Height k (1 top, 2 ground) at distance d; at a step, the one before it or after it."""
    if d <= rows[0][0] and not (after and len(rows) > 1 and rows[1][0] <= d):
        return rows[0][k]
    for a, b in zip(rows, rows[1:]):
        if a[0] <= d <= b[0] and b[0] > a[0] and (d < b[0] or not after) and (d > a[0] or after):
            return a[k] + (b[k] - a[k]) * (d - a[0]) / (b[0] - a[0])
    return rows[-1][k]


def pieces(path, rows, bury, error):
    """Level pieces of wall along a line: [{"a", "b", "foot", "tall", "held"}], heights as typed."""
    P = corners(path)
    D = [0.0]
    for a, b in zip(P, P[1:]):
        D.append(D[-1] + math.dist(a, b))
    if rows[-1][0] > D[-1] + .5:
        raise error(f"The wall is {D[-1]:,.1f} ft long, and a row lies {rows[-1][0]:,.1f} ft along it. Draw the wall longer, or correct the row.")

    def spot(d):
        i = max(j for j in range(len(P) - 1) if D[j] <= d + 1e-9)
        t = (d - D[i]) / (D[i + 1] - D[i] or 1)
        return [round(P[i][j] + (P[i + 1][j] - P[i][j]) * min(1, t), 3) for j in (0, 1)]
    cuts = sorted({round(min(x, D[-1]), 4) for x in D + [r[0] for r in rows]})
    out = []
    for a, b in zip(cuts, cuts[1:]):
        if b - a < .05:
            continue
        ta, tb, ga, gb = _at(rows, a, 1, True), _at(rows, b, 1, False), _at(rows, a, 2, True), _at(rows, b, 2, False)
        n = 1 if abs(tb - ta) < .01 and abs(gb - ga) < .01 else math.ceil((b - a) / STEP - 1e-6)
        for k in range(n):
            f, g = k / n, (k + 1) / n
            top = max(ta + (tb - ta) * f, ta + (tb - ta) * g)
            low = min(ga + (gb - ga) * f, ga + (gb - ga) * g)
            held = top - low
            c, d = a + (b - a) * f, a + (b - a) * g
            if held <= 0:
                raise error(f"About {c:,.0f} ft along the wall its top is not above the ground in front of it. Check the heights there.")
            tall = math.ceil((held + max(bury, held / 10 - .07)) / COURSE - 1e-4) * COURSE      # a tenth of what it holds, to the nearest inch
            w = {"foot": round(top - tall, 4), "tall": round(tall, 4), "held": round(held, 4)}
            was = out[-1] if out else None
            if was and was["foot"] == w["foot"] and was["tall"] == w["tall"] and not any(abs(c - x) < .001 for x in D):
                was["to"], was["held"] = d, max(was["held"], w["held"])
            else:
                out.append({**w, "from": c, "to": d})
        if len(out) > 600:
            raise error("That makes more than 600 pieces of wall. Do it in two walls.")
    for w in out:
        w["a"], w["b"] = spot(w["from"]), spot(w["to"])
    return out


def railing(walls, held, rail, level, holds):
    """Railings on the pieces that hold more than 30 in, one for each unbroken stretch: ([railing objects], length)."""
    out, line, total = [], [], 0.0
    for i, w in enumerate(walls + [None]) if rail else ():
        if line and (w is None or held[i] <= 2.5 or math.dist(line[-1]["b"], w["a"]) > .02):
            tops = [x["base"] + x["height"] for x in line]
            shut = len(line) > 2 and math.dist(line[0]["a"], line[-1]["b"]) < .02
            ends = (max(tops[0], tops[-1]),) * 2 if shut else (tops[0], tops[-1])
            out.append({"kind": "railing", "type": rail, "level": level, "path": [line[0]["a"]] + [x["b"] for x in line], "rise": [round(h, 3) for h in (ends[0], *map(max, tops, tops[1:]), ends[1])], "holds": holds})
            total += sum(math.dist(x["a"], x["b"]) for x in line)
            line = []
        if w is not None and held[i] > 2.5:
            line.append(w)
    return out, total


def buried(e, h):
    """How much of a wall h ft tall stands in the ground in front of it."""
    low = (e.get("hold") or {}).get("low")
    return min(COURSE if low is None else low, h)


def start(line, els, res, land=None):
    """What the window shows first for a line of wall: what was typed for it, or its present heights."""
    at = {e["id"]: e for e in els}
    E = [at[i] for i in line["ids"]]
    P = corners(line["path"])
    for e in E:
        h = e.get("hold") or {}
        if h.get("rows"):
            Q = [tuple(p) for p in h["path"]]
            same = [abs(sum(math.dist(a, b) for a, b in zip(X, X[1:]))) for X in (P, Q)]
            if len(Q) == len(P) and (max(math.dist(a, b) for a, b in zip(P, Q)) < .1 or max(math.dist(a, b) for a, b in zip(P[::-1], Q)) < .1) and abs(same[0] - same[1]) < .1:
                return {**{k: h.get(k) for k in ("rows", "zero", "bury", "rail", "work", "slope", "drain", "design")}, "path": h["path"]}
    rows, d = [], 0.0
    for e in E:
        L, z = math.dist(e["a"], e["b"]), res[e["id"]]["z"]
        way = [e["a"], e["b"]]
        if math.dist(way[0], line["path"][len(rows) // 2]) > math.dist(way[1], line["path"][len(rows) // 2]):
            way.reverse()
        u = [(way[1][1] - way[0][1]) / (L or 1), (way[0][0] - way[1][0]) / (L or 1)]
        known = (e.get("hold") or {}).get("low") is not None      # else the lower side of the drawn ground, 2 ft off the wall
        for p, x in zip(way, (d, d + L)):
            g = min((h for s in (-2, 2) for h in [land(p[0] + u[0] * s, p[1] + u[1] * s)] if h is not None), default=None) if land and not known else None
            foot = z[0] + buried(e, z[1] - z[0])
            rows.append([round(x, 2), round(z[1], 2), round(min(foot if g is None else g, z[1] - .5), 2)])
        d += L
    keep = [r for i, r in enumerate(rows) if i in (0, len(rows) - 1) or not (rows[i - 1][1:] == r[1:] == rows[i + 1][1:])]
    out = []
    for r in keep:
        if not out or out[-1] != r:
            out.append(r)
    h = E[0].get("hold") or {}
    return {"rows": out, "zero": None, "bury": None, "rail": None, **{k: h.get(k) for k in ("work", "slope", "drain", "design")}, "path": [list(p) for p in P]}


def least(t):
    """The least depth in the ground to start from: a course, and 2 ft for a wall on a concrete footing."""
    return 2.0 if "CONC-FTG" in _codes(t) else round(COURSE, 3)


def build(line, els, T, typ, rows, path, zero, bury, rail, work, slope, drain, design, error):
    """The walls and railings of a line from its heights: (objects to add, ids to take out, report)."""
    at = {e["id"]: e for e in els}
    pcs = pieces([tuple(p) for p in path], rows, bury, error)
    if not pcs:
        raise error("The wall has no length.")
    same = {"drain": True} if drain else {}
    if design:
        same["design"] = True
    if work:
        same.update(work=work, slope=slope)
    holds = next((at[i]["holds"] for i in line["ids"] if at[i].get("holds")), None)
    out = []
    for w in pcs:
        out.append({"kind": "wall", "type": typ, "level": line["level"], "a": w["a"], "b": w["b"], "base": round(w["foot"] - zero, 3), "height": round(w["tall"], 3),
                    "hold": {"low": round(w["tall"] - w["held"], 3), **same}, **({"holds": holds} if holds else {})})
    out[0]["hold"].update(rows=rows, path=[list(p) for p in corners([tuple(p) for p in path])], zero=zero, bury=bury, **({"rail": rail} if rail else {}))
    rs, long = railing(out, [w["held"] for w in pcs], rail, line["level"], holds or "wall")
    drop = line["ids"] + [e["id"] for e in els if e["kind"] == "railing" and e.get("holds") and all(_off(p, line["path"]) < .1 for p in e["path"])]
    L = [math.dist(w["a"], w["b"]) for w in pcs]
    rep = {"pieces": len(out), "length": round(sum(L), 2), "face": round(sum(n * w["tall"] for n, w in zip(L, pcs)), 1), "seen": round(sum(n * w["held"] for n, w in zip(L, pcs)), 1), "high": round(max(w["held"] for w in pcs), 2), "railing": round(long, 1)}
    return out + rs, drop, rep


def _off(p, path):
    return min(_seg(p, a, b) for a, b in zip(path, path[1:]))


def _seg(p, a, b):
    d = [b[0] - a[0], b[1] - a[1]]
    n = d[0] ** 2 + d[1] ** 2
    t = max(0, min(1, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / n)) if n else 0
    return math.dist(p, (a[0] + d[0] * t, a[1] + d[1] * t))


def settle(els, res, T):
    """Measures the work behind the walls: q["dig"] and q["refill"] in cubic feet, q["drain"] in feet; outlets and the design go
    on the first piece of each line."""
    if not any(e.get("hold") for e in els):
        return
    at = {e["id"]: e for e in els}
    for c in chains(els, T, res):
        L = 0.0
        for i in c["ids"]:
            e, r = at[i], res[i]
            h = e.get("hold") or {}
            if r.get("ph") or not h:
                continue
            q, t = r["q"], T[e["type"]]
            tall, run, thick = r["z"][1] - r["z"][0], q["length"], t["thick"] / 12
            wide, under, own = back(t, tall)
            if h.get("work") == "cut":
                deep = tall + under
                dig = (thick + wide) * deep + h.get("slope", 1) * deep ** 2 / 2
                q["dig"] = round(dig * run, 2)
                q["refill"] = round(max(0, dig - thick * tall - own) * run, 2)
            elif h.get("work") == "fill":
                q["refill"] = round(max(0, wide * tall - own) * run, 2)
            if h.get("drain"):
                q["drain"] = run
                L += run
        first = next((res[i] for i in c["ids"] if not res[i].get("ph")), None)
        if first is None:
            continue
        if L:
            first["q"]["outlets"] = max(1, math.ceil(L / OUTLET - 1e-6))
        if any((at[i].get("hold") or {}).get("design") for i in c["ids"]):
            first["q"]["design"] = 1


def lines(e, t, q, add):
    """Price lines for the work behind a piece of wall: add(code, quantity, how)."""
    add("WALL-EXC", q.get("dig", 0) / 27, "the bank dug out behind it, down to the underside of its base")
    add("WALL-BACKFILL", q.get("refill", 0) / 27, "earth put back behind it, less the wall and the fill its own price holds")
    add("UNDERDRAIN-6", q.get("drain", 0), "a drain along its foot")
    add("SRW-OUTLET" if "SRW-WALL" in _codes(t) else "WALL-WEEP", q.get("outlets", 0), f"a drain outlet every {OUTLET:g} ft")
    add("WALL-DESIGN", q.get("design", 0), "one design for each line of wall")


def drawn(model, sol, T):
    """The retaining walls of a model, one row for each line of wall:
    [{"id", "type", "name", "length", "face", "seen", "avg", "high", "low", "work", "drain", "design"}]"""
    at, res, out = {e["id"]: e for e in model["els"]}, sol["els"], []
    lines_ = chains(model["els"], T, res)
    place = {e["id"]: i for i, e in enumerate(model["els"])}
    for n, c in enumerate(sorted(lines_, key=lambda c: min(place[i] for i in c["ids"])), 1):
        L = face = seen = high = low = 0.0
        for i in c["ids"]:
            tall, run = res[i]["z"][1] - res[i]["z"][0], res[i]["q"]["length"]
            b = buried(at[i], tall)
            L, face, seen, high, low = L + run, face + run * tall, seen + run * (tall - b), max(high, tall - b), low + run * b
        hs = [at[i].get("hold") or {} for i in c["ids"]]
        out.append({"id": f"RW-{n}", "ids": c["ids"], "type": c["type"], "name": T[c["type"]]["name"], "length": round(L, 1), "face": round(face, 1), "seen": round(seen, 1), "avg": round(seen / L, 2) if L else 0,
                    "high": round(high, 2), "low": round(low / L, 2) if L else 0, "work": next((h["work"] for h in hs if h.get("work")), None), "drain": any(h.get("drain") for h in hs), "design": any(h.get("design") for h in hs)})
    return out


def schedule(model, sol, T):
    """One row for each line of retaining wall, as on the sheet that shows them unrolled; None without any."""
    rows, lv, at = [], {l["id"]: l["name"] for l in model["levels"]}, {e["id"]: e for e in model["els"]}
    for w in drawn(model, sol, T):
        q = lambda k: round(sum(sol["els"][i]["q"].get(k) or 0 for i in w["ids"]) / 27, 2) or None
        rows.append({"id": w["ids"][0], "mark": w["id"], "type": w["name"], "level": lv.get(at[w["ids"][0]]["level"], ""),
                     "vals": [w["length"], w["face"], w["seen"], w["high"], q("dig"), q("refill"), w["length"] if w["drain"] else None]})
    if not rows:
        return None
    return {"kind": "retain", "title": "Retaining walls", "cols": ["Length, ft", "Face SF", "SF above ground", "Holds at most, ft", "Dug out CY", "Backfill CY", "Drain, ft"], "fin": [], "rows": rows,
            "total": [None if j == 3 or not any(r["vals"][j] for r in rows) else round(sum(r["vals"][j] or 0 for r in rows), 2) for j in range(7)]}


def reading(model, sol, T, when=""):
    """The model's retaining walls as a plan reading, for the retaining wall window; None when it has none."""
    ws, asks = [], []
    for w in drawn(model, sol, T):
        system = next((SYSTEM[c] for c in _codes(T[w["type"]]) if c in SYSTEM), None)
        if not system:
            asks.append({"subject": f"{w['id']}: wall system", "question": f"{w['id']} is drawn as: {w['name']}. The wall window has no prices of its own for that system, so pick the closest one there, or keep the price of the building model.", "sheet": "Building model"})
        how = "measured in the building model"
        ws.append({"id": w["id"], "sheets": ["Building model"], "also": {}, "type": system, "location": None, "length": w["length"], "face": w["face"], "avg_ht": w["avg"], "max_ht": w["high"], "cond": {"cut": "Cut", "fill": "Fill"}.get(w["work"]), "lagging": None,
                   "rail": "No", "shoring_lf": None, "clear_w": None, "trees": None, "pave_sf": None, "profile": [], "embed_ft": w["low"] or None, "confidence": "high" if system and w["work"] else "medium",
                   "basis": {"length": how, "avg_ht": how + ", from the ground in front to the top", "max_ht": how}})
        if not w["work"]:
            asks.append({"subject": f"{w['id']}: cut or fill", "question": f"Is {w['id']} cut into the bank, or is new earth placed behind it? Select the wall in the building model, Heights and work behind it.", "sheet": "Building model"})
    if not ws:
        return None
    return {"source": "Building model", "read_at": when, "documents": [], "project": {}, "walls": ws, "scope": [], "geotech": [], "soil": [], "inputs": [], "questions": asks, "pavers": []}


def handed(p):
    """The walls a project's estimate windows start from: those read from its plans, else those drawn in its building model."""
    read, own = p.get("walls"), (p.get("bim") or {}).get("walls")
    if not own or (read or {}).get("walls"):
        return read
    return {**own, **{k: (read or {}).get(k) or own.get(k) for k in ("documents", "project", "scope", "geotech", "soil", "inputs", "pavers")}, "questions": own["questions"] + ((read or {}).get("questions") or [])}


def missing(model, T, rows):
    """What a job with retaining walls usually has and the model does not price yet: [what, where to add it]."""
    els = [e for e in model["els"] if not e.get("phase")]
    cs = chains(els, T)
    if not cs:
        return []
    at, have, where = {e["id"]: e for e in els}, {r["code"] for r in rows}, "Select the wall, Heights and work behind it"
    hs = [[at[i].get("hold") or {} for i in c["ids"]] for c in cs]
    high = [max((at[i].get("height") or 0) - buried(at[i], at[i].get("height") or 0) for i in c["ids"]) for c in cs]
    out = []
    if not all(any(h.get("work") for h in x) for x in hs):
        out.append(["Digging and backfill behind the retaining walls", where])
    if not all(any(h.get("drain") for h in x) for x in hs):
        out.append(["A drain behind the retaining walls", where])
    if any(b > HIGH and not any(h.get("design") for h in x) for b, x in zip(high, hs)) and "WALL-DESIGN" not in have:
        out.append(["A sealed design for the retaining walls that hold more than 4 ft", where])
    if any(b > 2.5 for b in high) and not any(e["kind"] == "railing" and not e.get("stair") for e in els):
        out.append(["A railing or fence where the walls hold more than 30 in", where])
    return out


# ---------------------------------------------------------------- the sheet: every line of wall unrolled along its length
def _faces(line, at, res):
    """The pieces of a line in order, with where each starts and ends along it, its top and foot, the ground in front and the
    height the drawing's zero has in the plan's own heights."""
    out, d, up = [], 0.0, 0.0
    first = next((at[i]["hold"] for i in line["ids"] if (at[i].get("hold") or {}).get("rows")), None)
    for i in line["ids"]:
        z, run = res[i]["z"], res[i]["q"]["length"]
        out.append({"from": d, "to": d + run, "top": z[1], "foot": z[0], "low": z[0] + buried(at[i], z[1] - z[0])})
        d += run
    P = line["path"]
    turned = bool(first) and math.dist(first["path"][0], P[0]) > .1 and math.dist(first["path"][-1], P[0]) < .1
    if turned:                                  # distances run from the end the heights were typed from
        out = [{**w, "from": d - w["to"], "to": d - w["from"]} for w in out[::-1]]
        P = P[::-1]
    if first and first.get("zero") is not None:
        up = first["zero"]
    turns, s = [], 0.0
    C = corners(P)
    for a, b in zip(C, C[1:-1]):
        s += math.dist(a, b)
        turns.append(s)
    return out, d, up, turns


def station(d):
    return f"{int(round(d, 1) // 100)}+{round(d, 1) % 100:04.1f}"


def pages(B, doc, size, no, project, m, sol, T):
    """A sheet for every three lines of wall: each unrolled, with its steps, the ground in front and the heights at its steps.
    Answers with how many sheets it made."""
    at, lev = {e["id"]: e for e in m["els"]}, {l["id"]: l["elev"] for l in m["levels"]}
    by = {frozenset(c["ids"]): c for c in chains(m["els"], T, sol["els"])}
    rows = drawn(m, sol, T)
    W, H = B.SIZES.get(size, B.SIZES["tabloid"])
    k, made = W / 1224, 0
    for n in range(0, len(rows), 3):
        part = [(w, *_faces(by[frozenset(w["ids"])], at, sol["els"])) for w in rows[n:n + 3]]
        room, left, right = (H - 150 * k) / len(part), 96 * k, W - 60 * k
        long = max(x[2] for x in part)
        tall = max(max(f["top"] for f in x[1]) - min(f["foot"] for f in x[1]) for x in part)
        s = next(((v, t) for v, t in B.SCALES if long * v * 72 <= right - left and tall * v * 72 <= room - 118 * k), B.SCALES[-1])
        p = min(s[0] * 72, (right - left) / long, (room - 118 * k) / tall)
        pg, _, k = B._sheet(doc, size, "Retaining walls, unrolled", no + made, 0, project, s[1] if abs(p - s[0] * 72) < 1e-6 else "Not to scale")
        made += 1
        sh, words = pg.new_shape(), []
        for j, (w, F, L, up, turns) in enumerate(part):
            y0 = 44 * k + j * room
            up -= lev[at[w["ids"][0]]["level"]] if up else 0
            top, foot = max(f["top"] for f in F), min(f["foot"] for f in F)
            base = y0 + 52 * k + (top - foot) * p
            X, Y = (lambda d: left + d * p), (lambda z, b=base, f=foot: b - (z - f) * p)
            col = tuple(int(T[w["type"]]["color"][c:c + 2], 16) / 255 for c in (1, 3, 5))
            words.append(((left, y0 + 8 * k), f"{w['id']}  {w['name']}", 9 * k, "hebo", B.INK, 0))
            more = [f"{w['length']:,.0f} ft long", f"{w['face']:,.0f} SF of face", f"{w['seen']:,.0f} SF above the ground in front", f"holds {w['high']:.1f} ft at most"] + ([WORK[w["work"]].lower()] if w["work"] else []) + (["drain along its foot"] if w["drain"] else [])
            words.append(((left, y0 + 20 * k), ", ".join(more), 7.5 * k, "helv", B.SOFT, 0))
            for f in F:
                sh.draw_rect((X(f["from"]), Y(f["top"]), X(f["to"]), Y(f["foot"])))
                sh.finish(color=B.INK, fill=col, fill_opacity=.35, width=.8 * k)
            for a, b in zip(F, F[1:] + [None]):   # the ground in front, under which the wall is buried
                sh.draw_line((X(a["from"]), Y(a["low"])), (X(a["to"]), Y(a["low"])))
                if b:
                    sh.draw_line((X(a["to"]), Y(a["low"])), (X(b["from"]), Y(b["low"])))
            sh.finish(color=B.INK, width=1.3 * k, dashes=f"[{6 * k} {3 * k}] 0", closePath=False)
            for d in turns:
                sh.draw_line((X(d), Y(top) - 8 * k), (X(d), base + 4 * k))
                words.append(((X(d), Y(top) - 11 * k), "corner", 6 * k, "helv", B.SOFT, 1))
            if turns:
                sh.finish(color=B.SOFT, width=.6 * k, dashes=f"[{8 * k} {2 * k} {2 * k} {2 * k}] 0")
            last = -1e9
            for lab, dy in (("Along the wall", 14), ("Top of the wall", 25), ("Ground in front", 36), ("Foot of the wall", 47)):
                words.append(((left - 8 * k, base + dy * k), lab, 6.5 * k, "helv", B.SOFT, 2))
            for i, f in enumerate(F):             # heights at each step, as many as there is room for
                x = X(f["from"])
                if x - last < 34 * k or i and i < len(F) - 1 and X(L) - x < 34 * k:
                    continue
                last = x
                sh.draw_line((x, base), (x, base + 5 * k))
                for v, dy in ((station(f["from"]), 14), (f"{f['top'] + up:.2f}", 25), (f"{f['low'] + up:.2f}", 36), (f"{f['foot'] + up:.2f}", 47)):
                    words.append(((x, base + dy * k), v, 6.5 * k, "helv", B.INK, 0))
            sh.draw_line((X(L), base), (X(L), base + 5 * k))
            sh.finish(color=B.INK, width=.6 * k)
            if X(L) - last > 34 * k:
                words.append(((X(L), base + 14 * k), station(L), 6.5 * k, "helv", B.INK, 0))
        sh.commit()
        import pymupdf
        for (x, y), t, fs, font, c, how in words:
            wide = pymupdf.get_text_length(t, font, fs) if how else 0
            pg.insert_text((x - wide * (.5 if how == 1 else 1 if how == 2 else 0), y), t, fontsize=fs, fontname=font, color=c)
        note = "The dashed line is the ground in front. Each piece is level; the numbers under a step are those of the piece that starts there."
        pg.insert_text((left, H - 92 * k), note, fontsize=6.5 * k, fontname="helv", color=B.SOFT)
    return made
