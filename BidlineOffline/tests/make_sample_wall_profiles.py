"""Builds a vector sample retaining-wall bid set for testing the retaining-wall reader.
Run: python tests/make_sample_wall_profiles.py  -> writes sample_wall_profiles.pdf and sample_wall_profiles_expected.json
next to this file.

Sheets: C-101 wall plan (1" = 20'), C-501 wall schedule and general notes, C-502 wall profiles, and two pages
of a geotechnical report. RW-1 to RW-3 are in the schedule; RW-4 is only on the plan callouts and its profile,
so it tests the fallback path. Heights come from the TW/BW labels on the profiles."""
import json, os, pymupdf

W, H = 2592, 1728                 # ARCH D landscape, points
PPF = 72 / 20                     # 1" = 20'

EXPECTED = {
    "walls": {
        "RW-1": {"type": "CIP Cantilever", "begin": 1000.0, "end": 1420.0, "length": 420.0, "max_h": 14.5, "avg_h": 11.21,
                 "cut_fill": "Cut", "rail": "No", "temp_support": 120.0, "stations": 10},
        "RW-2": {"type": "SRW / Geogrid (MSE)", "begin": 2000.0, "end": 2260.0, "length": 260.0, "max_h": 8.0, "avg_h": 6.29,
                 "cut_fill": "Fill", "rail": "No", "trees": 6, "pavement": 540.0, "stations": 7},
        "RW-3": {"type": "Soldier Pile & Lagging", "begin": 4000.0, "end": 4180.0, "length": 180.0, "max_h": 16.0, "avg_h": 14.5,
                 "cut_fill": "Cut", "rail": "Yes", "lagging": "Precast", "stations": 5},
        "RW-4": {"type": "Modular Block Gravity", "begin": 3000.0, "end": 3140.0, "length": 140.0, "max_h": 6.0, "avg_h": 5.36,
                 "rail": "No", "stations": 4},
    },
    "geotech": {"groundwater_ft": [8.0, 12.0], "rock_ft": 15.5, "bearing_psf": 3000, "phi_deg": 30, "unit_weight_pcf": 120,
                "frost_in": 36, "reuse": "no", "osha_type": "C", "historic_fill": True},
    "scope_flags": [77, 78, 102, 46, 61, 58, 59, 60, 87],   # Scope Checklist rows the reader should flag
    "not_flagged": [94],                                    # tiebacks are noted as NOT required
}

PROFILES = {   # wall -> [(station ft, TW, BW)]
    "RW-1": [(1000, 104.00, 100.00), (1050, 108.50, 100.00), (1100, 112.00, 100.50), (1150, 114.00, 101.00), (1200, 115.50, 101.00),
             (1250, 115.50, 101.00), (1300, 115.00, 101.50), (1350, 113.00, 102.00), (1400, 109.00, 102.00), (1420, 106.00, 102.00)],
    "RW-2": [(2000, 96.00, 92.00), (2050, 98.00, 92.00), (2100, 100.00, 92.00), (2150, 100.00, 92.00), (2200, 98.50, 92.50),
             (2250, 96.50, 92.50), (2260, 95.50, 92.50)],
    "RW-3": [(4000, 120.00, 108.00), (4050, 122.00, 107.00), (4100, 122.00, 106.00), (4150, 121.00, 106.50), (4180, 119.00, 107.00)],
    "RW-4": [(3000, 88.00, 84.00), (3050, 90.00, 84.00), (3100, 90.50, 84.50), (3140, 88.50, 84.50)],
}

def sta(ft):
    return f"{int(ft // 100)}+{ft % 100:05.2f}"

def frame(page, sheet_no, title, scale=None):
    sh = page.new_shape()
    sh.draw_rect(pymupdf.Rect(36, 36, W - 36, H - 36))
    sh.draw_line((2230, 36), (2230, H - 36))
    sh.finish(color=(0, 0, 0), width=1.2)
    sh.commit()
    page.insert_text((2250, 120), "RIVERSIDE COMMONS", fontsize=14)
    page.insert_text((2250, 140), "SITE IMPROVEMENTS", fontsize=14)
    page.insert_text((2250, 162), "RIVERSIDE, NEW JERSEY", fontsize=10)
    page.insert_text((2250, 1520), title, fontsize=12)
    if scale:
        page.insert_text((2250, 1545), f"SCALE: {scale}", fontsize=10)
    page.insert_text((2250, 1640), sheet_no, fontsize=30)

def double_line(sh, pts, t_ft=1.5):
    """A wall drawn as two parallel polylines t_ft apart (in plan at 1" = 20')."""
    import math
    off = t_ft * PPF / 2
    for sgn in (-1, 1):
        out = []
        for i, (x, y) in enumerate(pts):
            a = pts[max(i - 1, 0)]; b = pts[min(i + 1, len(pts) - 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy) or 1
            out.append((x - sgn * dy / L * off, y + sgn * dx / L * off))
        for p, q in zip(out, out[1:]):
            sh.draw_line(p, q)

def plan(doc):
    page = doc.new_page(width=W, height=H)
    frame(page, "C-101", "RETAINING WALL PLAN", '1" = 20\'')
    sh = page.new_shape()
    walls = {  # polylines in points; plan lengths are close to the stationed lengths
        "RW-1": [(200, 300), (900, 300), (1650, 420)],
        "RW-2": [(250, 700), (700, 760), (1170, 760)],
        "RW-3": [(300, 1250), (950, 1250)],
        "RW-4": [(1300, 900), (1804, 900)],
    }
    for pts in walls.values():
        double_line(sh, pts)
    sh.finish(color=(0, 0, 0), width=0.8)
    sh.commit()
    # railroad north of RW-3
    sh = page.new_shape()
    for y in (1150, 1170):
        sh.draw_line((150, y), (2150, y))
    for x in range(160, 2150, 30):
        sh.draw_line((x, 1144), (x, 1176))
    sh.finish(color=(0, 0, 0), width=0.5)
    sh.commit()
    page.insert_text((1300, 1135), "NJ TRANSIT MAIN LINE (TRACK 1)", fontsize=11)
    t = [
        ((200, 285), "BEGIN RW-1 STA 10+00.00"), ((1560, 405), "END RW-1 STA 14+20.00"), ((800, 285), "RW-1"),
        ((250, 685), "BEGIN RW-2 STA 20+00.00"), ((1080, 745), "END RW-2 STA 22+60.00"), ((650, 745), "RW-2"),
        ((300, 1235), "BEGIN RW-3 STA 40+00.00"), ((860, 1235), "END RW-3 STA 41+80.00"), ((600, 1235), "RW-3"),
        ((1300, 880), "RW-4 GRAVITY BLOCK WALL (REDI-ROCK)"), ((1300, 930), "RW-4 STA 30+00.00 TO STA 31+40.00"),
        ((1650, 1000), "TW=104.00"), ((1650, 1012), "BW=100.00"),   # a plan spot elevation (not on a profile)
    ]
    for (x, y), s in t:
        page.insert_text((x, y), s, fontsize=9)
    page.insert_text((300, 1300), "RW-3 IS WITHIN 25 FT OF NJ TRANSIT TRACK\nCENTERLINE. RAILROAD FLAGGING REQUIRED.", fontsize=9)
    page.insert_text((80, 1620), 'RETAINING WALL PLAN    SCALE: 1" = 20\'', fontsize=14)

def table(page, x0, y0, title, rows, colw, rh=22, fs=8.5):
    page.insert_text((x0, y0 - 10), title, fontsize=12)
    sh = page.new_shape()
    for r, row in enumerate(rows):
        x = x0
        for c, txt in enumerate(row):
            sh.draw_rect(pymupdf.Rect(x, y0 + r * rh, x + colw[c], y0 + (r + 1) * rh))
            page.insert_text((x + 4, y0 + r * rh + 15), txt, fontsize=fs)
            x += colw[c]
    sh.finish(color=(0, 0, 0), width=0.6)
    sh.commit()

def schedule(doc):
    page = doc.new_page(width=W, height=H)
    frame(page, "C-501", "RETAINING WALL SCHEDULE AND NOTES", "AS NOTED")
    rows = [["WALL", "TYPE", "BEGIN STA", "END STA", "LENGTH (LF)", "MAX EXPOSED HT (FT)", "CUT/FILL", "REMARKS"],
            ["RW-1", "CIP CANTILEVER", "10+00.00", "14+20.00", "420", "14.5", "CUT", "FORM LINER ON EXPOSED FACE"],
            ["RW-2", "SRW WITH GEOGRID (MSE)", "20+00.00", "22+60.00", "260", "8.0", "FILL", ""],
            ["RW-3", "SOLDIER PILE & PRECAST LAGGING", "40+00.00", "41+80.00", "180", "16.0", "CUT", "ADJACENT TO NJ TRANSIT ROW"]]
    table(page, 120, 200, "RETAINING WALL SCHEDULE", rows, [70, 230, 90, 90, 90, 150, 80, 260])
    notes = [
        "GENERAL NOTES",
        "1. ALL REINFORCING STEEL SHALL BE EPOXY COATED (ASTM A775).",
        "2. PROVIDE 42 IN. HIGH CHAIN LINK SAFETY FENCE ON TOP OF ALL WALLS 4 FT AND TALLER.",
        "3. SOLDIER PILE WALL: HP14X73 IN 30 IN. DIA. DRILLED SHAFTS AT 8 FT O.C. WITH PRECAST CONCRETE LAGGING.",
        "4. SRW WALLS ARE A DELEGATED DESIGN BY THE CONTRACTOR'S PROFESSIONAL ENGINEER.",
        "5. TEMPORARY EXCAVATION SUPPORT IS REQUIRED AT RW-1 FROM STA 12+00 TO STA 13+20 WHERE THE BACK-CUT WILL NOT FIT.",
        "6. ARCHITECTURAL FORM LINER: ASHLAR STONE PATTERN ON THE EXPOSED FACE OF RW-1.",
        "7. NIGHT WORK IS REQUIRED FOR WORK WITHIN 15 FT OF THE TRACK.",
        "8. TIEBACKS ARE NOT REQUIRED FOR THE SOLDIER PILE WALL.",
        "9. REMOVE 6 TREES AND SAWCUT AND REMOVE 540 SF OF PAVEMENT AT RW-2.",
    ]
    y = 420
    for i, n in enumerate(notes):
        page.insert_text((120, y), n, fontsize=12 if i == 0 else 9.5)
        y += 34 if i == 0 else 26

def profiles(doc):
    page = doc.new_page(width=W, height=H)
    frame(page, "C-502", "RETAINING WALL PROFILES", "HORIZ 1\" = 20', VERT 1\" = 5'")
    VPF = 72 / 5
    slots = {"RW-1": (120, 120), "RW-2": (1150, 120), "RW-3": (120, 880), "RW-4": (1150, 880)}
    for wid, (x0, y0) in slots.items():
        pts = PROFILES[wid]
        s0 = pts[0][0]
        hs = 860 / (pts[-1][0] - s0)          # fit each profile in its quarter of the sheet
        datum = min(bw for _, _, bw in pts) - 4
        X = lambda s: x0 + 40 + (s - s0) * hs
        Y = lambda el: y0 + 560 - (el - datum) * VPF
        page.insert_text((x0, y0 + 20), f"{wid} PROFILE", fontsize=14)
        page.insert_text((x0, y0 + 38), "HORIZ: 1\" = 20'   VERT: 1\" = 5'", fontsize=8)
        sh = page.new_shape()
        for a, b in zip(pts, pts[1:]):
            sh.draw_line((X(a[0]), Y(a[1])), (X(b[0]), Y(b[1])))
            sh.draw_line((X(a[0]), Y(a[2])), (X(b[0]), Y(b[2])))
        for s, tw, bw in pts:
            sh.draw_line((X(s), Y(tw)), (X(s), Y(bw)))
        sh.draw_line((x0 + 30, y0 + 600), (X(pts[-1][0]) + 20, y0 + 600))
        sh.finish(color=(0, 0, 0), width=0.7)
        sh.commit()
        top = min(Y(tw) for _, tw, _ in pts)
        prev = None
        for s, tw, bw in pts:
            lift = 26 if prev is not None and X(s) - X(prev) < 50 else 0   # stagger labels of close stations
            page.insert_text((X(s) - 18, top - 40 - lift), f"TW={tw:.2f}", fontsize=7)
            page.insert_text((X(s) - 18, top - 30 - lift), f"BW={bw:.2f}", fontsize=7)
            page.insert_text((X(s) - 16, y0 + 615 + (12 if lift else 0)), sta(s), fontsize=7)
            prev = s

GEOTECH = [
    ("REPORT OF GEOTECHNICAL ENGINEERING SERVICES", 15),
    ("Riverside Commons Site Improvements, Riverside, New Jersey\nPrepared by Sample Geotechnical Consultants (fictional), October 2026", 10),
    ("1. SUBSURFACE CONDITIONS", 12),
    ("Six borings, B-1 through B-6, were drilled to depths of 20 to 30 feet below existing grade. Historic fill consisting of "
     "sand, gravel, brick and ash was encountered in borings B-2 and B-5 to depths of 6 to 8 feet. The fill is underlain by "
     "medium dense to dense silty sand and glacial till.", 10),
    ("Groundwater was encountered at depths of 8 to 12 feet below existing grade during drilling. Auger refusal on probable "
     "bedrock was encountered in boring B-4 at a depth of 15.5 feet.", 10),
    ("2. RECOMMENDATIONS", 12),
    ("Footings for cast-in-place walls may be designed for a net allowable bearing pressure of 3,000 psf. Retaining walls "
     "should be designed for a drained friction angle of 30 degrees and a total unit weight of 120 pcf for the retained soil. "
     "The frost penetration depth is 36 inches.", 10),
    ("The on-site soils are not suitable for reuse as structural backfill behind the walls and should be exported. Temporary "
     "excavations should be sloped in accordance with OSHA soil Type C.", 10),
    ("Unsuitable soils encountered at footing subgrade should be undercut and replaced with compacted crushed stone. "
     "Dewatering by sump pumps should be anticipated for excavations that extend below a depth of 8 feet.", 10),
    ("Soldier piles at RW-3 may encounter cobbles and boulders within the glacial till; temporary casing should be anticipated "
     "where caving soils are present.", 10),
]

def geotech(doc):
    blocks = list(GEOTECH)
    for chunk in (blocks[:5], blocks[5:]):
        page = doc.new_page(width=612, height=792)
        y = 72
        for txt, fs in chunk:
            r = pymupdf.Rect(72, y, 540, 760)
            used = page.insert_textbox(r, txt, fontsize=fs)
            y += (r.height - used) + 14 if used >= 0 else 60

def build(path):
    doc = pymupdf.open()
    plan(doc)
    schedule(doc)
    profiles(doc)
    geotech(doc)
    doc.save(path)
    doc.close()

if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    build(os.path.join(here, "sample_wall_profiles.pdf"))
    with open(os.path.join(here, "sample_wall_profiles_expected.json"), "w") as f:
        json.dump(EXPECTED, f, indent=1)
    print("wrote sample_wall_profiles.pdf")
