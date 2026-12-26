"""Plan-and-profile sheets: one long wall per sheet or two short walls side by side. Plan strip rotated so the wall runs
left to right; profile with TW/BW labels at every profile point (the text Bidline reads) and the station axis below; a
schedule for the wall type underneath."""
import math
import pd_draw as G
from pd_draw import BLACK, GREY, LGREY, THIN, MED, HEAVY, WALL, tw, ft_in, sta
from pd_sheets import frame, view_title, boring_symbol, boring_xy
from pd_site import interp
from pd_walls import MB_LEN


def clip_seg(p, q, box):
    """Liang-Barsky: the part of segment pq inside box (x0, y0, x1, y1), or None."""
    x0, y0, x1, y1 = box
    dx, dy = q[0] - p[0], q[1] - p[1]
    t0, t1 = 0.0, 1.0
    for pp, qq in ((-dx, p[0] - x0), (dx, x1 - p[0]), (-dy, p[1] - y0), (dy, y1 - p[1])):
        if pp == 0:
            if qq < 0:
                return None
            continue
        t = qq / pp
        if pp < 0:
            if t > t1:
                return None
            t0 = max(t0, t)
        else:
            if t < t0:
                return None
            t1 = min(t1, t)
    return (p[0] + t0 * dx, p[1] + t0 * dy), (p[0] + t1 * dx, p[1] + t1 * dy)


class Strip:
    """Rotated plan view of one wall: page x along the chord, offsets to the left of stationing go up the page."""

    def __init__(self, w, x0, yc, ppf):
        self.w, self.x0, self.yc, self.ppf = w, x0, yc, ppf
        pts = w["al"].pts
        segs = list(zip(pts, pts[1:]))
        a, b = max(segs, key=lambda ab: math.hypot(ab[1][0] - ab[0][0], ab[1][1] - ab[0][1]))   # the longest leg runs level
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        self.p0 = pts[0]
        self.u = ((b[0] - a[0]) / L, (b[1] - a[1]) / L)
        self.n = (-self.u[1], self.u[0])
        xs = [self.loc(p)[0] for p in pts]
        ys = [self.loc(p)[1] for p in pts]
        self.xmin, self.xmax = min(xs), max(xs)
        self.ymid = (max(ys) + min(ys)) / 2

    def width(self):
        return (self.xmax - self.xmin) * self.ppf

    def north_dir(self):
        """Page direction of north (unit vector)."""
        a, b = self((0, 0)), self((0, 100))
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        return ((b[0] - a[0]) / L, (b[1] - a[1]) / L)

    def loc(self, p):
        dx, dy = p[0] - self.p0[0], p[1] - self.p0[1]
        return dx * self.u[0] + dy * self.u[1], dx * self.n[0] + dy * self.n[1]

    def __call__(self, p):
        x, y = self.loc(p)
        return (self.x0 + (x - self.xmin) * self.ppf, self.yc - (y - self.ymid) * self.ppf)


def draw_strip_features(sh, P, S, box):
    """Site features near the wall, clipped to the strip."""
    for f in P["features"]:
        if f["k"] in ("text",):
            continue
        pts = f["pts"]
        closed = f["k"] in ("poly", "pond")
        segs = list(zip(pts, pts[1:] + (pts[:1] if closed else [])))
        if f["k"] == "road":
            hw = f["w"] / 2
            lines = []
            for sgn in (-1, 1):
                off = []
                for i, (x, y) in enumerate(pts):
                    a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    L = math.hypot(dx, dy) or 1
                    off.append((x - sgn * dy / L * hw, y + sgn * dx / L * hw))
                lines.append(list(zip(off, off[1:])))
            segs = lines[0] + lines[1]
        col, wd, dash = GREY, 0.5, None
        if f["k"] == "poly" and f.get("style") == "bldg":
            col, wd = BLACK, 0.7
        if f["k"] == "poly" and f.get("style") == "prop":
            col, wd, dash = BLACK, 0.7, "[22 5 4 5] 0"
        if f["k"] == "contour":
            col, wd, dash = LGREY, 0.5, "[12 5] 0"
        if f["k"] == "pond":
            dash = "[10 3] 0"
        s = sh.shape()
        drew = False
        for p, q in segs:
            c = clip_seg(S(p), S(q), box)
            if c:
                s.draw_line(*c)
                drew = True
        if drew:
            s.finish(width=wd, color=col, dashes=dash, closePath=False)
            s.commit()
        if f["k"] == "rail":
            for g in (-2.35, 2.35):
                a, b = S((pts[0][0], pts[0][1] + g)), S((pts[-1][0], pts[-1][1] + g))
                c = clip_seg(a, b, box)
                if c:
                    sh.line(*c, w=0.6)
            lab = f["label"]
            a, b = S(pts[0]), S(pts[-1])
            c = clip_seg(a, b, box)
            if c:
                sh.text((c[0][0] + c[1][0]) / 2, (c[0][1] + c[1][1]) / 2 + 22, lab, size=8, color=GREY, align="c")
    for f in P["features"]:
        if f.get("label") and f.get("at") and f["k"] in ("poly", "pond", "road", "text"):
            x, y = S(f["at"])
            if box[0] + 60 < x < box[2] - 60 and box[1] + 12 < y < box[3] - 6:
                sh.text(x, y, f["label"], size=8, color=GREY, align="c")


def ticks_and_stations(sh, w, S, side_sign):
    """Ticks every 10 ft, labels every 50 ft on the exposed side."""
    s = math.ceil(w["b"] / 10) * 10
    while s <= w["e"] + 1e-6:
        a = S(w["al"].off(s, 0))
        big = abs(s % 50) < 1e-6
        b = S(w["al"].off(s, side_sign * (2.2 if big else 1.2)))
        sh.line(a, b, w=0.5)
        if big:
            c = S(w["al"].off(s, side_sign * 5.0))
            sh.text(c[0], c[1] + (4 if side_sign < 0 else 0), sta(s)[:-3] if s % 100 else sta(s)[:-3], size=7, align="c")
        s += 10


def plan_strip(sh, P, w, x0, x1, y0, y1, ppf, notes_side=True):
    box = (x0, y0, x1, y1)
    S = Strip(w, 0, (y0 + y1) / 2 + 6, ppf)
    S.x0 = x0 + ((x1 - x0) - S.width()) / 2
    draw_strip_features(sh, P, S, box)
    face_sign = 1 if w["face"] == "left" else -1          # exposed side in offset terms
    d = w["dsg"]
    # wall-type outlines
    if w["sys"] == "CIP":
        for p in d["panels"]:
            r = p["row"]
            for off in (face_sign * r["toe"], -face_sign * (r["tb"] + r["heel"])):
                a, b = S(w["al"].off(p["s0"], off)), S(w["al"].off(p["s1"], off))
                sh.line(a, b, w=0.6, dashes="[8 4] 0")
            a, b = S(w["al"].off(p["s1"], face_sign * r["toe"])), S(w["al"].off(p["s1"], -face_sign * (r["tb"] + r["heel"])))
            if p["s1"] < w["e"] - 1:
                sh.line(a, b, w=0.5 if not p["ej"] else 0.9, dashes=None if p["ej"] else "[3 2] 0")
        back = [S(w["al"].off(s, -face_sign * 1.0)) for s in (w["b"], w["e"])]
        sh.poly([S(w["al"].off(s, -face_sign * 1.0)) for s in [w["b"]] + [w["b"] + c for c in w["al"].cum[1:-1]] + [w["e"]]], w=0.7)
        mid = d["panels"][len(d["panels"]) // 2]
        lab = S(w["al"].off(mid["s0"], -face_sign * (mid["row"]["tb"] + mid["row"]["heel"] + 3)))
        sh.text(lab[0], lab[1] + (8 if face_sign > 0 else -2), "FOOTING (HEEL) LIMIT - WIDTH VARIES, SEE FOOTING SCHEDULE", size=7, color=GREY, align="c")
    elif w["sys"] == "SRW":
        for z in d["zones"]:
            L = z["dsg"]["L"]
            a, b = S(w["al"].off(z["s0"], -face_sign * L)), S(w["al"].off(z["s1"], -face_sign * L))
            sh.line(a, b, w=0.6, dashes="[8 4] 0")
        for z0, z1 in zip(d["zones"], d["zones"][1:]):
            if z0["dsg"]["L"] != z1["dsg"]["L"]:
                a, b = S(w["al"].off(z0["s1"], -face_sign * z0["dsg"]["L"])), S(w["al"].off(z0["s1"], -face_sign * z1["dsg"]["L"]))
                sh.line(a, b, w=0.6, dashes="[8 4] 0")
        sh.poly([S(w["al"].off(s, -face_sign * 1.0)) for s in [w["b"]] + [w["b"] + c for c in w["al"].cum[1:-1]] + [w["e"]]], w=0.6)
        z = d["zones"][len(d["zones"]) // 2]
        lab = S(w["al"].off(z["s0"], -face_sign * (z["dsg"]["L"] + 3)))
        sh.text(lab[0], lab[1] + (8 if face_sign > 0 else -2), "LIMIT OF REINFORCED ZONE (BID LAYOUT, SEE S-302)", size=7, color=GREY, align="c")
    elif w["sys"] == "MB":
        for z in d["zones"]:
            dep = z["dsg"]["depths"][0] / 12
            a, b = S(w["al"].off(z["s0"], -face_sign * dep)), S(w["al"].off(z["s1"], -face_sign * dep))
            sh.line(a, b, w=0.6, dashes="[6 3] 0")
        s = w["b"]
        while s < w["e"] - 0.1:
            a, b = S(w["al"].off(s, 0)), S(w["al"].off(s, -face_sign * 3.4))
            sh.line(a, b, w=0.3, color=GREY)
            s += MB_LEN
    elif w["sys"] == "SP":
        for p in d["piles"]:
            c = S(w["al"].off(p["sta"], -face_sign * 0.6))
            sh.rect(c[0] - 2.4, c[1] - 2.4, c[0] + 2.4, c[1] + 2.4, w=0.4, fill=BLACK)
            sh.circle(S(w["al"].off(p["sta"], -face_sign * 0.6)), d["d"] / 2 * S.ppf, w=0.35, color=GREY)
        sh.poly([S(w["al"].off(s, -face_sign * 1.4)) for s in (w["b"], w["e"])], w=0.6)
        if w.get("capbeam"):
            sh.poly([S(w["al"].off(s, -face_sign * 3.0)) for s in (w["b"], w["e"])], w=0.5, dashes="[6 3] 0")
    # the wall line (heavy), measured by the reader at the sheet scale
    sh.poly([S(p) for p in w["al"].pts], w=WALL, join=1)
    ticks_and_stations(sh, w, S, face_sign)
    # drainage outlets every 50 ft on the exposed side
    s = w["b"] + 25
    while s < w["e"]:
        a, b = S(w["al"].off(s, 0)), S(w["al"].off(s, face_sign * 4.0))
        sh.line(a, b, w=0.5, dashes="[4 2] 0")
        sh.arrow(b, a, size=5)
        s += 50
    # fence / barrier / rail line on top
    top_item = w.get("fence") or ("BARRIER" if w.get("barrier") else None) or w.get("rail")
    if top_item:
        pts = [S(w["al"].off(s, -face_sign * 0.4)) for s in [w["b"]] + [w["b"] + c for c in w["al"].cum[1:-1]] + [w["e"]]]
        sh.poly(pts, w=0.5, dashes="[2 3] 0")
    # begin / end callouts and the borings near the wall
    # callouts on the retained side, beyond the footing / reinforced zone
    back = {"CIP": max((p["row"]["tb"] + p["row"]["heel"]) for p in d["panels"]) if w["sys"] == "CIP" else 0,
            "SRW": max(z["dsg"]["L"] for z in d["zones"]) if w["sys"] == "SRW" else 0}.get(w["sys"], 6.0)
    a = S(w["al"].off(w["b"], -face_sign * (back + 4)))
    b = S(w["al"].off(w["e"], -face_sign * (back + 4)))
    dy = 4 if face_sign > 0 else 0
    sh.text(a[0], a[1] + dy, f"BEGIN {w['id']} STA {sta(w['b'])}", size=8, align="l")
    sh.text(b[0], b[1] + dy, f"END {w['id']} STA {sta(w['e'])}", size=8, align="r")
    for e_, s_ in ((w["al"].pts[0], w["b"]), (w["al"].pts[-1], w["e"])):
        p0 = S(e_)
        p1 = S(w["al"].off(s_, -face_sign * (back + 2.5)))
        sh.line(p0, p1, w=0.3, color=GREY)
    for bo in P["borings"]:
        if bo["wall"] == w["id"] and "xy" not in bo:
            c = S(boring_xy(P, bo))
            if box[0] < c[0] < box[2] and box[1] < c[1] < box[3]:
                boring_symbol(sh, c, bo["id"], dx=9, dy=-8)
    return S


def north_arrow(sh, x, y, d, r=17):
    """North arrow pointing along the page direction d."""
    ux, uy = d
    px, py = -uy, ux
    tip = (x + ux * (r - 3), y + uy * (r - 3))
    tail = (x - ux * r * 0.15, y - uy * r * 0.15)
    l = (x - ux * r * 0.45 + px * r * 0.35, y - uy * r * 0.45 + py * r * 0.35)
    rr = (x - ux * r * 0.45 - px * r * 0.35, y - uy * r * 0.45 - py * r * 0.35)
    sh.circle((x, y), r, w=MED)
    sh.poly([tip, l, tail], w=0.5, fill=BLACK, close=True)
    sh.poly([tip, rr, tail], w=0.5, close=True)
    sh.text(x + ux * (r + 9), y + uy * (r + 9) + 4, "N", size=11, f="nb", align="c")


# ------------------------------------------------------------------ profile
class Prof:
    def __init__(self, w, x0, ybot, ppf, vpf, el0):
        self.w, self.x0, self.ybot, self.ppf, self.vpf, self.el0 = w, x0, ybot, ppf, vpf, el0

    def X(self, s):
        return self.x0 + (s - self.w["b"]) * self.ppf

    def Y(self, el):
        return self.ybot - (el - self.el0) * self.vpf


def profile_range(w):
    d = w["dsg"]
    lo = min(bw for _, _, bw in w["pts"])
    if w["sys"] == "CIP":
        lo = min(p["bof"] for p in d["panels"])
    elif w["sys"] == "SP":
        lo = min(p["tip"] for p in d["piles"])
    elif w["sys"] in ("SRW", "MB"):
        lo = min(z["pad"] for z in d["zones"]) - 0.5
    hi = max(tw for _, tw, _ in w["pts"])
    return math.floor(lo / 5) * 5 - 5, hi


def draw_profile(sh, P, w, x0, x1, ytop, ybot, ppf):
    lo, top_el = profile_range(w)
    room = 52                                   # points above the top of wall for the TW/BW label row
    vft = 5
    for vft in (5, 10, 20):
        vpf = 72 / vft
        hi = math.ceil((top_el + room / vpf) / 5) * 5
        if (hi - lo) * vpf <= (ybot - ytop):
            break
    vpf = 72 / vft
    hi = math.ceil((top_el + room / vpf) / 5) * 5
    L = w["e"] - w["b"]
    px0 = x0 + ((x1 - x0) - L * ppf) / 2
    R = Prof(w, px0, ybot, ppf, vpf, lo)
    gx0, gx1 = R.X(w["b"]) - 30, R.X(w["e"]) + 30
    # grid
    s = sh.shape()
    el = lo
    while el <= hi + 1e-6:
        s.draw_line((gx0, R.Y(el)), (gx1, R.Y(el)))
        el += 5 if vft == 5 else 10
    st = math.ceil(w["b"] / 50) * 50
    while st <= w["e"]:
        s.draw_line((R.X(st), R.Y(lo)), (R.X(st), R.Y(hi)))
        st += 50
    s.finish(width=0.3, color=(0.8, 0.8, 0.8))
    s.commit()
    sh.rect(gx0, R.Y(hi), gx1, R.Y(lo), w=0.5)
    el = lo
    while el <= hi + 1e-6:
        sh.text(gx0 - 4, R.Y(el) + 3, f"{el:.0f}", size=7, align="r")
        sh.text(gx1 + 4, R.Y(el) + 3, f"{el:.0f}", size=7)
        el += 5 if vft == 5 else 10
    pts = w["pts"]
    X, Y = R.X, R.Y
    d = w["dsg"]
    # existing ground along the wall line
    if w["cf"] == "CUT":
        ex = [(s_, tw - 0.4) for s_, tw, _ in pts]
    else:
        ex = [(s_, bw + 0.4) for s_, _, bw in pts]
    sh.poly([(X(s_), Y(e)) for s_, e in ex], w=0.6, dashes="[9 4] 0", color=GREY)
    # wall body by type
    if w["sys"] == "CIP":
        for p in d["panels"]:
            r = p["row"]
            sh.rect(X(p["s0"]), Y(p["tof"]), X(p["s1"]), Y(p["bof"]), w=0.6, fill=(0.93, 0.93, 0.93))
            ss = [p["s0"]] + [q[0] for q in pts if p["s0"] < q[0] < p["s1"]] + [p["s1"]]
            poly = [(X(a), Y(interp(pts, a, 1))) for a in ss] + [(X(p["s1"]), Y(p["tof"])), (X(p["s0"]), Y(p["tof"]))]
            sh.poly(poly, w=0.7, close=True)
            if p["s1"] < w["e"] - 1:
                if p["ej"]:
                    for dx in (-1.2, 1.2):
                        sh.line((X(p["s1"]) + dx, Y(p["tof"])), (X(p["s1"]) + dx, Y(interp(pts, p["s1"], 1))), w=0.5)
                else:
                    sh.line((X(p["s1"]), Y(p["tof"])), (X(p["s1"]), Y(interp(pts, p["s1"], 1))), w=0.4, dashes="[3 2] 0")
        for p in d["panels"]:
            sh.text((X(p["s0"]) + X(p["s1"])) / 2, Y(p["bof"]) + 10, f"{p['bof']:.2f}", size=6.5, align="c")
        weep = w["b"] + 5
        while weep < w["e"]:
            sh.circle((X(weep), Y(interp(pts, weep, 2) + 0.8)), 1.6, w=0.4)
            weep += 10
        drain = [(X(p["s0"]), Y(p["tof"] + 0.5)) for p in d["panels"]] + [(X(w["e"]), Y(d["panels"][-1]["tof"] + 0.5))]
        sh.poly(drain, w=0.6, dashes="[10 3 2 3] 0")
        cap = "BOTTOM OF FOOTING ELEVATIONS SHOWN BELOW EACH PANEL; DOUBLE LINE = EXPANSION JOINT, DASHED = CONTRACTION JOINT"
    elif w["sys"] == "SRW":
        stairs = []
        for z in d["zones"]:
            sh.rect(X(z["s0"]), Y(z["pad"]), X(z["s1"]), Y(z["pad"] - 0.5), w=0.4, fill=(0.85, 0.85, 0.85))
            stairs += [(X(z["s0"]), Y(z["pad"])), (X(z["s1"]), Y(z["pad"]))]
            for l in z["dsg"]["layers"]:
                el = z["pad"] + l["z"]
                if el < min(interp(pts, z["s0"], 1), interp(pts, z["s1"], 1)) - 0.2:
                    sh.line((X(z["s0"]) + 0.5, Y(el)), (X(z["s1"]) - 0.5, Y(el)), w=0.45, dashes="[5 2] 0")
        sh.poly(stairs, w=0.7)
        for a, b in ((d["zones"][0], 0), (d["zones"][-1], 1)):
            s_ = a["s0"] if b == 0 else a["s1"]
            sh.line((X(s_), Y(a["pad"])), (X(s_), Y(interp(pts, s_, 1))), w=0.7)
        for z in d["zones"][::2]:
            sh.text((X(z["s0"]) + X(z["s1"])) / 2, Y(z["pad"] - 0.5) + 9, f"{z['pad']:.2f}", size=6.5, align="c")
        cap = "LEVELING PAD TOP ELEVATIONS SHOWN BELOW THE PAD (EVERY OTHER STEP); DASHED LINES = GEOGRID LAYERS (BID LAYOUT)"
    elif w["sys"] == "MB":
        outline_b, outline_t = [], []
        for z in d["zones"]:
            sh.rect(X(z["s0"]), Y(z["pad"]), X(z["s1"]), Y(z["pad"] - 0.5), w=0.4, fill=(0.85, 0.85, 0.85))
            for k in range(z["courses"]):
                yb, yt = z["pad"] + k * 1.5, z["pad"] + (k + 1) * 1.5
                if k < z["courses"] - 1:
                    sh.line((X(z["s0"]), Y(yt)), (X(z["s1"]), Y(yt)), w=0.3, color=GREY)
                s_ = z["s0"] + (MB_LEN / 2 if k % 2 else MB_LEN)
                while s_ < z["s1"] - 0.3:
                    sh.line((X(s_), Y(yb)), (X(s_), Y(yt)), w=0.25, color=GREY)
                    s_ += MB_LEN
            outline_b += [(X(z["s0"]), Y(z["pad"])), (X(z["s1"]), Y(z["pad"]))]
            outline_t += [(X(z["s0"]), Y(z["tw"])), (X(z["s1"]), Y(z["tw"]))]
        sh.poly(outline_b, w=0.7)
        sh.poly(outline_t, w=0.7)
        for z, s_ in ((d["zones"][0], d["zones"][0]["s0"]), (d["zones"][-1], d["zones"][-1]["s1"])):
            sh.line((X(s_), Y(z["pad"])), (X(s_), Y(z["tw"])), w=0.7)
        for z in d["zones"][::2]:
            sh.text((X(z["s0"]) + X(z["s1"])) / 2, Y(z["pad"] - 0.5) + 9, f"{z['pad']:.2f}", size=6.5, align="c")
        cap = ("PAD TOP ELEVATIONS SHOWN BELOW THE PAD; UNITS 18 IN. HIGH, JOINTS STAGGERED. THE TOP COURSE STEPS IN 18 IN. INCREMENTS AND "
               "MAY STAND UP TO 18 IN. ABOVE THE GRADE BEHIND THE WALL")
    else:
        for p in d["piles"]:
            sh.line((X(p["sta"]), Y(p["top"])), (X(p["sta"]), Y(p["tip"])), w=0.9)
            sh.circle((X(p["sta"]), Y(p["tip"])), 1.4, w=0.4, fill=BLACK)
            if p["no"] % 5 == 1 or p["no"] == len(d["piles"]):
                sh.text(X(p["sta"]), Y(p["tip"]) + 10, f"P{p['no']}", size=6.5, align="c")
        for a, b in zip(d["piles"], d["piles"][1:]):
            topl = min(a["tw"], b["tw"])
            el = max(a["bw"], b["bw"])
            while el < topl - 0.1:
                sh.line((X(a["sta"]) + 1, Y(el)), (X(b["sta"]) - 1, Y(el)), w=0.25, color=GREY)
                el += 2.0
        if w.get("capbeam"):
            sh.poly([(X(s_), Y(tw)) for s_, tw, _ in pts] + [(X(s_), Y(tw - 2.5)) for s_, tw, _ in reversed(pts)], w=0.6, close=True,
                    fill=(0.88, 0.88, 0.88))
        sh.poly([(X(p["sta"]), Y(p["tip"])) for p in d["piles"]], w=0.4, dashes="[4 3] 0", color=GREY)
        cap = "PILE TIPS JOINED BY THE DASHED LINE; P1, P6 ... PILE NUMBERS (SEE PILE SCHEDULE ON S-303); LAGGING PANELS 2 FT HIGH"
    # top of wall and finished grade at the face
    sh.poly([(X(s_), Y(tw)) for s_, tw, _ in pts], w=HEAVY)
    sh.poly([(X(s_), Y(bw)) for s_, _, bw in pts], w=0.9)
    if w["sys"] == "SP":
        pass
    # TW / BW labels at every profile point, in one row above the wall (read by Bidline)
    top = min(Y(tw) for _, tw, _ in pts)
    prev = None
    for s_, tw_, bw_ in pts:
        lift = 22 if prev is not None and X(s_) - X(prev) < 50 else 0
        sh.text(X(s_), top - 34 - lift, f"TW={tw_:.2f}", size=7, align="c")
        sh.text(X(s_), top - 24 - lift, f"BW={bw_:.2f}", size=7, align="c")
        sh.line((X(s_), top - 20 - lift), (X(s_), Y(tw_) - 2), w=0.25, color=GREY)
        prev = s_
    # station axis: profile points just below the frame, every 50 ft a row lower
    for s_, _, _ in pts:
        sh.text(X(s_), Y(lo) + 13, sta(s_), size=7, align="c", f="nb")
    st = math.ceil(w["b"] / 50) * 50
    while st <= w["e"]:
        sh.text(R.X(st), Y(lo) + 36, sta(st)[:-3], size=7, align="c", color=GREY)
        st += 50
    sh.text(gx0, Y(lo) + 52, "TOP OF WALL = HEAVY LINE; FINISHED GRADE AT THE FACE = MEDIUM LINE; EXISTING GROUND ALONG THE WALL LINE = "
                             "DASHED. " + cap, size=7, color=GREY)
    return R, vft, (top - 34)


def wall_title_block(sh, w, x, y, scale_plan, vft):
    sh.text(x, y, f"{w['id']} PROFILE", size=14, f="nb")
    tl = tw(f"{w['id']} PROFILE", 14, "nb")
    sh.line((x, y + 5), (x + tl, y + 5), w=HEAVY)
    sh.text(x, y + 20, f"MAX EXP HT = {w['hmax']:.1f}'   AVG EXP HT = {w['havg']:.2f}'", size=8)
    sh.text(x, y + 33, f"HORIZ 1\" = {scale_plan}'   VERT 1\" = {vft}'", size=8)


# ------------------------------------------------------------------ schedules under the profile
def cip_schedule(sh, w, x, y, width):
    rows = []
    for p in w["dsg"]["panels"]:
        r = p["row"]
        rows.append([str(p["i"]), f"{sta(p['s0'])} - {sta(p['s1'])}", f"{p['L']:.1f}", f"{r['Ht']:.0f}", ft_in(r["B"]), ft_in(r["toe"]),
                     ft_in(r["heel"]), ft_in(r["tf"]), ft_in(r["tb"]), f"{p['tof']:.2f}", f"{p['bof']:.2f}",
                     "EJ" if p["ej"] else ("CJ" if p["i"] < len(w["dsg"]["panels"]) else "END")])
    colw = [40, 150, 52, 56, 62, 58, 62, 58, 64, 72, 72, 46]
    scale = width / sum(colw)
    colw = [c * min(1, scale) for c in colw]
    sh.table(x, y, ["PANEL", "STATIONS", "LENGTH\n(FT)", "DESIGN\nH (FT)", "B", "TOE A", "HEEL C", "FTG T", "STEM T2", "TOP FTG\nEL.",
                    "BOT FTG\nEL.", "JOINT\nAT END"], rows, colw, rh=14.5, size=7.2, head_size=6.8, align=["c"] * 12,
             title=f"FOOTING SCHEDULE - {w['id']}")


def srw_schedule(sh, w, x, y, width):
    d = w["dsg"]
    groups = []
    for z in d["zones"]:
        key = (z["pad"], z["courses"])
        if groups and groups[-1]["key"] == key:
            groups[-1]["s1"] = z["s1"]
        else:
            groups.append(dict(key=key, s0=z["s0"], s1=z["s1"], z=z))
    rows = []
    for g in groups:
        z = g["z"]
        types = sorted({l["type"].replace("TYPE ", "") for l in z["dsg"]["layers"]})
        rows.append([f"{sta(g['s0'])} - {sta(g['s1'])}", f"{z['pad']:.2f}", str(z["courses"]), f"{z['Hd']:.2f}", str(len(z["dsg"]["layers"])),
                     f"{z['dsg']['L']:.1f}", "/".join(types)])
    colw = [150, 62, 56, 62, 52, 62, 56]
    half = len(rows) > 16
    if half:
        n = (len(rows) + 1) // 2
        sh.table(x, y, ["STATIONS", "PAD EL.", "COURSES", "H (FT)", "LAYERS", "GRID L\n(FT)", "TYPES"], rows[:n], colw, rh=14, size=7,
                 head_size=6.8, align=["c"] * 7, title=f"LEVELING PAD AND GEOGRID BID LAYOUT - {w['id']}")
        sh.table(x + sum(colw) + 20, y, ["STATIONS", "PAD EL.", "COURSES", "H (FT)", "LAYERS", "GRID L\n(FT)", "TYPES"], rows[n:], colw, rh=14,
                 size=7, head_size=6.8, align=["c"] * 7)
    else:
        sh.table(x, y, ["STATIONS", "PAD EL.", "COURSES", "H (FT)", "LAYERS", "GRID L\n(FT)", "TYPES"], rows, colw, rh=14, size=7,
                 head_size=6.8, align=["c"] * 7, title=f"LEVELING PAD AND GEOGRID BID LAYOUT - {w['id']}")


def mb_schedule(sh, w, x, y, width):
    d = w["dsg"]
    groups = []
    for z in d["zones"]:
        key = (z["pad"], z["courses"])
        if groups and groups[-1]["key"] == key:
            groups[-1]["s1"] = z["s1"]
        else:
            groups.append(dict(key=key, s0=z["s0"], s1=z["s1"], z=z))
    rows = [[f"{sta(g['s0'])} - {sta(g['s1'])}", f"{g['z']['pad']:.2f}", str(g["z"]["courses"]), f"{g['z']['tw']:.2f}",
             " / ".join(str(x) for x in g["z"]["dsg"]["depths"])] for g in groups]
    sh.table(x, y, ["STATIONS", "PAD EL.", "COURSES", "TOP OF UNITS\nEL.", "UNIT DEPTH BY COURSE (IN.)\nBOTTOM TO TOP"], rows, [150, 62, 58, 80, 190],
             rh=14, size=7, head_size=6.8, align=["c"] * 5, title=f"BLOCK SCHEDULE - {w['id']}")


def sp_summary(sh, w, x, y, width):
    d = w["dsg"]
    q = d["q"]
    rows = [["PILES", f"{q['piles']} @ {d['s']:.2f} FT O.C."], ["SECTION", q["section"]], ["SHAFT", f"{d['d'] * 12:.0f} IN. DIA."],
            ["EMBEDMENT", f"{min(p['emb'] for p in d['piles']):.1f} TO {max(p['emb'] for p in d['piles']):.1f} FT BELOW EXCAVATION"],
            ["LAGGING", "PRECAST CONCRETE, 6 IN. X 2 FT PANELS"], ["PILE SCHEDULE", "SHEET S-303"]]
    sh.table(x, y, ["ITEM", "SOLDIER PILES - " + w["id"]], rows, [110, 300], rh=16, size=7.5, head_size=7, align=["l", "l"],
             title=f"SOLDIER PILE SUMMARY - {w['id']}")


SCHED = {"CIP": cip_schedule, "SRW": srw_schedule, "MB": mb_schedule, "SP": sp_summary}


def wall_notes(P, w):
    n = []
    if w["sys"] == "CIP":
        n.append("FOOTINGS STEP IN 6 IN. INCREMENTS AT PANEL JOINTS; KEEP THE BOTTOM OF FOOTING AT LEAST "
                 f"{P['soil']['D']:.1f} FT BELOW FINISHED GRADE AT THE FACE.")
        n.append("WEEP HOLES: 3 IN. PVC AT 10 FT O.C., 9 IN. ABOVE FINISHED GRADE (DETAIL 2, S-501).")
        if w.get("finish"):
            n.append(f"{w['finish']} ON THE EXPOSED FACE FROM THE TOP OF WALL TO 1 FT BELOW FINISHED GRADE.")
    if w["sys"] == "SRW":
        n.append("GEOGRID LAYERS AND LENGTHS ARE THE BID LAYOUT; THE WALL DESIGNER'S SEALED DRAWINGS GOVERN.")
        n.append("CAP UNITS FULL LENGTH; STEP THE LEVELING PAD ONE COURSE AT A TIME.")
    if w["sys"] == "MB":
        n.append("BURY ONE FULL COURSE BELOW FINISHED GRADE; STEP THE PAD IN 18 IN. INCREMENTS.")
    if w["sys"] == "SP":
        n.append("INSTALL PILES BEFORE EXCAVATING; EXCAVATE IN LIFTS NOT OVER 4 FT AND PLACE LAGGING AS THE EXCAVATION ADVANCES.")
    n.append("UNDERDRAIN OUTLETS AT 50 FT O.C. (ARROWS ON THE PLAN) TO THE STORM SYSTEM OR DAYLIGHT (DETAIL 1, S-501).")
    return [f"- {t}" for t in n]          # dashes, not numbers: the numbered construction notes live on C-501


def pp_sheet(doc, P, walls, sheet_no, idx, total):
    sc = P["pp_scale"]
    ppf = 72 / sc
    title = " AND ".join(w["id"] for w in walls) + " PLAN AND PROFILE"
    sh = frame(doc, P, sheet_no, title, f'1" = {sc}\' (PLAN AND HORIZ.)', idx, total)
    n = len(walls)
    x_lo, x_hi = 80, 2170
    width = (x_hi - x_lo - 40 * (n - 1)) / n
    for i, w in enumerate(walls):
        x0 = x_lo + i * (width + 40)
        x1 = x0 + width
        # plan strip
        y0, y1 = 70, 480 if n == 1 else 470
        sh.text(x0 + 10, y0 + 22, f"{w['id']} PLAN", size=14, f="nb")
        sh.line((x0 + 10, y0 + 27), (x0 + 10 + tw(f"{w['id']} PLAN", 14, "nb"), y0 + 27), w=HEAVY)
        sh.text(x0 + 10, y0 + 42, f'SCALE: 1" = {sc}\'', size=8)
        S = plan_strip(sh, P, w, x0, x1, y0 + 50, y1, ppf)
        north_arrow(sh, x1 - 34, y0 + 40, S.north_dir(), r=17)
        sh.line((x0, y1 + 8), (x1, y1 + 8), w=0.5, color=GREY)
        # profile
        R, vft, label_top = draw_profile(sh, P, w, x0, x1, 600, 1230, ppf)
        wall_title_block(sh, w, max(x0 + 10, R.X(w["b"]) - 70), 545, sc, vft)
        # schedule and notes
        SCHED[w["sys"]](sh, w, x0 + 10, 1330, width - 20)
        nx = x0 + 10 if n == 2 else x0 + 1100
        ny = 1330 if n == 1 else 1330 + (len(w["dsg"].get("panels", [])) or 0) * 0 + 300
        if n == 1:
            sh.text(nx, ny - 8, f"{w['id']} NOTES:", size=11, f="nb")
            sh.note_list(nx, ny + 14, wall_notes(P, w), width - (nx - x0) - 20, size=8.5, gap=4)
    return sh
