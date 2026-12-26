"""Allowances and alternates read from the bid documents, carried into the forecast and the proposal.
Run: python tests/test_biditems.py   (makes its own small project manual, bid form and addendum PDFs)"""
import io, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_biditems_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import billing, biditems, engine, server, store  # noqa: E402
import pymupdf  # noqa: E402
from openpyxl import load_workbook  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


ALW = """SECTION 01 21 00 - ALLOWANCES
PART 1 - GENERAL
1.1 SUMMARY
A. This Section includes administrative and procedural requirements governing allowances.
B. Allowances shall include the cost to the Contractor of specified products delivered to the site.
1.5 SCHEDULE OF ALLOWANCES
A. Allowance No. 1: Lump-Sum Allowance: Include the sum of $25,000 for exterior building signage.
B. Allowance No. 2: Unit-Cost Allowance: Include a unit-cost allowance of $4.50 per square foot for carpet tile, furnished.
C. Allowance No. 3: Contingency Allowance: Include a contingency allowance of $50,000 for use according to Owner's instructions.
D. Allowance No. 4: Quantity Allowance: Include 150 cubic yards of rock excavation and disposal.
END OF SECTION 01 21 00"""
ALT = """SECTION 01 23 00 - ALTERNATES
PART 1 - GENERAL
1.1 SUMMARY
A. The Contractor may propose alternate methods of shoring for review.
PART 3 - EXECUTION
3.1 SCHEDULE OF ALTERNATES
A. Alternate No. 1: Roofing.
1. Base Bid: Modified bitumen roofing system.
2. Alternate: Fully adhered TPO roofing system.
B. Alternate No. 2: Deduct the segmental retaining wall cap and provide a cast-in-place cap.
C. Alternate No. 3: Add a second layer of geogrid at Wall W-2.
END OF SECTION 01 23 00"""
BID = """BID FORM
ALTERNATES
ADD ALTERNATE NO. 1 - TPO roofing: ______________ Dollars ($____________)
DEDUCT ALTERNATE NO. 2 - Cast-in-place cap: ______________ Dollars ($____________)
ADD ALTERNATE NO. 3 - Second geogrid layer: ______________ Dollars ($____________)
ALLOWANCES
The Base Bid includes the allowances stated in Section 01 21 00."""
ADD = """ADDENDUM NO. 1
1. Section 01 21 00, Allowance No. 1: revise the signage allowance as follows.
Allowance No. 1: Lump-Sum Allowance: Include the sum of $30,000 for exterior building signage.
2. Provide an allowance of $7,500 for testing and inspection services."""


def pdf(path, pages):
    d = pymupdf.open()
    for text in pages:
        pg = d.new_page(width=612, height=792)
        y = 60
        for ln in text.splitlines():
            pg.insert_text((54, y), ln, fontsize=9)
            y += 13
    d.save(path)


def main():
    # ---------------------------------------------------------------- the reader on its own
    pages = [{"sid": "a", "where": "01 21 00", "set": "Bid set", "doc_type": "spec", "section": "01 21 00", "text": ALW},
             {"sid": "b", "where": "01 23 00", "set": "Bid set", "doc_type": "spec", "section": "01 23 00", "text": ALT},
             {"sid": "c", "where": "Bid form", "set": "Bid set", "doc_type": "bid document", "section": "", "text": BID},
             {"sid": "d", "where": "Addendum 1", "set": "Addendum 1", "doc_type": "addendum", "section": "", "text": ADD}]
    R = biditems.extract(pages)
    al = {a["id"]: a for a in R["allowances"]}
    at = {a["id"]: a for a in R["alternates"]}
    check("four numbered allowances and one stated in a sentence", sorted(al) == ["ALW-1", "ALW-2", "ALW-3", "ALW-4", "ALW-testing-and-inspection-services"], sorted(al))
    check("lump sum: description and amount", al["ALW-1"]["desc"] == "exterior building signage" and al["ALW-1"]["type"] == "lump sum")
    check("an addendum's new amount stands, the old one is kept", al["ALW-1"]["amount"] == 30000 and al["ALW-1"]["history"][0]["amount"] == 25000
          and [s["where"] for s in al["ALW-1"]["sources"]] == ["01 21 00", "Addendum 1"])
    check("unit-cost allowance: $4.50 per SF", al["ALW-2"]["type"] == "unit cost" and al["ALW-2"]["amount"] == 4.5 and al["ALW-2"]["unit"] == "SF")
    check("contingency allowance", al["ALW-3"]["type"] == "contingency" and al["ALW-3"]["amount"] == 50000)
    check("quantity allowance: 150 CY, no price", al["ALW-4"]["type"] == "quantity" and al["ALW-4"]["qty"] == 150 and al["ALW-4"]["unit"] == "CY" and al["ALW-4"]["amount"] is None)
    check("three alternates, spec and bid form merged", sorted(at) == ["ALT-1", "ALT-2", "ALT-3"] and len(at["ALT-1"]["sources"]) == 2)
    check("alternate base bid and alternate scope", at["ALT-1"]["base"] == "Modified bitumen roofing system" and at["ALT-1"]["alt"] == "Fully adhered TPO roofing system")
    check("add / deduct read", at["ALT-1"]["type"] == "add" and at["ALT-2"]["type"] == "deduct" and at["ALT-3"]["type"] == "add")
    check("bid-form blanks are not part of a description", "Dollars" not in at["ALT-1"]["desc"] and "$" not in at["ALT-1"]["desc"], at["ALT-1"]["desc"])
    none = biditems.extract([{"sid": "x", "where": "x", "set": "Bid set", "doc_type": "spec", "section": "",
                              "text": "ALLOWANCES\nALTERNATES\nAllowances shall include delivery.\nThe Contractor may propose alternate methods.\nAlternate Bid Form attached."}])
    check("headings and prose are not read as items", not none["allowances"] and not none["alternates"], none)
    # ---------------------------------------------------------------- end to end: upload, read, Review, forecast, proposal
    tmp = tempfile.mkdtemp(prefix="bidline_biditems_docs_")
    man, bid, add = (os.path.join(tmp, n) for n in ("Project Manual - Division 01.pdf", "Bid Form.pdf", "Addendum 1.pdf"))
    pdf(man, [ALW, ALT])
    pdf(bid, [BID])
    pdf(add, [ADD])
    c = server.app.test_client()
    pid = store.new_project({"name": "Allowances", "kind": "walls", "location": "Kearny, NJ", "state": "NJ"})["id"]
    for path, label in [(man, "Bid set"), (bid, "Bid set"), (add, "Addendum 1")]:
        r = c.post(f"/api/projects/{pid}/files", data={"set": label, "files": (open(path, "rb"), os.path.basename(path))}, content_type="multipart/form-data")
        check(f"upload {os.path.basename(path)}", r.status_code == 200, r.status_code)
    engine.process(pid)
    check("read finishes", engine.JOBS[pid]["status"] == "done", engine.JOBS[pid].get("error", "")[-300:])
    p = store.load_project(pid)
    D = p["docs"]
    types = sorted({s.get("doc_type") for s in p["sheets"]})
    check("spec, bid form and addendum pages typed", {"spec", "bid document", "addendum"} <= set(types), types)
    B = D.get("bid_items") or {}
    check("allowances and alternates read from the uploaded documents", len(B.get("allowances", [])) == 5 and len(B.get("alternates", [])) == 3
          and D["counts"]["allowances"] == 5 and D["counts"]["alternates"] == 3, (len(B.get("allowances", [])), len(B.get("alternates", []))))
    a1 = next(a for a in B["allowances"] if a["id"] == "ALW-1")
    check("the addendum's signage amount ($30,000) stands", a1["amount"] == 30000 and a1["history"] and a1["sources"][0]["section"] == "01 21 00", a1)
    S = c.get(f"/api/projects/{pid}/bid_items").get_json()
    sa = {a["id"]: a for a in S["allowances"]}
    check("lump-sum and contingency allowances carried by default; unit and quantity ones wait for a quantity or price",
          sa["ALW-1"]["carry"] and sa["ALW-3"]["carry"] and not sa["ALW-2"]["carry"] and not sa["ALW-4"]["carry"])
    p = store.load_project(pid)
    fc = {i["id"]: i for i in p["forecast"]["items"]}
    check("carried allowances are in the forecast", fc.get("ALW-1", {}).get("amount") == 30000 and fc["ALW-3"]["amount"] == 50000
          and fc["ALW-1"]["source"] == "Bid documents", sorted(fc))
    base_alw = p["forecast"]["allowances"]
    checks = billing.check(p)
    check("the proposal checklist flags 3 unpriced alternates", any("3 alternates" in x for x in checks), checks)
    r = c.put(f"/api/projects/{pid}/bid_items/ALW-2", json={"qty": 6000})
    j = r.get_json()
    a2 = next(a for a in j["items"]["allowances"] if a["id"] == "ALW-2")
    check("a quantity for the unit-cost allowance: 6,000 SF x $4.50 = $27,000", r.status_code == 200 and a2["carried_amount"] == 27000 and not a2["carry"])
    j = c.put(f"/api/projects/{pid}/bid_items/ALW-2", json={"carry": True}).get_json()
    check("carrying it raises the forecast's allowances by $27,000", abs(j["forecast"]["allowances"] - base_alw - 27000) < 0.01, (j["forecast"]["allowances"], base_alw))
    j = c.put(f"/api/projects/{pid}/bid_items/ALW-3", json={"carry": False}).get_json()
    check("an allowance can be left out", abs(j["forecast"]["allowances"] - base_alw + 23000) < 0.01)
    c.put(f"/api/projects/{pid}/bid_items/ALT-1", json={"price": "18,500"})
    c.put(f"/api/projects/{pid}/bid_items/ALT-2", json={"price": 6200})
    check("a price that is not a number is refused", c.put(f"/api/projects/{pid}/bid_items/ALT-3", json={"price": "abc"}).status_code == 400)
    check("an item that is not in the documents is refused", c.put(f"/api/projects/{pid}/bid_items/ALT-9", json={"price": 1}).status_code == 404)
    p = store.load_project(pid)
    Bs = billing.estimate_basis(p)
    alts = {a["desc"]: a["amount"] for a in Bs["alternates"]}
    check("priced alternates go into the proposal, the deduct as a credit", alts.get("Alternate 1: TPO roofing") == 18500
          and any(v == -6200 and k.startswith("Alternate 2: Deduct") for k, v in alts.items()), alts)
    alws = {a["desc"]: a["amount"] for a in Bs["allowances"]}
    check("carried allowances go into the proposal", alws.get("Allowance 1: exterior building signage") == 30000 and alws.get("Allowance 2: carpet tile, furnished") == 27000
          and not any(k.startswith("Allowance 3") for k in alws), alws)
    checks = billing.check(p)
    check("checklist now names the one unpriced alternate and the allowances not carried", any("1 alternate with" in x for x in checks)
          and any("not carried" in x for x in checks), checks)
    r = c.get(f"/api/projects/{pid}/register.xlsx")
    wb = load_workbook(io.BytesIO(r.data))
    ws = wb["Allowances & Alternates"] if "Allowances & Alternates" in wb.sheetnames else None
    vals = [str(x.value) for row in ws.iter_rows() for x in row if x.value is not None] if ws else []
    check("review workbook has the Allowances & Alternates sheet", ws is not None and "ALW-1" in vals and "ALT-2" in vals, wb.sheetnames)
    page = c.get("/").data.decode("utf-8", "replace")
    check("Review has the Allowances & alternates tab", 'sel.rtab==="bid"' in page and "/bid_items/" in page)
    print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
