"""Contractor names: the slots a project resolves, placeholders, updates, demo mode, the linked workbook both ways, and the
Names tab of a server-side export."""
import io, os, sys, tempfile, time
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bl_names_")
os.environ["BIDLINE_NO_LAUNCH"] = "1"
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "app"))
import names, store

N = 0


def ok(cond, msg):
    global N
    assert cond, msg
    N += 1
    print("PASS", msg)


def main():
    store.put_company({"name": "Garden State Walls LLC", "contact": "Pat Rivera", "title": "Chief Estimator", "phone": "(201) 555-0100"})
    p = store.new_project({"name": "Paramus Walls", "kind": "walls"})
    r = names.resolve(p)
    ok(r["company.name"] == "Garden State Walls LLC" and r["company.prepared_by"] == "Pat Rivera, Chief Estimator", "your company and Prepared by")
    ok(r["gc.name"] == "Garden State Walls LLC", "you are the general contractor until one is named")
    t = names.tokens(p)
    ok(t["[Excavation Sub]"] == "excavation-sub.name" and t["Contractor B"] == "bidder-b.name" and t["[GC Company Name]"] == "gc.name"
       and t["[Electrician Name]"] == "electrician.name", "placeholders map to their party, whatever the project type")
    rows = names.parties(p)
    ids = [x["id"] for x in rows]
    ok(ids[:3] == ["owner", "gc", "architect"] and "excavation-sub" in ids and "surveyor" in ids, "the wall trades are the project's parties")

    names.update(p, {"owner.name": "Borough of Paramus", "gc.name": "Tutor Builders", "excavation-sub.name": "ABC Excavating", "excavation-sub.phone": "555-0101"})
    p = store.load_project(p["id"])
    ok(p["billing"]["client"]["name"] == "Borough of Paramus", "the owner is the billing client (one name, one place)")
    r = names.resolve(p)
    ok(r["gc.name"] == "Tutor Builders" and r["excavation-sub.phone"] == "555-0101", "a named GC and a sub's phone")
    names.update(p, {"excavation-sub.name": "ABC Earthworks"})
    ok("ABC Excavating" in names.history(store.load_project(p["id"]))["excavation-sub.name"], "a renamed party remembers its old name")
    names.update(store.load_project(p["id"]), {"add": {"label": "Low voltage", "role": "sub", "name": "Wire Pros Inc"}})
    p = store.load_project(p["id"])
    cu = [x for x in names.parties(p) if x.get("custom")]
    ok(len(cu) == 1 and cu[0]["name"] == "Wire Pros Inc", "a party added by hand")
    names.update(p, {"remove": cu[0]["id"]})
    ok(not [x for x in names.parties(store.load_project(p["id"])) if x.get("custom")], "and removed")

    # FrameOps keeps the GC it bids to on its own screen
    f = store.new_project({"name": "Framing bid", "kind": "framing"})
    names.update(f, {"gc.name": "Hudson Builders"})
    f = store.load_project(f["id"])
    ok(f["fr_state"]["est"]["client"] == "Hudson Builders" and names.resolve(f)["gc.name"] == "Hudson Builders", "FrameOps: the GC is its GC / client")

    # demo mode
    v0 = names.version()
    names.set_demo([{"name": "Prospect Paving Co", "contact": "Lee Ortiz"}], 0)
    ok(names.version() > v0, "a change bumps the version the windows poll")
    ok(store.get_company()["name"] == "Prospect Paving Co" and store.get_company(real=True)["name"] == "Garden State Walls LLC",
       "demo mode shows the prospect everywhere and leaves your profile alone")
    ok(names.resolve(store.load_project(p["id"]))["company.phone"] == "", "a prospect's proposal never carries your phone")
    names.update(store.load_project(p["id"]), {"company.contact": "Sam Lee"})
    ok(names.demo()["company"]["contact"] == "Sam Lee" and store.get_company(real=True)["contact"] == "Pat Rivera", "in demo mode a typed company name edits the demo company")
    names.set_demo(active=None)
    ok(store.get_company()["name"] == "Garden State Walls LLC", "switched back")

    # the linked workbook: written, then read back after a person edits it
    ok(names.write_workbook(), "the linked workbook is written")
    path = names.workbook_path()
    from openpyxl import load_workbook
    wb = load_workbook(path)
    ok(wb.sheetnames == ["Read me", "Your company", "Demo companies", "Project parties"], "its four tabs")
    ws = wb["Project parties"]
    for row in ws.iter_rows(min_row=2):
        if row[1].value == p["id"] and row[9].value == "architect":
            row[5].value = "Hudson Civil PC"
    ws.append(["Paramus Walls", p["id"], "Subcontractor", "Fencing", "", "Iron Fence Co", "", "", "", None])
    wb["Your company"]["B3"] = "Jordan Lee"
    wb["Demo companies"]["A2"] = "Yes"
    time.sleep(1.1)
    wb.save(path)
    notes = names.read_workbook()
    p = store.load_project(p["id"])
    ok(names.resolve(p)["architect.name"] == "Hudson Civil PC", "an edit in the workbook reaches the project")
    ok(any(x.get("custom") and x["name"] == "Iron Fence Co" for x in names.parties(p)), "a row added in the workbook becomes a party")
    ok(store.get_company(real=True)["contact"] == "Jordan Lee", "your company from the workbook")
    ok(names.demo()["on"], "Show as Yes in the workbook turns demo mode on")
    ok(notes, "the read says what changed")
    names.set_demo(active=None)

    # a server-side export carries the Names tab and links to it
    import export
    data = export.build(store.load_project(p["id"]))
    wb = load_workbook(io.BytesIO(data))
    ok(wb.sheetnames[-1] == "Names", "the estimate export has a Names tab")
    a3 = wb.worksheets[0]["A3"].value
    ok(isinstance(a3, str) and a3.startswith('="Prepared by "') and "'Names'!$C$" in a3, "its first tab says who prepared it, from the Names tab")
    import framing
    wbf = load_workbook(io.BytesIO(framing.workbook(store.load_project(f["id"]))))
    gc_cells = [c.value for row in wbf["Estimate"].iter_rows() for c in row if isinstance(c.value, str) and "'Names'!" in c.value]
    ok(gc_cells, "FrameOps: the GC / client reads the Names tab")
    print(N, "passed")


if __name__ == "__main__":
    main()
