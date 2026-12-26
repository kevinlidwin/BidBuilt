"""The open edges of the floors above the ground: where no wall, railing, stair or other floor guards them (a mezzanine, a loft, a
gallery), and whether a stair arrives at a floor."""
import math

import bimgeom as G
import bimjoist
import bimstair

STEP = .5               # ft between the places looked at along an edge
GUARD = 2.9             # ft a wall has to stand above the floor to guard its edge: a railing's height, less the thickness of a finish
FALL = 2.5              # ft to the floor below that ask for a guard: the usual 30 in


def arrival(e, t, rise):
    """Points up to 1-1/2 ft beyond the last riser of a stair, in the plan, or [] for a spiral one."""
    L = bimstair.layout(e, t, rise)
    if L["shape"] == "spiral" or not L["legs"]:
        return []
    l = L["legs"][-1]
    f, a = bimstair._frame(l), math.radians(float(e.get("dir") or 0))
    out = []
    for d in (0, .4, .9, 1.5):
        x, y = f(l["run"] + d, 0)
        out.append((e["p"][0] + math.cos(a) * x - math.sin(a) * y, e["p"][1] + math.sin(a) * x + math.cos(a) * y))
    return out


def _near(p, a, b):
    L = math.dist(a, b)
    if L < 1e-6:
        return math.dist(p, a)
    s = max(0, min(1, ((p[0] - a[0]) * (b[0] - a[0]) + (p[1] - a[1]) * (b[1] - a[1])) / L / L))
    return math.dist(p, (a[0] + (b[0] - a[0]) * s, a[1] + (b[1] - a[1]) * s))


def _reach(run, walls):
    """A run whose end stops short of a wall goes on to the wall's face."""
    for k, j in ((0, 1), (-1, -2)):
        p, q = run[k], run[j]
        L = math.dist(p, q)
        u = ((p[0] - q[0]) / L, (p[1] - q[1]) / L)
        for i in range(1, 32):
            x = (p[0] + u[0] * i * .05, p[1] + u[1] * i * .05)
            if any(_near(x, a, b) <= t / 2 for a, b, _, _, t in walls):
                run[k] = x
                break
    return run


def open_edges(ring, Z, below, walls, rails, floors, stairs):
    """The lines along the edge of a floor that nothing guards: [[point, ...], ...], in the plan. ring: its outline with the floor on
    the left, an opening's the other way round. Z: its top. below: how far down the next floor is. walls: [(a, b, bottom, top, thickness ft)], rails: [(path, height)], floors: [(outline, top)] of the others, stairs: [(arrival point, width, top)]."""
    if below < FALL:
        return []
    P = ring
    W = [w for w in walls if w[2] <= Z + .75 and w[3] >= Z + GUARD]
    R = [p for p, z in rails if abs(z - Z) < 1.5]
    F = [q for q, z in floors if abs(z - Z) < .75]
    S = [(p, w) for p, w, z in stairs if abs(z - Z) < .75]

    def free(p, out):
        if any(_near(p, a, b) < t / 2 + 1 for a, b, _, _, t in W) or any(_near(p, a, b) < 1.2 for r in R for a, b in zip(r, r[1:])):
            return False
        q = (p[0] + out[0] * .6, p[1] + out[1] * .6)
        return not any(G.inside(q, x) for x in F) and not any(math.dist(p, s) < w / 2 + .3 for s, w in S)
    bits = []                                   # (start, end, open?) round the outline
    for a, b in zip(P, P[1:] + P[:1]):
        L = math.dist(a, b)
        if L < 1e-3:
            continue
        n, out = max(1, round(L / STEP)), ((b[1] - a[1]) / L, (a[0] - b[0]) / L)
        at = lambda i: (a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n)
        bits += [(at(i), at(i + 1), free(at(i + .5), out)) for i in range(n)]
    if all(x[2] for x in bits):
        runs = [[bits[0][0], *(x[1] for x in bits)]]
    else:
        k = next(i for i, x in enumerate(bits) if not x[2])
        runs, now = [], None
        for a, b, yes in bits[k:] + bits[:k]:
            if yes and now:
                now.append(b)
            elif yes:
                now = [a, b]
                runs.append(now)
            else:
                now = None
    out = []
    for r in runs:
        keep = [r[0], *(q for p, q, s in zip(r, r[1:], r[2:]) if abs((q[0] - p[0]) * (s[1] - q[1]) - (q[1] - p[1]) * (s[0] - q[0])) > 1e-6), r[-1]]
        if sum(math.dist(p, q) for p, q in zip(keep, keep[1:])) >= 1.5:
            out.append(_reach(keep, W))
    return out


def inward(run, d=.25):
    """A line of open_edges moved d ft in from the edge, for its railing."""
    n = [((b[1] - a[1]) / math.dist(a, b), (a[0] - b[0]) / math.dist(a, b)) for a, b in zip(run, run[1:])]
    out, ring = [], math.dist(run[0], run[-1]) < 1e-6
    for i, p in enumerate(run):
        u, v = n[i - 1] if i or ring else n[0], n[i] if i < len(n) else n[0] if ring else n[-1]
        k = d / max(.3, 1 + u[0] * v[0] + u[1] * v[1])
        out.append([round(p[0] - (u[0] + v[0]) * k, 3), round(p[1] - (u[1] + v[1]) * k, 3)])
    return out


def settle(els, res, T, phase, climb, note):
    """Puts the open edges of every floor in its plan ("open": the paths a railing along them would take) and says so in the
    list to check, and says where the last step of a stair does not meet its floor."""
    live = [e for e in els if e["id"] in res and phase.get(e["id"]) != "demo"]
    of = lambda k: [e for e in live if e["kind"] == k]
    up = [(e, res[e["id"]]["z"][1]) for e in of("floor") if not bimjoist.ground(T[e["type"]]) and res[e["id"]].get("z")]
    if not up:
        return
    tops = [(e["poly"], e.get("holes") or [], res[e["id"]]["z"][1], e["id"]) for e in of("floor") if res[e["id"]].get("z")]
    walls = [(e["a"], e["b"], *res[e["id"]]["z"], T[e["type"]]["thick"] / 12) for e in of("wall") if not e.get("bulge") and res[e["id"]].get("z")]
    for e in of("wall"):                            # a curved wall is looked at along its outline
        P = (res[e["id"]].get("plan") or {}).get("poly") if e.get("bulge") else None
        walls += [(a, b, *res[e["id"]]["z"], .1) for a, b in zip(P or [], (P or [])[1:])]
    rails = [(e["path"], res[e["id"]]["z"][0]) for e in of("railing") if e.get("path")]
    stairs = [(e, arrival(e, T[e["type"]], climb(e)), res[e["id"]]["z"][1]) for e in of("stair") if (res[e["id"]].get("plan") or {}).get("poly")]
    mids = [[(min(p[i] for p in q) + max(p[i] for p in q)) / 2 for i in (0, 1)] for s, _, _ in stairs for q in [res[s["id"]]["plan"]["poly"]]]
    lived = {e["level"] for e in of("room")}
    for e, Z in up:
        come = [s for s in stairs if abs(s[2] - Z) < .75]
        if phase.get(e["id"]) == "old" or not (come or e["level"] in lived):
            continue
        low = max([z for _, _, z, _ in tops if z < Z - .75] + ([0] if Z > .75 else []), default=None)
        if low is None:
            continue
        # an outside stair that arrives here starts from the ground: a stoop beside a basement is not a floor above the basement's
        low = max([low] + [res[s["id"]]["z"][0] for s, a, _ in come if any(G.inside(p, e["poly"]) for p in a)])
        land = [(p, float(s.get("w") or T[s["type"]].get("w") or 3.5), z) for s, a, z in come for p in a[1:2]]
        rest = [(q, z) for q, _, z, i in tops if i != e["id"]]
        rings = [G.ccw([tuple(p) for p in e["poly"]])]
        for h in e.get("holes") or []:              # a duct shaft and a stair's own opening are left alone
            if abs(G.area(h)) > 40 and not any(all(min(p[i] for p in h) < c[i] < max(p[i] for p in h) for i in (0, 1)) for c in mids):
                rings.append(G.ccw([tuple(p) for p in h])[::-1])
        runs = [r for ring in rings for r in open_edges(ring, Z, Z - low, walls, rails, rest, land)]
        if runs:
            res[e["id"]]["plan"]["open"] = [inward(r) for r in runs]
            L = sum(math.dist(a, b) for r in runs for a, b in zip(r, r[1:]))
            note(e, f"{L:.0f} ft of this floor's edge is open, {Z - low:.0f} ft above the floor below, with no wall or railing. Select the floor and press Railing along the open edges.")
    for s, a, z in stairs:
        near = [t for t in tops if abs(t[2] - z) < .75]
        if not a or not near or phase.get(s["id"]) == "old" or any(G.inside(p, q) and not any(G.inside(p, h) for h in hs) for p in a for q, hs, _, _ in near):
            continue
        q = min(near, key=lambda t: min(_near(a[0], p, r) for p, r in zip(t[0], t[0][1:] + t[0][:1])))
        if min(_near(a[0], p, r) for p, r in zip(q[0], q[0][1:] + q[0][:1])) < 8:
            note(s, "The last step of this stair does not meet the floor above: that floor is beside it or stops short. Move the stair so its top end touches the floor's edge, or draw a piece of floor there as a landing.")
