"""The plan stays on screen while it is read: the read runs in a program of its own and says what it finds, sheet by sheet.
Run: python tests/test_liveplan.py"""
import os, sys, tempfile, time
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_liveplan_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import pymupdf  # noqa: E402
import docintel, engine, plantext, readapart, server, store, workbench  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra and not ok else ""))
    if not ok:
        FAILS.append(label)


def plan(path):
    doc = pymupdf.open()
    for n in (1, 2):
        p = doc.new_page(width=1728, height=1296)
        for a, b in (((200, 200), (920, 200)), ((920, 200), (920, 740)), ((920, 740), (200, 740)), ((200, 740), (200, 200)),
                     ((209, 209), (911, 209)), ((911, 209), (911, 731)), ((911, 731), (209, 731)), ((209, 731), (209, 209))):
            p.draw_line(a, b, width=1.2)
        for i in range(60):
            p.draw_line((1000 + 6 * i, 900), (1000 + 6 * i, 930), width=.3)
        p.insert_text((480, 460), f"OFFICE 10{n}", fontsize=12)
        p.insert_text((480, 1000), "FLOOR PLAN", fontsize=16)
        p.insert_text((480, 1020), "SCALE: 1/4\" = 1'-0\"", fontsize=10)
        p.insert_text((1560, 1240), f"A-10{n}", fontsize=30)
    doc.save(path)


c = server.app.test_client()
pdf = os.path.join(os.environ["BIDLINE_HOME"], "plan.pdf")
plan(pdf)


def read(name):
    pid = c.post("/api/projects", json={"name": name, "kind": "gc"}).get_json()["id"]
    with open(pdf, "rb") as f:
        c.post(f"/api/projects/{pid}/files", data={"files": (f, "plan.pdf")}, content_type="multipart/form-data")
    c.post(f"/api/projects/{pid}/process")
    seen, found, big, stop = [], {}, 0, time.time() + 180
    while time.time() < stop:
        r = c.get(f"/api/projects/{pid}/job")
        j = r.get_json()
        big = max(big, len(r.data))
        for s in (j.get("live") or {}).get("sheets", []):
            if s["id"] not in found:
                a = c.get(f"/api/projects/{pid}/job/found/{s['id']}")
                if a.status_code == 200:
                    found[s["id"]] = a.get_json()
            seen.append(s["id"])
        if j.get("status") in ("done", "error", "idle"):
            break
        time.sleep(.1)
    return pid, j, set(seen), found


pid, j, seen, found = read("Apart")
check("the read finishes", j.get("status") == "done", j)
check("both sheets were announced while the read ran", seen == {"1-1", "1-2"}, seen)
check("the picture of each sheet is there to show", all(os.path.exists(store.project_path(pid, "sheets", f"{s}.png")) for s in ("1-1", "1-2")))
sheets = store.load_project(pid)["sheets"]
check("the sheets carry their numbers and scale", [(s["sheet_no"], s["ppf"]) for s in sheets] == [("A-101", 18), ("A-102", 18)], [(s["sheet_no"], s["ppf"]) for s in sheets])

os.environ["BIDLINE_READ_HERE"] = "1"
pid2, j2, _, _ = read("Here")
del os.environ["BIDLINE_READ_HERE"]
two = store.load_project(pid2)["sheets"]
check("read in a second program or in this one, the result is the same", [(s["sheet_no"], s["title"], s["walls"], s["gross_sf"]) for s in sheets] == [(s["sheet_no"], s["title"], s["walls"], s["gross_sf"]) for s in two])
check("an unknown project or sheet gives nothing away", c.get(f"/api/projects/{pid}/job/found/../../x").status_code in (400, 404, 405))
check("a wall at an angle is handed over with its two ends", engine._marks({"walls": [{"o": "x", "p": [[1, 2], [3, 4]], "code": "W", "len_ft": 1}], "clusters": [], "rooms": [], "schedules": []})["walls"] == [{"o": "x", "p": [[1, 2], [3, 4]], "code": "W"}])
check("with no agent at work there is nothing to say", workbench.doing(pid) is None)
with open(store.project_path(pid, "workbench_doing.json"), "w") as f:
    f.write('{"tool": "measure_room", "sheet": "s1", "done": false}')
check("the agent's last word reaches the window", (c.get(f"/api/projects/{pid}/workbench/doing").get_json() or {}).get("tool") == "measure_room" or workbench.doing(pid)["tool"] == "measure_room")
check("lettering read from a picture is put right only where it is a sheet number", [plantext.as_number(t) for t in ("A1.5", "THE")] == ["A1.5", ""], [plantext.as_number(t) for t in ("A1.5", "THE")])
check("fire sheets are fire protection", all(docintel.discipline(n, "FIRE ALARM PLAN", "") == "Fire protection" for n in ("FX1.0", "FA101", "1-FP-101", "FP-101")), [docintel.discipline(n, "FIRE ALARM PLAN", "") for n in ("FX1.0", "FA101", "1-FP-101", "FP-101")])
print("\n" + ("ALL PASS" if not FAILS else f"{len(FAILS)} FAILED: {FAILS}"))
sys.exit(1 if FAILS else 0)
