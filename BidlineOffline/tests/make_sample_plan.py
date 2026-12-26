"""Builds a vector sample floor plan (retail suite, 1/4in = 1ft-0in on an ARCH D sheet) for testing.
Run: python tests/make_sample_plan.py  -> writes sample_floor_plan.pdf next to this file."""
import os, pymupdf

PPF = 18.0                     # points per foot at 1/4" = 1'-0"
OX, OY = 160.0, 160.0          # plan origin on the sheet
def X(ft): return OX + ft * PPF
def Y(ft): return OY + ft * PPF

def wall(sh, x0, y0, x1, y1, t_in):
    """Double-line wall centred on the given line, t_in thick."""
    t = t_in / 12 / 2
    if y0 == y1:
        sh.draw_line((X(x0), Y(y0 - t)), (X(x1), Y(y0 - t)))
        sh.draw_line((X(x0), Y(y0 + t)), (X(x1), Y(y0 + t)))
    else:
        sh.draw_line((X(x0 - t), Y(y0)), (X(x0 - t), Y(y1)))
        sh.draw_line((X(x0 + t), Y(y0)), (X(x0 + t), Y(y1)))

def build(path):
    doc = pymupdf.open()
    page = doc.new_page(width=2592, height=1728)
    sh = page.new_shape()
    # exterior / demising walls, 12in (existing)
    for a in [(0, 0, 60, 0), (0, 70, 60, 70), (0, 0, 0, 70), (60, 0, 60, 70)]:
        wall(sh, *a, 12)
    # interior partitions 3-5/8 stud + 2 layers 5/8 = 4.875in
    interior = [(0, 50, 60, 50), (40, 50, 40, 70), (20, 50, 20, 70), (20, 60, 40, 60), (44, 0, 44, 18), (44, 18, 60, 18)]
    for a in interior:
        wall(sh, *a, 4.875)
    # plumbing chase 6in stud = 7.25in
    wall(sh, 30, 60, 30, 70, 7.25)
    sh.finish(color=(0, 0, 0), width=0.6)
    sh.commit()
    # troffers 2x4 in stockroom/office (24), downlights at sales (30), receptacles (16)
    sh = page.new_shape()
    for i in range(6):
        for j in range(4):
            r = pymupdf.Rect(X(3 + i * 6), Y(53 + j * 4), X(3 + i * 6) + 2 * PPF, Y(53 + j * 4) + 4 * PPF)
            sh.draw_rect(r)
            sh.finish(color=(0, 0, 0), width=0.4)
    for i in range(6):
        for j in range(5):
            sh.draw_circle((X(6 + i * 7), Y(6 + j * 8)), 0.35 * PPF)
            sh.finish(color=(0, 0, 0), width=0.4)
    for i in range(16):
        x = 2 + i * 3.5
        sh.draw_circle((X(x), Y(48.5)), 0.4 * PPF)
        sh.finish(color=(0, 0, 0), fill=(0, 0, 0), width=0.3)
    sh.commit()
    # labels
    t = [("SALES AREA\n3,050 SF", 22, 25), ("STOCKROOM\n600 SF", 8, 60), ("OFFICE\n180 SF", 47, 8),
         ("RR-1\n90 SF", 24, 65), ("RR-2\n90 SF", 34, 65), ("WC-1", 25, 67), ("WC-1", 35, 67), ("L-1", 23, 62),
         ("L-1", 33, 62), ("MS-1", 42, 55)]
    for s, fx, fy in t:
        page.insert_text((X(fx), Y(fy)), s, fontsize=9)
    page.insert_text((X(0), Y(74)), 'FLOOR PLAN    SCALE: 1/4" = 1\'-0"', fontsize=14)
    page.insert_text((2200, 1500), "GROSS AREA: 4,200 SF", fontsize=10)
    page.insert_text((2200, 1640), "A-101", fontsize=28)
    page.insert_text((2200, 1580), "FLOOR PLAN", fontsize=12)
    # door schedule (ruled table)
    def table(x0, y0, title, rows, colw):
        page.insert_text((x0, y0 - 8), title, fontsize=11)
        sh = page.new_shape()
        rh = 18
        for r, row in enumerate(rows):
            x = x0
            for c, txt in enumerate(row):
                sh.draw_rect(pymupdf.Rect(x, y0 + r * rh, x + colw[c], y0 + (r + 1) * rh))
                page.insert_text((x + 4, y0 + r * rh + 13), txt, fontsize=8)
                x += colw[c]
        sh.finish(color=(0, 0, 0), width=0.5)
        sh.commit()
    table(1500, 200, "DOOR SCHEDULE", [["MARK", "SIZE", "MATERIAL", "HARDWARE"], ["101", "3070", "HM", "HW-1"], ["102", "3070", "WD", "HW-2"],
                                       ["103", "3070", "WD", "HW-2"], ["104", "3070", "WD", "HW-3"], ["105", "3070", "HM", "HW-1"]], [60, 60, 80, 70])
    table(1500, 420, "PLUMBING FIXTURE SCHEDULE", [["MARK", "DESCRIPTION", "MANUFACTURER"], ["WC-1", "Water closet, ADA, flush valve", "Kohler"],
                                                   ["L-1", "Lavatory, wall hung, sensor faucet", "Sloan"], ["MS-1", "Mop service basin", "Fiat"]], [60, 220, 100])
    doc.save(path)
    doc.close()

if __name__ == "__main__":
    out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sample_floor_plan.pdf")
    build(out)
    print(out)
