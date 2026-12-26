"""Lays out a small doctor's office or clinic inside an existing one-story shell: a waiting room and the records office behind the
storefront, exam rooms along both side walls, and the rear band of an office suite with its staff room, restrooms and rear exit.
fitout.py calls it for that use and keeps doing what a store, an office and a clinic share.

The rooms along the two side walls are slots of the same depth. A narrow suite has one hall between them and gives the nurse
station a slot of its own; a wide one has an open middle with the nurse station standing in it. Exam rooms next to each other are
mirrored, so their sinks share a wall. The first exam room is larger, with room to turn a wheelchair beside the table.

The sizes are common ones: 80 SF for an exam room with 2 ft 8 in clear on three sides of the table, a sink in each, two seats in the
waiting room for each exam room, a patient restroom from four exam rooms on. They are not a health department review or a
mechanical design. Lengths are feet, as in fitout.py."""
import itertools
import math

import bim

G = bim.G
_t = lambda id_, kind, name, color, cost, **k: {"id": id_, "kind": kind, "name": name, "color": color, "cost": cost, **k}
TYPES = [
    _t("CL-TABLE", "item", "Exam table", "#9FB4C0", [], w=2.3, d=5.8, h=2.7, z=0),
    _t("CL-CHAIR", "item", "Guest chair", "#9FB4C0", [], w=1.6, d=1.7, h=2.7, z=0),
    _t("CL-SEATS", "item", "Waiting room chairs", "#9FB4C0", [], w=6, d=2.1, h=2.7, z=0),
    _t("CL-REF", "item", "Refrigerator for medicine and samples", "#DDE1E3", [], w=2.4, d=2.5, h=5.8, z=0),
    _t("CL-WORK", "item", "Nurse station counter", "#B98F62", [["CW-PLAM", "width", 1], ["CW-CTOP", "width", 1]], w=7, d=2.1, h=2.8, z=0, sys="Casework", back=True),
    _t("CL-NURSE", "item", "Nurse station counter, two sided", "#B98F62", [["CW-PLAM", "width", 2], ["CW-CTOP", "width", 2]], w=8, d=5, h=2.8, z=0),
]
FEATURES = {"c_deep": "a narrow, deep clinic", "c_core": "a nurse station in an open middle", "c_exams": "roomy exam rooms"}
LIMIT = (1700, 3600, 2400)
EXAMS, OFFICES = (2, 6), (0, 3)
HALL = (5.0, 8.2)       # clear width of the exam hall in a narrow suite
CORE = (13.6, 21.0)     # clear width of the open middle in a wide one
DEPTH = (10.0, 10.5, 11.0, 11.5, 12.0, 12.5, 13.0)     # clear depth of the rooms along the side walls
PASS = 5.6              # the way across to the rear hall, in front of the rear band
LEAST = 2.67            # clear at the sides and the foot of an exam table
SEAT = 1.75             # width of a waiting chair, 21 in
# clear length along the hall of each kind of room
LONG = {"first": 10.7, "exam": 8.2, "procedure": 10.6, "office": 9.4, "lab": 8.8, "clean": 6.6, "soiled": 6.6, "nurse": 8.6}
NAME = {"procedure": "Procedure room", "lab": "Lab", "clean": "Clean supply", "soiled": "Soiled holding", "nurse": "Nurse station"}
STRETCH = 1.3
MIDDLE = "Exam hall", "Nurse station"      # what the open middle is called, by the kind of suite
# air changes an hour of a general outpatient room: outside air, all air; None where no figure is given
AIR = {"Exam room": (2, 2), "Lab": (2, 3), "Restroom": (None, 4), "Soiled holding": (None, 6)}


def program(brief, core):
    """The rooms along the side walls besides the first exam room, in the order they are placed."""
    n = brief["exams"]
    return ["exam"] * (n - 1) + ["procedure"] * brief["procedure"], ["office"] * brief["offices"] + ["lab", "clean", "soiled"] + ([] if core else ["nurse"])


def _splits(brief, core, TP):
    """Ways to share the rooms out between the two sides: [(length left, length right, left, right)], each list from front to back."""
    ex, sup = program(brief, core)
    size = lambda q: sum(LONG[k] + TP for k in q)
    out, seen = [], set()
    for right in range(len(ex) + 1):
        l, r = ["first"] + ex[right:], ex[:right]
        for take in itertools.product((0, 1), repeat=len(sup)):
            a, b = [s for s, t in zip(sup, take) if not t], [s for s, t in zip(sup, take) if t]
            key = (right, tuple(a))
            if key in seen:
                continue
            seen.add(key)
            L, R = _order(l, a), _order(r, b)
            if L and R:
                out.append((size(L), size(R), L, R))
    return out


def _order(exams, support):
    """Exam rooms from the front, the nurse station halfway, then the lab, supplies and offices toward the back."""
    q = list(exams)
    rest = [s for s in ("lab", "clean", "soiled", "office") for _ in range(support.count(s))]
    if "nurse" in support:
        q.insert((len(q) + 1) // 2, "nurse")
    return q + rest


def seats_for(c, F):
    """Rows of waiting chairs: [(x, y, rot, width)], along the free side wall, then under the storefront glass."""
    x0, x1, y1 = c["cw"] + F.TP / 2, c["W"] - F.TD, c["fb"] - F.TP / 2
    out = []
    a, b = F.TF + .5, y1 - 3.0                                        # the corner by the way to the exam rooms stays open for a wheelchair
    n = int((b - a) // SEAT)
    if n > 0:
        out.append((x1 - 1.25, a + n * SEAT / 2, 270, n * SEAT))
    a, b = F.TF + 4.6, y1 - 4.0                                       # and along the wall of the records office, past its door
    n = int((b - a) // SEAT)
    if n > 0:
        out.append((x0 + 1.15, a + n * SEAT / 2, 90, n * SEAT))
    lo, hi = c["xd"] + (3.4 if c["people"] >= 50 else 1.9), x1 - 2.9
    n = int((hi - lo) // SEAT)
    if n > 0:
        out.append((lo + n * SEAT / 2, F.TF + 1.3, 180, n * SEAT))
    lo, hi = x0 + (2.5 if len(out) > 1 and out[1][2] == 90 else 3.6), c["xd"] - (3.4 if c["people"] >= 50 else 1.9)
    n = int((hi - lo) // SEAT)
    if n > 0:
        out.append((hi - n * SEAT / 2, F.TF + 1.3, 180, n * SEAT))
    return out


def candidates(brief, want, F):
    lo, hi, usual = LIMIT
    n, out = brief["exams"], []
    if brief["sf"] or brief["width"] and brief["depth"]:
        areas = [brief["sf"]]
    else:
        base = 1050 + 235 * n + 150 * brief["offices"] + 170 * brief["procedure"]
        areas = [min(hi, max(lo, 10 * round(base * k / 10))) for k in (.88, 1, 1.12, 1.26, 1.42)]
    shapes = {}
    for sf in dict.fromkeys(areas):
        for W, D in F._shapes({**brief, "sf": sf}):
            if 27 <= W <= 52 and 50 <= D <= 130 and lo * .97 <= W * D <= hi * 1.03:
                shapes[W, D] = 1
    ways = {core: _splits(brief, core, F.TP) for core in (0, 1)}
    for W, D in shapes:
        xr = W - F.TD - F.WR - F.TP / 2
        xh = xr - F.HALL - F.TP
        for deep_ in DEPTH:
            Wz = W - 2 * (F.TD + deep_ + F.TP)
            core = 1 if CORE[0] <= Wz <= CORE[1] else 0 if HALL[0] <= Wz <= HALL[1] else None
            if core is None:
                continue
            for baths in ((1, 2) if not brief["baths"] else (brief["baths"],)):
                low = baths * (F.WR + F.TP) + 4 + F.TF
                for extra in (0, 1.5, 3, 5.5, 8):
                    bh = F.half(low + extra)
                    if bh < 12:
                        continue
                    yb = D - bh
                    for fb2 in range(26, 41, 2):
                        fb = fb2 / 2
                        Z = yb - fb
                        fit = [(abs(Z / a - 1.06) + abs((Z - PASS) / b - 1.06), a, b, L, R) for a, b, L, R in ways[core] if 1 <= Z / a <= STRETCH and 1 <= (Z - PASS) / b <= STRETCH]
                        if not fit:
                            continue
                        e, a, b, L, R = min(fit, key=lambda q: q[0])
                        zx0 = F.TD + deep_ + F.TP
                        for part in (1.1, 1, .93, .86):            # a smaller waiting room can keep the clinic under 50 people, and hold more chairs for it
                            cw = max(10.5, min(20, W - F.TD - part * (100 + 24 * n) / (fb - F.TF)))      # what the waiting room does not need goes to the records office
                            ox = zx0 + Wz / 2 if not core else min(W - zx0 - 2.2, max(zx0 + 2.2, cw + 2.6))       # the door from the waiting room to the exam rooms
                            cw = min(cw, ox - 2.4)
                            if cw < 9.5:
                                continue
                            rw = W - cw - F.TD
                            deep = bh > 18
                            two = not deep and xh - max(12, zx0 + 4.4) > 5.4
                            need = min(want["breakroom"], 160 if W * D < 3200 else 125)
                            kd = min(bh - 7.5, max(10, need / (xh - F.TD))) if deep else bh - F.TF
                            xb = F.half(max(xh * .58, 12, zx0 + 4.4)) if two else xh
                            if deep and xh - max(F.TD + need / kd, zx0 + 4.6) > 7:      # a supply room beside a break room that would be too long
                                xb = F.half(max(F.TD + need / kd, zx0 + 4.6))
                            brk = (xb - F.TD) * kd
                            own = {"Break room": brk, "Waiting room": rw * (fb - F.TF)}
                            people = sum(p[3] for p in F.persons("clinic", W * D, own))
                            if not brief["baths"] and max(F.toilets("clinic", people + 1), 2 if n > 3 else 1) != baths:
                                continue
                            xd = min(W - F.TD - 6.5, max(cw + 4.6, (cw + W) / 2))
                            c = {"W": W, "D": D, "xr": xr, "xh": xh, "yb": yb, "bh": bh, "baths": baths, "fb": fb, "cw": cw, "xd": xd, "ox": ox, "core": core, "EX": deep_, "zx0": zx0, "zx1": W - zx0, "L": L, "R": R, "fl": Z / a, "fr": (Z - PASS) / b,
                                 "xb": xb, "two": two, "kd": kd, "deep": deep, "people": people}
                            chairs = sum(round(q[3] / SEAT) for q in seats_for(c, F))
                            if chairs < 4:
                                continue
                            smallest = min(LONG[k] * f for q, f in ((L, c["fl"]), (R, c["fr"])) for k in q if k in ("exam", "first")) * deep_
                            cost = 1.2 * e + .35 * abs(math.log(D / W / 1.9)) + 1.2 * max(0, 2 * n - chairs) + .5 * max(0, W * D / (1050 + 235 * n + 150 * brief["offices"] + 170 * brief["procedure"]) - 1.1) + .02 * max(0, bh - low) + .03 * abs(fb - 13 - .4 * n)
                            cost += .5 * abs(math.log(brk / need)) ** 2 + (.3 if smallest < 82 else 0) + .3 * max(0, deep_ - 12) + (0 if core else .2 * max(0, Wz - 6.7))
                            out.append({**c, "chairs": chairs, "least": smallest, "left": len(L), "right": len(R), "cost": cost, "f": {"c_deep": F._c((D / W - 2.0) * 1.6), "c_core": 1.0 if core else -1.0, "c_exams": F._c((smallest - 95) / 15)}})
    return out


def filled(brief, want, F):
    """The brief with as many exam rooms as its space holds; four where no size is given."""
    if brief["sf"] or brief["width"] or brief["depth"]:
        got = {n: candidates({**brief, "exams": n}, want, F) for n in range(EXAMS[1], EXAMS[0] - 1, -1)}
        for easy in (True, False):                                    # first with seats and floor to spare
            for n, C in got.items():
                if any(not easy or c["chairs"] >= 2 * n and c["least"] >= 85 for c in C):
                    return {**brief, "exams": n}
    return {**brief, "exams": 4 if not brief["sf"] else 6 if brief["sf"] > 2800 else 2}


def why_not(brief, want, F):
    """What to say when the rooms do not fit: the sizes that do."""
    n, more = brief["exams"], [f"{brief['offices']} provider office{'s' * (brief['offices'] != 1)}"] * bool(brief["offices"]) + ["a procedure room"] * brief["procedure"]
    rooms_ = ", ".join([f"{n} exam rooms", *more[:-1]]) + (f" and {more[-1]}" if more else "")
    free = {**brief, "sf": 0, "width": 0, "depth": 0}
    W = brief["width"]
    if W:
        lo, hi, _ = LIMIT
        D = [F.half(lo / W + i) for i in range(int((hi - lo) / W) + 1)]
        fit = [d for d in D if candidates({**free, "width": W, "depth": d, "sf": round(W * d)}, want, F)]
        if fit:
            return f"{rooms_} do not fit in that space. With {W:g} ft of width they need {min(fit):g} to {max(fit):g} ft of depth." if max(fit) > min(fit) else f"{rooms_} do not fit in that space. With {W:g} ft of width they need about {min(fit):g} ft of depth."
    got = sorted({(c["W"], c["D"]) for c in candidates(free, want, F)}, key=lambda q: q[0] * q[1])
    if got:
        return f"{rooms_} do not fit in that space. They fit in {got[0][0] * got[0][1]:,.0f} to {got[-1][0] * got[-1][1]:,.0f} SF, for example {got[len(got) // 2][0]:g} x {got[len(got) // 2][1]:g} ft, with a front of {min(q[0] for q in got):g} to {max(q[0] for q in got):g} ft. Try another size or number of rooms, or leave the area, width and depth empty and let BidLine set them."
    return f"{rooms_} do not fit. Ask for fewer rooms, or leave the area, width and depth empty and let BidLine set them."


# ---------------------------------------------------------------- the rooms and what stands in them
class Slot:
    """One room along a side wall in its own terms: t from the end where the door is, d from the wall of the hall."""

    def __init__(self, K, F, xw, s, a, b, flip):
        self.K, self.F, self.xw, self.s, self.flip = K, F, xw, s, flip
        self.a, self.b, self.n = a + F.TP / 2, b - F.TP / 2, b - a - F.TP

    def at(self, t, d):
        return self.xw - self.s * (self.F.TP / 2 + d), self.b - t if self.flip else self.a + t

    def item(self, typ, t, d, back, **kw):
        """back: the wall it stands against: "far" the partition away from the door, "near" the one beside it, "out" the side wall."""
        rot = {"far": 180 if self.flip else 0, "near": 0 if self.flip else 180, "out": 90 if self.s > 0 else 270, "hall": 270 if self.s > 0 else 90}[back]
        return self.K.item(typ, *self.at(t, d), rot, **kw)

    def door(self, w):
        x, y = self.xw, self.at(1.95, 0)[1]
        self.K.opening(w, x, y, "D-WD-3070", swing=(x - self.s * 3, y), toward=(x, self.at(0, 0)[1]))


def _slot(K, F, c, q, kind, w, no):
    """What stands in one of the rooms along the side walls."""
    E = c["EX"]
    if kind in ("first", "exam", "procedure"):
        first = kind != "exam"
        K.room("Procedure room" if kind == "procedure" else f"Exam room {no}", *q.at(2.4 if kind != "procedure" else 2.6, E - 3.2), "exam", "exam")
        q.door(w)
        run = min(4.0, E - 6.3)
        q.item("I-CASE", q.n - 1.05, .1 + run / 2, "far", w=run)
        q.item("I-SINK", q.n - 1.0, .1 + run - 1.2, "far", w=1.5)
        # the wide side of the table is the side of the door, where a wheelchair turns
        t = q.n / 2 if not first else q.n - 3.55 - 1.15 if kind == "procedure" else q.n - LEAST - .06 - 1.15
        q.item("CL-TABLE", t, E - 2.95, "out")
        q.item("CL-CHAIR", .9, 3.95, "near")
    elif kind == "office":
        K.room(f"Provider office {no}" if no else "Provider office", *q.at(q.n * .5, E * .4), "office", "office")
        q.door(w)
        q.item("FT-DESK", q.n - 2.9, E - 3.4, "far")
    elif kind == "lab":
        K.room(NAME[kind], *q.at(q.n * .5, E * .45), "clinic", "lab")
        q.door(w)
        run = q.n - .3
        q.item("I-CASE", q.n / 2, E - 1.05, "out", w=run)
        q.item("I-SINK", q.n * .3, E - 1.0, "out")
        q.item("CL-REF", q.n - 1.35, 1.35, "far") if q.n > 8.2 else None
    elif kind in ("clean", "soiled"):
        K.room(NAME[kind], *q.at(q.n * .5, E * .45), "clinic", kind)
        q.door(w)
        run = min(5.0, q.n - .3)
        q.item("I-CASE", q.n / 2, E - 1.05, "out", w=run)
        q.item("I-SINK", q.n / 2, E - 1.0, "out", w=1.5)
        if kind == "clean":
            L = min(5.0, E - 6.2)
            q.item("FT-STOCK", q.n - .85, 1.4 + L / 2, "far", w=L)
    else:                                                             # an alcove, open to the hall
        K.room(NAME[kind], *q.at(q.n * .5, E * .4), "clinic", "nurse")
        x, y = q.xw, q.at(q.n / 2, 0)[1]
        K.opening(w, x, y, "FT-OPEN6")
        q.item("CL-WORK", q.n / 2, E - 1.05, "out", w=q.n - .2)


def rooms(K, c, brief, F, front, back, hall_l):
    W, D, yb, fb, cw = c["W"], c["D"], c["yb"], c["fb"], c["cw"]
    x0, x1, zx0, zx1 = F.TD, W - F.TD, c["zx0"], c["zx1"]
    band = K.wall(F.TD / 2, fb, W - F.TD / 2, fb)
    # records and billing on the left of the waiting room, the reception desk in front of its door side
    part = K.wall(cw, F.TF / 2, cw, fb)
    F._front(K, c, front, c["xd"], c["people"] >= 50)
    K.room("Records and billing", (x0 + cw) / 2, fb * .62, "office", "reception")
    K.opening(part, cw, F.TF + 2.3, "D-WD-3070", swing=(cw - 3, F.TF + 2.3), toward=(cw, 0))
    n = 2 if cw - x0 > 12.6 else 1
    for i in range(n):
        K.item("FT-DESK", x0 + (3.2 if n == 1 else (cw - x0) * (i + .5) / 2), fb - F.TP / 2 - 1.6 - 1.7, 0, w=5)
    K.room("Waiting room", (cw + x1) / 2, fb * .55, "hard", "waiting")
    K.opening(band, c["ox"], fb, "D-WD-3070", swing=(c["ox"], fb + 3), toward=(zx0 if c["ox"] - zx0 < 4 else c["ox"] - 1.5, fb))
    dx = max(c["ox"] + 2.2 + 3.1, cw + 3.4)
    K.item("FT-RECEPT", min(dx, x1 - 3.3), fb - 4.7, 0, w=6)
    for x, y, rot, w in seats_for(c, F):
        K.item("CL-SEATS", x, y, rot, w=w)
    # exam and support rooms along the side walls
    no, off, offs = 1, 1, brief["offices"]
    for L, f, xw, xs, s in ((c["L"], c["fl"], zx0 - F.TP / 2, x0, 1), (c["R"], c["fr"], zx1 + F.TP / 2, x1, -1)):
        y, flip = fb, False
        end = fb + sum((LONG[k] + F.TP) * f for k in L)
        w = K.wall(xw, fb, xw, end)
        for i, kind in enumerate(L):
            y1 = y + (LONG[kind] + F.TP) * f
            if i < len(L) - 1 or s < 0:
                K.wall(xs - s * F.TD / 2, y1, xw, y1)
            q = Slot(K, F, xw, s, y, y1, flip)
            ex = kind in ("first", "exam", "procedure")
            _slot(K, F, c, q, kind, w, no if kind in ("first", "exam") else off if kind == "office" and offs > 1 else 0)
            no += kind in ("first", "exam")
            off += kind == "office"
            flip = not flip if ex else False
            y = y1
    # the middle
    cx = (zx0 + zx1) / 2
    K.room(MIDDLE[c["core"]], cx, fb + (yb - fb) * .5 if not c["core"] else fb + 4.4, "clinic", "middle")
    if c["core"]:
        n = max(1, min(2, int((yb - fb - 13) // 13)))
        L = min(12.0, F.half((yb - fb - 13 - 4.5 * (n - 1)) / n))
        for i in range(n):
            K.item("CL-NURSE", cx, fb + 6.5 + (yb - PASS - fb - 6.5) * (i + .5) / n, 90, w=max(5, L))
    K.opening(back, (c["xh"] + c["xr"]) / 2, yb, "FT-OPEN5")
    F._staff(K, c, back, hall_l, zx0)


# ---------------------------------------------------------------- what a clinic is checked against
is_one = lambda m: any((e.get("type") or "") == "CL-TABLE" for e in m["els"])
is_exam = lambda nm: (nm or "").startswith(("Exam room", "Procedure"))


def exam_rooms(m, sol):
    """[{"name", "room", "sf", "clear": least clear way at the sides and foot of the table, "wide": the wider side, "sink"}] of each exam room."""
    E = {e["id"]: e for e in m["els"]}
    T = bim.types_of(m)
    out = []
    for s in sol["spaces"]:
        nm = (E[s["room"]].get("name") or "") if s["room"] else ""
        if not is_exam(nm):
            continue
        P = s["poly"]
        box = min(p[0] for p in P), min(p[1] for p in P), max(p[0] for p in P), max(p[1] for p in P)
        here = [(e, sol["els"][e["id"]]["plan"]["poly"]) for e in m["els"] if e["kind"] == "item" and G.inside(e["p"], P)]
        r = {"name": nm, "room": s["room"], "sf": s["area"], "poly": P, "sink": any(e["type"] == "I-SINK" for e, _ in here), "clear": None, "wide": 0, "table": None}
        t = next(((e, q) for e, q in here if e["type"] == "CL-TABLE"), None)
        if t:
            a = (min(p[0] for p in t[1]), min(p[1] for p in t[1]), max(p[0] for p in t[1]), max(p[1] for p in t[1]))
            solid = [(min(p[0] for p in q), min(p[1] for p in q), max(p[0] for p in q), max(p[1] for p in q)) for e, q in here if e["type"] in ("I-CASE", "CL-WORK")]
            ax = 0 if a[2] - a[0] > a[3] - a[1] else 1                # the way the table lies
            gap = {}
            for j, sgn in ((ax, -1), (ax, 1), (1 - ax, -1), (1 - ax, 1)):
                o = 1 - j
                edge = box[j + 2] if sgn > 0 else box[j]
                for b in solid:
                    if min(a[o + 2], b[o + 2]) - max(a[o], b[o]) > .05 and (b[j] >= a[j + 2] - .01 if sgn > 0 else b[j + 2] <= a[j] + .01):
                        edge = min(edge, b[j]) if sgn > 0 else max(edge, b[j + 2])
                gap[j, sgn] = abs(edge - (a[j + 2] if sgn > 0 else a[j]))
            ends, sides = sorted((gap[ax, -1], gap[ax, 1])), sorted((gap[1 - ax, -1], gap[1 - ax, 1]))
            r.update(clear=round(min(ends[1], *sides), 2), wide=round(sides[1], 2), foot=round(ends[1], 2), sides=[round(v, 2) for v in sides], table=t[0]["id"], box=a, lies=ax)
        out.append(r)
    return sorted(out, key=lambda r: (r["name"].startswith("Proc"), len(r["name"]), r["name"]))


def seat_count(m):
    T = bim.types_of(m)
    return sum(round(float(e.get("w") or T["CL-SEATS"]["w"]) / SEAT) for e in m["els"] if e.get("type") == "CL-SEATS")


def checks(m, sol):
    X = exam_rooms(m, sol)
    n = len(X)
    names = [e.get("name") or "" for e in m["els"] if e["kind"] == "room"]
    out = []
    if not X:
        return out
    small = min(X, key=lambda r: r["sf"])
    out.append([small["sf"] >= 80, f"The smallest exam room is {small['sf']:.0f} SF; 80 SF is a common least."])
    for r in X:
        if r["name"].startswith("Proc"):
            out.append([r["sf"] >= 100, f"The procedure room is {r['sf']:.0f} SF; 100 SF is a common least."])
    tight = min((r for r in X if r["clear"] is not None), key=lambda r: r["clear"], default=None)
    if tight:
        out.append([tight["clear"] >= 2.66, f"The exam tables have {_ft(tight['clear'])} or more clear at both sides and the foot; 2'-8\" is a common least."])
    dry = [r["name"] for r in X if not r["sink"]]
    out.append([not dry, f"{', '.join(dry)} has no hand sink." if dry else "Every exam room has a hand sink."])
    wide = [r for r in X if r["wide"] >= 5]
    out.append([bool(wide), f"{wide[0]['name']} has 5 ft beside the table for a wheelchair to turn." if wide else "No exam room has 5 ft beside the table for a wheelchair to turn."])
    s, n = seat_count(m), sum(r["name"].startswith("Exam") for r in X)
    out.append([s >= 2 * n, f"{s} seats in the waiting room for {n} exam rooms; two for each is a common least."])
    if n > 3:
        k = sum(q.startswith("Restroom") for q in names)
        out.append([k >= 2, f"{n} exam rooms ask for a patient restroom besides the public one; {k} restroom{'s' * (k != 1)} drawn."])
    return out


def _ft(v):
    q = round(v * 12)
    return f"{q // 12}'-{q % 12}\""
