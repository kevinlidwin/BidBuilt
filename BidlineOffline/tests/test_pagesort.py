"""Plans told from specifications, page by page and over whole files that mix them. Every page here is made up.
Run: python tests/test_pagesort.py"""
import os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_pagesort_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import docintel, engine, pagesort as ps, scope, store  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra and not ok else ""))
    if not ok:
        FAILS.append(label)


BODY = ("Furnish the pipe in the lengths shown and lay it to the grade given on the profile.\n"
        "Keep the trench dry while the joint is made, and test each run before it is covered.\n") * 3


def spec5(num, title, page, first=False, last=False):
    head = f"Harbor Street Mains\n{title}\n{num}-{page}\n"
    return head + (f"SECTION {num}\n{title.upper()}\nPART 1 GENERAL\n1.1.\nSECTION INCLUDES\n" if first else "2.1.3.\n") + BODY + ("** END OF SECTION **\n" if last else "")


BID_TABLE = "Harbor Street Mains\nC-5\nItem #\nItem Description\nUnit\nEst. Qty\nTotal Price Per Unit\nTotal Amount\n" + "".join(
    f"{n}\nPipe laid complete, bedding and backfill included, size as noted on the plan\nLF\n{n * 40}\n" for n in range(1, 14))
BOOK = [
    ("document", "HARBOR STREET MAINS\nCONTRACT DOCUMENTS\n"),
    ("document", "TABLE OF CONTENTS\nBID FORM ........ C-1\nGENERAL CONDITIONS ...... 00700-1\nTECHNICAL SPECIFICATIONS\n"),
    ("bid document", "ADVERTISEMENT FOR BIDS\nSealed bids will be received by the clerk until noon.\n" + BODY),
    ("bid document", "4.\nWARRANTY AND GUARANTEE\nThe bidder warrants the work for a year.\n" + BODY + "B-4\n"),
    ("bid document", "5.\nPERFORMANCE BOND\nThe low bidder furnishes the bond.\n" + BODY + "B-5\n"),
    ("bid document", "BID FORM\nHarbor Street Mains\nC-4\n" + BODY),
    ("bid document", "C-5"),                                       # stands for the sideways bid table, set below
    ("document", "F1\nGOODS AND SERVICES AGREEMENT\n" + BODY),
    ("document", "F2\nThe word day means a calendar day.\n" + BODY),
    ("document", "00700-1\nGENERAL CONDITIONS\nSubsurface exploration by borings and groundwater levels.\n" + BODY),
    ("document", "PREVAILING WAGE SCHEDULE\n" + BODY),
    ("spec", "TECHNICAL SPECIFICATIONS\n"),
    ("spec", "DIVISION 2 - SITE WORK\n"),
    ("spec", spec5("02221", "Trenching", 1, first=True)),
    ("spec", spec5("02221", "Trenching", 2)),
    ("spec", "Harbor Street Mains\nTrenching\n" + BODY),           # no number and no heading, only the running head
    ("spec", spec5("02221", "Trenching", 4, last=True)),
    ("spec", "THIS PAGE BLANK\n"),
    ("spec", spec5("15410", "Plumbing Fixtures", 1, first=True, last=True)),
]


def book(pages, extra=()):
    d = pymupdf.open()
    for _, t in pages:
        if t == "C-5":
            p = d.new_page(width=792, height=612)
            p.insert_textbox((30, 20, 780, 600), BID_TABLE, fontsize=6)
            for k in range(12):
                p.draw_line((30, 40 + k * 40), (760, 40 + k * 40)); p.draw_line((30 + k * 60, 40), (30 + k * 60, 480))
        else:
            d.new_page(width=612, height=792).insert_textbox((50, 40, 580, 770), t, fontsize=9)
    for f in extra:
        f(d)
    return d


# ---------- section numbers in both forms
h = ps.section_heads("SECTION 02641\nVALVES\nPART 1\n")
check("a five-digit heading is read", [x.number for x in h] == ["02641"])
check("a six-digit heading is read as before", [x.number for x in ps.section_heads("SECTION 03 30 00 - CAST-IN-PLACE CONCRETE\nSECTION 033053.13 PADS")][:2] == ["03 30 00", "03 30 53.13"])
check("a sentence that names a section is not a heading", not ps.section_heads("SECTION 02221, Paragraph 3.2.1 notes that\nAs in Section 02221 above"))
check("old numbers find today's division", [ps.modern_number(n, t)[:2] for n, t in (("02641", "Valves, meters and appurtenances"), ("02221", "Trenching"), ("02511", "Bituminous pavement"), ("15410", "Plumbing fixtures"),
      ("15300", "Sprinklers"), ("15800", "Air distribution"), ("16720", "Fire alarm"), ("16100", "Wiring methods"), ("03300", "Cast-in-place concrete"))] == ["33", "31", "32", "22", "21", "23", "28", "26", "03"])
check("a six-digit number is left alone", ps.modern_number("26 05 00", "x") == "26 05 00")

# ---------- one page: a sideways table is not a drawing, a sideways detail is
b = book([("bid document", "C-5")])
check("a sideways letter bid table is not a drawing", not ps.is_drawing(b[0], b[0].get_text(), 792, 612))
d = pymupdf.open(); p = d.new_page(width=792, height=612)
p.insert_textbox((30, 420, 780, 600), "CURB DETAIL\nSCALE: 1/2\" = 1'-0\"\n" + "Concrete curb with a broom finish on a stone base, joints at ten feet. " * 8, fontsize=8)
p.draw_circle((300, 200), 40)
check("a sideways letter detail with a scale is a drawing", ps.is_drawing(p, p.get_text(), 792, 612))
d = pymupdf.open(); p = d.new_page(width=792, height=612)
p.insert_textbox((30, 420, 780, 600), "Flow through the yard, looking north, with the pipe under the road. " * 12, fontsize=8)
for k in range(40):
    p.draw_line((100 + k * 5, 100), (140 + k * 5, 180))
check("a sideways letter sketch with no scale is a drawing by its linework", ps.is_drawing(p, p.get_text(), 792, 612))
d = pymupdf.open(); p = d.new_page(width=2592, height=1728)
check("a full-size sheet is a drawing whatever is on it", ps.is_drawing(p, "", 2592, 1728))

# ---------- a whole book with two plan sheets bound behind it, through Bidline's own reader
def plan(d):
    p = d.new_page(width=2592, height=1728)
    p.insert_text((200, 200), "UTILITY PLAN", fontsize=30); p.insert_text((2400, 1650), "C-101", fontsize=40); p.insert_text((200, 1600), 'SCALE: 1" = 20\'', fontsize=14)
    for k in range(80):
        p.draw_line((300 + k * 10, 400), (340 + k * 10, 900))


p = store.new_project({"name": "Page sorting", "state": "NY"}); pid = p["id"]
os.makedirs(store.project_path(pid, "files"), exist_ok=True)
book(BOOK, [plan, plan]).save(store.project_path(pid, "files", "book.pdf"))
p["files"] = [{"name": "book.pdf", "stored": "book.pdf", "set": "Bid set"}]
engine.JOBS[pid] = {"status": "running", "log": [], "progress": 0, "started": 0}
S = p["sheets"] = engine.ingest(p, pid)
want = [t for t, _ in BOOK] + ["drawing", "drawing"]
got = [s["doc_type"] for s in S]
check("every page of a mixed file is sorted: cover, bid papers, contract, wages, specifications, plans", got == want, [(i + 1, g, w) for i, (g, w) in enumerate(zip(got, want)) if g != w])
check("contract pages that mention borings are not a soil report", "report" not in got)
check("a specification page is titled by its section", S[13]["title"] == "Section 02221 Trenching", S[13]["title"])
docintel.analyze(p, pid)
sp = {x["section"]: x for x in p["docs"]["specs"]}
check("the sections come out with their pages", set(sp) == {"02221", "15410"} and len(sp["02221"]["pages"]) >= 4, {k: v["pages"] for k, v in sp.items()})
check("and go to the trades of today's divisions", sp["02221"]["division"] == "31" and sp["15410"]["division"] == "22" and scope.trade_of_csi(sp["15410"]["csi"]))
t = ps.sort_file([{"type": "report", "kind": "text", "text": "BORING LOG B-%d\nBlow counts and groundwater" % k} for k in range(3)])
check("boring logs stay a soil report", t == ["report"] * 3)
D = docintel.discipline
levels = "\n".join("%.2f" % (170 + k / 7) for k in range(30))
check("a firm named Engineering and Surveying does not make a sewer profile a survey", D("", "", levels + "\nRiver Engineering and Surveying, P.C.") == "Civil")
check("a real survey is still a survey", D("", "BOUNDARY AND TOPOGRAPHIC SURVEY", "Hill Land Surveyors, Inc.") == "Survey" and D("V-101", "", "") == "Survey")
check("ductile iron, mechanical joints and products are not ductwork", D("", "", "DUCTILE IRON PIPE, MECHANICAL JOINT. PRODUCT DATA") == "")
check("a firm's name does not name the trade of a sheet with nothing else on it", D("", "", "Summit Structural Engineers, Inc.") == "")

# ---- section 261: letter-size upright pages with one drawing each, and lettering that is not in the file
def upright(title, lines=200, words=0):
    d = pymupdf.open(); g = d.new_page(width=612, height=792)
    for k in range(lines):
        g.draw_line((100 + k, 100), (100 + k, 300 + k % 7))
    y = 700
    for l in title:
        g.insert_text((60, y), l, fontsize=9); y += 12
    for k in range(words // 10):
        g.insert_text((60, 320 + 10 * k), "the owner agrees to pay for the work as it goes", fontsize=6)
    return ps.is_drawing(g, g.get_text(), 612, 792)
check("An upright letter page with a floor plan and its scale is a drawing", upright(["Proposed 1st Floor Plan  1", "8\" = 1'-0\""]) and upright(["SOUTH ELEVATION", "SCALE: 1/4\" = 1'-0\""]))
check("not without a scale, without lines, or full of words", not upright(["Proposed 1st Floor Plan"]) and not upright(["FLOOR PLAN", "1/4\" = 1'-0\""], lines=20) and not upright(["FLOOR PLAN", "1/4\" = 1'-0\""], words=300))
import docqa, geometry
check("A fraction whose upper digit ends the line above", [k for k in geometry.scale_notes("First Floor Plan  1\n8\" = 1'-0\"")] == [(9.0, "1/8\" = 1'-0\"")] and [k[0] for k in geometry.scale_notes("DETAIL 1\n3\" = 1'-0\"")] == [216], dict(geometry.scale_notes("First Floor Plan  1\n8\" = 1'-0\"")))
d = pymupdf.open(); g = d.new_page(width=1224, height=792); g.insert_text((100, 100), "FIRST FLOOR PLAN", fontsize=12)
os.makedirs(store.project_path(pid, "sheets"), exist_ok=True)
docqa.save_words(pid, "9-9", g)
blank = pymupdf.open().new_page(width=1224, height=792)
ws, tx = engine.lettering(pid, {"id": "9-9", "text_method": "ocr"}, blank)
check("Words kept from a picture stay on their lines", {w[6] for w in docqa.saved_words(pid, "9-9")} == {0} and len(docqa.saved_words(pid, "9-9")[0]) == 8)
check("A sheet measured again keeps the lettering read from its picture", [w[4] for w in ws] == ["FIRST", "FLOOR", "PLAN"] and tx == "FIRST FLOOR PLAN", ws)
ws, tx = engine.lettering(pid, {"id": "9-8", "text_method": "pdf", "outlined": [[1, 1, 9, 9, "ROOF", 100000, 0, 0]]}, g)
check("and the names of drawings plotted as outlines", [w[4] for w in ws] == ["FIRST", "FLOOR", "PLAN", "ROOF"] and "ROOF" in tx, ws)
print("\n%s" % ("ALL PASS" if not FAILS else "%d FAILED: %s" % (len(FAILS), FAILS)))
sys.exit(1 if FAILS else 0)
