"""AI learning: every practice track and level generates with its key; the readers on the easy and medium documents;
teaching from the key improves a hard set and a new one; the importer's unit conversion, duplicates and far-off
flags; hand matches; a corrected bid teaching the proposal reader; a practice price run that never touches your data."""
import io, os, sys, tempfile, time
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bl_learn_")
os.environ["BIDLINE_NO_LAUNCH"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import learngen, learnlab, ml, readers, store

N = 0


def ok(cond, msg):
    global N
    assert cond, msg
    N += 1
    print("PASS", msg)


def main():
    for tr in learngen.TRACKS:
        for lv in learngen.LEVELS:
            o = learngen.generate(tr, lv, 5)
            ok(len(o["files"]) >= 2 and o["files"][-1][0] == "Answer key.json" and (o["key"].get("rows") or o["key"].get("docs")), f"{tr} {lv}: files and a key")

    # the readers read the easy and medium documents right before any teaching
    for tr in ("quotes", "specs"):
        for lv in ("easy", "medium"):
            sid = learnlab.new_set(tr, lv, 9)["id"]
            r = learnlab.run(sid)
            ok(r["score"] >= 99, f"{tr} {lv}: read {r['score']}% right with no teaching")
    sid = learnlab.new_set("proposals", "easy", 9)["id"]
    ok(learnlab.run(sid)["score"] >= 99, "proposals easy: read right with no teaching")

    # hard: teach from the key, then the same set and a new one read better
    for tr in ("proposals", "quotes", "specs"):
        sid = learnlab.new_set(tr, "hard", 21)["id"]
        r1 = learnlab.run(sid)
        t = learnlab.teach(sid)
        r2 = learnlab.run(sid)
        r3 = learnlab.run(learnlab.new_set(tr, "hard", 22)["id"])
        ok(r1["score"] < 100 and t["count"] > 0 and r2["score"] > r1["score"] and r3["score"] > r1["score"],
           f"{tr} hard: {r1['score']}% -> taught {t['count']} -> {r2['score']}% (a new set {r3['score']}%)")
    mem = learnlab.memory()
    ok(mem["cues"] and mem["examples"] and all(c["source"] == "practice" for c in mem["cues"]), "what it learned is kept, marked practice")
    ex = readers.examples("proposal", "Total Base Bid $120,000 Voluntary alternate 1 — Delete stair painting: DEDUCT $2,000")
    ok(ex and "amount" in ex[0]["output"], "the closest worked example comes back for the local AI's prompt")
    n = learnlab.forget_practice()
    ok(n > 0 and not learnlab.memory()["cues"], "forgetting practice learning")

    # the importer: units, duplicates, far-off prices, hand matches
    rows = [{"Description": "5/8 FC GWB 4x10", "Unit": "MSF", "Unit Cost": 520.0, "Qty": 4, "State": "NJ", "Date": "2026-10-01"},
            {"Description": "5/8 FC GWB 4x10", "Unit": "MSF", "Unit Cost": 520.0, "Qty": 4, "State": "NJ", "Date": "2026-10-01"},
            {"Description": "REBAR FABRICATED", "Unit": "LB", "Unit Cost": 11.0, "Qty": 900, "State": "NJ", "Date": "2026-10-01"},
            {"Description": "WIDGT BRACKET ZINC", "Unit": "EA", "Unit Cost": 640, "Qty": 3, "State": "NJ", "Date": "2026-10-01"}]
    db = os.path.join(os.environ["BIDLINE_HOME"], "practice.sqlite")
    r = ml.import_records(rows, "price", "NJ", db_path=db, skip_outliers=True, detail=True)
    st = [o["status"] for o in r["rows"]]
    ok(r["converted"] == 1 and abs(r["rows"][0]["cost"] - 0.52) < 1e-9, "a price per MSF goes in per SF")
    ok(st[1] == "duplicate" and st[2] == "price far off" and st[3] == "unmatched", "a repeated row, a price 10x off and an unknown item")
    ml.add_alias("WIDGT BRACKET ZINC", "hardware")
    ok(ml.Matcher().match("WIDGT BRACKET ZINC")[0] == "hardware" and ml.Matcher().match("WIDGT BRACKET ZlNC")[0] == "hardware", "a hand match, and the same words with a typo")
    ml.add_alias("SKYLIGHT 4X4 CURB MOUNT", "")
    ok(ml.Matcher().match("SKYLIGHT 4X4 CURB MOUNT")[0] is None, "'not a catalog item' is remembered too")
    con = store.db()
    ok(con.execute("SELECT COUNT(*) FROM price_history").fetchone()[0] == 0, "a practice import never touches your price history")
    con.close()

    # a quote PDF imports line by line
    o = learngen.generate("quotes", "medium", 3)
    name, data = o["files"][0]
    qrows = ml.rows_from_file(name, data, "price")
    ok(len(qrows) == len([x for x in o["key"]["docs"][0]["key"]["lines"] if x["kind"] != "freight"]), "a supplier quote PDF imports one row per priced line")

    # a bid read from a proposal, corrected on bid leveling, teaches the proposal reader
    import server
    c = server.app.test_client()
    p = store.new_project({"name": "Leveling", "kind": "retail"})
    p["takeoff"] = [{"code": "PART-362-2S", "desc": "Partition", "qty": 100, "unit": "LF", "total": 10000, "method": "manual", "confidence": "high"}]
    store.save_project(p)
    text = ("Summit Interiors Inc\nProposal for the drywall work. Our figure for the complete scope is $48,500.00 including taxes.\n"
            "We exclude overtime.\nValid for 30 days.")
    d = c.post(f"/api/projects/{p['id']}/bids/extract", json={"text": text}).get_json()
    ok(d["reader"] == "rules" and d["bidder"] == "Summit Interiors Inc" and not d["amount"], "without the local AI the proposal reader reads it (and misses an unusual price wording)")
    c.post(f"/api/projects/{p['id']}/bids", json=d)
    b = store.load_project(p["id"])["bids"][0]
    ok(b.get("source_text") and b.get("read"), "the bid keeps what was read")
    c.put(f"/api/projects/{p['id']}/bids/{b['id']}", json={"amount": "48500"})
    ok(any(x["field"] == "amount" and x["source"] == "correction" for x in readers.all_cues()), "correcting the amount teaches the words before it")
    d2 = c.post(f"/api/projects/{p['id']}/bids/extract", json={"text": text.replace("48,500.00", "51,200.00").replace("Summit", "Pinecrest")}).get_json()
    ok(d2["amount"] == 51200.0, "the next proposal in that wording is read right")

    # a practice price run: imported and trained in a copy, scored against the true prices
    sid = learnlab.new_set("prices", "easy", 4)["id"]
    r = learnlab.run(sid)
    ok(r["matching"] == 100 and r["model_after"] < r["model_before"], f"prices easy: matched 100%, model {r['model_before']}% -> {r['model_after']}% off")
    ok(not os.listdir(learnlab.RUNS), "the run's practice store and models are cleaned up")
    data, fname = learnlab.set_zip(sid)
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(data))
    ok("Answer key.xlsx" in z.namelist() and "Read me.txt" in z.namelist(), "the download has the files, the key as a workbook and a read-me")
    print(N, "passed")


if __name__ == "__main__":
    main()
