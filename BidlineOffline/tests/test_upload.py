"""Adding drawings to a project, and reading them. Run: python tests/test_upload.py
  1. Uploads are checked: an empty file (what dragging a PDF straight out of a .zip can deliver), a damaged PDF, a .zip,
     a text file and a second copy of the same PDF are refused with a reason; the real PDF is added with its true size.
  2. A project saved before these checks, holding the same PDF twice, reads it once.
  3. The vision model is skipped when the PDF text gives every wall (the example plan sets), but still reads scanned pages.
  4. A read that fails keeps its reason with the project, so the page can show it after Bidline restarts."""
import io, json, os, shutil, sys, tempfile, uuid, zipfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_upload_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import engine, server, store, walls  # noqa: E402

PDF = os.path.join(HERE, "Harborview_Retaining_Walls.pdf")
FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def project(name):
    return store.new_project({"name": name, "kind": "walls", "location": "Elmwood Park, NJ", "state": "NJ"})["id"]


def read(pid):
    engine.process(pid)
    return engine.JOBS[pid], store.load_project(pid)


def main():
    if not os.path.exists(PDF):
        os.system(f'"{sys.executable}" "{os.path.join(HERE, "make_example_plans.py")}" "{HERE}"')
    good = open(PDF, "rb").read()
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as z:
        z.writestr("Harborview_Retaining_Walls.pdf", good)
    c = server.app.test_client()

    # 1. what an upload accepts and refuses
    pid = project("upload checks")
    files = [(io.BytesIO(b""), "empty.pdf"), (io.BytesIO(b"%PDF-1.4 not really"), "damaged.pdf"), (io.BytesIO(zbuf.getvalue()), "plans.zip"),
             (io.BytesIO(b"notes"), "notes.txt"), (io.BytesIO(good), "Harborview_Retaining_Walls.pdf"), (io.BytesIO(good), "copy.pdf")]
    r = c.post(f"/api/projects/{pid}/files", data={"files": files}, content_type="multipart/form-data").get_json()
    why = {x["name"]: x["why"] for x in r["rejected"]}
    check("the real PDF is added with its true size", r["added"] == ["Harborview_Retaining_Walls.pdf"]
          and [f["size"] for f in r["files"]] == [len(good)], json.dumps(r["files"]))
    check("an empty file is refused, with the .zip explanation", "empty (0 bytes)" in why.get("empty.pdf", "") and "Extract All" in why["empty.pdf"])
    check("a damaged PDF is refused without showing Bidline's storage path", "damaged" in why.get("damaged.pdf", "")
          and os.environ["BIDLINE_HOME"] not in why["damaged.pdf"], why.get("damaged.pdf"))
    check("a .zip is refused with how to extract it", "Extract All" in why.get("plans.zip", ""))
    check("a text file is refused", ".txt" in why.get("notes.txt", ""))
    check("a second copy of the same PDF is refused", "same file" in why.get("copy.pdf", ""))
    check("refused files leave nothing in the project folder", len(os.listdir(store.project_path(pid, "files", ""))) == 1)

    # 2. a project from before the checks, holding the same PDF twice
    pid = project("old project with a duplicate")
    p = store.load_project(pid)
    for _ in range(2):
        st = uuid.uuid4().hex[:10] + ".pdf"
        shutil.copy(PDF, store.project_path(pid, "files", st))
        p["files"].append({"name": "Harborview_Retaining_Walls.pdf", "stored": st, "size": len(good)})
    store.save_project(p)
    store.put_settings({"use_vision": True})   # as on a computer with the local AI on
    j, p = read(pid)
    log = "\n".join(j["log"])
    pages = pymupdf.open(PDF).page_count
    check("the duplicate is read once", j["status"] == "done" and "same file" in log and len(p["sheets"]) == pages,
          f"{len(p['sheets'])} of {pages} pages")
    check("all 5 walls are read exactly", [(w["id"], w["length"]) for w in p["walls"]["walls"]] ==
          [("RW-1", 520), ("RW-2", 340), ("RW-3", 260), ("RW-4", 180), ("RW-5", 100)])

    # 3. the vision model: not needed when the text gives every wall, still used for scans
    check("the example set's text gives every wall, so the vision model is skipped", walls.reading_complete(p["walls"])
          and "vision model is not needed" in log and "Vision model reading" not in log)
    pid = project("scans")
    d = pymupdf.open(PDF)
    for i in range(3):
        d[i].get_pixmap(dpi=60).save(store.project_path(pid, "files", f"scan{i}.png"))
    p = store.load_project(pid)
    p["files"] = [{"name": f"scan{i}.png", "stored": f"scan{i}.png", "size": 1} for i in range(3)]
    store.save_project(p)
    seen = []
    engine.run_vision_orig = engine.run_vision
    engine.run_vision = lambda p, pid, sheets, scans_only=False: seen.append((len(sheets), scans_only))
    j, p = read(pid)
    engine.run_vision = engine.run_vision_orig
    check("scanned sheets still go to the vision model", seen == [(3, False)] and "not needed" not in "\n".join(j["log"]), json.dumps(seen))

    # 4. a failed read keeps its reason
    pid = project("damaged on disk")
    st = "x.pdf"
    open(store.project_path(pid, "files", st), "wb").write(b"%PDF-1.4 broken")
    p = store.load_project(pid)
    p["files"] = [{"name": "plans.pdf", "stored": st, "size": 15}]
    store.save_project(p)
    j, p = read(pid)
    check("a failed read is saved with the project, with its reason", j["status"] == "error" and "none of the files could be read"
          in (p.get("last_error") or "") and any("Skipped plans.pdf" in l for l in p.get("log", [])), p.get("last_error"))
    print("all upload checks pass" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}")
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
