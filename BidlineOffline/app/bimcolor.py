"""Colors of a building by what an estimator asks of it: what has a price, whose work it is, where the money goes, what it is and
what happens to it in a remodel. sort() puts every object of the project's own model and of the opened models beside it in a
group; the plan, the sections and the 3D view paint each group in one color, and the legend counts it."""

import bim
import bimopened
import bimphase

WAYS = {"price": "What is priced", "trade": "Trade", "cost": "Cost", "type": "Type", "phase": "Remodel phase"}
PALETTE = ("#2F6FB7", "#E08A2E", "#3C9A5F", "#C8473D", "#7C5CB8", "#2BA6B0", "#B59F2A", "#D274A8", "#8C6A4F", "#6D9A2F", "#4B5FA8", "#A33F6B", "#57B596", "#D9A06B")
OTHER = "#B9C3CB"
BLANK = "#E0602A"                  # no price: the color to look for
SCALE = ("#CFE3F5", "#8FBDE6", "#4E90CC", "#1F5FA0", "#0C3768")
STEPS = [m * 10 ** e for e in range(1, 8) for m in (1, 2, 5)]


def _name(tid):
    import trades
    t = trades.trade(tid)
    return t["name"] if t else "Other work"


def _own(m, sol, track, less):
    """One row for each object: (id, kind, type name, phase, [(price line, code, quantity)], how its price stands)."""
    T, E = bim.types_of(m), {e["id"]: e for e in m["els"]}
    A = bimphase.priced
    for i, r in sol["els"].items():
        e, ph, got = E[i], r.get("ph") or "", track.get(i) or []
        if e["kind"] == "room":
            old = e.get("phase") == "old" and not e.get("redo")
            yield i, "room", "Room finishes", "old" if old else "", got, "ok" if got else "old" if old else "none"
            continue
        t = T[e["type"]]
        if ph == "demo":
            stands = "gone" if got else "gone0"
        elif ph == "old":
            stands = "old"
        elif got:
            stands = "ok"
        else:
            stands = "in" if i in less and any(A(c) for c, _, _ in t["cost"]) else "none"
        yield i, e["kind"], t["name"], ph, got, stands


def _opened(ref, picks, A, skip):
    """The same for an opened building, by the place of each object in it."""
    over = bimopened.upper(ref)
    for n, e in enumerate(ref["els"]):
        if n in skip or e["kind"] == "Room" or not e["tn"]:
            continue
        p = bimopened.pick(picks, e, n in over)[1]
        q = (1 if p[1] == "count" else e["q"].get(p[1], 0)) * float(p[2]) if p and p[0] in A else 0
        yield n, e["kind"], e["type"], "", [(f"BR-{ref['id']}-{p[0]}", p[0], q)] if q > 0 else [], "ok" if q > 0 else "none"


def _money(x):
    return f"${x:,.0f}"


def _bands(costs):
    """Four round amounts that part the objects, so that each color covers a useful share of them."""
    v = sorted(c for c in costs if c > 0)
    if not v:
        return []
    out = []
    for f in (.5, .75, .9, .97):
        x = v[min(len(v) - 1, int(f * len(v)))]
        s = max((s for s in STEPS if s <= x), default=STEPS[0])
        if s > v[0] and s not in out:
            out.append(s)
    return out


def sort(m, sol, by, refs=(), project=None):
    """refs: [(opened model, its picks, the places of objects that are editable now)]. project: the project, whose rates price the
    lines when by is "cost". {"by", "groups": [{"name", "color", "n", "cost"}], "own": {id: group}, "refs": {id: [group or -1]}}"""
    import engine
    import scope
    import trades
    if by not in WAYS:
        raise bim.ModelError("There is no such way to color the building.")
    A = engine.assemblies()
    track = {}
    rows = bim.lines(m, sol, track=track)
    parts = [(None, list(_own(m, sol, track, bim._flex_in_price(m, sol, bim.types_of(m), A))))]
    for ref, picks, skip in refs:
        rows += bim.ref_lines(ref, picks, A, skip)
        parts.append((ref["id"], list(_opened(ref, picks, A, set(skip)))))
    unit = {}
    if by == "cost":
        for r in bim.price(project or {"info": {}}, rows):
            unit[r["id"]] = r["total"] / r["qty"] if r["qty"] else 0
    worth = lambda got: sum(unit.get(k, 0) * q for k, _, q in got)

    def trade(got):                             # the trade with the most labor on it
        w = {}
        build = [x for x in got if not x[1].startswith("DEMO-")]      # cutting the hole for a new window is still the window's
        for _, c, q in build or got:
            t = trades.trade_of_line({"code": c}, A, scope.trade_of_csi)
            w[t] = w.get(t, 0) + max(float(A[c].get("labor") or 0), .01) * q
        return max(sorted(w), key=w.get)
    edges = _bands([worth(r[4]) for _, rs in parts for r in rs]) if by == "cost" else []

    def group(kind, name, ph, got, stands):
        """(order, name, color or None for the next of the palette)"""
        if by == "price":
            return {"none": (0, "No price line", BLANK), "ok": (1, "Priced", "#8DB3DA"), "in": (2, "Inside another price", PALETTE[5]), "gone0": (3, "Coming out, no price line", PALETTE[6]),
                    "gone": (4, "Coming out, priced", PALETTE[8]), "old": (5, "Existing, stays", OTHER)}[stands]
        if by == "phase":
            return {"": (0, "New", PALETTE[0]), "demo": (1, "Coming out", PALETTE[3]), "old": (2, "Existing, stays", OTHER)}[ph]
        if by == "type":
            return (0, name, None)
        if not got:
            return (9, "No price line" if stands in ("none", "gone0") else "Existing, stays" if stands == "old" else "Inside another price", {"none": BLANK, "gone0": BLANK, "old": OTHER}.get(stands, "#DDE3E7"))
        if by == "trade":
            return (0, _name(trade(got)), None)
        c = worth(got)
        n = sum(c >= e for e in edges)
        name = "Priced" if not edges else f"Under {_money(edges[0])}" if not n else f"{_money(edges[n - 1])} and up" if n == len(edges) else f"{_money(edges[n - 1])} to {_money(edges[n])}"
        return (1 - n / 10, name, SCALE[len(SCALE) - 1 - len(edges) + n])
    at, tally = {}, {}
    for rid, rs in parts:
        for i, kind, name, ph, got, stands in rs:
            if by == "phase" and rid:           # an opened file does not say
                g = (3, "Opened model", OTHER)
            else:
                g = group(kind, name, ph, got, stands)
            at[(rid, i)] = g
            t = tally.setdefault(g, [0, 0.0])
            t[0] += 1
            t[1] += worth(got)
    free = sorted((g for g in tally if g[2] is None), key=lambda g: (-tally[g][0], g[1]))
    if len(free) > len(PALETTE):
        rest = (8, "Other types" if by == "type" else "Other trades", OTHER)
        for g in free[len(PALETTE) - 1:]:
            t, u = tally.setdefault(rest, [0, 0.0]), tally.pop(g)
            t[0] += u[0]
            t[1] += u[1]
            at.update({k: rest for k, v in at.items() if v == g})
        free = free[:len(PALETTE) - 1]
    col = {g: PALETTE[n] for n, g in enumerate(free)}
    order = sorted(tally, key=lambda g: (g[0], -tally[g][0], g[1]))
    no = {g: n for n, g in enumerate(order)}
    out = {"by": by, "groups": [{"name": g[1], "color": g[2] or col[g], "n": tally[g][0], **({"cost": round(tally[g][1], 2)} if by == "cost" else {})} for g in order], "own": {}, "refs": {}}
    for ref, _, _ in refs:
        out["refs"][ref["id"]] = [-1] * len(ref["els"])
    for (rid, i), g in at.items():
        if rid:
            out["refs"][rid][i] = no[g]
        else:
            out["own"][i] = no[g]
    return out


def shown(colors, keys):
    """The legend for a view: only the groups that are in it, with how many objects of each it shows."""
    n = {}
    for k in keys:
        g = colors["own"].get(k, -1) if isinstance(k, str) else (colors["refs"].get(k[0]) or [-1])[k[1]] if len(k) == 2 and k[1] < len(colors["refs"].get(k[0]) or []) else -1
        n[g] = n.get(g, 0) + 1
    return [{"name": g["name"], "color": g["color"], "n": n[i]} for i, g in enumerate(colors["groups"]) if n.get(i)]


def paint(bodies, colors):
    """Gives the bodies of a section (bimcut.Body) the colors of their groups."""
    import bimcut
    for b in bodies:
        if isinstance(b.key, str):
            n = colors["own"].get(b.key, -1)
        else:
            row = colors["refs"].get(b.key[0]) or []
            n = row[b.key[1]] if b.key[1] < len(row) else -1
        if n >= 0:
            b.col = b.col.copy()
            b.col[:, :3] = bimcut.rgb(colors["groups"][n]["color"])
    return bodies
