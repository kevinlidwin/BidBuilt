"""Builds a vector sample civil set with four retaining walls and a short geotechnical report, for testing the
retaining-wall reader. Run: python tests/make_sample_wall_plans.py
-> writes sample_wall_plans.pdf (sheets C-301 and C-501) and sample_geotech_report.pdf next to this file.

Known answers:
  RW-1  CIP cantilever          420 LF, avg 12 ft, max 16 ft, cut, about 80 LF of temporary excavation support
  RW-2  SRW / geogrid (MSE)     640 LF, avg 8 ft,  max 11 ft, fill
  RW-3  soldier pile, precast   260 LF, avg 14 ft, max 17 ft, cut, railroad zone
  RW-4  modular block gravity   300 LF, avg 6 ft,  max 8 ft,  fill
  Report: groundwater 8 to 12 ft, refusal on rock at 18 ft, 3,000 psf bearing, 42 in frost, site class D,
  existing fill and organics to undercut, pH 5.2 / 1,800 ohm-cm, OSHA type C."""
import os, pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
PPF = 3.6                      # points per foot at 1" = 20'


def text_block(page, x, y, lines, size=9):
    for i, t in enumerate(lines):
        page.insert_text((x, y + i * (size + 3)), t, fontsize=size)


def title_block(page, sheet, title):
    sh = page.new_shape()
    sh.draw_rect(pymupdf.Rect(36, 36, 2556, 1692))
    sh.draw_rect(pymupdf.Rect(2196, 1452, 2556, 1692))
    sh.finish(color=(0, 0, 0), width=1.2)
    sh.commit()
    page.insert_text((2210, 1480), "CEDAR HOLLOW PARK-AND-RIDE", fontsize=11)
    page.insert_text((2210, 1500), "SITE RETAINING WALLS", fontsize=11)
    page.insert_text((2210, 1580), title, fontsize=12)
    page.insert_text((2210, 1660), sheet, fontsize=30)


def wall_line(page, pts):
    sh = page.new_shape()
    for a, b in zip(pts, pts[1:]):
        sh.draw_line(a, b)
    sh.finish(color=(0, 0, 0), width=3.2, closePath=False)
    sh.commit()


def plan(doc):
    page = doc.new_page(width=2592, height=1728)
    title_block(page, "C-301", "RETAINING WALL PLAN")
    page.insert_text((80, 1640), 'RETAINING WALL PLAN    SCALE: 1" = 20\'', fontsize=14)
    # site context: road edges and parking rows (thin lines)
    sh = page.new_shape()
    sh.draw_line((120, 300), (1900, 300)); sh.draw_line((120, 380), (1900, 380))
    for i in range(12):
        sh.draw_line((900 + i * 40, 700), (900 + i * 40, 780))
    sh.finish(color=(0.4, 0.4, 0.4), width=0.6, closePath=False)
    sh.commit()
    # RW-1: 420 ft along the bus loop
    x0, y = 200, 450
    wall_line(page, [(x0, y), (x0 + 420 * PPF, y)])
    text_block(page, x0 + 20, y - 70, ["RW-1", "CAST-IN-PLACE CONCRETE CANTILEVER WALL", "STA 10+00.00 TO STA 14+20.00", "WALL IN CUT - SEE DETAIL 1/C-501"])
    for i, (tw, bw) in enumerate([(112.00, 100.00), (114.00, 98.00), (108.00, 100.00)]):
        text_block(page, x0 + 150 + i * 450, y + 25, [f"TW {tw:.2f}", f"BW {bw:.2f}"], 8)
    # RW-2: 640 ft, an L along the east and south parking edges (700 pt + 1604 pt)
    wall_line(page, [(2120, 300), (2120, 1000), (2120 - (640 * PPF - 700), 1000)])
    text_block(page, 1500, 925, ["RW-2", "SEGMENTAL RETAINING WALL (SRW) WITH GEOGRID", "L = 640'", "FILL WALL"])
    for i, (tw, bw) in enumerate([(106.00, 98.00), (109.00, 98.00), (104.00, 98.00)]):
        text_block(page, 1900 - i * 500, 1025, [f"TW {tw:.2f}", f"BW {bw:.2f}"], 8)
    # RW-3: 260 ft next to the rail line
    x0, y = 260, 1150
    wall_line(page, [(x0, y), (x0 + 260 * PPF, y)])
    sh = page.new_shape()
    for k in range(3):
        sh.draw_line((120, 1230 + k * 14), (1220, 1230 + k * 14))
    sh.finish(color=(0, 0, 0), width=0.8, dashes="[6 4] 0", closePath=False)
    sh.commit()
    page.insert_text((900, 1225), "EXISTING RAILROAD TRACKS", fontsize=8)
    text_block(page, x0 + 20, y - 70, ["RW-3", "SOLDIER PILE AND PRECAST CONCRETE LAGGING WALL", "STA 20+00 TO STA 22+60", "WITHIN RAILROAD ZONE OF INFLUENCE"])
    for i, (tw, bw) in enumerate([(116.00, 102.00), (119.00, 102.00), (113.00, 102.00)]):
        text_block(page, x0 + 120 + i * 300, y + 25, [f"TW {tw:.2f}", f"BW {bw:.2f}"], 8)
    # RW-4: 300 ft at the detention basin
    x0, y = 1300, 1250
    wall_line(page, [(x0, y), (x0 + 300 * PPF, y)])
    text_block(page, x0 + 20, y - 58, ["RW-4", "LARGE PRECAST MODULAR BLOCK GRAVITY WALL", "L = 300 LF  (FILL)"])
    for i, (tw, bw) in enumerate([(97.00, 91.00), (99.00, 91.00)]):
        text_block(page, x0 + 200 + i * 500, y + 25, [f"TW {tw:.2f}", f"BW {bw:.2f}"], 8)
    text_block(page, 80, 1380, [
        "GENERAL NOTES:",
        "1. SEGMENTAL AND MODULAR BLOCK WALLS SHALL BE DESIGNED BY THE CONTRACTOR'S ENGINEER (DELEGATED DESIGN).",
        "2. GUARDRAIL AT TOP OF RW-1 BY OTHERS.",
        "3. PROVIDE 6 FT BLACK VINYL-COATED CHAIN LINK FENCE ON TOP OF RW-2.",
        "4. RW-3 IS WITHIN THE RAILROAD ZONE OF INFLUENCE. OBTAIN RIGHT-OF-ENTRY AND COMPLY WITH NJ TRANSIT REQUIREMENTS.",
        "5. TEMPORARY EXCAVATION SUPPORT REQUIRED WHERE RW-1 IS WITHIN 10 FT OF THE EXISTING BUS LOOP (APPROX. 80 LF).",
    ], 10)


def schedule(doc):
    page = doc.new_page(width=2592, height=1728)
    title_block(page, "C-501", "RETAINING WALL SCHEDULE AND DETAILS")
    rows = [["WALL", "TYPE", "LOCATION", "BEGIN STA", "END STA", "LENGTH (LF)", "AVG EXPOSED HT (FT)", "MAX EXPOSED HT (FT)", "CONDITION", "REMARKS"],
            ["RW-1", "CIP CANTILEVER", "BUS LOOP - NORTH", "10+00.00", "14+20.00", "420", "12.0", "16.0", "CUT", "FORM LINER ON EXPOSED FACE"],
            ["RW-2", "SRW / GEOGRID", "PARKING - EAST", "-", "-", "640", "8.0", "11.0", "FILL", "DELEGATED DESIGN"],
            ["RW-3", "SOLDIER PILE & PRECAST LAGGING", "RAIL ROW - SOUTH", "20+00", "22+60", "260", "14.0", "17.0", "CUT", "RAILROAD ZONE"],
            ["RW-4", "MODULAR BLOCK GRAVITY", "DETENTION BASIN - WEST", "-", "-", "300", "6.0", "8.0", "FILL", ""]]
    colw = [60, 190, 170, 80, 80, 90, 130, 130, 80, 220]
    x0, y0, rh = 120, 200, 22
    page.insert_text((x0, y0 - 12), "RETAINING WALL SCHEDULE", fontsize=13)
    sh = page.new_shape()
    for r, row in enumerate(rows):
        x = x0
        for c, txt in enumerate(row):
            sh.draw_rect(pymupdf.Rect(x, y0 + r * rh, x + colw[c], y0 + (r + 1) * rh))
            page.insert_text((x + 4, y0 + r * rh + 15), txt, fontsize=8)
            x += colw[c]
    sh.finish(color=(0, 0, 0), width=0.6)
    sh.commit()
    text_block(page, 120, 420, [
        "WALL NOTES:",
        "1. CONCRETE 4,500 PSI AT 28 DAYS. REINFORCING ASTM A615 GRADE 60, EPOXY-COATED FOR RW-1.",
        "2. ARCHITECTURAL FORM LINER (ASHLAR STONE PATTERN) ON THE EXPOSED FACE OF RW-1.",
        "3. 6 IN PERFORATED PVC UNDERDRAIN WITH OUTLETS AT 50 FT O.C.",
        "4. SELECT GRANULAR BACKFILL COMPACTED TO 95% OF MODIFIED PROCTOR.",
        "5. DAMPPROOF THE BACK FACE OF CIP WALLS.",
        "6. SOLDIER PILES HP 12X53 IN 30 IN DIAMETER DRILLED SHAFTS. GALVANIZE EXPOSED STEEL.",
    ], 10)
    page.insert_text((120, 1640), "DETAIL 1 - CIP CANTILEVER WALL SECTION    SCALE: 1/2\" = 1'-0\"", fontsize=12)


REPORT = [
    ["GEOTECHNICAL ENGINEERING REPORT", "", "Proposed Cedar Hollow Park-and-Ride, Site Retaining Walls", "Prepared for: County Department of Transportation",
     "Report date: October 2026", "", "1.0 PROJECT DESCRIPTION", "The project includes four site retaining walls with exposed heights up to about 17 feet,",
     "a bus loop, parking and a detention basin."],
    ["4.0 SUBSURFACE CONDITIONS", "Six borings (B-1 through B-6) were drilled along the proposed wall alignments.",
     "Existing fill consisting of silty sand with brick and organic material was encountered to depths of 2 to 6 feet",
     "in borings B-2 and B-5.", "Auger refusal on probable bedrock was encountered at a depth of 18 feet in boring B-4.",
     "Groundwater was encountered at depths of 8 to 12 feet below existing grade in borings B-3 and B-5 during drilling.",
     "Groundwater levels will fluctuate seasonally."],
    ["5.0 RECOMMENDATIONS", "5.1 Retaining walls may be supported on shallow foundations designed for an allowable bearing pressure",
     "of 3,000 psf. Design for a soil unit weight of 125 pcf and an internal friction angle of 30 degrees.",
     "Footings shall bear at least 42 inches below finished grade for frost protection.", "The site is classified as Seismic Site Class D.",
     "Existing fill and organic soils below wall footings should be undercut and replaced with compacted structural fill.",
     "The on-site granular soils may be reused as backfill outside the reinforced zone but are not suitable within the reinforced zone of MSE walls.",
     "Laboratory testing indicated a pH of 5.2 and a minimum resistivity of 1,800 ohm-cm, a moderately corrosive environment for buried steel.",
     "Temporary excavations should be sloped or braced in accordance with OSHA regulations; the soils are classified as OSHA Type C.",
     "A representative of the geotechnical engineer should observe all footing subgrades before concrete is placed."],
]


def report(path):
    doc = pymupdf.open()
    for lines in REPORT:
        page = doc.new_page(width=612, height=792)
        y = 80
        for t in lines:
            page.insert_textbox(pymupdf.Rect(72, y, 540, y + 60), t, fontsize=10.5)
            y += 16 if len(t) < 95 else 30
    doc.save(path)
    doc.close()


def build():
    doc = pymupdf.open()
    plan(doc)
    schedule(doc)
    out = os.path.join(HERE, "sample_wall_plans.pdf")
    doc.save(out)
    doc.close()
    rep = os.path.join(HERE, "sample_geotech_report.pdf")
    report(rep)
    return out, rep


if __name__ == "__main__":
    for p in build():
        print(p)
