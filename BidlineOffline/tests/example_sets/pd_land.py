"""L-101 hardscape plan and paver schedule, L-501 paver sections and details. Section depths follow the paver standards of the
estimating workbook (Pavers tab, part E); the underdrain runs and the edge restraint drawn here are what the answer key counts."""
import itertools, math
from pd_draw import BLACK, GREY, LGREY, THIN, MED, HEAVY, tw, ft_in, area as poly_area, perim
from pd_sheets import frame, PlanMap, view_title, paver_hatch
from pd_pp import draw_strip_features, clip_seg
from pd_sec import XF, ground_hatch, CONC, stack_labels

# name: thickness (in), bedding (in), base by use (pedestrian, residential driveway, vehicular), permeable, subbase by use
SYSTEMS = {"Concrete pavers 60 mm": (2.375, 1.0, (6, 8, 10), False, (0, 0, 0)),
           "Concrete pavers 80 mm": (3.125, 1.0, (6, 8, 12), False, (0, 0, 0)),
           "Permeable pavers (PICP)": (3.125, 2.0, (4, 4, 4), True, (6, 10, 14)),
           "Clay brick pavers": (2.25, 1.0, (6, 8, 10), False, (0, 0, 0))}
USES = ["Pedestrian", "Residential driveway", "Vehicular / commercial"]
UNIT_TXT = {"Concrete pavers 60 mm": "CONCRETE PAVER, 60 MM (2-3/8 IN.)", "Concrete pavers 80 mm": "CONCRETE PAVER, 80 MM (3-1/8 IN.)",
            "Permeable pavers (PICP)": "PERMEABLE INTERLOCKING CONCRETE PAVER (PICP), 80 MM", "Clay brick pavers": "CLAY BRICK PAVER, 2-1/4 IN."}
HATCH = {"P-1": (45, 6), "P-2": (0, 7), "P-3": (30, 5), "P-4": (60, 6)}


def section(pv):
    t, bed, base, perm, sub = SYSTEMS[pv["system"]]
    u = USES.index(pv["use"])
    sb = pv.get("sub_override") or sub[u]
    return dict(t=t, bed=bed, base=base[u], perm=perm, sub=sb if perm else 0)


def choose_edges(poly, target):
    """Edges (indices) of a polygon whose total length is closest to the target edge-restraint length."""
    pts = poly + poly[:1]
    lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    best, best_d = (), float("inf")
    for r in range(1, len(lens) + 1):
        for c in itertools.combinations(range(len(lens)), r):
            d = abs(sum(lens[i] for i in c) - target)
            if d < best_d - 1e-6:
                best, best_d = c, d
    return list(best), lens


def underdrain_runs(poly, ud):
    """Laterals parallel to the long side of a rectangular area, with a header on one short side, totalling about ud LF."""
    xs, ys = [p[0] for p in poly], [p[1] for p in poly]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    w, h = x1 - x0, y1 - y0
    long_x = w >= h
    L, S = (w, h) if long_x else (h, w)
    best = None
    for n in range(1, 6):
        for header in (False, True):
            tot = n * (L - 4) + (S * (n - 1) / n if header and n > 1 else 0)
            d = abs(tot - ud)
            if best is None or d < best[0]:
                best = (d, n, header, tot)
    _, n, header, tot = best
    runs = []
    for i in range(n):
        off = S * (i + 0.5) / n
        if long_x:
            runs.append(((x0 + 2, y0 + off), (x1 - 2, y0 + off)))
        else:
            runs.append(((x0 + off, y0 + 2), (x0 + off, y1 - 2)))
    if header and n > 1:
        a, b = S * 0.5 / n, S * (n - 0.5) / n
        runs.append(((x1 - 2, y0 + a), (x1 - 2, y0 + b)) if long_x else ((x0 + a, y1 - 2), (x0 + b, y1 - 2)))
    return runs, round(sum(math.hypot(q[0] - p[0], q[1] - p[1]) for p, q in runs))


def prepare(P):
    """Edge restraint edges and underdrain runs; the quantities the drawings show replace the rough ones."""
    for pv in P["pavers"]:
        polys = pv.get("polys") or [pv["poly"]]
        pv["edges"] = []
        tot = 0.0
        for poly in polys:
            target = pv["edge_each"] if "edge_each" in pv else perim(poly) * pv["edge_share"]
            idx, lens = choose_edges(poly, target)
            pv["edges"].append(idx)
            tot += sum(lens[i] for i in idx)
        pv["edge"] = int(round(tot))
        pv["ud_runs"] = []
        if pv.get("ud"):
            runs, total = underdrain_runs(polys[0], pv["ud"])
            pv["ud_runs"], pv["ud"] = runs, total
        pv["sec"] = section(pv)


def tag(sh, c, text, size=9):
    w = tw(text, size, "nb") + 12
    x, y = c
    pts = [(x - w / 2, y), (x - w / 2 + 6, y - 9), (x + w / 2 - 6, y - 9), (x + w / 2, y), (x + w / 2 - 6, y + 9), (x - w / 2 + 6, y + 9)]
    sh.poly(pts, w=0.7, fill=(1, 1, 1), close=True)
    sh.text(x, y + 3.2, text, size=size, f="nb", align="c")


def dim_edges(sh, M, poly, min_ft=6, size=7.5):
    """Dimension each edge of a polygon outside the shape."""
    n = len(poly)
    cx = sum(p[0] for p in poly) / n
    cy = sum(p[1] for p in poly) / n
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L < min_ft:
            continue
        pa, pb = M(a), M(b)
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        Lp = math.hypot(dx, dy)
        nx, ny = -dy / Lp, dx / Lp
        mid = ((pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2)
        cpx, cpy = M((cx, cy))
        if (mid[0] - cpx) * nx + (mid[1] - cpy) * ny < 0:
            nx, ny = -nx, -ny
        off = 14
        qa, qb = (pa[0] + nx * off, pa[1] + ny * off), (pb[0] + nx * off, pb[1] + ny * off)
        sh.line((pa[0] + nx * 3, pa[1] + ny * 3), (qa[0] + nx * 3, qa[1] + ny * 3), w=THIN)
        sh.line((pb[0] + nx * 3, pb[1] + ny * 3), (qb[0] + nx * 3, qb[1] + ny * 3), w=THIN)
        sh.line(qa, qb, w=THIN)
        sh.tick(qa, size=3.5, w=0.6)
        sh.tick(qb, size=3.5, w=0.6)
        ang = math.degrees(math.atan2(-(qb[1] - qa[1]), qb[0] - qa[0]))
        if ang > 90:
            ang -= 180
        if ang < -90:
            ang += 180
        txt = ft_in(L)
        tx, ty = (qa[0] + qb[0]) / 2 + nx * 5, (qa[1] + qb[1]) / 2 + ny * 5
        if abs(ang) < 1:
            sh.text(tx, ty + (6 if ny > 0 else -1), txt, size=size, align="c")
        else:
            sh.text(tx + (6 if nx > 0 else -1), ty, txt, size=size, align="c", rotate=ang)


def draw_paver(sh, M, pv, poly, k, dims=True):
    pts = [M(p) for p in poly]
    ang, sp = HATCH.get(pv["id"], (45, 6))
    sh.poly(pts, w=0.6, fill=(0.97, 0.97, 0.97), close=True)
    sh.hatch(pts, spacing=sp, ang=ang, w=0.3, color=GREY)
    if pv["system"].startswith("Permeable"):
        sh.hatch(pts, spacing=sp, ang=ang + 90, w=0.3, color=GREY)
    pts2 = poly + poly[:1]
    for i in pv["edges"][k]:
        a, b = M(pts2[i]), M(pts2[i + 1])
        sh.line(a, b, w=1.2, dashes="[7 2 1.5 2] 0")
    if dims:
        dim_edges(sh, M, poly)


def l101(doc, P, idx, total):
    prepare(P)
    allp = [p for pv in P["pavers"] for poly in (pv.get("polys") or [pv["poly"]]) for p in poly]
    xa, ya = min(p[0] for p in allp) - 30, min(p[1] for p in allp) - 30
    xb, yb = max(p[0] for p in allp) + 30, max(p[1] for p in allp) + 30
    box = (70, 80, 2150, 1060)
    for sc in (10, 20, 30, 40, 50):
        ppf = 72 / sc
        if (xb - xa) * ppf <= box[2] - box[0] - 40 and (yb - ya) * ppf <= box[3] - box[1] - 60:
            break
    sh = frame(doc, P, "L-101", "HARDSCAPE PLAN AND PAVER SCHEDULE", f'1" = {sc}\'', idx, total)
    ox = box[0] + ((box[2] - box[0]) - (xb - xa) * ppf) / 2
    oy = box[1] + 20 + ((box[3] - box[1] - 40) - (yb - ya) * ppf) / 2
    M = lambda p: (ox + (p[0] - xa) * ppf, oy + (yb - p[1]) * ppf)
    win = (ox, oy, ox + (xb - xa) * ppf, oy + (yb - ya) * ppf)
    sh.rect(win[0] - 6, win[1] - 6, win[2] + 6, win[3] + 6, w=0.5, color=LGREY)
    draw_strip_features(sh, P, M, win)
    for w in P["walls"]:
        pts = [M(p) for p in w["al"].pts]
        drew = None
        for p, q in zip(pts, pts[1:]):
            c = clip_seg(p, q, win)
            if c:
                sh.line(c[0], c[1], w=1.2)
                drew = c
        if drew:
            mx, my = (drew[0][0] + drew[1][0]) / 2, (drew[0][1] + drew[1][1]) / 2
            sh.text(mx, my - 8, f"{w['id']} (SEE {w['pp_sheet']})", size=7.5, color=GREY, align="c")
    for pv in P["pavers"]:
        polys = pv.get("polys") or [pv["poly"]]
        for k, poly in enumerate(polys):
            draw_paver(sh, M, pv, poly, k, dims=(k == 0))
        for a, b in pv["ud_runs"]:
            sh.line(M(a), M(b), w=0.9, dashes="[9 3] 0")
        p0 = polys[0]
        cx = sum(p[0] for p in p0) / len(p0)
        cy = sum(p[1] for p in p0) / len(p0)
        c = M((cx, cy))
        tag(sh, c, pv["id"])
        if len(polys) > 1:
            sh.text(c[0], c[1] + 20, f"TYP. OF {len(polys)}", size=7.5, f="nb", align="c")
    sh.north(win[2] - 30, win[1] + 40, r=20)
    view_title(sh, 90, 1115, "HARDSCAPE PLAN", f'SCALE: 1" = {sc}\'')
    sh.scale_bar(520, 1112, ppf, sc if sc >= 20 else 10, n=4, label=f'GRAPHIC SCALE  1" = {sc}\'')
    # legend
    lx, ly = 980, 1100
    sh.text(lx, ly, "LEGEND", size=10, f="nb")
    sh.line((lx, ly + 18), (lx + 60, ly + 18), w=1.2, dashes="[7 2 1.5 2] 0")
    sh.text(lx + 70, ly + 21, f"EDGE RESTRAINT (DETAIL {P['ldet']['edge']}, L-501), OR CONCRETE CURB WHERE THE SITE PLAN SHOWS ONE", size=8)
    sh.line((lx, ly + 36), (lx + 60, ly + 36), w=0.6)
    sh.text(lx + 70, ly + 39, "PAVERS ABUT A CURB, BUILDING, WALL OR EXISTING PAVEMENT (NO EDGE RESTRAINT)", size=8)
    if any(pv["ud_runs"] for pv in P["pavers"]):
        sh.line((lx, ly + 54), (lx + 60, ly + 54), w=0.9, dashes="[9 3] 0")
        sh.text(lx + 70, ly + 57, "4 IN. PERFORATED PVC UNDERDRAIN IN THE PICP SUBBASE, SOLID OUTLET TO THE STORM SYSTEM", size=8)
    # schedule
    rows = []
    for pv in P["pavers"]:
        s = pv["sec"]
        n = P["ldet"][pv["id"]]
        rows.append([pv["id"], pv["desc"], UNIT_TXT[pv["system"]], pv["use"].upper(), pv["pattern"].upper().replace("HERRINGBONE 45", "HERRINGBONE 45°")
                     .replace("HERRINGBONE 90", "HERRINGBONE 90°"),
                     "2 IN. NO. 8 STONE" if s["perm"] else "1 IN. CONCRETE SAND", f"{s['base']} IN. NO. 57 STONE" if s["perm"] else
                     f"{s['base']} IN. DENSE-GRADED AGGREGATE", f"{s['sub']} IN. NO. 2 STONE" if s["sub"] else "-",
                     "YES" if pv["gtx"] == "Yes" else "NO", "NO. 8 STONE" if s["perm"] else ("POLYMERIC SAND + SEALER" if pv["seal"] == "Yes" else "JOINT SAND"),
                     f"DETAIL {n}, L-501"])
    head = ["PAVER", "LOCATION", "PAVER UNIT", "TRAFFIC", "PATTERN", "BEDDING", "BASE", "SUBBASE", "GEOTEXTILE\nON SUBGRADE", "JOINTS",
            "SECTION"]
    colw = [44, 260, 290, 150, 140, 130, 190, 120, 80, 170, 110]
    y = sh.table(90, 1230, head, rows, colw, rh=20, size=7.8, head_size=7.2, align=["c", "l", "l", "l", "l", "l", "l", "l", "c", "l", "c"],
                 title="PAVER SCHEDULE")
    notes = ["PAVER AREAS AND EDGES ARE DIMENSIONED ON THIS SHEET; AREAS REPEATED ON MORE THAN ONE LOT ARE DIMENSIONED ONCE AND MARKED "
             "TYP. WITH THE COUNT.",
             "COMPACT THE SUBGRADE TO 95 PERCENT OF THE MAXIMUM DRY DENSITY (ASTM D698) EXCEPT UNDER PERMEABLE PAVERS, WHERE THE SUBGRADE "
             "IS LEFT UNCOMPACTED AND THE INFILTRATION RATE IS TESTED (SEE THE GEOTECHNICAL REPORT).",
             "SUBMIT PAVER SAMPLES IN THE SELECTED COLOR AND A 4 FT X 4 FT MOCKUP OF EACH PATTERN FOR APPROVAL.",
             "CUT PAVERS WITH A WET SAW; NO PIECE SMALLER THAN ONE-THIRD OF A FULL UNIT AT THE EDGES."]
    sh.text(90, y + 34, "NOTES", size=11, f="nb")
    sh.note_list(90, y + 54, [f"{i + 1}. {t}" for i, t in enumerate(notes)], 2000, size=8.5, gap=4)
    return sh


# ------------------------------------------------------------------ L-501
def paver_section(sh, P, pv, box):
    s = pv["sec"]
    x0, y0, x1, y1 = box
    layers = [("PAVER", s["t"]), ("BEDDING", s["bed"]), ("BASE", s["base"])]
    if s["sub"]:
        layers.append(("SUBBASE", s["sub"]))
    tot = sum(t for _, t in layers)
    k = 144 if (tot + 8) / 12 * 144 < (y1 - y0) - 160 else 108
    width = 2.2
    X = XF(x0 + 40 + 1.1 * k, y0 + ((y1 - y0) - (tot + 8) / 12 * k) / 2 + 0.3 * k, k)
    pv["_sec_scale"] = '2" = 1\'-0"' if k == 144 else '1-1/2" = 1\'-0"'
    v = 0.0
    tops = []
    for name, t in layers:
        a, b = v, v - t / 12
        tops.append((name, a, b))
        poly = [X(0, a), X(width, a), X(width, b), X(0, b)]
        if name == "PAVER":
            n = 7
            for i in range(n):
                ua, ub = i * width / n + 0.01, (i + 1) * width / n - 0.01
                sh.rect(*X(ua, a), *X(ub, b), w=0.6, fill=(0.75, 0.75, 0.75) if s["perm"] else (0.85, 0.85, 0.85))
        elif name == "BEDDING":
            if s["perm"]:
                sh.gravel(poly, step=5, seed=51)
            else:
                sh.stipple(poly, step=6, r=0.4, seed=52, tri=False)
        elif name == "BASE":
            sh.gravel(poly, step=8, seed=53)
        else:
            sh.gravel(poly, step=12, seed=54)
        sh.poly(poly, w=0.6, close=True)
        v = b
    ground_hatch(sh, X(0, v), X(width, v))
    if pv["gtx"] == "Yes":
        sh.line(X(0, v + 0.02), X(width, v + 0.02), w=0.8, dashes="[3 1.5] 0")
    # edge restraint at the left end
    er = [X(-0.35, -s["t"] / 12 + 0.02), X(-0.02, -s["t"] / 12 + 0.02), X(-0.02, -(s["t"] + s["bed"]) / 12 - 0.05),
          X(-0.35, -(s["t"] + s["bed"]) / 12 - 0.05)]
    sh.poly(er, w=0.6, fill=(0.3, 0.3, 0.3), close=True)
    sh.line(X(-0.2, -(s["t"] + s["bed"]) / 12 - 0.05), X(-0.2, -(s["t"] + s["bed"]) / 12 - 0.9), w=1.0)
    ground_hatch(sh, X(-1.0, -s["t"] / 12 + 0.02), X(-0.35, -s["t"] / 12 + 0.02))
    if pv["ud_runs"]:
        sh.circle(X(width * 0.6, v + 0.25), 0.17 * k, w=0.9, fill=(1, 1, 1))
    # dimensions on the right
    xr = X(width, 0)[0] + 20
    for name, a, b in tops:
        sh.dim_v(xr, X(0, a)[1], X(0, b)[1], f"{(a - b) * 12:g}\"", side="r", ext_from=X(width, 0)[0])
    col = xr + 50
    items = [(X(width * 0.5, -s["t"] / 24), [UNIT_TXT[pv["system"]], f"{pv['pattern'].upper()} PATTERN"]),
             (X(width * 0.5, -(s["t"] + s["bed"] / 2) / 12), ["2 IN. NO. 8 STONE BEDDING; NO. 8 STONE IN JOINTS" if s["perm"] else
                                                               "1 IN. CONCRETE SAND BEDDING (ASTM C33)"]),
             (X(width * 0.5, -(s["t"] + s["bed"] + s["base"] / 2) / 12), [f"{s['base']} IN. NO. 57 STONE BASE" if s["perm"] else
                                                                           f"{s['base']} IN. DENSE-GRADED AGGREGATE BASE,",
                                                                           "" if s["perm"] else "COMPACTED TO 98 PERCENT (ASTM D698)"])]
    if s["sub"]:
        items.append((X(width * 0.5, -(s["t"] + s["bed"] + s["base"] + s["sub"] / 2) / 12),
                      [f"{s['sub']} IN. NO. 2 STONE SUBBASE" + (" (PER THE GEOTECHNICAL REPORT)" if pv.get("sub_override") else "")]))
    if pv["ud_runs"]:
        items.append((X(width * 0.6, v + 0.25), ["4 IN. PERFORATED PVC UNDERDRAIN (SEE L-101)"]))
    items.append((X(width * 0.3, v), ["NONWOVEN GEOTEXTILE ON THE SUBGRADE" if pv["gtx"] == "Yes" else "COMPACTED SUBGRADE"]))
    items.append((X(-0.2, -0.3), [f"EDGE RESTRAINT (DETAIL {P['ldet']['edge']})"]))
    stack_labels(sh, "r", col, [(p, [t for t in lines if t]) for p, lines in items], y0 + 30, y1 - 40)
    sh.text(X(-1.0, 0)[0], X(0, v)[1] + 40, f"{pv['id']}: {pv['desc']}", size=8.5, f="nb")
    sh.text(X(-1.0, 0)[0], X(0, v)[1] + 53, f"TOTAL SECTION {tot:g} IN.", size=8)


def edge_detail(sh, P, box):
    x0, y0, x1, y1 = box
    k = 144
    X = XF(x0 + 160, y0 + (y1 - y0) / 2 - 40, k)
    sh.rect(*X(0, 0), *X(1.4, -0.26), w=0.6, fill=(0.85, 0.85, 0.85))
    sh.rect(*X(0, -0.26), *X(1.4, -0.34), w=0.4)
    sh.poly([X(-0.3, 0.0), X(-0.02, 0.0), X(-0.02, -0.34), X(-0.3, -0.34)], w=0.6, fill=(0.3, 0.3, 0.3), close=True)
    sh.line(X(-0.16, -0.34), X(-0.16, -1.1), w=1.4 if False else 1.2)
    sh.gravel([X(-0.6, -0.34), X(1.4, -0.34), X(1.4, -0.9), X(-0.6, -0.9)], step=8, seed=55)
    ground_hatch(sh, X(-1.0, 0.0), X(-0.3, 0.0))
    col = X(1.4, 0)[0] + 40
    stack_labels(sh, "r", col, [(X(-0.16, -0.15), ["PLASTIC EDGE RESTRAINT ON THE BASE,", "UNDER THE BEDDING, SPIKED 12 IN. O.C."]),
                                (X(-0.16, -0.9), ["10 IN. STEEL SPIKES"]),
                                (X(0.7, -0.13), ["PAVERS"])], y0 + 40, y1 - 90)


def pattern_detail(sh, P, box):
    x0, y0, x1, y1 = box
    pats = sorted({pv["pattern"] for pv in P["pavers"]})
    u = 13
    for j, pat in enumerate(pats):
        bx, by = x0 + 40 + j * 220, y0 + (y1 - y0) / 2 - 110
        sh.rect(bx, by, bx + 180, by + 180, w=0.6)
        s = sh.shape()
        if pat.startswith("Running"):
            for r in range(int(180 / u)):
                off = (u if r % 2 else 0)
                yy = by + r * u
                s.draw_line((bx, yy), (bx + 180, yy))
                x = bx + off
                while x < bx + 180:
                    s.draw_line((x, yy), (x, min(yy + u, by + 180)))
                    x += 2 * u
        else:
            # herringbone: pavers 2u x u; each step down a diagonal places one horizontal and one vertical unit
            ang = 45 if "45" in pat else 0
            a_ = math.radians(ang)
            ca, sa = math.cos(a_), math.sin(a_)
            cx, cy = bx + 90, by + 90
            for i in range(-16, 17):
                for j in range(-16, 17):
                    ox, oy = (i + 2 * j) * u, (i - 2 * j) * u          # lattice (1, 1) and (2, -2): one horizontal, one vertical unit
                    for (ax, ay), (bx2, by2) in (((ox, oy), (ox + 2 * u, oy + u)), ((ox + 2 * u, oy - u), (ox + 3 * u, oy + u))):
                        corners = [(ax, ay), (bx2, ay), (bx2, by2), (ax, by2)]
                        pts = [(cx + px * ca - py * sa, cy + px * sa + py * ca) for px, py in corners]
                        if all(bx <= p[0] <= bx + 180 and by <= p[1] <= by + 180 for p in pts):
                            s.draw_polyline(pts + [pts[0]])
        s.finish(width=0.4, color=BLACK)
        s.commit()
        ids = ", ".join(pv["id"] for pv in P["pavers"] if pv["pattern"] == pat)
        sh.text(bx + 90, by + 200, pat.upper(), size=8.5, f="nb", align="c")
        sh.text(bx + 90, by + 213, f"({ids})", size=8, align="c")


def l501(doc, P, idx, total):
    sh = frame(doc, P, "L-501", "PAVER SECTIONS AND DETAILS", "AS NOTED", idx, total)
    items = [("sec", pv) for pv in P["pavers"]] + [("edge", None), ("pattern", None)]
    cols = 3
    rows = math.ceil(len(items) / cols)
    bw, bh = (2140 - 60) / cols, (1660 - 70) / rows
    for i, (kind, pv) in enumerate(items):
        c, r = i % cols, i // cols
        x0, y0 = 60 + c * bw, 70 + r * bh
        box = (x0, y0, x0 + bw - 30, y0 + bh - 70)
        if kind == "sec":
            paver_section(sh, P, pv, box)
            ttl, scl = f"{pv['id']} PAVER SECTION", "SCALE: " + pv["_sec_scale"]
        elif kind == "edge":
            edge_detail(sh, P, box)
            ttl, scl = "EDGE RESTRAINT", 'SCALE: 2" = 1\'-0"'
        else:
            pattern_detail(sh, P, box)
            ttl, scl = "LAYING PATTERNS", "SCALE: NOT TO SCALE"
        sh.title_mark(x0 + 10, y0 + bh - 40, str(i + 1), ttl, scl, "L-501")
    return sh


def detail_numbers(P):
    P["ldet"] = {pv["id"]: i + 1 for i, pv in enumerate(P["pavers"])}
    P["ldet"]["edge"] = len(P["pavers"]) + 1
