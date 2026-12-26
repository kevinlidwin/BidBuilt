"""Sample geotechnical reports for the four example projects (portrait letter pages). The summary states the design values in
the wording Bidline's report reader recognizes, ahead of anything else that could match: groundwater, rock or refusal, bearing,
friction angle and unit weight, equivalent fluid pressure, base friction, cohesion, frost depth, OSHA soil type, site class and
backfill reuse. Everything is invented for practice: the firm, the people, the borings and the test results."""
import math, os
import pymupdf
import pd_draw as G
from pd_draw import Sheet, BLACK, GREY, LGREY, FILLG, THIN, MED, HEAVY, tw, sta
from pd_geo import UNITS, DRILL, DRILLER
from pd_site import interp
import pd_design as D

PW, PH = 612, 792
ML, MR, MT, MB = 66, 66, 84, 64
TW_ = PW - ML - MR
DATE_TXT = "November 6, 2026"
SIGN = {"HV": ("Daniel R. Okafor, P.E.", "Project Engineer", "Maria L. Castellano, P.E.", "Principal"),
        "R23": ("Stephen T. Vreeland, P.E.", "Senior Engineer", "Ruth A. Demarest, P.E.", "Principal"),
        "LV": ("Kevin J. Novak, P.E.", "Project Engineer", "Ellen M. Hartwig, P.E.", "Vice President"),
        "RV": ("Priya S. Raman, P.E.", "Project Engineer", "Thomas W. Lindqvist, P.E., L.E.G.", "Principal")}
RIG = {"HV": ("CME-55 truck-mounted rig", "3-1/4 in. I.D. hollow-stem augers"),
       "R23": ("CME-75 truck-mounted rig with NQ wireline coring", "4-1/4 in. I.D. hollow-stem augers; NQ core barrel in rock"),
       "LV": ("Diedrich D-50 ATV-mounted rig", "3-1/4 in. I.D. hollow-stem augers"),
       "RV": ("CME-850 track-mounted rig", "mud-rotary drilling with 4 in. tricone bit below 10 ft")}
PATTERN = {"TS": "ts", "FILL": "fill", "OL": "org", "SM": "sm", "TILL": "till", "ROCK": "rock", "CL": "cl", "AL": "sm"}


def ka(phi):
    return math.tan(math.radians(45 - phi / 2)) ** 2


def k0(phi):
    return 1 - math.sin(math.radians(phi))


def kp(phi):
    return math.tan(math.radians(45 + phi / 2)) ** 2


def r5(x):
    return int(round(x / 5.0) * 5)


# ====================================================================================================== page machinery
class Report:
    """Built twice: the first pass finds the page count and the page of every heading, the second writes the headers, footers
    and table of contents as each page is made (PyMuPDF does not allow drawing on a page after later pages are added)."""

    def __init__(self, P, prev=None):
        self.P = P
        self.doc = pymupdf.open()
        self.pages = []          # (Sheet, kind)
        self.toc = []            # (level, number, title, page index)
        self.figs = []           # (label, title, page index)
        self.tabs = []
        self.sh = None
        self.y = MT
        self.total = len(prev.pages) if prev else 0
        self.known = (prev.toc, prev.tabs, prev.figs) if prev else ([], [], [])

    def new_page(self, kind="text", landscape=False):
        sh = Sheet(self.doc, PW, PH)
        self.pages.append((sh, kind))
        self.sh, self.y = sh, MT
        if len(self.pages) > 1:
            self.header_footer(sh, len(self.pages))
        return sh

    def header_footer(self, sh, i):
        P = self.P
        sh.text(ML, 40, P["geofirm"].replace(" (fictional)", "") + "  |  Report of Geotechnical Investigation", size=7.5, color=GREY)
        sh.text(PW - MR, 40, f"{P['proj'][0].title()}  |  {P['geo_no']}", size=7.5, color=GREY, align="r")
        sh.line((ML, 46), (PW - MR, 46), w=0.4, color=LGREY)
        sh.line((ML, PH - 44), (PW - MR, PH - 44), w=0.4, color=LGREY)
        sh.text(ML, PH - 32, "Fictional sample report for takeoff practice - not for design or construction", size=7, color=GREY)
        sh.text(PW - MR, PH - 32, f"Page {i} of {self.total or '?'}", size=7.5, color=GREY, align="r")

    def need(self, h):
        if self.sh is None or self.y + h > PH - MB:
            self.new_page()

    # ---- text
    def h1(self, num, title):
        self.need(70)
        self.y += 8
        self.sh.text(ML, self.y, f"{num}  {title.upper()}", size=11.5, f="sb")
        self.toc.append((1, num, title, len(self.pages)))
        self.y += 20

    def h2(self, num, title):
        self.need(46)
        self.y += 4
        self.sh.text(ML, self.y, f"{num}  {title}", size=10, f="sb")
        self.toc.append((2, num, title, len(self.pages)))
        self.y += 16

    def p(self, text, size=9.5, indent=0, gap=7, f="s"):
        lead = size * 1.38
        lines = self.sh.wrap(text, TW_ - indent, size, f) if self.sh else None
        if self.sh is None:
            self.new_page()
            lines = self.sh.wrap(text, TW_ - indent, size, f)
        for ln in lines:
            self.need(lead)
            self.sh.text(ML + indent, self.y, ln, size=size, f=f)
            self.y += lead
        self.y += gap

    def bullets(self, items, size=9.5):
        lead = size * 1.38
        for t in items:
            lines = self.sh.wrap(t, TW_ - 16, size, "s")
            self.need(lead * min(2, len(lines)))
            self.sh.rect(ML + 4, self.y - size * 0.42, ML + 7.4, self.y - size * 0.42 + 3.4, w=0, fill=BLACK)   # drawn, not a glyph:
            # a bullet character would join the items into one sentence for the report reader
            for ln in lines:
                self.need(lead)
                self.sh.text(ML + 16, self.y, ln, size=size, f="s")
                self.y += lead
            self.y += 2
        self.y += 5

    def table(self, header, rows, colw, size=8, head_size=7.5, align=None, title=None, rh=15, note=None):
        """Ruled table that continues on the next page with its header repeated."""
        i = 0
        first = True
        while i < len(rows) or (first and not rows):
            nl = max(len(h.split("\n")) for h in header)
            hh = max(rh, nl * (head_size + 2) + 8)
            room = PH - MB - self.y - hh - (24 if title and first else 6)
            n = max(1, int(room // rh))
            if room < rh * 3 and (i < len(rows)):
                self.new_page()
                continue
            part = rows[i:i + n]
            ttl = (title if first else (title + " (continued)" if title else None))
            y0 = self.y + (16 if ttl else 0)
            yb = self.sh.table(ML, y0, header, part, colw, rh=rh, size=size, head_size=head_size, align=align, title=ttl)
            self.y = yb + 8
            i += n
            first = False
            if i < len(rows):
                self.new_page()
            if not rows:
                break
        if note:
            for ln in self.sh.wrap(note, TW_, 7.5, "s"):
                self.need(10)
                self.sh.text(ML, self.y + 2, ln, size=7.5, color=GREY)
                self.y += 10
            self.y += 6

    def kv_table(self, rows, w0=190, title=None, size=8.5):
        """Two-column parameter table with wrapped values."""
        if title:
            self.need(40)
            self.sh.text(ML, self.y + 4, title, size=9.5, f="sb")
            self.y += 14
        w1 = TW_ - w0
        total = sum(len(self.sh.wrap(v, w1 - 10, size, "s")) * size * 1.3 + 7 for _, v in rows) if self.sh else 0
        if total < PH - MB - MT - 20:
            self.need(total + 4)
        for k_, v in rows:
            lines = self.sh.wrap(v, w1 - 10, size, "s")
            h = len(lines) * size * 1.3 + 7
            self.need(h + 2)
            self.sh.rect(ML, self.y, ML + w0, self.y + h, w=0.5, fill=FILLG)
            self.sh.rect(ML + w0, self.y, ML + TW_, self.y + h, w=0.5)
            klines = self.sh.wrap(k_, w0 - 10, size, "sb")
            for j, ln in enumerate(klines):
                self.sh.text(ML + 5, self.y + size + 3 + j * size * 1.3, ln, size=size, f="sb")
            for j, ln in enumerate(lines):
                self.sh.text(ML + w0 + 5, self.y + size + 3 + j * size * 1.3, ln, size=size)
            self.y += h
        self.y += 10

    def finish(self, path):
        P = self.P
        self.doc.set_metadata({"title": f"Report of Geotechnical Investigation - {P['proj'][0].title()} (fictional sample)",
                               "author": P["geofirm"], "subject": "Geotechnical report (fictional, for takeoff practice)"})
        self.doc.subset_fonts()
        G.fix_tounicode(self.doc)
        self.doc.save(path, garbage=3, deflate=True)
        self.doc.close()


# ====================================================================================================== project facts
def facts(P):
    k = P["key"]
    s = P["soil"]
    B = P["borings"]
    gws = [b["gw"] for b in B if b.get("gw") is not None]
    F = dict(k=k, s=s, gw=(min(gws), max(gws)) if gws else None, nb=len(B), dmin=min(b["depth"] for b in B), dmax=max(b["depth"] for b in B))
    F["ka"], F["k0"], F["kp"] = ka(s["phi1"]), k0(s["phi1"]), kp(s["phi2"] if s["phi2"] > 0 else 30)
    F["efp_a"] = s.get("efp") or int(round(F["ka"] * s["g1"]))
    F["efp_0"] = r5(F["k0"] * s["g1"]) if not s.get("c2") else 75
    F["efp_p"] = r5(kp(s["phi2"]) * s["g2"] / 1.5) if s["phi2"] > 0 else 250
    F["walls"] = P["walls"]
    F["sp"] = [w for w in P["walls"] if w["sys"] == "SP"]
    F["infil"] = P.get("infil") or []
    return F


def wall_list(P):
    return "; ".join(f"{w['id']}, a {w['type'].lower().replace('srw', 'segmental').replace('mse', 'MSE').replace('cip', 'CIP')} wall about "
                     f"{w['e'] - w['b']:.0f} ft long and up to {w['hmax']:.1f} ft high ({'in cut' if w['cf'] == 'CUT' else 'in fill'})"
                     for w in P["walls"])


def summary_sentences(P, F):
    """The design values, in the order and wording the report reader takes them."""
    k, s = P["key"], P["soil"]
    out = []
    if k == "HV":
        out.append(f"Groundwater was encountered at depths of {F['gw'][0]:g} to {F['gw'][1]:g} feet below the existing ground surface during "
                   "drilling, and seasonal levels may be 1 to 2 feet higher.")
        out.append("Auger refusal on probable bedrock or a large boulder was encountered at a depth of 22 feet in boring B-4, at the "
                   "soldier pile wall RW-3; the other borings were terminated in dense glacial till.")
        out.append(f"Wall footings bearing on the native sand or glacial till, or on compacted crushed stone placed after undercutting, may be "
                   f"designed for an allowable bearing pressure of {s['qall']:,} psf.")
        out.append(f"For design, use a friction angle of {s['phi1']} degrees and a unit weight of {s['g1']} pcf for both the retained soil "
                   "and the foundation soils.")
        out.append(f"For drained level backfill, use an active equivalent fluid pressure of {F['efp_a']} pcf for walls free to rotate.")
        out.append(f"Use a coefficient of friction of {s['mu']:.2f} between cast-in-place concrete or the leveling pad and the foundation soils.")
        out.append(f"The frost penetration depth is {s['frost_in']} inches; place the bottom of footings and leveling pads at least "
                   f"{s['frost_in'] / 12:g} feet below the lowest adjacent finished grade.")
        out.append("The historic fill, the organic silt and the silty sands are not suitable for reuse as wall backfill; import select "
                   "granular backfill for all walls.")
        out.append("Temporary excavations in the fill and sands should be treated as OSHA Type C soil.")
        out.append("The site is classified as Site Class D for seismic design.")
    elif k == "R23":
        out.append(f"Groundwater was encountered at depths of {F['gw'][0]:g} to {F['gw'][1]:g} feet below the existing ground surface, "
                   "generally within the glacial till.")
        out.append("Bedrock (gneiss) was encountered at depths of 18 to 24 feet in borings B-7 to B-9 at the soldier pile wall RW-13 and "
                   "was cored for 10 feet in each boring.")
        out.append(f"Footings bearing on the dense glacial till may be designed for an allowable bearing pressure of {s['qall']:,} psf.")
        out.append(f"For the retained soil and wall backfill, use a friction angle of {s['phi1']} degrees and a unit weight of "
                   f"{s['g1']} pcf.")
        out.append(f"For level backfill, use an active equivalent fluid pressure of {s['efp']} pcf.")
        out.append(f"Use a coefficient of friction of {s['mu']:.2f} for sliding of footings and leveling pads on the glacial till.")
        out.append(f"The frost penetration depth is {s['frost_in']} inches.")
        out.append("The glacial till and the embankment fill are not suitable for use as wall backfill because of their cobbles, boulders "
                   "and variable fines; import select granular backfill for the reinforced zone and behind the walls.")
        out.append("Temporary excavations in the dense glacial till may be treated as OSHA Type B soil; treat the embankment fill as "
                   "Type C where it is loose or wet.")
        out.append("The site is classified as Site Class C for seismic design.")
    elif k == "LV":
        out.append(f"Perched water was encountered at depths of {F['gw'][0]:g} to {F['gw'][1]:g} feet in borings B-2 and B-5, in sand seams "
                   "within the clay; the other borings were dry during and after drilling.")
        out.append(f"Footings and leveling pads bearing on the stiff lean clay may be designed for an allowable bearing pressure of "
                   f"{s['qall']:,} psf.")
        out.append(f"The lean clay has an undrained shear strength of {s['c2']:,} psf for design of the wall foundations.")
        out.append(f"For imported granular backfill, use a friction angle of {s['phi1']} degrees and a unit weight of {s['g1']} pcf.")
        out.append(f"Walls that retain the on-site clay should be designed for an active equivalent fluid pressure of {s['efp']} pcf.")
        out.append(f"Use a coefficient of friction of {s['mu']:.2f} for sliding on the clay.")
        out.append(f"The frost penetration depth is {s['frost_in']} inches in the Naperville area.")
        out.append("The on-site clay is not suitable for reuse as wall backfill; import select granular backfill for the reinforced zone "
                   "and behind all walls.")
        out.append("Temporary excavations in the stiff clay may be treated as OSHA Type B soil.")
        out.append("The site is classified as Site Class D for seismic design.")
    else:
        out.append(f"Groundwater was encountered at depths of {F['gw'][0]:g} to {F['gw'][1]:g} feet below the existing ground surface in the "
                   "alluvium, and it fluctuates with the river stage.")
        out.append(f"Footings bearing on the medium dense alluvium or the glacial till may be designed for an allowable bearing pressure "
                   f"of {s['qall']:,} psf.")
        out.append(f"For design, use a friction angle of {s['phi1']} degrees and a unit weight of {s['g1']} pcf for the retained soil, the "
                   "wall backfill and the foundation soils.")
        out.append(f"For drained level backfill, use an active equivalent fluid pressure of {F['efp_a']} pcf.")
        out.append(f"Use a coefficient of friction of {s['mu']:.2f} for sliding of footings on the alluvium and till.")
        out.append(f"The frost penetration depth is {s['frost_in']} inches.")
        out.append("The fill and the alluvium are not suitable for reuse as wall backfill because of their fines content and the "
                   "petroleum-impacted soil near the fuel island; import select granular backfill.")
        out.append("Temporary excavations in the fill and alluvium should be treated as OSHA Type C soil.")
        out.append(f"The site is classified as Site Class D for seismic design; use a horizontal seismic coefficient kh of "
                   f"{s['seis_kh']:.2f} for the walls.")
    return out


# ====================================================================================================== pages
def cover(R):
    P = R.P
    sh = R.new_page("cover")
    sh.rect(ML - 10, 70, PW - MR + 10, 150, w=0, fill=(0.16, 0.24, 0.32))
    sh.text(ML + 6, 104, P["geofirm"].replace(" (fictional)", "").upper(), size=15, f="sb", color=(1, 1, 1))
    sh.text(ML + 6, 124, f"Geotechnical Engineers  |  {P['geo_city']}", size=9.5, color=(0.85, 0.88, 0.92))
    sh.text(ML + 6, 140, "(fictional firm)", size=8, color=(0.85, 0.88, 0.92))
    y = 240
    sh.text(ML, y, "REPORT OF", size=12, color=GREY)
    sh.text(ML, y + 30, "GEOTECHNICAL INVESTIGATION", size=22, f="sb")
    sh.line((ML, y + 44), (PW - MR, y + 44), w=1.2, color=(0.16, 0.24, 0.32))
    y += 80
    sh.text(ML, y, "Proposed Retaining Walls", size=14, f="sb")
    sh.text(ML, y + 24, P["proj"][0].title(), size=13)
    sh.text(ML, y + 44, P["proj"][2].title(), size=11)
    y += 100
    rows = [("Prepared for", P["client"][0].upper() + P["client"][1:] if P["client"].startswith("the ") else P["client"]),
            ("Civil / structural engineer", P["firm"][0].title().replace("(Fictional)", "(fictional)")),
            ("Report number", P["geo_no"]), ("Date", DATE_TXT)]
    for k_, v in rows:
        sh.text(ML, y, k_, size=8.5, color=GREY)
        sh.text(ML + 170, y, v, size=10)
        y += 22
    y += 40
    sh.rect(ML, y, PW - MR, y + 92, w=0.8, dashes="[4 3] 0")
    for i, t in enumerate(["SAMPLE REPORT FOR TAKEOFF PRACTICE", "The firm, the people, the project, the borings and the test results in",
                           "this report are invented. It goes with the example drawing set of the same name.",
                           "Not for design or construction."]):
        sh.text(PW / 2, y + 24 + i * 17, t, size=10 if i == 0 else 9, f="sb" if i == 0 else "s", align="c")


def letter(R, F):
    P = R.P
    sh = R.new_page()
    y = MT + 10
    sh.text(ML, y, DATE_TXT, size=9.5)
    y += 30
    for ln in [P["client"][0].upper() + P["client"][1:] if P["client"].startswith("the ") else P["client"],
               "c/o " + P["firm"][0].title().replace("(Fictional)", "(fictional)"), P["firm"][2].title()]:
        sh.text(ML, y, ln, size=9.5)
        y += 13
    y += 14
    sh.text(ML, y, f"Re:   Report of Geotechnical Investigation, {P['proj'][0].title()} - Proposed Retaining Walls", size=9.5, f="sb")
    sh.text(ML + 26, y + 13, f"{P['proj'][2].title()}  |  Our report {P['geo_no']}", size=9.5, f="sb")
    R.y = y + 40
    R.p("Ladies and Gentlemen:")
    R.p(f"We are pleased to submit this report of our geotechnical investigation for the proposed retaining walls at the "
        f"{P['proj'][0].title()}. The work included {F['nb']} test borings, laboratory testing of selected samples and engineering "
        "analyses. The report presents the subsurface conditions we found and our recommendations for the design and construction of "
        "the walls, their foundations, backfill and drainage, and for the excavations needed to build them.")
    R.p("The key design values are listed in Section 1 and in Table 2. The subsurface conditions between the borings may differ from "
        "those described here; our recommendations assume that we will observe the wall foundation subgrades and test the backfill "
        "during construction.")
    R.p("We appreciate the opportunity to work on this project. Please call us with any questions.")
    R.p("Very truly yours,")
    firm = P["geofirm"].replace(" (fictional)", "").upper()
    R.y += 26
    a, at, b, bt = SIGN[P["key"]]
    sh = R.sh
    sh.text(ML, R.y, firm, size=9, f="sb")
    R.y += 44
    sh.text(ML, R.y, a + " (fictional)", size=9.5)
    sh.text(ML + 260, R.y, b + " (fictional)", size=9.5)
    sh.text(ML, R.y + 13, at, size=9, color=GREY)
    sh.text(ML + 260, R.y + 13, bt, size=9, color=GREY)


def toc_page(R):
    sh = R.new_page()
    R.toc_page = len(R.pages) - 1
    fill_toc(R)
    return sh


def fill_toc(R):
    sh = R.sh
    toc, tabs, figs = R.known
    y = MT + 10
    sh.text(ML, y, "TABLE OF CONTENTS", size=12, f="sb")
    y += 26
    for lvl, num, title, pg in toc:
        x = ML + (0 if lvl == 1 else 18)
        sz = 9.5 if lvl == 1 else 9
        t = f"{num}  {title.upper() if lvl == 1 else title}"
        sh.text(x, y, t, size=sz, f="sb" if lvl == 1 else "s")
        sh.text(PW - MR, y, str(pg), size=sz, align="r")
        x2 = x + tw(t, sz, "sb" if lvl == 1 else "s") + 6
        dots = "." * max(0, int((PW - MR - 18 - x2) / 3.0))
        sh.text(x2, y, dots, size=sz, color=LGREY)
        y += 14 if lvl == 1 else 12.5
    y += 14
    for head, lst in (("TABLES", tabs), ("FIGURES", figs)):
        sh.text(ML, y, head, size=9.5, f="sb")
        y += 14
        for lab, title, pg in lst:
            sh.text(ML + 18, y, f"{lab}  {title}", size=9)
            sh.text(PW - MR, y, str(pg), size=9, align="r")
            y += 12.5
        y += 8
    sh.text(ML, y, "APPENDICES", size=9.5, f="sb")
    y += 14
    for t in R.appx:
        sh.text(ML + 18, y, t, size=9)
        y += 12.5


# ---------------------------------------------------------------------------------------------------- body text
def body(R, F):
    P = R.P
    k, s = P["key"], P["soil"]
    R.new_page()
    R.h1("1", "Summary of Findings and Recommendations")
    R.p("The findings and design values below govern the wall design. They are explained in the sections that follow.")
    R.bullets(summary_sentences(P, F))
    R.h1("2", "Project Description")
    R.p(f"The project includes {len(P['walls'])} permanent retaining walls: {wall_list(P)}. The wall layout, stationing and grades are "
        f"from the drawings by {P['firm'][0].title().replace('(Fictional)', '(fictional)')} dated November 2026 (project {P['proj_no']}).")
    extra = {"HV": "The site is a former rail yard in the Hackensack Meadowlands. Historic fill covers much of the site, and the "
                   "Conrail Lehigh Line runs along the south property line within 25 ft of wall RW-3.",
             "R23": "The walls widen Route 23 and build Ramp B at the Parish Drive interchange. The existing highway embankment was "
                    "built in the 1960s of local glacial soils; residences line Parish Drive west of the bridge.",
             "LV": "Phase 2 adds 18 townhome units on a former farm field that slopes gently toward the existing stormwater pond. The "
                   "walls create the level building pads and the pond edge.",
             "RV": "The transit base occupies an industrial site on the Duwamish River floodplain. The BNSF mainline runs along the "
                   "south edge, within 25 ft of the soldier pile wall RW-21, and a fueling island operated on the site until 2019."}[k]
    R.p(extra)
    R.h1("3", "Field Exploration")
    d0, d1 = DRILL[k]
    rig, meth = RIG[k]
    R.p(f"{DRILLER[k].replace(' (fictional)', '')} (fictional) drilled {F['nb']} borings, B-1 to B-{F['nb']}, between {d0} and {d1} with a "
        f"{rig}, using {meth}. The borings were drilled to depths of {F['dmin']:g} to {F['dmax']:g} feet. Our field engineer located the "
        "borings by taping from the staked wall alignments and logged the soils as they were sampled. Ground surface elevations are "
        "interpolated from the topographic survey and are approximate.")
    R.p("Standard penetration tests (ASTM D1586) were run at 2.5 ft intervals to 10 ft and at 5 ft intervals below, with an "
        "automatic hammer (140 lb, 30 in. drop). The number of blows for the second and third 6 in. increments is the standard "
        "penetration resistance, N, shown on the logs. Water levels were measured during drilling and at completion; the borings "
        "were then backfilled with cement-bentonite grout.")
    if k == "R23":
        R.p("Where auger refusal occurred at the soldier pile wall, the borings were advanced into rock with an NQ wireline core "
            "barrel. Core recovery and rock quality designation (RQD) are shown on the logs.")
    if F["infil"]:
        t = F["infil"][0]
        R.p(f"An infiltration test ({t['id']}) was run at the location of paver area {t['area']} with a {t['method']}, at a depth of "
            f"{t['depth']:g} ft, the expected bottom of the permeable paver subbase.")
    R.p("The boring locations are shown on Figure 1, and the logs are in Appendix A. Table 1 summarizes the borings.")
    R.h1("4", "Laboratory Testing")
    tests = "natural moisture content (ASTM D2216), percent finer than the No. 200 sieve (ASTM D1140), grain size (ASTM D6913)"
    if k == "LV":
        tests += ", Atterberg limits (ASTM D4318) and unconfined compressive strength of the clay (ASTM D2166)"
    elif k == "HV":
        tests += ", Atterberg limits and organic content (ASTM D2974) of the organic silt, and a corrosion series (pH, resistivity, sulfate and chloride)"
    else:
        tests += ", and a corrosion series (pH, resistivity, sulfate and chloride)"
    R.p(f"Selected samples were tested for {tests}. The results are in Table 3 and on Figure 4, and the soil descriptions on the logs "
        "were adjusted to agree with them.")
    R.h1("5", "Subsurface Conditions")
    R.h2("5.1", "Strata")
    for u, (uscs, desc, kind, nr, wr) in UNITS[k].items():
        if not any(u == x for b in P["borings"] for _, x in b["strata"]):
            continue
        thick = [bt - tp for b in P["borings"] for (bt, x), tp in zip(b["strata"], [0] + [q[0] for q in b["strata"]]) if x == u]
        ns = [sm["N"] for b in P["borings"] for sm in b["samples"] if sm["unit"] == u]
        rng = f"N-values of {min(ns)} to {max(ns) if max(ns) < 100 else '50 blows for less than 6 in.'}" if ns else ""
        name = desc.split(":")[0] if ":" in desc else desc.split(",")[0]
        txt = f"{desc}. Found in {sum(1 for b in P['borings'] if any(x == u for _, x in b['strata']))} borings, "
        txt += f"{min(thick):g} to {max(thick):g} ft thick" if u not in ("TILL", "CL", "ROCK") else "to the bottom of the borings"
        if rng:
            txt += f"; {rng}."
        else:
            txt += "."
        R.p(txt)
    R.h2("5.2", "Groundwater")
    gw_txt = {"HV": "Groundwater levels are controlled by the tidal Hackensack River and the site drainage. Expect water in footing "
                    "excavations below elevation 96 to 98 and in the soldier pile shafts.",
              "R23": "Most wall footings will be above the groundwater, but the soldier pile shafts at RW-13 will extend below it.",
              "LV": "The perched water lies on the clay in thin sand seams and will seep into excavations at a slow rate; it can be "
                    "handled with sumps.",
              "RV": "Excavations for RW-22 and the soldier pile shafts at RW-21 will extend below the groundwater. Dewatering of "
                    "the alluvium is needed for the RW-22 footings, and the shafts should be drilled with casing or slurry."}[k]
    R.p(gw_txt)
    if k in ("HV", "R23"):
        R.h2("5.3", "Rock and Obstructions")
        R.p({"HV": "Boring B-4 met refusal on a boulder or the top of rock at 22 ft. Cobbles and boulders are common in the glacial "
                   "till, and the historic fill holds brick, timber and concrete rubble.",
             "R23": "The gneiss is hard, slightly weathered and moderately fractured, with RQD of 58 to 82 percent. The glacial till "
                    "contains cobbles and boulders up to 3 ft across, which will slow drilling and may require coring."}[k])
    R.h1("6", "Design Recommendations")
    R.h2("6.1", "Wall Foundations")
    sub = {"HV": "the native sand or glacial till", "R23": "the dense glacial till", "LV": "the stiff lean clay",
           "RV": "the medium dense alluvium or the glacial till"}[k]
    R.p(f"Support the cantilever wall footings and the leveling pads of the block and segmental walls on {sub}. Remove the topsoil, "
        "fill and any organic or soft soil from below the footings and replace it with compacted crushed stone. The net allowable "
        f"bearing pressure is {s['qall']:,} psf; it may be increased by one-third for short-term seismic loads. Settlement under this "
        "pressure should be less than 1 inch, with differential settlement under 1/2 inch over 30 ft.")
    if k == "HV":
        R.p("Where the organic silt (borings B-6 and B-7) lies within 3 ft below the bottom of a footing or leveling pad, undercut it and "
            "replace it with crushed stone wrapped in geotextile. We estimate 2 to 5 ft of undercut along parts of RW-2 and RW-4.")
    R.p(f"Place the bottom of the footings at least {s['D']:g} ft below the finished grade in front of the wall, which is also "
        f"below the {s['frost_in']} in. frost depth.")
    R.h2("6.2", "Lateral Earth Pressures")
    rows = [("Retained soil", f"φ = {s['phi1']}°, γ = {s['g1']} pcf" + ("" if k != "LV" else " (imported granular backfill)")),
            ("Active (wall free to rotate)", f"Ka = {F['ka']:.2f}; equivalent fluid pressure {F['efp_a']} pcf" +
             (" (walls retaining the site clay)" if k == "LV" else "")),
            ("At rest (restrained walls)", f"K0 = {F['k0']:.2f}; equivalent fluid pressure {F['efp_0']} pcf"),
            ("Passive (in front of the toe)", f"allowable equivalent fluid pressure {F['efp_p']} pcf below the frost depth, factor of safety "
                                              "1.5 included; ignore the upper 2 ft"),
            ("Surcharge", "uniform surcharge q times Ka over the full height (250 psf for traffic unless noted on the drawings)")]
    if s.get("seis_kh"):
        h = s["seis_kh"]
        rows.append(("Seismic increment", f"kh = {h:.2f}; add 3/8 kh γ H² (Seed and Whitman), applied at 0.6H above the base"))
    R.kv_table(rows)
    R.p("These pressures assume level backfill drained by the aggregate and underdrain shown on the drawings. Add hydrostatic "
        "pressure where the drainage cannot be provided.")
    R.h2("6.3", "Sliding and Overturning")
    R.p(f"Resist sliding with friction on the base, using the coefficient of friction of {s['mu']:.2f} given in Section 1, and neglect "
        "passive resistance in front of the toe unless the soil there is protected from removal. Provide a factor of safety of at "
        "least 1.5 against sliding and 2.0 against overturning, with the resultant in the middle third of the footing.")
    if F["sp"]:
        R.h2("6.4", "Soldier Pile Walls")
        w = F["sp"][0]
        d = w["dsg"]
        R.p(f"Design the cantilever soldier piles at {w['id']} with the active pressure above acting over the pile spacing and, below "
            f"the excavation, over the shaft diameter. Use an allowable passive equivalent fluid pressure of {F['efp_p']} pcf acting over "
            f"three shaft diameters, not more than the pile spacing. Ignore the upper 1.5 ft of passive resistance below the "
            "excavation. The drawings show the resulting embedments.")
        if k == "R23":
            R.p("Where rock is above the design tip, socket the shafts at least 5 ft into rock; an allowable side resistance of 10 ksf "
                "may be used in the gneiss below the weathered zone.")
        if k in ("HV", "RV"):
            R.p("The soils are corrosive to buried steel (see Section 7.4). Galvanize the piles, or add a sacrificial thickness of "
                "1/16 in. to each face, and encase the steel below the excavation in structural concrete.")
        R.p("Temporary casing should be available for the shafts. Expect caving in the loose sand and below the groundwater.")
    nsec = "6.5" if F["sp"] else "6.4"
    R.h2(nsec, "Segmental and Block Walls")
    R.p("For the reinforced zone of segmental walls use select granular fill with φ = 34° and γ = 125 pcf. For the retained soil "
        "and foundation use the values above. Large-block gravity walls should retain the select granular backfill shown on the "
        "drawings, not the site soils. External stability of these walls should be checked with the same factors of safety as the "
        "cantilever walls, and the wall designer should check internal and compound stability.")
    R.h2(f"6.{int(nsec[-1]) + 1}", "Global Stability")
    R.p("We analyzed the tallest section of each wall for global stability with the computer program SLIDE (Spencer's method). The "
        "factor of safety exceeds 1.5 for static conditions" + (" and 1.1 for seismic conditions" if s.get("seis_kh") else "") +
        " with the walls and backfill as shown on the drawings.")
    R.h2(f"6.{int(nsec[-1]) + 2}", "Drainage")
    R.p("Provide 12 in. of drainage aggregate wrapped in nonwoven geotextile behind every wall, with a 4 in. perforated underdrain at "
        "the base outletting at 50 ft or less, as detailed on the drawings. Cap the backfill with 12 in. of low-permeability soil and "
        "slope the grade away from the top of the walls.")
    if F["infil"]:
        t = F["infil"][0]
        R.h2(f"6.{int(nsec[-1]) + 3}", "Paver Subgrades and Infiltration")
        R.p(f"The measured infiltration rate at {t['id']} was {t['rate']:.2f} in./hr. With a factor of safety of 2, the design rate is "
            f"{t['rate'] / 2:.3f} in./hr, too low to rely on infiltration alone, so the permeable paver subbase needs a perforated "
            "underdrain as shown on the drawings." + (" Use a 12 in. No. 2 stone subbase at the employee plaza (P-1)." if k == "RV" else ""))
        R.p("Do not compact the subgrade under permeable pavers; protect it from construction traffic. Under standard pavers, "
            "compact the subgrade to 95 percent of the standard Proctor maximum dry density and proof-roll it.")
    R.h1("7", "Construction Considerations")
    R.h2("7.1", "Excavations")
    R.p({"HV": "Temporary excavations should follow OSHA 29 CFR 1926 Subpart P. Where the back-cut for RW-1 between STA 12+40 and "
               "13+80 cannot be sloped within the work limits, temporary excavation support will be needed, as noted on the drawings.",
         "R23": "Temporary excavations should follow OSHA 29 CFR 1926 Subpart P. Excavations next to Route 23 traffic need support "
                "designed by the contractor's engineer where they cannot be sloped.",
         "LV": "Temporary excavations should follow OSHA 29 CFR 1926 Subpart P. The clay will stand on near-vertical cuts for a short "
               "time but should not be left open overnight.",
         "RV": "Temporary excavations should follow OSHA 29 CFR 1926 Subpart P. Shoring is needed for RW-22 along the maintenance "
               "building, as noted on the drawings."}[k])
    R.h2("7.2", "Groundwater Control")
    R.p({"HV": "Expect to pump from sumps in footing excavations below elevation 96. The soldier pile shafts at RW-3 will need casing "
               "or slurry below the water table.",
         "R23": "Sumps should control seepage in the footing excavations. The RW-13 shafts will need casing through the till below "
                "the water table.",
         "LV": "Sumps and pumps should handle the perched water. Do not let water pond on the clay subgrade.",
         "RV": "Dewatering with well points or sumps will be needed for the RW-22 footings. Treat and dispose of water from the "
               "fuel island area under the materials management plan."}[k])
    R.h2("7.3", "Backfill and Compaction")
    R.p("Place select granular backfill in lifts not over 8 in. loose and compact it to 95 percent of the modified Proctor maximum "
        "dry density (ASTM D1557). Use hand-operated compactors within 3 ft of the walls.")
    if k in ("HV", "RV", "R23"):
        R.h2("7.4", {"HV": "Corrosion and Regulated Fill", "RV": "Corrosion and Petroleum-Impacted Soil", "R23": "Corrosion"}[k])
        c = P["lab"]["corr"]
        R.p(f"The corrosion series gave pH {c['pH']:.1f}, resistivity {c['res']:,} ohm-cm, sulfate {c['so4']} ppm and chloride "
            f"{c['cl']} ppm. " + ({"HV": "These values indicate soil that is corrosive to buried steel.",
                                  "RV": "These values indicate soil that is moderately corrosive to buried steel.",
                                  "R23": "These values indicate mildly corrosive conditions for buried steel."}[k]))
        if k == "HV":
            R.p("The historic fill contains ash and cinders; handle excavated fill as regulated fill under the owner's soil management "
                "plan, as noted on the drawings.")
        if k == "RV":
            R.p("Petroleum odor and staining were noted in borings B-6 and B-7 near the fuel island, with PID readings of 60 to 90 ppm. "
                "Handle and dispose of that soil under the materials management plan.")
    R.h2("7.5" if k in ("HV", "RV", "R23") else "7.4", "Construction Observation")
    R.p("We recommend that the geotechnical engineer observe all foundation subgrades and the soldier pile drilling, and test the "
        "backfill compaction, so the recommendations can be confirmed or adjusted for the conditions found.")
    R.h1("8", "Limitations")
    R.p("This report was prepared for the walls shown on the drawings listed in Section 2. The borings show conditions at their "
        "locations only; conditions between them may differ. If the wall layout or grades change, we should review the changes. "
        "This is a fictional sample prepared for estimating practice and must not be used for design.")


# ---------------------------------------------------------------------------------------------------- tables
def tables(R, F):
    P = R.P
    k = P["key"]
    R.new_page()
    rows = []
    for b in P["borings"]:
        gw = f"{b['gw']:g}" + (" (perched)" if b.get("perched") else "") if b.get("gw") is not None else "dry"
        gel = f"{b['el'] - b['gw']:.1f}" if b.get("gw") is not None else "-"
        rock = ""
        if b.get("refusal"):
            rock = f"refusal at {b['refusal']:g}"
        if b.get("core"):
            rock = f"rock at {b['core'][0]:g}"
        loc = f"{b['wall']} STA {sta(b['sta'])[:-3]}, {abs(b['off']):g} ft {'LT' if b['off'] > 0 else 'RT'}" if "xy" not in b else \
            f"near {b['wall']} (see Figure 1)"
        rows.append([b["id"], loc, f"{b['el']:.1f}", f"{b['depth']:g}", gw, gel, rock or "-"])
    R.tabs.append(("Table 1", "Summary of Borings", len(R.pages)))
    R.table(["BORING", "LOCATION", "GROUND\nEL. (FT)", "DEPTH\n(FT)", "WATER\nDEPTH (FT)", "WATER\nEL. (FT)", "ROCK OR\nREFUSAL (FT)"], rows,
            [42, 168, 50, 42, 66, 50, 62], size=7.8, head_size=7, align=["c", "l", "c", "c", "c", "c", "c"], rh=15,
            title="TABLE 1  SUMMARY OF BORINGS",
            note="Elevations in feet, NAVD 88, interpolated from the site survey. Water depths measured during drilling.")
    s = P["soil"]
    R.tabs.append(("Table 2", "Design Parameters", len(R.pages)))
    rows = [("Groundwater (design)", f"{F['gw'][0]:g} to {F['gw'][1]:g} ft below existing grade" if F["gw"] else "-"),
            ("Retained soil / backfill", f"friction angle {s['phi1']}°, unit weight {s['g1']} pcf"),
            ("Active equivalent fluid pressure", f"{F['efp_a']} pcf (level, drained backfill)"),
            ("At-rest equivalent fluid pressure", f"{F['efp_0']} pcf"),
            ("Allowable passive equivalent fluid pressure", f"{F['efp_p']} pcf (factor of safety 1.5 included)")]
    if s["phi2"] > 0:
        rows.append(("Foundation soil", f"friction angle {s['phi2']}°, unit weight {s['g2']} pcf"))
    else:
        rows.append(("Foundation soil", f"undrained shear strength {s['c2']:,} psf (φ = 0), unit weight {s['g2']} pcf"))
    rows += [("Allowable bearing pressure", f"{s['qall']:,} psf (net)"), ("Base friction coefficient", f"{s['mu']:.2f}"),
             ("Minimum footing embedment", f"{s['D']:g} ft below finished grade in front of the wall"),
             ("Frost depth", f"{s['frost_in']} in."), ("Seismic", {"HV": "Site Class D; walls under 20 ft need no seismic increment",
                                                                  "R23": "Site Class C", "LV": "Site Class D",
                                                                  "RV": f"Site Class D; kh = {s.get('seis_kh', 0):.2f}"}[k]),
             ("Temporary excavations", {"HV": "OSHA Type C", "R23": "OSHA Type B (till), Type C (loose or wet fill)", "LV": "OSHA Type B",
                                        "RV": "OSHA Type C"}[k]),
             ("Global stability", "factor of safety at least 1.5 (static)")]
    R.y += 10
    R.need(260)
    R.sh.text(ML, R.y + 4, "TABLE 2  DESIGN PARAMETERS", size=9.5, f="sb")
    R.y += 14
    R.kv_table(rows, w0=200)
    # lab results
    R.new_page()
    R.tabs.append(("Table 3", "Laboratory Test Results", len(R.pages)))
    rows = []
    for r in P["lab"]["rows"]:
        rows.append([r["boring"], r["sample"], r["depth"], r["uscs"], f"{r['w']:.1f}", str(r.get("fines", "-")), str(r.get("LL", "-")),
                     str(r.get("PL", "-")), str(r["LL"] - r["PL"]) if r.get("LL") else "-", str(r.get("OC", "-")),
                     f"{r['qu']:,.0f}" if r.get("qu") else "-"])
    R.table(["BORING", "SAMPLE", "DEPTH\n(FT)", "USCS", "MOISTURE\n(%)", "FINES\n(%)", "LL", "PL", "PI", "ORGANIC\n(%)", "qu\n(PSF)"], rows,
            [44, 42, 50, 36, 52, 44, 32, 32, 32, 50, 56], size=7.8, head_size=7, align=["c"] * 11, rh=14.5,
            title="TABLE 3  LABORATORY TEST RESULTS",
            note="Fines: percent finer than the No. 200 sieve. LL, PL, PI: Atterberg limits. qu: unconfined compressive strength.")
    if k != "LV":
        c = P["lab"]["corr"]
        R.table(["SAMPLE", "pH", "RESISTIVITY\n(OHM-CM)", "SULFATE\n(PPM)", "CHLORIDE\n(PPM)"],
                [[f"{P['borings'][0]['id']} composite, 2 to 10 ft", f"{c['pH']:.1f}", f"{c['res']:,}", str(c["so4"]), str(c["cl"])]],
                [180, 50, 80, 70, 70], size=8, head_size=7, align=["l", "c", "c", "c", "c"], title="CORROSION SERIES")
    if F["infil"]:
        R.y += 10
        R.tabs.append(("Table 4", "Infiltration Test Results", len(R.pages)))
        rows = [[t["id"], t["near"], t["area"], f"{t['depth']:g}", t["method"], f"{t['rate']:.2f}", f"{t['rate'] / 2:.3f}"] for t in F["infil"]]
        R.table(["TEST", "NEAR", "PAVER AREA", "DEPTH\n(FT)", "METHOD", "MEASURED\n(IN./HR)", "DESIGN\n(IN./HR)"], rows,
                [36, 40, 100, 40, 170, 50, 44], size=7.5, head_size=7, align=["c", "c", "l", "c", "l", "c", "c"], rh=16,
                title="TABLE 4  INFILTRATION TEST RESULTS", note="Design rate: measured rate divided by a factor of safety of 2.")


# ---------------------------------------------------------------------------------------------------- figures
def fig_page(R, label, title):
    sh = R.new_page("figure")
    R.figs.append((label, title, len(R.pages)))
    sh.rect(ML - 6, 62, PW - MR + 6, PH - 58, w=0.6)
    sh.rect(ML - 6, PH - 104, PW - MR + 6, PH - 58, w=0.6)
    sh.text(ML + 4, PH - 86, label.upper(), size=11, f="sb")
    sh.text(ML + 4, PH - 70, title.upper(), size=9, f="sb")
    sh.text(PW - MR - 4, PH - 86, R.P["proj"][0].title(), size=8, align="r")
    sh.text(PW - MR - 4, PH - 72, f"{R.P['geo_no']}  |  {DATE_TXT}", size=8, align="r", color=GREY)
    return sh


def fig_borings(R, F):
    P = R.P
    sh = fig_page(R, "Figure 1", "Boring Location Plan")
    sw, shh = P["site"]
    box = (ML + 6, 80, PW - MR - 6, PH - 130)
    for sc in (100, 150, 200, 250, 300, 400):
        ppf = 72 / sc
        if sw * ppf <= box[2] - box[0] and shh * ppf <= box[3] - box[1] - 60:
            break
    from pd_pp import clip_seg
    ox = box[0] + ((box[2] - box[0]) - sw * ppf) / 2
    oy = box[1] + max(20, ((PH - 200) - box[1] - shh * ppf) / 2)
    M = lambda p: (ox + p[0] * ppf, oy + (shh - p[1]) * ppf)
    win = (ox - 4, oy - 4, ox + sw * ppf + 4, oy + shh * ppf + 4)

    def clipped(pts, closed=False):
        segs = list(zip(pts, pts[1:] + (pts[:1] if closed else [])))
        return [c for c in (clip_seg(M(a), M(b), win) for a, b in segs) if c]
    for f in P["features"]:
        st = f.get("style")
        if f["k"] in ("poly", "pond"):
            if st == "bldg":
                sh.poly([M(p) for p in f["pts"]], w=0.6, fill=(0.9, 0.9, 0.9), close=True)
                continue
            for a, b in clipped(f["pts"], True):
                sh.line(a, b, w=0.5, color=GREY, dashes="[8 3 2 3] 0" if st == "prop" else ("[5 2] 0" if f["k"] == "pond" else None))
        elif f["k"] == "road":
            for a, b in clipped(f["pts"]):
                sh.line(a, b, w=max(0.6, min(f["w"] * ppf, 8)), color=(0.85, 0.85, 0.85))
        elif f["k"] == "rail":
            for a, b in clipped(f["pts"]):
                sh.line(a, b, w=0.8, dashes="[6 2] 0")
    for w in P["walls"]:
        sh.poly([M(p) for p in w["al"].pts], w=1.3)
        s0 = w["b"] + 0.3 * (w["e"] - w["b"])
        side = 1 if w["face"] == "left" else -1
        c = M(w["al"].off(s0, side * 9 / ppf))
        sh.text(c[0], c[1] + 3, w["id"], size=7, f="sb", align="c")
    from pd_sheets import boring_xy, boring_symbol
    for b in P["borings"]:
        c = M(boring_xy(P, b))
        boring_symbol(sh, c, b["id"], r=3.6, size=6.5, dx=5, dy=-4)
    for t in F["infil"]:
        c = M(t["at"])
        sh.rect(c[0] - 3, c[1] - 3, c[0] + 3, c[1] + 3, w=0.6, fill=(1, 1, 1))
        sh.text(c[0] + 5, c[1] + 8, t["id"], size=6.5, f="sb")
    # legend and scale
    ly = PH - 160
    sh.circle((ML + 14, ly), 3.6, w=0.6)
    sh.text(ML + 24, ly + 3, "TEST BORING (THIS INVESTIGATION)", size=7)
    sh.line((ML + 180, ly), (ML + 210, ly), w=1.3)
    sh.text(ML + 216, ly + 3, "PROPOSED RETAINING WALL", size=7)
    if F["infil"]:
        sh.rect(ML + 340, ly - 3, ML + 346, ly + 3, w=0.6)
        sh.text(ML + 352, ly + 3, "INFILTRATION TEST", size=7)
    sh.scale_bar(PW - MR - 250, ly + 18, ppf, sc, n=3, label=None)
    sh.text(PW - MR - 250, ly + 12, f'1" = {sc}\' (APPROX.)', size=7)
    sh.north(PW - MR - 30, 110, r=14)


def fig_profile(R, F):
    """Generalized subsurface profile along the wall with the most borings."""
    P = R.P
    by = {}
    for b in P["borings"]:
        if "xy" in b:
            continue
        by.setdefault(b["wall"], []).append(b)
    wid = max(by, key=lambda k_: (len(by[k_]), -int(k_.split("-")[1])))
    w = next(x for x in P["walls"] if x["id"] == wid)
    bs = sorted(by[wid], key=lambda b: b["sta"])
    sh = fig_page(R, "Figure 2", f"Generalized Subsurface Profile Along {wid}")
    x0, x1 = ML + 50, PW - MR - 30
    top_el = max(max(b["el"] for b in bs), max(t for _, t, _ in w["pts"])) + 4
    bot_el = min(b["el"] - b["depth"] for b in bs) - 3
    y0, y1 = 120, PH - 190
    vs = (y1 - y0) / (top_el - bot_el)
    s0, s1 = w["b"], w["e"]
    hs = (x1 - x0) / (s1 - s0)
    X = lambda st: x0 + (st - s0) * hs
    Y = lambda el: y0 + (top_el - el) * vs
    sh.rect(x0, y0, x1, y1, w=0.5)
    el = math.ceil(bot_el / 5) * 5
    while el <= top_el:
        sh.line((x0, Y(el)), (x1, Y(el)), w=0.25, color=LGREY)
        sh.text(x0 - 4, Y(el) + 3, f"{el:.0f}", size=7, align="r")
        el += 5
    sh.text(x0 - 34, (y0 + y1) / 2, "ELEVATION (FT)", size=7.5, rotate=90, align="c")
    st = math.ceil(s0 / 100) * 100
    while st <= s1:
        sh.line((X(st), y1), (X(st), y1 + 4), w=0.5)
        sh.text(X(st), y1 + 14, sta(st)[:-3], size=7, align="c")
        st += 100
    sh.text((x0 + x1) / 2, y1 + 28, f"STATION ALONG {wid} (FT)", size=7.5, align="c")
    # proposed wall top and bottom along the profile
    pts = w["pts"]
    sh.poly([(X(a), Y(t)) for a, t, _ in pts], w=1.0, dashes="[6 2] 0")
    sh.poly([(X(a), Y(b_)) for a, _, b_ in pts], w=0.7)
    sh.text(X(pts[0][0]) + 4, Y(pts[0][1]) - 5, "PROPOSED TOP OF WALL (DASHED)", size=6.5)
    sh.text(X(pts[0][0]) + 4, Y(pts[0][2]) + 10, "PROPOSED GRADE AT THE FACE", size=6.5)
    # boring columns
    U = UNITS[P["key"]]
    colw = 18
    for b in bs:
        cx = X(b["sta"])
        top = b["el"]
        prev = 0
        for bt, u in b["strata"]:
            ya, yb = Y(top - prev), Y(top - bt)
            rect = [(cx - colw / 2, ya), (cx + colw / 2, ya), (cx + colw / 2, yb), (cx - colw / 2, yb)]
            soil_pattern(sh, rect, u)
            sh.poly(rect, w=0.5, close=True)
            prev = bt
        sh.text(cx, Y(top) - 14, b["id"], size=7.5, f="sb", align="c")
        sh.text(cx, Y(top) - 5, f"EL. {top:.1f}", size=6, align="c")
        for sm in b["samples"]:
            sh.text(cx + colw / 2 + 2, Y(top - sm["d0"]) + 5, sm["Ntxt"], size=5.5)
        if b.get("gw") is not None:
            yy = Y(top - b["gw"])
            sh.poly([(cx - colw / 2 - 9, yy - 4), (cx - colw / 2 - 1, yy - 4), (cx - colw / 2 - 5, yy + 1)], w=0.4, fill=(0.2, 0.4, 0.8), close=True)
        endtxt = "REFUSAL" if b.get("refusal") else ("E.O.B." if not b.get("core") else "E.O.C.")
        sh.text(cx, Y(top - b["depth"]) + 9, f"{endtxt} {b['depth']:g}'", size=5.5, align="c")
    # interpreted strata boundaries between borings
    for a, b in zip(bs, bs[1:]):
        for bt_a, u_a in a["strata"][:-1]:
            m = next((bt_b for bt_b, u_b in b["strata"][:-1] if u_b == u_a), None)
            if m is not None:
                sh.line((X(a["sta"]) + colw / 2, Y(a["el"] - bt_a)), (X(b["sta"]) - colw / 2, Y(b["el"] - m)), w=0.4, dashes="[3 2] 0")
    # legend
    ly = y1 + 44
    used = []
    for b in bs:
        for _, u in b["strata"]:
            if u not in used:
                used.append(u)
    lx = ML
    for u in used:
        r_ = [(lx, ly), (lx + 16, ly), (lx + 16, ly + 10), (lx, ly + 10)]
        soil_pattern(sh, r_, u)
        sh.poly(r_, w=0.4, close=True)
        name = U[u][1].split(":")[0] if ":" in U[u][1] else U[u][1]
        name = {"OL": "ORGANIC SILT", "SM": "SILTY SAND", "CL": "LEAN CLAY", "AL": "ALLUVIUM (SILTY SAND)", "TILL": "GLACIAL TILL",
                "ROCK": "GNEISS (ROCK)"}.get(u, name.split(",")[0])
        sh.text(lx + 20, ly + 8, name[:34], size=6.5)
        lx += 150
        if lx > PW - MR - 140:
            lx = ML
            ly += 14
    sh.text(ML, ly + 26, "N-VALUES (BLOWS PER FT) SHOWN RIGHT OF EACH BORING. TRIANGLE: WATER LEVEL DURING DRILLING. STRATA BETWEEN BORINGS "
                         "ARE INTERPRETED.", size=6.5, color=GREY)


def soil_pattern(sh, rect, u):
    kind = PATTERN.get(u, "sm")
    if kind in ("sm",):
        sh.stipple(rect, step=5, r=0.45, seed=hash(u) % 100, tri=False)
    elif kind == "till":
        sh.stipple(rect, step=5, r=0.45, seed=7, tri=True)
    elif kind == "fill":
        sh.hatch(rect, spacing=4, ang=45, w=0.3, color=GREY)
        sh.hatch(rect, spacing=4, ang=135, w=0.3, color=GREY)
    elif kind == "org":
        sh.hatch(rect, spacing=3, ang=0, w=0.3, color=BLACK)
    elif kind == "cl":
        sh.hatch(rect, spacing=3.5, ang=0, w=0.3, color=GREY)
    elif kind == "ts":
        sh.poly(rect, w=0, fill=(0.35, 0.35, 0.35), close=True)
    elif kind == "rock":
        sh.hatch(rect, spacing=5, ang=60, w=0.4, color=BLACK)
        sh.hatch(rect, spacing=10, ang=0, w=0.4, color=BLACK)


def fig_pressures(R, F):
    P = R.P
    s = P["soil"]
    sh = fig_page(R, "Figure 3", "Lateral Earth Pressure Diagrams")
    H = 10.0
    k = 22
    panels = [("CANTILEVER WALL (ACTIVE)", F["efp_a"]), ("RESTRAINED WALL (AT REST)", F["efp_0"])]
    for i, (ttl, efp) in enumerate(panels):
        x0 = ML + 42 + i * 240
        y0 = 150
        sh.text(x0, y0 - 20, ttl, size=8.5, f="sb")
        sh.rect(x0, y0, x0 + 14, y0 + H * k, w=0, fill=(0.85, 0.85, 0.85))
        sh.rect(x0, y0, x0 + 14, y0 + H * k, w=0.8)
        sh.rect(x0 - 30, y0 + H * k, x0 + 70, y0 + H * k + 16, w=0.8, fill=(0.85, 0.85, 0.85))
        # triangle + surcharge rectangle
        base = efp * H
        sc_ = 110 / (base + 0.3 * 250)
        q = 250 * (F["ka"] if i == 0 else F["k0"])
        sh.poly([(x0 + 14, y0), (x0 + 14 + q * sc_, y0), (x0 + 14 + q * sc_, y0 + H * k), (x0 + 14, y0 + H * k)], w=0.6, fill=(0.93, 0.93, 0.98),
                close=True)
        sh.poly([(x0 + 14 + q * sc_, y0), (x0 + 14 + (q + base) * sc_, y0 + H * k), (x0 + 14 + q * sc_, y0 + H * k)], w=0.8,
                fill=(0.80, 0.86, 0.95), close=True)
        sh.text(x0 + 20 + q * sc_ / 2, y0 - 4, f"{q:.0f} PSF", size=7, align="c")
        sh.text(x0 + 18 + (q + base) * sc_, y0 + H * k - 4, f"{efp} H PSF", size=7)
        sh.dim_v(x0 - 14, y0, y0 + H * k, "H", size=7)
        sh.text(x0 - 30, y0 + H * k + 34, f"EQUIVALENT FLUID PRESSURE {efp} PCF", size=7)
        sh.text(x0 - 30, y0 + H * k + 46, f"PLUS SURCHARGE q x {'Ka' if i == 0 else 'K0'} = {q:.0f} PSF FOR q = 250 PSF", size=7)
    y = 150 + H * k + 84
    bottom = PH - 150                       # keep clear of the figure title block
    if F["sp"]:
        sh.text(ML + 20, y, "CANTILEVER SOLDIER PILE", size=8.5, f="sb")
        Hs, Ds = 8.0, 6.0
        kk = min(17.6, (bottom - 40 - (y + 18)) / (Hs + Ds))
        px, top = ML + 130, y + 18
        exc, bot = top + Hs * kk, top + (Hs + Ds) * kk
        sh.line((px, top), (px, bot), w=1.3)
        sh.line((px - 110, exc), (px, exc), w=0.6)
        sh.poly([(px, top), (px + 70, exc), (px, exc)], w=0.7, fill=(0.80, 0.86, 0.95), close=True)
        sh.poly([(px, exc), (px - 90, bot), (px, bot)], w=0.7, fill=(0.95, 0.88, 0.82), close=True)
        sh.text(px + 74, exc + 3, "ACTIVE", size=7)
        sh.text(px - 94, bot - 4, "PASSIVE", size=7, align="r")
        sh.text(ML + 20, bot + 16, f"Above the excavation: active {F['efp_a']} pcf x pile spacing.", size=7)
        sh.text(ML + 20, bot + 27, "Below: active on the shaft diameter; allowable passive", size=7)
        sh.text(ML + 20, bot + 38, f"{F['efp_p']} pcf x 3 shaft diameters (not over the spacing).", size=7)
    if s.get("seis_kh"):
        x0 = ML + 290
        sh.text(x0, y, "SEISMIC INCREMENT (ADD TO ACTIVE)", size=8.5, f="sb")
        hh = min(H * k * 0.8, bottom - 40 - (y + 18))
        yy = y + 18
        sh.rect(x0, yy, x0 + 14, yy + hh, w=0.8, fill=(0.85, 0.85, 0.85))
        sh.poly([(x0 + 14, yy), (x0 + 14 + 70, yy), (x0 + 14, yy + hh)], w=0.7, fill=(0.95, 0.9, 0.8), close=True)
        sh.text(x0, yy + hh + 16, f"Resultant 3/8 kh γ H² at 0.6H above the base,", size=7)
        sh.text(x0, yy + hh + 27, f"kh = {s['seis_kh']:.2f} (inverted triangle shown).", size=7)
    sh.text(ML, PH - 116, "PRESSURES ASSUME LEVEL, DRAINED BACKFILL. ADD HYDROSTATIC PRESSURE WHERE DRAINAGE IS NOT PROVIDED.", size=6.5,
            color=GREY)


def fig_grain(R, F):
    P = R.P
    sh = fig_page(R, "Figure 4", "Grain Size Distribution" + (" and Plasticity" if P["key"] == "LV" else ""))
    x0, x1, y0, y1 = ML + 40, PW - MR - 16, 110, 380
    lo, hi = math.log10(0.001), math.log10(100)
    X = lambda d: x0 + (math.log10(d) - lo) / (hi - lo) * (x1 - x0)
    Y = lambda p: y1 - p / 100 * (y1 - y0)
    sh.rect(x0, y0, x1, y1, w=0.6)
    for d in (100, 10, 1, 0.1, 0.01, 0.001):
        sh.line((X(d), y0), (X(d), y1), w=0.3, color=LGREY)
        sh.text(X(d), y1 + 12, f"{d:g}", size=7, align="c")
    for pct in range(0, 101, 10):
        sh.line((x0, Y(pct)), (x1, Y(pct)), w=0.2, color=LGREY)
        sh.text(x0 - 4, Y(pct) + 3, str(pct), size=7, align="r")
    sh.text((x0 + x1) / 2, y1 + 26, "GRAIN SIZE (MM)", size=7.5, align="c")
    sh.text(x0 - 26, (y0 + y1) / 2, "PERCENT FINER BY WEIGHT", size=7.5, rotate=90, align="c")
    for d, lab in ((75, '3"'), (19, '3/4"'), (4.75, "#4"), (2.0, "#10"), (0.425, "#40"), (0.075, "#200")):
        sh.line((X(d), y0), (X(d), y0 - 4), w=0.5)
        sh.text(X(d), y0 - 7, lab, size=6.5, align="c")
    styles = [None, "[5 2] 0", "[2 2] 0", "[8 2 2 2] 0"]
    for i, g in enumerate(P["lab"]["grad"][:4]):
        p4 = 100 - g["gravel"]
        f = g["fines"]
        pts = [(75, 100), (19, 100 - g["gravel"] * 0.45), (4.75, p4), (2.0, p4 - (p4 - f) * 0.18), (0.425, p4 - (p4 - f) * 0.55),
               (0.075, f), (0.02, f * 0.55), (0.005, f * 0.25), (0.002, f * 0.15)]
        if g["unit"] in ("CL", "OL"):
            pts = [(19, 100), (4.75, 100 - g["gravel"]), (0.425, 100 - g["gravel"] - 3), (0.075, f), (0.02, f * 0.8), (0.005, f * 0.55),
                   (0.002, f * 0.4)]
        sh.poly([(X(d), Y(p)) for d, p in pts], w=1.0, dashes=styles[i % 4])
        ly = y1 + 48 + i * 13
        sh.line((ML, ly - 3), (ML + 30, ly - 3), w=1.0, dashes=styles[i % 4])
        sh.text(ML + 36, ly, f"{g['label']}  {UNITS[P['key']][g['unit']][0]}  gravel {g['gravel']}%  fines {g['fines']}%", size=7)
    if P["key"] == "LV":
        px0, px1, py0, py1 = ML + 60, ML + 330, 510, PH - 150
        LLm, PIm = 100, 60
        XX = lambda ll: px0 + ll / LLm * (px1 - px0)
        YY = lambda pi: py1 - pi / PIm * (py1 - py0)
        sh.rect(px0, py0, px1, py1, w=0.6)
        for ll in range(0, 101, 20):
            sh.text(XX(ll), py1 + 11, str(ll), size=7, align="c")
        for pi in range(0, 61, 10):
            sh.text(px0 - 4, YY(pi) + 3, str(pi), size=7, align="r")
        sh.line((XX(20), YY(0.73 * 0)), (XX(100), YY(0.73 * 80)), w=0.8)
        sh.text(XX(80), YY(0.73 * 60) + 12, "A-LINE", size=6.5)
        sh.line((XX(16), YY(0)), (XX(16 + 60 / 0.9), YY(60)), w=0.5, dashes="[4 2] 0")
        sh.line((XX(50), py0), (XX(50), py1), w=0.4, dashes="[2 2] 0")
        sh.text(XX(30), YY(20), "CL", size=8, f="sb")
        sh.text(XX(70), YY(45), "CH", size=8, f="sb")
        for r in P["lab"]["rows"]:
            if r.get("LL"):
                c = (XX(r["LL"]), YY(r["LL"] - r["PL"]))
                sh.circle(c, 2.4, w=0.6, fill=(0.2, 0.3, 0.6))
        sh.text((px0 + px1) / 2, py1 + 24, "LIQUID LIMIT", size=7.5, align="c")
        sh.text(px0 - 24, (py0 + py1) / 2, "PLASTICITY INDEX", size=7.5, rotate=90, align="c")
        sh.text(px1 + 14, py0 + 10, "PLASTICITY CHART", size=8.5, f="sb")
        sh.text(px1 + 14, py0 + 24, "LEAN CLAY SAMPLES (ASTM D4318)", size=7)


# ---------------------------------------------------------------------------------------------------- boring logs
def boring_log(R, F, b):
    P = R.P
    sh = R.new_page("log")
    k = P["key"]
    d0, d1 = DRILL[k]
    rig, meth = RIG[k]
    sh.text(ML, MT - 8, f"LOG OF BORING {b['id']}", size=13, f="sb")
    sh.text(PW - MR, MT - 8, "SHEET 1 OF 1", size=8, align="r")
    loc = f"{b['wall']} STA {sta(b['sta'])}, {abs(b['off']):g} FT {'LEFT' if b['off'] > 0 else 'RIGHT'}" if "xy" not in b else \
        f"{b['wall']} AREA, SEE FIGURE 1"
    gwt = (f"{b['gw']:g} ft during drilling" + (" (perched)" if b.get("perched") else "") + f"; {b['gw'] + 0.5:g} ft at completion") \
        if b.get("gw") is not None else "Not encountered; dry at completion"
    hdr = [("PROJECT", P["proj"][0].title()), ("LOCATION", loc), ("GROUND EL.", f"{b['el']:.1f} ft (approx.)"),
           ("DATES", f"{d0} to {d1}"), ("DRILLER / RIG", f"{DRILLER[k]} / {rig}"), ("METHOD", meth),
           ("HAMMER", "140 lb automatic, 30 in. drop"), ("WATER", gwt), ("LOGGED BY", SIGN[k][0].split(",")[0] + " (fictional)")]
    y = MT + 6
    for i, (k_, v) in enumerate(hdr):
        col = i % 2
        xx = ML + col * 250
        sh.text(xx, y, k_, size=6.5, color=GREY)
        sh.text(xx + 66, y, v[:60], size=7.2)
        if col == 1:
            y += 11
    y += 16
    # columns
    cols = [("ELEV.\n(FT)", 34), ("DEPTH\n(FT)", 30), ("SAMPLE", 34), ("BLOWS\n/6 IN.", 54), ("N", 26), ("REC.\n(IN.)", 26),
            ("w\n(%)", 26), ("LOG", 22), ("MATERIAL DESCRIPTION", 160), ("REMARKS / TESTS", 68)]
    xs = [ML]
    for _, wdt in cols:
        xs.append(xs[-1] + wdt)
    ytop = y
    sh.rect(ML, ytop, xs[-1], ytop + 22, w=0.6, fill=FILLG)
    for (t, wdt), x in zip(cols, xs):
        for j, part in enumerate(t.split("\n")):
            sh.text(x + wdt / 2, ytop + 9 + j * 8, part, size=6.2, f="sb", align="c")
    yb0 = ytop + 22
    ybmax = PH - MB - 70
    D = b["depth"]
    vs = min(18.0, (ybmax - yb0) / (D + 1))
    Yd = lambda d: yb0 + 4 + d * vs
    ybot = Yd(D) + 22
    sh.rect(ML, ytop, xs[-1], ybot, w=0.6)
    for x in xs[1:-1]:
        sh.line((x, ytop), (x, ybot), w=0.4)
    # depth ticks and elevations
    dd = 0
    while dd <= D:
        sh.line((xs[1], Yd(dd)), (xs[1] + 4, Yd(dd)), w=0.5)
        sh.text(xs[1] + 26, Yd(dd) + 2.5, f"{dd:g}", size=6.5, align="r")
        sh.text(xs[1] - 3, Yd(dd) + 2.5, f"{b['el'] - dd:.1f}", size=6.2, align="r")
        dd += 5
    # strata column and descriptions
    U = UNITS[k]
    prev = 0
    desc_y_used = yb0
    for bt, u in b["strata"]:
        rect = [(xs[7], Yd(prev)), (xs[8], Yd(prev)), (xs[8], Yd(bt)), (xs[7], Yd(bt))]
        soil_pattern(sh, rect, u)
        sh.poly(rect, w=0.4, close=True)
        if prev > 0:
            yl = max(Yd(prev), desc_y_used - 4)
            sh.line((xs[8], yl), (xs[9], yl), w=0.4)
            sh.text(xs[9] - 2, yl - 2, f"{prev:g}'", size=5.5, color=GREY, align="r")
            desc_y_used = yl + 2
        smp = [sm for sm in b["samples"] if prev <= sm["d0"] < bt]
        dens = sorted({sm["dens"] for sm in smp}, key=lambda x: ["very loose", "loose", "medium dense", "dense", "very dense", "very soft",
                                                                    "soft", "medium stiff", "stiff", "very stiff", "hard"].index(x))
        uscs, desc, kind, _, _ = U[u]
        d_ = desc
        if dens and u != "ROCK" and u != "TS":
            d_ = ("" if not dens else (dens[0] if len(dens) == 1 else f"{dens[0]} to {dens[-1]}").capitalize() + ", ") + desc[0].lower() + desc[1:]
            if kind == "g" and any(sm["wet"] for sm in smp):
                d_ += ", moist to wet"
            elif kind == "g":
                d_ += ", moist"
        d_ += f" ({uscs})" if uscs != "ROCK" else ""
        ty = max(Yd(prev) + 9, desc_y_used + 2)
        lines = sh.wrap(d_, cols[8][1] - 6, 6.6, "s")
        for j, ln in enumerate(lines):
            if ty + j * 8 < Yd(bt) - 2 or j < 2:
                sh.text(xs[8] + 3, ty + j * 8, ln, size=6.6)
        desc_y_used = ty + len(lines) * 8
        prev = bt
    # samples
    for sm in b["samples"]:
        ya, yb_ = Yd(sm["d0"]), Yd(sm["d1"])
        sh.rect(xs[2] + 10, ya, xs[2] + 22, yb_, w=0.5, fill=(0.8, 0.8, 0.8))
        sh.text(xs[2] + 3, ya + 7, sm["no"].replace("S-", ""), size=6.2)
        yc = ya + 7
        sh.text(xs[3] + cols[3][1] / 2, yc, sm["blows"], size=6.2, align="c")
        sh.text(xs[4] + cols[4][1] / 2, yc, sm["Ntxt"], size=6.4, f="sb", align="c")
        sh.text(xs[5] + cols[5][1] / 2, yc, str(sm["rec"]), size=6.2, align="c")
        sh.text(xs[6] + cols[6][1] / 2, yc, f"{sm['w']:.0f}", size=6.2, align="c")
    # lab marks
    for r in P["lab"]["rows"]:
        if r["boring"] == b["id"]:
            sm = next((x for x in b["samples"] if x["no"] == r["sample"]), None)
            if sm:
                t = "F=" + str(r.get("fines")) + "%" + (f" LL={r['LL']} PI={r['LL'] - r['PL']}" if r.get("LL") else "")
                sh.text(xs[9] + 2, Yd(sm["d0"]) + 7, t[:22], size=5.6)
    # core runs
    if b.get("core"):
        c0, c1, runs = b["core"]
        for a, e, rec, rqd in runs:
            sh.rect(xs[2] + 10, Yd(a), xs[2] + 22, Yd(e), w=0.5, fill=(0.6, 0.6, 0.6))
            sh.text(xs[3] + 2, (Yd(a) + Yd(e)) / 2, f"NQ RUN {a:g}-{e:g}'", size=6)
            sh.text(xs[9] + 2, (Yd(a) + Yd(e)) / 2, f"REC {rec}% RQD {rqd}%", size=5.8)
    # water and end of boring
    if b.get("gw") is not None:
        yy = Yd(b["gw"])
        sh.poly([(xs[1] + 6, yy - 5), (xs[1] + 16, yy - 5), (xs[1] + 11, yy + 1)], w=0.4, fill=(0.2, 0.4, 0.8), close=True)
        sh.text(xs[9] + 2, yy - 2, "Groundwater encountered", size=5.6)
        sh.text(xs[9] + 2, yy + 5, f"at {b['gw']:g} ft" + (" (perched)" if b.get("perched") else ""), size=5.6)
    if b.get("petroleum"):
        sh.text(xs[9] + 2, Yd(3.0), "Petroleum odor;", size=5.6)
        sh.text(xs[9] + 2, Yd(3.0) + 7, "PID 60-90 ppm", size=5.6)
    end = f"Auger refusal at {b['refusal']:g} ft." if b.get("refusal") else (f"Boring terminated in rock at {D:g} ft." if b.get("core") else
                                                                             f"Boring terminated at {D:g} ft.")
    sh.line((xs[8], Yd(D)), (xs[9], Yd(D)), w=0.8)
    sh.text(xs[8] + 3, Yd(D) + 9, end, size=6.6, f="sb")
    sh.text(xs[8] + 3, Yd(D) + 17, "Backfilled with cement-bentonite grout.", size=6.4)
    # legend
    ly = PH - MB - 52
    sh.text(ML, ly, "SAMPLE: split spoon (ASTM D1586), 2 in. O.D.; NQ: rock core. N: blows per foot for the 2nd and 3rd 6 in. increments; "
                    "50/4\" = 50 blows for 4 in.", size=6.2, color=GREY)
    sh.text(ML, ly + 9, "w: natural moisture content. F: percent fines (passing No. 200). LL, PI: liquid limit and plasticity index. "
                        "Strata boundaries are approximate; transitions may be gradual.", size=6.2, color=GREY)
    sh.text(ML, ly + 18, "Triangle: water level during drilling. Elevations in feet (NAVD 88), interpolated from the site survey.",
            size=6.2, color=GREY)


def appendix_cover(R, letter_, title, lines):
    sh = R.new_page()
    sh.text(PW / 2, 330, f"APPENDIX {letter_}", size=16, f="sb", align="c")
    sh.text(PW / 2, 356, title, size=12, align="c")
    for i, t in enumerate(lines):
        sh.text(PW / 2, 390 + i * 14, t, size=9, align="c", color=GREY)


def infil_sheet(R, F):
    P = R.P
    for t in F["infil"]:
        sh = R.new_page()
        sh.text(ML, MT, f"INFILTRATION TEST {t['id']}", size=13, f="sb")
        rows = [("Location", f"Paver area {t['area']}, near boring {t['near']} (Figure 1)"), ("Test depth", f"{t['depth']:g} ft below existing grade"),
                ("Method", t["method"]), ("Soil at test depth", {"HV": "brown silty fine sand with organics (fill over native)",
                                                                  "LV": "brown lean clay, stiff", "RV": "gray silty fine sand (alluvium)"}[P["key"]]),
                ("Presoak", "4 hours"), ("Measured rate (final, stabilized)", f"{t['rate']:.2f} in./hr"),
                ("Design rate (factor of safety 2)", f"{t['rate'] / 2:.3f} in./hr")]
        R.y = MT + 20
        R.kv_table(rows, w0=200)
        # readings table
        rnd_rates = [t["rate"] * f for f in (2.4, 1.8, 1.4, 1.2, 1.05, 1.0, 1.0, 0.98)]
        rows = [[str(i + 1), f"{(i + 1) * 30}", f"{r:.2f}"] for i, r in enumerate(rnd_rates)]
        R.table(["READING", "ELAPSED (MIN)", "INCREMENTAL RATE (IN./HR)"], rows, [80, 120, 180], size=8, head_size=7, align=["c", "c", "c"],
                title="READINGS (INNER RING)")
        # plot
        sh = R.sh
        x0, y0, x1, y1 = ML + 40, R.y + 20, ML + 380, R.y + 220
        sh.rect(x0, y0, x1, y1, w=0.6)
        mx = max(rnd_rates) * 1.1
        pts = [(x0 + (i + 1) / 8.5 * (x1 - x0), y1 - r / mx * (y1 - y0)) for i, r in enumerate(rnd_rates)]
        sh.poly(pts, w=1.0)
        for p in pts:
            sh.circle(p, 2, w=0.5, fill=BLACK)
        sh.text((x0 + x1) / 2, y1 + 14, "ELAPSED TIME (30 MIN READINGS)", size=7, align="c")
        sh.text(x0 - 10, (y0 + y1) / 2, "RATE (IN./HR)", size=7, rotate=90, align="c")
        R.y = y1 + 30


# ====================================================================================================== build
def build_report(P, outdir):
    path = os.path.join(outdir, P["report"])
    first = _build(P, None)
    first.doc.close()
    final = _build(P, first)
    assert len(final.pages) == len(first.pages)
    final.finish(path)
    return path


def _build(P, prev):
    F = facts(P)
    R = Report(P, prev)
    R.appx = ["A  Boring Logs", "B  Laboratory Test Data (Table 3 and Figure 4)"] + (["C  Infiltration Test Results"] if F["infil"] else [])
    cover(R)
    letter(R, F)
    toc_page(R)
    body(R, F)
    tables(R, F)
    fig_borings(R, F)
    fig_profile(R, F)
    fig_pressures(R, F)
    fig_grain(R, F)
    appendix_cover(R, "A", "BORING LOGS", [f"Borings B-1 to B-{F['nb']}", f"Drilled {DRILL[P['key']][0]} to {DRILL[P['key']][1]}"])
    for b in P["borings"]:
        boring_log(R, F, b)
    appendix_cover(R, "B", "LABORATORY TEST DATA", ["See Table 3 (index tests and corrosion series) and Figure 4 (grain size)."])
    if F["infil"]:
        appendix_cover(R, "C", "INFILTRATION TEST RESULTS", [f"{len(F['infil'])} test(s)"])
        infil_sheet(R, F)
    return R
