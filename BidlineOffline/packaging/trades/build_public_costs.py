"""What published estimates of public jobs carry for each trade, per square foot of building -> app/data/public_costs.json.

Each job is one published estimate (or, for houses, one national builders' survey): what was built, where, how big, when it was
estimated and how far the design was. A row is one amount of that estimate and the BidLine trades it covers: an estimate that
gives one figure for electrical, data and security has one row for the three. Amounts are what the estimate gives for the
trade before the general contractor's own costs, fee, contingency and price increases. Site work, demolition and the general
contractor's costs are left out, because they follow the lot and not the building. Nothing is moved to another year or place.

A row is trades: amount, in dollars per square foot, or in dollars when the job says so ("dollars": True).
Run from anywhere:  python packaging/trades/build_public_costs.py
"""
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CONC, OPEN, HVAC = "03-concrete 03-precast", "08-openings 08-glazing", "23-hvac 25-automation"
WOOD = "06-wood 12-furnishings"
ENV = "07-waterproofing 07-insulation 07-cladding 07-roofing 07-fireproofing 07-sealants"
FIN = "09-drywall 09-ceilings 09-flooring 09-painting 09-finishes"
SURFACE = "09-ceilings 09-flooring 09-painting 09-finishes"      # finishes on the floors, walls and ceilings, without the partitions
ELEC = "26-electrical 27-communications 28-security"
FURN, EQ, LIFT, SPEC, FIRE, PLUMB, STEEL = "12-furnishings", "11-equipment", "14-conveying", "10-specialties", "21-fire", "22-plumbing", "05-metals"

JOBS = [
    dict(name="Average new single-family house", place="United States", types=["house"], sf=2647, date="2024", stage="builders' survey, about 41 builders", survey=True, dollars=True,
         url="https://nahb.org/-/media/AB4EFC742624475A97A0A62189986FF8.ashx", source="National Association of Home Builders, construction cost survey 2024",
         rows={"03-concrete 31-earthwork": 43002, WOOD: 49763 + 12903 + 6513 + 12920 + 19056, "07-insulation": 6992, "07-roofing": 16732, "07-cladding": 24450, "09-drywall": 13962, "09-painting": 11150,
               "09-flooring": 15388, "22-plumbing": 27180 + 7922, "26-electrical": 27383 + 5392, "23-hvac": 26938, EQ: 7499, "32-landscape": 9269}),
    dict(name="Carrington Manor Apartments, 64 units", place="South Carolina", types=["multifamily"], sf=72000, date="2023", stage="developer's revised budget",
         url="https://www.schousing.sc.gov/sites/schousing/files/Documents/Development/LIHTC/Cumming%20Group%20Reports/Carrington-Manor.pdf", source="SC Housing cost review",
         rows={"03-concrete 32-paving": 6.86, "04-masonry": 6.66, STEEL: 3.12, WOOD: 44.02 + 8.27, "07-insulation": 3.49, "09-flooring": 3.74, "07-cladding": 5.98, "07-roofing": 0.99, "08-openings": 2.06, "08-glazing": 2.28,
               "09-drywall": 8.98, FIRE: 3.00, PLUMB: 16.41, "26-electrical": 19.66, "23-hvac": 19.88, "09-painting": 5.50}),
    dict(name="Magnolia Branch Apartments, 165 units", place="South Carolina", types=["multifamily"], sf=203574, date="2023", stage="developer's revised budget", dollars=True,
         url="https://www.schousing.sc.gov/sites/schousing/files/Documents/Development/LIHTC/Cumming%20Group%20Reports/Magnolia-Branch.pdf", source="SC Housing cost review",
         rows={"03-concrete 32-paving": 2350001, "04-masonry": 1619241, STEEL: 1101071, WOOD: 6696872 + 1744427, "07-insulation": 523865, "09-flooring": 675280 + 458844, "07-cladding": 1772175, "07-roofing": 810698,
               "08-openings": 248982, "08-glazing": 768321, "09-drywall": 1681682, PLUMB: 2672647, "26-electrical": 2683521, "23-hvac": 1990776, "09-painting": 1254507}),
    dict(name="Park at Hanahan Apartments, 72 units", place="South Carolina", types=["multifamily"], sf=85197, date="2023", stage="developer's revised budget", dollars=True,
         url="https://www.schousing.sc.gov/sites/schousing/files/Documents/Development/LIHTC/Cumming%20Group%20Reports/Park-at-Hanahan.pdf", source="SC Housing cost review",
         rows={"03-concrete 32-paving": 920600, "04-masonry": 274626, STEEL: 110000, WOOD: 2917945 + 459630, "07-insulation": 102677, "09-flooring": 55328 + 174250 + 6169, "07-cladding": 412062, "07-roofing": 87848,
               "08-openings": 497381, "08-glazing": 121961, "09-drywall": 860044, PLUMB: 876000, "26-electrical": 1337790, "23-hvac": 781662, "09-painting": 321088}),
    dict(name="City hall, new", place="Snohomish, Washington", types=["office"], sf=41500, date="January 2025", stage="schematic design",
         url="https://snohomishwa.gov/DocumentCenter/View/9676/City-Services-Schematic-Design-Cost-Estimate-Jan-21-2025-PDF", source="City of Snohomish, City Services estimate",
         rows={"07-roofing": 20.47, SURFACE: 40.93, LIFT: 10.12, PLUMB: 17.00, HVAC: 85.00, FIRE: 7.00, ELEC: 82.17, EQ: 2.65, FURN: 7.70}),
    dict(name="Office and mixed-use buildings over parking, new", place="Portsmouth, New Hampshire", types=["office"], sf=87445, date="January 2023", stage="50% schematic design",
         url="https://portsmouthnh.gov/sites/default/files/2023-04/Cumming_Group-Construction_Cost_Estimates-McIntyre_Project_1-31-23.pdf", source="City of Portsmouth, McIntyre project estimate",
         rows={CONC: 27.7, "04-masonry": 17.8, STEEL: 47.9 + 15.5, "06-wood": 2.8 + 5.0, "07-roofing 07-waterproofing": 8.2, "07-fireproofing 07-sealants": 4.6, "08-openings": 3.3 + 0.9, "08-glazing": 5.4 + 0.5 + 8.4,
               "09-drywall": 19.9, "09-flooring": 3.1 + 6.4, "09-ceilings": 4.1, "09-painting": 5.0, SPEC: 1.9, EQ: 2.4, FURN: 0.9, LIFT: 11.7, FIRE: 6.8, PLUMB: 40.5, HVAC: 50.0 + 8.0, "26-electrical": 55.4,
               "27-communications": 2.0, "28-security": 6.0}),
    dict(name="Federal office building made over for new use", place="Portsmouth, New Hampshire", types=["interior"], sf=80676, date="January 2023", stage="50% schematic design",
         url="https://portsmouthnh.gov/sites/default/files/2023-04/Cumming_Group-Construction_Cost_Estimates-McIntyre_Project_1-31-23.pdf", source="City of Portsmouth, McIntyre project estimate",
         rows={"06-wood": 0.7 + 1.3, "09-drywall": 9.9, "09-ceilings": 2.0, "09-painting": 2.7, SPEC: 2.2, LIFT: 5.3, FIRE: 6.7, PLUMB: 28.8, HVAC: 48.3 + 6.0, "26-electrical": 54.4, "27-communications": 2.0, "28-security": 6.6}),
    # its fire pump house, its share of demolition and the general conditions are left out
    dict(name="Primary care medical office building, new", place="Townshend, Vermont", types=["health"], sf=21120, date="November 2022", stage="schematic design", dollars=True,
         url="https://gmcboard.vermont.gov/sites/gmcb/files/documents/Binder1.pdf", source="Green Mountain Care Board, Grace Cottage primary care building",
         rows={CONC: 654052 + 17250, "04-masonry": 125260, STEEL: 697299 + 53569 + 137418, WOOD: 297344 + 216583 + 8260, "07-waterproofing": 29468, "07-roofing": 2443 + 368716 + 404259, "07-cladding": 430894, "07-sealants": 21331,
               "08-openings": 336556 + 2071, "08-glazing": 154451 + 144982, "07-insulation 09-drywall": 990231, "09-flooring": 23012 + 192819 + 4138, "09-ceilings": 119473, "09-painting": 113153, SPEC: 20000 + 3440 + 26000 + 2481,
               LIFT: 111000, FIRE: 152629, PLUMB: 604014, HVAC: 1657997, ELEC: 984017 - 7404}),
    # a remodel: its card readers were priced with the doors, and its bullet-resistant wall panels are left out
    dict(name="County health crisis center, remodeled", place="Linn County, Oregon", types=["health", "interior"], sf=5822, date="November 2024", stage="schematic design", dollars=True,
         url="https://www.linncountyor.gov/sites/g/files/vyhlif14341/files/media/health-administration/file/41516/2024.11.22_2425.lcw_-_schematic_design_packet_1.pdf", source="Linn County Health, 7th Street crisis center",
         rows={"09-drywall": 149077 - 64969, "09-ceilings": 50370, "09-flooring": 53356, "09-painting": 27850, SPEC: 79256, PLUMB: 174165, HVAC: 120403, ELEC: 121746 + 21363 + 88000}),
    dict(name="Northeast Middle School, new", place="Bristol, Connecticut", types=["school"], sf=130000, date="November 2023", stage="schematic design",
         url="https://www.bristolct.gov/DocumentCenter/View/44409", source="City of Bristol school building estimate",
         rows={CONC: 20.42, "04-masonry": 31.96, STEEL: 50.69 + 6.86, "06-wood": 2.28 + 17.97, "07-waterproofing 07-insulation 07-cladding": 5.02, "07-roofing": 26.51, "07-fireproofing 07-sealants": 3.25, "08-openings": 4.74,
               "08-glazing": 28.87, "09-drywall": 31.68, "09-flooring": 5.51 + 17.13, "09-ceilings": 7.42, "09-painting": 4.68, EQ: 5.94 + 3.47, FURN: 1.86, LIFT: 2.72, FIRE: 18.08, PLUMB: 29.50, HVAC: 87.92, ELEC: 81.92}),
    dict(name="Two town libraries", place="Bloomfield, Connecticut", types=["school"], sf=39445, date="November 2022", stage="design development",
         url="https://bloomfieldct.gov/DocumentCenter/View/995/Design-Development-Phase-Estimate-PDF", source="Town of Bloomfield library estimate",
         rows={CONC: 31.96, "04-masonry": 18.93, STEEL: 56.74, "06-wood": 31.60, "07-roofing": 26.64, "08-openings": 5.87, "08-glazing": 54.46, "09-drywall": 36.11, "09-flooring": 7.37, "09-ceilings": 10.00, "09-painting": 4.48,
               SPEC: 2.01, LIFT: 3.80, FIRE: 7.11, PLUMB: 15.70, HVAC: 65.72, ELEC: 65.26}),
    dict(name="Jones Library, addition and renovation", place="Amherst, Massachusetts", types=["school"], sf=62662, date="August 2022", stage="schematic design",
         url="https://www.amherstindy.org/wp-content/uploads/2022/09/Jones-Library-Cost-Estimate-RLB.pdf", source="Jones Library estimate",
         rows={CONC: 13.46, "04-masonry": 11.32, STEEL: 37.02, "06-wood": 43.80, ENV: 32.68, OPEN: 38.00, FIN: 42.89, SPEC: 2.62, LIFT: 6.22, FIRE: 13.16, PLUMB: 17.73, HVAC: 74.49, "26-electrical": 46.47,
               "27-communications": 4.24, "28-security": 10.00}),
    dict(name="Middle school, new", place="Somerset, Massachusetts", types=["school"], sf=124200, date="February 2022", stage="60% construction documents",
         url="https://www.somersetschools.org/documents/Building%20Committee/Somerset-Middle-School-60CD-Estimate-2.9.22.pdf", source="Somerset middle school estimate",
         rows={"07-roofing": 17.58, SURFACE: 33.99, LIFT: 1.80, FIRE: 5.95, PLUMB: 18.57, HVAC: 54.45, ELEC: 49.74}),
    dict(name="Hardy Elementary School, new", place="Wellesley, Massachusetts", types=["school"], sf=79039, date="May 2022", stage="design development",
         url="https://www.wellesleyma.gov/DocumentCenter/View/29550", source="Hardy school estimate",
         rows={CONC: 23.07, "04-masonry": 26.71, STEEL: 5.19 + 36.08 + 6.28, "06-wood": 3.50 + 8.40, "07-waterproofing 07-insulation 07-cladding": 1.59 + 3.89 + 1.87 + 8.16, "07-roofing": 25.28, "08-openings": 3.06 + 0.93 + 0.36 + 2.41,
               "08-glazing": 21.54 + 2.35, "09-drywall": 37.39, "09-flooring": 5.39 + 12.13 + 2.06 + 0.35 + 0.32 + 0.48, "09-ceilings": 6.62, "09-painting": 3.76, FURN: 12.66 + 1.45, LIFT: 1.94, FIRE: 5.83, PLUMB: 20.74, HVAC: 53.73, ELEC: 49.84}),
    dict(name="Fort River Elementary School, new", place="Amherst, Massachusetts", types=["school"], sf=105750, date="January 2023", stage="schematic design",
         url="https://www.amherstma.gov/DocumentCenter/View/66161", source="Fort River school estimate; its solar panels ($18.72 a square foot) are left out of electrical",
         rows={"07-roofing": 15.49 + 0.07, SURFACE: 10.96 + 9.81 + 14.52, LIFT: 2.50, FIRE: 7.74, PLUMB: 23.21, HVAC: 106.52, ELEC: 74.81 - 18.72}),
    dict(name="Police station, new", place="Caribou, Maine", types=["safety"], sf=12200, date="March 2025", stage="design progress",
         url="https://www.cariboumaine.org/wp-content/uploads/2025/08/2025-03-19-email-attachment-29-013-Caribou-Police-Station-Progress-Estimate-3-19-25-002.pdf", source="City of Caribou police station estimate",
         rows={CONC: 76.19, "04-masonry": 85.93, STEEL: 20.37, WOOD: 15.95 + 6.23 + 1.49, ENV: 84.62, OPEN: 36.91, FIN: 31.76, SPEC: 10.53, EQ: 3.01, FIRE: 18.02, PLUMB: 25.59, HVAC: 89.52, ELEC: 75.60}),
    dict(name="Fire headquarters, new", place="Milton, Massachusetts", types=["safety"], sf=19922, date="December 2019", stage="construction budget",
         url="https://www.miltonma.gov/DocumentCenter/View/7118/Construction-Phase-Budget-Estimates-20210217pdf", source="Town of Milton fire station estimates",
         rows={CONC: 21.07, "04-masonry": 22.27, STEEL: 33.27, WOOD: 40.50, ENV: 56.85, OPEN: 31.41, FIN: 34.92, SPEC: 6.46, EQ: 2.36, FIRE: 9.22, PLUMB: 24.33, HVAC: 49.13, ELEC: 47.33}),
    dict(name="Public safety building, new", place="Somerville, Massachusetts", types=["safety"], sf=79120, date="September 2021", stage="schematic design",
         url="https://s3.amazonaws.com/somervillema-live/s3fs-public/PMC%20SPSB%20SD%20Estimate%2009.08.21.pdf", source="Somerville public safety building estimate, without its garage",
         rows={CONC: 15.72, "04-masonry": 26.53, STEEL: 47.44 + 12.92, "07-roofing": 7.47, OPEN: 5.18 + 42.45 + 3.19, "09-drywall": 27.30, "09-flooring": 7.69 + 3.38 + 1.46 + 0.84, "09-ceilings": 4.43, "09-painting": 4.60, LIFT: 7.08,
               FIRE: 5.96, PLUMB: 13.98, HVAC: 48.20, ELEC: 47.25}),
    dict(name="Fire station, new", place="Middleton, Massachusetts", types=["safety"], sf=28770, date="March 2020", stage="early study",
         url="https://middletonma.gov/DocumentCenter/View/2867", source="Town of Middleton public safety estimate",
         rows={"07-roofing": 28.14, SURFACE: 20.90, LIFT: 7.02, PLUMB: 13.73, HVAC: 50.81, FIRE: 7.61, ELEC: 33.12}),
    dict(name="Police station, addition", place="Middleton, Massachusetts", types=["safety"], sf=12216, date="March 2020", stage="early study",
         url="https://middletonma.gov/DocumentCenter/View/2867", source="Town of Middleton public safety estimate",
         rows={"07-roofing": 24.54, SURFACE: 22.38, PLUMB: 19.12, HVAC: 53.05, FIRE: 7.00, ELEC: 35.33}),
    dict(name="Public works building, new", place="Truro, Massachusetts", types=["garage"], sf=21040, date="October 2025", stage="design development",
         url="https://www.truro-ma.gov/DocumentCenter/View/2688", source="Town of Truro public works estimate",
         rows={SURFACE: 23.56, PLUMB: 45.30, HVAC: 152.38, FIRE: 25.22, ELEC: 89.17, EQ: 41.88}),
    dict(name="Public works building, new", place="Acton, Massachusetts", types=["garage"], sf=42530, date="March 2025", stage="40% design",
         url="https://www.actonma.gov/DocumentCenter/View/10552", source="Town of Acton public works estimate",
         rows={SURFACE: 12.86, PLUMB: 27.13, HVAC: 106.08, FIRE: 10.38, ELEC: 43.85, EQ: 19.95}),
    dict(name="Fleet maintenance building, new", place="Snohomish, Washington", types=["garage"], sf=9300, date="January 2025", stage="schematic design",
         url="https://snohomishwa.gov/DocumentCenter/View/9676/City-Services-Schematic-Design-Cost-Estimate-Jan-21-2025-PDF", source="City of Snohomish, City Services estimate",
         rows={SURFACE: 12.41, "07-roofing": 23.25, PLUMB: 18.00, HVAC: 21.60, FIRE: 6.00, ELEC: 40.00, EQ: 5.91}),
    dict(name="Community center gym, addition", place="Madison, Wisconsin", types=["recreation"], sf=13100, date="April 2024", stage="construction documents",
         url="https://www.cityofmadison.com/Business/PW/contracts/documents/9502 REF DOC 4 - Cost estimate.pdf", source="City of Madison, Warner Park estimate",
         rows={CONC: 31.73, "04-masonry": 49.36, STEEL: 28.28, "06-wood": 2.03, ENV: 37.34, OPEN: 12.85, FIN: 27.23, SPEC: 2.33, EQ: 14.89, FIRE: 5.17, PLUMB: 12.79, HVAC: 115.00, "26-electrical": 30.58,
               "27-communications": 1.94, "28-security": 18.43}),
    dict(name="Senior center, new", place="Norton, Massachusetts", types=["recreation"], sf=10825, date="February 2019", stage="concept",
         url="https://www.nortonma.gov/DocumentCenter/View/758/Norton-Community-Center-Estimate-PDF", source="Norton senior center estimate; its security system is not in it",
         rows={CONC: 25.42, "04-masonry": 4.93, STEEL: 11.96, "06-wood": 54.87, ENV: 45.31, OPEN: 25.97, FIN: 33.99, SPEC: 8.39, EQ: 7.37, FURN: 1.29, FIRE: 7.15, PLUMB: 18.34, HVAC: 38.00, "26-electrical 27-communications": 25.28}),
    dict(name="Recreation center, expansion", place="Ketchikan, Alaska", types=["recreation"], sf=12980, date="March 2024", stage="35% design",
         url="https://www.kgbak.us/DocumentCenter/View/12840", source="Ketchikan Gateway Borough estimate", rows={"07-roofing": 22.06, "21-fire 22-plumbing 23-hvac 25-automation": 122.50, ELEC: 54.09}),
]


def main():
    known = {t["id"] for t in json.load(open(os.path.join(ROOT, "app", "data", "trades.json"), encoding="utf-8"))}
    out = []
    for j in JOBS:
        rows, seen = [], []
        for k, v in j["rows"].items():
            ids = k.split()
            assert set(ids) <= known, (j["name"], ids)
            assert not set(ids) & set(seen), (j["name"], "a trade is in two rows", ids)
            seen += ids
            rows.append({"trades": ids, "psf": round(v / j["sf"] if j.get("dollars") else v, 2)})
        out.append({**{k: j[k] for k in ("name", "place", "types", "sf", "date", "stage", "source")}, "url": j["url"].replace(" ", "%20"), **({"survey": True} if j.get("survey") else {}), "rows": rows})
    with open(os.path.join(ROOT, "app", "data", "public_costs.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump({"jobs": out}, f, indent=1, ensure_ascii=False)
        f.write("\n")
    print(f"{len(out)} jobs, {len({t for j in out for t in j['types']})} types of construction, {sum(len(j['rows']) for j in out)} amounts")


if __name__ == "__main__":
    main()
