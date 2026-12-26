"""Design calculations behind the example drawings, with the methods the estimating workbook's Geotechnical Check uses
(Das & Sobhan, Principles of Geotechnical Engineering, 9th ed.: Rankine and Coulomb earth pressure, Ch. 13; general
bearing-capacity equation, Ch. 16; retaining-wall checks as in Das & Sivakugan, Principles of Foundation Engineering).

The drawings are fictional bid examples: these routines make their proportions, reinforcing and embedments credible and
consistent with the soil report, not a sealed design.
"""
import math

GC = 150.0            # concrete, pcf
FY, FC = 60000.0, 4000.0
BARS = {4: 0.20, 5: 0.31, 6: 0.44, 7: 0.60, 8: 0.79, 9: 1.00}       # area, sq in
BAR_D = {4: 0.5, 5: 0.625, 6: 0.75, 7: 0.875, 8: 1.0, 9: 1.128}       # diameter, in
BAR_W = {4: 0.668, 5: 1.043, 6: 1.502, 7: 2.044, 8: 2.670, 9: 3.400}  # lb/ft


def r_up(v, step):
    return math.ceil(v / step - 1e-9) * step


def rankine_ka(phi, beta=0.0):
    b, p = math.radians(beta), math.radians(phi)
    if beta == 0:
        return math.tan(math.radians(45 - phi / 2)) ** 2
    return math.cos(b) * (math.cos(b) - math.sqrt(max(0, math.cos(b) ** 2 - math.cos(p) ** 2))) / \
        (math.cos(b) + math.sqrt(max(0, math.cos(b) ** 2 - math.cos(p) ** 2)))


def coulomb_ka(phi, delta, beta=0.0):
    p, d, b = (math.radians(x) for x in (phi, delta, beta))
    return math.cos(p) ** 2 / (math.cos(d) * (1 + math.sqrt(max(0, math.sin(d + p) * math.sin(p - b)) / (math.cos(d) * math.cos(b)))) ** 2)


def kp(phi):
    return math.tan(math.radians(45 + phi / 2)) ** 2


def bearing_factors(phi):
    p = math.radians(phi)
    nq = math.tan(math.radians(45 + phi / 2)) ** 2 * math.exp(math.pi * math.tan(p))
    nc = (nq - 1) / math.tan(p) if phi > 0 else 5.14
    ng = 2 * (nq + 1) * math.tan(p)
    return nc, nq, ng


# ------------------------------------------------------------------ cast-in-place cantilever
def cip_check(Ht, B, tf, tt, tb, heel, soil, q=0.0, D=3.0):
    """Stability of a cantilever wall per foot: Ht from the bottom of the footing to the top of the wall.
    Returns FS overturning, FS sliding, e, q max, q min, sum V, Pa."""
    g1, g2 = soil["g1"], soil["g2"]
    kh = soil["efp"] / g1 if soil.get("efp") else rankine_ka(soil["phi1"])
    toe = B - heel - tb
    hs = Ht - tf
    # weights and arms about the toe
    parts = []
    parts.append((tt * hs * GC, toe + tb - tt / 2))                       # stem, vertical back face: rectangle at the back
    parts.append(((tb - tt) * hs / 2 * GC, toe + (tb - tt) * 2 / 3))     # front batter triangle
    parts.append((B * tf * GC, B / 2))                                    # footing
    parts.append((heel * hs * g1, B - heel / 2))                          # soil over the heel
    V = sum(w for w, _ in parts)
    MR = sum(w * x for w, x in parts)
    Pa = 0.5 * kh * g1 * Ht ** 2 + q * kh * Ht
    MO = 0.5 * kh * g1 * Ht ** 2 * Ht / 3 + q * kh * Ht * Ht / 2
    mu = soil.get("mu") or math.tan(math.radians(2 / 3 * soil["phi2"]))
    c2 = soil.get("c2", 0.0)
    res = V * mu + (0 if soil.get("mu") else 2 / 3 * c2 * B)
    if soil.get("mu") and c2:
        res = min(V * mu, V * math.tan(math.radians(2 / 3 * soil["phi2"])) + 2 / 3 * c2 * B)
    e = B / 2 - (MR - MO) / V
    qmax = V / B * (1 + 6 * e / B)
    qmin = V / B * (1 - 6 * e / B)
    return dict(FSO=MR / MO, FSS=res / Pa, e=e, qmax=qmax, qmin=qmin, V=V, Pa=Pa, kh=kh, MO=MO, MR=MR)


def seismic_case(c, Ht, soil, B):
    """Seed & Whitman increment 3/8 kh gamma H^2 at 0.6 H on top of the static case (targets 1.5 overturning, 1.1 sliding,
    resultant within B/4)."""
    kh = soil.get("seis_kh") or 0
    if not kh:
        return True, None
    dP = 3 / 8 * kh * soil["g1"] * Ht ** 2
    MO = c["MO"] + dP * 0.6 * Ht
    FSO = c["MR"] / MO
    FSS = c["FSS"] * c["Pa"] / (c["Pa"] + dP)
    e = B / 2 - (c["MR"] - MO) / c["V"]
    return (FSO >= 1.5 and FSS >= 1.1 and e <= B / 4), dict(FSO_E=FSO, FSS_E=FSS, e_E=e)


def cip_size(Ht, soil, q=0.0, D=3.0, heel_share=0.60, targets=(2.0, 1.5)):
    """Smallest footing (3 in steps) that meets overturning, sliding, the middle third and the allowable bearing, with the
    workbook's proportions: stem 1 ft at the top and 0.09 Ht at the base, footing 0.10 Ht thick, heel 60 percent."""
    tt = 1.0
    tb = max(1.0, r_up(0.09 * Ht * 12, 1) / 12)
    tf = max(1.0, r_up(0.1 * Ht, 0.25))
    B = r_up(0.45 * Ht, 0.25)
    while B < 2.0 * Ht:
        heel = r_up(heel_share * B, 0.25)
        if B - heel - tb < 1.0:
            heel = B - tb - 1.0
        c = cip_check(Ht, B, tf, tt, tb, heel, soil, q, D)
        ok_e, sc = seismic_case(c, Ht, soil, B)
        if c["FSO"] >= targets[0] and c["FSS"] >= targets[1] and c["e"] <= B / 6 and c["qmax"] <= soil["qall"] and ok_e:
            return dict(Ht=Ht, B=B, tf=tf, tt=tt, tb=tb, heel=heel, toe=B - heel - tb, **c, **(sc or {}))
        B += 0.25
    raise ValueError(f"no footing up to 2H for Ht={Ht}")


def bar_pick(as_req, t_in, choices=(5, 6, 7, 8, 9), spacings=(12, 10, 8, 6)):
    """Bar size and spacing (in) giving at least as_req sq in per ft: the widest spacing that works, then the smallest bar
    (fewer bars to place), as detailers usually choose."""
    for s in spacings:
        for b in choices:
            a = BARS[b] * 12 / s
            if a >= as_req:
                return (b, s, BAR_W[b] * 12 / s, a)
    return None


def flexure_as(Mu_ftlb, d_in, b_in=12.0):
    """Steel area (sq in per ft) for a factored moment, phi = 0.9, rectangular stress block."""
    Mu = Mu_ftlb * 12.0
    phi = 0.9
    # Mu = phi As fy (d - As fy / (2 * 0.85 fc b))
    a_ = FY ** 2 / (2 * 0.85 * FC * b_in)
    bq = -FY * d_in
    cq = Mu / phi
    disc = bq * bq - 4 * a_ * cq
    As = (-bq - math.sqrt(max(disc, 0))) / (2 * a_)
    As_min = max(3 * math.sqrt(FC) / FY, 200 / FY) * b_in * d_in
    return max(As, min(As_min, 4 / 3 * As))


def cip_reinforcing(dsg, soil, q):
    """Stem back-face verticals, heel top bars and toe bottom bars for one design height (service moments x 1.6)."""
    g1 = soil["g1"]
    kh = dsg["kh"]
    hs = dsg["Ht"] - dsg["tf"]
    Mu_stem = 1.6 * (0.5 * kh * g1 * hs ** 2 * hs / 3 + q * kh * hs * hs / 2)
    d_stem = dsg["tb"] * 12 - 2.0 - 0.5
    v1 = bar_pick(flexure_as(Mu_stem, d_stem), dsg["tb"] * 12)
    B, toe, tb, heel, tf = dsg["B"], dsg["toe"], dsg["tb"], dsg["heel"], dsg["tf"]
    qx = lambda X: dsg["qmax"] + (dsg["qmin"] - dsg["qmax"]) * X / B     # bearing pressure, X from the toe
    n = 40
    # heel: soil, heel and surcharge down, bearing pressure up; moment about the back face of the stem
    Mh = 0.0
    for i in range(n):
        x = (i + 0.5) * heel / n
        Mh += (hs * g1 + tf * GC + q - qx(toe + tb + x)) * x * heel / n
    # toe: bearing pressure up, toe slab down; moment about the front face of the stem
    Mt = 0.0
    for i in range(n):
        x = (i + 0.5) * toe / n
        Mt += (qx(toe - x) - tf * GC) * x * toe / n
    d_f = tf * 12 - 3.0 - 0.5
    smin = 0.0018 * 12 * tf * 12 / 2
    f1 = bar_pick(max(flexure_as(1.6 * max(Mh, 0), d_f), smin), tf * 12)
    f2 = bar_pick(max(flexure_as(1.6 * max(Mt, 0), d_f), smin), tf * 12)
    return dict(V1=v1, F1=f1, F2=f2, Mu_stem=Mu_stem, Mu_heel=1.6 * Mh, Mu_toe=1.6 * Mt)


def cip_table(max_total, soil, q, D, step=2.0, first=8.0, heel_share=0.60):
    """Design table rows for total heights in steps up to the tallest panel."""
    rows = []
    h = first
    top = r_up(max_total, step)
    while h <= top + 1e-9:
        d = cip_size(h, soil, q, D, heel_share)
        d.update(cip_reinforcing(d, soil, q))
        rows.append(d)
        h += step
    return rows


# ------------------------------------------------------------------ soldier pile (cantilever), as the workbook checks it
def sp_embedment(H, soil, d, s, q=0.0, fs_p=1.5, pass_w=3.0, inc=1.2):
    """Embedment below the excavation: moment balance about the tip with Rankine pressures (active on the lagging above the
    excavation at spacing s, on the shaft d below; passive on min(3d, s) with FS on Kp), solved by Newton; x 1.2."""
    g1, g2 = soil["g1"], soil["g2"]
    kh = soil["efp"] / g1 if soil.get("efp") else rankine_ka(soil["phi1"])
    kpe = kp(soil["phi2"]) / fs_p
    bp = min(pass_w * d, s)
    a = g2 * kpe * bp / 6 - g1 * kh * d / 6
    b = -g1 * kh * d * H / 2 - q * kh * d / 2
    c = -0.5 * g1 * kh * H ** 2 * s - q * kh * H * s
    e0 = -g1 * kh * H ** 3 * s / 6 - q * kh * s * H ** 2 / 2
    x = 10 * H
    for _ in range(40):
        f = a * x ** 3 + b * x ** 2 + c * x + e0
        fp = 3 * a * x ** 2 + 2 * b * x + c
        x -= f / fp
    return inc * x, x


def sp_moment(H, soil, s, q=0.0):
    """Maximum moment per pile (ft-lb) for picking the section: cantilever with the point of zero shear below the excavation
    (simplified: the moment of the active load about the excavation level, plus 30 percent)."""
    g1 = soil["g1"]
    kh = soil["efp"] / g1 if soil.get("efp") else rankine_ka(soil["phi1"])
    M = s * (0.5 * kh * g1 * H ** 2 * H / 3 + q * kh * H * H / 2)
    return 1.3 * M


# ------------------------------------------------------------------ segmental (MSE) walls - bid layout only
GRID_TYPES = [("TYPE 1", 1100), ("TYPE 2", 1650), ("TYPE 3", 2400), ("TYPE 4", 3300)]   # long-term design strength, lb/ft


def srw_layout(Hd, course_in=8.0, every=2, rule=0.7, Lmin=4.0, phi_r=34, g_r=125, q=0.0, first_in=8.0):
    """Geogrid layers for a design height Hd (leveling pad to top of wall, ft): elevations above the pad (ft), type by the
    tributary force with a factor of safety of 1.5, and the length L = max(rule x H, Lmin) rounded up to the half foot."""
    ka = rankine_ka(phi_r)
    nC = round(Hd * 12 / course_in)
    zs = []
    z = first_in / 12
    while z < Hd - course_in / 12 * 0.99:
        zs.append(round(z, 3))
        z += every * course_in / 12
    if zs and Hd - zs[-1] > every * course_in / 12:
        zs.append(round(Hd - course_in / 12, 3))
    L = max(r_up(rule * Hd, 0.5), Lmin)
    out = []
    for i, z in enumerate(zs):
        lo = 0 if i == 0 else (zs[i - 1] + z) / 2
        hi = Hd if i == len(zs) - 1 else (z + zs[i + 1]) / 2
        depth = Hd - z
        T = (ka * g_r * depth + ka * q) * (hi - lo)
        typ = next((nm for nm, s in GRID_TYPES if s >= 1.5 * T), GRID_TYPES[-1][0])
        out.append(dict(z=z, T=T, type=typ))
    return dict(Hd=Hd, courses=nC, L=L, layers=out)


# ------------------------------------------------------------------ large precast block gravity walls
def block_design(Hd, soil, q=0.0, course=1.5, setback_in=1.625, emb=1.5):
    """Unit depths by course (in): the smallest set of 28/41/60 in units that meets overturning and sliding with Coulomb
    pressure on the back of the units (delta = 2/3 phi), counting the passive resistance of the buried course (half the
    cohesion on clay). Returns depth per course from the bottom."""
    g1 = soil["g1"]
    kp2 = kp(soil["phi2"]) if soil["phi2"] > 0 else 1.0
    Pp = 0.5 * kp2 * soil["g2"] * emb ** 2 + 2 * (soil.get("c2", 0) / 2) * math.sqrt(kp2) * emb
    gb = 125.0
    n = max(1, math.ceil(Hd / course - 1e-9))
    for plan in ([28], [41], [41, 28], [60, 41], [60, 41, 28], [60, 60, 41], [60, 60, 41, 41]):
        depths = []
        for i in range(n):
            frac = i / n
            k = min(int(frac * len(plan)), len(plan) - 1)
            depths.append(plan[k])
        depths[-1] = min(depths[-1], 41) if n > 1 else depths[-1]
        H = n * course
        delta = 2 / 3 * soil["phi1"]
        ka = soil["efp"] / g1 if soil.get("efp") else coulomb_ka(soil["phi1"], delta)
        Pa = 0.5 * ka * g1 * H ** 2 + q * ka * H
        Ph = Pa * (1 if soil.get("efp") else math.cos(math.radians(delta)))
        Pv = 0 if soil.get("efp") else Pa * math.sin(math.radians(delta))
        V, MR, x0 = 0.0, 0.0, 0.0
        for i, dpt in enumerate(depths):
            w = dpt / 12 * course * gb
            xs = i * setback_in / 12
            V += w
            MR += w * (xs + dpt / 24)
        B = depths[0] / 12
        back = (n - 1) * setback_in / 12 + depths[-1] / 12
        MR += Pv * max(B, back)
        V += Pv
        MO = 0.5 * ka * g1 * H ** 2 * H / 3 * (1 if soil.get("efp") else math.cos(math.radians(delta))) + q * ka * H * H / 2
        mu = soil.get("mu") or math.tan(math.radians(2 / 3 * soil["phi2"]))
        FSO, FSS = MR / MO, (V * mu + Pp) / Ph
        if FSO >= 2.0 and FSS >= 1.5:
            return dict(n=n, H=H, depths=depths, FSO=FSO, FSS=FSS, Pp=Pp)
    return dict(n=n, H=n * course, depths=[60] * n, FSO=None, FSS=None, geogrid=True)
