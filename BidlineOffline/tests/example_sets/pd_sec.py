"""Typical sections with their design tables: S-301 cast-in-place cantilever, S-302 segmental (geogrid) walls, S-303 soldier
piles with the pile schedule, S-304 large-block gravity walls. Sections are drawn to scale from a representative design row;
the tables carry every row the project uses."""
import math
import pd_draw as G
from pd_draw import BLACK, GREY, LGREY, FILLG, THIN, MED, HEAVY, tw, ft_in, sta
from pd_sheets import frame
import pd_design as D
from pd_walls import MB_LEN

CONC = (0.90, 0.90, 0.90)
REBAR = 0.9


class XF:
    """Section coordinates (ft, v up) to the page."""

    def __init__(self, ox, oy, k):
        self.ox, self.oy, self.k = ox, oy, k

    def __call__(self, u, v):
        return (self.ox + u * self.k, self.oy - v * self.k)

    def poly(self, pts):
        return [self(u, v) for u, v in pts]


def scale_for(height_ft, width_ft, box_h, box_w):
    """Largest standard architectural scale that fits."""
    for k, txt in ((36, '1/2" = 1\'-0"'), (27, '3/8" = 1\'-0"'), (18, '1/4" = 1\'-0"'), (13.5, '3/16" = 1\'-0"'), (9, '1/8" = 1\'-0"')):
        if height_ft * k <= box_h and width_ft * k <= box_w:
            return k, txt
    return 9, '1/8" = 1\'-0"'


def title(sh, x, y, num, text, scale, ref):
    sh.title_mark(x, y, num, text, "SCALE: " + scale, ref)


LW_L, LW_R = 255, 300          # room for the label columns left and right of a section


def place(box, umin, umax, vmin, vmax, extra_h=150):
    """Scale and origin for a section whose extent in feet is (umin..umax, vmin..vmax): label columns on both sides, centered."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0 - LW_L - LW_R - 40, y1 - y0 - extra_h
    k, scale = 9, '1/8" = 1\'-0"'
    for kk, txt in ((36, '1/2" = 1\'-0"'), (27, '3/8" = 1\'-0"'), (18, '1/4" = 1\'-0"'), (13.5, '3/16" = 1\'-0"'), (9, '1/8" = 1\'-0"')):
        if (umax - umin) * kk <= bw and (vmax - vmin) * kk <= bh:
            k, scale = kk, txt
            break
    sx = (bw - (umax - umin) * k) / 2
    sy = (bh - (vmax - vmin) * k) / 2
    X = XF(x0 + LW_L + 20 + sx - umin * k, y0 + 30 + sy + vmax * k, k)
    return X, k, scale


def break_line(sh, X, u, v0, v1):
    """Vertical break line (zigzag at mid-height) where a section is cut off."""
    a, b = X(u, v0), X(u, v1)
    ym = (a[1] + b[1]) / 2
    sh.poly([a, (a[0], ym + 9), (a[0] - 6, ym + 4), (a[0] + 6, ym - 4), (a[0], ym - 9), b], w=0.5)


def excavation(sh, X, u0, v0, v_top, u_cut):
    """1H:1V excavation line from (u0, v0), stopped at the break u_cut."""
    u1 = min(u0 + (v_top - v0), u_cut)
    sh.poly([X(u0, v0), X(u1, v0 + (u1 - u0))], w=0.6, dashes="[10 4] 0")
    return u1, v0 + (u1 - u0)


def stack_labels(sh, side, x, items, y_lo, y_hi, size=8, gap=12):
    """Leaders to a column of labels: items [(target point, [lines])]; labels keep their order and never overlap."""
    items = sorted(items, key=lambda it: it[0][1])
    hs = [len(t) * size * 1.25 for _, t in items]
    ys = []
    for (tgt, _), h in zip(items, hs):
        y = max(tgt[1] - h / 2, (ys[-1] + hs[len(ys) - 1] + gap) if ys else y_lo)
        ys.append(y)
    over = (ys[-1] + hs[-1]) - y_hi if ys else 0
    if over > 0:
        for i in reversed(range(len(ys))):
            lim = y_hi - hs[i] if i == len(ys) - 1 else ys[i + 1] - gap - hs[i]
            ys[i] = min(ys[i], lim)
    for (tgt, lines), y, h in zip(items, ys, hs):
        frm = (x, y + h / 2 - size * 0.3)
        sh.leader(frm, tgt, lines, size=size, align="l" if side == "r" else "r")


def ground_hatch(sh, a, b, side=1, w=MED):
    """Earth symbol along a ground line from a to b (hatching on the soil side: side=1 below)."""
    sh.line(a, b, w=w)
    L = math.hypot(b[0] - a[0], b[1] - a[1])
    if L < 10:
        return
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    nx, ny = -uy * side, ux * side
    if ny < 0:
        nx, ny = -nx, -ny
    s = sh.shape()
    t = 5
    while t < L - 5:
        p = (a[0] + ux * t, a[1] + uy * t)
        s.draw_line(p, (p[0] + nx * 6 - ux * 4, p[1] + ny * 6 - uy * 4))
        t += 10
    s.finish(width=THIN, color=BLACK)
    s.commit()


def bar_txt(b):
    return f"#{b[0]} @ {b[1]}"


def notes_block(sh, x, y, head, notes, width, size=9):
    sh.text(x, y, head, size=11, f="nb")
    return sh.note_list(x, y + 20, [f"{i + 1}. {t}" for i, t in enumerate(notes)], width, size=size, gap=5)


def criteria_table(sh, x, y, rows, w0=150, w1=470, title_="DESIGN BASIS (SEE ALSO SHEET G-002)"):
    out = []
    for k, v in rows:
        lines = sh.wrap(v, w1 - 10, 7.5)
        out.append((k, lines))
    sh.text(x, y - 8, title_, size=11, f="nb")
    yy = y
    sh.rect(x, y, x + w0 + w1, y + 4 + sum(len(l) * 10.5 + 7 for _, l in out), w=0.6)
    for k, lines in out:
        h = len(lines) * 10.5 + 7
        sh.text(x + 5, yy + 12, k, size=7.5, f="nb")
        for i, ln in enumerate(lines):
            sh.text(x + w0 + 5, yy + 12 + i * 10.5, ln, size=7.5)
        yy += h
        sh.line((x, yy + 2), (x + w0 + w1, yy + 2), w=0.4)
    sh.line((x + w0, y), (x + w0, yy + 4), w=0.4)
    return yy + 4


def soil_rows(P, extra=()):
    s = P["soil"]
    rows = []
    if s.get("efp"):
        rows.append(("RETAINED SOIL", f"EQUIVALENT FLUID PRESSURE {s['efp']} PCF (ACTIVE), γ = {s['g1']} PCF"))
    else:
        rows.append(("RETAINED SOIL", f"φ' = {s['phi1']}°, γ = {s['g1']} PCF, RANKINE ACTIVE PRESSURE"))
    if s["phi2"] > 0:
        rows.append(("FOUNDATION SOIL", f"φ' = {s['phi2']}°, γ = {s['g2']} PCF"))
    else:
        rows.append(("FOUNDATION SOIL", f"UNDRAINED SHEAR STRENGTH {s['c2']:,} PSF (φ = 0), γ = {s['g2']} PCF"))
    rows.append(("BEARING / SLIDING", f"NET ALLOWABLE BEARING {s['qall']:,} PSF; BASE FRICTION COEFFICIENT {s['mu']:.2f}"))
    rows.append(("EMBEDMENT", f"{s['D']:.1f} FT MIN. BELOW FINISHED GRADE AT THE FACE (FROST DEPTH {s['frost_in']} IN.)"))
    if s.get("seis_kh"):
        rows.append(("SEISMIC", f"HORIZONTAL COEFFICIENT kh = {s['seis_kh']:.2f} (MONONOBE-OKABE / SEED & WHITMAN), FS 1.5 OT, 1.1 SL"))
    rows += list(extra)
    return rows


# ====================================================================================================== S-301 CIP
def cip_section(sh, P, box, row, q, finish=False, fence=False):
    Ht, B, toe, heel, tf, tb, tt = row["Ht"], row["B"], row["toe"], row["heel"], row["tf"], row["tb"], 1.0
    Dm = P["soil"]["D"]
    ex0 = tb + heel + 1.0
    umin, umax = -toe - 5, tb + heel + 7
    X, k, scale = place(box, umin, umax, -3.2, Ht + 3.0)
    back = lambda v: tb + (tt - tb) * (v - tf) / (Ht - tf)
    eu, ev = excavation(sh, X, ex0, -0.5, Ht, umax)
    ground_hatch(sh, X(back(Ht), Ht), X(umax, Ht))
    break_line(sh, X, umax, -1.0, Ht + 0.5)
    for u in (tb + 2, tb + 5, tb + 8, tb + 11):
        sh.arrow(X(u, Ht + 0.1), X(u, Ht + 2.0), size=6)
    sh.line(X(tb + 2, Ht + 2.0), X(tb + 11, Ht + 2.0), w=0.5)
    sh.text(X(tb + 6.5, Ht + 2.3)[0], X(0, Ht + 2.3)[1], f"SURCHARGE q = {q:.0f} PSF (DESIGN)", size=8, align="c")
    ground_hatch(sh, X(-toe - 5, Dm), X(0, Dm))
    ground_hatch(sh, X(-toe - 1.5, 0), X(-toe, 0))
    ground_hatch(sh, X(tb + heel, 0), X(ex0 + 0.6, 0))
    sh.line(X(-toe, 0), X(tb + heel, 0), w=MED)
    v_top = Ht - 1.0
    dr = [X(back(tf), tf), X(tb + 2.2, tf), X(tb + 2.2, tf + 1.2), X(back(tf + 1.2) + 1.0, tf + 1.2), X(back(v_top) + 1.0, v_top),
          X(back(v_top), v_top)]
    sh.gravel(dr, step=7)
    sh.poly(dr, w=0.5, close=True, dashes="[3 2] 0")
    cap = [X(back(v_top), v_top), X(back(v_top) + 1.0, v_top), X(back(Ht) + 1.6, Ht), X(back(Ht), Ht)]
    sh.hatch(cap, spacing=4, ang=0, color=GREY)
    ftg = [X(-toe, 0), X(tb + heel, 0), X(tb + heel, tf), X(-toe, tf)]
    stem = [X(0, tf), X(tb, tf), X(tt, Ht), X(0, Ht)]
    sh.poly(ftg, w=0, fill=CONC, close=True)
    sh.poly(stem, w=0, fill=CONC, close=True)
    sh.stipple(ftg, step=10, seed=3)
    sh.stipple(stem, step=10, seed=4)
    sh.poly(ftg, w=HEAVY, close=True)
    sh.poly(stem, w=HEAVY, close=True)
    if finish:
        s = sh.shape()
        v = tf + 0.25
        while v < Ht - 0.1:
            s.draw_line(X(0, v), X(-0.06, v + 0.12))
            v += 0.5
        s.finish(width=0.4, color=BLACK)
        s.commit()
    kw = [X(tb / 2 - 0.15, tf), X(tb / 2 - 0.15, tf - 0.125), X(tb / 2 + 0.15, tf - 0.125), X(tb / 2 + 0.15, tf)]
    sh.poly(kw, w=0.5, dashes="[2 1.5] 0")
    pc = X(tb + 1.1, tf + 0.35)
    sh.circle(pc, 0.17 * k, w=0.9, fill=(1, 1, 1))
    for a_ in range(0, 360, 60):
        r0, r1 = 0.08 * k, 0.15 * k
        sh.line((pc[0] + r0 * math.cos(math.radians(a_)), pc[1] + r0 * math.sin(math.radians(a_))),
                (pc[0] + r1 * math.cos(math.radians(a_)), pc[1] + r1 * math.sin(math.radians(a_))), w=0.4)
    vw = Dm + 0.75
    sh.line(X(-0.05, vw + 0.06), X(back(vw) + 0.05, vw + 0.16), w=0.6)
    sh.line(X(-0.05, vw - 0.18), X(back(vw) + 0.05, vw - 0.08), w=0.6)
    if fence:
        sh.line(X(0.5, Ht), X(0.5, Ht + 3.5), w=1.1)
        sh.line(X(0.5, Ht + 3.5), X(0.5 + 0.6, Ht + 3.5), w=0.6)
        sh.rect(*X(0.5 - 0.2, Ht), *X(0.5 + 0.2, Ht - 1.2), w=0.4, dashes="[2 1.5] 0")
    c2, c3 = 2 / 12, 3 / 12
    bk = lambda v: back(v) - c2
    sh.poly([X(bk(Ht - c2), Ht - c2), X(bk(tf), tf), X(back(tf) - c2, c3 + 0.1), X(back(tf) - c2 + 1.6, c3 + 0.1)], w=REBAR)
    sh.poly([X(c2, Ht - c2), X(c2, tf - 0.4), X(c2 - 0.9, tf - 0.4)], w=REBAR)
    sh.line(X(-toe + c3, tf - c2 - 0.05), X(tb + heel - c3, tf - c2 - 0.05), w=REBAR)
    sh.line(X(-toe + c3, c3 + 0.05), X(tb + heel - c3, c3 + 0.05), w=REBAR)
    s = sh.shape()
    v = tf + 0.6
    while v < Ht - 0.3:
        for u in (c2 + 0.09, bk(v) - 0.09):
            s.draw_circle(X(u, v), 1.7)
        v += 1.0
    u = -toe + 0.6
    while u < tb + heel - 0.4:
        for vv in (tf - c2 - 0.14, c3 + 0.14):
            s.draw_circle(X(u, vv), 1.7)
        u += 1.0
    s.finish(width=0.4, color=BLACK, fill=BLACK)
    s.commit()
    # dimensions
    yb = X(0, 0)[1]
    sh.dim_h(X(-toe, 0)[0], X(0, 0)[0], yb + 30, "A (TOE)", ext_from=yb)
    sh.dim_h(X(0, 0)[0], X(tb, 0)[0], yb + 30, "T2", ext_from=yb)
    sh.dim_h(X(tb, 0)[0], X(tb + heel, 0)[0], yb + 30, "C (HEEL)", ext_from=yb)
    sh.dim_h(X(-toe, 0)[0], X(tb + heel, 0)[0], yb + 60, "B (FOOTING WIDTH)", ext_from=yb + 30)
    xl = X(-toe - 5, 0)[0]
    sh.dim_v(X(-toe, 0)[0] - 22, X(0, tf)[1], X(0, 0)[1], "T", ext_from=X(-toe, 0)[0])
    sh.dim_v(xl + 14, X(0, Ht)[1], X(0, 0)[1], "H (DESIGN HEIGHT)", ext_from=X(0, Ht)[0])
    sh.dim_v(xl + 40, X(0, Dm)[1], X(0, 0)[1], f"D = {Dm:.1f}' MIN.", ext_from=X(-toe, 0)[0] - 26)
    sh.dim_v(xl + 40, X(0, Ht)[1], X(0, Dm)[1], "EXPOSED HEIGHT (PROFILES)", ext_from=X(0, Ht)[0])
    yt = X(0, Ht)[1]
    sh.dim_h(X(0, Ht)[0], X(tt, Ht)[0], yt - 14, "T1 = 1'-0\"", ext_from=yt)
    sh.text(X(-toe, 0)[0], yb + 90, "CLEAR COVER: 2 IN. FORMED SURFACES, 3 IN. CAST AGAINST EARTH", size=8)
    # labels, left and right columns
    y_lo, y_hi = X(0, Ht + 3.0)[1], X(0, -1.0)[1]
    left = [(X(0.1, vw), ["3 IN. PVC WEEP HOLES AT 10 FT O.C.,", "9 IN. ABOVE FINISHED GRADE (DETAIL 2, S-501)"]),
            (X(c2 + 0.05, Ht * 0.72), ["#4 @ 12 FRONT FACE VERTICALS", "#4 @ 12 HORIZONTALS EACH FACE"]),
            (X(-toe + 0.8, tf - c2 - 0.05), ["F1 BARS, TOP OF FOOTING (SEE TABLE)", "#5 @ 12 LONGITUDINAL, TOP AND BOTTOM"]),
            (X(-toe + 1.4, c3 + 0.05), ["F2 BARS, BOTTOM OF FOOTING (SEE TABLE)"]),
            (X(tb / 2 - 0.1, tf), ["CONSTRUCTION JOINT WITH 2X4 KEYWAY"]),
            (X(-toe - 2.5, Dm), ["FINISHED GRADE AT THE FACE"]),
            (X(0.02, Ht - 0.3), ["TOP OF WALL (ELEVATIONS ON THE PROFILES)"])]
    if finish:
        left.append((X(-0.03, Ht * 0.5), ["FORM LINER FINISH WHERE NOTED ON THE", "WALL SCHEDULE (SHEET C-501)"]))
    if fence:
        left.append((X(0.5, Ht + 2.6), ["FENCE ON TOP OF WALL WHERE NOTED", f"(DETAIL {P.get('det', {}).get('fence', '')}, S-501)"]))
    right = [(X(back(Ht - 0.5) + 1.2, Ht - 0.5), ["12 IN. LOW-PERMEABILITY SOIL CAP"]),
             (X(bk(Ht * 0.80), Ht * 0.80), ["V1 BARS, BACK FACE (SEE TABLE)"]),
             (X(back(Ht * 0.55) + 0.55, Ht * 0.55), ["12 IN. DRAINAGE AGGREGATE (NO. 57 STONE)", "WRAPPED IN NONWOVEN GEOTEXTILE"]),
             (X(ex0 + (ev + 0.5) * 0.6 + 0.2, -0.5 + (ev + 0.5) * 0.6), ["LIMIT OF EXCAVATION AND STRUCTURAL BACKFILL",
                                                                         "(1H:1V SHOWN; SLOPE PER OSHA AND THE", "GEOTECHNICAL REPORT)"]),
             (X(back(Ht * 0.30) + 2.0, Ht * 0.30), ["COMPACTED STRUCTURAL BACKFILL", "(SELECT GRANULAR FILL)"]),
             ((pc[0] + 6, pc[1] + 2), ["4 IN. PERFORATED PVC UNDERDRAIN; SOLID OUTLET", "AT 50 FT O.C. (DETAIL 1, S-501)"]),
             (X(tb + heel * 0.6, -0.05), ["SUBGRADE OBSERVED BY THE GEOTECHNICAL ENGINEER;", "UNDERCUT UNSUITABLE SOIL (GENERAL NOTE 5)"])]
    stack_labels(sh, "l", X(umin, 0)[0] - 8, left, y_lo, y_hi)
    stack_labels(sh, "r", X(umax, 0)[0] + 8, right, y_lo, y_hi + 40)
    return X, k, scale, (X(umin, 0)[0], X(0, -3.2)[1])


def cip_table_sheet(sh, P, rows, x, y):
    data = []
    for r in rows:
        data.append([f"{r['Ht']:.0f}", ft_in(r["B"]), ft_in(r["toe"]), ft_in(r["heel"]), ft_in(r["tf"]), ft_in(r["tb"]), bar_txt(r["V1"]),
                     bar_txt(r["F1"]), bar_txt(r["F2"]), f"{r['FSO']:.2f}", f"{r['FSS']:.2f}", f"{r['e']:.2f}", f"{r['qmax']:,.0f}"])
    head = ["DESIGN\nH (FT)", "B", "A\n(TOE)", "C\n(HEEL)", "T\n(FTG)", "T2\n(STEM)", "V1\nBARS", "F1\nBARS", "F2\nBARS", "FS\nOVERT.",
            "FS\nSLIDING", "ECC. e\n(FT)", "MAX. BRG.\n(PSF)"]
    colw = [44, 50, 46, 48, 42, 46, 52, 52, 52, 48, 48, 44, 58]
    return sh.table(x, y, head, data, colw, rh=18, size=8, head_size=7, align=["c"] * 13, title="CANTILEVER WALL DESIGN TABLE")


def s301(doc, P, out, idx, total):
    sh = frame(doc, P, "S-301", "CAST-IN-PLACE CANTILEVER WALLS - TYPICAL SECTION AND DESIGN TABLE", "AS NOTED", idx, total)
    rows = out["cip_table"]
    walls = [w for w in P["walls"] if w["sys"] == "CIP"]
    used = sorted({p["row"]["Ht"] for w in walls for p in w["dsg"]["panels"]})
    rep = next((r for r in rows if r["Ht"] >= 14), rows[-1]) if max(used) >= 14 else next(r for r in rows if r["Ht"] == max(used))
    fin = [w for w in walls if w.get("finish")]
    fence = any(w.get("fence") for w in walls)
    X, k, scale, (tx, ty) = cip_section(sh, P, (50, 80, 1500, 1640), rep, out["cip_q"], finish=bool(fin), fence=fence)
    title(sh, tx - 40, min(ty + 60, 1640), "1", "TYPICAL CANTILEVER WALL SECTION", scale + f" (DRAWN FOR DESIGN H = {rep['Ht']:.0f} FT)", "S-301")
    x = 1530
    yb = cip_table_sheet(sh, P, rows, x, 120)
    yb = sh.para(x, yb + 16, "WALLS USE THE ROW EQUAL TO OR NEXT ABOVE THE REQUIRED DESIGN HEIGHT; THE ROW FOR EACH FOOTING PANEL IS IN THE "
                            "FOOTING SCHEDULES ON THE PLAN AND PROFILE SHEETS. ROWS USED ON THIS PROJECT: " +
                 ", ".join(f"{h:.0f}" for h in used) + " FT.", 630, size=8)
    extra = [("SURCHARGE", f"{out['cip_q']:.0f} PSF UNIFORM BEHIND THE WALL"),
             ("STABILITY", "FS 2.0 OVERTURNING, 1.5 SLIDING (BASE FRICTION ONLY); RESULTANT IN THE MIDDLE THIRD (e ≤ B/6); "
                           "BEARING NOT OVER THE ALLOWABLE"),
             ("STEM AND FOOTING", "ACI 318 STRENGTH DESIGN, LOAD FACTOR 1.6 ON EARTH PRESSURE; FOOTING FLEXURE FROM THE BEARING "
                                  "PRESSURE DISTRIBUTION")]
    yb = criteria_table(sh, x, yb + 50, soil_rows(P, extra), w0=120, w1=512)
    notes = ["DESIGN H IS MEASURED FROM THE BOTTOM OF THE FOOTING TO THE TOP OF THE WALL. THE EXPOSED HEIGHT IS H LESS THE "
             "EMBEDMENT D.",
             "CONCRETE AND REINFORCING PER THE MATERIALS TABLE ON SHEET G-002. LAP SPLICES CLASS B. V1 BARS MAY BE SPLICED AT THE TOP "
             "OF THE FOOTING WITH DOWELS OF THE SAME SIZE AND SPACING.",
             "CONTRACTION JOINTS AT 30 FT MAXIMUM AND EXPANSION JOINTS AT 90 FT MAXIMUM, AT THE PANEL ENDS SHOWN ON THE PROFILES "
             "(DETAIL 3, SHEET S-501).",
             "STEP FOOTINGS IN 6 IN. INCREMENTS AT PANEL JOINTS ONLY. EXTEND THE LOWER FOOTING 2 FT UNDER THE UPPER ONE.",
             "BACKFILL AFTER THE CONCRETE REACHES 75 PERCENT OF ITS DESIGN STRENGTH. COMPACT WITHIN 3 FT OF THE WALL WITH "
             "HAND-OPERATED EQUIPMENT ONLY."]
    if fin:
        notes.append("WHERE THE WALL SCHEDULE CALLS FOR A FACE FINISH, ADD 1 IN. TO T1 AND T2 FOR THE RELIEF.")
    notes_block(sh, x, yb + 40, "NOTES", notes, 630, size=8.5)
    return sh


# ====================================================================================================== S-302 SRW
def srw_section(sh, P, box, dsg, spec, q):
    c = spec["course"] / 12
    n = dsg["courses"]
    Hd = n * c
    L = dsg["L"]
    sb = 0.75 / 12
    depth = 1.0
    emb = math.ceil(max(c, 0.1 * Hd) / c - 1e-9) * c
    ex0 = L + 1.0
    umin, umax = -5, L + 6
    X, k, scale = place(box, umin, umax, -3.0, Hd + 3.0)
    face = lambda v: (v / c) * sb
    eu, ev = excavation(sh, X, ex0, -0.5, Hd, umax)
    ground_hatch(sh, X(face(Hd) + depth, Hd + 0.33), X(umax, Hd + 0.33))
    break_line(sh, X, umax, -1.0, Hd + 0.8)
    for u in (3, 6, 9):
        sh.arrow(X(u, Hd + 0.4), X(u, Hd + 2.2), size=6)
    sh.line(X(3, Hd + 2.2), X(9, Hd + 2.2), w=0.5)
    sh.text(X(6, Hd + 2.5)[0], X(0, Hd + 2.5)[1], f"SURCHARGE q = {q:.0f} PSF (BID LAYOUT)", size=8, align="c")
    ground_hatch(sh, X(-5, emb), X(face(emb), emb))
    pad = [X(-0.5, 0), X(1.5, 0), X(1.5, -0.5), X(-0.5, -0.5)]
    if "CONCRETE" in spec["pad"]:
        sh.poly(pad, w=0, fill=CONC, close=True)
        sh.stipple(pad, step=8, seed=5)
    else:
        sh.gravel(pad, step=6)
    sh.poly(pad, w=MED, close=True)
    ground_hatch(sh, X(-2.5, -0.5), X(-0.5, -0.5))
    ground_hatch(sh, X(1.5, -0.5), X(ex0 + 0.6, -0.5))
    dr = [X(face(0) + depth, 0), X(face(0) + depth + 1.0, 0), X(face(Hd - 0.67) + depth + 1.0, Hd - 0.67), X(face(Hd - 0.67) + depth, Hd - 0.67)]
    sh.gravel(dr, step=7)
    sh.poly(dr, w=0.5, close=True, dashes="[3 2] 0")
    sh.line(X(L, 0), X(L, Hd - 0.67), w=0.6, dashes="[14 4 3 4] 0")
    for i in range(n):
        v = i * c
        u = face(v)
        sh.rect(*X(u, v + c), *X(u + depth, v), w=0.7, fill=(0.82, 0.82, 0.82))
        sh.line(X(u + 0.35, v + c * 0.15), X(u + 0.35, v + c * 0.85), w=0.25, color=GREY)
        sh.line(X(u + 0.65, v + c * 0.15), X(u + 0.65, v + c * 0.85), w=0.25, color=GREY)
    sh.rect(*X(face(Hd) - 1 / 12, Hd + 0.33), *X(face(Hd) + depth - 0.1, Hd), w=0.8, fill=(0.70, 0.70, 0.70))
    sh.hatch([X(face(Hd) + depth - 0.1, Hd + 0.33), X(face(Hd) + depth + 1.6, Hd + 0.33), X(face(Hd) + depth + 1.2, Hd - 0.67),
              X(face(Hd) + depth, Hd - 0.67)], spacing=4, ang=0, color=GREY)
    for l in dsg["layers"]:
        sh.line(X(face(l["z"]) + 0.1, l["z"]), X(L, l["z"]), w=0.9, dashes="[6 2] 0")
    pc = X(depth + 0.55, 0.35)
    sh.circle(pc, 0.17 * k, w=0.9, fill=(1, 1, 1))
    xl = X(-5, 0)[0]
    sh.dim_v(xl + 12, X(0, Hd + 0.33)[1], X(0, 0)[1], "H (TOP OF PAD TO TOP OF CAP)", ext_from=X(0, 0)[0])
    sh.dim_v(xl + 40, X(0, emb)[1], X(0, 0)[1], "EMBEDMENT", ext_from=X(-0.5, 0)[0])
    yb = X(0, -0.5)[1]
    sh.dim_h(X(0, 0)[0], X(L, 0)[0], yb + 32, "L = GEOGRID LENGTH FROM THE FACE (SEE TABLE)", ext_from=yb)
    sh.dim_h(X(-0.5, 0)[0], X(1.5, 0)[0], yb + 60, "2'-0\"", ext_from=yb)
    if len(dsg["layers"]) > 2:
        z0, z1 = dsg["layers"][1]["z"], dsg["layers"][2]["z"]
        sh.dim_v(X(L + 0.7, 0)[0], X(0, z1)[1], X(0, z0)[1], f"{(z1 - z0) * 12:.0f}\" (2 COURSES)", side="r", ext_from=X(L, 0)[0])
    y_lo, y_hi = X(0, Hd + 3.0)[1], X(0, -1.5)[1]
    right = [(X(L * 0.6, dsg["layers"][-2]["z"]), ["GEOGRID REINFORCEMENT (TYP.) AT THE", "ELEVATIONS AND TYPES IN THE TABLE"]),
             (X(L * 0.45, Hd * 0.52), ["REINFORCED FILL: SELECT GRANULAR FILL", "COMPACTED TO 95 PERCENT (ASTM D1557)"]),
             (X(L + 0.6, Hd * 0.75), ["RETAINED SOIL"]),
             (X(ex0 + (ev + 0.5) * 0.5 + 0.2, -0.5 + (ev + 0.5) * 0.5), ["LIMIT OF EXCAVATION (SLOPE PER OSHA)"]),
             (X(L, Hd * 0.08), ["LIMIT OF REINFORCED ZONE"]),
             (X(face(Hd) + depth + 0.8, Hd + 0.05), ["12 IN. LOW-PERMEABILITY SOIL CAP"])]
    left = [(X(face(Hd) + 0.3, Hd + 0.2), ["CAP UNIT SET IN CONCRETE ADHESIVE"]),
            (X(face(Hd * 0.62) + 0.05, Hd * 0.62), [spec["unit"].split(",")[0] + "S,", "CORES FILLED WITH NO. 57 STONE"]),
            (X(face(Hd * 0.40) + depth + 0.5, Hd * 0.40), ["12 IN. DRAINAGE AGGREGATE (NO. 57 STONE)"]),
            (X(0.6, -0.3), ["LEVELING PAD: " + spec["pad"]]),
            ((pc[0] - 5, pc[1] + 2), ["4 IN. PERFORATED PVC UNDERDRAIN; SOLID OUTLET", "AT 50 FT O.C. (DETAIL 1, S-501)"]),
            (X(-3, emb), ["FINISHED GRADE AT THE FACE"])]
    stack_labels(sh, "l", X(umin, 0)[0] - 8, left, y_lo, y_hi)
    stack_labels(sh, "r", X(umax, 0)[0] + 8, right, y_lo, y_hi)
    return X, k, scale, (X(umin, 0)[0], X(0, -3.0)[1])


def s302(doc, P, idx, total):
    sh = frame(doc, P, "S-302", "SEGMENTAL RETAINING WALLS - TYPICAL SECTION AND GEOGRID BID LAYOUT", "AS NOTED", idx, total)
    walls = [w for w in P["walls"] if w["sys"] == "SRW"]
    spec = walls[0]["dsg"]["spec"]
    designs = {}
    for w in walls:
        designs.update(w["dsg"]["designs"])
    keys = sorted(designs)
    rep = designs[keys[min(len(keys) - 1, int(len(keys) * 0.7))]]
    q = max(w["q"] for w in walls)
    X, k, scale, (tx, ty) = srw_section(sh, P, (50, 80, 1400, 1640), rep, spec, q)
    title(sh, tx - 40, min(ty + 60, 1640), "1", "TYPICAL SEGMENTAL WALL SECTION", scale + f" (DRAWN FOR {rep['courses']} COURSES)", "S-302")
    x = 1440
    rows = []
    for n in keys:
        d = designs[n]
        types = sorted({l["type"].replace("TYPE ", "") for l in d["layers"]})
        rows.append([str(n), f"{d['Hd']:.2f}", str(len(d["layers"])), f"{d['L']:.1f}", ", ".join(f"{l['z']:.2f}" for l in d["layers"]),
                     ", ".join(types)])
    colw = [50, 50, 46, 44, 480, 50]
    head = ["COURSES", "H (FT)", "LAYERS", "L (FT)", "GEOGRID ELEVATIONS ABOVE THE TOP OF THE LEVELING PAD (FT)", "TYPES"]
    yb = sh.table(x, 120, head, rows, colw, rh=14, size=7.5, head_size=7, align=["c", "c", "c", "c", "l", "c"],
                  title="GEOGRID BID LAYOUT BY NUMBER OF COURSES")
    yb = sh.table(x, yb + 46, ["GEOGRID TYPE", "LONG-TERM DESIGN STRENGTH (LB/FT)"], [[t, f"{s_:,}"] for t, s_ in D.GRID_TYPES],
                  [110, 210], rh=15, size=8, head_size=7, align=["c", "c"], title="GEOGRID TYPES")
    extra = [("SEGMENTAL UNITS", spec["unit"] + f"; {spec['course']:g} IN. COURSE, 3/4 IN. SETBACK PER COURSE"),
             ("REINFORCED FILL", "φ' = 34°, γ = 125 PCF (SELECT GRANULAR FILL)"),
             ("GEOGRID", f"LENGTH L = {spec['rule']:.1f} H, NOT LESS THAN {spec['Lmin']:.0f} FT; FIRST LAYER ON THE FIRST COURSE, THEN EVERY "
                         f"{spec['every']} COURSES; TYPE BY THE TRIBUTARY FORCE WITH FS 1.5")]
    yb = criteria_table(sh, x, yb + 46, soil_rows(P, extra), w0=120, w1=600)
    notes = ["THE LAYOUT ABOVE IS FOR BIDDING. THE CONTRACTOR'S ENGINEER (DELEGATED DESIGN) SHALL PREPARE AND SEAL THE FINAL WALL DESIGN, "
             "INCLUDING INTERNAL, EXTERNAL AND COMPOUND STABILITY, AND SUBMIT IT FOR REVIEW.",
             "GEOGRID LENGTHS ARE MEASURED FROM THE FACE OF THE UNITS. PLACE GEOGRID PULLED TAUT, IN ONE PIECE PERPENDICULAR TO THE FACE, "
             "WITHOUT SPLICES IN THE DESIGN DIRECTION.",
             "BURY THE BOTTOM COURSE AT LEAST 10 PERCENT OF THE WALL HEIGHT, AND NOT LESS THAN ONE COURSE. STEP THE LEVELING PAD ONE "
             "COURSE AT A TIME AS SHOWN ON THE PROFILES.",
             "PLACE REINFORCED FILL IN LIFTS NOT OVER 8 IN. LOOSE. KEEP TRACKED EQUIPMENT 3 FT BACK FROM THE UNITS; DO NOT OPERATE ON "
             "THE GEOGRID UNTIL 6 IN. OF FILL COVERS IT.",
             "CAP UNITS FULL LENGTH, BONDED WITH CONCRETE ADHESIVE."]
    notes_block(sh, x, yb + 40, "NOTES", notes, 720, size=8.5)
    return sh


# ====================================================================================================== S-303 soldier piles
def sp_section(sh, P, box, w):
    d = w["dsg"]
    Hm = max(p["H"] for p in d["piles"])
    Dm = max(p["emb"] for p in d["piles"])
    sec = d["section"][0]
    dw = {"W24": 2.0, "W27": 2.25, "W30": 2.5}.get(sec[:3], 1.2)
    dia = d["d"]
    sl, sr = -(dia - dw) / 2, dw + (dia - dw) / 2
    umin, umax = -9, dw + 13
    X, k, scale = place(box, umin, umax, -Dm - 2.5, Hm + 3.0, extra_h=120)
    ground_hatch(sh, X(umin, 0), X(sl - 0.05, 0))
    ground_hatch(sh, X(dw + 0.5, Hm), X(umax, Hm))
    below = [X(sl, 0), X(sr, 0), X(sr, -Dm), X(sl, -Dm)]
    sh.poly(below, w=0, fill=CONC, close=True)
    sh.stipple(below, step=10, seed=7)
    sh.poly(below, w=MED, close=True)
    above = [X(0.6, Hm), X(sr, Hm), X(sr, 0), X(0.6, 0)]
    sh.hatch(above, spacing=7, ang=45, color=LGREY)
    sh.poly(above, w=0.5, close=True, dashes="[5 3] 0")
    topp = Hm - (0.5 if w.get("capbeam") else 0.0)
    sh.line(X(0, topp), X(0, -Dm), w=HEAVY)
    sh.line(X(dw, topp), X(dw, -Dm), w=HEAVY)
    sh.line(X(dw / 2, Hm + 0.5), X(dw / 2, -Dm - 0.5), w=0.3, dashes="[12 3 3 3] 0")
    lag = [X(0.08, Hm - 0.1), X(0.58, Hm - 0.1), X(0.58, 0), X(0.08, 0)]
    sh.poly(lag, w=0, fill=(0.80, 0.80, 0.80), close=True)
    sh.poly(lag, w=0.7, close=True)
    v = 2.0
    while v < Hm - 0.1:
        sh.line(X(0.08, v), X(0.58, v), w=0.4)
        v += 2.0
    sh.line(X(0.66, Hm - 0.5), X(0.66, 0.2), w=0.6, dashes="[4 2] 0")
    if w.get("capbeam"):
        cb = [X(-0.5, Hm), X(dw + 0.5, Hm), X(dw + 0.5, Hm - 2.5), X(-0.5, Hm - 2.5)]
        sh.poly(cb, w=0, fill=CONC, close=True)
        sh.stipple(cb, step=9, seed=8)
        sh.poly(cb, w=HEAVY, close=True)
    for u in (dw + 3, dw + 6, dw + 9):
        sh.arrow(X(u, Hm + 0.1), X(u, Hm + 2.0), size=6)
    sh.line(X(dw + 3, Hm + 2.0), X(dw + 9, Hm + 2.0), w=0.5)
    sh.text(X(dw + 6, Hm + 2.3)[0], X(0, Hm + 2.3)[1], f"SURCHARGE q = {w['q']:.0f} PSF (DESIGN)", size=8, align="c")
    sh.dim_v(X(umin, 0)[0] + 14, X(0, Hm)[1], X(0, 0)[1], "H (EXPOSED HEIGHT, SEE SCHEDULE)", ext_from=X(0, Hm)[0])
    sh.dim_v(X(umin, 0)[0] + 14, X(0, 0)[1], X(0, -Dm)[1], "D (EMBEDMENT, SEE SCHEDULE)", ext_from=X(sl, 0)[0])
    yb = X(0, -Dm)[1]
    sh.dim_h(X(sl, 0)[0], X(sr, 0)[0], yb + 26, f"{dia * 12:.0f} IN. DIA. SHAFT", ext_from=yb)
    y_lo, y_hi = X(0, Hm + 3.0)[1], X(0, -Dm - 1.0)[1]
    right = [(X(dw, Hm * 0.7), [f"{sec} SOLDIER PILE AT {d['s']:.2f} FT O.C.", "(ASTM A572 GRADE 50)"]),
             (X(sr - 0.2, Hm * 0.40), ["LEAN CONCRETE (100 TO 300 PSI) ABOVE THE", "EXCAVATION, REMOVED IN FRONT OF THE LAGGING"]),
             (X(sr - 0.3, -Dm * 0.4), ["STRUCTURAL CONCRETE, 3,000 PSI, BELOW", "THE BOTTOM OF EXCAVATION"]),
             (X(dw / 2, -Dm), ["PILE TIP (ELEVATIONS IN THE PILE SCHEDULE)"]),
             (X(dw + 4, Hm), ["RETAINED GRADE"])]
    left = [(X(0.33, Hm * 0.82), ["PRECAST CONCRETE LAGGING, 6 IN. X 2 FT", "PANELS, PLACED AS THE EXCAVATION ADVANCES"]),
            (X(0.66, Hm * 0.60), ["PREFABRICATED GEOCOMPOSITE DRAIN BEHIND", "THE LAGGING, TO THE BASE OUTLETS"]),
            (X(-5, 0), ["BOTTOM OF EXCAVATION / FINISHED GRADE"])]
    if w.get("capbeam"):
        left.append((X(-0.4, Hm - 1.2), ["CONCRETE CAP BEAM, 3 FT X 2.5 FT", f"(DETAIL {P.get('det', {}).get('capbeam', '')}, S-501)"]))
    stack_labels(sh, "l", X(umin, 0)[0] - 8, left, y_lo, y_hi)
    stack_labels(sh, "r", X(umax, 0)[0] + 8, right, y_lo, y_hi)
    return X, k, scale, (X(umin, 0)[0], X(0, -Dm - 2.5)[1])


def sp_plan_detail(sh, box, w):
    """Plan view of two pile bays with the lagging."""
    x0, y0, x1, y1 = box
    d = w["dsg"]
    s = d["s"]
    k = min((x1 - x0 - 330) / (2 * s + 3), 36)
    X = lambda u, v: (x0 + 20 + (u + 1.5) * k, y0 + 110 - v * k)
    dw = 2.0
    bf = 1.0
    for i in range(3):
        cx = i * s
        sh.circle(X(cx, -dw / 2), d["d"] / 2 * k, w=0.5, dashes="[5 3] 0")
        sh.line(X(cx - bf / 2, 0), X(cx + bf / 2, 0), w=HEAVY)
        sh.line(X(cx - bf / 2, -dw), X(cx + bf / 2, -dw), w=HEAVY)
        sh.line(X(cx, 0), X(cx, -dw), w=HEAVY)
    for i in range(2):
        a, b = i * s + bf / 2 - 0.25, (i + 1) * s - bf / 2 + 0.25
        sh.rect(*X(a, -0.08), *X(b, -0.58), w=0.7, fill=(0.80, 0.80, 0.80))
    sh.line(X(-1.5, 0.9), X(2 * s + 1.5, 0.9), w=MED)
    sh.text(X(s, 1.6)[0], X(0, 1.6)[1], "EXCAVATION SIDE", size=8, align="c")
    sh.text(X(s, -3.6)[0], X(0, -3.6)[1], "RETAINED SIDE", size=8, align="c")
    sh.dim_h(X(0, 0)[0], X(s, 0)[0], X(0, 2.5)[1], f"{d['s']:.2f}' O.C.", ext_from=X(0, 0)[1])
    sh.dim_h(X(s, 0)[0], X(2 * s, 0)[0], X(0, 2.5)[1], f"{d['s']:.2f}' O.C.", ext_from=X(0, 0)[1])
    sh.leader((X(2 * s + 2.2, -1.4)[0], X(0, -1.4)[1]), X(s * 1.5, -0.45), ["PRECAST LAGGING BEARS ON THE BACK OF THE",
                                                                         "FRONT FLANGES, 3 IN. MIN. BEARING EACH END"], size=8)


def pile_schedule(sh, w, x, y):
    d = w["dsg"]
    rows = [[f"P{p['no']}", sta(p["sta"]), f"{p['top']:.2f}", f"{p['bw']:.2f}", f"{p['H']:.1f}", f"{p['emb']:.1f}", f"{p['tip']:.2f}",
             f"{p['length']:.1f}"] for p in d["piles"]]
    head = ["PILE NO.", "STATION", "TOP OF\nPILE EL.", "EXCAVATION\nEL.", "H\n(FT)", "EMBED.\n(FT)", "TIP EL.", "LENGTH\n(FT)"]
    colw = [52, 78, 62, 70, 46, 52, 62, 56]
    n = len(rows)
    per = 52
    cols = [rows[i:i + per] for i in range(0, n, per)]
    yb = y
    for j, part in enumerate(cols):
        yb = max(yb, sh.table(x + j * (sum(colw) + 24), y, head, part, colw, rh=14, size=7.5, head_size=7, align=["c"] * 8,
                              title=f"PILE SCHEDULE - {w['id']}" if j == 0 else None))
    q = d["q"]
    sh.text(x, yb + 16, f"{q['piles']} PILES, {d['section'][0]}, TOTAL STEEL LENGTH {q['pile_lf']:,.0f} FT. LENGTHS INCLUDE THE EMBEDMENT "
                         "(NOT LESS THAN 10 FT) AND RUN TO THE TOP OF PILE.", size=8)
    return yb + 30


def s303(doc, P, idx, total):
    walls = [w for w in P["walls"] if w["sys"] == "SP"]
    sh = frame(doc, P, "S-303", "SOLDIER PILE AND LAGGING WALL - SECTIONS, DETAILS AND PILE SCHEDULE", "AS NOTED", idx, total)
    w = max(walls, key=lambda w: w["hmax"])
    X, k, scale, (tx, ty) = sp_section(sh, P, (50, 70, 1180, 1330), w)
    title(sh, tx - 40, min(ty + 50, 1345), "1", "TYPICAL SOLDIER PILE WALL SECTION", scale, "S-303")
    sp_plan_detail(sh, (120, 1380, 1180, 1600), w)
    title(sh, 90, 1640, "2", "PILE AND LAGGING PLAN DETAIL", '3/4" = 1\'-0"', "S-303")
    x = 1220
    y = 120
    for w in walls:
        y = pile_schedule(sh, w, x, y) + 40
    notes = [f"SOLDIER PILES {walls[0]['dsg']['section'][0]} ASTM A572 GRADE 50 IN {walls[0]['dsg']['d'] * 12:.0f} IN. DIAMETER DRILLED "
             "SHAFTS. INSTALL EVERY PILE BEFORE THE EXCAVATION STARTS.",
             "EXCAVATE IN LIFTS NOT OVER 4 FT AND PLACE THE LAGGING THE SAME DAY. DO NOT LEAVE MORE THAN 4 FT OF UNSUPPORTED SOIL.",
             "EMBEDMENT IS 1.2 TIMES THE CALCULATED CANTILEVER DEPTH (PASSIVE ON 3 SHAFT DIAMETERS, FS 1.5 ON KP), NOT LESS THAN 10 FT.",
             "TEMPORARY CASING SHALL BE AVAILABLE WHERE GROUNDWATER OR LOOSE SAND CAUSES THE SHAFT WALLS TO SLOUGH.",
             "SURVEY THE TOP OF EVERY PILE DAILY DURING EXCAVATION; STOP WORK AND NOTIFY THE ENGINEER IF THE DEFLECTION EXCEEDS 1 IN."]
    notes_block(sh, x, y + 10, "NOTES", notes, 900, size=9)
    return sh


# ====================================================================================================== S-304 large blocks
def mb_section(sh, P, box, dsg, q):
    c = 1.5
    depths = [d_ / 12 for d_ in dsg["depths"]]
    n = len(depths)
    Hd = n * c
    sb = 1.625 / 12
    face = lambda i: i * sb
    back_max = max(face(i) + depths[i] for i in range(n))
    ex0 = depths[0] + 1.5
    umin, umax = -5, back_max + 9
    X, k, scale = place(box, umin, umax, -3.0, Hd + 3.0)
    eu, ev = excavation(sh, X, ex0, -0.5, Hd, umax)
    break_line(sh, X, umax, -1.0, Hd + 0.5)
    ground_hatch(sh, X(face(n - 1) + depths[-1] + 1.2, Hd), X(umax, Hd))
    for u in (back_max + 1.5, back_max + 4, back_max + 6.5):
        sh.arrow(X(u, Hd + 0.1), X(u, Hd + 2.0), size=6)
    sh.line(X(back_max + 1.5, Hd + 2.0), X(back_max + 6.5, Hd + 2.0), w=0.5)
    sh.text(X(back_max + 4, Hd + 2.3)[0], X(0, Hd + 2.3)[1], f"SURCHARGE q = {q:.0f} PSF (DESIGN)", size=8, align="c")
    ground_hatch(sh, X(-5, c), X(face(1), c))
    pad = [X(-0.5, 0), X(depths[0] + 0.5, 0), X(depths[0] + 0.5, -0.5), X(-0.5, -0.5)]
    sh.gravel(pad, step=6)
    sh.poly(pad, w=MED, close=True)
    ground_hatch(sh, X(-2.5, -0.5), X(-0.5, -0.5))
    ground_hatch(sh, X(depths[0] + 0.5, -0.5), X(ex0 + 0.6, -0.5))
    dr = []
    for i in range(n):
        dr.append(X(face(i) + depths[i], i * c))
        dr.append(X(face(i) + depths[i], (i + 1) * c - (0.5 if i == n - 1 else 0)))
    dr2 = [X(face(i) + depths[i] + 1.0, (i + 1) * c - (0.5 if i == n - 1 else 0)) for i in reversed(range(n))]
    dr2 += [X(face(0) + depths[0] + 1.0, 0)]
    drp = dr + dr2
    sh.gravel(drp, step=7)
    sh.poly(drp, w=0.5, close=True, dashes="[3 2] 0")
    for i in range(n):
        u, v = face(i), i * c
        blk = [X(u, v), X(u + depths[i], v), X(u + depths[i], v + c), X(u, v + c)]
        sh.poly(blk, w=0, fill=CONC, close=True)
        sh.stipple(blk, step=11, seed=10 + i)
        sh.poly(blk, w=0.9, close=True)
        if i < n - 1:
            sh.rect(*X(u + depths[i] * 0.35, v + c + 0.17), *X(u + depths[i] * 0.55, v + c), w=0.5)
        sh.text(X(u + depths[i] / 2, v + c / 2)[0], X(0, v + c / 2)[1] + 3, f"{dsg['depths'][i]}\"", size=7.5, f="nb", align="c")
    pc = X(face(0) + depths[0] + 0.5, 0.35)
    sh.circle(pc, 0.17 * k, w=0.9, fill=(1, 1, 1))
    xl = X(-5, 0)[0]
    sh.dim_v(xl + 12, X(0, Hd)[1], X(0, 0)[1], "H = COURSES X 18 IN.", ext_from=X(0, 0)[0])
    sh.dim_v(xl + 40, X(0, c)[1], X(0, 0)[1], "18\" BURIED", ext_from=X(-0.5, 0)[0])
    yb = X(0, -0.5)[1]
    sh.dim_h(X(0, 0)[0], X(depths[0], 0)[0], yb + 30, "BASE UNIT DEPTH (SEE TABLE)", ext_from=yb)
    y_lo, y_hi = X(0, Hd + 3.0)[1], X(0, -1.5)[1]
    right = [(X(face(n - 1) + depths[-1] + 2, Hd * 0.7), ["SELECT GRANULAR BACKFILL COMPACTED TO", "95 PERCENT (ASTM D1557)"]),
             (X(ex0 + (ev + 0.5) * 0.45 + 0.2, -0.5 + (ev + 0.5) * 0.45), ["LIMIT OF EXCAVATION (SLOPE PER OSHA)"]),
             (X(face(n - 1) + depths[-1] + 0.6, Hd - 0.2), ["12 IN. LOW-PERMEABILITY SOIL CAP"])]
    left = [(X(face(n - 1) + 0.3, Hd - 0.75), ["PRECAST CONCRETE BLOCK UNITS, 18 IN. HIGH,", "1-5/8 IN. SETBACK PER COURSE (DEPTH IN IN.)"]),
            (X(face(1) + depths[1] + 0.5, Hd * 0.45), ["12 IN. DRAINAGE AGGREGATE (NO. 57 STONE)", "WITH NONWOVEN GEOTEXTILE AT THE BACK"]),
            (X(0.8, -0.3), ["6 IN. CRUSHED STONE LEVELING PAD,", "BASE UNIT DEPTH + 12 IN. WIDE"]),
            ((pc[0] - 5, pc[1] + 2), ["4 IN. PERFORATED PVC UNDERDRAIN; SOLID OUTLET", "AT 50 FT O.C. (DETAIL 1, S-501)"]),
            (X(-3, c), ["FINISHED GRADE AT THE FACE"])]
    stack_labels(sh, "l", X(umin, 0)[0] - 8, left, y_lo, y_hi)
    stack_labels(sh, "r", X(umax, 0)[0] + 8, right, y_lo, y_hi)
    return X, k, scale, (X(umin, 0)[0], X(0, -3.0)[1])


def s304(doc, P, idx, total):
    sh = frame(doc, P, "S-304", "MODULAR BLOCK GRAVITY WALLS - TYPICAL SECTION AND UNIT SCHEDULE", "AS NOTED", idx, total)
    walls = [w for w in P["walls"] if w["sys"] == "MB"]
    designs = {}
    for w in walls:
        designs.update(w["dsg"]["designs"])
    keys = sorted(designs)
    rep = designs[keys[-1]]
    q = max(w["q"] for w in walls)
    X, k, scale, (tx, ty) = mb_section(sh, P, (50, 80, 1400, 1640), rep, q)
    title(sh, tx - 40, min(ty + 60, 1640), "1", "TYPICAL BLOCK WALL SECTION", scale + f" (DRAWN FOR {rep['n']} COURSES)", "S-304")
    rows = [[str(n), f"{designs[n]['H']:.1f}", " / ".join(str(x) for x in designs[n]["depths"]), f"{designs[n]['FSO']:.2f}",
             f"{designs[n]['FSS']:.2f}"] for n in keys]
    yb = sh.table(1440, 120, ["COURSES", "H (FT)", "UNIT DEPTH BY COURSE, BOTTOM TO TOP (IN.)", "FS\nOVERTURN", "FS\nSLIDING"], rows,
                  [64, 60, 300, 74, 66], rh=17, size=8, head_size=7.5, align=["c"] * 5, title="UNIT SCHEDULE BY NUMBER OF COURSES")
    yb = sh.table(1440, yb + 50, ["UNIT", "SIZE (H X L X D)", "APPROX. WEIGHT (LB)"],
                  [["BASE / MIDDLE 28", "18 X 46-1/8 X 28 IN.", "1,500"], ["BASE / MIDDLE 41", "18 X 46-1/8 X 41 IN.", "2,200"],
                   ["BASE / MIDDLE 60", "18 X 46-1/8 X 60 IN.", "3,200"], ["TOP 28 / 41", "18 X 46-1/8 X 28 OR 41 IN., FINISHED TOP", "1,500 / 2,200"]],
                  [150, 260, 130], rh=16, size=8, head_size=7.5, align=["l", "l", "c"], title="UNIT TYPES (REDI-ROCK OR EQUAL)")
    extra = [("BACKFILL", "SELECT GRANULAR FILL φ' = 32°, γ = 125 PCF BEHIND THE UNITS (THE UNITS DO NOT RETAIN THE SITE SOILS DIRECTLY)"),
             ("METHOD", "COULOMB ACTIVE PRESSURE, WALL FRICTION 2/3 φ'; PASSIVE RESISTANCE OF THE BURIED COURSE COUNTED FOR SLIDING; "
                        "FS 2.0 OVERTURNING, 1.5 SLIDING")]
    yb = criteria_table(sh, 1440, yb + 50, soil_rows(P, extra), w0=120, w1=600)
    notes = ["USE THE UNIT DEPTHS FOR THE NUMBER OF COURSES IN EACH ZONE OF THE BLOCK SCHEDULES ON THE PLAN AND PROFILE SHEETS.",
             "STAGGER VERTICAL JOINTS AT LEAST 12 IN. FILL THE JOINTS AND THE SPACE BEHIND THE UNITS WITH DRAINAGE AGGREGATE AS EACH "
             "COURSE IS SET.",
             "STEP THE LEVELING PAD ONE FULL COURSE (18 IN.) AT A TIME; KEEP AT LEAST ONE COURSE BELOW FINISHED GRADE.",
             "USE CORNER AND HALF UNITS AT CORNERS AND ENDS; FIELD-CUT UNITS ONLY WITH THE ENGINEER'S APPROVAL."]
    notes_block(sh, 1440, yb + 40, "NOTES", notes, 720, size=8.5)
    return sh
