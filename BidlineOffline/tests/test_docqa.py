"""Questions to the documents (cited answers, with and without the local AI), hits highlighted on the page (text layer and
OCR), unreadable pages, the documents by CSI division, and the review workbook's new sheets.
Run: python tests/test_docqa.py"""
import io, os, re, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_docqa_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import docintel, engine, server, store, vision  # noqa: E402
import pymupdf  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

EX = os.path.join(HERE, "doc_examples")
FAILS = []

def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)

def odd_pages():
    """A two-page PDF: one blank page, and one picture with no words on it."""
    d = pymupdf.open()
    d.new_page(width=612, height=792)
    pg = d.new_page(width=612, height=792)
    for i in range(14):
        pg.draw_rect(pymupdf.Rect(40 + i * 35, 80 + i * 30, 160 + i * 28, 260 + i * 25), color=(0.1, 0.1, 0.1), fill=(0.55, 0.6, 0.65), width=3)
        pg.draw_circle((300, 420), 40 + i * 9, color=(0.2, 0.2, 0.2), width=2)
    pix = pg.get_pixmap(dpi=110)
    d2 = pymupdf.open()
    d2.new_page(width=612, height=792)
    p2 = d2.new_page(width=612, height=792)
    p2.insert_image(p2.rect, stream=pix.tobytes("png"))
    path = os.path.join(tempfile.mkdtemp(), "Site photos (scanned).pdf")
    d2.save(path)
    return path

def main():
    if not os.path.exists(os.path.join(EX, "Harborview Addendum 1.pdf")):
        subprocess.run([sys.executable, os.path.join(HERE, "make_doc_examples.py")], check=True)
    c = server.app.test_client()
    pid = store.new_project({"name": "Harborview", "kind": "walls", "location": "Kearny, NJ", "state": "NJ"})["id"]
    for path in [os.path.join(HERE, "Harborview_Retaining_Walls.pdf"), os.path.join(EX, "Harborview Project Manual - Specifications.pdf"),
                 os.path.join(EX, "Harborview boring logs (scanned).pdf"), odd_pages()]:
        r = c.post(f"/api/projects/{pid}/files", data={"set": "Bid set", "files": (open(path, "rb"), os.path.basename(path))}, content_type="multipart/form-data")
        check(f"upload {os.path.basename(path)}", r.status_code == 200 and r.get_json()["added"])
    engine.process(pid)
    check("read finishes", engine.JOBS[pid]["status"] == "done", engine.JOBS[pid].get("error", "")[-300:])
    p = store.load_project(pid)
    D = p["docs"]

    # unreadable pages
    un = [x for x in D["conflicts"] if x["type"] == "unreadable page"]
    blank = [x for x in un if "looks blank" in x["summary"]]
    pic = [x for x in un if "looks blank" not in x["summary"]]
    check("a blank page and a picture without words are both flagged as unreadable", len(blank) == 1 and len(pic) == 1 and D["counts"]["unreadable"] == 2,
          [(x["severity"], x["summary"][:60]) for x in un])
    check("the blank page is low priority, the picture medium", blank and blank[0]["severity"] == "low" and pic and pic[0]["severity"] == "medium")
    reg_none = [x for x in D["register"] if x["text_method"] == "none"]
    check("the register marks both pages as having no text", len(reg_none) == 2, [x["file"] for x in reg_none])
    r = c.post(f"/api/projects/{pid}/conflicts/{pic[0]['id']}/rfi")
    rf = r.get_json()["project"]["rfis"][-1] if r.status_code == 200 else {}
    check("an unreadable page becomes an RFI asking for a legible copy", r.status_code == 200 and "legible" in rf.get("question", ""), rf.get("question", "")[:120])

    # questions, answered from the pages' own words (no local AI here)
    def ask(q, ai=True):
        r = c.post(f"/api/projects/{pid}/ask", json={"q": q, "ai": ai})
        return r.get_json()["result"] if r.status_code == 200 else {"error": r.get_json()}
    a = ask("What concrete strength is required for the retaining walls?")
    txt = " ".join(b["text"] for b in a.get("bullets", []))
    check("concrete strength: answered from Section 03 30 00 with the figure quoted", a.get("found") and "03 30 00" in a["cites"][0]["label"] and "4,000 psi" in txt,
          f"{a.get('cites', [{}])[0].get('label')} | {txt[:140]}")
    check("each point is cited to a numbered page", a["bullets"] and all(1 <= n <= len(a["cites"]) for b in a["bullets"] for n in b["cite"]))
    check("the words to highlight are taken from the pages", "concrete" in a["terms"], a["terms"])
    a2 = ask("How must the wall backfill be compacted?")
    txt2 = " ".join(b["text"] for b in a2["bullets"])
    labs = [x["label"] for x in a2["cites"][:3]]
    check("compaction: the 95 percent requirement, from the earthwork or wall section", "95 percent" in txt2 and any("31 23 00" in l or "32 32 23" in l for l in labs), f"{labs} | {txt2[:160]}")
    a3 = ask("soldier pile steel grade")
    check("steel grade for soldier piles: ASTM A572 Grade 50", "A572" in " ".join(b["text"] for b in a3["bullets"]), a3["bullets"][:1])
    a4 = ask("What finish is specified for the elevator cab interior?")
    check("a question the documents do not answer says so and offers it as an RFI", not a4["found"] and a4["follow_up"], a4["answer"])
    a5 = ask("Who pays for undercutting unsuitable subgrade?")
    check("unit price work: undercut is paid by unit price", "unit price" in " ".join(b["text"] for b in a5["bullets"]).lower(), a5["bullets"][:1])
    h = c.get(f"/api/projects/{pid}/ask").get_json()["qa"]
    check("the questions are kept with the project, newest first", [x["id"] for x in h[:5]] == ["Q005", "Q004", "Q003", "Q002", "Q001"], [x["id"] for x in h])
    r = c.post(f"/api/projects/{pid}/ask/Q004/rfi")
    rf = r.get_json()["project"]["rfis"][-1] if r.status_code == 200 else {}
    check("an unanswered question becomes an RFI", r.status_code == 200 and "elevator" in rf.get("question", "").lower(), rf.get("question", "")[:120])

    # the local AI words the answer from the numbered extracts, and must cite them
    real_status, real_chat = vision.status, vision.chat_json
    seen = {}
    try:
        vision.status = lambda url: {"ok": True, "models": ["test"]}
        def fake(url, model, prompt, **kw):
            seen["prompt"] = prompt
            return {"answer": "Class A concrete, 4,000 psi at 28 days, air entrained [1].", "cited": [1], "confidence": "high", "follow_up": ""}
        vision.chat_json = fake
        a6 = ask("What concrete strength is required for the retaining walls?")
        check("with the local AI: a worded answer that cites the extracts", a6["method"] == "ai" and "[1]" in a6["answer"] and a6["confidence"] == "high", a6.get("answer"))
        check("the AI is given only the numbered extracts and told to cite them", "[1] (" in seen.get("prompt", "") and "ONLY the numbered" in seen.get("prompt", ""))
        vision.chat_json = lambda url, model, prompt, **kw: {"answer": "It is 5,000 psi.", "cited": [], "confidence": "high"}
        a7 = ask("What concrete strength is required for the retaining walls?")
        check("an AI answer that cites nothing is not used: the pages' own sentences answer instead", a7["method"] == "extract" and "cited none" in a7.get("ai_error", ""), a7.get("ai_error"))
        a8 = ask("What concrete strength is required for the retaining walls?", ai=False)
        check("the AI can be switched off per question", a8["method"] == "extract" and "ai_error" not in a8)
    finally:
        vision.status, vision.chat_json = real_status, real_chat

    # hits highlighted on the page
    p = store.load_project(pid)
    spec = next(s for s in p["sheets"] if "SECTION 03 30 00" in docintel.page_text(pid, s["id"])[:200])
    rr = c.get(f"/api/projects/{pid}/sheets/{spec['id']}/find?q=" + "4,000 psi|concrete").get_json()["rects"]
    check("search hits on a PDF page come back as rectangles inside the page", rr and all(0 <= x0 < x1 <= spec["w"] + 1 and 0 <= y0 < y1 <= spec["h"] + 1 for x0, y0, x1, y1 in rr),
          f"{len(rr)} rects, page {spec['w']}x{spec['h']}")
    scan = next((s for s in p["sheets"] if s.get("text_method") == "ocr" and "boring" in s["file"].lower()), None)
    word = None
    if scan:
        t = docintel.page_text(pid, scan["id"])
        word = next((w for w in re.findall(r"[A-Za-z]{7,}", t)), None)
    rr2 = c.get(f"/api/projects/{pid}/sheets/{scan['id']}/find?q={word}").get_json()["rects"] if scan and word else []
    check("on a scanned page the OCR words are found too", bool(rr2), f"{scan and scan['id']} {word} {len(rr2)}")

    # documents by division
    dv = {x["div"]: x for x in c.get(f"/api/projects/{pid}/docs/divisions").get_json()}
    check("divisions: concrete (03), earthwork (31), exterior (32) and utilities (33) gather their sections",
          "03 30 00" in [s["section"] for s in dv.get("03", {}).get("specs", [])] and {"31 23 00", "31 50 00"} <= {s["section"] for s in dv.get("31", {}).get("specs", [])}
          and "32 32 23" in [s["section"] for s in dv.get("32", {}).get("specs", [])] and dv.get("33"), sorted(dv))
    check("divisions: the civil drawings appear under earthwork and exterior improvements", dv.get("32", {}).get("sheets") and dv.get("31", {}).get("sheets"),
          [len(dv.get(d, {}).get("sheets", [])) for d in ("31", "32")])

    # the review workbook
    r = c.get(f"/api/projects/{pid}/register.xlsx")
    wb = load_workbook(io.BytesIO(r.data))
    check("the review workbook adds Review Log, By Division, Questions and Page Text", {"Review Log", "By Division", "Questions", "Page Text"} <= set(wb.sheetnames), wb.sheetnames)
    lg = wb["Review Log"]
    kinds = [lg.cell(row=rr_, column=2).value for rr_ in range(5, lg.max_row + 1)]
    check("the review log lists the unreadable pages, the other findings and the open question, each Open", kinds.count("unreadable page") == 2 and "open question" in kinds
          and all(lg.cell(row=rr_, column=8).value == "Open" for rr_ in range(5, lg.max_row + 1)), sorted(set(kinds)))
    qs = wb["Questions"]
    check("the questions sheet holds every question with its cited pages", qs.cell(row=5, column=1).value == "Q008" and "[1]" in (qs.cell(row=5, column=7).value or ""),
          [qs.cell(row=5, column=k).value for k in (1, 3)])
    pt = wb["Page Text"]
    n_pages = len(p["sheets"])
    check("the page text sheet has a row for every page, with its text", pt.max_row - 4 == n_pages and any("4,000 psi" in (pt.cell(row=rr_, column=8).value or "") for rr_ in range(5, pt.max_row + 1)),
          f"{pt.max_row - 4} rows for {n_pages} pages")
    print("\nall passed" if not FAILS else f"\n{len(FAILS)} FAILED")
    return 1 if FAILS else 0

if __name__ == "__main__":
    sys.exit(main())
