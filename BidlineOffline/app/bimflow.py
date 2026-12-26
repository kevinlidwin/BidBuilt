"""Sizes ducts and pipes that are already drawn by the flow each stretch carries.

Everything joined to the picked run is followed from where it starts (the unit, the riser, the water heater, the stack) out to the
air outlets, fixtures or sprinkler heads on it. A run that carries less past a branch is split there, so that each stretch has
its own size. Runs marked as existing keep their size and are checked instead. The sizes come from bimlayout.py and, for
sprinklers, from bimmep.FEEDS: a first estimate, not a design."""
import copy
import math
import re

import bimgeom as G
import bimlayout as B
import bimmep
import bimphase

KEYS = {"Supply air": "supply", "Return air": "return", "Exhaust air": "exhaust", "Cold water": "cold", "Domestic water": "cold", "Hot water": "hot", "Sanitary": "waste", "Fire protection": "heads"}
REACH = 4.0             # a fixture this close to a pipe, in feet, is taken to be on it
UNIT = re.compile(r"unit|air handler|furnace|fan coil|\bfan\b|heater|boiler|meter|pump|\brtu\b|\bahu\b", re.I)


class FlowError(ValueError):
    pass


def _along(P, k):
    """The point at place k of a run: 1.25 is a quarter of the way from its second corner to its third."""
    n = min(int(k), len(P) - 2)
    f = k - n
    return tuple(P[n][i] + (P[n + 1][i] - P[n][i]) * f for i in range(3))


def _near(P, p, z=None):
    """(distance in plan, place) of the point of a run nearest p, on its level stretches."""
    best = None
    for n, (a, b) in enumerate(zip(P, P[1:])):
        L = math.dist(a[:2], b[:2])
        if L < .05:
            continue
        t = max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L))
        d = math.dist((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t), p[:2])
        if best is None or d < best[0] - 1e-6:
            best = (d, n + t)
    return best


def _loads(model, sol, T, key, items, rate, public):
    """What each outlet, fixture or head asks for: CFM, fixture units, or 1 for a head. {id: load}, {id: fixture row}."""
    if key == "heads":
        return {e["id"]: 1.0 for e in items}, {}
    if B.SYSTEMS[key]["flow"] == B.AIR:
        out = {}
        for lv in {e["level"] for e in items}:
            here = [e for e in model["els"] if e["kind"] == "item" and e["level"] == lv and e.get("phase") != "demo"]
            spaces = [dict(s) for s in sol["spaces"] if s["level"] == lv]
            for s in spaces:
                s["wcs"] = sum(B.fixture(T[e["type"]]) == "wc" and G.inside(e["p"], s["poly"]) for e in here)
            every = [e for e in here if B.serves(key, T[e["type"]])]         # a room's air is shared by all of its outlets, on this run or not
            out |= dict(zip((e["id"] for e in every), B.airflow(key, every, spaces, T, rate)))
        return {e["id"]: out[e["id"]] for e in items}, {}
    col = ("cold", "hot", "waste").index(key)
    rows = {e["id"]: next(r for r in B.FIXTURES if r[0] == B.fixture(T[e["type"]])) for e in items}
    load = {i: float(r[3 if public else 2][col]) for i, r in rows.items()}
    heat = [i for i, r in rows.items() if r[0] == "heater"]
    if heat:                                    # a heater takes what the hot side of the building uses
        hot = sum(next((r[3 if public else 2][1] for r in B.FIXTURES if r[0] == B.fixture(T[e["type"]])), 0) for e in model["els"] if e["kind"] == "item" and e.get("phase") != "demo")
        for i in heat:
            load[i] = max(2.0, hot / len(heat))
    return load, rows


def size(model, sol, T, seed, start=None, public=False, rate=1.0, deep=14.0, loss=.08, table="light"):
    """New sizes for everything joined to the run `seed`. start: [x, y] of the end it all comes from, or None to work it out.
    Returns {"put": runs to replace, "add": runs to add (no ids), "cfm": {outlet: airflow}, "report"}."""
    E = {e["id"]: e for e in model["els"]}
    ph = bimphase.phases(model["els"])
    lev = {l["id"]: l["elev"] for l in model["levels"]}
    if seed not in E or E[seed]["kind"] not in ("duct", "pipe"):
        raise FlowError("Select a duct or pipe first.")
    if ph[seed] == "demo":
        raise FlowError("That run is coming out, so it has no flow to size it by.")
    fam = bimmep.family(T[E[seed]["type"]])
    key = KEYS.get(fam[1]) if fam[0] != bimmep.TRAY else None
    if not key:
        raise FlowError(f"BidLine sizes supply, return and exhaust air, cold and hot water, sanitary and sprinkler runs. {fam[1]} has to be sized by its designer.")
    air = key != "heads" and B.SYSTEMS[key]["flow"] == B.AIR
    runs = {}
    for e in model["els"]:
        if e["kind"] in ("duct", "pipe") and ph[e["id"]] != "demo" and bimmep.family(T[e["type"]]) == fam:
            P = bimmep.points(e, lev[e["level"]])
            if len(P) > 1:
                runs[e["id"]] = P
    if seed not in runs:
        raise FlowError("That run has no length.")
    nodes = bimmep._nodes(runs)
    up = {i: i for i in runs}

    def top(i):
        while up[i] != i:
            i = up[i]
        return i
    for n in nodes:
        ids = list(n["at"])
        for i in ids[1:]:
            up[top(i)] = top(ids[0])
    runs = {i: P for i, P in runs.items() if top(i) == top(seed)}
    nodes = [n for n in nodes if any(i in runs for i in n["at"])]
    stop = {i: {} for i in runs}                # run: {place along it: node}
    for k, n in enumerate(nodes):
        for i, ks in n["at"].items():
            for x in ks:
                stop[i][x] = k

    # what is on it: an outlet at the end of a run, or the nearest point of a run within reach
    fits = lambda t: bool(t.get("head")) if key == "heads" else B.serves(key, t)
    items = [e for e in model["els"] if e["kind"] == "item" and ph[e["id"]] != "demo" and fits(T[e["type"]])]
    on, off = {}, []
    ends = [(p, i, x) for i, P in runs.items() for p, x in ((P[0], 0.0), (P[-1], float(len(P) - 1)))]
    levels = {E[i]["level"] for i in runs}
    for e in items:
        t = T[e["type"]]
        w, d, h = (float(e.get(k) or t.get(k) or 1) for k in ("w", "d", "h"))
        z = lev[e["level"]] + float(e["z"] if e.get("z") is not None else t.get("z") or 0)
        r = max(.3, math.hypot(w, d) / 2 + (.1 if air or key == "heads" else .5))
        best = min(((math.dist(p[:2], e["p"]), i, x) for p, i, x in ends if math.dist(p[:2], e["p"]) < r and z - 2 < p[2] < z + h + (3 if air else 2)), default=None)
        if best is None:
            reach = (t.get("feed") or {}).get("reach") or (10 if air else REACH)
            near = [(*_near(P, e["p"]), i) for i, P in runs.items() if E[i]["level"] == e["level"] and _near(P, e["p"])]
            near = min((q for q in near if q[0] <= reach), default=None)
            best = (near[0], near[2], near[1]) if near else None
        if best is None:
            if e["level"] in levels:
                off.append(e["id"])
            continue
        _, i, x = best
        x = next((y for y in stop[i] if math.dist(_along(runs[i], y), _along(runs[i], x)) < .15), x)
        if x not in stop[i]:
            nodes.append({"p": _along(runs[i], x), "at": {i: {x}}})
            stop[i][x] = len(nodes) - 1
        on.setdefault(stop[i][x], []).append(e)
    served = [e for es in on.values() for e in es]
    what = "sprinkler heads" if key == "heads" else "air outlets" if air else "fixtures"
    if not served:
        raise FlowError(f"There are no {what} on this run yet, so there is no flow to size it by. Place them where it ends, or within reach of it.")
    load, rows = _loads(model, sol, T, key, served, rate, public)

    edges, at = [], {}                          # stretches between stops: [run, from place, to place, node, node]
    for i, s in stop.items():
        for (a, na), (b, nb) in zip(sorted(s.items()), sorted(s.items())[1:]):
            if na != nb:
                edges.append((i, a, b, na, nb))
                at.setdefault(na, []).append(len(edges) - 1)
                at.setdefault(nb, []).append(len(edges) - 1)

    # where it all comes from
    tips = [n for n in at if len(at[n]) == 1]

    def was(n):                                 # how large it is drawn there
        parts = [bimmep.part(E[edges[k][0]], T[E[edges[k][0]]["type"]]) for k in at[n]]
        return max(s["w"] * s["d"] for s in parts)
    if start is not None:
        away = lambda n: math.dist(nodes[n]["p"][:2], start)
        root = min(at, key=lambda n: away(n) - (1.5 if n in tips and away(n) < 1.5 else 0))        # an end just beside the click is meant
        why = "picked"
        if math.dist(nodes[root]["p"][:2], start) > 3:
            raise FlowError("That is not on these runs. Click an end of them.")
    else:
        machines = [e for e in model["els"] if e["kind"] == "item" and ph[e["id"]] != "demo" and not fits(T[e["type"]]) and UNIT.search(T[e["type"]]["name"])]
        stands = lambda n: any(math.dist(nodes[n]["p"][:2], e["p"]) < max(float(e.get("w") or T[e["type"]]["w"]), float(e.get("d") or T[e["type"]]["d"])) / 2 + 1.5 for e in machines)

        def leaves(n):                          # a riser that ends there on its way to another level
            i, a, b, na, nb = edges[at[n][0]]
            p, q = nodes[n]["p"], nodes[nb if na == n else na]["p"]
            return math.dist(p[:2], q[:2]) < .1 and abs(p[2] - q[2]) > .5
        free = [n for n in tips if n not in on] or tips
        if not free:
            raise FlowError("These runs close a loop, so there is no one way the flow goes. Open the loop at one place first.")
        rank = lambda n: (stands(n), leaves(n), was(n))
        root = max(free, key=rank)
        why = "unit" if stands(root) else "riser" if leaves(root) else "largest" if sum(abs(was(n) - was(root)) < 1e-6 for n in free) == 1 else "guess"

    back, order, seen = {root: None}, [root], set()
    for n in order:
        for k in at[n]:
            if k in seen:
                continue
            seen.add(k)
            m = edges[k][4] if edges[k][3] == n else edges[k][3]
            if m in back:
                p = nodes[m]["p"]
                raise FlowError(f"These runs close a loop near {p[0]:.0f} ft, {p[1]:.0f} ft, so there is no one way the flow goes. Open the loop at one place first.")
            back[m] = k
            order.append(m)
    past = {n: list(on.get(n, [])) for n in order}
    carry = {}
    for n in reversed(order):
        k = back[n]
        if k is not None:
            carry[k] = past[n]
            past[edges[k][3] if edges[k][4] == n else edges[k][4]] += past[n]

    # sizes, from the start outward
    valve = lambda es: public and any(rows[e["id"]][0] in ("wc", "urinal") for e in es)
    least = lambda es: max(rows[e["id"]][3 if public else 2][3] for e in es) if key == "waste" else 1.0 if valve(es) and any(rows[e["id"]][0] == "wc" for e in es) else 0.0
    new, came, small, stuck, dead, flow = {}, {}, {}, set(), 0.0, {}
    for n in order:
        k = back[n]
        if k is None:
            continue
        i, a, b, na, nb = edges[k]
        e, t, es = E[i], T[E[i]["type"]], carry[k]
        q = flow[k] = sum(load[x["id"]] for x in es)
        now = {x: e[x] for x in ("size", "w", "d") if e.get(x)}
        have = bimmep.part(e, t)
        prev = na if nb == n else nb
        if not es:                              # nothing past it: left as drawn
            new[k], dead = now, dead + math.dist(nodes[na]["p"], nodes[nb]["p"])
            continue
        if air and not t.get("sizes"):
            w, d = B.duct_size(q, deep, loss)
            last = came.get(prev)
            if last and w + d > .9 * sum(last) and w + d <= sum(last):       # a small step is not worth a fitting
                w, d = last
            came[n] = (w, d)
            want, need, area = {"w": round(w / 12, 4), "d": round(d / 12, 4)}, f"{w:g} x {d:g} in", w * d / 144
        else:
            inch = B.round_duct(q, loss) if air else bimmep.feed_size(len(es), table) if key == "heads" else B.pipe_size(key, q, valve(es), least(es))
            if not t.get("sizes"):              # a type of one size
                stuck.add(e["type"])
                new[k] = now
                continue
            want = {"size": B.listed(t, inch)}
            need = want["size"]
            area = math.pi * (inch / 24) ** 2
        if ph[i] == "old":                      # what is there stays: say where it is too small
            new[k] = now
            holds = have["w"] * have["d"] * (math.pi / 4 if have["round"] else 1)
            if need != have["name"] and area > holds * 1.05:
                was_ = small.get(i)
                if was_ is None or area > was_[0]:
                    small[i] = (area, f"{bimmep.part(e, t)['name']} should be {need}")
            continue
        new[k] = want

    # runs put together again, split where their size changes
    mine = {}
    for k, (i, *_) in enumerate(edges):
        mine.setdefault(i, []).append(k)
    put, add, split = [], [], 0
    for i, ks in mine.items():
        e, P = E[i], runs[i]
        if ph[i] == "old":
            continue
        groups = []
        for k in sorted(ks, key=lambda k: edges[k][1]):
            if groups and groups[-1][0] == new[k]:
                groups[-1][2] = edges[k][2]
            else:
                groups.append([new[k], edges[k][1], edges[k][2]])
        base = {x: v for x, v in e.items() if x not in ("size", "w", "d", "path", "zs", "z", "shut", "id", "mark")}
        for n, (sz, a, b) in enumerate(groups):
            if len(groups) == 1:
                x = {**copy.deepcopy(e)}
                for f in ("size", "w", "d"):
                    x.pop(f, None)
                x |= sz
            else:
                Q = [_along(P, a), *(P[j] for j in range(math.ceil(a + 1e-9), math.floor(b - 1e-9) + 1) if a + 1e-9 < j < b - 1e-9), _along(P, b)]
                zs = [round(p[2] - lev[e["level"]], 4) for p in Q]
                x = {**base, **sz, "path": [[round(c, 4) for c in p[:2]] for p in Q], "z": zs[0], **({"zs": zs} if max(zs) - min(zs) > .01 else {})}
                shut = [s for s in e.get("shut") or [] if any(math.dist((*s[:2], s[2] + lev[e["level"]]), p) < .1 for p in (Q[0], Q[-1]))]
                if shut:
                    x["shut"] = shut
            if n:
                add.append(x)
                split += 1
            else:
                x["id"] = i
                if e.get("mark"):
                    x["mark"] = e["mark"]
                if x != e:
                    put.append(x)
    feet, before = {}, {}
    for k, (i, a, b, na, nb) in enumerate(edges):
        t, L = T[E[i]["type"]], math.dist(nodes[na]["p"], nodes[nb]["p"])       # every corner is a stop, so each stretch is straight
        flexible = "Flexible, " if t.get("flex") else ""
        for book, s in ((feet, new[k]), (before, {x: E[i][x] for x in ("size", "w", "d") if E[i].get(x)})):
            name = flexible + bimmep.part({**s, "path": []}, t)["name"]
            book[name] = book.get(name, 0) + L
    total = sum(load.values())

    def across(name):                           # "2-1/2 in" is 2.5
        x = re.search(r"(\d+(?:\.\d+)?)(?:-(\d+)/(\d+)|/(\d+))?", name)
        return 0 if not x else float(x[1]) / float(x[4]) if x[4] else float(x[1]) + (float(x[2]) / float(x[3]) if x[2] else 0)
    names = sorted({*feet, *before}, key=lambda n: (n.startswith("Flex"), -across(n), n))
    report = {"system": fam[1], "flow": "heads" if key == "heads" else B.SYSTEMS[key]["flow"], "outlets": len(served), "total": round(total, 1), "gpm": round(B.demand(total, valve(served)), 1) if key in ("cold", "hot") else 0,
              "start": [round(c, 3) for c in nodes[root]["p"]], "level": max((l for l in model["levels"] if l["elev"] <= nodes[root]["p"][2] + .1), key=lambda l: l["elev"], default=model["levels"][0])["id"], "why": why,
              "sizes": [[n, round(before.get(n, 0), 1), round(feet.get(n, 0), 1)] for n in names], "changed": len(put) + len(add), "split": split, "off": off, "dead": round(dead, 1),
              "small": [[i, s] for i, (_, s) in small.items()], "fixed": [T[x]["name"] for x in sorted(stuck)]}
    if air:
        wide = [new[k] for k in new if new[k].get("w") and new[k].get("d") and new[k]["w"] > 6 * new[k]["d"]]
        if wide:
            report["wide"] = "{:.0f} x {:.0f} in".format(*(12 * max(wide, key=lambda z: z["w"])[x] for x in ("w", "d")))
    return {"put": put, "add": add, "cfm": {i: round(q, 1) for i, q in load.items()} if air else {}, "report": report}


# ---------------------------------------------------------------- the rooms' sprinkler pipe joined to one riser
def gather(model, T, level, start):
    """A riser at start, a main along the building and a branch to each separate piece of sprinkler pipe on the level, as objects
    to add (no ids, the riser first). The main keeps clear of pipe that runs the same way."""
    ph = bimphase.phases(model["els"])
    runs = [e for e in model["els"] if e["kind"] == "pipe" and e["level"] == level and ph[e["id"]] != "demo" and KEYS.get(bimmep.family(T[e["type"]])[1]) == "heads"]
    if not runs:
        raise FlowError("Fill the rooms with sprinkler heads and their pipe first.")
    flat = [([(p[0], p[1]) for p in bimmep.points(e, 0)], e) for e in runs]

    def close(p, a, b):                     # the point of a-b nearest p
        L = math.dist(a, b)
        t = 0 if L < 1e-9 else max(0.0, min(1.0, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L ** 2))
        return a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
    legs = [[(a, b) for a, b in zip(P, P[1:]) if math.dist(a, b) > .01] for P, _ in flat]
    up = list(range(len(runs)))

    def top(i):
        while up[i] != i:
            i = up[i]
        return i
    for i in range(len(runs)):
        for j in range(i):
            if top(i) != top(j) and any(math.dist(p, close(p, *s)) < .15 for x, y in ((i, j), (j, i)) for s in legs[x] for q in legs[y] for p in q):
                up[top(i)] = top(j)
    piece = {}
    for i, L in enumerate(legs):
        piece.setdefault(top(i), []).extend(L)
    piece = [g for g in piece.values() if g]
    pts = [p for g in piece for s in g for p in s] + [tuple(start)]
    k = 0 if max(p[0] for p in pts) - min(p[0] for p in pts) >= max(p[1] for p in pts) - min(p[1] for p in pts) else 1      # the way the main runs
    o = 1 - k
    reach = lambda g, c: min(((abs(p[o] - c), i, p) for i, s in enumerate(g) for p in (close(tuple(c if x == o else s[0][x] for x in (0, 1)), *s), *s)), key=lambda x: x[0])
    beside = lambda c: any(abs(s[0][o] - s[1][o]) < .1 and abs(s[0][o] - c) < .45 for g in piece for s in g)
    lo, hi = min(p[o] for p in pts), max(p[o] for p in pts)

    def met(s, c):                          # where the line c along the building crosses a piece of pipe
        a, b = s
        return a[k] + (b[k] - a[k]) * (c - a[o]) / (b[o] - a[o]) if abs(a[o] - b[o]) > .1 and min(a[o], b[o]) - .1 <= c <= max(a[o], b[o]) + .1 else None

    def crossings(g, c):
        return len({round(t, 1) for s in g if (t := met(s, c)) is not None})
    tries = [c for c in sorted({round(lo + (hi - lo) * i / 80, 2) for i in range(81)} | {round(start[o], 2)}) if not beside(c) and all(crossings(g, c) < 2 for g in piece)]
    if not tries:
        raise FlowError("There is no clear line for a main. Draw it with the Pipe tool.")
    z = bimmep.points(runs[0], 0)[0][2]
    kind = runs[0]["type"]
    at = lambda t, c: [round(t, 3), round(c, 3)] if k == 0 else [round(c, 3), round(t, 3)]
    whole = [*piece, [(tuple(start), tuple(start))]]

    def tree(main):
        """The runs that join every piece to a main at `main`, or None when they would close a loop."""
        to, new, ends = list(range(len(whole) + 1)), [], []

        def root(i):
            while to[i] != i:
                i = to[i]
            return i
        for _, i, p in sorted((r[0], i, r[2]) for i, r in enumerate(reach(g, main) for g in whole)):
            way, end, hit = 1 if main > p[o] else -1, main, len(whole)
            for j, g in enumerate(whole[:-1]):              # the first pipe in the way takes the branch
                for a, b in g if j != i else ():
                    if min(a[k], b[k]) - .15 <= p[k] <= max(a[k], b[k]) + .15:
                        c = (a[o] + (b[o] - a[o]) * (p[k] - a[k]) / (b[k] - a[k])) if abs(b[k] - a[k]) > .1 else min((a[o], b[o]), key=lambda v: abs(v - p[o]))
                        if (c - p[o]) * way > -.01 and (end - c) * way > .05:
                            end, hit = c, j
            if root(i) == root(hit):
                return None
            to[root(i)] = root(hit)
            if abs(end - p[o]) > .05:
                new.append([at(p[k], p[o]), at(p[k], end)])
            if hit == len(whole):
                ends.append(p[k])
        ends = sorted({round(t, 3) for t in ends})
        return new + [[at(a, main), at(b, main)] for a, b in zip(ends, ends[1:]) if b - a > .02]
    best = None
    for c in sorted(tries, key=lambda c: sum(reach(g, c)[0] for g in whole) + .02 * abs(c - (lo + hi) / 2)):
        best = tree(c)
        if best is not None:
            break
    if best is None:
        raise FlowError("There is no clear line for a main. Draw it with the Pipe tool.")
    here = at(start[k], start[o])
    run = {"kind": "pipe", "type": kind, "level": level, "z": z}
    return [{**run, "path": [here, here], "zs": [0.0, round(z, 3)]}] + [{**run, "path": P} for P in best], len(piece)
