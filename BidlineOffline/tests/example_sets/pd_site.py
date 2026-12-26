"""The four example projects: walls (the same stations, heights and types as the example estimates), site layout in feet,
borings, soil units and paver areas. Everything is fictional and invented for takeoff practice.

Site coordinates: feet, x east, y north. Wall alignments are polylines whose length equals the stationed length.
"""
import math
from pd_draw import area, perim


def profile(stations, hts, bw0, bw_rise=0.0, shift=0.0):
    s0, s1 = stations[0], stations[-1]
    out = []
    for s, h in zip(stations, hts):
        bw = round(bw0 + bw_rise * (s - s0) / (s1 - s0), 1) + shift
        out.append((s, round(bw + h, 1), round(bw, 1)))
    return out


def shifted(pts, d):
    return [(s, round(tw + d, 1), round(bw + d, 1)) for s, tw, bw in pts]


def path(start, legs):
    """Polyline from a start point and (length, direction in degrees CCW from east) legs."""
    pts = [start]
    x, y = start
    for L, ang in legs:
        x += L * math.cos(math.radians(ang))
        y += L * math.sin(math.radians(ang))
        pts.append((round(x, 3), round(y, 3)))
    return pts


class Align:
    def __init__(self, pts, sta0):
        self.pts, self.sta0 = pts, sta0
        self.cum = [0.0]
        for a, b in zip(pts, pts[1:]):
            self.cum.append(self.cum[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
        self.L = self.cum[-1]

    def at(self, s):
        """Point and unit direction at station s."""
        d = min(max(s - self.sta0, 0), self.L)
        for i in range(len(self.pts) - 1):
            if d <= self.cum[i + 1] + 1e-9 or i == len(self.pts) - 2:
                a, b = self.pts[i], self.pts[i + 1]
                seg = self.cum[i + 1] - self.cum[i]
                t = (d - self.cum[i]) / seg if seg else 0
                ux, uy = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
                return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])), (ux, uy)

    def off(self, s, d):
        """Point offset d feet to the left of the direction of stationing (negative = right)."""
        (x, y), (ux, uy) = self.at(s)
        return (x - uy * d, y + ux * d)


def interp(pts, s, k):
    for a, b in zip(pts, pts[1:]):
        if a[0] <= s <= b[0]:
            t = (s - a[0]) / (b[0] - a[0])
            return a[k] + t * (b[k] - a[k])
    return pts[0][k] if s < pts[0][0] else pts[-1][k]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# =====================================================================================================================
# 1. HARBORVIEW DISTRIBUTION CENTER - KEARNY, NJ (private; union CBA)
# =====================================================================================================================
HV_WALLS = [
    dict(id="RW-1", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=1000, e=1520, cf="CUT", rem="ARCH. FORM LINER ON EXPOSED FACE",
         pts=[(1000, 103.0, 100.0), (1060, 108.0, 100.0), (1120, 112.5, 100.5), (1180, 115.0, 100.5), (1240, 116.5, 101.0),
              (1300, 116.5, 101.0), (1360, 115.0, 101.0), (1420, 112.0, 101.5), (1480, 108.0, 102.0), (1520, 105.0, 102.0)],
         align=path((280, 800), [(400, 0), (120, math.degrees(math.asin(30 / 120)))]), face="right", q=250,
         loc="NORTH OF BUILDING, ALONG THE FIRE LANE", finish="FORM LINER", fence="CHAIN LINK"),
    dict(id="RW-2", type="SRW WITH GEOGRID (MSE)", sys="SRW", b=2000, e=2340, cf="FILL", rem="DELEGATED DESIGN BY CONTRACTOR",
         pts=[(2000, 95.5, 91.5), (2060, 98.0, 91.5), (2120, 100.5, 91.5), (2180, 102.5, 91.5), (2240, 102.5, 92.0),
              (2300, 100.0, 92.0), (2340, 97.0, 92.5)],
         align=path((930, 180), [(340, 90)]), face="right", q=250, loc="EAST EDGE OF TRUCK COURT", fence="CHAIN LINK"),
    dict(id="RW-3", type="SOLDIER PILE & PRECAST LAGGING", sys="SP", b=4000, e=4260, cf="CUT", rem="ADJACENT TO CONRAIL ROW",
         pts=[(4000, 121.0, 104.0), (4060, 123.5, 104.0), (4120, 124.5, 104.5), (4180, 124.0, 105.0), (4240, 122.0, 105.5),
              (4260, 120.0, 105.5)],
         align=path((120, 48), [(260, 0)]), face="left", q=400, loc="SOUTH ACCESS ROAD ALONG CONRAIL", fence="CHAIN LINK"),
    dict(id="RW-4", type="MODULAR BLOCK GRAVITY (REDI-ROCK)", sys="MB", b=3000, e=3180, cf="FILL", rem="AT DETENTION BASIN",
         pts=[(3000, 87.0, 83.0), (3060, 90.0, 83.0), (3120, 91.0, 83.5), (3180, 88.5, 83.5)],
         align=path((1010, 620), [(180, 90)]), face="right", q=100, loc="WEST SIDE OF DETENTION BASIN", fence="CHAIN LINK"),
    dict(id="RW-5", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=5000, e=5100, cf="CUT", rem="LOADING DOCK RAMP RETURN",
         pts=shifted([(5000, 92.0, 85.0), (5040, 94.5, 85.0), (5080, 93.0, 85.5), (5100, 90.5, 85.5)], 12.0),
         align=path((290, 320), [(100, 90)]), face="right", q=250, loc="WEST END OF DEPRESSED LOADING DOCK", finish="FORM LINER",
         fence="CHAIN LINK"),
]
HARBORVIEW = dict(
    key="HV", file="Harborview_Retaining_Walls.pdf", report="Harborview_Geotechnical_Report.pdf", folder="1 Harborview Distribution Center - Kearny NJ",
    proj=["HARBORVIEW DISTRIBUTION CENTER", "SITE RETAINING WALLS", "KEARNY, NEW JERSEY"],
    owner=["HARBORVIEW LOGISTICS PARTNERS LLC", "GENERAL CONTRACTOR: (TO BID)"],
    firm=["KESTREL CIVIL & STRUCTURAL (FICTIONAL)", "CIVIL AND STRUCTURAL ENGINEERS", "NEWARK, NEW JERSEY"], proj_no="KCS-2614",
    geofirm="Meadowlands Geotechnical Associates (fictional)", geo_city="Secaucus, New Jersey", geo_no="MGA-26-118",
    client="Harborview Logistics Partners LLC", state="NJ", city="Kearny", bidline=dict(location="Kearny, NJ", state="NJ"),
    walls=HV_WALLS, site=(1300, 950), plan_scale=50, pp_scale=20,
    soil=dict(phi1=32, g1=120, phi2=32, g2=120, qall=3500, mu=0.45, frost_in=36, D=3.0),
    criteria=dict(code="2021 INTERNATIONAL BUILDING CODE (NEW JERSEY EDITION) AND ACI 318-19", surch="250 PSF BEHIND CIP AND SRW WALLS (TRAFFIC AND MAINTENANCE), 100 PSF AT RW-4, "
                  "400 PSF EQUIVALENT RAILROAD SURCHARGE AT RW-3", seismic="SITE CLASS D; WALLS UNDER 20 FT CHECKED FOR STATIC LOADS ONLY",
                  concrete="CLASS A, 4,500 PSI AT 28 DAYS, AIR ENTRAINED", rebar="ASTM A615 GRADE 60, EPOXY COATED (ASTM A775)",
                  steel="SOLDIER PILES ASTM A572 GRADE 50"),
    features=[
        dict(k="poly", pts=[(0, 45), (1300, 45), (1300, 950), (0, 950)], style="prop", label="PROPERTY LINE"),
        dict(k="rail", pts=[(-30, 25), (1330, 25)], label="CONRAIL - LEHIGH LINE (ACTIVE)", at=(560, 12)),
        dict(k="poly", pts=rect(320, 420, 840, 720), style="bldg", label="PROPOSED WAREHOUSE / DISTRIBUTION BUILDING", sub="156,000 SF   FFE 103.00", at=(580, 585)),
        dict(k="poly", pts=rect(280, 160, 900, 420), style="pave", label="TRUCK COURT", sub="TRAILER PARKING AND 36 DOCK POSITIONS", at=(600, 300)),
        dict(k="poly", pts=rect(60, 470, 300, 780), style="pave", label="EMPLOYEE PARKING", sub="210 SPACES", at=(180, 700)),
        dict(k="poly", pts=rect(60, 75, 1000, 105), style="pave", label="SOUTH ACCESS ROAD (FIRE LANE)", at=(700, 92)),
        dict(k="poly", pts=rect(0, 230, 280, 270), style="pave", label="TRUCK ENTRANCE", at=(140, 252)),
        dict(k="poly", pts=rect(0, 690, 60, 716), style="pave"),
        dict(k="poly", pts=rect(300, 740, 900, 766), style="pave", label="FIRE LANE", at=(600, 755)),
        dict(k="road", pts=[(-50, -10), (-50, 960)], w=60, label="HARBORVIEW PARKWAY (PUBLIC)", at=(-22, 480), vert=True),
        dict(k="pond", pts=[(1030, 590), (1250, 590), (1270, 640), (1260, 840), (1220, 870), (1040, 870), (1025, 820)], label="DETENTION BASIN",
             sub="BOTTOM EL. 83.0", at=(1145, 735)),
        dict(k="text", at=(560, 900), label="EXISTING WOODED HILLSIDE", sub="GROUND RISES TO EL. 128 NORTH OF RW-1"),
        dict(k="text", at=(1130, 300), label="EXISTING MEADOW", sub="WETLAND BUFFER - NO DISTURBANCE"),
        dict(k="contour", pts=[(240, 860), (520, 856), (800, 880), (900, 905)], label="115"),
        dict(k="contour", pts=[(240, 905), (520, 900), (800, 925), (880, 945)], label="120"),
        dict(k="contour", pts=[(960, 140), (1000, 400), (980, 560)], label="95"),
    ],
    pavers=[
        dict(id="P-1", desc="FRONT ENTRY PLAZA", system="Concrete pavers 80 mm", use="Vehicular / commercial", pattern="Herringbone 45", cuts="Average",
             site=1.0, gtx="Yes", ud=0, seal="Yes", soil="Export", poly=[(262, 556), (320, 556), (320, 644), (262, 644), (250, 632), (250, 568)],
             edge_share=0.55, note="FIRE APPARATUS ACCESS - VEHICULAR SECTION"),
        dict(id="P-2", desc="EMPLOYEE WALKWAY", system="Concrete pavers 60 mm", use="Pedestrian", pattern="Running bond / stack", cuts="Few",
             site=1.0, gtx="No", ud=0, seal="No", soil="Export", poly=[(100, 594), (250, 594), (250, 606), (100, 606)], edge_share=1.0),
        dict(id="P-3", desc="EMPLOYEE BREAK PATIO", system="Permeable pavers (PICP)", use="Pedestrian", pattern="Running bond / stack", cuts="Many",
             site=1.0, gtx="Yes", ud=120, seal="No", soil="Export", poly=[(840, 640), (900, 640), (900, 716), (840, 716)], edge_share=0.75,
             note="PERMEABLE: 4 IN. PERFORATED UNDERDRAIN TO THE DETENTION BASIN"),
    ],
    pave_view=(220, 520, 940, 780),
)

# =====================================================================================================================
# 2. ROUTE 23 / PARISH DRIVE INTERCHANGE - WAYNE TOWNSHIP, NJ (federal-aid; prevailing wage)
# =====================================================================================================================
R23_WALLS = [
    dict(id="RW-11", type="MSE WALL - SEGMENTAL BLOCK FACING WITH GEOGRID", sys="SRW", b=11000, e=11660, cf="FILL",
         rem="RAMP B EMBANKMENT - DELEGATED DESIGN",
         pts=profile([11000, 11110, 11220, 11330, 11440, 11550, 11660], [8.0, 13.5, 17.5, 19.0, 18.0, 13.0, 7.5], 404.0, 3.0),
         align=path((660, 520), [(330, 6.0), (330, 2.0)]), face="right", q=250, loc="RAMP B, SOUTH SIDE", barrier=True),
    dict(id="RW-12", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=12000, e=12420, cf="CUT", rem="TRAFFIC BARRIER ON TOP OF WALL",
         pts=profile([12000, 12084, 12168, 12252, 12336, 12420], [6.0, 10.0, 13.5, 13.0, 9.0, 5.5], 418.0, 2.0),
         align=path((180, 380), [(300, 0), (120, -5.0)]), face="left", q=250, loc="ROUTE 23 EB, SOUTH SIDE", barrier=True),
    dict(id="RW-13", type="SOLDIER PILE & PRECAST LAGGING", sys="SP", b=13000, e=13180, cf="CUT", rem="AT PARISH DRIVE BRIDGE ABUTMENT",
         pts=profile([13000, 13060, 13120, 13180], [12.0, 15.5, 16.0, 14.0], 410.0, 0.5),
         align=path((1285, 378), [(180, 0)]), face="left", q=250, loc="WEST OF PARISH DRIVE BRIDGE, SOUTH SIDE"),
    dict(id="RW-14", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=14000, e=14240, cf="FILL", rem="MEDIAN WALL - FORM LINER",
         pts=profile([14000, 14060, 14120, 14180, 14240], [4.5, 7.0, 8.0, 6.5, 4.0], 396.0, 1.0),
         align=path((1600, 450), [(240, 0)]), face="left", q=250, loc="ROUTE 23 MEDIAN, EAST OF PARISH DRIVE", finish="FORM LINER BOTH FACES"),
]
R23 = dict(
    key="R23", file="Route23_Interchange_Retaining_Walls.pdf", report="Route23_Geotechnical_Report.pdf", folder="2 Route 23 Interchange - Wayne NJ",
    proj=["ROUTE 23 / PARISH DRIVE INTERCHANGE", "RETAINING WALLS - CONTRACT 23-114", "WAYNE TOWNSHIP, NEW JERSEY"],
    owner=["PASSAIC VALLEY TRANSPORTATION AUTHORITY", "FEDERAL-AID PROJECT - CONTRACTOR (TO BID)"],
    firm=["HIGHPOINT BRIDGE & HIGHWAY (FICTIONAL)", "TRANSPORTATION ENGINEERS", "PARSIPPANY, NEW JERSEY"], proj_no="HBH-23-114",
    geofirm="Pompton Lakes Geotechnical LLC (fictional)", geo_city="Pompton Lakes, New Jersey", geo_no="PLG-2611",
    client="the Passaic Valley Transportation Authority (fictional)", state="NJ", city="Wayne Township", bidline=dict(location="Wayne, NJ", state="NJ"),
    walls=R23_WALLS, site=(1900, 900), plan_scale=100, pp_scale=30,
    soil=dict(phi1=34, g1=125, efp=35, phi2=36, g2=130, qall=6000, mu=0.45, frost_in=36, D=4.0),
    criteria=dict(code="AASHTO LRFD BRIDGE DESIGN SPECIFICATIONS, 9TH ED., AND NJDOT DESIGN MANUAL FOR BRIDGES AND STRUCTURES",
                  surch="250 PSF LIVE LOAD SURCHARGE (2 FT OF SOIL); TL-4 BARRIER IMPACT ON THE MOMENT SLAB",
                  seismic="SITE CLASS C", concrete="CLASS B, 4,000 PSI AT 28 DAYS, AIR ENTRAINED", rebar="ASTM A615 GRADE 60, EPOXY COATED",
                  steel="SOLDIER PILES ASTM A572 GRADE 50"),
    features=[
        dict(k="road", pts=[(-20, 450), (1920, 450)], w=84, label="ROUTE 23 (MAINLINE)", at=(420, 450)),
        dict(k="road", pts=[(1500, -20), (1500, 920)], w=50, label="PARISH DRIVE", at=(1500, 780), vert=True),
        dict(k="poly", pts=rect(1468, 384, 1532, 516), style="bridge", label="PARISH DRIVE BRIDGE", at=(1590, 400)),
        dict(k="road", pts=[(680, 500), (1000, 548), (1330, 572), (1476, 600)], w=30, label="RAMP B", at=(1100, 575)),
        dict(k="road", pts=[(-20, 330), (240, 326), (560, 300), (900, 260)], w=24, label="HILLSIDE AVENUE (LOCAL)", at=(330, 312)),
        dict(k="text", at=(330, 230), label="EXISTING WOODED SLOPE", sub="GROUND RISES SOUTH OF RW-12"),
        dict(k="text", at=(1000, 720), label="EXISTING RESIDENCES ALONG PARISH DRIVE", sub="PRE-CONSTRUCTION CONDITION SURVEY"),
        dict(k="contour", pts=[(150, 340), (500, 345), (720, 330)], label="430"),
    ],
    pavers=[],
)

# =====================================================================================================================
# 3. LAKEVIEW TOWNHOMES PHASE 2 - NAPERVILLE, IL (private; union CBA)
# =====================================================================================================================
LV_WALLS = [
    dict(id="RW-1", type="SEGMENTAL RETAINING WALL WITH GEOGRID (ALLAN BLOCK)", sys="SRW", b=1000, e=1380, cf="FILL", rem="ORNAMENTAL FENCE ON TOP",
         pts=profile([1000, 1060, 1120, 1180, 1240, 1300, 1380], [3.5, 6.5, 9.0, 9.5, 8.0, 5.5, 3.0], 702.0, 1.5),
         align=path((60, 296), [(240, -2.0), (140, -5.0)]), face="right", q=100, loc="SOUTH OF LAKEVIEW LANE", fence="ORNAMENTAL"),
    dict(id="RW-2", type="MODULAR BLOCK GRAVITY (REDI-ROCK)", sys="MB", b=2000, e=2210, cf="CUT", rem="BEHIND BUILDINGS 4 TO 6",
         pts=profile([2000, 2050, 2100, 2160, 2210], [3.0, 5.0, 6.0, 5.5, 3.5], 708.0, 1.0),
         align=path((250, 486), [(210, 0)]), face="right", q=100, loc="NORTH OF BUILDINGS 4 AND 5"),
    dict(id="RW-3", type="MODULAR BLOCK GRAVITY (REDI-ROCK)", sys="MB", b=3000, e=3150, cf="FILL", rem="AT STORMWATER POND",
         pts=profile([3000, 3050, 3100, 3150], [2.5, 4.0, 4.5, 3.0], 694.0, 0.5),
         align=path((585, 262), [(150, 0)]), face="right", q=100, loc="NORTH EDGE OF STORMWATER POND"),
]
LV_UNITS = []
for bx in (80, 300, 520):
    for i in range(6):
        LV_UNITS.append(bx + i * 160 / 6)
LAKEVIEW = dict(
    key="LV", file="Lakeview_Townhomes_Site_Walls.pdf", report="Lakeview_Geotechnical_Report.pdf", folder="3 Lakeview Townhomes - Naperville IL",
    proj=["LAKEVIEW TOWNHOMES - PHASE 2", "SITE RETAINING WALLS", "NAPERVILLE, ILLINOIS"],
    owner=["LAKEVIEW RESIDENTIAL PARTNERS LLC", "GENERAL CONTRACTOR: (TO BID)"],
    firm=["PRAIRIE TRAIL ENGINEERING (FICTIONAL)", "CIVIL ENGINEERS AND SURVEYORS", "WHEATON, ILLINOIS"], proj_no="PTE-26-041",
    geofirm="DuPage Soil Engineering Inc. (fictional)", geo_city="Lisle, Illinois", geo_no="DSE-26-0412",
    client="Lakeview Residential Partners LLC", state="IL", city="Naperville", bidline=dict(location="Naperville, IL", state="IL"),
    walls=LV_WALLS, site=(950, 700), plan_scale=40, pp_scale=20,
    soil=dict(phi1=32, g1=125, phi2=0, g2=120, c2=1500, qall=2500, efp=45, mu=0.30, frost_in=42, D=3.5),
    criteria=dict(code="2021 INTERNATIONAL BUILDING CODE AS AMENDED BY THE CITY; NCMA DESIGN MANUAL FOR SEGMENTAL RETAINING WALLS, 3RD ED.",
                  surch="100 PSF BEHIND ALL WALLS", seismic="SITE CLASS D", concrete="4,000 PSI (LEVELING PAD AND CAP ADHESIVE BY MANUFACTURER)",
                  rebar="N/A", steel="N/A"),
    features=[
        dict(k="road", pts=[(30, 343), (930, 343)], w=26, label="LAKEVIEW LANE (PRIVATE)", at=(760, 343)),
        dict(k="poly", pts=rect(80, 380, 240, 440), style="bldg", label="BUILDING 4", sub="6 UNITS", at=(160, 414)),
        dict(k="poly", pts=rect(300, 380, 460, 440), style="bldg", label="BUILDING 5", sub="6 UNITS", at=(380, 414)),
        dict(k="poly", pts=rect(520, 380, 680, 440), style="bldg", label="BUILDING 6", sub="6 UNITS", at=(600, 414)),
        dict(k="pond", pts=[(600, 245), (760, 250), (880, 220), (900, 120), (820, 40), (640, 50), (580, 140)], label="STORMWATER POND",
             sub="NWL 692.0", at=(740, 140)),
        dict(k="text", at=(380, 600), label="EXISTING OPEN SPACE", sub="GROUND RISES NORTH OF RW-2"),
        dict(k="text", at=(210, 150), label="COMMON OPEN SPACE", sub="SLOPES DOWN TO THE POND"),
        dict(k="text", at=(40, 380), label="PHASE 1", sub="(EXISTING)"),
        dict(k="contour", pts=[(220, 520), (480, 520), (700, 540)], label="714"),
        dict(k="contour", pts=[(80, 230), (300, 220), (520, 205)], label="700"),
    ],
    pavers=[
        dict(id="P-1", desc="UNIT DRIVEWAYS (18 @ 18 FT X 24 FT)", system="Concrete pavers 60 mm", use="Residential driveway", pattern="Herringbone 90",
             cuts="Average", site=1.0, gtx="Yes", ud=0, seal="Yes", soil="Export",
             polys=[rect(x + 4.33, 356, x + 22.33, 380) for x in LV_UNITS], edge_each=48),
        dict(id="P-2", desc="REAR PATIOS (18 @ 16 FT X 14 FT)", system="Concrete pavers 60 mm", use="Pedestrian", pattern="Running bond / stack",
             cuts="Few", site=1.25, gtx="No", ud=0, seal="No", soil="Keep on site",
             polys=[rect(x + 5.33, 440, x + 21.33, 454) for x in LV_UNITS], edge_each=44,
             note="HAND-CARRY ACCESS BETWEEN BUILDINGS (SITE FACTOR 1.25)"),
        dict(id="P-3", desc="FRONT WALKS (18 @ 4 FT X 12 FT)", system="Clay brick pavers", use="Pedestrian", pattern="Herringbone 90", cuts="Many",
             site=1.25, gtx="No", ud=0, seal="No", soil="Keep on site", polys=[rect(x + 22.33, 368, x + 26.33, 380) for x in LV_UNITS], edge_each=24),
        dict(id="P-4", desc="GUEST PARKING (PERMEABLE)", system="Permeable pavers (PICP)", use="Residential driveway", pattern="Running bond / stack",
             cuts="Average", site=1.0, gtx="Yes", ud=180, seal="No", soil="Export", poly=rect(470, 294, 560, 330), edge_share=0.75,
             note="UNDERDRAIN REQUIRED - CLAY SUBGRADE (SEE GEOTECHNICAL REPORT)"),
    ],
    pave_view=(60, 280, 700, 470),
)

# =====================================================================================================================
# 4. RIVERSIDE TRANSIT MAINTENANCE BASE - SEATTLE, WA (FTA-funded; prevailing wage)
# =====================================================================================================================
RV_WALLS = [
    dict(id="RW-21", type="SOLDIER PILE & PRECAST LAGGING", sys="SP", b=2100, e=2400, cf="CUT", rem="ADJACENT TO MAINLINE TRACK",
         pts=profile([2100, 2160, 2220, 2280, 2340, 2400], [14.0, 19.0, 22.0, 21.5, 18.0, 15.0], 32.0, 1.0),
         align=path((220, 55), [(300, 0)]), face="left", q=400, loc="SOUTH EDGE OF BUS YARD ALONG THE MAINLINE", capbeam=True),
    dict(id="RW-22", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=2500, e=2960, cf="CUT", rem="SHORING REQUIRED - SEE NOTE 4",
         pts=profile([2500, 2580, 2660, 2740, 2820, 2900, 2960], [7.0, 11.0, 14.0, 14.0, 12.0, 9.0, 6.0], 36.0, 1.5),
         align=path((300, 744), [(300, 0), (160, 6.0)]), face="right", q=250, loc="SERVICE LANE NORTH OF THE MAINTENANCE BUILDING",
         finish="FORM LINER", rail="PEDESTRIAN"),
    dict(id="RW-23", type="CAST-IN-PLACE CONCRETE CANTILEVER", sys="CIP", b=3100, e=3360, cf="FILL", rem="AT FUEL ISLAND - SEE NOTE 6",
         pts=profile([3100, 3165, 3230, 3295, 3360], [5.0, 8.0, 9.0, 8.5, 6.0], 28.0, 0.5),
         align=path((1160, 380), [(260, 90)]), face="right", q=250, loc="EAST OF THE FUEL ISLAND", rail="PEDESTRIAN"),
    dict(id="RW-24", type="SRW WITH GEOGRID (MSE)", sys="SRW", b=3500, e=3700, cf="FILL", rem="EMPLOYEE PARKING",
         pts=profile([3500, 3550, 3600, 3650, 3700], [4.0, 7.5, 10.0, 9.0, 6.0], 26.0, 0.5),
         align=path((1160, 712), [(200, 0)]), face="right", q=250, loc="SOUTH EDGE OF EMPLOYEE PARKING"),
]
RIVERSIDE = dict(
    key="RV", file="Riverside_Transit_Base_Walls_and_Shoring.pdf", report="Riverside_Geotechnical_Report.pdf",
    folder="4 Riverside Transit Maintenance Base - Seattle WA",
    proj=["RIVERSIDE TRANSIT MAINTENANCE BASE", "RETAINING WALLS AND SHORING", "SEATTLE, WASHINGTON"],
    owner=["PUGET VALLEY TRANSIT AUTHORITY", "FTA-FUNDED PROJECT - CONTRACTOR (TO BID)"],
    firm=["SOUND & SPRUCE STRUCTURAL (FICTIONAL)", "STRUCTURAL AND CIVIL ENGINEERS", "TACOMA, WASHINGTON"], proj_no="SSS-2609",
    geofirm="Duwamish Geosciences LLC (fictional)", geo_city="Renton, Washington", geo_no="DG-26-0907",
    client="the Puget Valley Transit Authority (fictional)", state="WA", city="Seattle", bidline=dict(location="Seattle, WA", state="WA"),
    walls=RV_WALLS, site=(1450, 950), plan_scale=60, pp_scale=20,
    soil=dict(phi1=34, g1=125, phi2=34, g2=125, qall=4000, mu=0.45, frost_in=12, D=3.0, seis_kh=0.16),
    criteria=dict(code="2021 INTERNATIONAL BUILDING CODE WITH SEATTLE AMENDMENTS AND ACI 318-19",
                  surch="250 PSF (TRAFFIC AND BUILDING), 400 PSF EQUIVALENT RAILROAD SURCHARGE AT RW-21",
                  seismic="SITE CLASS D; SEISMIC EARTH PRESSURE INCREMENT 3/8 KH GAMMA H^2 (KH = 0.16) PER THE GEOTECHNICAL REPORT",
                  concrete="5,000 PSI AT 28 DAYS", rebar="ASTM A706 GRADE 60", steel="SOLDIER PILES ASTM A992 GRADE 50, HOT-DIP GALVANIZED"),
    features=[
        dict(k="poly", pts=[(0, 45), (1450, 45), (1450, 950), (0, 950)], style="prop", label="PROPERTY LINE"),
        dict(k="rail", pts=[(-30, 25), (1480, 25)], label="MAINLINE TRACK (ACTIVE) - 25 FT CLEARANCE", at=(780, 12)),
        dict(k="poly", pts=rect(300, 460, 900, 700), style="bldg", label="MAINTENANCE BUILDING", sub="FFE 37.00", at=(600, 590)),
        dict(k="poly", pts=rect(150, 95, 1100, 430), style="pave", label="BUS STORAGE YARD", sub="120 BUS POSITIONS", at=(640, 260)),
        dict(k="poly", pts=rect(280, 706, 940, 736), style="pave", label="SERVICE LANE", at=(620, 721)),
        dict(k="poly", pts=rect(1000, 470, 1100, 560), style="bldg", label="FUEL ISLAND", sub="CANOPY", at=(1050, 520)),
        dict(k="poly", pts=rect(1000, 730, 1400, 920), style="pave", label="EMPLOYEE PARKING", sub="140 SPACES", at=(1200, 850)),
        dict(k="text", at=(600, 850), label="EXISTING SLOPE", sub="GROUND RISES NORTH OF RW-22"),
        dict(k="text", at=(1320, 300), label="EAST DRAINAGE SWALE", sub="EXISTING GROUND EL. 27 TO 29"),
        dict(k="contour", pts=[(260, 790), (560, 795), (800, 820), (900, 840)], label="50"),
    ],
    pavers=[
        dict(id="P-1", desc="EMPLOYEE PLAZA (PERMEABLE)", system="Permeable pavers (PICP)", use="Pedestrian", pattern="Herringbone 90", cuts="Average",
             site=1.0, gtx="Yes", ud=260, seal="No", soil="Export", sub_override=12, poly=rect(905, 590, 985, 700), edge_share=0.6,
             note="SUBBASE 12 IN. #2 STONE PER THE GEOTECHNICAL REPORT; UNDERDRAIN TO THE STORM SYSTEM"),
        dict(id="P-2", desc="WALKWAY TO EMPLOYEE PARKING", system="Concrete pavers 80 mm", use="Pedestrian", pattern="Running bond / stack",
             cuts="Few", site=1.0, gtx="No", ud=0, seal="No", soil="Export", poly=[(930, 700), (942, 700), (942, 730), (930, 730)], edge_share=1.0),
    ],
    pave_view=(860, 560, 1080, 760),
)

PROJECTS = [HARBORVIEW, R23, LAKEVIEW, RIVERSIDE]


def setup(P):
    """Derived data: alignments, heights, paver quantities."""
    for w in P["walls"]:
        w["al"] = Align(w["align"], w["b"])
        assert abs(w["al"].L - (w["e"] - w["b"])) < 0.05, (w["id"], w["al"].L)
        hs = [tw - bw for _, tw, bw in w["pts"]]
        w["hmax"] = max(hs)
        num = sum((h0 + h1) / 2 * (b[0] - a[0]) for (a, b), h0, h1 in zip(zip(w["pts"], w["pts"][1:]), hs, hs[1:]))
        w["havg"] = num / (w["e"] - w["b"])
    for pv in P["pavers"]:
        polys = pv.get("polys") or [pv["poly"]]
        pv["sf"] = round(sum(area(p) for p in polys))
        if "edge_each" in pv:
            pv["edge"] = int(round(pv["edge_each"] * len(polys)))
        else:
            pv["edge"] = int(round(sum(perim(p) for p in polys) * pv["edge_share"]))
        pv["count"] = len(polys)
    return P


for _P in PROJECTS:
    setup(_P)
