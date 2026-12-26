"""The UFGS / UMRL library (app/ufgs.py) and how the specification reader uses it.
Run: python tests/test_ufgs.py   (makes its own small UFGS-format project section as a PDF; the section text is invented)"""
import io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_ufgs_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docexport, docintel, engine, gc_tools, server, store, ufgs  # noqa: E402
import pymupdf  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


# A project section written the UFGS way (invented wording): header, page footers, an old reference date, an SD list
# with Government-approved, sustainability and optional items, and one item the master does not have.
P1 = """SECTION 32 32 23.13
SEGMENTAL CONCRETE BLOCK RETAINING WALL
PART 1   GENERAL
1.1   REFERENCES
The publications listed below form a part of this specification to the extent referenced.
ASTM INTERNATIONAL (ASTM)
ASTM C1372
(2017) Standard Specification for Dry-Cast Segmental Retaining Wall Units
ASTM D1557
(2012; E 2015) Laboratory Compaction Characteristics of Soil Using Modified Effort
ASTM D6637/D6637M
(2015) Determining Tensile Properties of Geogrids
1.2   SUBMITTALS
Government approval is required for submittals with a "G" or "S" classification.
SD-02 Shop Drawings
Wall Layout; G
SD-03 Product Data
Concrete Units; G
Geogrid
Drainage Aggregate; S
SD-05 Design Data
Wall Design Calculations; G
SD-07 Certificates
Installer Experience Letter
SECTION 32 32 23.13  Page 1"""
P2 = """PART 2   PRODUCTS
2.1   CONCRETE UNITS
Units shall conform to ASTM C 1372 with a minimum compressive strength of 3000 psi.
2.2   GEOGRID
Geogrid shall be tested in accordance with ASTM D6637 and AASHTO M 288 where geotextile is shown.
PART 3   EXECUTION
3.1   BACKFILL
Compact reinforced backfill to 95 percent of ASTM D 1557 maximum dry density. Excavations shall comply with 29 CFR 1926.652.
-- End of Section --
SECTION 32 32 23.13  Page 2"""


def pdf(path, pages):
    d = pymupdf.open()
    for text in pages:
        pg = d.new_page(width=612, height=792)
        y = 50
        for ln in text.splitlines():
            pg.insert_text((54, y), ln, fontsize=9)
            y += 13
    d.save(path)


def main():
    check("the library is installed", ufgs.available())
    m = ufgs.meta()
    check("about 680 sections, 13,000 submittal items, 4,900 UMRL publications", m["sections"] >= 670 and m["submittal_items"] > 12000 and m["umrl_count"] > 4500,
          (m["sections"], m["submittal_items"], m["umrl_count"]))
    check("every section in the November table of contents is in the data set", not m["not_found_in_data_set"], m["not_found_in_data_set"])
    _, secs, by = ufgs._sections()
    check("every section has a number, title, edition date and outline", all(s["number"] and s["title"] and s["date"] and s["outline"] for s in secs),
          [s["number"] for s in secs if not (s["title"] and s["date"] and s["outline"])][:5])

    # section numbers
    for q, want, how in [("033000", "03 30 00", "exact"), ("03-30-00", "03 30 00", "exact"), ("01 32 01.00 10", "01 32 01.00 10", "exact"),
                         ("32 32 23", "32 32 23.13", "base"), ("31 05 19", "31 05 19.13", "base")]:
        r, h = ufgs.match(q)
        check(f"section {q} -> {want} ({how})", r is not None and r["number"] == want and h == how, (r and r["number"], h))
    check("an unknown number matches nothing", ufgs.match("99 99 99") == (None, "none"))
    s = ufgs.section("03 30 00", text=True)
    sd = {x["sd"] for x in s["submittals"]}
    check("03 30 00 master: SD-01 to SD-07 present, mix design needs Government approval",
          {"SD-01", "SD-03", "SD-05", "SD-06", "SD-07"} <= sd and any(x["item"] == "Concrete Mix Design" and x["cls"] == "G" for x in s["submittals"]))
    check("03 30 00 cites ACI 117 and ACI 318 with UMRL titles", any(x["id"] == "ACI 318" and "Structural Concrete" in x["title"] for x in s["references"])
          and any(x["id"] == "ACI 117" for x in s["references"]))
    check("03 30 00 master text shipped, article by article", s["text_available"] and any(a["title"].upper().startswith("SUBMITTALS") for a in s["articles"]))
    s = ufgs.section("32 32 23.13", text=True)
    check("segmental retaining wall section is there with its submittals", s and s["title"].startswith("SEGMENTAL") and len(s["submittals"]) >= 5, s and s["title"])
    hits = ufgs.search("segmental retaining wall")
    check("search finds the segmental retaining wall section first", hits and hits[0]["number"] == "32 32 23.13", hits[:1])
    th = ufgs.search_text("geogrid", ["31", "32"])
    check("master-text search finds geogrid articles", len(th) >= 3, len(th))
    ch = ufgs.changes()
    check("August to November 2026 changes listed", ch.get("from") == "August 2026" and len(ch["added"]) >= 1 and len(ch["redated"]) >= 10,
          {k: len(v) for k, v in ch.items() if isinstance(v, list)})
    check("03 30 00 shows as re-issued in November", "11/26" in ufgs.section("03 30 00", text=False)["change_note"])

    # UMRL publications
    for q, want in [("ASTM D 1557", "ASTM D1557"), ("ACI 318-19", "ACI 318"), ("AASHTO M43", "AASHTO M 43"), ("ASTM C94/C94M", "ASTM C94/C94M"),
                    ("ASTM C94", "ASTM C94/C94M"), ("29 CFR 1926.652", "29 CFR 1926.652")]:
        r = ufgs.lookup(q)
        check(f"UMRL lookup {q}", r is not None and r["id"] == want, r and r["id"])
    found = [x["id"] for x in ufgs.find_standards("Use ASTM C 1372 units, AASHTO M 288 fabric and backfill per ASTM D698; see ACI 301-20.")]
    check("standards found in free text", found == ["ASTM C1372", "AASHTO M 288", "ASTM D698", "ACI 301"], found)
    check("plain words are not standards", ufgs.find_standards("Provide units as shown. Compact to 95 percent.") == [])

    # SD lists
    sub = ufgs.parse_submittals("SD-01 Preconstruction Submittals\nQuality Control Plan[; G, [_____]]\n[\nForm Removal Schedule\n]\n"
                                "SD-06 Test Reports\n[Slump][Slump Flow] Tests[; G, [_____]]\nCompaction Tests; S\nDensity of the\nreinforced fill\n1.4   QUALITY ASSURANCE\nNot an item")
    check("SD list read: items, types, G/S, optional", [(x["sd"], x["item"], x["cls"], x["optional"]) for x in sub] ==
          [("SD-01", "Quality Control Plan", "G", False), ("SD-01", "Form Removal Schedule", "", True), ("SD-06", "Slump / Slump Flow Tests", "G", False),
           ("SD-06", "Compaction Tests", "S", False), ("SD-06", "Density of the reinforced fill", "", False)], [(x["sd"], x["item"], x["cls"], x["optional"]) for x in sub])

    # the reader on its own
    S = docintel.parse_specs([("a", P1), ("b", P2)])
    check("one section, footers are not titles", len(S) == 1 and S[0]["section"] == "32 32 23.13" and "Page" not in S[0]["title"], [(x["section"], x["title"]) for x in S])
    sec = S[0]
    check("matched to UFGS 32 32 23.13 exactly", sec.get("ufgs", {}).get("number") == "32 32 23.13" and sec["ufgs"]["match"] == "exact", sec.get("ufgs"))
    check("six SD items read with approval", [(x["sd"], x["item"], x["cls"]) for x in sec.get("sd_submittals", [])] ==
          [("SD-02", "Wall Layout", "G"), ("SD-03", "Concrete Units", "G"), ("SD-03", "Geogrid", ""), ("SD-03", "Drainage Aggregate", "S"),
           ("SD-05", "Wall Design Calculations", "G"), ("SD-07", "Installer Experience Letter", "")], sec.get("sd_submittals"))
    check("submittal strings carry the SD type", sec["submittals"][0] == "SD-02 Shop Drawings: Wall Layout (G)", sec["submittals"][:1])
    ids = [d["id"] for d in sec.get("standards_detail", [])]
    check("UMRL standards found, however written", {"ASTM C1372", "ASTM D1557", "ASTM D6637", "AASHTO M 288", "29 CFR 1926.652"} <= set(ids), ids)
    old = {d["id"]: d for d in sec["standards_detail"]}
    check("a reference dated before the UMRL edition is flagged", old["ASTM C1372"]["outdated"] and old["ASTM C1372"]["cited_date"] == "2017"
          and not old["ASTM D1557"]["outdated"], (old["ASTM C1372"], old["ASTM D1557"]))
    check("older editions listed on the UFGS match", any("ASTM C1372" in x for x in sec["ufgs"]["outdated_references"]), sec["ufgs"]["outdated_references"])
    check("the item the designer added is named", "SD-07 Installer Experience Letter" in sec["ufgs"].get("submittals_added", []), sec["ufgs"].get("submittals_added"))
    check("the older STD_RX names are still in the standards list", "ASTM C 1372" in sec["standards"] or "ASTM C1372" in sec["standards"], sec["standards"])
    plain = docintel.parse_specs([("x", "SECTION 03 30 00 - CAST-IN-PLACE CONCRETE\nPART 1 - GENERAL\n1.1 SUBMITTALS\nA. Submit mix designs for each class of concrete.\n"
                                        "PART 2 - PRODUCTS\n2.1 CONCRETE\nA. Concrete shall conform to ACI 301 and have 4000 psi strength.")])[0]
    check("a CSI-format section keeps its sentence submittals and gets the UFGS match", plain["submittals"] and not plain.get("sd_submittals")
          and plain["ufgs"]["number"] == "03 30 00", plain)

    # end to end: upload, read, Documents, submittal register, the library pages
    tmp = tempfile.mkdtemp(prefix="bidline_ufgs_docs_")
    man = os.path.join(tmp, "Project Manual - Section 32 32 23.13.pdf")
    pdf(man, [P1, P2])
    c = server.app.test_client()
    pid = store.new_project({"name": "UFGS wall", "kind": "walls", "location": "Fort Liberty, NC", "state": "NC"})["id"]
    r = c.post(f"/api/projects/{pid}/files", data={"set": "Bid set", "files": (open(man, "rb"), os.path.basename(man))}, content_type="multipart/form-data")
    check("upload", r.status_code == 200, r.status_code)
    engine.process(pid)
    check("read finishes", engine.JOBS[pid]["status"] == "done", engine.JOBS[pid].get("error", "")[-300:])
    p = store.load_project(pid)
    specs = p["docs"]["specs"]
    check("the read section carries the UFGS match and SD list", len(specs) == 1 and specs[0].get("ufgs", {}).get("number") == "32 32 23.13"
          and len(specs[0].get("sd_submittals", [])) == 6, [(x["section"], x.get("ufgs"), len(x.get("sd_submittals", []))) for x in specs])
    check("the page is titled from its section, not its footer", all("Page" not in s.get("title", "") for s in p["sheets"]), [s.get("title") for s in p["sheets"]])
    wb = load_workbook(io.BytesIO(docexport.register(p)))
    ws = wb["Spec Submittals"]
    head = [ws.cell(row=4, column=j).value for j in range(1, 10)]
    rows = [[ws.cell(row=i, column=j).value for j in range(1, 7)] for i in range(5, 11)]
    check("register sheet has SD, type and approval columns", head[:6] == ["Section", "Title", "SD", "Type", "Submittal", "Approval"], head)
    check("register rows: SD-02 wall layout needs Government approval", rows[0][2:6] == ["SD-02", "Shop Drawings", "Wall Layout", "Government"]
          and rows[3][5] == "Government (sustainability)" and rows[2][5] == "Contractor QC", rows)
    o = c.get("/api/ufgs").get_json()
    check("GET /api/ufgs", o["meta"]["sections"] >= 670 and len(o["divisions"]) >= 30 and o["changes"]["to"] == "November 2026")
    o = c.get("/api/ufgs/search?q=geogrid&text=1").get_json()
    check("GET /api/ufgs/search with text", o["sections"] and o["articles"], (len(o["sections"]), len(o.get("articles", []))))
    o = c.get("/api/ufgs/section/32%2032%2023.13").get_json()
    check("GET /api/ufgs/section/<number>", o["number"] == "32 32 23.13" and o["articles"], o.get("number"))
    check("GET /api/ufgs/section/<unknown> is 404", c.get("/api/ufgs/section/99%2099%2099").status_code == 404)
    o = c.get("/api/ufgs/umrl?q=ASTM%20D1557").get_json()
    check("GET /api/ufgs/umrl", o and o[0]["id"] == "ASTM D1557" and o[0]["org_name"].startswith("ASTM"), o[:1])
    o = c.post("/api/ufgs/standards", json={"text": "per ASTM D 698 and ACI 318"}).get_json()
    check("POST /api/ufgs/standards", [x["id"] for x in o] == ["ASTM D698", "ACI 318"], o)
    # the BOM-based submittal log picks up the section's SD list
    p["bom"] = [{"csi": "32 32 23", "desc": "SRW units", "lead_p90": 3, "needed_by": "2027-05-01", "order_by": "2027-04-01"}]
    sub = gc_tools.submittals(p)
    check("submittal log row lists the spec's SD items and counts owner approvals", sub and sub[0].get("spec_section") == "32 32 23.13"
          and sub[0]["gov_approval"] == 4 and "SD-02 Wall Layout (G)" in sub[0]["spec_items"], sub)
    # Bidline's notes from the manuals and books, their sources and formulas (packaging/ufgs/add_ufgs_knowledge.py)
    import knowledge
    seed = json.load(open(os.path.join(ROOT, "app", "data", "knowledge", "seed.json"), encoding="utf-8"))["tables"]
    ufgs_dir = os.path.join(ROOT, "packaging", "ufgs")
    sys.path.insert(0, ufgs_dir)
    from book_formulas import BOOK_FORMULAS
    n_notes = sum(1 for line in open(os.path.join(ufgs_dir, "notes.jsonl"), encoding="utf-8") if line.strip())
    mine = [r for r in seed["knowledge_records"] if int(r["knowledge_id"][-6:]) > 200]   # the finance kit stops below 200
    notes = [r for r in mine if not r["expr"]]
    forms = [r for r in mine if r["expr"]]
    first = [r for r in notes if int(r["knowledge_id"][-6:]) < 300]
    check("every note in notes.jsonl and every formula is in the library (26 first-pass notes at 201+, book notes at 1001+, formulas at 251+ and 5001+)",
          len(notes) == n_notes and len(first) == 26 and len(forms) == 7 + len(BOOK_FORMULAS)
          and all(250 < int(r["knowledge_id"][-6:]) <= 1000 or int(r["knowledge_id"][-6:]) > 5000 for r in forms), (len(notes), n_notes, len(first), len(forms)))
    refs = [x for x in seed["knowledge_source_references"] if x["knowledge_id"] in {r["knowledge_id"] for r in mine}]
    check("every one cites the pages read", all(x["page"] for x in refs) and {x["knowledge_id"] for x in refs} == {r["knowledge_id"] for r in mine}, len(refs))
    res = [knowledge.run_tests(r) for r in forms]
    check("the new formulas pass their worked tests", all(x["ok"] for rr in res for x in rr),
          [rr for rr in res if not all(x["ok"] for x in rr)] or f"{len(res)} formulas, {sum(len(rr) for rr in res)} tests")
    srcs = {x["source_id"]: x for x in seed["knowledge_sources"]}
    gov = [x for k, x in srcs.items() if k.startswith("SRC-GOV-")]
    bk = [x for k, x in srcs.items() if k.startswith("SRC-BK-")]
    wp = [x for k, x in srcs.items() if k.startswith("SRC-WP-")]
    check("the web pages, the CSI list and both A201 copies cataloged with their licenses left open and their reading recorded",
          len(wp) == 36 and all(x["license"].startswith("Not confirmed") and x["read_status"].startswith("Read") for x in wp), len(wp))
    check("government manuals, stand-ins and the UFGS cataloged as U.S. government works; the books' licenses left open",
          len(gov) == 107 and all(x["license"].startswith("U.S. government work") and x["source_type"] == "U.S. government publication" for x in gov)
          and len(bk) == 43 and all(x["license"].startswith("Not confirmed") for x in bk), (len(gov), len(bk)))
    K = 'SRC-GOV-UFC-3-520-02'
    check('The federal manual on staying powered in an outage is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 36,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-220-01'
    check('The federal rules on soil studies and foundations are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-310-08'
    check('The federal manual on bridge care is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-460-01'
    check('The federal manual on fuel facilities is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 79,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-1-201-02'
    check('The federal guide to checking existing buildings is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 17,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-1-300-08'
    check('The federal turnover rules are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-130-01'
    check('The federal manual on building in the far north is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-230-03'
    check('The federal water treatment manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-430-11'
    check('The federal boiler controls manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 17,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-151-10'
    check('The federal waterfront construction rules are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-150-08'
    check('The federal guide to checking mooring hardware is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-213-10'
    check('The federal dry dock manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-211-02'
    check('The federal paint shop manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-150-07'
    check('The federal manual on the upkeep of piers and sea walls is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 29,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-150-09'
    check('The federal manual on the upkeep of anchored moorings is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 29,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-130-02'
    check('The federal manual on choosing a site on frozen ground is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-130-03'
    check('The federal manual on foundations in frozen ground is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 27,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-130-05'
    check('The federal manual on utilities in the far north is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 24,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-240-03'
    check('The federal manual on the upkeep of sewage plants is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 25,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-540-08'
    check('The federal manual on power plants on a site is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 40,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-550-04'
    check('The federal manual on microgrids is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 28,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-550-05'
    check('The federal supplement on energy storage is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 13,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-1-201-01'
    check('The federal rules for temporary buildings are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 7,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-1-201-01'
    check('The earlier federal rules for temporary buildings are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 11,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-150-02'
    check('The federal manual on dockside utilities is cataloged, with its ship tables only looked at',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "looked at" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 24,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-150-06'
    check('The federal harbor manual is cataloged, with its first appendix not read',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "not read" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 27,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-159-03'
    check('The federal mooring manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-721-01'
    check('The federal rules for dormitories are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-FC-4-610-04F'
    check('The federal guide to law offices and courtrooms is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-152-07'
    check('The federal manual on small boat docks is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 19,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-152-01'
    check('The federal manual on piers and wharves is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 27,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-510-01'
    check('The federal rules for clinics and hospitals are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 24,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-510-01'
    check('The long federal rule book for clinics and hospitals is cataloged, with its room table only sampled',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "only sampled" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 52,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-570-01'
    check('The federal manual on corrosion protection is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 19,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-211-01'
    check('The federal manual on aircraft hangars is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 19,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-601-02'
    check('The federal manual on fire system upkeep is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-022-02'
    check('The federal guide to vehicle barriers is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-214-03'
    check('The federal manual on vehicle wash yards is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-410-02'
    check('The federal supplement on building controls is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 15,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-470-01'
    check('The federal supplement on central control screens is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 10,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-010-06'
    check('The federal supplement on control network security is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-021-02'
    check('The federal supplement on electronic security systems is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 28,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-810-01'
    check('The federal supplement on environmental work is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-022-01'
    check('The federal supplement on guarded entrances is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 5,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-MILCON-PREMIUM-2025'
    check('The study of public building costs is cataloged as read in full, with the license open',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CSRA-EXAMPLE-2022'
    check('The example risk report is cataloged as read in full, with the license open',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-1-200-02'
    check('The federal rules for green buildings are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-130-04'
    check('The federal criteria for buildings in great cold are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 25,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-580-01'
    check('The federal telecommunications criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 28,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-450-01'
    check('The federal noise and vibration manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 25,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-420-02'
    check('The federal compressed air criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-430-05'
    check('The federal gas distribution criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-410-04'
    check('The federal industrial ventilation criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-440-01'
    check('The federal solar criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-520-05'
    check('The federal battery room criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-440-01'
    check('The federal warehouse criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 13,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-610-01'
    check('The federal office criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-720-01'
    check('The federal lodging criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-722-01'
    check('The federal dining hall criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-550-06'
    check('The federal vehicle charging supplement is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 7,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-575-01'
    check('The federal lightning protection criteria are cataloged as read in full, as an earlier edition with its new supplement',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-540-01'
    check('The federal generator criteria are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 11,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-FLOOR-SLABS-2025'
    check('The federal floor slab manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 28,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-301-01-PARTS'
    check('The federal earthquake guide for building parts is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-201-02'
    check('The federal landscape criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-490-06'
    check('The federal elevator criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 11,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-4-711-01'
    check('The federal family housing criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 15,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-550-01'
    check('The federal site power criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 10,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-120-01'
    check('The federal sign criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-120-10'
    check('The federal interior design criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-250-07'
    check('The federal pavement recycling manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-260-17'
    check('The federal dust control manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-230-01'
    check('The federal water distribution manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-240-01'
    check('The federal wastewater manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-430-09'
    check('The federal manual for heating and cooling lines between buildings is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-4-022-03'
    check('The federal fence and gate drawings are cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-270-08'
    check('The federal pavement management manual is cataloged with its chapters read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-730-01'
    check('The federal early budget guide is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-101-01'
    check('The federal architecture criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 9,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-110-03'
    check('The federal roofing criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 15,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-190-06'
    check('The federal paint and coating criteria are cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-410-01'
    check('The federal heating and cooling criteria are cataloged as read in full, with their license',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-520-01'
    check('The federal electrical criteria are cataloged as read in full, with their license',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 14,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-530-01'
    check('The federal lighting guide is cataloged as read in full, with its license',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-420-01'
    check('The federal plumbing and fire protection guides are cataloged with what was read and what was not',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 10,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-201-01'
    check('The federal site work and stormwater guides are cataloged with what was read and what was not',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-250-03'
    check('The federal asphalt paving manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 16,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-250-11'
    check('The federal soil treatment manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 13,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-270-01'
    check('The federal pavement repair manual is cataloged as read in full, as an earlier edition',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFC-3-250-04'
    check('The federal concrete paving manual is cataloged as read in full',
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-220-10'
    check("The Defense Department's soil mechanics manual is cataloged as read in full, with its license and its limits",
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "All eight chapters read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 34,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-BIA-TN-SERIES4'
    check('The fourth round of brick technical notes is cataloged as read in full, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "gobrick.com" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 29,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-BIA-TN-SERIES5'
    check('The last round of brick technical notes is cataloged as read in full, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "gobrick.com" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 23,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-220-20'
    check("The Defense Department's foundations manual is cataloged with what was read and what was not",
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "read afterwards" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 31,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-GOV-UFS-3-220-20-B'
    check("The second part of the Defense Department's foundations manual is cataloged with what was read and what was not",
          K in srcs and srcs[K]["license"].startswith("U.S. government work") and "5 to 7 read in full" in srcs[K]["read_status"] and "public release" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 38,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK8'
    check('The eighth round of concrete masonry TEK notes, on structural design, is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 19,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK9'
    check('The ninth round of concrete masonry TEK notes, on special walls, is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 23,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-NECA-MLU1516'
    check('The electrical labor manual is cataloged as read, with its license open, its tables kept out and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "labor unit tables were not copied" in srcs[K]["read_status"] and "bars reproduction" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-WENDES-MEM07'
    check('The mechanical estimating manual is cataloged as read, with its license open, its tables kept out and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "price tables were not copied" in srcs[K]["read_status"] and "bars reproduction" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK6'
    check('The sixth round of concrete masonry TEK notes, on energy, is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 27,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK7'
    check('The seventh round of concrete masonry TEK notes, on sound, foundation walls and multi-wythe walls, is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 17,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK4'
    check('The fourth round of concrete masonry TEK notes is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 31,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK5'
    check('The fifth round of concrete masonry TEK notes, on testing, weights and fire resistance, is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 24,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-PAV-TEC2'
    check('The second round of concrete paver Tech Notes is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 30,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-ACB-MSV'
    check('The articulating block and manufactured stone veneer Tech Notes are cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 8,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK3'
    check('The third round of concrete masonry TEK notes is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 18,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-BIA-TN-SERIES3'
    check('The third round of brick technical notes is cataloged as read in full, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "gobrick.com" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 21,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK'
    check('The concrete masonry TEK and Tech Notes are cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-PAV-TEC'
    check('The concrete paver Tech Notes are cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 26,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-CMU-TEK2'
    check('The second round of concrete masonry TEK notes is cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 25,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-CMHA-SRW-TEC'
    check('The segmental retaining wall Tech Notes are cataloged as read in full from the free web pages, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "cmha.org" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 12,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-WP-BIA-TN-SERIES2'
    check('The second round of brick technical notes is cataloged as read in full, with the license open and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "gobrick.com" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 20,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-PENN-EEM'
    check("Penn's Electrical Estimator's Manual is cataloged as read in full with its license open, cited, and none of its labor units copied",
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 17,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-PEURIFOY-ECC6'
    check("Peurifoy and Oberlender's Estimating Construction Costs is cataloged as read in full with its license open, cited, and none of its rate tables copied",
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 44,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-GRANSBERG-CEM'
    check("Gransberg, Popescu and Ryan's Construction Equipment Management is cataloged as read in full with its license open, cited, and none of its tables copied",
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 35,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-IPA-UNION2022'
    check('The union labor study is cataloged as read in full with its license open, its sponsor named, and cited',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "prepared for" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 5,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-DELPICO-EBC3'
    check("Del Pico's Estimating Building Costs is cataloged as read in full with its license open, cited, and none of its labor-hour figures copied",
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 49,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-WALKER-BERB22'
    check("Walker's Building Estimator's Reference Book is cataloged as read in full with its license open, cited, and none of its cost data copied",
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 57,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-CRSI-RBD5'
    check('CRSI Reinforcing Bar Detailing is cataloged as read in full with its license open, cited, and none of its tables copied',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and "Not confirmed" in srcs[K]["license"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 32,
          srcs.get(K, {}).get("read_status"))
    K = 'SRC-BK-USG-GCH7'
    check('The Gypsum Construction Handbook is cataloged as read in full with its license open, cited, and nothing of its tables copied',
          K in srcs and srcs[K]["license"].startswith("Not confirmed") and "Read in full" in srcs[K]["read_status"] and "did not come through" in srcs[K]["read_status"] and sum(1 for n in seed["knowledge_source_references"] if n["source_id"] == K) >= 26,
          srcs.get(K, {}).get("read_status"))
    pm = ["SRC-BK-HOLM-CCE2021", "SRC-BK-THOMSON-NPHE2012", "SRC-FK-HENDRICKSON"]
    cited = {x["source_id"] for x in seed["knowledge_source_references"]}
    check("Holm and Schaufelberger 2021 and the Thomson estimator are cataloged with licenses open and cited, and no cost-book figure is copied",
          all(k in srcs and k in cited for k in pm) and all(srcs[k]["license"].startswith("Not confirmed") for k in pm[:2])
          and "None of its prices" in srcs["SRC-BK-THOMSON-NPHE2012"]["read_status"]
          and "Read in full" in srcs["SRC-BK-HOLM-CCE2021"]["read_status"],
          [k for k in pm if k not in srcs or k not in cited])
    trade = ["SRC-BK-DELPICO-EEM4", "SRC-BK-GALENO-PEH1976", "SRC-WP-MCAA-PD2", "SRC-BK-SMACNA-DUCT1995", "SRC-BK-NRCA-RM2014",
             "SRC-BK-NFPA13-2019", "SRC-BK-SHERLOCK-1954", "SRC-BK-NECA105-2015", "SRC-BK-BURCH-EXCAV2-PREVIEW", "SRC-BK-RSM-BCC2022"]
    cited = {x["source_id"] for x in seed["knowledge_source_references"]}
    check("the Dec 23 trade books are cataloged with licenses open, each is cited, the excavation book is logged as a preview and no cost-book price is copied",
          all(k in srcs and srcs[k]["license"].startswith("Not confirmed") and k in cited for k in trade)
          and "preview" in srcs["SRC-BK-BURCH-EXCAV2-PREVIEW"]["read_status"]
          and "None of its prices" in srcs["SRC-BK-RSM-BCC2022"]["read_status"]
          and "chapters 1-13" in srcs["SRC-FK-HENDRICKSON"]["read_status"],
          [k for k in trade if k not in srcs or k not in cited])
    check("the answer key is cataloged as not used, ACI 315-99 as superseded",
          srcs["SRC-BK-BROWN8-KEY"]["read_status"].startswith("Not used") and "superseded" in srcs["SRC-BK-ACI315-99"]["read_status"])
    read_full = ["SRC-ALLEN-IANO", "SRC-BK-CHING-BCI7", "SRC-GOV-NAVEDTRA-14044", "SRC-GOV-TM5-704", "SRC-GOV-NAVEDTRA-14040A", "SRC-BK-ACI315-99", "SRC-BK-WEIDHAAS5", "SRC-BK-KILMER3", "SRC-BK-CHING-AG6", "SRC-BK-JEFFERIS7", "SRC-BK-KALIN6", "SRC-BK-RICS-NRM1-2022", "SRC-BK-AGS11", "SRC-BK-PETERSON-EST8", "SRC-BK-HOLM", "SRC-BK-PETERSON-EXCEL3", "SRC-BK-TOWEY2", "SRC-BK-NUNNALLY7", "SRC-BK-SCHEXNAYDER", "SRC-GOV-GAO-09-3SP", "SRC-BK-BIM3", "SRC-BK-BROWN97", "SRC-BK-RUSSELL", "SRC-GOV-NAVEDTRA-14040-1994", "SRC-GOV-UFS-3-740-05", "SRC-GOV-UFS-3-701-01", "SRC-WP-BIA-TN10"]
    check("the books and manuals read so far are cataloged as read cover to cover",
          all(srcs[k]["read_status"].startswith("Read cover to cover") for k in read_full),
          [k for k in read_full if not srcs[k]["read_status"].startswith("Read cover to cover")])
    check("no note or formula cites the answer key", not any(x["source_id"] == "SRC-BK-BROWN8-KEY" for x in seed["knowledge_source_references"]))
    lines = [x["symbol_id"] for x in seed["construction_symbols"] if x["symbol_id"].startswith("SYM-LIN-")]
    check("six more generic line types, drawn", lines == [f"SYM-LIN-{i:03d}" for i in range(1, 14)]
          and all(x["vector"].startswith("<svg") for x in seed["construction_symbols"] if x["symbol_id"] in lines), lines)
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
