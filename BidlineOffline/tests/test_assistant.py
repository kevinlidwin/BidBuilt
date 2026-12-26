"""The local model Bidline already uses, offered to the Takeoff Workbench's assistant (server.py: /api/assistant).
Run: python tests/test_assistant.py
  1. With no local model running, Bidline says so and a question is refused with the reason.
  2. Only Bidline's own pages and programs on this computer can ask it anything.
  3. With a model service on this computer (a stand-in started here), a question goes to it and its answer comes back in
     the shape the Workbench speaks; the question goes to the address in Bidline's settings and nowhere else."""
import http.server, json, os, sys, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_assistant_test_")
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import server, store  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


c = server.app.test_client()
J = {"Content-Type": "application/json"}
ask = lambda body, **h: c.post("/api/assistant/v1/chat/completions", data=json.dumps(body), headers={**J, **h})
Q = {"model": "whatever", "max_tokens": 50, "messages": [{"role": "user", "content": "Which line states the scale?"}]}

# ---- 1. nothing running (a port nothing listens on)
store.put_settings({"ollama_url": "http://127.0.0.1:9"})
st = c.get("/api/assistant").get_json()
check("with no local model running Bidline says so, and how it gets installed", st["bidline_assistant"] is True and st["ok"] is False and "setup.bat" in st["why"], st["why"])
r = ask(Q)
check("a question is then refused with the reason, in the shape the Workbench reads", r.status_code == 503 and "not running" in r.get_json()["error"]["message"])

# ---- 2. who may ask
check("a page from another address cannot ask it", ask(Q, Origin="https://elsewhere.example.com").status_code == 403)
check("a plain web form cannot ask it", c.post("/api/assistant/v1/chat/completions", data="x=1", headers={"Content-Type": "application/x-www-form-urlencoded"}).status_code == 415)

# ---- 3. a model service on this computer
seen = []
class H(http.server.BaseHTTPRequestHandler):
    def _send(self, obj):
        body = json.dumps(obj).encode(); self.send_response(200); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
    def do_GET(self):
        self._send({"models": [{"name": "qwen2.5vl:7b"}, {"name": "llama3.2:3b"}]})
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"]))); seen.append((self.path, b)); self._send({"message": {"role": "assistant", "content": '{"line": 2}'}})
    def log_message(self, *a):
        pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
store.put_settings({"ollama_url": f"http://127.0.0.1:{srv.server_address[1]}", "vision_model": "qwen2.5vl:7b"})
st = c.get("/api/assistant").get_json()
check("with the model service running and the model installed it reports ready and names the model", st["ok"] is True and st["model"] == "qwen2.5vl:7b" and st["why"] == "", str(st))
r = ask(Q)
j = r.get_json()
check("a question comes back answered, in the shape the Workbench reads", r.status_code == 200 and j["choices"][0]["message"]["content"] == '{"line": 2}' and j["model"] == "qwen2.5vl:7b", str(j)[:200])
path, body = seen[-1]
check("it went to the model service in Bidline's settings, as one whole answer, with the model Bidline is set to use", path == "/api/chat" and body["stream"] is False and body["model"] == "qwen2.5vl:7b"
      and body["messages"][-1]["content"] == Q["messages"][0]["content"] and body["options"]["num_predict"] == 50, str(body)[:200])
ask({**Q, "model": "llama3.2:3b"})
check("another model can be asked for by name only if it is installed there", seen[-1][1]["model"] == "llama3.2:3b")
check("a request with no question is refused", ask({"messages": []}).status_code == 400)
store.put_settings({"vision_model": "not-installed:1b"})
st = c.get("/api/assistant").get_json()
check("a model that is not installed is reported as missing, not as ready", st["ok"] is False and "not installed" in st["why"], st["why"])
srv.shutdown()

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
sys.exit(1 if FAILS else 0)
