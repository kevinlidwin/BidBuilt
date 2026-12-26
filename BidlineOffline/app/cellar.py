"""The walls of a basement that are framed. Most outside walls of a basement are the foundation, and those are not studs.
Where the ground falls away the basement opens to the yard, and that side is framed. Stud walls also line the foundation
inside. Two signs tell them from the foundation:

  how it is drawn    framed walls look like the partitions on the sheet: filled, or open, where the foundation is not
  how thick it is    a wall as thin as a partition, between foundation walls that are thicker

Each wall gets "frame" (an outside wall of studs), "lining" (studs along the foundation) or "found" (a foundation wall that
stands inside, such as under a garage, or the edge of its footing)."""
import numpy as np

STUD = 6.6          # the thickest a stud wall is drawn, in inches
FOUND = 7.4         # the thinnest a foundation is
CLEAR = 0.3         # how different two looks must be to tell them apart


def mark(img, s):
    """Right after a basement's walls are measured: how each one is filled."""
    import oldwalls
    H, W = img.shape
    z = oldwalls.ZOOM
    for w in s["walls"]:
        a, b = oldwalls._ends(w)
        L = max(np.hypot(*(b - a)), 1e-9)
        n = np.array([-(b - a)[1], (b - a)[0]]) / L
        half = w["thick_in"] / 48 * s["ppf"]
        q = (a + (b - a) * np.linspace(0.1, 0.9, max(8, min(400, int(L * z * 0.8))))[:, None])[:, None] + n * np.linspace(-half, half, max(3, int(2 * half * z)))[None, :, None]
        got = oldwalls.look(img[(q[..., 1] * z).astype(int).clip(0, H - 1), (q[..., 0] * z).astype(int).clip(0, W - 1)])
        w["look"] = [round(float(v), 2) for v in got]


def _usual(walls):
    """The look most feet of these walls have."""
    walls = [w for w in walls if w.get("look")]
    if not walls:
        return None
    L = np.array([w["len_ft"] for w in walls])
    P = np.array([w["look"] for w in walls], float)
    return P[int(np.argmin((np.abs(P[:, None] - P[None]).sum(2) * L[None]).sum(1)))]


def _beside(w, q, ppf):
    """Whether w runs close along q for most of its length."""
    import oldwalls
    a, b = oldwalls._ends(w)
    c, d = oldwalls._ends(q)
    L = np.hypot(*(b - a))
    if L < 1e-6 or np.hypot(*(d - c)) < 1e-6:
        return False
    u = (b - a) / L
    if abs(u @ (d - c)) < 0.98 * np.hypot(*(d - c)):
        return False
    off = abs(((c + d) / 2 - a) @ np.array([-u[1], u[0]])) / ppf
    t = sorted(((c - a) @ u, (d - a) @ u))
    return (w["thick_in"] + q["thick_in"]) / 24 - 0.25 < off < 1.8 and min(L, t[1]) - max(0, t[0]) > 0.5 * L


def _wells(walls, ppf):
    """The three sides of each window well and outside stair: a short side out in the open and a leg back to the house at
    each end of it."""
    if not ppf:
        return []
    out = []
    long = lambda w: (w["b"] - w["a"]) / ppf
    line = [w for w in walls if w["o"] in "hv"]
    for w in line:
        if not w.get("outside") or long(w) > 9:
            continue
        legs = []
        for e in (w["a"], w["b"]):
            legs.append([(q, s) for q in line if q["o"] != w["o"] and long(q) <= 7 and abs(q["c"] - e) < 0.8 * ppf for s in (1, -1) if abs((q["a"] if s > 0 else q["b"]) - w["c"]) < 0.8 * ppf])
        for p, s in legs[0]:
            for q, r in legs[1]:
                if s == r and p is not q:
                    far = [(g["b"] if s > 0 else g["a"]) for g in (p, q)]
                    if any(g["o"] == w["o"] and long(g) > long(w) and all(abs(g["c"] - f) < 1.2 * ppf for f in far) and g["a"] < w["b"] and g["b"] > w["a"] for g in line):
                        out += [w, p, q]
    return out


def _footing(walls, found, ppf):
    """Thin walls that are the edge of a footing: they run along the outside of the foundation, a foot or so off, with nothing
    beyond them. The foundation is a wall that was read as one, or the space between two thin lines when it was not."""
    import oldwalls
    out = []
    for w in walls:
        if w["thick_in"] > 9 or w["len_ft"] < 1:
            continue
        a, b = (np.asarray(q, float) for q in oldwalls._ends(w))
        u = (b - a) / max(np.hypot(*(b - a)), 1e-9)
        n = np.array([-u[1], u[0]])
        near, sides = 0, [0, 0]
        for q in walls + [g for g in found if not any(g is k for k in walls)]:
            if q is w:
                continue
            c, d = (np.asarray(k, float) for k in oldwalls._ends(q))
            if abs(u @ (d - c)) < 0.98 * np.hypot(*(d - c)):
                continue
            off = ((c + d) / 2 - a) @ n / ppf
            t = sorted(((c - a) @ u, (d - a) @ u))
            over = min(w["len_ft"], t[1] / ppf) - max(0, t[0] / ppf)
            if over < 0.5 or abs(off) > 80:
                continue
            gap = abs(off) - (w["thick_in"] + q["thick_in"]) / 24
            if gap > -0.25:
                sides[int(off > 0)] += over
            thick = any(q is k for k in found)
            if over > 0.5 * w["len_ft"] and (thick and -0.25 < gap < 1.2 or not thick and q["thick_in"] < FOUND and q["len_ft"] >= 3 and 0.55 < gap < 1.4):
                near = near or (1 if off > 0 else -1)
        if near and not sides[int(near < 0)] and sides[int(near > 0)]:
            out.append(w)
    return out


def sort(s):
    """Sets the marks on the walls of a sheet that shows only a basement. Walls you traced or drew are left as they are."""
    walls, ppf = s.get("walls") or [], s.get("ppf") or 0
    for w in walls:
        w.pop("frame", None)
        w.pop("found", None)
        w.pop("well", None)
        if w.pop("lining", None) == "out" and not s.get("fix"):
            w["outside"] = True
    mine = [w for w in walls if not w.get("base") and (not w.get("hand") or w.get("look"))]           # read by Bidline, also where you marked them new
    for w in _wells(mine, ppf):
        w["well"] = True
    mine = [w for w in mine if not w.get("well")]
    thick = [w for w in walls if w["thick_in"] >= FOUND and (w.get("outside") or w.get("base"))]
    if not ppf or not thick:
        return
    stud, base = _usual([w for w in mine if not w.get("outside") and w["thick_in"] < STUD]), _usual([w for w in thick if not w.get("stays")] or thick)       # new foundation walls can be drawn unlike the old ones
    told = stud is not None and base is not None and np.abs(stud - base).sum() > CLEAR
    def framed(w):
        """True for studs, False for foundation, None when the drawing does not say."""
        if told and w.get("look"):
            a, b = np.abs(w["look"] - stud).sum(), np.abs(w["look"] - base).sum()
            if abs(a - b) > 0.5 * CLEAR:
                return bool(a < b)
        return None
    found = [w for w in walls if w["thick_in"] >= FOUND and (w.get("outside") or w.get("base")) and framed(w) is not True]
    ft = sum(w["len_ft"] for w in found)
    edge = {id(w) for w in _footing(mine, found, ppf)} if ft >= 40 else set()
    most = ft >= 0.4 * sum(w["len_ft"] for w in walls if (w.get("outside") or w.get("base")) and id(w) not in edge)
    for w in mine:
        t = w["thick_in"]
        if id(w) in edge:
            w["found"] = True
        elif t < STUD and any(_beside(w, q, ppf) for q in found):
            w["lining"] = "out" if w.pop("outside", None) else "in"
        elif w.get("outside"):
            says = framed(w)
            if t <= 14 and says or says is None and t < STUD and most and w["len_ft"] >= 3:
                w["frame"] = True
        elif t >= FOUND and framed(w) is False:
            w["found"] = True
