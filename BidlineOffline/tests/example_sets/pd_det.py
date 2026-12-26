"""S-501 retaining wall details. The details that apply to the project are numbered in a fixed order (underdrain outlet first),
and the other sheets refer to them through P["det"]."""
import math
from pd_draw import BLACK, GREY, LGREY, THIN, MED, HEAVY, tw
from pd_sheets import frame
from pd_sec import XF, ground_hatch, CONC, REBAR, stack_labels

ORDER = ["underdrain", "weep", "joints", "fence", "barrier", "rail", "capbeam", "lagdrain", "srwcap", "blockcap", "swale"]
TITLES = {"underdrain": "UNDERDRAIN OUTLET", "weep": "WEEP HOLE", "joints": "STEM JOINTS (PLAN SECTIONS)",
          "fence": "FENCE ON TOP OF WALL", "barrier": "CONCRETE BARRIER AT TOP OF WALL", "rail": "PEDESTRIAN RAILING ON WALL",
          "capbeam": "SOLDIER PILE CAP BEAM", "lagdrain": "LAGGING DRAIN AND BASE OUTLET", "srwcap": "SEGMENTAL WALL CAP AND TOP OF WALL",
          "blockcap": "BLOCK WALL TOP AND GRADE BEHIND", "swale": "TOP OF WALL SWALE"}


def detail_keys(P):
    sy = {w["sys"] for w in P["walls"]}
    have = {"underdrain": True, "weep": "CIP" in sy, "joints": "CIP" in sy, "fence": any(w.get("fence") for w in P["walls"]),
            "barrier": any(w.get("barrier") for w in P["walls"]), "rail": any(w.get("rail") == "PEDESTRIAN" for w in P["walls"]),
            "capbeam": any(w.get("capbeam") for w in P["walls"]), "lagdrain": "SP" in sy, "srwcap": "SRW" in sy, "blockcap": "MB" in sy,
            "swale": True}
    keys = [k for k in ORDER if have[k]][:6]
    P["det"] = {k: i + 1 for i, k in enumerate(keys)}
    return keys


def ref(P, key):
    n = P.get("det", {}).get(key)
    return f"DETAIL {n}, S-501" if n else "S-501"


# ------------------------------------------------------------------ the details, each in a box (x0, y0, x1, y1)
def area(box, umin, umax, vmin, vmax, frac=0.50):
    """Drawing region on the left part of the box, scaled to fit; the label column starts at the returned x."""
    x0, y0, x1, y1 = box
    dw, dh = (x1 - x0) * frac - 30, (y1 - y0) - 110
    k = min(dw / (umax - umin), dh / (vmax - vmin), 72)
    ox = x0 + 30 + (dw - (umax - umin) * k) / 2 - umin * k
    oy = y0 + 40 + (dh - (vmax - vmin) * k) / 2 + vmax * k
    return XF(ox, oy, k), x0 + (x1 - x0) * frac + 20


def labels(sh, X, col, items, box, side="r"):
    stack_labels(sh, side, col, [(X(u, v), t) for (u, v), t in items], box[1] + 30, box[3] - 60)


def d_underdrain(sh, P, box):
    X, col = area(box, -4.5, 6.5, -0.6, 10.5)
    k = X.k
    ftg = [X(-3, 0), X(6, 0), X(6, 1.25), X(-3, 1.25)]
    stem = [X(0, 1.25), X(1.25, 1.25), X(1.0, 9), X(0, 9)]
    for p_ in (ftg, stem):
        sh.poly(p_, w=0, fill=CONC, close=True)
        sh.stipple(p_, step=10, seed=21)
        sh.poly(p_, w=HEAVY, close=True)
    ground_hatch(sh, X(-4.5, 3.0), X(0, 3.0))
    ground_hatch(sh, X(1.0, 9), X(6.5, 9))
    dr = [X(1.25, 1.25), X(3.4, 1.25), X(3.4, 2.5), X(2.2, 2.5), X(2.0, 8), X(1.05, 8)]
    sh.gravel(dr, step=7, seed=22)
    sh.poly(dr, w=0.5, close=True, dashes="[3 2] 0")
    sh.circle(X(2.3, 1.65), 0.17 * k, w=0.9, fill=(1, 1, 1))
    sh.line(X(2.3, 1.85), X(-2.6, 2.85), w=0.8)
    sh.line(X(2.3, 1.45), X(-2.6, 2.45), w=0.8)
    sh.rect(*X(-3.6, 3.0), *X(-1.6, 2.7), w=0.7, fill=CONC)
    labels(sh, X, col, [((2.3, 1.85), ["4 IN. PERFORATED PVC UNDERDRAIN IN", "DRAINAGE AGGREGATE (FULL LENGTH)"]),
                        ((0.6, 2.33), ["SOLID 4 IN. PVC OUTLET THROUGH A SLEEVE", "IN THE STEM AT 50 FT O.C., 1 PERCENT", "MIN. SLOPE TO THE FRONT"]),
                        ((-2.6, 2.65), ["RODENT SCREEN; 2 FT X 2 FT CONCRETE", "SPLASH PAD, OR CONNECT TO THE STORM", "SYSTEM WHERE SHOWN"]),
                        ((-4.0, 3.0), ["FINISHED GRADE"]),
                        ((2.0, 6.0), ["12 IN. DRAINAGE AGGREGATE"])], box)
    sh.text(box[0] + 30, box[3] - 40, "AT SEGMENTAL, BLOCK AND SOLDIER PILE WALLS THE OUTLET PASSES UNDER THE LEVELING PAD OR", size=8)
    sh.text(box[0] + 30, box[3] - 28, "THROUGH THE LAGGING, AT THE SAME SPACING AND SLOPE.", size=8)


def d_weep(sh, P, box):
    X, col = area(box, -2.5, 3.0, -0.3, 4.5)
    stem = [X(0, 0), X(1.4, 0), X(1.33, 4.5), X(0, 4.5)]
    sh.poly(stem, w=0, fill=CONC, close=True)
    sh.stipple(stem, step=10, seed=23)
    sh.poly(stem, w=HEAVY, close=True)
    ground_hatch(sh, X(-2.5, 1.2), X(0, 1.2))
    sh.line(X(-0.1, 2.05), X(1.45, 2.2), w=0.8)
    sh.line(X(-0.1, 1.80), X(1.45, 1.95), w=0.8)
    pocket = [X(1.4, 1.5), X(2.6, 1.5), X(2.6, 2.7), X(1.37, 2.7)]
    sh.gravel(pocket, step=7, seed=24)
    sh.poly(pocket, w=0.6, close=True, dashes="[3 2] 0")
    sh.dim_v(X(-0.6, 0)[0], X(0, 1.92)[1], X(0, 1.2)[1], "9\"", side="l")
    labels(sh, X, col, [((0.7, 2.1), ["3 IN. PVC SCH 40 WEEP PIPE AT 10 FT O.C.,", "SLOPED 1/4 IN. PER FT TO THE FACE"]),
                        ((2.3, 2.5), ["1 CF NO. 57 STONE WRAPPED IN", "NONWOVEN GEOTEXTILE AT EACH WEEP"]),
                        ((-1.8, 1.2), ["FINISHED GRADE"])], box)


def d_joints(sh, P, box):
    x0, y0, x1, y1 = box
    k = 46
    col = x0 + (x1 - x0) * 0.60
    for j, (ttl, exp) in enumerate((("CONTRACTION JOINT", False), ("EXPANSION JOINT", True))):
        X = XF(x0 + 30, y0 + 190 + j * 260, k)
        if exp:
            for a, b, sd in ((0, 3.96, 27), (4.04, 7.5, 28)):
                r = [X(a, 0), X(b, 0), X(b, 1.33), X(a, 1.33)]
                sh.poly(r, w=0, fill=CONC, close=True)
                sh.stipple(r, step=10, seed=sd)
                sh.poly(r, w=HEAVY, close=True)
            sh.rect(*X(3.96, 1.33), *X(4.04, 0), w=0.5, fill=(0.6, 0.6, 0.6))
            sh.poly([X(3.96, 0.45), X(3.70, 0.45), X(3.70, 0.88), X(3.96, 0.88)], w=0.5, dashes="[2 1.5] 0")
            for v in (0.2, 1.13):
                sh.line(X(0.2, v), X(3.8, v), w=REBAR)
                sh.line(X(4.2, v), X(7.3, v), w=REBAR)
            items = [((4.0, 1.2), ["3/4 IN. PREFORMED JOINT FILLER FULL DEPTH;", "BACKER ROD AND SEALANT EACH FACE"]),
                     ((3.72, 0.66), ["2X4 SHEAR KEY"]), ((3.8, 0.2), ["BARS STOP 2 IN. CLEAR OF THE JOINT"])]
        else:
            for a, b, sd in ((0, 4.0, 25), (4.0, 7.5, 26)):
                r = [X(a, 0), X(b, 0), X(b, 1.33), X(a, 1.33)]
                sh.poly(r, w=0, fill=CONC, close=True)
                sh.stipple(r, step=10, seed=sd)
            sh.poly([X(0, 0), X(3.94, 0), X(4.0, 0.06), X(4.06, 0), X(7.5, 0)], w=HEAVY)
            sh.poly([X(0, 1.33), X(3.94, 1.33), X(4.0, 1.27), X(4.06, 1.33), X(7.5, 1.33)], w=HEAVY)
            sh.line(X(4.0, 0.06), X(4.0, 1.27), w=0.4, dashes="[2 2] 0")
            for v in (0.2, 1.13):
                sh.line(X(0.2, v), X(7.3, v), w=REBAR)
            items = [((4.0, 1.30), ["3/4 IN. V-GROOVE EACH FACE (FORMED)"]),
                     ((6.0, 1.13), ["HORIZONTAL BARS CONTINUOUS", "THROUGH THE JOINT"])]
        sh.text(X(3.75, 0)[0], X(0, 1.33)[1] - 16, ttl, size=9, f="nb", align="c")
        stack_labels(sh, "r", col, [(X(u, v), t) for (u, v), t in items], X(0, 1.33)[1] - 40, X(0, 0)[1] + 90)
    sh.text(x0 + 30, y1 - 40, "CONTRACTION JOINTS AT 30 FT MAX. AND EXPANSION JOINTS AT 90 FT MAX. AT THE PANEL ENDS SHOWN ON THE", size=8)
    sh.text(x0 + 30, y1 - 28, "PROFILES. CONTINUE EXPANSION JOINTS THROUGH THE FOOTING.", size=8)


def d_fence(sh, P, box):
    kinds = sorted({w["fence"] for w in P["walls"] if w.get("fence")})
    X, col = area(box, -0.8, 8.5, -1.0, 8.0, frac=0.52)
    stem = [X(0, 0), X(1.0, 0), X(1.0, 4), X(0, 4)]
    sh.poly(stem, w=0, fill=CONC, close=True)
    sh.stipple(stem, step=10, seed=31)
    sh.poly(stem, w=HEAVY, close=True)
    ground_hatch(sh, X(1.0, 4), X(3.0, 4))
    sh.rect(*X(0.38, 4), *X(0.62, 2.5), w=0.5, dashes="[2 1.5] 0")
    sh.line(X(0.5, 2.6), X(0.5, 7.5), w=1.2)
    sh.line(X(0.5, 7.5), X(1.6, 7.5), w=0.6)
    s_ = sh.shape()
    for i in range(7):
        s_.draw_line(X(0.5, 4.2 + i * 0.5), X(1.5, 4.2 + i * 0.5 + 0.4))
    s_.finish(width=0.3, color=GREY)
    s_.commit()
    sh.text(X(0.5, 0)[0], X(0, -0.6)[1], "AT CIP WALLS", size=8, f="nb", align="c")
    for i in range(6):
        sh.rect(*X(4.0 + i * 0.06, i * 0.67 + 0.67), *X(4.0 + i * 0.06 + 1.0, i * 0.67), w=0.6, fill=(0.82, 0.82, 0.82))
    ground_hatch(sh, X(5.4, 4.02), X(8.5, 4.02))
    ftg = [X(6.6, 4.02), X(7.4, 4.02), X(7.4, 0.5), X(6.6, 0.5)]
    sh.poly(ftg, w=0, fill=CONC, close=True)
    sh.poly(ftg, w=0.7, close=True)
    sh.line(X(7.0, 1.0), X(7.0, 7.5), w=1.2)
    sh.text(X(5.5, 0)[0], X(0, -0.6)[1], "AT SEGMENTAL AND BLOCK WALLS", size=8, f="nb", align="c")
    labels(sh, X, col, [((1.0, 7.3), [f"{' / '.join(kinds)} FENCE, 42 IN. HIGH", "(LIMITS ON THE WALL SCHEDULE)"]),
                        ((0.5, 3.2), ["POST IN A 6 IN. DIA. CORE-DRILLED HOLE,", "18 IN. DEEP, NON-SHRINK GROUT"]),
                        ((7.4, 2.0), ["POST IN A 12 IN. DIA. X 3 FT-6 IN. CONCRETE", "FOOTING, 3 FT BEHIND THE FACE; CUT", "GEOGRID ONLY AS APPROVED"]),
                        ((7.0, 6.0), ["POSTS AT 8 FT O.C. MAX.; ONE POST EACH", "SIDE OF EVERY WALL JOINT"])], box)


def d_barrier(sh, P, box):
    X, col = area(box, -1.0, 9.0, -3.5, 4.0)
    bar = [X(0, 0), X(2.0, 0), X(1.25, 3.5), X(0.25, 3.5)]
    slab = [X(-0.2, 0), X(8, 0), X(8, -1.0), X(-0.2, -1.0)]
    for p_, sd in ((bar, 41), (slab, 42)):
        sh.poly(p_, w=0, fill=CONC, close=True)
        sh.stipple(p_, step=10, seed=sd)
        sh.poly(p_, w=HEAVY, close=True)
    for i in range(3):
        sh.rect(*X(-0.15 + i * 0.06, -1.0 - i * 0.67), *X(0.85 + i * 0.06, -1.67 - i * 0.67), w=0.6, fill=(0.82, 0.82, 0.82))
    ground_hatch(sh, X(2.0, 0), X(9.0, 0))
    sh.poly([X(1.5, 0.3), X(1.5, -0.8), X(7.6, -0.8)], w=REBAR)
    labels(sh, X, col, [((1.6, 2.0), ["CONCRETE BARRIER (NJDOT SINGLE SLOPE,", "TL-4), CAST ON THE MOMENT SLAB OR", "THE CIP STEM WHERE SHOWN"]),
                        ((5.5, -0.5), ["REINFORCED MOMENT SLAB, 12 IN. X 8 FT,", "IN 20 FT SECTIONS, SEPARATE FROM THE WALL"]),
                        ((0.4, -1.8), ["WALL UNITS BELOW (SEE S-302)"])], box)


def d_rail(sh, P, box):
    X, col = area(box, -1.5, 4.0, -0.3, 8.0)
    stem = [X(0, 0), X(1.0, 0), X(1.0, 4), X(0, 4)]
    sh.poly(stem, w=0, fill=CONC, close=True)
    sh.stipple(stem, step=10, seed=33)
    sh.poly(stem, w=HEAVY, close=True)
    ground_hatch(sh, X(1.0, 4), X(4, 4))
    sh.rect(*X(0.25, 4.05), *X(0.75, 4.0), w=0.6, fill=BLACK)
    sh.line(X(0.5, 4.05), X(0.5, 7.5), w=1.1)
    sh.line(X(0.2, 7.5), X(1.2, 7.5), w=1.1)
    sh.line(X(0.5, 5.8), X(1.1, 5.8), w=0.8)
    for u in (0.4, 0.6):
        sh.line(X(u, 3.4), X(u, 4.05), w=0.5, dashes="[2 1] 0")
    sh.dim_v(X(-0.8, 0)[0], X(0, 7.5)[1], X(0, 4.0)[1], "42\"", side="l")
    labels(sh, X, col, [((0.9, 7.5), ["ALUMINUM PEDESTRIAN RAILING, 42 IN. HIGH,", "4 IN. MAX. OPENINGS, POSTS AT 6 FT O.C."]),
                        ((0.5, 4.05), ["BASE PLATE ON 4 STAINLESS ADHESIVE ANCHORS,", "5 IN. EMBEDMENT, 4 IN. MIN. EDGE DISTANCE"])], box)


def d_capbeam(sh, P, box):
    X, col = area(box, -1.5, 5.0, -3.8, 3.0)
    cb = [X(-0.5, 0), X(2.5, 0), X(2.5, 2.5), X(-0.5, 2.5)]
    sh.poly(cb, w=0, fill=CONC, close=True)
    sh.stipple(cb, step=10, seed=35)
    sh.poly(cb, w=HEAVY, close=True)
    sh.line(X(0, 2.0), X(0, -3.5), w=HEAVY)
    sh.line(X(2.0, 2.0), X(2.0, -3.5), w=HEAVY)
    for u in (-0.2, 2.2):
        for v in (0.25, 2.25):
            sh.circle(X(u, v), 3, w=0.4, fill=BLACK)
    sh.poly([X(-0.3, 0.15), X(2.3, 0.15), X(2.3, 2.35), X(-0.3, 2.35), X(-0.3, 0.15)], w=REBAR)
    lag = [X(0.08, 0), X(0.58, 0), X(0.58, -3.5), X(0.08, -3.5)]
    sh.poly(lag, w=0.6, fill=(0.80, 0.80, 0.80), close=True)
    ground_hatch(sh, X(2.5, 2.5), X(5, 2.5))
    labels(sh, X, col, [((2.4, 2.2), ["CONCRETE CAP BEAM, 3 FT WIDE X 2.5 FT DEEP,", "4,000 PSI, CONTINUOUS OVER THE PILES"]),
                        ((2.2, 0.25), ["4 - #6 LONGITUDINAL WITH #4 STIRRUPS", "AT 12 IN. O.C."]),
                        ((2.0, 1.0), ["PILE EMBEDDED 2 FT INTO THE CAP BEAM", "(TOP OF PILE 6 IN. BELOW THE TOP OF CAP)"]),
                        ((0.3, -2.0), ["PRECAST LAGGING BELOW"])], box)


def d_lagdrain(sh, P, box):
    X, col = area(box, -3.5, 2.5, -0.5, 6.5)
    lag = [X(0.0, 0), X(0.5, 0), X(0.5, 6), X(0.0, 6)]
    sh.poly(lag, w=0, fill=(0.80, 0.80, 0.80), close=True)
    sh.poly(lag, w=0.8, close=True)
    for v in (2, 4):
        sh.line(X(0, v), X(0.5, v), w=0.4)
    sh.line(X(0.6, 5.8), X(0.6, 0.2), w=0.7, dashes="[4 2] 0")
    ground_hatch(sh, X(-3.5, 0), X(0, 0))
    sh.circle(X(1.0, 0.3), 0.17 * X.k, w=0.9, fill=(1, 1, 1))
    sh.line(X(1.0, 0.15), X(-1.8, 0.0), w=0.8)
    labels(sh, X, col, [((0.6, 4.0), ["PREFABRICATED GEOCOMPOSITE DRAIN, FULL", "HEIGHT, CONTINUOUS BEHIND THE LAGGING"]),
                        ((1.0, 0.3), ["4 IN. PERFORATED COLLECTOR AT THE BASE;", "SOLID OUTLET THROUGH THE LAGGING AT 50 FT"]),
                        ((-1.6, 0.0), ["TO THE STORM SYSTEM OR A", "SPLASH PAD AT THE FACE"]),
                        ((0.25, 5.0), ["PRECAST LAGGING"])], box)


def d_srwcap(sh, P, box):
    X, col = area(box, -0.5, 6.0, -0.3, 4.4)
    for i in range(5):
        sh.rect(*X(i * 0.0625, i * 0.67 + 0.67), *X(i * 0.0625 + 1.0, i * 0.67), w=0.6, fill=(0.82, 0.82, 0.82))
    sh.rect(*X(0.25, 3.68), *X(1.25, 3.35), w=0.8, fill=(0.70, 0.70, 0.70))
    cap = [X(1.3, 3.68), X(4.5, 3.68), X(4.5, 2.7), X(1.3, 2.7)]
    sh.hatch(cap, spacing=4, ang=0, color=GREY)
    ground_hatch(sh, X(1.3, 3.68), X(6, 3.9))
    sh.line(X(1.1, 2.68), X(5.5, 2.68), w=0.8, dashes="[6 2] 0")
    labels(sh, X, col, [((0.8, 3.6), ["CAP UNIT, 1 IN. OVERHANG, BONDED WITH", "CONCRETE ADHESIVE"]),
                        ((3.5, 3.2), ["12 IN. LOW-PERMEABILITY SOIL CAP; SLOPE", "THE GRADE AWAY FROM THE WALL AT 2 PERCENT"]),
                        ((4.5, 2.68), ["TOP GEOGRID LAYER WITHIN 1 COURSE OF", "THE TOP OF THE WALL"])], box)


def d_blockcap(sh, P, box):
    X, col = area(box, -0.5, 8.0, -0.3, 5.0)
    for i, d_ in enumerate((60, 41, 41)):
        u = i * 1.625 / 12
        sh.rect(*X(u, i * 1.5 + 1.5), *X(u + d_ / 12, i * 1.5), w=0.8, fill=CONC)
    ground_hatch(sh, X(0.3 + 41 / 12 + 0.6, 4.0), X(8.0, 4.0))
    labels(sh, X, col, [((0.4 + 41 / 12, 4.4), ["TOP UNIT MAY STAND UP TO 18 IN. ABOVE THE", "GRADE BEHIND THE WALL (UNITS STEP IN", "18 IN. INCREMENTS)"]),
                        ((6.0, 4.0), ["GRADE BEHIND THE WALL SLOPED AWAY AT", "2 PERCENT MIN."])], box)


def d_swale(sh, P, box):
    X, col = area(box, -0.5, 7.0, -0.3, 3.6)
    stem = [X(0, 0), X(1.0, 0), X(1.0, 3), X(0, 3)]
    sh.poly(stem, w=0, fill=CONC, close=True)
    sh.poly(stem, w=HEAVY, close=True)
    sw = [X(1.0, 3), X(2.0, 2.75), X(3.0, 3.0), X(3.0, 2.7), X(2.0, 2.45), X(1.0, 2.7)]
    sh.poly(sw, w=0, fill=CONC, close=True)
    sh.poly(sw, w=0.8, close=True)
    ground_hatch(sh, X(3.0, 3.0), X(7, 3.4))
    labels(sh, X, col, [((2.0, 2.75), ["4 IN. CONCRETE SWALE, 4 FT WIDE, BEHIND THE", "WALL WHERE THE GRADE SLOPES TO THE WALL"])], box)


DRAW = {"underdrain": d_underdrain, "weep": d_weep, "joints": d_joints, "fence": d_fence, "barrier": d_barrier, "rail": d_rail,
        "capbeam": d_capbeam, "lagdrain": d_lagdrain, "srwcap": d_srwcap, "blockcap": d_blockcap, "swale": d_swale}


def s501(doc, P, idx, total):
    sh = frame(doc, P, "S-501", "RETAINING WALL DETAILS", "AS NOTED", idx, total)
    keys = detail_keys(P)
    cols, rows = 3, 2
    bw, bh = (2140 - 60) / cols, (1660 - 70) / rows
    for i, k in enumerate(keys):
        c, r = i % cols, i // cols
        x0, y0 = 60 + c * bw, 70 + r * bh
        DRAW[k](sh, P, (x0, y0, x0 + bw - 30, y0 + bh - 90))
        sh.title_mark(x0 + 10, y0 + bh - 40, str(i + 1), TITLES[k], "SCALE: NOT TO SCALE" if k in ("underdrain",) else "SCALE: AS SHOWN", "S-501")
        if c < cols - 1:
            sh.line((x0 + bw - 10, y0 + 10), (x0 + bw - 10, y0 + bh - 10), w=0.4, color=LGREY)
    sh.line((60, 70 + bh), (2140, 70 + bh), w=0.4, color=LGREY)
    return sh
