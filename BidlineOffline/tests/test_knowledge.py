"""The knowledge library (app/knowledge.py, the /api/knowledge routes). Run: python tests/test_knowledge.py
  1. The shipped seed builds the library: the 47 modules in groups A to H, the 15 categories, every table of the master
     structure, the records with their sources, and every formula's test cases pass.
  2. Search finds records by what they mean (retainage, CPI, bearing capacity, what is missed in a drywall scope); filters by
     category, application, module and CSI division narrow it; the Methods panel of a screen lists its module's records with
     that screen's own first.
  3. A record added or edited on this computer is kept beside the seed's, starts Unverified, bumps its version, records each
     change in the history, and survives a new seed. Reviews keep the reviewer and the note.
  4. Formulas are arithmetic only: anything else (names, attributes, imports) is refused, and a formula is evaluated from its inputs.
  5. The drawing reader takes its discipline designators from the library; the assistant gets method notes with record ids.
  6. The Excel export opens with the records, the validation and one tab per table.
  7. The generic symbols and line types carry Bidline's own vector drawings, every source its subject index, every record one of
     the seven kinds of knowledge; a project's abbreviations are compared with the generic ones; an older library file is rebuilt.
  8. Usage areas: every record and source is filed under the areas of Bidline's work it serves (drawing reading through life
     cycle), the records page filters by area, and the source map lists the sources behind each area."""
import io, json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_kl_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docintel, knowledge, server  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def main():
    c = server.app.test_client()
    ov = c.get("/api/knowledge").get_json()
    t = ov["tables"]
    check("the seed builds the library: 47 modules in 8 groups, 15 categories, 6 applications",
          len(ov["modules"]) == 47 and len(ov["groups"]) == 8 and len(ov["categories"]) == 15 and len(ov["applications"]) == 6,
          f"{len(ov['modules'])} {len(ov['groups'])} {len(ov['categories'])} {len(ov['applications'])}")
    need = ["knowledge_sources", "knowledge_source_references", "knowledge_application_mapping", "knowledge_csi_mapping", "construction_symbols",
            "construction_materials", "construction_assemblies", "estimating_formulas", "construction_productivity", "construction_methods",
            "construction_cost_rates", "construction_schedules", "value_engineering_alternatives", "project_controls_methods", "app_screens"]
    check("every table of the master structure has rows", all(t.get(k, 0) > 0 for k in need) and ov["records"] >= 220,
          ", ".join(f"{k} {t.get(k)}" for k in need))
    check("every category has records", all(ov["by_category"].get(cat["name"], 0) > 0 for cat in ov["categories"]), json.dumps(ov["by_category"]))
    v = c.get("/api/knowledge/validate").get_json()
    check("every formula's test cases pass", v["checked"] >= 100 and v["passed"] == v["checked"] and not v["failed"], f"{v['passed']}/{v['checked']}")
    r = c.get("/api/knowledge/records/KNW-SCHED-000001").get_json()
    check("the master structure's example record: KNW-SCHED-000001 Critical Path, total float LS - ES, working days",
          r["concept"] == "Critical Path" and r["category"] == "Construction Scheduling" and r["formula"] == "Total Float = Late Start - Early Start"
          and r["units"] == "Working days" and len(r["procedure"]) == 8 and r["verification_status"] == "AI-extracted", r["formula"])
    src = {s["source_id"]: s for s in c.get("/api/knowledge/tables/knowledge_sources?limit=1000").get_json()["rows"]}
    third = [s for k, s in src.items() if not k.startswith("SRC-BL-") and k != "SRC-GENERAL"]
    check("the third-party references are cataloged with their license left open (or stated as a U.S. government work); the three books read say nothing was reproduced",
          len(third) >= 26 and all(s["license"].startswith("Not confirmed") or (s["source_type"] == "U.S. government publication" and s["license"].startswith("U.S. government work"))
                                   for s in third)
          and all("No text, table, figure or worked example" in src[k]["note"] for k in ("SRC-DAS", "SRC-YESCOMBE", "SRC-GENG")),
          f"{len(third)} third-party sources")
    refs, page = [], [0]
    while page:   # the program gives at most 5,000 rows at a time
        page = c.get(f"/api/knowledge/tables/knowledge_source_references?limit=5000&offset={len(refs)}").get_json()["rows"]
        refs += page
    bad = [x for x in refs if x["source_id"] not in src]
    check("every record cites a cataloged source", not bad and len({x["knowledge_id"] for x in refs}) == ov["records"], f"{len(bad)} unknown")

    # 2. search and the Methods panel
    def first(q, **f):
        res = c.get("/api/knowledge/search", query_string={"q": q, **f}).get_json()
        return [x["knowledge_id"] for x in res["records"]], res["count"]
    hits = {q: first(q)[0][:3] for q in ("retainage", "cost performance index", "bearing capacity", "usually missed drywall", "sculpted repayment", "PUE")}
    check("search finds records by meaning", hits["retainage"][0] == "KNW-CA-000003" and "KNW-PC-000006" in hits["cost performance index"]
          and any(h.startswith("KNW-GEO-0001") for h in hits["bearing capacity"][:2]) and "KNW-FIN-000011" == hits["sculpted repayment"][0]
          and "KNW-MEP-000001" == hits["PUE"][0] and any(h.startswith("KNW-CSI-") or h.startswith("KNW-MTH-") for h in hits["usually missed drywall"]),
          json.dumps(hits))
    ids, n = first("", category="Project Controls")
    ids2, n2 = first("", app="walls", module="11")
    ids3, n3 = first("", division="03")
    check("filters narrow by category, application and module, and CSI division", n >= 15 and all(i.startswith("KNW-PC-") for i in ids)
          and n2 >= 46 and n3 >= 3, f"{n} {n2} {n3}")
    m = c.get("/api/knowledge/for/walls/11?screen=Bearing%20capacity").get_json()
    flags = [x["here"] for x in m["records"]]
    mine = [x["concept"] for x in m["records"] if x["here"]]
    check("the Methods panel of the wall estimator's Bearing capacity screen: module 11 with that screen's own blocks first",
          m["module"]["name"] == "Specialized Engineering Analysis" and flags[0] and flags == sorted(flags, reverse=True)
          and any("Terzaghi" in c for c in mine) and not any("slope" in c.lower() for c in mine), f"{m['module']['name']} | {mine}")
    m0 = c.get("/api/knowledge/for/datacenter/0").get_json()
    check("a screen outside the modules gets the application's modules with their record counts", m0["module"] is None and len(m0["modules"]) >= 15
          and all(x["records"] > 0 for x in m0["modules"]), len(m0["modules"]))
    scr = c.get("/api/knowledge/tables/app_screens?limit=1000").get_json()["rows"]
    apps = {x["app"] for x in scr}
    check("the screen map is in the library: every application and the shared pages", {"walls", "datacenter", "gc", "controls", "store", "framing", "main", "common"} <= apps,
          sorted(apps))

    # 3. records added and edited here, reviews and history
    new = c.post("/api/knowledge/records", json={"category": "Estimating Methodology and Calculations", "concept": "Test crew-day check",
                                                  "definition": "A test record.", "expr": "q / out", "inputs": [{"symbol": "q"}, {"symbol": "out"}],
                                                  "tests": [{"inputs": {"q": 100, "out": 25}, "expected": 4}], "who": "Tester",
                                                  "user_maps": [{"application": "walls", "module": 14}]}).get_json()
    kid = new["knowledge_id"]
    check("a record added here gets its own id, is Unverified, passes its test and shows in its module",
          kid == "KNW-EST-U00001" and new["verification_status"] == "Unverified" and new["test_results"][0]["ok"] and new["origin"] == "user"
          and kid in first("crew-day check", app="walls", module="14")[0], kid)   # by name: the module holds more than one page of records
    ed = c.put("/api/knowledge/records/KNW-PC-000006", json={"limitations": "Checked on our jobs.", "who": "Tester"}).get_json()
    check("editing a shipped record keeps the user's version beside the seed's, bumps the version and asks for review again",
          ed["limitations"] == "Checked on our jobs." and ed["version"] == "1.1" and ed["verification_status"] == "Unverified"
          and ed["origin"] == "seed, edited here" and ed["history"][0]["field"] == "limitations", f"{ed['version']} {ed['origin']}")
    rv = c.put("/api/knowledge/records/KNW-PC-000006/status", json={"status": "Human-reviewed", "reviewer": "Pat Example", "note": "Matches our cost reports"}).get_json()
    check("a review keeps the status, the reviewer and the note, and goes into the history", rv["verification_status"] == "Human-reviewed"
          and rv["reviewer"] == "Pat Example" and rv["history"][0]["field"] == "verification_status", rv["verification_status"])
    bad_status = c.put("/api/knowledge/records/KNW-PC-000006/status", json={"status": "Gospel"})
    check("only the four verification statuses are accepted", bad_status.status_code == 400)
    knowledge._seed["version"] = "a newer seed"   # a new seed arrives: the seed tables are rebuilt, the user's tables kept
    knowledge.ensure()
    kept = knowledge.record("KNW-PC-000006")
    check("a new seed keeps what was added, edited and reviewed here", knowledge.record(kid) is not None and kept["limitations"] == "Checked on our jobs."
          and kept["verification_status"] == "Human-reviewed", kept["verification_status"])

    # 4. formulas
    refused = []
    for e in ("__import__('os').system('x')", "().__class__", "open('x')", "lambda: 1", "x[0]", "2 ** 10 ** 10 ** 10"):
        res = c.post("/api/knowledge/records", json={"category": "Project Controls", "concept": "Bad", "expr": e})
        refused.append(res.status_code == 400)
    check("anything but arithmetic on the inputs is refused", all(refused[:5]), refused)
    ev = c.post("/api/knowledge/records/KNW-FIN-000013/evaluate", json={"inputs": {"P": 1000000, "r": 0.06, "n": 20}}).get_json()
    check("a formula is evaluated from its inputs (level payment on $1M at 6% over 20 periods)", abs(ev["value"] - 87184.56) < 0.01, ev)
    ev2 = c.post("/api/knowledge/records/KNW-FIN-000013/evaluate", json={"inputs": {"P": 1}})
    check("a missing input is reported, not guessed", ev2.status_code == 400 and "missing" in ev2.get_json()["error"], ev2.get_json())

    # 5. the drawing reader and the assistant
    lib = knowledge.disciplines()
    check("the drawing reader's designators come from the library, in the reader's order",
          lib == docintel.DISCIPLINES and docintel._disciplines() is not docintel.DISCIPLINES and docintel.discipline("FP-101", "", "") == "Fire protection"
          and docintel.discipline("S-501", "", "") == "Structural", f"{len(lib or [])} designators")
    ctx = knowledge.context_for("how is the CPI and the estimate at completion worked out?")
    check("the assistant gets method notes with record ids", "[KNW-PC-" in ctx and "CPI" in ctx, ctx[:200])

    # 7. the master structure's remaining fields: symbol vectors, the sources' subject index, the seven kinds of knowledge
    sym = c.get("/api/knowledge/tables/construction_symbols?limit=500").get_json()
    drawn = [r for r in sym["rows"] if r["kind"] in ("Graphic symbol", "Line type")]
    check("every generic graphic symbol and line type carries Bidline's own vector drawing", "vector" in sym["columns"] and len(drawn) == 48
          and all((r["vector"] or "").startswith("<svg") for r in drawn), f"{sum(1 for r in drawn if r['vector'])} of {len(drawn)}")
    src = c.get("/api/knowledge/tables/knowledge_sources?limit=500").get_json()["rows"]
    kreh = next(r for r in src if r["source_id"] == "SRC-KREH")
    check("each source is indexed by subject, MasterFormat division and software module", all(r["csi_divisions"] and json.loads(r["modules"]) for r in src)
          and kreh["csi_divisions"] == "04" and 14 in json.loads(kreh["modules"]), kreh)
    kinds = [k["name"] for k in ov["kinds"]]
    check("the seven kinds of knowledge are kept apart, and every record has one", kinds == ["Textbook knowledge", "Industry standards",
          "Engineering calculations", "Project requirements", "Market pricing", "Historical project data", "AI-generated recommendations"]
          and sum(ov["by_kind"].get(k, 0) for k in kinds) == ov["records"], ov["by_kind"])
    bad = c.post("/api/knowledge/records", json={"category": "Project Controls", "concept": "Kind check", "knowledge_class": "Company gossip"})
    mine = c.post("/api/knowledge/records", json={"category": "Project Controls", "concept": "Our own productivity note"}).get_json()
    check("a record's kind must be one of the seven; your own entry is your historical data until you say otherwise",
          bad.status_code == 400 and mine["knowledge_class"] == "Historical project data", (bad.status_code, mine.get("knowledge_class")))
    cmp_ = {r["abbr"]: r["status"] for r in knowledge.compare_abbrevs([{"abbr": "EF", "meaning": "EACH FACE"}, {"abbr": "TYP", "meaning": "TYPICAL"},
                                                                       {"abbr": "BW", "meaning": "BOTTOM OF WALL"}, {"abbr": "o.c.", "meaning": "on center"}])}
    check("a project's abbreviations beside the generic ones: differs, same, project only", cmp_ == {"EF": "differs", "TYP": "same", "BW": "project only",
          "o.c.": "same"}, cmp_)
    import sqlite3   # an older library file (a seed table without this version's columns) is rebuilt with them, the user's records kept
    con = sqlite3.connect(knowledge.DB_PATH)
    with con:
        con.execute("DROP TABLE construction_symbols")
        con.execute("CREATE TABLE construction_symbols(symbol_id TEXT PRIMARY KEY, kind TEXT, symbol_text TEXT, meaning TEXT)")
        con.execute("UPDATE meta SET value='2026.01.01-old' WHERE key='seed_version'")
    con.close()
    knowledge.ensure()
    cols = [r[1] for r in sqlite3.connect(knowledge.DB_PATH).execute("PRAGMA table_info(construction_symbols)")]
    check("an older library file gets this version's columns; your records stay", "vector" in cols
          and c.get(f"/api/knowledge/records/{mine['knowledge_id']}").get_json()["concept"] == "Our own productivity note", cols)

    # 8. usage areas
    ov2 = c.get("/api/knowledge").get_json()
    uses = {u["key"]: u["records"] for u in ov2["uses"]}
    check("ten usage areas, each holding records", list(uses) == knowledge.USE_KEYS and len(uses) == 10 and all(n > 0 for n in uses.values()), uses)
    mods = {m for u in knowledge.USES for m in u[3]}
    check("every working module (2 to 44) belongs to a usage area", set(range(2, 45)) <= mods, sorted(set(range(2, 45)) - mods))
    every = c.get("/api/knowledge/search?limit=5000").get_json()
    check("every record, your own included, is filed under at least one usage area", every["records"] and all(r["uses"] for r in every["records"]),
          [r["knowledge_id"] for r in every["records"] if not r["uses"]][:5])
    tk = c.get("/api/knowledge/search?use=takeoff&q=earthwork support&limit=50").get_json()
    check("the Used for filter keeps only that area's records and still ranks by meaning",
          tk["count"] > 0 and all("takeoff" in r["uses"] for r in tk["records"]) and tk["count"] < every["count"], (tk["count"], tk["records"][:1]))
    rec = c.get(f"/api/knowledge/records/{every['records'][0]['knowledge_id']}").get_json()
    check("a record names the areas it is used for", rec["uses"] and all(u["label"] for u in rec["uses"]), rec.get("uses"))
    um = c.get("/api/knowledge/uses").get_json()
    nrm3 = um["sources"].get("SRC-BK-RICS-NRM3-2022", {}).get("counts", {})
    check("a source is filed by the records read from it: NRM 3 serves life cycle and estimating work", nrm3.get("operations", 0) > 0
          and nrm3.get("estimating", 0) > 0, nrm3)
    fin = next(a for a in um["areas"] if a["key"] == "finance")
    check("each area lists its modules and the sources behind it, read sources first", fin["modules"] and fin["sources"] and fin["sources"][0]["read"]
          and all(x["records"] >= y["records"] for x, y in zip(fin["sources"], fin["sources"][1:])), [s["source_id"] for s in fin["sources"][:3]])
    srcs = c.get("/api/knowledge/tables/knowledge_sources?limit=500").get_json()
    check("the Sources table says what each source is used for", "used_for" in srcs["columns"] and all(r["used_for"] and r["use_keys"] for r in srcs["rows"]),
          [r["source_id"] for r in srcs["rows"] if not r["used_for"]][:5])

    # 6. Excel
    x = c.get("/api/knowledge/export.xlsx")
    from openpyxl import load_workbook
    wb = load_workbook(io.BytesIO(x.data), read_only=True)
    check("the Excel export has the records, the validation and a tab per table", x.status_code == 200 and {"Read me", "Knowledge records", "Validation",
          "Sources", "Productivity", "Cost rates", "Modules A-H", "Revision history", "Source map"} <= set(wb.sheetnames), wb.sheetnames[:6])
    head = [c_.value for c_ in next(wb["Knowledge records"].iter_rows(min_row=1, max_row=1))]
    check("the export files every record by usage area and has the source map", "used for (usage areas)" in head and wb["Source map"].max_row > 50,
          (head[-1], wb["Source map"].max_row))
    print(f"\n{len(FAILS)} FAILED" if FAILS else "\nALL PASS")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
