"""Sheets of the example construction sets, part 1: title block, cover, general notes and design criteria, overall plan,
wall schedule and construction notes."""
import math
import pd_draw as G
from pd_draw import Sheet, BLACK, GREY, LGREY, FILLG, THIN, MED, HEAVY, WALL, W, H, TB_X, tw, ft_in, sta, area

DATE = "11/20/2026"


# ------------------------------------------------------------------ frame and title block
def frame(doc, P, sheet_no, title, scale, idx=None, total=None):
    sh = Sheet(doc)
    sh.rect(36, 36, W - 36, H - 36, w=1.2)
    sh.line((TB_X, 36), (TB_X, H - 36), w=1.2)
    x0, x1 = TB_X + 16, W - 52
    f = P["firm"]
    sh.rect(TB_X + 10, 48, W - 46, 128, w=MED)
    sh.text((x0 + x1) / 2, 76, f[0], size=12.5, f="nb", align="c")
    sh.text((x0 + x1) / 2, 94, f[1], size=9, align="c")
    sh.text((x0 + x1) / 2, 110, f[2], size=9, align="c")
    y = 152
    sh.text(x0, y, "PROJECT", size=7, color=GREY)
    y += 16
    for i, line in enumerate(P["proj"]):
        sh.text(x0, y, line, size=12 if i == 0 else 10.5 if i == 1 else 9.5, f="nb" if i < 2 else "n")
        y += 17 if i < 2 else 15
    y += 6
    sh.text(x0, y, "OWNER", size=7, color=GREY)
    y += 14
    for line in P["owner"]:
        sh.text(x0, y, line, size=8.5 if tw(line, 8.5) < x1 - x0 else 7.5)
        y += 13
    y += 8
    sh.line((TB_X, y), (W - 36, y), w=MED)
    # revisions
    y += 4
    sh.table(TB_X + 10, y + 4, ["NO.", "DATE", "REVISION"], [["0", DATE, "ISSUED FOR BID"], ["", "", ""], ["", "", ""]],
             [34, 70, W - 46 - TB_X - 10 - 104], rh=16, size=7.5, head_size=7.5, align=["c", "c", "l"])
    y += 4 + 16 + 3 * 16 + 14
    sh.line((TB_X, y), (W - 36, y), w=MED)
    # seal area
    yb = y + 12
    sh.rect(TB_X + 40, yb, W - 76, yb + 150, w=MED, dashes="[4 3] 0")
    for i, t in enumerate(["EXAMPLE SET", "FOR TAKEOFF PRACTICE", "", "FICTIONAL PROJECT", "NOT FOR CONSTRUCTION"]):
        sh.text((x0 + x1) / 2, yb + 38 + i * 19, t, size=10 if i in (0, 1) else 8.5, f="nb" if i in (0, 1) else "n", align="c")
    y = yb + 165
    sh.line((TB_X, y), (W - 36, y), w=MED)
    rows = [("PROJECT NO.", P["proj_no"]), ("DATE", DATE), ("DRAWN BY", "RJM"), ("CHECKED BY", "KTL"), ("SCALE", scale)]
    for k, v in rows:
        y += 17
        sh.text(x0, y, k, size=7, color=GREY)
        sh.text(x0 + 92, y, v, size=8.5 if tw(v, 8.5) < x1 - x0 - 92 else 7)
    y += 12
    sh.line((TB_X, y), (W - 36, y), w=MED)
    # sheet title and number
    yt = H - 300
    sh.text(x0, yt - 16, "SHEET TITLE", size=7, color=GREY)
    yy = yt + 4
    for ln in sh.wrap(title, x1 - x0, 14, "nb"):
        sh.text(x0, yy, ln, size=14, f="nb")
        yy += 18
    sh.line((TB_X, H - 190), (W - 36, H - 190), w=MED)
    sh.text(x0, H - 168, "SHEET NUMBER", size=7, color=GREY)
    sh.text((x0 + x1) / 2, H - 100, sheet_no, size=44, f="nb", align="c")
    if idx:
        sh.text((x0 + x1) / 2, H - 62, f"SHEET {idx} OF {total}", size=9, align="c")
    return sh


def view_title(sh, x, y, title, scale, sub=None):
    sh.text(x, y, title, size=15, f="nb")
    tl = tw(title, 15, "nb")
    sh.line((x, y + 6), (x + tl, y + 6), w=HEAVY)
    sh.line((x, y + 9), (x + tl, y + 9), w=THIN)
    sh.text(x, y + 24, scale, size=9)
    if sub:
        sh.text(x + tl + 14, y, sub, size=9)


# ------------------------------------------------------------------ plan mapping
class PlanMap:
    def __init__(self, P, box, scale_ft):
        """box: page area (x0, y0, x1, y1); scale: feet per inch. The site is centered in the box."""
        self.ppf = 72 / scale_ft
        sw, shh = P["site"]
        self.x0 = box[0] + ((box[2] - box[0]) - sw * self.ppf) / 2
        self.y0 = box[1] + ((box[3] - box[1]) - shh * self.ppf) / 2
        self.sh_h = shh

    def __call__(self, p):
        return (self.x0 + p[0] * self.ppf, self.y0 + (self.sh_h - p[1]) * self.ppf)


def draw_features(sh, P, M, labels=True, size=9):
    for f in P["features"]:
        k = f["k"]
        if k == "poly":
            pts = [M(p) for p in f["pts"]]
            st = f.get("style")
            if st == "prop":
                sh.poly(pts, w=0.9, color=BLACK, close=True, dashes="[22 5 4 5] 0")
            elif st == "bldg":
                sh.poly(pts, w=MED, color=BLACK, fill=(0.88, 0.88, 0.88), close=True)
            elif st == "bridge":
                sh.poly(pts, w=MED, color=BLACK, fill=(0.95, 0.95, 0.95), close=True)
            else:
                sh.poly(pts, w=0.5, color=GREY, close=True)
        elif k == "road":
            pts = f["pts"]
            hw = f["w"] / 2
            for sgn in (-1, 1):
                off = []
                for i, (x, y) in enumerate(pts):
                    a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    L = math.hypot(dx, dy) or 1
                    off.append(M((x - sgn * dy / L * hw, y + sgn * dx / L * hw)))
                sh.poly(off, w=0.6, color=GREY)
            sh.poly([M(p) for p in pts], w=0.4, color=GREY, dashes="[14 8] 0")
        elif k == "rail":
            pts = [M(p) for p in f["pts"]]
            (xa, ya), (xb, yb) = pts[0], pts[-1]
            g = 4.7 * M.ppf / 2
            for d in (-g, g):
                sh.line((xa, ya + d), (xb, yb + d), w=0.6)
            x = xa + 6
            s = sh.shape()
            while x < xb:
                s.draw_line((x, ya - g - 3), (x, ya + g + 3))
                x += max(6, 2.0 * M.ppf * 3)
            s.finish(width=0.5, color=BLACK)
            s.commit()
        elif k == "pond":
            pts = [M(p) for p in f["pts"]]
            sh.poly(pts, w=MED, color=BLACK, close=True, dashes="[10 3] 0")
            sh.hatch(pts, spacing=14, ang=0, w=0.3, color=LGREY, dashes="[10 6] 0")
        elif k == "contour":
            pts = [M(p) for p in f["pts"]]
            sh.poly(pts, w=0.5, color=LGREY, dashes="[12 5] 0")
            sh.text(pts[-1][0] + 4, pts[-1][1] + 3, f["label"], size=7, color=GREY)
    if not labels:
        return
    for f in P["features"]:
        if f.get("label") and f["k"] not in ("contour",) and (f.get("at") or f["k"] == "text"):
            x, y = M(f["at"])
            if f.get("vert"):
                sh.text(x + 3, y, f["label"], size=size, color=GREY, align="c", rotate=90)
                continue
            sh.text(x, y, f["label"], size=size, color=GREY, align="c", f="nb" if f.get("style") == "bldg" else "n")
            if f.get("sub"):
                sh.text(x, y + size + 3, f["sub"], size=size - 1.5, color=GREY, align="c")


def wall_symbol(sh, w, M, thick=WALL, ticks=True, tick_len=5.5):
    """Wall line (heavy) with short ticks on the retained side."""
    pts = [M(p) for p in w["al"].pts]
    sh.poly(pts, w=thick, color=BLACK, join=1)
    if not ticks:
        return
    L = w["e"] - w["b"]
    step = max(10, 18 / M.ppf)
    side = -1 if w["face"] == "left" else 1      # retained side is opposite the face
    s = sh.shape()
    d = step / 2
    while d < L:
        a = w["al"].off(w["b"] + d, 0)
        b = w["al"].off(w["b"] + d, side * tick_len / M.ppf)
        s.draw_line(M(a), M(b))
        d += step
    s.finish(width=0.45, color=BLACK)
    s.commit()


def boring_symbol(sh, c, label, r=6.5, size=8, dx=9, dy=-8):
    sh.circle(c, r, w=0.7, fill=(1, 1, 1))
    s = sh.shape()
    s.draw_sector(c, (c[0] + r, c[1]), -90, fullSector=True)
    s.finish(width=0.4, color=BLACK, fill=BLACK)
    s.commit()
    s = sh.shape()
    s.draw_sector(c, (c[0] - r, c[1]), -90, fullSector=True)
    s.finish(width=0.4, color=BLACK, fill=BLACK)
    s.commit()
    sh.text(c[0] + dx, c[1] + dy, label, size=size, f="nb")


def paver_hatch(sh, pts, ang=45, spacing=7):
    sh.poly(pts, w=0.6, color=BLACK, close=True, fill=(0.97, 0.97, 0.97))
    sh.hatch(pts, spacing=spacing, ang=ang, w=0.3, color=GREY)
    sh.hatch(pts, spacing=spacing, ang=ang + 90, w=0.3, color=GREY)


def boring_xy(P, b):
    if "xy" in b:
        return b["xy"]
    w = next(x for x in P["walls"] if x["id"] == b["wall"])
    return w["al"].off(b["sta"], b["off"])


# ------------------------------------------------------------------ G-001 cover sheet
def cover(doc, P, sheets, gi, total):
    sh = frame(doc, P, "G-001", "COVER SHEET AND SHEET INDEX", "NONE", gi, total)
    sh.text(110, 190, P["proj"][0], size=40, f="nb")
    sh.text(110, 240, P["proj"][1], size=24, f="nb")
    sh.text(110, 276, P["proj"][2], size=16)
    sh.text(110, 320, "ISSUED FOR BID - NOVEMBER 20, 2026", size=13, f="nb")
    sh.line((110, 336), (1100, 336), w=HEAVY)
    # key plan
    box = (110, 400, 1240, 1180)
    sw, shh = P["site"]
    sc = max(sw / ((box[2] - box[0]) / 72), shh / ((box[3] - box[1]) / 72))
    M = PlanMap(P, box, sc)
    draw_features(sh, P, M, labels=False)
    for w in P["walls"]:
        wall_symbol(sh, w, M, thick=1.4, ticks=False)
        a = M(w["al"].at((w["b"] + w["e"]) / 2)[0])
        sh.text(a[0], a[1] - 8, w["id"], size=10, f="nb", align="c")
    for pv in P["pavers"]:
        for poly in pv.get("polys") or [pv["poly"]]:
            sh.poly([M(p) for p in poly], w=0.4, color=GREY, close=True, fill=(0.8, 0.8, 0.8))
    sh.rect(box[0] - 10, box[1] - 10, box[2] + 10, box[3] + 10, w=0.5)
    sh.north(box[2] - 40, box[1] + 40, r=22)
    view_title(sh, 110, box[3] + 50, "KEY PLAN", "NOT TO SCALE - FICTIONAL SITE")
    # sheet index
    x0, y0 = 1330, 400
    rows = [[n, t] for n, t in sheets]
    sh.table(x0, y0, ["SHEET", "TITLE"], rows, [90, 680], rh=22, size=9.5, head_size=9, title="SHEET INDEX")
    # project team
    y = y0 + 40 + 22 * (len(rows) + 1) + 40
    sh.text(x0, y, "PROJECT TEAM", size=11, f="nb")
    y += 24
    team = [("OWNER", P["owner"][0]), ("CIVIL / STRUCTURAL ENGINEER", P["firm"][0] + ", " + P["firm"][2]),
            ("GEOTECHNICAL ENGINEER", P["geofirm"].upper() + ", " + P["geo_city"].upper()),
            ("SUBSURFACE DATA", f"GEOTECHNICAL REPORT {P['geo_no']}, NOVEMBER 2026 (BOUND SEPARATELY)")]
    for k, v in team:
        sh.text(x0, y, k, size=8, color=GREY)
        sh.text(x0 + 200, y, v, size=9.5)
        y += 20
    y += 20
    sh.text(x0, y, "WALLS IN THIS CONTRACT", size=11, f="nb")
    y += 22
    for w in P["walls"]:
        sh.text(x0, y, f"{w['id']}", size=9.5, f="nb")
        sh.text(x0 + 60, y, f"{w['type']} - {w['loc']}", size=9.5)
        y += 18
    sh.text(110, 1560, "All projects, owners, consultants, borings and test results in this set are fictional and were invented for estimating "
                       "and takeoff practice with the wall estimator and Bidline Offline.", size=10, color=GREY)
    return sh


# ------------------------------------------------------------------ G-002 general notes and design criteria
def general_notes(doc, P, notes, gi, total):
    sh = frame(doc, P, "G-002", "GENERAL NOTES, DESIGN CRITERIA, LEGEND AND ABBREVIATIONS", "NONE", gi, total)
    col = [90, 790, 1490]
    cw = 640
    y = 120
    sh.text(col[0], y, "GENERAL NOTES", size=14, f="nb")
    y = sh.note_list(col[0], y + 30, notes["general"], cw, size=9.5, gap=6)
    y += 20
    sh.text(col[0], y, "CONSTRUCTION SEQUENCE AND INSPECTION", size=14, f="nb")
    y = sh.note_list(col[0], y + 30, notes["sequence"], cw, size=9.5, gap=6)
    # design criteria
    y = 120
    sh.text(col[1], y, "DESIGN CRITERIA", size=14, f="nb")
    y += 28
    for k, v in notes["criteria"]:
        sh.text(col[1], y, k, size=8.5, f="nb")
        y = sh.para(col[1] + 190, y, v, cw - 190, size=9) + 5
    y += 16
    sh.text(col[1], y, "MATERIALS", size=14, f="nb")
    y += 28
    for k, v in notes["materials"]:
        sh.text(col[1], y, k, size=8.5, f="nb")
        y = sh.para(col[1] + 190, y, v, cw - 190, size=9) + 5
    # legend
    y = 120
    x = col[2]
    sh.text(x, y, "LEGEND", size=14, f="nb")
    y += 34
    sh.line((x, y), (x + 80, y), w=1.4)
    s = sh.shape()
    for i in range(6):
        s.draw_line((x + 6 + i * 14, y), (x + 6 + i * 14, y - 5))
    s.finish(width=0.45, color=BLACK)
    s.commit()
    sh.text(x + 100, y + 3, "RETAINING WALL (TICKS ON THE RETAINED SIDE)", size=9)
    y += 30
    boring_symbol(sh, (x + 40, y), "", r=6)
    sh.text(x + 100, y + 3, "SOIL BORING (SEE GEOTECHNICAL REPORT)", size=9)
    y += 30
    sh.line((x, y), (x + 80, y), w=0.9, dashes="[22 5 4 5] 0")
    sh.text(x + 100, y + 3, "PROPERTY LINE", size=9)
    y += 30
    sh.line((x, y), (x + 80, y), w=0.5, color=LGREY, dashes="[12 5] 0")
    sh.text(x + 100, y + 3, "EXISTING CONTOUR", size=9)
    y += 30
    if P["pavers"]:
        paver_hatch(sh, [(x, y - 10), (x + 80, y - 10), (x + 80, y + 10), (x, y + 10)])
        sh.text(x + 100, y + 3, "PAVERS (SEE SHEET L-101)", size=9)
        y += 34
    sh.line((x, y), (x + 80, y), w=0.8, dashes="[10 3 2 3] 0")
    sh.text(x + 100, y + 3, "UNDERDRAIN (PERFORATED PIPE)", size=9)
    y += 30
    sh.bubble(x + 40, y + 6, "1", "S-301", r=17)
    sh.text(x + 100, y + 9, "SECTION OR DETAIL NUMBER / SHEET WHERE DRAWN", size=9)
    y += 50
    sh.rect(x, y - 10, x + 80, y + 10, w=0.5, fill=(0.88, 0.88, 0.88))
    sh.text(x + 100, y + 3, "BUILDING", size=9)
    y += 50
    sh.text(x, y, "ABBREVIATIONS", size=14, f="nb")
    y += 26
    ab = [("AASHTO", "AMERICAN ASSOCIATION OF STATE HIGHWAY AND TRANSPORTATION OFFICIALS"), ("BW", "BOTTOM OF WALL (FINISHED GRADE AT THE FACE)"),
          ("CJ", "CONTRACTION JOINT"), ("CLR", "CLEAR"), ("DIA", "DIAMETER"), ("EF", "EACH FACE"), ("EJ", "EXPANSION JOINT"),
          ("EL", "ELEVATION"), ("FFE", "FINISHED FLOOR ELEVATION"), ("FTG", "FOOTING"), ("H", "DESIGN HEIGHT (SEE TYPICAL SECTIONS)"),
          ("LF", "LINEAR FEET"), ("MSE", "MECHANICALLY STABILIZED EARTH"), ("NTS", "NOT TO SCALE"), ("O.C.", "ON CENTER"),
          ("PICP", "PERMEABLE INTERLOCKING CONCRETE PAVEMENT"), ("PVC", "POLYVINYL CHLORIDE"), ("SRW", "SEGMENTAL RETAINING WALL"),
          ("STA", "STATION"), ("TW", "TOP OF WALL"), ("TYP", "TYPICAL"), ("UNO", "UNLESS NOTED OTHERWISE")]
    for a, b in ab:
        sh.text(x, y, a, size=8.5, f="nb")
        sh.text(x + 70, y, b, size=8.5)
        y += 15
    return sh


# ------------------------------------------------------------------ C-101 overall plan
def overall_plan(doc, P, notes, borings, gi, total):
    sc = P["plan_scale"]
    sh = frame(doc, P, "C-101", "OVERALL RETAINING WALL PLAN", f'1" = {sc}\'', gi, total)
    box = (80, 90, 2140, 1520)
    M = PlanMap(P, box, sc)
    draw_features(sh, P, M)
    for pv in P["pavers"]:
        for poly in pv.get("polys") or [pv["poly"]]:
            paver_hatch(sh, [M(p) for p in poly], spacing=5 if pv.get("polys") else 7)
        c = pv.get("tag_at")
        pts = [M(p) for p in (pv.get("polys") or [pv["poly"]])[0]]
        cx = sum(p[0] for p in pts) / len(pts)
        cy = min(p[1] for p in pts) - 10
        sh.text(cx, cy, pv["id"], size=8, f="nb", align="c")
    for w in P["walls"]:
        wall_symbol(sh, w, M)
    for w in P["walls"]:
        (x0, y0), (x1, y1) = M(w["al"].pts[0]), M(w["al"].pts[-1])
        bx, by = w.get("begin_lab", (0, 0))
        ex, ey = w.get("end_lab", (0, 0))
        horiz = abs(x1 - x0) >= abs(y1 - y0)
        if horiz:
            sh.text(x0 + bx, y0 - 16 + by, f"BEGIN {w['id']} STA {sta(w['b'])}", size=8)
            sh.text(x1 + ex, y1 + 24 + ey, f"END {w['id']} STA {sta(w['e'])}", size=8, align="r")
        else:
            up = y1 < y0
            sh.text(x0 + 12 + bx, y0 + (14 if up else -8) + by, f"BEGIN {w['id']} STA {sta(w['b'])}", size=8)
            sh.text(x1 + 12 + ex, y1 + (-8 if up else 14) + ey, f"END {w['id']} STA {sta(w['e'])}", size=8)
        m, u = w["al"].at((w["b"] + w["e"]) / 2)
        side = 1 if w["face"] == "left" else -1           # labels on the exposed side
        lx, ly = M(w["al"].off((w["b"] + w["e"]) / 2, side * (40 if horiz else 30) / 1.0 * sc / 50))
        lx += w.get("lab_dx", 0)
        ly += w.get("lab_dy", 0)
        tl = tw(w["id"], 13, "nb")
        sh.rect(lx - tl / 2 - 6, ly - 15, lx + tl / 2 + 6, ly + 5, w=MED, fill=(1, 1, 1))
        sh.text(lx, ly, w["id"], size=13, f="nb", align="c")
        sh.text(lx, ly + 17, f"SEE {w['pp_sheet']}", size=7.5, align="c")
        # station ticks every 100 ft
        s = (math.floor(w["b"] / 100) + 1) * 100
        while s < w["e"]:
            a = M(w["al"].off(s, 0))
            b = M(w["al"].off(s, side * 7 / M.ppf))
            sh.line(a, b, w=0.5)
            s += 100
    for b in borings:
        boring_symbol(sh, M(boring_xy(P, b)), b["id"], dx=b.get("ldx", 9), dy=b.get("ldy", -8))
    sh.north(2060, 160)
    sh.scale_bar(1700, 1560, M.ppf, sc, n=4, label=f'GRAPHIC SCALE  1" = {sc}\'')
    view_title(sh, 90, 1590, "OVERALL RETAINING WALL PLAN", f'SCALE: 1" = {sc}\'')
    y = 1560
    for t in notes["plan"]:
        sh.text(820, y, t, size=9.5)
        y += 16
    return sh, M


# ------------------------------------------------------------------ C-501 wall schedule and construction notes
def schedule(doc, P, notes, gi, total):
    sh = frame(doc, P, "C-501", "RETAINING WALL SCHEDULE AND CONSTRUCTION NOTES", "NONE", gi, total)
    rows = []
    for w in P["walls"]:
        rows.append([w["id"], w["type"], sta(w["b"]), sta(w["e"]), str(int(w["e"] - w["b"])), f"{w['hmax']:.1f}", w["cf"], w["rem"]])
    wide = max(len(r[1]) for r in rows) > 40
    colw = [70, 370 if wide else 310, 95, 95, 100, 150, 80, 340]
    y = sh.table(110, 190, ["WALL", "TYPE", "BEGIN STA", "END STA", "LENGTH (LF)", "MAX EXP. HT (FT)", "CUT/FILL", "REMARKS"], rows, colw,
                 rh=26, size=9, head_size=8.5, title="RETAINING WALL SCHEDULE", align=["c", "l", "c", "c", "c", "c", "c", "l"])
    sh.text(110, y + 22, "LENGTHS ARE ALONG THE FRONT FACE. MAXIMUM EXPOSED HEIGHT IS TOP OF WALL MINUS FINISHED GRADE AT THE FACE (SEE PLAN AND "
                         "PROFILE SHEETS).", size=8.5, color=GREY)
    # second table: where each wall is drawn
    rows2 = [[w["id"], w["loc"], w["pp_sheet"], w["sec_ref"]] for w in P["walls"]]
    y2 = sh.table(110, y + 80, ["RW", "LOCATION", "PLAN AND PROFILE", "TYPICAL SECTION"], rows2, [70, 520, 170, 170], rh=22, size=9,
                  head_size=8.5, title="WHERE EACH WALL IS DRAWN", align=["c", "l", "c", "c"])
    yn = y2 + 60
    sh.text(110, yn, "CONSTRUCTION NOTES", size=14, f="nb")
    yn += 32
    half = (len(notes["sched"]) + 1) // 2
    sh.note_list(110, yn, notes["sched"][:half], 980, size=9.5, gap=7)
    sh.note_list(1130, yn, notes["sched"][half:], 980, size=9.5, gap=7)
    return sh
