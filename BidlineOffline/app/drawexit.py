"""Exits and occupants for a building made in the modeler: people by floor area, the outside doors and stairs each
floor leaves by, and the walk to an outside door from every floor, down the stairs where there are any. Common model-code figures, a list to check and
not a code review."""
import math

import bimgeom as G
import drawwell
import fitout

# floor area for each person: IBC Table 1004.5 figures as commonly adopted, to confirm for the place
KINDS = [("gather", ("conference", "meeting", "training", "break", "lunch", "assembly", "multipurpose", "fellowship"), "Rooms where people gather", 15),
         ("chairs", ("sanctuary", "chapel", "worship", "auditorium", "theater"), "Seating, chairs without tables", 7),
         ("class", ("classroom",), "Classrooms", 20),
         ("care", ("daycare", "day care", "infant", "toddler", "preschool", "nursery"), "Child care rooms", 35),
         ("sport", ("gym", "fitness", "exercise", "locker"), "Exercise and locker rooms", 50),
         ("sleep", ("guest room", "guestroom", "bedroom", "sleeping"), "Sleeping rooms", 200),
         ("sales", ("sales", "retail", "showroom"), "Sales floor", 60),
         ("warehouse", ("warehouse",), "Warehouse", 500),
         ("back", ("storage", "stock", "mechanical", "electrical", "janitor", "utility", "receiving"), "Storage and equipment rooms", 300)]
MAIN = {"business": ("Offices, halls and the rest of the floor", 150), "sales": ("Sales floor and the rest of the floor", 60), "warehouse": ("Warehouse and the rest of the floor", 500), "sleep": ("Sleeping rooms and the rest of the floor", 200)}
TRAVEL = {"business": (200, 300), "sales": (200, 250), "warehouse": (200, 250), "sleep": (200, 250)}
SLEEP_ONE = 10                                                        # people a floor of sleeping rooms may have with one way out
DOOR_IN, STAIR_IN = .2, .3                                             # inches of clear width for each person
LOSS = 2 / 12                                                         # what stops and hardware take from a leaf, BidLine's round figure


def kind_of(name):
    n = (name or "").lower()
    return next((k for k, words, _, _ in KINDS if any(w in n for w in words)), None)


def needed(people, main=""):
    return 1 if people <= (SLEEP_ONE if main == "sleep" else fitout.ONE_EXIT) else 2 if people <= 500 else 3 if people <= 1000 else 4


def has(B):
    return B.m.get("use") != "house" and bool(B.ext) and any(r["kind"] == "room" for r in B.R.values())


def ends(r):
    """Where a stair is stepped onto below and above: [(x, y), (x, y)], each a pace clear of the steps."""
    a = (r.get("plan") or {}).get("arrow") or []
    if len(a) < 2:
        return None
    out = []
    for p, q in ((a[0], a[1]), (a[-1], a[-2])):
        L = math.dist(p, q) or 1
        out.append((p[0] + (p[0] - q[0]) / L * 1.3, p[1] + (p[1] - q[1]) / L * 1.3))
    return out


def lower(B, i):
    """The place among the floors of the one a stair starts from. A stair drawn down from a deck is kept on the floor of the deck."""
    ids = [l["id"] for l in B.floors]
    at, z = B.E[i]["level"], B.R[i]["z"][0]
    if at in ids and B.floors[ids.index(at)]["elev"] - z > 3:
        return min(range(len(ids)), key=lambda j: abs(B.floors[j]["elev"] - z))
    return ids.index(at) if at in ids else None


def decks(B, l):
    """The outlines of the floor outside the walls that people walk on: a gallery or a deck on this level."""
    b = B.box_on(l)
    return [r["plan"]["poly"] for r in B.R.values() if r["kind"] == "floor" and r["level"] == l["id"] and r["plan"].get("poly") and abs(r["z"][1] - l["elev"]) < 1
            and any(p[0] < b[0] - 1 or p[0] > b[2] + 1 or p[1] < b[1] - 1 or p[1] > b[3] + 1 for p in r["plan"]["poly"])]


def shut(names):
    """The rooms no way leads from, those of one name in one line."""
    return [nm if names.count(nm) == 1 else f"{nm} ({names.count(nm)} rooms)" for nm in dict.fromkeys(names)]


def out_of(B, l, p):
    """Is a point clear of the walls on a floor?"""
    return not any(G.inside(p, q["poly"]) for q in B.sol["shells"] if q["level"] == l["id"])


def walks(B, levels, grade, stairs):
    """{level id: the farthest walk from it to an outside door, with "steps": what of it is on stairs and floors below}. The walk of a
    floor left by stairs goes to the stair's end, along its slope, and on from its other end."""
    E = B.E
    x0, y0, x1, y1 = B.box
    if (x1 - x0) * (y1 - y0) >= 60000:                                # the walk is found on a 6 in grid
        return {}
    ids = [l["id"] for l in B.floors]
    g = ids.index(grade)
    out = {}

    def sub(l):
        keep = {i for i, _ in B.on(l)} | {i for i, e in E.items() if e["kind"] == "room" and e["level"] == l["id"]}
        return {**B.m, "els": [e for e in B.m["els"] if e["id"] in keep and e["kind"] not in ("stair", "railing")]}
    at = {}                                                           # (level, stair): what is left to walk from the stair's end there
    for j in [g, *range(g + 1, len(ids)), *range(g - 1, -1, -1)]:
        l = B.floors[j]
        mine = [(i, r, ends(r), 1 if lower(B, i) == j - 1 else 0) for i, r in stairs if lower(B, i) in (j, j - 1) and ends(r)]   # 1: this floor is the stair's upper end
        ways = None
        if j != g:
            toward = 1 if j > g else 0
            ways = [{"id": i, "c": e[up], "more": at[(ids[j - 1 if j > g else j + 1], i)] + drawwell.walk(r), "w": r["q"]["width"], "room": ""}
                    for i, r, e, up in mine if up == toward and at.get((ids[j - 1 if j > g else j + 1], i)) is not None]
            if not ways:
                continue
        try:
            holes = [h for i, r in B.R.items() if r["kind"] == "floor" and r["level"] == l["id"] for h in (r["plan"].get("holes") or [])] if j != g else []
            w = fitout.egress(sub(l), ways=ways, holes=holes, ask=[e[up] for i, r, e, up in mine], more=decks(B, l) if j != g else ())
        except Exception:                                             # a floor too odd for the grid keeps its other checks
            continue
        if w and w.get("path"):
            for (i, r, e, up), d in zip(mine, w["asked"]):
                at[(l["id"], i)] = 0.0 if j == g and out_of(B, l, e[up]) else d      # a stair outside ends in the open
            out[l["id"]] = {k: w[k] for k in ("far", "path", "apart", "diag", "lost")} | {"steps": w["end"]}
    return out


def study(B):
    """What the sheet says, as plain data: {main, sprinklers, levels: [{level, rows, people, exits, need, grade}], total, walk, checks}."""
    E, T = B.E, B.T
    rooms = {l["id"]: [(E[i].get("name") or "Room", r["q"].get("area") or 0) for i, r in B.rooms(l)] for l in B.floors}
    by = {}
    for rs in rooms.values():
        for nm, a in rs:
            k = kind_of(nm)
            by[k] = by.get(k, 0) + a
    main = "warehouse" if by.get("warehouse", 0) > by.get(None, 0) else "sales" if by.get("sales", 0) > by.get(None, 0) else "sleep" if by.get("sleep", 0) > by.get(None, 0) else "business"
    spr = any(str(e.get("type", "")).startswith("I-HEAD") for e in B.m["els"])
    stairs = [(i, r) for i, r in B.R.items() if r["kind"] == "stair"]
    levels, grade = [], B.main[0]["id"] if B.main else B.floors[0]["id"]
    for j, l in enumerate(B.floors):
        slab = sum(r["q"].get("area") or 0 for i, r in B.R.items() if r["kind"] == "floor" and r["level"] == l["id"])
        inside = sum(a for _, a in rooms[l["id"]])
        if not inside:
            continue
        gross = max(slab, inside)
        rows, rest = [], gross
        for k, _, label, f in KINDS:
            if k == main:
                continue
            a = sum(x for nm, x in rooms[l["id"]] if kind_of(nm) == k)
            if a > 0:
                rows.append([label, a, f, math.ceil(a / f)])
                rest -= a
        label, f = MAIN[main]
        rows.insert(0, [label, rest, f, math.ceil(rest / f)])
        ex = []
        if l["id"] == grade:
            for i, r in B.on(l):
                if r["kind"] == "door" and T[r["type"]].get("leaf") and T[E[E[i]["host"]]["type"]].get("ext"):
                    w = T[r["type"]]["w"]
                    clear = round((w - LOSS * T[r["type"]]["leaf"]) * 12)
                    ex.append({"id": i, "what": "door", "c": tuple(r["plan"]["c"]), "clear": clear, "serves": int(clear / DOOR_IN)})
            ex.sort(key=lambda e: (e["c"][1], e["c"][0]))
        else:
            low = j - 1 if l["elev"] > B.grade + 1 and j else j
            for i, r in stairs:
                if lower(B, i) == low:
                    w = E[i].get("w") or T[r["type"]].get("w") or 3
                    b = r.get("box") or r["plan"].get("box")
                    c = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) if b else tuple(E[i].get("p") or E[i].get("a") or (0, 0))
                    ex.append({"id": i, "what": "stair", "out": out_of(B, l, c), "c": c, "clear": round(w * 12), "serves": int(w * 12 / STAIR_IN)})
        people = sum(r[3] for r in rows)
        levels.append({"level": l, "rows": rows, "people": people, "exits": ex, "need": needed(people, main), "grade": l["id"] == grade, "sf": gross})
    total = sum(v["people"] for v in levels)
    g = next((v for v in levels if v["grade"]), None)
    far = walks(B, levels, grade, stairs) if g and g["exits"] else {}
    for v in levels:
        v["walk"] = far.get(v["level"]["id"])
    walk = g and g["walk"]
    out = []
    for v in levels:
        nm, n = v["level"]["name"], len(v["exits"])
        kind = "outside doors" if v["grade"] else "stairs"
        out.append([n >= v["need"], f"{nm}: {v['people']} people need {v['need']} {'way' if v['need'] == 1 else 'ways'} out; the model has {n} {kind if n != 1 else kind[:-1]}."])
        load = total - sum(q["people"] for q in levels if q["exits"] and not q["grade"] and all(e.get("out") for e in q["exits"])) if v["grade"] else v["people"]      # who comes down outside is out
        if n:
            cap = sum(e["serves"] for e in v["exits"])
            out.append([cap >= load, f"{nm}: the {kind} serve up to {cap} people by their width; {load} {'leave the building by them' if v['grade'] else 'are on this floor'}."])
    if walk:
        if g["need"] > 1 and len(g["exits"]) > 1:
            least = walk["diag"] / (3 if spr else 2)
            out.append([walk["apart"] >= least, f"{g['level']['name']}: the outside doors are {walk['apart']:.0f} ft apart; {least:.0f} ft is the least {'with' if spr else 'without'} sprinklers."])
        lim = TRAVEL[main][bool(spr)]
        out.append([walk["far"] <= lim, f"{g['level']['name']}: the farthest walk to an outside door is {walk['far']:.0f} ft; {lim} ft is the usual limit {'with' if spr else 'without'} sprinklers."])
        for v in levels:
            w = v["walk"]
            if w and not v["grade"]:
                out.append([w["far"] <= lim, f"{v['level']['name']}: the farthest walk to an outside door is {w['far']:.0f} ft, {w['steps']:.0f} ft of it on the stairs and beyond; {lim} ft is the usual limit {'with' if spr else 'without'} sprinklers."])
                out += [[False, f"{nm} on {v['level']['name']} cannot be left: no way leads from it to a stair."] for nm in shut(w["lost"])]
        out += [[False, f"{nm} cannot be left: no door leads from it toward an outside door."] for nm in shut(walk["lost"])]
    return {"main": main, "sprinklers": spr, "levels": levels, "total": total, "walk": walk, "checks": out}


NOTES = ["People are counted by floor area with common model-code figures (IBC Table 1004.5 as commonly adopted). The code in force where the building stands, and the use the designer gives each room, decide.",
         "An outside door counts for 0.2 in of clear width a person and a stair for 0.3 in. Clear width is the leaf less 2 in.",
         "The walk goes around walls and what stands on the floor. From another floor it goes to the nearest way down or up, along the slope of the stair and on to an outside door, as if no stair were enclosed. In a building with enclosed exit stairs the walk that counts ends at the stair's door.",
         "Exit signs, emergency lights, fire ratings of stairs and halls, and door hardware are not checked here.",
         "This sheet is a list to check, not a code review."]


def sheet(sh, B, S, info, l):
    import drawsheets as D
    k = sh.k
    x0, y0, x1, y1 = sh.area
    g = study(B)
    nw = 390 * k
    L = g["levels"]
    cols = min(len(L), 2) or 1
    rows_ = math.ceil(len(L) / cols) or 1
    cw, ch = (x1 - nw - x0) / cols, (y1 - y0) / rows_
    bx = B.box
    pad = [max(q) for q in zip(*(D.pads(B, v["level"], (7, 7, 7, 7)) for v in L))] if L else [7] * 4
    s, label = D.fit(bx[2] - bx[0] + pad[0] + pad[2], bx[3] - bx[1] + pad[1] + pad[3], cw - 20 * k, ch - 60 * k, S.get("plan_scale"))
    n = 0
    for j, v in enumerate(L):
        cx, cy = x0 + cw * (j % cols + .5), y0 + ch * (j // cols) + (ch - 44 * k) / 2
        X = D.View(sh, s, cx - (bx[0] - pad[0] + bx[2] + pad[2]) / 2 * s * 72, cy + (bx[1] - pad[1] + bx[3] + pad[3]) / 2 * s * 72)
        D.shell(sh, X, B, v["level"], walls="gray", tags=False)
        if v["walk"]:
            P = [X(p) for p in v["walk"]["path"]]
            sh.path(P, "heavy", dash="dash")
            sh.circle(P[0], 5 * k, "heavy", fill=D.WHITE)
            a, b = P[-2], P[-1]
            d = math.dist(a, b) or 1
            u = ((b[0] - a[0]) / d, (b[1] - a[1]) / d)
            sh.path([b, (b[0] - u[0] * 13 * k - u[1] * 6 * k, b[1] - u[1] * 13 * k + u[0] * 6 * k), (b[0] - u[0] * 13 * k + u[1] * 6 * k, b[1] - u[1] * 13 * k - u[0] * 6 * k)], "thin", fill=D.BLACK, close=True)
            p, q = max(zip(P, P[1:]), key=lambda t: math.dist(*t))
            sh.text((p[0] + q[0]) / 2, (p[1] + q[1]) / 2 - 14 * k, f"Farthest walk {v['walk']['far']:.0f} ft" + ("" if v["grade"] else ", stairs and way out included"), S["note"], True, anchor="m", box=True)
        mid = ((bx[0] + bx[2]) / 2, (bx[1] + bx[3]) / 2)
        for e in v["exits"]:
            n += 1
            e["mark"] = f"{'EXIT' if e['what'] == 'door' else 'STAIR'} {n}"
            c = e["c"]
            if e["what"] == "door":                                       # the label stands outside the wall
                dx, dy = c[0] - mid[0], c[1] - mid[1]
                if abs(dx) / max(bx[2] - bx[0], 1) > abs(dy) / max(bx[3] - bx[1], 1):
                    c = (c[0] + math.copysign(4.5, dx), c[1])
                else:
                    c = (c[0], c[1] + math.copysign(3.2, dy))
            c = X(c)
            sh.text(c[0], c[1], e["mark"], S["head"] * .8, True, anchor="m", box=True)
        D.room_names(sh, X, B, v["level"], area=False, clg=False)
        tx, ty = x0 + cw * (j % cols) + 4 * k, y0 + ch * (j // cols + 1) - 14 * k
        sh.view_title(tx, ty, j + 1, f"{v['level']['name']}, exits and occupants", label)
        if j == 0:
            D.bar(sh, tx + 360 * k, ty - 2 * k, X.p)
    nx = x1 - nw + 18 * k
    w = x1 - nx
    rows = []
    for v in L:
        rows += [[v["level"]["name"] if i == 0 else "", a, f"{sf:,.0f}", str(f), str(p)] for i, (a, sf, f, p) in enumerate(v["rows"])]
    rows.append(["Total", "", f"{sum(v['sf'] for v in L):,.0f}", "", str(g["total"])])
    y, _ = D.table(sh, nx, y0, w, "People by floor area", ["Floor", "Area", "SF", "SF each", "People"], rows, [1.1, 3.2, 1, .9, .9], y1)
    rows = [[v["level"]["name"], e.get("mark", ""), "Outside door" if e["what"] == "door" else "Outside stair" if e.get("out") else "Stair", f"{e['clear']} in", str(e["serves"])] for v in L for e in v["exits"]] or [["", "None in the model", "", "", ""]]
    y, _ = D.table(sh, nx, y + 16 * k, w, "Ways out", ["Floor", "Mark", "Kind", "Clear", "Serves"], rows, [1.1, 1.1, 1.6, .9, .9], y1)
    y, _ = D.table(sh, nx, y + 16 * k, w, "Checks", ["Result", "Item"], [["OK" if ok else "Fix", t] for ok, t in g["checks"]], [.7, 6], y1)
    sh.notes(nx, y + 16 * k, w, "Exit notes", NOTES + ([] if g["walk"] else ["The walk was not measured: the floor is too large for it, or the ground floor has no outside door with a leaf."]) + [f"The walk from {v['level']['name']} was not measured: no stair in the model joins it to a floor that can be left." for v in L if g["walk"] and not v["walk"]], bottom=y1)
