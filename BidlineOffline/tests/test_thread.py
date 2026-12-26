"""The message thread between an agent on a project and the person in the Workbench (server.py: .../workbench/thread).
Run: python tests/test_thread.py
  1. With no thread opened by an agent, the page is told there is none and a reply is refused.
  2. Once an agent has opened one (the agent server writes workbench_thread.json in the project folder), the page reads
     it and the person's reply is kept there for the agent to read.
  3. Only Bidline's own pages and programs on this computer can post a reply; an empty one is refused."""
import json, os, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_thread_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import server, store  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


c = server.app.test_client()
J = {"Content-Type": "application/json"}
pid = c.post("/api/projects", data=json.dumps({"name": "Thread test"}), headers=J).get_json()["id"]
base = f"/api/projects/{pid}/workbench/thread"
say = lambda words, **h: c.post(base, data=json.dumps({"text": words}), headers={**J, **h})

t = c.get(base).get_json()
check("with no thread, the page is told there is none", t == {"open": False, "title": "", "messages": []}, str(t))
check("a reply with no thread open is refused", say("hello").status_code == 409)
check("a project that does not exist is not found", c.get("/api/projects/nope/workbench/thread").status_code == 404)

path = store.project_path(pid, "workbench_thread.json")
json.dump({"open": True, "title": "Takeoff agent", "heard": 0, "messages": [{"id": "a1", "from": "agent", "text": "Which finish goes in the corridor?", "at": "2026-12-18T15:00:00"}]}, open(path, "w"))
t = c.get(base).get_json()
check("once an agent has opened one, the page reads it", t["open"] is True and t["title"] == "Takeoff agent" and t["messages"][0]["from"] == "agent", str(t)[:200])
r = say("LVT-2, per the finish schedule.")
disk = json.load(open(path))
check("the person's reply is kept in the project folder for the agent, after the agent's message", r.status_code == 200 and [m["from"] for m in disk["messages"]] == ["agent", "person"] and disk["messages"][1]["text"] == "LVT-2, per the finish schedule." and disk["heard"] == 0 and disk["title"] == "Takeoff agent", str(disk)[:300])
check("an empty reply is refused", say("   ").status_code == 400)
check("a page from another address cannot post a reply", say("x", Origin="https://elsewhere.example.com").status_code == 403)
check("a plain web form cannot post a reply", c.post(base, data="text=x", headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 415)
open(path, "w").write("{not json")
check("a damaged thread file reads as no thread, not an error", c.get(base).get_json()["open"] is False)

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
sys.exit(1 if FAILS else 0)
