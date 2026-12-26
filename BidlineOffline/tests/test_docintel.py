"""Builds 1-4: document register, OCR, specifications, references, addenda, conflicts, scope sheets, gaps, visual takeoff,
estimate and forecast. Run: python tests/test_docintel.py   (makes its test files with tests/make_doc_examples.py)"""
import io, json, os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_docintel_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docintel, engine, gc_tools, server, store  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

EX = os.path.join(HERE, "doc_examples")
FAILS = []

def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)

def main():
    if not os.path.exists(os.path.join(EX, "Harborview Addendum 1.pdf")):
        subprocess.run([sys.executable, os.path.join(HERE, "make_doc_examples.py")], check=True)
    c = server.app.test_client()
    pid = store.new_project({"name": "Harborview", "kind": "walls", "location": "Kearny, NJ", "state": "NJ"})["id"]
    files = [(os.path.join(HERE, "Harborview_Retaining_Walls.pdf"), "Bid set"), (os.path.join(HERE, "Harborview_Geotechnical_Report.pdf"), "Bid set"),
             (os.path.join(EX, "Harborview Project Manual - Specifications.pdf"), "Bid set"), (os.path.join(EX, "Harborview boring logs (scanned).pdf"), "Bid set"),
             (os.path.join(EX, "Harborview Addendum 1.pdf"), "auto")]
    for path, label in files:
        r = c.post(f"/api/projects/{pid}/files", data={"set": label, "files": (open(path, "rb"), os.path.basename(path))}, content_type="multipart/form-data")
        check(f"upload {os.path.basename(path)}", r.status_code == 200 and r.get_json()["added"])
    p = store.load_project(pid)
    check("an addendum file is recognised from its name", p["files"][-1]["set"] == "Addendum 1", p["files"][-1]["set"])
    engine.process(pid)
    check("read finishes", engine.JOBS[pid]["status"] == "done", engine.JOBS[pid].get("error", "")[-300:])
    p = store.load_project(pid)
    D = p["docs"]
    reg = {(r["sheet_no"], r["set"]): r for r in D["register"] if r["sheet_no"]}
    # Build 1
    check("register lists every drawing with its title", reg[("C-501", "Bid set")]["title"].startswith("RETAINING WALL SCHEDULE"))
    check("disciplines classified", reg[("S-302", "Bid set")]["discipline"] == "Structural" and reg[("L-101", "Bid set")]["discipline"] == "Landscape")
    check("specification pages typed", D["counts"]["spec_sections"] == 6, D["counts"])
    check("sheet references resolve", D["counts"]["refs"] >= 30 and D["counts"]["refs_broken"] == 0, D["counts"])
    hits = c.get(f"/api/projects/{pid}/search?q=geogrid").get_json()
    check("full-text search over the pages", any(h["sheet_no"] == "S-302" for h in hits))
    # Build 2
    ocr = [s for s in p["sheets"] if s.get("text_method") == "ocr"]
    check("scanned pages read by OCR", len(ocr) == 2 and all(s.get("doc_type") == "report" for s in ocr), [s.get("doc_type") for s in ocr])
    sec = {x["section"]: x for x in D["specs"]}
    check("spec requirements extracted", sec["03 30 00"]["counts"]["submittal"] >= 3 and "ASTM A775" in sec["03 30 00"]["standards"])
    trades = {t["id"] for t in p["scope"]["trades"]}
    check("trade scope sheets built", {"03-concrete", "32-walls", "31-support", "31-earthwork"} <= trades, sorted(trades))
    check("building trades left off a geotechnical job", "26-electrical" not in trades)
    # Build 4
    revs = {r["sheet_no"]: r for r in D["revisions"]}
    check("revision tracking: C-501 superseded by Addendum 1", len(revs["C-501"]["versions"]) == 2 and revs["C-501"]["versions"][-1]["set"] == "Addendum 1")
    ch = next(x for x in D["changes"] if x.get("sheet_no") == "C-501")
    check("addendum comparison finds 340 -> 380", any(t["kind"] == "number changed" and t["old"] == "340" and t["new"] == "380" for t in ch["text"]))
    check("changed drawing areas located", len(ch["boxes"]) >= 1)
    rw2 = next(w for w in p["walls"]["walls"] if w["id"] == "RW-2")
    check("wall reading uses the current sheets", rw2["length"] == 380.0, rw2["length"])
    wc = p["forecast"]["wall_changes"]
    check("addendum quantity change carried to the forecast", any(w["wall"] == "RW-2" and w["face_after"] > w["face_before"] for w in wc))
    con = [x["summary"] for x in D["conflicts"]]
    check("conflict: drawings 4,500 psi vs spec 4,000 psi", any("4,500 psi" in x and "4,000 psi" in x for x in con), con)
    check("conflict: section 31 23 19 missing", any("31 23 19" in x for x in con))
    # the project's own legend and abbreviations: read from G-002, beside the library's generic meanings, which they override
    L = D["legend"]
    ab = {a["abbr"]: a for a in L["abbrevs"]}
    check("abbreviation list read from G-002", len(ab) == 22 and ab["AASHTO"]["meaning"].startswith("AMERICAN ASSOCIATION") and ab["CJ"]["sheet"] == "G-002",
          sorted(ab))
    check("CJ and EF differ from the generic library: the project's meaning governs", ab["CJ"]["status"] == "differs" and ab["EF"]["status"] == "differs"
          and ab["EF"]["library"][0]["meaning"] == "Exhaust fan" and ab["EF"]["meaning"] == "EACH FACE", (ab["CJ"].get("status"), ab["EF"].get("status")))
    check("same meanings and project-only abbreviations told apart", ab["TYP"]["status"] == "same" and ab["O.C."]["status"] == "same"
          and ab["SRW"]["status"] == "project only" and ab["H"]["status"] == "project only")
    sy = {y["text"]: y for y in L["symbols"]}
    check("legend symbols read with their drawings (G-002 and the paver legend on L-101)", {"PROPERTY LINE", "EXISTING CONTOUR", "BUILDING"} <= set(sy)
          and len(sy) == 11 and all(y["svg"].startswith("<svg") and "<path" in y["svg"] for y in sy.values()), sorted(sy))
    check("the property line is drawn dashed, as on the sheet", "stroke-dasharray" in sy["PROPERTY LINE"]["svg"])
    check("legend counts on the documents", D["counts"]["abbrevs"] == 22 and D["counts"]["abbrevs_differ"] == 2 and D["counts"]["legend_symbols"] == 11,
          {k: D["counts"].get(k) for k in ("abbrevs", "abbrevs_differ", "legend_symbols")})
    check("the assistant is given the project's meanings", "EF = EACH FACE (not the generic exhaust fan)" in gc_tools.project_brief(p))
    old_p = store.load_project(pid)   # a project read before legends were kept: the re-index reads them from the stored files
    for x in old_p["sheets"]:
        x.pop("legend", None)
    old_p.pop("docs", None)
    docintel.analyze(old_p, pid)
    check("re-indexing an older project reads its legend", old_p["docs"]["counts"]["abbrevs"] == 22 and len(old_p["docs"]["legend"]["symbols"]) == 11)
    legend_layouts()
    r = c.post(f"/api/projects/{pid}/rfis/draft").get_json()
    subj = [x["subject"] for x in r["project"]["rfis"]]
    check("RFIs drafted from conflicts, gaps and the addendum", any("Concrete strength" in s for s in subj) and any(s.startswith("Scope:") for s in subj)
          and any("sheets not received" in s for s in subj), subj[-6:])
    gaps = r["project"]["gaps"]
    check("scope gaps found", any(g["severity"] == "high" for g in gaps), len(gaps))
    # Build 3: visual takeoff with traceability
    s = next(x for x in p["sheets"] if x.get("sheet_no") == "C-201")
    r = c.post(f"/api/projects/{pid}/measures", json={"sid": s["id"], "kind": "length", "points": [[100, 100], [100 + s["ppf"] * 100, 100]],
                                                     "code": "CONC-WALL", "conv": "1.5 x 12", "label": "RW-1 stem"}).get_json()
    v = next(t for t in r["takeoff"] if t["method"] == "visual")
    check("length x section -> CY (100 LF x 1.5 x 12 / 27 = 66.67)", abs(v["qty"] - 66.67) < 0.05, v["qty"])
    check("line traced to sheet, page and measurement", v["trace"][0]["sheet_no"] == "C-201" and v["trace"][0]["page"] == 4 and v["trace"][0]["mid"])
    check("material and labor priced", v["mat_unit"] > 0 and v["lab_unit"] > 0)
    r = c.put(f"/api/projects/{pid}/sheets/{s['id']}/calibrate", json={"points": [[0, 0], [200, 0]], "distance": "50'"}).get_json()
    check("calibration rescales the measurement", abs(next(t for t in r["takeoff"] if t["method"] == "visual")["qty"] - 60.0) < 0.05)
    for name in ("register.xlsx", "scope.xlsx", "estimate.xlsx"):
        rr = c.get(f"/api/projects/{pid}/{name}")
        ok = rr.status_code == 200
        if ok:
            wb = load_workbook(io.BytesIO(rr.data))
            ok = len(wb.sheetnames) >= 3
        check(f"Excel {name}", ok, wb.sheetnames if ok else rr.status_code)
    g = gaps[0]["id"]
    f = c.put(f"/api/projects/{pid}/gaps/{g}", json={"allowance": 10000, "carry": True}).get_json()["forecast"]
    check("carried allowance raises the forecast", f["fac"] - f["baseline"] >= 10000 - 1)
    pc = c.get(f"/api/projects/{pid}/forecast/pcos").get_json()
    check("change items for the estimator's PCO log", any(x["sub"] == 10000 for x in pc), pc)
    tk = [t for t in store.load_project(pid)["takeoff"] if t["method"] == "visual"]
    r = c.put(f"/api/projects/{pid}/takeoff", json={"items": [t for t in store.load_project(pid)["takeoff"] if t["method"] != "visual"]}).get_json()
    check("deleting a visual line deletes its measurement", not r.get("measures") and not any(t["method"] == "visual" for t in r["takeoff"]))
    print(f"\n{len(FAILS)} failed" if FAILS else "\nall passed")
    return 1 if FAILS else 0

def legend_layouts():
    """Abbreviation lists laid out other ways: two columns beside a title block, one-line entries, and one abbreviation defined
    two ways in the same set (a conflict)."""
    import pymupdf
    doc = pymupdf.open()
    g1 = doc.new_page(width=1224, height=792)
    g1.insert_text((100, 100), "ABBREVIATIONS", fontsize=14)
    for i, (a, m, b, n) in enumerate([("AFF", "ABOVE FINISHED FLOOR", "GWB", "GYPSUM WALLBOARD"), ("CJ", "CONTROL JOINT", "HM", "HOLLOW METAL"),
                                      ("CMU", "CONCRETE MASONRY UNIT", "SIM", "SIMILAR"), ("DN", "DOWN", "VIF", "VERIFY IN FIELD"),
                                      ("EQ", "EQUAL", "WWF", "WELDED WIRE FABRIC")]):
        y = 125 + 15 * i
        g1.insert_text((100, y), a, fontsize=8.5)
        g1.insert_text((160, y), m, fontsize=8.5)
        g1.insert_text((420, y), b, fontsize=8.5)
        g1.insert_text((480, y), n, fontsize=8.5)
    for i, (k, v) in enumerate([("DATE", "11/20/2026"), ("DRAWN", "PX"), ("SCALE", "NONE")]):   # a title block: not abbreviations
        g1.insert_text((900, 125 + 15 * i), k, fontsize=8.5)
        g1.insert_text((992, 125 + 15 * i), v, fontsize=8.5)
    g1.insert_text((100, 400), "GENERAL NOTES", fontsize=14)
    g1.insert_text((100, 425), "1. EF ON THESE SHEETS IS NOT AN ABBREVIATION LIST.", fontsize=8.5)
    g2 = doc.new_page(width=1224, height=792)
    g2.insert_text((100, 100), "LIST OF ABBREVIATIONS", fontsize=12)
    g2.insert_text((100, 125), "CJ = CONSTRUCTION JOINT", fontsize=8.5)
    g2.insert_text((100, 140), "T.O.S. - TOP OF STEEL", fontsize=8.5)
    r1, r2 = docintel.read_legend(doc[0]), docintel.read_legend(doc[1])
    a1 = {a["abbr"]: a["meaning"] for a in r1.get("abbrevs", [])}
    check("two-column abbreviation list read, the title block left out", len(a1) == 10 and a1["WWF"] == "WELDED WIRE FABRIC" and "DATE" not in a1, a1)
    check("notes below the list are not read as abbreviations", "1." not in a1 and "GENERAL" not in " ".join(a1))
    a2 = {a["abbr"]: a["meaning"] for a in r2.get("abbrevs", [])}
    check("one-line entries (CJ = ..., T.O.S. - ...) read", a2 == {"CJ": "CONSTRUCTION JOINT", "T.O.S.": "TOP OF STEEL"}, a2)
    sheets = [{"id": "1-1", "sheet_no": "G-001", "file": "x.pdf", "page": 1, "doc_type": "drawing", "legend": r1},
              {"id": "1-2", "sheet_no": "G-002", "file": "x.pdf", "page": 2, "doc_type": "drawing", "legend": r2}]
    lg, conf = docintel.project_legend(sheets)
    cj = next(a for a in lg["abbrevs"] if a["abbr"] == "CJ")
    check("one abbreviation defined two ways is a conflict to ask about", len(conf) == 1 and "CONTROL JOINT" in conf[0]["summary"]
          and "CONSTRUCTION JOINT" in conf[0]["summary"] and cj["also"] == [{"meaning": "CONSTRUCTION JOINT", "sheet": "G-002"}], conf)
    check("matching the library: CJ = control joint is the generic meaning", cj["status"] == "same" and
          next(a for a in lg["abbrevs"] if a["abbr"] == "AFF")["status"] == "same")


if __name__ == "__main__":
    sys.exit(main())
