"""The Takeoff Workbench's agent server, installed and run from Bidline (app/agentserver.py). Run: python tests/test_agent.py
  1. Bidline says whether the agent server can run here and, when it cannot, what is missing.
  2. Only Bidline's own pages and programs on this computer can start it or call its tools.
  3. Where Node.js and the server's libraries are installed: Bidline starts it on a project, the project's plans are open
     (a TIFF through its PDF copy), a tool call measures on them, the measurement lands in the project's own takeoff file
     as pending, an open Workbench is told the file changed, and files it writes stay inside the project's folder.
     Where they are not installed this part is skipped and says so; the rest still runs."""
import io, json, os, shutil, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_agent_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import agentserver, server, store, workbench  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


c = server.app.test_client()
J = {"Content-Type": "application/json"}
pid = store.new_project({"name": "Agent test", "kind": "retail", "location": "Garfield, NJ", "state": "NJ"})["id"]
base = f"/api/projects/{pid}/workbench"
with open(os.path.join(HERE, "sample_floor_plan.pdf"), "rb") as fh:
    c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(fh.read()), "sample_floor_plan.pdf")}, content_type="multipart/form-data")

# ---- 1. what Bidline says about it
st = c.get("/api/workbench/agent").get_json()
check("the agent server's files ship with Bidline", st["present"] is True and os.path.isfile(os.path.join(st["folder"], "server.js")) and os.path.isfile(os.path.join(st["folder"], "package-lock.json")))
check("its status says whether it can run and, if not, why", st["ready"] == (st["why"] == "") and (st["ready"] or len(st["why"]) > 20), st["why"])
a = c.get(f"{base}/agent").get_json()
cfg = json.loads(a["connection"]["config"])["mcpServers"]["bidline-takeoff"]
check("the lines for an agent application start it on this project's own folder", cfg["args"][0].endswith("server.js") and cfg["args"][1] == "--bidline-project"
      and os.path.samefile(cfg["args"][2], store.project_path(pid)) and a["running"] is False, str(cfg)[:200])
real_node = agentserver.node
agentserver.node = lambda: None
r = c.post(f"{base}/agent/start", data="{}", headers=J)
check("without Node.js, starting it is refused with what to install", r.status_code == 409 and "nodejs.org" in r.get_json()["error"], str(r.get_json()))
check("and setting it up says the same", c.post("/api/workbench/agent/setup", data="{}", headers=J).status_code == 409)
agentserver.node = real_node

shipped, was = tempfile.mkdtemp(prefix="bidline_agent_ship_"), agentserver.store.ROOT
shutil.copytree(os.path.join(was, agentserver.FOLDER), os.path.join(shipped, agentserver.FOLDER), ignore=shutil.ignore_patterns("node_modules"))
agentserver.store.ROOT, sys.frozen = shipped, True
try:
    kept = agentserver.home()
    with open(os.path.join(shipped, agentserver.FOLDER, "agent", "lookup.js"), "a", encoding="utf-8") as fh:
        fh.write("\n// a newer Bidline\n")
    agentserver.home()
    check("a newer Bidline's server files replace the ones an older one left on the computer", open(os.path.join(kept, "agent", "lookup.js"), encoding="utf-8").read().endswith("// a newer Bidline\n"))
finally:
    agentserver.store.ROOT = was
    del sys.frozen
    shutil.rmtree(kept, ignore_errors=True)

# ---- 2. who may use it
r = c.post(f"{base}/agent/call", data=json.dumps({"name": "open_plans"}), headers=dict(J, Origin="http://somewhere-else.example"))
check("a page from another site is refused", r.status_code == 403, str(r.status_code))
r = c.post(f"{base}/agent/call", data="name=open_plans", content_type="application/x-www-form-urlencoded")
check("a form post, which a page elsewhere could send without asking, is refused", r.status_code == 415, str(r.status_code))
check("a call that names no tool is refused", c.post(f"{base}/agent/call", data="{}", headers=J).status_code == 400)
check("an unknown project is a 404", c.post("/api/projects/nope/workbench/agent/start", data="{}", headers=J).status_code == 404)

# ---- 3. running it
if not st["ready"]:
    print(f"SKIP  running the agent server: {st['why']}")
else:
    from PIL import Image
    buf = io.BytesIO()
    Image.new("L", (1700, 1100), 255).save(buf, format="TIFF", save_all=True, append_images=[Image.new("L", (1100, 1700), 230)], dpi=(100, 100))
    c.post(f"/api/projects/{pid}/files", data={"files": (io.BytesIO(buf.getvalue()), "scan.tif")}, content_type="multipart/form-data")
    r = c.post(f"{base}/agent/start", data="{}", headers=J)
    j = r.get_json()
    names = [t["name"] for t in j.get("tools", [])]
    files = [s["file"] for s in (j.get("opened") or {}).get("sheets", [])]
    check("Bidline starts it on the project and it lists its 109 tools and the library look-up", r.status_code == 200 and len(names) == 110 and "look_up_library" in names and "roof_takeoff" in names and "export_marked_pdf" in names and "measure_room" in names and "open_tools" not in names, str(j)[:200])
    check("the project's plans are open, the TIFF's two pages through its PDF copy", files.count("sample_floor_plan.pdf") >= 1 and files.count("scan.tif") == 2 and not j["opened"].get("not_opened"), str(files))
    check("the Takeoff tab is told it is running", c.get(f"{base}/agent").get_json()["running"] is True)
    call = lambda name, args=None: c.post(f"{base}/agent/call", data=json.dumps({"name": name, "arguments": args or {}}), headers=J).get_json()  # noqa: E731
    r = call("set_scale", {"sheet": 1, "feetPerPoint": 1 / 18})
    if not r["ok"]:
        r = call("set_scale", {"sheet": 1, "noteIndex": 0})
    check("a tool call sets the sheet's scale", r["ok"], r["text"][:200])
    before = c.get(base + "/stamp").get_json()["stamp"]
    m = call("measure_polygon", {"sheet": 1, "points": [[100, 100], [280, 100], [280, 280], [100, 280]], "item": "Measured by the agent"})
    d = workbench.load_state(pid)
    mine = [s for s in d["shapes"] if s.get("approved") is not True]
    check("what it measures is in the project's own takeoff file at once, pending", m["ok"] and len(mine) == 1 and len(d["shapes"]) == 1
          and any(x["name"] == "Measured by the agent" for x in d["conditions"]), m["text"][:200])
    check("an open Workbench can tell the file changed", c.get(base + "/stamp").get_json()["stamp"] != before and d["stamp"] is not None)
    stale = json.loads(json.dumps(d)); stale["shapes"] = []; stale["stamp"] = 1
    r = c.put(f"{base}/state?base={before or ''}", json=stale)
    check("and a save from a window that had not seen it is refused, so the agent's work is not overwritten", r.status_code == 409 and len(workbench.load_state(pid)["shapes"]) == 1)
    check("nothing reached Bidline's own takeoff: only a person sends", not any(m2.get("src") == "workbench" for m2 in store.load_project(pid).get("measures") or []))
    r = call("export_report", {"path": os.path.join(tempfile.gettempdir(), "elsewhere", "agent.csv"), "include_pending_in_totals": True})
    check("a file it writes stays inside the project's workbench_out folder", r["ok"] and os.path.isfile(store.project_path(pid, "workbench_out", "agent.csv"))
          and not os.path.exists(os.path.join(tempfile.gettempdir(), "elsewhere", "agent.csv")), r["text"][:200])
    r = call("measure_room", {"sheet": 99, "x": 1, "y": 1})
    check("a tool that cannot do what was asked says why, and the server keeps running", r["ok"] is False and len(r["text"]) > 10 and call("takeoff_summary")["ok"], r["text"][:120])
    r = call("look_up_library", {"question": "How is suspended ceiling measured?"})
    lib = json.loads(r["text"]) if r["ok"] else {}
    check("it can look a question up in Bidline's library, and each note names its source", bool(lib.get("found")) and all(n["sources"] for n in lib["notes"]) and "govern" in lib["how_to_take_it"], r["text"][:200])
    r = call("look_up_library", {"question": "Who won the 2018 World Cup?"})
    check("and it says so when the library has nothing", r["ok"] and json.loads(r["text"])["found"] is False and not json.loads(r["text"])["notes"], r["text"][:120])
    c.post(f"{base}/agent/stop", data="{}", headers=J)
    check("it stops when asked", c.get(f"{base}/agent").get_json()["running"] is False)
    r = call("list_shapes")
    check("a call with nothing running starts it again and sees the same takeoff", r["ok"] and "Measured by the agent" in r["text"] and c.get(f"{base}/agent").get_json()["running"] is True, r["text"][:120])
    j = c.post(f"{base}/agent/start", data=json.dumps({"staged": True}), headers=J).get_json()
    names = [t["name"] for t in j["tools"]]
    check("started staged, it shows the reading tools and the switch for the rest", "open_tools" in names and "measure_room" not in names and c.get(f"{base}/agent").get_json()["staged"] is True, str(len(names)))
    agentserver.stop()
    check("every server is stopped when Bidline closes", agentserver.SESSIONS == {})

print(f"\n{'ALL PASS' if not FAILS else str(len(FAILS)) + ' FAILED: ' + '; '.join(FAILS)}")
