"""Builds the document-intelligence test files from the Harborview example set (all fictional):

  Harborview Project Manual - Specifications.pdf   a short project manual (six sections, PART 1-3)
  Harborview Addendum 1.pdf                        narrative + revised C-202 and C-501 (RW-2 lengthened to 380 LF)
  Harborview boring logs (scanned).pdf             two report pages rasterized with no text layer (OCR test)

Known answers used by tests/test_docintel.py:
  - Spec 03 30 00 says 4,000 psi; the drawings say 4,500 psi Class A -> a drawings-vs-spec conflict
  - Spec 31 23 00 cites Section 31 23 19 (dewatering), which is not in the manual -> missing section
  - Addendum 1 names S-302 as revised but does not include it -> "sheets not received"
  - C-501 in Addendum 1: RW-2 length 340 -> 380 and END STA 23+40.00 -> 23+80.00
"""
import os
import sys

import pymupdf
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, PageBreak

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "doc_examples")
SRC = os.path.join(HERE, "Harborview_Retaining_Walls.pdf")
GEO = os.path.join(HERE, "Harborview_Geotechnical_Report.pdf")

SPECS = [
    ("01 45 00", "QUALITY CONTROL", [
        ("1", "GENERAL", [("1.1", "SUMMARY", ["A. Section includes testing and inspection services furnished by the Owner and the Contractor's quality control."]),
                          ("1.2", "TESTING BY THE CONTRACTOR", ["A. The Contractor shall retain a testing agency for compaction testing of all backfill at the frequency in Section 31 23 00.",
                                                                "B. Concrete cylinders shall be cast and tested in accordance with ASTM C31 and ASTM C39, one set per 50 cubic yards."])]),
        ("3", "EXECUTION", [("3.1", "COORDINATION", ["A. Notify the testing agency 24 hours before each placement."])])]),
    ("03 30 00", "CAST-IN-PLACE CONCRETE", [
        ("1", "GENERAL", [("1.1", "RELATED SECTIONS", ["A. Section 31 23 00 - Excavation and Fill.", "B. Section 01 45 00 - Quality Control."]),
                          ("1.3", "SUBMITTALS", ["A. Submit concrete mix designs for each class of concrete, with strength test records.",
                                                 "B. Submit reinforcing shop drawings showing bar sizes, spacing, bends and laps.",
                                                 "C. Submit product data for form liner, waterstop, curing compound and joint sealant."]),
                          ("1.4", "QUALITY ASSURANCE", ["A. Comply with ACI 301 and ACI 318. Hot and cold weather concreting shall comply with ACI 305 and ACI 306."])]),
        ("2", "PRODUCTS", [("2.1", "CONCRETE", ["A. Structural concrete for retaining walls and footings shall be Class A, 4,000 psi at 28 days, air entrained 6 percent plus or minus 1.5 percent.",
                                                 "B. Portland cement shall conform to ASTM C150 Type I/II."]),
                           ("2.2", "REINFORCING", ["A. Reinforcing bars shall be ASTM A615 Grade 60, epoxy coated in accordance with ASTM A775.",
                                                    "B. Concrete cover 3 in. cast against earth, 2 in. formed surfaces."]),
                           ("2.3", "ACCESSORIES", ["A. Form liner: elastomeric, pattern selected by the Architect from manufacturer's standard range.",
                                                    "B. PVC waterstop, 6 in. ribbed, at all construction joints."])]),
        ("3", "EXECUTION", [("3.1", "PLACEMENT", ["A. Place concrete in continuous lifts and consolidate with internal vibrators.",
                                                   "B. Cure exposed surfaces for 7 days with curing compound conforming to ASTM C309."]),
                            ("3.2", "FIELD QUALITY CONTROL", ["A. Testing of slump, air content and cylinders shall be performed for each placement."])])]),
    ("31 23 00", "EXCAVATION AND FILL", [
        ("1", "GENERAL", [("1.2", "RELATED SECTIONS", ["A. Section 31 23 19 - Dewatering.", "B. Section 31 50 00 - Excavation Support and Protection."]),
                          ("1.3", "SUBMITTALS", ["A. Submit gradation and Proctor test results for each imported fill material."])]),
        ("2", "PRODUCTS", [("2.1", "MATERIALS", ["A. Select granular fill shall be crushed stone or gravel with not more than 10 percent passing the No. 200 sieve."])]),
        ("3", "EXECUTION", [("3.1", "EXCAVATION", ["A. Undercut soft or unsuitable subgrade as directed and replace with compacted crushed stone; this work is paid by unit price.",
                                                    "B. Surplus excavated material shall be legally disposed of off site."]),
                            ("3.2", "BACKFILL", ["A. Wall backfill shall be compacted to 95 percent of the maximum dry density (ASTM D1557) in lifts not over 8 in. loose."])])]),
    ("31 50 00", "EXCAVATION SUPPORT AND PROTECTION", [
        ("1", "GENERAL", [("1.3", "SUBMITTALS", ["A. Submit excavation support drawings and calculations sealed by a professional engineer licensed in New Jersey.",
                                                 "B. Submit a monitoring plan for adjacent structures and the Conrail track, with vibration limits."])]),
        ("2", "PRODUCTS", [("2.1", "MATERIALS", ["A. Soldier piles shall be ASTM A572 Grade 50 steel."])]),
        ("3", "EXECUTION", [("3.1", "MONITORING", ["A. Install settlement points on adjacent structures and read them weekly while excavation is open."])])]),
    ("32 32 23", "SEGMENTAL RETAINING WALLS", [
        ("1", "GENERAL", [("1.3", "SUBMITTALS", ["A. Submit wall design calculations and shop drawings sealed by a professional engineer.",
                                                 "B. Submit product data and samples for wall units and cap units."])]),
        ("2", "PRODUCTS", [("2.1", "UNITS", ["A. Wall units shall conform to ASTM C1372 with matching cap units bonded with adhesive."]),
                           ("2.2", "GEOGRID", ["A. Geogrid shall be HDPE or PET with long-term design strength as required by the wall design."])]),
        ("3", "EXECUTION", [("3.1", "INSTALLATION", ["A. Place drainage aggregate 12 in. behind the units and a 6 in. perforated underdrain at the base.",
                                                      "B. Reinforced fill shall be compacted to 95 percent of the maximum dry density (ASTM D1557)."])])]),
    ("33 46 00", "SUBDRAINAGE", [
        ("2", "PRODUCTS", [("2.1", "PIPE", ["A. Underdrain pipe shall be 6 in. perforated PVC, ASTM D3034, in filter fabric wrapped stone."])]),
        ("3", "EXECUTION", [("3.1", "INSTALLATION", ["A. Connect underdrain outlets to the storm system or daylight as shown."])])]),
]

def specs(path):
    st = ParagraphStyle("b", fontName="Helvetica", fontSize=9.5, leading=12.5)
    hd = ParagraphStyle("h", fontName="Helvetica-Bold", fontSize=10.5, leading=14, spaceBefore=6)
    flow = [Paragraph("HARBORVIEW DISTRIBUTION CENTER - SITE RETAINING WALLS", hd), Paragraph("PROJECT MANUAL - TECHNICAL SPECIFICATIONS (EXAMPLE, FICTIONAL)", st), PageBreak()]
    for num, title, parts in SPECS:
        flow.append(Paragraph(f"SECTION {num} - {title}", hd))
        for pn, ptitle, arts in parts:
            flow.append(Paragraph(f"PART {pn} - {ptitle}", hd))
            for an, atitle, items in arts:
                flow.append(Paragraph(f"{an} {atitle}", hd))
                for it in items:
                    flow.append(Paragraph(it, st))
        flow.append(Paragraph(f"END OF SECTION {num}", st))
        flow.append(PageBreak())
    SimpleDocTemplate(path, pagesize=letter, title="Harborview Project Manual").build(flow)

def _replace(page, old, new, near=None):
    """Replace a word on a drawing page (keeps the line work)."""
    hits = [w for w in page.get_text("words") if w[4] == old and (near is None or abs(w[1] - near) < 4)]
    for w in hits:
        r = pymupdf.Rect(w[:4])
        size = (r.y1 - r.y0) * 0.92
        page.add_redact_annot(r, fill=(1, 1, 1))
        page.apply_redactions(images=pymupdf.PDF_REDACT_IMAGE_NONE, graphics=pymupdf.PDF_REDACT_LINE_ART_NONE)
        page.insert_text((r.x0, r.y1 - size * 0.18), new, fontsize=size, fontname="helv")
    return len(hits)

def _rev_row(page):
    """Add revision 1 under the 'ISSUED FOR BID' row of the title block."""
    w = next(w for w in page.get_text("words") if w[4] == "ISSUED")
    row = [x for x in page.get_text("words") if abs(x[1] - w[1]) < 3 and x[0] < w[0] + 200 and x[0] > w[0] - 260]
    xs = sorted({round(x[0]) for x in row})
    y = w[3] + 11
    size = (w[3] - w[1]) * 0.95
    cols = [x for x in row if x[4] in ("0", "11/20/2026")]
    x_no = min((x[0] for x in cols if x[4] == "0"), default=xs[0])
    x_dt = min((x[0] for x in cols if x[4] == "11/20/2026"), default=xs[0] + 40)
    page.insert_text((x_no, y), "1", fontsize=size, fontname="helv")
    page.insert_text((x_dt, y), "12/05/2026", fontsize=size, fontname="helv")
    page.insert_text((w[0], y), "ADDENDUM 1", fontsize=size, fontname="helv")

def addendum(path):
    src = pymupdf.open(SRC)
    out = pymupdf.open()
    # narrative page
    pg = out.new_page(width=612, height=792)
    text = ("ADDENDUM NO. 1\nHARBORVIEW DISTRIBUTION CENTER - SITE RETAINING WALLS\nDATE: 12/05/2026\n\n"
            "This addendum forms part of the contract documents and modifies them as follows. Acknowledge receipt on the bid form.\n\n"
            "1. SHEET C-501, RETAINING WALL SCHEDULE: RW-2 IS EXTENDED TO STA 23+80.00. LENGTH REVISED FROM 340 LF TO 380 LF.\n\n"
            "2. SHEET C-202: RW-2 PLAN AND PROFILE REVISED TO SUIT ITEM 1.\n\n"
            "3. SHEET S-302: RW-2 TYPICAL SECTION REVISED - GEOGRID LENGTH INCREASED TO 0.8H AT THE EXTENSION.\n\n"
            "4. SPECIFICATION SECTION 03 30 00: NO CHANGE TO CONCRETE STRENGTH. BIDDERS SHALL CARRY FORM LINER ON RW-1 AND RW-5.\n\n"
            "END OF ADDENDUM NO. 1")
    pg.insert_textbox(pymupdf.Rect(54, 54, 558, 760), text, fontsize=10, fontname="helv")
    for pno in (4, 7):          # C-202, C-501
        out.insert_pdf(src, from_page=pno, to_page=pno)
        p = out[-1]
        _rev_row(p)
    c501 = out[2]
    _replace(c501, "340", "380")
    _replace(c501, "23+40.00", "23+80.00")
    c202 = out[1]
    _replace(c202, "23+40.00", "23+80.00")
    out.save(path, garbage=3, deflate=True)

def scanned(path):
    g = pymupdf.open(GEO)
    out = pymupdf.open()
    for pno in range(min(2, g.page_count)):
        pix = g[pno].get_pixmap(dpi=200, alpha=False)
        pg = out.new_page(width=g[pno].rect.width, height=g[pno].rect.height)
        pg.insert_image(pg.rect, pixmap=pix)
    out.save(path, deflate=True)

def main():
    os.makedirs(OUT, exist_ok=True)
    specs(os.path.join(OUT, "Harborview Project Manual - Specifications.pdf"))
    addendum(os.path.join(OUT, "Harborview Addendum 1.pdf"))
    scanned(os.path.join(OUT, "Harborview boring logs (scanned).pdf"))
    print("written to", OUT)

if __name__ == "__main__":
    sys.exit(main())
