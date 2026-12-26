"""Starter assemblies for the trade estimators.

Every row is a STARTER price: an assumption written for BidLine so each trade can be priced on day one. Replace the
numbers with your own costs, productivity records or subcontractor quotes. Hours per unit and equipment $ per unit go to
labor.json (priced at the reference or prevailing wage of each craft); the material $ per unit becomes one bundled
material in materials.json, so its price follows the region and escalation like every other material.

Columns: code | MasterFormat section | unit | crew (craft share ...) | labor hours per unit | equipment and other $ per unit
| material $ per unit | lead weeks p50/p90 | description | other names (;)
A crew of "-" means no site labor (a rental, a fee or a service).
"""

ROWS = r"""
# ---------------------------------------------------------------- 01 general requirements
GEN-SUPER     | 01 31 13 | WK  | SUP 1          | 40     | 450   | 0     | 0/0   | Superintendent, full time | superintendent;site supervision
GEN-PM        | 01 31 13 | WK  | MGR 1          | 40     | 120   | 0     | 0/0   | Project manager, per full-time week | project management
GEN-TRAILER   | 01 52 13 | MO  | -              | 0      | 0     | 850   | 1/3   | Field office trailer, furnished, with power and internet | job trailer;field office
GEN-TOILET    | 01 52 19 | MO  | -              | 0      | 0     | 320   | 0/1   | Temporary toilets, serviced weekly | portable toilet;porta john
GEN-TEMP-UTIL | 01 51 00 | MO  | -              | 0      | 0     | 1400  | 1/4   | Temporary utilities (power, water, lighting) | temporary power;temporary water
GEN-DUMPSTER  | 01 74 19 | EA  | -              | 0      | 0     | 650   | 0/1   | Dumpster pull, 30 CY, with tipping | roll-off;dumpster
GEN-CLEAN     | 01 74 13 | WK  | LAB 1          | 16     | 40    | 25    | 0/0   | Progress cleaning | daily cleanup
GEN-FINAL     | 01 74 23 | SF  | LAB 1          | 0.006  | 0.01  | 0.02  | 0/0   | Final cleaning | final clean
GEN-SAFETY    | 01 35 23 | WK  | LAB 1          | 4      | 60    | 80    | 0/0   | Safety program, signage, PPE and barricades | safety
GEN-LAYOUT    | 01 71 23 | DAY | -              | 0      | 0     | 1600  | 1/2   | Survey and layout crew day | field engineering;layout
GEN-SCAFFOLD  | 01 54 23 | SF  | LAB 1          | 0.03   | 0.6   | 0     | 1/2   | Scaffolding, erected and dismantled, per SF of wall face | scaffold
GEN-PERMIT    | 01 41 00 | EA  | -              | 0      | 0     | 2500  | 2/6   | Permit and plan review fees (allowance) | building permit
GEN-TESTING   | 01 45 29 | DAY | -              | 0      | 0     | 950   | 0/1   | Testing laboratory, technician day | special inspection;testing
# ---------------------------------------------------------------- 02 existing conditions
DEMO-BLDG     | 02 41 16 | CF  | OPE .5 LAB .5  | 0.004  | 0.12  | 0.1   | 0/1   | Building demolition by machine, by building volume | wreck building;structure demolition
DEMO-SLAB     | 02 41 19 | SF  | LAB .5 OPE .5  | 0.03   | 0.6   | 0.5   | 0/0   | Concrete slab removal, 4-6 in | slab demo;remove slab
DEMO-MAS      | 02 41 19 | SF  | LAB 1          | 0.08   | 0.2   | 0.35  | 0/0   | Masonry wall removal, per SF of face | remove block wall
DEMO-ROOF     | 02 41 19 | SF  | ROF .5 LAB .5  | 0.02   | 0.05  | 0.45  | 0/0   | Roofing tear-off to the deck | tear off;reroof removal
DEMO-CLG      | 02 41 19 | SF  | LAB 1          | 0.012  | 0     | 0.08  | 0/0   | Ceiling removal | remove ceiling
DEMO-FLR      | 02 41 19 | SF  | LAB 1          | 0.015  | 0.03  | 0.08  | 0/0   | Floor finish removal | remove flooring;scrape floor
DEMO-PART     | 02 41 19 | SF  | LAB 1          | 0.02   | 0     | 0.1   | 0/0   | Partition removal, per SF of wall face | remove partition
SAWCUT        | 02 41 19 | LF  | LAB .5 CEM .5  | 0.03   | 0.8   | 0.15  | 0/0   | Saw cutting concrete or asphalt, to 6 in | saw cut
DEBRIS-HAUL   | 02 41 19 | TON | TMS 1          | 0.25   | 25    | 65    | 0/0   | Debris haul and tipping, clean construction debris | disposal;tipping fee
TREE-REMOVE   | 31 13 13 | EA  | LAB .6 OPE .4  | 3      | 120   | 0     | 0/0   | Tree removal with stump grinding, to 12 in diameter | tree removal
ABATE-ACM-PIPE| 02 82 13 | LF  | HAZ 1          | 0.25   | 1     | 2.5   | 1/3   | Asbestos pipe insulation removal | acm pipe;asbestos pipe
ABATE-ACM-FLR | 02 82 13 | SF  | HAZ 1          | 0.04   | 0.3   | 0.6   | 1/3   | Asbestos floor tile and mastic removal | vat removal;acm floor
ABATE-ACM-SURF| 02 82 13 | SF  | HAZ 1          | 0.08   | 0.5   | 1     | 1/3   | Asbestos surfacing removal (sprayed or troweled) | acm ceiling;fireproofing abatement
ABATE-CONTAIN | 02 82 13 | SF  | HAZ 1          | 0.03   | 0.2   | 0.6   | 1/2   | Containment and negative air, per SF of work area | containment
ABATE-LBP     | 02 83 19 | SF  | HAZ 1          | 0.05   | 0.2   | 0.5   | 1/2   | Lead-based paint removal or stabilization | lead paint
ABATE-MOLD    | 02 85 00 | SF  | HAZ 1          | 0.05   | 0.3   | 0.6   | 1/2   | Mold remediation | mold
AIR-MONITOR   | 02 82 13 | DAY | -              | 0      | 0     | 650   | 0/1   | Air monitoring and clearance testing, per day | air clearance
HAZ-DISPOSAL  | 02 82 33 | CY  | TMS 1          | 0.2    | 10    | 120   | 0/1   | Manifested hazardous waste haul and disposal | acm disposal
# ---------------------------------------------------------------- 03 concrete
CONC-SLAB-DECK| 03 31 00 | SF  | CEM .5 LAB .4 IRW .1 | 0.025 | 0.3 | 2.6 | 1/2   | Concrete fill on metal deck with mesh, finished | slab on deck;deck fill
CONC-COL      | 03 30 00 | CY  | CAR .5 LAB .25 CEM .05 IRW .2 | 9 | 20 | 430 | 1/2 | Concrete columns, formed, reinforced and placed | columns
CONC-GRBEAM   | 03 30 00 | CY  | CAR .4 LAB .3 CEM .1 IRW .2 | 4.5 | 10 | 300 | 1/2 | Grade beams, formed, reinforced and placed | grade beam
CONC-PIER     | 03 30 00 | CY  | CAR .3 LAB .4 CEM .1 IRW .2 | 3.5 | 25 | 330 | 1/2 | Drilled piers, cage and concrete (drilling in 31) | pier
CONC-PAD      | 03 30 00 | SF  | CAR .4 CEM .4 LAB .2 | 0.12 | 0 | 5.5 | 1/2 | Equipment pad, 6 in, formed and reinforced | housekeeping pad
CONC-TOPPING  | 03 53 00 | SF  | CEM .6 LAB .4  | 0.02   | 0.1   | 1.4   | 1/2   | Concrete topping, 2 in | topping slab
CONC-PUMP     | 03 31 00 | CY  | -              | 0      | 22    | 0     | 0/1   | Concrete pumping | pump truck
CONC-CURE     | 03 39 00 | SF  | LAB 1          | 0.003  | 0     | 0.08  | 0/1   | Curing compound or curing blankets | curing
CONC-JOINT    | 03 15 00 | LF  | CEM 1          | 0.01   | 0.15  | 0.08  | 0/1   | Sawn control joint in slab | control joint
ANCHOR-BOLT   | 03 15 19 | EA  | CAR 1          | 0.35   | 0     | 12    | 1/3   | Anchor bolt, set with template | anchor bolts
CONC-PLACE    | 03 31 00 | CY  | LAB .7 CEM .3  | 0.9    | 6     | 195   | 1/2   | Structural concrete, furnished and placed (forms and bars priced separately) | concrete placing
FORM-SFCA     | 03 11 00 | SF  | CAR .75 LAB .25 | 0.11  | 0.1   | 1.6   | 0/1   | Concrete formwork, erected and stripped, per SF of contact area | formwork;contact area
CONC-FINISH   | 03 35 00 | SF  | CEM 1          | 0.014  | 0.05  | 0.1   | 0/1   | Slab finishing and curing | slab finish;trowel finish
SLAB-BASE     | 03 30 00 | SF  | LAB .8 OPE .2  | 0.012  | 0.08  | 0.95  | 0/1   | Vapor retarder and 4 in stone base under a slab | slab base;vapor barrier
CONC-STAIR    | 03 30 00 | EA  | CEM .6 LAB .4  | 0.35   | 0     | 6     | 0/1   | Concrete fill in metal pan stair, per riser | pan fill
GROUT-PLATE   | 03 62 00 | EA  | CEM 1          | 1.5    | 0     | 35    | 0/1   | Non-shrink grout under a base plate | base plate grout
FLR-POLISH    | 03 35 43 | SF  | CEM 1          | 0.06   | 0.4   | 0.35  | 0/1   | Polished concrete floor | polished concrete
# ---------------------------------------------------------------- 03 precast
PC-HOLLOWCORE | 03 41 13 | SF  | IRS .6 OPC .2 LAB .2 | 0.025 | 1.2 | 9 | 8/14 | Precast hollow-core plank, erected | hollow core
PC-PANEL      | 03 45 00 | SF  | IRS .6 OPC .2 CAR .2 | 0.06 | 2.5 | 38 | 10/18 | Architectural precast wall panel, erected | precast panel
PC-TILTUP     | 03 47 13 | SF  | CAR .4 CEM .2 IRW .2 OPC .1 LAB .1 | 0.09 | 2 | 7.5 | 2/4 | Tilt-up wall panel, cast and lifted | tilt-up
PC-STAIR      | 03 41 23 | EA  | IRS .5 OPC .25 LAB .25 | 10 | 450 | 4200 | 8/14 | Precast stair flight, set | precast stair
# ---------------------------------------------------------------- 04 masonry
CMU-6         | 04 22 00 | SF  | BRK .6 LAB .4  | 0.2    | 0.2   | 3.6   | 1/3   | CMU wall, 6 in | 6 inch block
CMU-GROUT     | 04 05 16 | SF  | BRK .4 LAB .6  | 0.04   | 0.2   | 1.6   | 0/1   | Grout fill of CMU cells, per SF of wall fully grouted | grout cells
MAS-JR        | 04 05 19 | LF  | BRK 1          | 0.005  | 0     | 0.35  | 0/1   | Horizontal joint reinforcement | ladder reinforcing;dur-o-wal
STONE-VEN     | 04 43 00 | SF  | BRK .6 LAB .4  | 0.35   | 0.3   | 22    | 3/8   | Natural stone veneer, anchored | stone veneer
MFG-STONE     | 04 73 00 | SF  | BRK .6 LAB .4  | 0.2    | 0.1   | 10    | 2/5   | Manufactured (adhered) stone veneer | cultured stone
CAST-STONE    | 04 72 00 | LF  | BRK .6 LAB .4  | 0.3    | 0     | 38    | 4/8   | Cast stone sills, caps and bands | cast stone
GLASS-BLOCK   | 04 23 00 | SF  | BRK .7 LAB .3  | 0.45   | 0     | 38    | 3/6   | Glass unit masonry | glass block
REPOINT       | 04 01 20 | SF  | BRK 1          | 0.12   | 0     | 0.5   | 0/1   | Repointing existing masonry | tuckpointing
MAS-ANCHOR    | 04 05 19 | EA  | BRK 1          | 0.02   | 0     | 0.85  | 0/1   | Brick veneer anchor, two-piece adjustable, screwed to the studs | veneer tie;brick tie;wall tie
MAS-WEEP      | 04 05 23 | EA  | BRK 1          | 0.02   | 0     | 0.6   | 0/1   | Weep vent in an open head joint, set on the flashing | weep vent;weeps
BRICK-EJ      | 04 05 23 | LF  | PNT .6 BRK .4  | 0.07   | 0     | 2.1   | 0/1   | Brick expansion joint: compressible pad, backer rod and sealant | brick expansion joint;soft joint
BRICK-SILL    | 04 21 13 | LF  | BRK .7 LAB .3  | 0.25   | 0     | 6     | 1/3   | Brick rowlock sill, sloped, per LF of opening | rowlock sill;brick sill
MAS-MOCKUP    | 01 43 39 | EA  | BRK .6 LAB .4  | 24     | 150   | 900   | 2/4   | Masonry sample panel or mock-up, built, kept and removed | sample panel;mockup
# ---------------------------------------------------------------- 05 metals
STL-JOIST     | 05 21 00 | LF  | IRS .8 OPC .2  | 0.06   | 0.8   | 14    | 8/14  | Open-web steel joist, erected | bar joist
STL-DECK-COMP | 05 31 00 | SF  | IRS 1          | 0.018  | 0.1   | 4.2   | 6/10  | Composite floor deck, 2 in, 20 ga | composite deck
STL-STUD-SHEAR| 05 05 23 | EA  | IRS 1          | 0.03   | 0.2   | 1.4   | 2/4   | Welded shear stud | shear connector
STL-STAIR     | 05 51 00 | EA  | IRS 1          | 1.8    | 5     | 260   | 6/12  | Steel pan stair, per riser, erected | metal stair
STL-LADDER    | 05 51 33 | VLF | IRS 1          | 0.5    | 0     | 75    | 4/8   | Steel ladder with cage where required | ship ladder
SHELF-ANGLE   | 05 50 00 | LF  | IRS .7 BRK .3  | 0.3    | 1.5   | 32    | 4/8   | Steel shelf (relief) angle for brick, galvanized, bolted to the frame | relief angle;shelf angle
STL-LINTEL    | 05 50 00 | LF  | IRS .5 BRK .5  | 0.15   | 0     | 22    | 2/4   | Loose steel lintel, galvanized | lintel;relief angle
STL-BOLLARD   | 05 50 00 | EA  | IRS .4 LAB .4 CEM .2 | 3 | 25 | 380 | 2/4 | Pipe bollard, concrete filled, with footing | bollard
STL-GRATING   | 05 53 00 | SF  | IRS 1          | 0.08   | 0     | 32    | 4/8   | Steel bar grating with frames | grating
STL-GUARD     | 05 52 13 | LF  | IRS 1          | 0.6    | 0     | 75    | 4/8   | Steel guardrail, 42 in, with pickets | guardrail;guard rail
STL-EMBED     | 05 50 00 | LB  | IRS .5 CAR .5  | 0.03   | 0     | 2.6   | 2/4   | Embedded plates and angles | embeds
CFMF-WALL     | 05 40 00 | SF  | CAR 1          | 0.06   | 0     | 3.4   | 2/4   | Cold-formed metal exterior wall framing, 6 in 16 ga at 16 in | load bearing studs;cfmf
CFMF-TRUSS    | 05 44 00 | SF  | CAR 1          | 0.05   | 0.15  | 4     | 4/8   | Cold-formed metal roof trusses, per SF of plan | metal trusses
# ---------------------------------------------------------------- 06 wood, plastics, composites
WD-WALL-2X4   | 06 11 00 | SF  | CAR 1          | 0.04   | 0     | 1.6   | 1/2   | Wood stud wall, 2x4 at 16 in, plates | 2x4 wall
WD-WALL-2X6   | 06 11 00 | SF  | CAR 1          | 0.045  | 0     | 2.4   | 1/2   | Wood stud wall, 2x6 at 16 in, plates | 2x6 wall
WD-IJOIST     | 06 17 33 | SF  | CAR 1          | 0.03   | 0     | 3.2   | 2/4   | Wood I-joist floor framing, per SF of floor | tji;floor joists
WD-TRUSS      | 06 17 53 | SF  | CAR 1          | 0.025  | 0.15  | 3.8   | 3/6   | Wood roof trusses, per SF of plan | trusses
WD-RAFTER     | 06 11 00 | SF  | CAR 1          | 0.04   | 0     | 2.2   | 1/2   | Stick-framed rafters and ceiling joists, per SF of plan | rafters
WD-SHEATH-WALL| 06 16 00 | SF  | CAR 1          | 0.012  | 0     | 1.05  | 1/2   | Wall sheathing, 7/16 in OSB | osb;wall sheathing
WD-SHEATH-ROOF| 06 16 00 | SF  | CAR 1          | 0.014  | 0     | 1.2   | 1/2   | Roof sheathing, 5/8 in | roof sheathing
WD-SUBFLOOR   | 06 16 00 | SF  | CAR 1          | 0.012  | 0     | 1.6   | 1/2   | Subfloor, 23/32 in tongue and groove | subfloor
WD-LVL        | 06 17 13 | LF  | CAR 1          | 0.12   | 0     | 14    | 1/3   | LVL beam or header | lvl;microlam
WD-GLULAM     | 06 18 00 | LF  | CAR .7 OPC .3  | 0.25   | 3     | 45    | 4/8   | Glued-laminated beam, set | glulam
WD-BASE       | 06 22 00 | LF  | CAR 1          | 0.04   | 0     | 1.7   | 1/2   | Wood base, painted grade | baseboard
WD-CASING     | 06 22 00 | LF  | CAR 1          | 0.04   | 0     | 1.5   | 1/2   | Door and window casing | casing;trim
WD-SHELF      | 06 22 00 | LF  | CAR 1          | 0.25   | 0     | 12    | 1/2   | Shelving with rod and supports | closet shelving
WD-PANEL      | 06 42 00 | SF  | CAR 1          | 0.08   | 0     | 9     | 3/6   | Wood paneling | paneling
WD-STAIR      | 06 43 00 | EA  | CAR 1          | 1.5    | 0     | 90    | 2/4   | Wood stair, per riser, with stringers | wood stairs
WD-DECK       | 06 73 00 | SF  | CAR 1          | 0.09   | 0     | 9.5   | 1/3   | Composite decking on framing | composite deck;trex
# ---------------------------------------------------------------- 07 thermal and moisture protection
DAMPPROOF     | 07 11 13 | SF  | LAB .5 ROF .5  | 0.018  | 0     | 0.9   | 0/1   | Bituminous dampproofing | dampproofing
WP-SHEET      | 07 13 00 | SF  | ROF 1          | 0.025  | 0     | 2.6   | 1/3   | Sheet waterproofing, self-adhered | sheet membrane
WP-FLUID      | 07 14 00 | SF  | ROF 1          | 0.02   | 0.05  | 2.2   | 1/3   | Fluid-applied waterproofing | fluid applied
WP-BENTONITE  | 07 17 00 | SF  | LAB .5 ROF .5  | 0.02   | 0     | 2.4   | 1/3   | Bentonite waterproofing | bentonite
WP-CEMENT     | 07 16 00 | SF  | CEM 1          | 0.02   | 0     | 1.4   | 0/2   | Cementitious or crystalline waterproofing | crystalline
WP-TRAFFIC    | 07 18 00 | SF  | PNT 1          | 0.03   | 0.05  | 3.2   | 1/3   | Traffic coating | deck coating
WP-DRAINBD    | 07 10 00 | SF  | LAB 1          | 0.008  | 0     | 0.95  | 1/2   | Drainage and protection board | drainage mat
INS-BATT      | 07 21 16 | SF  | INS 1          | 0.008  | 0     | 0.75  | 0/2   | Batt insulation, R-19 | batts
INS-SOUND     | 07 21 16 | SF  | INS 1          | 0.007  | 0     | 0.55  | 0/2   | Sound attenuation batts in partitions | sound batts;safb
INS-RIGID     | 07 21 13 | SF  | INS 1          | 0.012  | 0     | 1.6   | 1/2   | Rigid board insulation, 2 in | xps;foam board
INS-MW-CI     | 07 21 13 | SF  | INS 1          | 0.015  | 0     | 2.1   | 1/3   | Continuous mineral wool insulation, 2 in, with clips | mineral wool
INS-SPRAY     | 07 21 19 | SF  | INS 1          | 0.01   | 0.15  | 2.4   | 0/2   | Closed-cell spray foam, 2 in | spray foam
INS-BLOWN     | 07 21 26 | SF  | INS 1          | 0.005  | 0.05  | 0.9   | 0/2   | Blown insulation, R-38 attic | blown in
AIR-BARRIER   | 07 27 00 | SF  | INS .5 ROF .5  | 0.032 | 0.05  | 2.4 | 1/3   | Fluid-applied air and water barrier | air barrier
WRB           | 07 25 00 | SF  | CAR 1          | 0.004  | 0     | 0.25  | 0/1   | Building wrap weather barrier | house wrap
EIFS          | 07 24 00 | SF  | DRY .7 LAB .3  | 0.12   | 0.4   | 5.5   | 1/3   | Exterior insulation and finish system | eifs;dryvit
MTL-PANEL     | 07 42 13 | SF  | SHM 1          | 0.06   | 0.3   | 9.5   | 6/10  | Single-skin metal wall panel | metal siding
IMP           | 07 42 13 | SF  | SHM 1          | 0.08   | 0.6   | 24    | 8/14  | Insulated metal wall panel | insulated panel
ACM-PANEL     | 07 42 43 | SF  | SHM 1          | 0.12   | 0.5   | 28    | 8/14  | Composite metal wall panel system | acm;composite panel
FC-SIDING     | 07 46 46 | SF  | CAR 1          | 0.04   | 0     | 3.4   | 1/3   | Fiber-cement lap siding | hardie;fiber cement
VINYL-SIDING  | 07 46 33 | SF  | CAR 1          | 0.025  | 0     | 2.2   | 1/2   | Vinyl siding | vinyl siding
WD-SIDING     | 07 46 23 | SF  | CAR 1          | 0.05   | 0     | 5.5   | 2/4   | Wood siding | cedar siding
SOFFIT        | 07 42 93 | SF  | CAR 1          | 0.05   | 0     | 4.5   | 1/3   | Soffit panels | soffit
ROOF-SHINGLE  | 07 31 13 | SQ  | ROF 1          | 1.6    | 5     | 145   | 0/2   | Asphalt shingles, architectural, per square | shingles
ROOF-UNDERLAY | 07 31 13 | SQ  | ROF 1          | 0.25   | 0     | 22    | 0/1   | Roof underlayment, synthetic, per square | underlayment;felt
ROOF-TPO      | 07 54 23 | SF  | ROF 1          | 0.034 | 0.1   | 3.0 | 2/4   | TPO membrane, 60 mil, mechanically attached | tpo
ROOF-PVC      | 07 54 19 | SF  | ROF 1          | 0.036 | 0.1   | 3.7 | 2/4   | PVC membrane, 60 mil | pvc roof
ROOF-EPDM     | 07 53 23 | SF  | ROF 1          | 0.036 | 0.1   | 3.0 | 2/4   | EPDM membrane, 60 mil, adhered | epdm;rubber roof
ROOF-MODBIT   | 07 52 00 | SF  | ROF 1          | 0.035  | 0.2   | 3.2   | 2/4   | Modified bitumen roofing, two ply | mod bit;sbs
ROOF-INS      | 07 22 00 | SF  | ROF 1          | 0.025 | 0.05  | 6.0 | 2/4   | Roof insulation, polyiso, two layers to about 4 in | polyiso;roof insulation
ROOF-TAPER    | 07 22 00 | SF  | ROF 1          | 0.008  | 0     | 1.4   | 2/4   | Tapered insulation package, average per SF | tapered insulation;crickets
ROOF-COVER    | 07 22 00 | SF  | ROF 1          | 0.0125 | 0     | 1.35 | 2/4   | Cover board, 1/2 in | cover board
ROOF-METAL    | 07 41 13 | SF  | SHM .5 ROF .5  | 0.105 | 0.3   | 13 | 6/10  | Standing seam metal roof | standing seam
FLASH-SM      | 07 62 00 | LF  | SHM 1          | 0.12   | 0     | 7     | 1/3   | Sheet metal flashing and trim | flashing;counterflashing
COPING        | 07 71 13 | LF  | SHM 1          | 0.15   | 0     | 22    | 3/6   | Manufactured metal coping | coping
GUTTER        | 07 71 23 | LF  | SHM 1          | 0.1    | 0     | 9     | 1/3   | Gutter | gutters
DOWNSPOUT     | 07 71 23 | LF  | SHM 1          | 0.07   | 0     | 7     | 1/3   | Downspout | leader
ROOF-HATCH    | 07 72 33 | EA  | CAR 1          | 4      | 0     | 1650  | 3/6   | Roof hatch with ladder access | roof access hatch
ROOF-CURB     | 07 72 13 | EA  | ROF .5 CAR .5  | 3      | 0     | 650   | 2/5   | Equipment curb, flashed | curb
ROOF-WALK     | 07 72 00 | SF  | ROF 1          | 0.02   | 0     | 4.5   | 1/3   | Walkway pads | walk pads
ROOF-PEN      | 07 72 00 | EA  | ROF 1          | 0.75   | 0     | 45    | 0/2   | Pipe and conduit penetration flashing | pipe boot
FLASH-THRU    | 07 65 00 | LF  | BRK 1          | 0.06   | 0     | 3.5   | 0/2   | Through-wall flexible flashing | thru wall flashing
SFRM          | 07 81 00 | SF  | INS .7 LAB .3  | 0.012  | 0.15  | 1.1   | 1/2   | Sprayed fire-resistive material, per SF of steel surface | sprayed fireproofing
INTUMESCENT   | 07 81 23 | SF  | PNT 1          | 0.05   | 0.2   | 6     | 2/4   | Intumescent fire protection coating | intumescent
FIRESTOP-PEN  | 07 84 13 | EA  | INS 1          | 0.5    | 0     | 22    | 0/1   | Penetration firestop system | firestopping
FIRESTOP-JT   | 07 84 43 | LF  | INS 1          | 0.08   | 0     | 4.5   | 0/1   | Joint firestop system, head of wall | head of wall
SEAL-EXT      | 07 92 00 | LF  | PNT 1          | 0.05   | 0.05  | 1.2   | 0/1   | Exterior joint sealant with backer rod | caulking
EXP-JOINT     | 07 95 00 | LF  | CAR 1          | 0.4    | 0     | 65    | 4/8   | Architectural expansion joint cover | expansion joint cover
# ---------------------------------------------------------------- 08 openings
DOOR-OH-COIL  | 08 33 23 | EA  | CAR 1          | 16     | 0     | 4800  | 6/10  | Overhead coiling door, 10x10, manual | rolling door
DOOR-OH-SECT  | 08 36 13 | EA  | CAR 1          | 12     | 0     | 3200  | 4/8   | Sectional overhead door, 10x10 | overhead door
HW-ELEC       | 08 71 00 | EA  | CAR 1          | 3      | 0     | 950   | 4/8   | Electrified hardware adder per opening | electric strike;power transfer
ACCESS-PANEL  | 08 31 13 | EA  | CAR 1          | 1      | 0     | 180   | 1/3   | Access door and frame | access door
LOUVER        | 08 91 00 | SF  | SHM 1          | 0.4    | 0     | 55    | 4/8   | Exterior louver | louvers
DOOR-ALUM     | 08 41 13 | EA  | GLZ 1          | 8 | 0     | 3800 | 6/10  | Aluminum entrance door with hardware, single | entrance door
DOOR-AUTO     | 08 42 29 | EA  | GLZ 1          | 24     | 0     | 14000 | 8/14  | Automatic sliding entrance, bi-parting | auto door
CURTAIN-WALL  | 08 44 13 | SF  | GLZ 1          | 0.5 | 1.5   | 88 | 10/18 | Glazed aluminum curtain wall | curtainwall
WIN-ALUM      | 08 51 13 | SF  | GLZ 1          | 0.25 | 0     | 68 | 6/12  | Aluminum window | windows
WIN-VINYL     | 08 53 13 | EA  | CAR 1          | 1.25   | 0     | 360   | 3/6   | Vinyl window, 3x5 | vinyl window
GLASS-INT     | 08 81 00 | SF  | GLZ 1          | 0.12   | 0     | 22    | 2/4   | Interior glazing in frames | relite;sidelight glass
MIRROR        | 08 83 00 | SF  | GLZ 1          | 0.1    | 0     | 14    | 1/3   | Mirror glass | mirrors
SKYLIGHT      | 08 62 00 | EA  | GLZ .5 ROF .5  | 4      | 0     | 1100  | 4/8   | Unit skylight, curb mounted | skylights
# ---------------------------------------------------------------- 09 finishes
PART-SHAFT    | 09 21 16 | SF  | DRY 1          | 0.09   | 0     | 3.6   | 1/3   | Shaft wall, 2 hour | shaftwall
PART-FURR     | 09 22 16 | SF  | DRY 1          | 0.05   | 0     | 1.7   | 1/2   | Furring with one layer gypsum board | furring
GWB-L5        | 09 29 00 | SF  | DRY 1          | 0.012  | 0     | 0.12  | 0/1   | Level 5 finish upgrade | level 5
STUCCO        | 09 24 00 | SF  | DRY .6 LAB .4  | 0.14   | 0.2   | 2.6   | 1/2   | Portland cement plaster, three coat on lath | stucco
CLG-ACT-HI    | 09 51 13 | SF  | DRY 1          | 0.05   | 0     | 4.2   | 2/6   | Premium acoustical tile and grid | high nrc ceiling
CLG-LINEAR    | 09 54 23 | SF  | DRY 1          | 0.06   | 0     | 18    | 6/10  | Linear metal or wood specialty ceiling | linear ceiling;wood ceiling
CLG-CLOUD     | 09 51 00 | EA  | DRY 1          | 2      | 0     | 650   | 4/8   | Acoustical cloud, suspended | cloud
CLG-SEISMIC   | 09 51 13 | SF  | DRY 1          | 0.004  | 0     | 0.25  | 0/2   | Seismic bracing of suspended ceilings | seismic bracing
FLR-VCT       | 09 65 19 | SF  | FLR 1          | 0.012  | 0     | 1.6   | 1/3   | Vinyl composition tile | vct
FLR-SHEET     | 09 65 16 | SF  | FLR 1          | 0.02   | 0     | 3.8   | 2/4   | Resilient sheet flooring, heat welded | sheet vinyl
FLR-RUBBER    | 09 65 19 | SF  | FLR 1          | 0.02   | 0     | 6.5   | 3/6   | Rubber tile flooring | rubber floor
FLR-EPOXY     | 09 67 23 | SF  | FLR .5 PNT .5  | 0.07   | 0.2   | 8.0   | 1/3   | Resinous (epoxy) flooring | epoxy floor
FLR-WOOD      | 09 64 29 | SF  | FLR 1          | 0.04   | 0     | 7.5   | 2/4   | Wood strip or plank flooring | hardwood
FLR-BROADLOOM | 09 68 16 | SY  | FLR 1          | 0.15   | 0     | 32    | 2/6   | Broadloom carpet with pad | broadloom
FLR-PREP      | 03 54 16 | SF  | FLR 1          | 0.01   | 0.05  | 1.1   | 0/1   | Self-leveling underlayment, 1/8 to 1/4 in | floor leveling;slu
FLR-MOIST     | 09 05 61 | SF  | FLR 1          | 0.012  | 0     | 2.8   | 1/2   | Moisture vapor emission control coating | moisture mitigation
FLR-TRANS     | 09 65 13 | LF  | FLR 1          | 0.1    | 0     | 6     | 1/2   | Flooring transition strip | transition
STAIR-TREAD   | 09 65 13 | EA  | FLR 1          | 0.5    | 0     | 45    | 2/4   | Rubber stair tread and riser | treads
TILE-STONE    | 09 30 33 | SF  | FLR 1          | 0.12   | 0     | 16    | 3/8   | Stone tile | marble tile
TILE-WP       | 09 30 13 | SF  | FLR 1          | 0.015  | 0     | 2.2   | 1/2   | Waterproof membrane under tile | tile membrane
BASE-TILE     | 09 30 13 | LF  | FLR 1          | 0.12   | 0     | 6     | 1/3   | Tile base | cove base tile
FLR-ACCESS    | 09 69 00 | SF  | CAR 1          | 0.05   | 0     | 22    | 6/12  | Access flooring, 24 in panels on pedestals | raised floor
PNT-CLG       | 09 91 23 | SF  | PNT 1          | 0.014  | 0     | 0.22  | 0/1   | Ceiling painting, two coats | paint ceilings
PNT-EXT       | 09 91 13 | SF  | PNT 1          | 0.016  | 0.05  | 0.3   | 0/1   | Exterior painting, two coats | exterior paint
PNT-DOOR      | 09 91 23 | EA  | PNT 1          | 1.5    | 0     | 18    | 0/1   | Paint door and frame | paint doors
PNT-HP        | 09 96 00 | SF  | PNT 1          | 0.025  | 0     | 0.9   | 1/2   | High-performance coating on walls | epoxy paint
PNT-STEEL     | 09 96 00 | SF  | PNT 1          | 0.02   | 0.05  | 0.6   | 1/2   | Field painting of exposed steel | paint steel
WALLCOVER     | 09 72 00 | SF  | PNT 1          | 0.025  | 0     | 2.4   | 3/6   | Vinyl wall covering | wallpaper
ACOUSTIC-PANEL| 09 84 00 | SF  | CAR 1          | 0.08   | 0     | 14    | 3/6   | Fabric-wrapped acoustical wall panel | acoustic panel
# ---------------------------------------------------------------- 10 specialties
TOILET-PART   | 10 21 13 | EA  | CAR 1          | 4      | 0     | 950   | 4/8   | Toilet compartment, powder-coated steel | toilet partition
URINAL-SCREEN | 10 21 13 | EA  | CAR 1          | 1.5    | 0     | 320   | 4/8   | Urinal screen | privacy screen
LOCKER        | 10 51 13 | EA  | CAR 1          | 0.5    | 0     | 260   | 4/8   | Metal locker, per opening | lockers
SIGN-ROOM     | 10 14 23 | EA  | CAR 1          | 0.3    | 0     | 85    | 3/6   | Room identification sign | room sign
CORNER-GUARD  | 10 26 00 | LF  | CAR 1          | 0.12   | 0     | 14    | 2/4   | Corner guard | corner guards
WALL-RAIL     | 10 26 00 | LF  | CAR 1          | 0.15   | 0     | 28    | 2/4   | Crash rail or handrail wall protection | crash rail
MARKERBOARD   | 10 11 00 | EA  | CAR 1          | 2      | 0     | 650   | 2/4   | Markerboard or tackboard | whiteboard
CUBICLE-TRACK | 10 21 23 | LF  | CAR 1          | 0.25   | 0     | 22    | 2/4   | Cubicle curtain track with curtain | privacy curtain
FLAGPOLE      | 10 75 00 | EA  | CAR .5 LAB .5  | 10     | 150   | 3200  | 4/8   | Flagpole, 30 ft, with foundation | flag pole
SHELVING-STL  | 10 56 13 | LF  | CAR 1          | 0.3    | 0     | 85    | 2/4   | Metal storage shelving | storage shelving
OPER-PART     | 10 22 39 | LF  | CAR 1          | 2      | 0     | 900   | 8/14  | Operable panel partition, per LF of opening | operable wall
CANOPY        | 10 73 16 | SF  | IRS 1          | 0.15   | 1     | 45    | 6/10  | Prefabricated metal canopy | canopy
MAILBOX       | 10 55 00 | EA  | CAR 1          | 0.3    | 0     | 140   | 3/6   | Mailbox unit, per compartment | mailboxes
# ---------------------------------------------------------------- 11 equipment
APPL-RES      | 11 30 00 | EA  | CAR .6 PLU .2 ELE .2 | 4 | 0   | 4200  | 2/8   | Residential appliance set per unit | appliances
DOCK-LEVELER  | 11 13 19 | EA  | CAR .5 ELE .3 CEM .2 | 10 | 0  | 7500  | 6/10  | Dock leveler, hydraulic, pit type | leveler
DOCK-SEAL     | 11 13 19 | EA  | CAR 1          | 4      | 0     | 1800  | 4/8   | Dock seal or shelter | dock shelter
DOCK-BUMPER   | 11 13 19 | EA  | CAR 1          | 0.75   | 0     | 140   | 2/4   | Dock bumper | bumper
PROJ-SCREEN   | 11 52 13 | EA  | CAR .5 ELE .5  | 3      | 0     | 1400  | 3/6   | Projection screen, motorized | screen
FUME-HOOD     | 11 53 13 | EA  | CAR .4 SHM .3 PLU .15 ELE .15 | 16 | 0 | 11000 | 10/16 | Laboratory fume hood, 6 ft | fume hood
FS-ITEM       | 11 40 00 | EA  | CAR .4 PLU .3 ELE .3 | 6 | 0  | 6500  | 8/16  | Foodservice equipment item, average (quote required) | kitchen equipment
COMPACTOR     | 11 82 26 | EA  | CAR .5 ELE .5  | 12     | 200   | 28000 | 8/14  | Waste compactor | trash compactor
GYM-GOAL      | 11 66 23 | EA  | CAR 1          | 10     | 0     | 6500  | 6/10  | Basketball backstop, ceiling hung | backboard
# ---------------------------------------------------------------- 12 furnishings
BLINDS        | 12 21 13 | SF  | CAR 1          | 0.03   | 0     | 6     | 2/6   | Horizontal louver blinds | blinds
ROLLER-SHADE  | 12 24 13 | SF  | CAR 1          | 0.04   | 0     | 14    | 4/8   | Roller shades, manual | shades
ENT-MAT       | 12 48 13 | SF  | FLR 1          | 0.15   | 0     | 45    | 4/8   | Recessed entrance mat and frame | walk-off mat
LAB-CASEWORK  | 12 35 53 | LF  | CAR 1          | 1      | 0     | 650   | 10/16 | Laboratory casework, base and wall | lab casework
CTOP-QUARTZ   | 12 36 61 | SF  | CAR 1          | 0.18   | 0     | 65    | 3/6   | Quartz (simulated stone) countertop | quartz;engineered stone
SITE-BENCH    | 12 93 00 | EA  | LAB 1          | 2      | 0     | 1400  | 4/8   | Site bench, surface mounted | bench
BIKE-RACK     | 12 93 00 | EA  | LAB 1          | 1.5    | 0     | 650   | 3/6   | Bike rack | bicycle rack
TRASH-RECEP   | 12 93 00 | EA  | LAB 1          | 1      | 0     | 900   | 3/6   | Site trash receptacle | litter receptacle
FIXED-SEAT    | 12 61 00 | EA  | CAR 1          | 0.8    | 0     | 450   | 10/16 | Fixed audience seat | auditorium seating
# ---------------------------------------------------------------- 13 special construction
PEMB          | 13 34 19 | SF  | IRS .7 OPC .15 LAB .15 | 0.06 | 0.8 | 14 | 10/16 | Metal building system, erected shell, per SF of floor | pemb;pre-engineered building
PEMB-INSUL    | 13 34 19 | SF  | INS 1          | 0.01   | 0     | 1.1   | 4/8   | Metal building insulation system, per SF of roof and wall | pemb insulation
LEAD-GWB      | 13 49 00 | SF  | DRY 1          | 0.06   | 0     | 22    | 4/8   | Lead-lined gypsum board radiation shielding | lead lining
CLEANROOM     | 13 21 13 | SF  | CAR .5 SHM .3 ELE .2 | 0.4 | 0  | 120   | 10/16 | Modular clean room, per SF of floor | clean room
POOL          | 13 11 00 | SF  | CEM .4 LAB .3 PLU .3 | 1.2 | 5  | 70    | 4/10  | Swimming pool shell and equipment, per SF of water | swimming pool
# ---------------------------------------------------------------- 14 conveying
ELEV-HYD      | 14 24 23 | EA  | ELV 1          | 380    | 0     | 68000 | 16/24 | Hydraulic passenger elevator, 2 stops | hydraulic elevator
ELEV-FREIGHT  | 14 24 13 | EA  | ELV 1          | 450    | 0     | 95000 | 18/26 | Hydraulic freight elevator, 2 stops | freight elevator
ELEV-TRACTION | 14 21 23 | EA  | ELV 1          | 650    | 0     | 135000| 18/28 | Traction passenger elevator (machine-room-less), 4 stops | mrl;traction elevator
ELEV-STOP     | 14 20 00 | EA  | ELV 1          | 60     | 0     | 9000  | 16/24 | Added elevator stop | additional stop
ESCALATOR     | 14 31 00 | EA  | ELV 1          | 900    | 2000  | 240000| 24/40 | Escalator, one rise | escalator
WC-LIFT       | 14 42 00 | EA  | ELV 1          | 60     | 0     | 22000 | 10/16 | Wheelchair or platform lift | platform lift
DUMBWAITER    | 14 10 00 | EA  | ELV 1          | 120    | 0     | 26000 | 12/20 | Dumbwaiter | dumbwaiter
ELEV-CAB      | 14 27 13 | EA  | CAR 1          | 24     | 0     | 9000  | 8/14  | Custom elevator cab finishes | cab interior
# ---------------------------------------------------------------- 21 fire suppression
FP-MAIN       | 21 13 13 | LF  | PLU 1          | 0.35   | 0     | 24    | 1/3   | Sprinkler main, 4 in, with hangers | sprinkler main
FP-RISER      | 21 13 13 | EA  | PLU 1          | 24     | 0     | 4800  | 3/6   | Sprinkler riser with alarm valve, flow and tamper | riser
FP-FDC        | 21 11 19 | EA  | PLU 1          | 8      | 0     | 1500  | 2/4   | Fire department connection | fdc;siamese
FP-BFP        | 21 11 00 | EA  | PLU 1          | 12     | 0     | 6500  | 3/6   | Fire service backflow preventer, 4 in | double check
FP-PUMP       | 21 31 13 | EA  | PLU .7 ELE .3  | 120    | 500   | 65000 | 16/26 | Electric fire pump with controller | fire pump
FP-HOSE-VALVE | 21 12 00 | EA  | PLU 1          | 8      | 0     | 900   | 2/4   | Standpipe hose valve, per outlet | standpipe
FP-DRY-VALVE  | 21 13 16 | EA  | PLU 1          | 20     | 0     | 7500  | 4/8   | Dry-pipe valve with air compressor | dry system
FP-DESIGN     | 21 05 00 | SF  | -              | 0      | 0     | 0.12  | 2/4   | Sprinkler design, hydraulic calculations and permit | hydraulic calcs
# ---------------------------------------------------------------- 22 plumbing
PL-URINAL     | 22 42 13 | EA  | PLU 1          | 4.5    | 0     | 750   | 2/6   | Urinal with flush valve | urinal
PL-SINK       | 22 42 16 | EA  | PLU 1          | 4.5    | 0     | 650   | 2/6   | Sink with faucet | sink
PL-SHOWER     | 22 42 23 | EA  | PLU 1          | 10     | 0     | 1400  | 2/6   | Shower with valve | shower
PL-DF         | 22 47 13 | EA  | PLU 1          | 5      | 0     | 2200  | 3/8   | Drinking fountain with bottle filler | bottle filler;ewc
PL-FD         | 22 13 19 | EA  | PLU 1          | 3      | 0     | 320   | 1/3   | Floor drain | floor drains
PL-RD         | 22 14 26 | EA  | PLU 1          | 5      | 0     | 650   | 2/4   | Roof drain with overflow | roof drains
PL-CO         | 22 13 19 | EA  | PLU 1          | 1.5    | 0     | 120   | 1/2   | Cleanout | cleanouts
PL-HB         | 22 11 19 | EA  | PLU 1          | 1.5    | 0     | 140   | 1/2   | Hose bibb or wall hydrant | wall hydrant
PL-BFP        | 22 11 19 | EA  | PLU 1          | 6      | 0     | 1600  | 2/4   | Domestic backflow preventer, 2 in | rpz
PL-GAS        | 23 11 23 | LF  | PLU 1          | 0.3    | 0     | 12    | 1/2   | Natural gas piping, 1 in average | gas pipe
PL-STORM      | 22 14 13 | LF  | PLU 1          | 0.4    | 0     | 18    | 1/2   | Storm drainage piping, 4-6 in | rain leader
PL-INSUL      | 22 07 19 | LF  | INS 1          | 0.06   | 0     | 3.5   | 1/2   | Plumbing piping insulation | pipe insulation
PL-GREASE     | 22 13 23 | EA  | PLU .6 LAB .2 OPE .2 | 24 | 400 | 6500 | 4/8 | Grease interceptor, in ground | grease trap
PL-WH-COMM    | 22 34 36 | EA  | PLU 1          | 16     | 0     | 9000  | 4/8   | Commercial gas water heater, 100 gal | water heater
PL-SUMP       | 22 14 29 | EA  | PLU .7 ELE .3  | 8      | 0     | 1800  | 2/4   | Sump or ejector pump | ejector pump
# ---------------------------------------------------------------- 23 HVAC
HV-SPLIT      | 23 81 26 | TON | SHM .5 PLU .3 ELE .2 | 10 | 0  | 1700  | 4/10  | Split-system air conditioning, per ton | split system
HV-MINISPLIT  | 23 81 26 | EA  | SHM .5 PLU .3 ELE .2 | 10 | 0  | 2600  | 3/8   | Ductless mini-split, one zone | mini split
HV-VAV        | 23 36 00 | EA  | SHM 1          | 4      | 0     | 1400  | 4/8   | VAV terminal box | vav box
HV-AHU        | 23 73 13 | CFM | SHM .6 PLU .2 ELE .2 | 0.004 | 0.1 | 6 | 12/24 | Air-handling unit, per CFM | ahu
HV-UH         | 23 82 39 | EA  | SHM .5 PLU .5  | 4      | 0     | 1100  | 2/4   | Unit heater | unit heaters
HV-GRILLE     | 23 37 13 | EA  | SHM 1          | 1      | 0     | 90    | 1/3   | Return or exhaust grille | return grille
HV-DUCT-INS   | 23 07 13 | SF  | INS 1          | 0.03   | 0     | 1.5   | 1/2   | Duct insulation wrap | duct wrap
HV-PIPE       | 23 21 13 | LF  | PLU 1          | 0.4    | 0     | 22    | 2/4   | Hydronic piping, 2 in average, insulated | hydronic
HV-BOILER     | 23 52 16 | MBH | PLU 1          | 0.15   | 0     | 45    | 8/14  | Condensing boiler, per MBH | boiler
HV-CHILLER    | 23 64 23 | TON | PLU .6 ELE .2 OPC .2 | 3 | 30  | 900   | 16/30 | Air-cooled chiller, per ton | chiller
HV-ERV        | 23 72 23 | EA  | SHM .6 ELE .2 PLU .2 | 24 | 200 | 14000 | 10/16 | Energy recovery unit | erv
HV-TAB        | 23 05 93 | EA  | SHM 1          | 1      | 0     | 0     | 0/0   | Testing, adjusting and balancing, per outlet or unit | tab;balancing
HV-REFRIG     | 23 23 00 | LF  | PLU 1          | 0.25   | 0     | 12    | 1/2   | Refrigerant piping, insulated | line set
HV-HOOD       | 23 38 13 | LF  | SHM 1          | 4      | 0     | 1100  | 6/10  | Commercial kitchen hood | kitchen hood
HV-CRAC       | 23 81 23 | TON | SHM .4 PLU .4 ELE .2 | 6 | 0   | 2400  | 12/20 | Computer-room air conditioner, per ton | crac;crah
# ---------------------------------------------------------------- 25 integrated automation
BAS-POINT     | 25 50 00 | EA  | ELE 1          | 6      | 0     | 250   | 2/4   | Control point, wired and terminated | points
BAS-CTRL      | 25 14 00 | EA  | ELE 1          | 16     | 0     | 2800  | 4/8   | Local control unit | controller
BAS-HEAD      | 25 11 19 | EA  | ELE 1          | 40     | 0     | 12000 | 4/8   | Operator workstation and front end | front end;head end
BAS-SENSOR    | 25 36 00 | EA  | ELE 1          | 2      | 0     | 180   | 1/3   | Space sensor | thermostat
BAS-PROG      | 25 05 00 | HR  | ELE 1          | 1      | 0     | 0     | 0/0   | Programming, graphics and commissioning support | programming
# ---------------------------------------------------------------- 26 electrical
EL-SWITCH     | 26 27 26 | EA  | ELE 1          | 0.9    | 0     | 45    | 0/2   | Switch with box and branch wiring | switches
EL-OCC        | 26 09 23 | EA  | ELE 1          | 1      | 0     | 110   | 1/3   | Occupancy sensor | occ sensor
EL-EMT        | 26 05 33 | LF  | ELE 1          | 0.09   | 0     | 2.6   | 0/2   | EMT 3/4 in with wire | conduit
EL-FEEDER     | 26 05 19 | LF  | ELE 1          | 0.13   | 0     | 14    | 1/3   | Feeder, about 100 A, conduit and wire | feeder
EL-SWBD       | 26 24 13 | AMP | ELE 1          | 0.04   | 0     | 22    | 16/30 | Switchboard, per amp | switchboard;msb
EL-DISC       | 26 28 16 | EA  | ELE 1          | 3      | 0     | 450   | 2/6   | Disconnect switch | disconnect
EL-EQUIP-CONN | 26 05 19 | EA  | ELE 1          | 2      | 0     | 120   | 0/2   | Equipment connection | motor connection
EL-GEN        | 26 32 13 | KW  | ELE .6 OPC .2 LAB .2 | 0.25 | 5 | 380 | 20/40 | Diesel generator with enclosure, per kW | generator
EL-ATS        | 26 36 23 | AMP | ELE 1          | 0.04   | 0     | 22    | 12/24 | Automatic transfer switch, per amp | ats
EL-GROUND     | 26 05 26 | EA  | ELE 1          | 14     | 0     | 700   | 1/2   | Grounding electrode system | grounding
LT-POLE       | 26 56 13 | EA  | ELE .6 OPE .2 LAB .2 | 10 | 150 | 2200 | 6/10 | Site light pole with fixture and base | pole light;site lighting
LT-LINEAR     | 26 51 00 | LF  | ELE 1          | 0.35   | 0     | 55    | 4/8   | Linear LED fixture, pendant | linear light
EL-UPS        | 26 33 53 | KVA | ELE 1          | 0.5    | 0     | 450   | 12/20 | Static UPS, per kVA | ups
EL-BUSWAY     | 26 25 00 | LF  | ELE 1          | 0.6    | 0     | 320   | 10/16 | Busway | bus duct
EL-TEMP       | 01 51 13 | MO  | ELE 1          | 8      | 0     | 900   | 1/2   | Temporary power and lighting, per month | temp power
EL-TRAY       | 26 05 36 | LF  | ELE 1          | 0.25   | 0     | 28    | 3/6   | Cable tray, 12 in ladder | cable tray
# ---------------------------------------------------------------- 27 communications
DATA-WAP      | 27 15 13 | EA  | ELE 1          | 2      | 0     | 650   | 2/4   | Wireless access point with cable | wap
DATA-RACK     | 27 11 16 | EA  | ELE 1          | 12     | 0     | 2800  | 3/6   | Equipment rack with patch panels and managers | rack
DATA-FIBER    | 27 13 23 | LF  | ELE 1          | 0.03   | 0     | 3.5   | 2/4   | Fiber backbone cable in innerduct | fiber
DATA-COPPER   | 27 13 13 | LF  | ELE 1          | 0.04   | 0     | 4.5   | 2/4   | Copper backbone cable | copper backbone
DATA-JHOOK    | 27 05 28 | LF  | ELE 1          | 0.03   | 0     | 0.9   | 0/2   | J-hook pathway | j-hooks
AV-DISPLAY    | 27 41 16 | EA  | ELE 1          | 6      | 0     | 2400  | 3/6   | Display with mount and connections | tv;display
PA-SPEAKER    | 27 51 16 | EA  | ELE 1          | 1.5    | 0     | 160   | 2/4   | Paging speaker with cable | paging
# ---------------------------------------------------------------- 28 electronic safety and security
FA-PANEL      | 28 46 21 | EA  | ELE 1          | 24     | 0     | 10000 | 4/8   | Fire alarm control panel | facp
FA-NAC        | 28 46 21 | EA  | ELE 1          | 6      | 0     | 1100  | 3/6   | Notification power booster panel | nac panel
ACCESS-DOOR   | 28 13 00 | EA  | ELE 1          | 10     | 0     | 2400  | 3/6   | Card access door: reader, lock power and cable | card reader
CCTV-CAM      | 28 21 13 | EA  | ELE 1          | 4      | 0     | 850   | 2/4   | IP camera with cable | camera
INTRUSION     | 28 31 00 | EA  | ELE 1          | 1.5    | 0     | 120   | 1/3   | Intrusion detection device | motion detector;door contact
# ---------------------------------------------------------------- 31 earthwork
GRADE-FINE    | 31 22 19 | SF  | OPE .6 LAB .4  | 0.002  | 0.06  | 0     | 0/0   | Fine grading | finish grading
STRIP-TOPSOIL | 31 14 13 | CY  | OPE 1          | 0.03   | 2.8   | 0     | 0/0   | Topsoil stripping and stockpiling | strip topsoil
ROCK-EXC      | 31 23 16 | CY  | OPE .5 LAB .3 TMS .2 | 0.25 | 55 | 4  | 0/0   | Rock removal by hammer | rock;ledge
SUBGRADE-STAB | 31 32 00 | SY  | OPE .6 LAB .4  | 0.02   | 1.5   | 2.8   | 0/1   | Subgrade stabilization, lime or cement | lime stabilization
IMPORT-FILL   | 31 23 23 | CY  | TMS .6 OPE .4  | 0.08   | 4     | 18    | 0/1   | Common borrow imported and placed | import;borrow
# ---------------------------------------------------------------- 31 dewatering, support, foundations, erosion
WELLPOINT     | 31 23 19 | LF  | LAB .5 OPE .5  | 0.4    | 6     | 18    | 1/2   | Wellpoint header, installed and removed | wellpoints
DEWATER-SUMP  | 31 23 19 | EA  | LAB .5 OPE .5  | 8      | 150   | 600   | 0/1   | Sump with pump, installed | sump pump
DEWATER-TREAT | 31 23 19 | DAY | -              | 0      | 0     | 280   | 1/2   | Discharge treatment (settling tank), per day | frac tank
SHEET-PILE    | 31 41 16 | SF  | PDR .6 OPE .2 LAB .2 | 0.06 | 6 | 22   | 4/8   | Steel sheet piling, driven and pulled | sheeting
SOLDIER-LAG   | 31 41 00 | SF  | PDR .4 LAB .4 OPE .2 | 0.12 | 8 | 18   | 2/4   | Soldier piles and lagging | soldier beam
TIEBACK       | 31 51 00 | EA  | PDR .5 LAB .3 OPE .2 | 10 | 450 | 900   | 2/4   | Tieback anchor, tested | tiebacks
TRENCH-BOX    | 31 41 00 | DAY | -              | 0      | 0     | 180   | 0/1   | Trench box rental, per day | trench shield
AUGERCAST     | 31 63 00 | LF  | PDR .5 OPE .3 LAB .2 | 0.12 | 14 | 22   | 2/4   | Auger-cast pile, 16 in | augercast;acip
DRILLED-SHAFT | 31 63 29 | LF  | OPE .4 LAB .3 IRW .3 | 0.35 | 45 | 75   | 2/4   | Drilled shaft, 30 in, with cage and concrete | caisson
HELICAL       | 31 63 26 | EA  | OPE .5 LAB .5  | 3      | 120   | 650   | 2/4   | Helical pile | helical pier
MICROPILE     | 31 63 00 | EA  | PDR .5 OPE .3 LAB .2 | 14 | 900 | 1400 | 3/6   | Micropile | mini pile
PILE-MOB      | 31 62 00 | EA  | OPE 1          | 16     | 8000  | 0     | 1/3   | Pile rig mobilization and demobilization | mobilization
PILE-TEST     | 31 62 00 | EA  | -              | 0      | 0     | 25000 | 2/4   | Pile load test | load test
PILE-CUTOFF   | 31 62 00 | EA  | LAB 1          | 1      | 15    | 0     | 0/0   | Pile cutoff | cut off
ESC-INLET     | 31 25 00 | EA  | LAB 1          | 1      | 0     | 85    | 0/1   | Inlet protection | inlet filter
ESC-ENTRANCE  | 31 25 00 | EA  | OPE .5 LAB .5  | 8      | 400   | 1800  | 0/1   | Stabilized construction entrance | construction entrance
ESC-BLANKET   | 31 25 00 | SY  | LAB 1          | 0.03   | 0     | 2.4   | 0/1   | Erosion control blanket | blanket;matting
ESC-WATTLE    | 31 25 00 | LF  | LAB 1          | 0.04   | 0     | 3.2   | 0/1   | Fiber roll or wattle | wattles;straw wattle
ESC-SEED      | 31 25 00 | SF  | LAB .5 OPE .5  | 0.0008 | 0.01  | 0.04  | 0/1   | Temporary seeding | temporary stabilization
ESC-INSPECT   | 31 25 00 | WK  | -              | 0      | 0     | 250   | 0/0   | Stormwater inspection and reporting, per week | swppp inspection
# ---------------------------------------------------------------- 32 exterior improvements
PAVE-BASE     | 32 11 23 | SF  | OPE .6 LAB .4  | 0.004  | 0.15  | 1.1   | 0/1   | Aggregate base course, 8 in | stone base;dga base
PAVE-MILL     | 32 01 16 | SF  | OPE .6 LAB .4  | 0.002  | 0.4   | 0.05  | 0/1   | Cold milling of asphalt, 2 in | milling
PAVE-OVERLAY  | 32 12 16 | SF  | OPE .5 LAB .5  | 0.003  | 0.2   | 1.05  | 0/1   | Asphalt overlay, 2 in | overlay
PAVE-CONC     | 32 13 13 | SF  | CEM .5 LAB .3 OPE .2 | 0.03 | 0.25 | 6.5 | 0/1  | Concrete paving, 6 in, on base | concrete paving
STRIPE-LINE   | 32 17 23 | LF  | LAB 1          | 0.004  | 0.08  | 0.12  | 0/1   | Pavement marking line, 4 in paint | striping
STRIPE-STALL  | 32 17 23 | EA  | LAB 1          | 0.25   | 0.8   | 2.5   | 0/1   | Parking stall striping | stall
WHEEL-STOP    | 32 17 13 | EA  | LAB 1          | 0.5    | 0     | 55    | 1/2   | Precast wheel stop | car stop
ADA-RAMP      | 32 13 13 | EA  | CEM .5 LAB .3 CAR .2 | 10 | 50 | 750  | 0/1   | Concrete curb ramp | curb ramp
DET-WARN      | 32 17 26 | SF  | CEM 1          | 0.15   | 0     | 28    | 2/4   | Detectable warning surface | truncated domes
PAVERS        | 32 14 13 | SF  | LAB .6 OPE .2 BRK .2 | 0.08 | 0.3 | 6.5 | 2/4  | Concrete unit pavers on base | pavers
CLAY-PAVER    | 32 14 16 | EA  | BRK .5 LAB .4 OPE .1 | 0.02 | 0.03 | 1.05 | 2/4 | Clay brick paver set in sand, with joint sand and compaction, per paver | brick pavers;clay pavers
PAVER-SAND    | 32 14 16 | CY  | LAB .7 OPE .3  | 0.6    | 6     | 48    | 0/1   | Concrete sand setting bed for pavers, screeded | bedding sand;setting bed
PAVER-EDGE    | 32 14 16 | LF  | LAB 1          | 0.04   | 0     | 2.8   | 0/1   | Paver edge restraint, spiked plastic or metal | edge restraint
SIGN-SITE     | 10 14 53 | EA  | LAB 1          | 1      | 0     | 220   | 2/4   | Traffic or parking sign on post | parking sign
GATE-SWING    | 32 31 13 | EA  | LAB 1          | 4      | 0     | 900   | 2/4   | Chain link swing gate | gate
GATE-SLIDE    | 32 31 13 | EA  | LAB .6 ELE .4  | 16     | 200   | 9500  | 6/10  | Cantilever slide gate with operator | slide gate
FENCE-ORN     | 32 31 19 | LF  | LAB .5 IRS .5  | 0.25   | 0     | 48    | 4/8   | Ornamental metal fence | ornamental fence
FENCE-WOOD    | 32 31 29 | LF  | CAR 1          | 0.3    | 0     | 26    | 1/2   | Wood fence | privacy fence
FENCE-TEMP    | 01 56 26 | LF  | LAB 1          | 0.03   | 0     | 3.2   | 0/1   | Temporary construction fence | temp fence
SOD           | 32 92 23 | SF  | LAB 1          | 0.008  | 0.02  | 0.55  | 0/1   | Sod | sodding
TREE-PLANT    | 32 93 43 | EA  | LAB .7 OPE .3  | 3      | 60    | 380   | 2/6   | Tree, 2.5 in caliper, planted | trees
SHRUB         | 32 93 33 | EA  | LAB 1          | 0.5    | 0     | 45    | 2/6   | Shrub, 5 gal | shrubs
MULCH         | 32 91 13 | SF  | LAB 1          | 0.004  | 0     | 0.35  | 0/1   | Mulch, 3 in | mulch
IRRIGATION    | 32 84 00 | SF  | PLU .4 LAB .6  | 0.012  | 0.03  | 0.65  | 2/4   | Irrigation system, per SF covered | irrigation
EDGING        | 32 94 13 | LF  | LAB 1          | 0.04   | 0     | 3     | 1/2   | Landscape edging | edging
PLANT-MAINT   | 32 01 90 | MO  | LAB 1          | 16     | 100   | 200   | 0/0   | Plant establishment and maintenance, per month | maintenance period
GABION        | 31 36 00 | CY  | LAB .6 OPE .4  | 1.5    | 20    | 95    | 2/4   | Gabion baskets, filled | gabions
# ---------------------------------------------------------------- 33 utilities
WATER-DI      | 33 14 16 | LF  | PLU .4 LAB .3 OPE .3 | 0.25 | 6 | 42   | 2/6   | Ductile iron water main, 8 in (trench separate) | water main
WATER-PVC     | 33 14 16 | LF  | PLU .4 LAB .3 OPE .3 | 0.18 | 4 | 18   | 1/3   | PVC water main, 6 in (trench separate) | c900
WATER-SVC     | 33 14 17 | LF  | PLU .5 LAB .5  | 0.15   | 1.5   | 9     | 1/2   | Water service, 2 in | water service
HYDRANT       | 33 14 19 | EA  | PLU .4 LAB .3 OPE .3 | 10 | 250 | 4200 | 3/6   | Fire hydrant assembly with valve | hydrant
VALVE-GATE    | 33 14 19 | EA  | PLU .4 LAB .3 OPE .3 | 5 | 100 | 2200  | 2/4   | Gate valve and box, 8 in | gate valve
WATER-TAP     | 33 14 19 | EA  | PLU .5 LAB .3 OPE .2 | 12 | 400 | 3200  | 2/6   | Wet tap on existing main | tapping sleeve
SAN-PVC       | 33 31 11 | LF  | LAB .4 OPE .4 PLU .2 | 0.2 | 5 | 16    | 1/3   | Sanitary sewer, 8 in PVC (trench separate) | sewer main
SAN-LATERAL   | 33 31 11 | LF  | LAB .5 OPE .3 PLU .2 | 0.15 | 3 | 11    | 1/2   | Sanitary lateral, 6 in | lateral
MANHOLE       | 33 05 61 | EA  | LAB .4 OPE .4 CEM .2 | 14 | 600 | 3600  | 3/6   | Precast manhole, 4 ft, to 6 ft deep | manholes
MANHOLE-VF    | 33 05 61 | VLF | LAB .4 OPE .4 CEM .2 | 1.2 | 60 | 380   | 3/6   | Manhole depth over 6 ft, per vertical foot | extra depth
STORM-18      | 33 41 00 | LF  | LAB .5 OPE .5  | 0.3    | 9     | 38    | 1/3   | Storm pipe, 18 in | 18 inch storm
STORM-24      | 33 41 00 | LF  | LAB .5 OPE .5  | 0.38   | 12    | 55    | 1/3   | Storm pipe, 24 in | 24 inch storm
STORM-FES     | 33 42 13 | EA  | LAB .5 OPE .5  | 6      | 200   | 1400  | 2/4   | Flared end section or headwall | end section;headwall
GAS-SVC       | 33 51 00 | LF  | PLU .5 LAB .5  | 0.1    | 2     | 8     | 2/6   | Gas service line | gas line
DUCTBANK      | 33 71 19 | LF  | ELE .5 LAB .3 OPE .2 | 0.35 | 5 | 38  | 2/4   | Electrical duct bank, four 4 in conduits, encased | duct bank
COMM-DUCT     | 33 82 00 | LF  | ELE .4 LAB .4 OPE .2 | 0.15 | 3 | 9   | 1/3   | Communications conduits underground, two 4 in | telecom duct
UTIL-FEES     | 33 05 00 | EA  | -              | 0      | 0     | 5000  | 4/12  | Utility tap, meter and inspection fees (allowance) | tap fee;impact fee
# ---------------------------------------------------------------- 34 transportation
GUARDRAIL     | 34 71 13 | LF  | LAB .6 OPE .4  | 0.2    | 4     | 28    | 2/4   | Steel beam guardrail | w-beam
GUARDRAIL-END | 34 71 13 | EA  | LAB .6 OPE .4  | 6      | 150   | 2800  | 3/6   | Guardrail end terminal | end treatment
SIGN-TRAFFIC  | 34 41 00 | EA  | LAB 1          | 1.5    | 50    | 280   | 2/4   | Roadway sign on post | road sign
SIGNAL        | 34 41 13 | EA  | ELE .6 OPE .2 LAB .2 | 600 | 15000 | 180000 | 20/36 | Traffic signal, four-leg intersection | traffic signal
RAIL-TRACK    | 34 11 00 | TF  | LAB .6 OPE .4  | 0.6    | 25    | 120   | 6/12  | Railroad track on ties and ballast, per track foot | track
MOT           | 01 55 26 | DAY | LAB 1          | 16     | 250   | 150   | 0/0   | Maintenance of traffic: flaggers and devices, per day | traffic control;flagging
STRIPE-THERMO | 32 17 23 | LF  | LAB 1          | 0.006  | 0.3   | 0.6   | 0/1   | Thermoplastic pavement marking | thermoplastic
# ---------------------------------------------------------------- 35 waterway and marine
BULKHEAD      | 35 31 00 | SF  | PDR .6 OPE .2 LAB .2 | 0.09 | 10 | 32  | 4/8   | Steel sheet bulkhead with cap and anchors | seawall
RIPRAP        | 35 31 19 | TON | OPE .6 LAB .4  | 0.15   | 12    | 55    | 1/3   | Stone riprap revetment | rip rap;armor stone
DOCK          | 35 51 00 | SF  | PDR .5 CAR .5  | 0.25   | 8     | 38    | 4/8   | Dock or pier deck on piles | pier;wharf
FENDER        | 35 59 13 | EA  | PDR .6 OPE .4  | 8      | 600   | 2800  | 4/10  | Marine fender | fenders
DREDGE        | 35 20 00 | CY  | OPE .7 LAB .3  | 0.05   | 18    | 6     | 2/6   | Dredging with disposal | dredge
MARINE-MOB    | 35 20 00 | EA  | OPE 1          | 40     | 25000 | 0     | 2/6   | Floating plant mobilization and demobilization | barge mobilization
"""


def rows(text=None):
    out = []
    for line in (ROWS if text is None else text).splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        f = [x.strip() for x in line.split("|")]
        assert len(f) == 10, line
        code, csi, unit, crew, hrs, equip, mat, lead, desc, al = f
        cr = []
        if crew != "-":
            t = crew.split()
            cr = [(t[i], float(t[i + 1])) for i in range(0, len(t), 2)]
            assert abs(sum(s for _, s in cr) - 1) < 1e-9, code
        p50, p90 = (float(x) for x in lead.split("/"))
        out.append({"code": code, "csi": csi, "unit": unit, "crew": cr, "hours": float(hrs), "other": float(equip),
                    "mat": float(mat), "lead_p50": p50, "lead_p90": p90, "desc": desc,
                    "aliases": [a.strip() for a in al.split(";") if a.strip()]})
    return out
