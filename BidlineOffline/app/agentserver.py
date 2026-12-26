"""The Takeoff Workbench's agent server, installed and run from Bidline.

The agent server (workbench-agent/agent/server.js) is a Node.js program that speaks MCP, the protocol AI agents use to
call tools. Tied to a Bidline project it opens that project's plans and works on the takeoff kept with the project
(workbench.json), so what an agent measures shows up in the Takeoff Workbench as pending work for a person to approve.
It never sends anything to Bidline's own takeoff: only a person does that, from the Workbench, after approving.

Bidline does three things with it:
  - status(): is Node.js on this computer, are the server's libraries installed, where does it live;
  - setup(): install its libraries (npm ci, once, which needs the internet that one time; the libraries' own install
    scripts are not run). setup.bat runs the same step;
  - Session: start it on a project and call its tools, for Bidline's own pages and for any program on this computer
    that would rather post JSON to Bidline than speak MCP itself. One server per project, stopped after a while unused.
connection() gives the lines an agent application needs to start the same server itself.
"""
import atexit
import hashlib
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time

import store
import workbench

FOLDER = "workbench-agent"
NEEDS = ("@modelcontextprotocol/sdk", "pdfjs-dist", "@napi-rs/canvas", "zod", "pdf-lib")   # pdf-lib came later: a set-up made before it is asked to set up again
IDLE_S = 15 * 60
MIN_NODE = 18
_lock = threading.RLock()
SESSIONS = {}
SETUP = {"running": False, "ok": None, "log": "", "at": ""}


def fingerprint(folder):
    """What the server's own files hold, so that a newer Bidline replaces the copy an older one left behind."""
    h = hashlib.sha256()
    for sub in ("agent", "src"):
        for name in sorted(os.listdir(os.path.join(folder, sub))):
            path = os.path.join(folder, sub, name)
            if os.path.isfile(path):
                h.update(f"{sub}/{name}".encode())
                with open(path, "rb") as fh:
                    h.update(fh.read())
    return h.hexdigest()[:16]


def home():
    """The folder the agent server runs from. From source it is the one shipped beside app; inside the single .exe the
    shipped copy is unpacked afresh on every start, so it is copied once to this computer's data folder, where its
    libraries can stay."""
    shipped = os.path.join(store.ROOT, FOLDER)
    if not getattr(sys, "frozen", False):
        return shipped
    kept = os.path.join(store.USER_DIR, FOLDER)
    try:
        want = fingerprint(shipped)
    except OSError:
        return kept
    try:
        have = open(os.path.join(kept, "version.txt"), encoding="utf-8").read().strip()
    except OSError:
        have = None
    if have != want:
        for sub in ("agent", "src"):
            os.makedirs(os.path.join(kept, sub), exist_ok=True)
            for name in os.listdir(os.path.join(shipped, sub)):
                if os.path.isfile(os.path.join(shipped, sub, name)):
                    shutil.copy2(os.path.join(shipped, sub, name), os.path.join(kept, sub, name))
        for name in os.listdir(shipped):
            if os.path.isfile(os.path.join(shipped, name)):
                shutil.copy2(os.path.join(shipped, name), os.path.join(kept, name))
        with open(os.path.join(kept, "version.txt"), "w", encoding="utf-8") as fh:      # last, so a copy cut short is made again
            fh.write(want)
    return kept


def server_js():
    return os.path.join(home(), "agent", "server.js")


def node():
    """The path of node on this computer, or None. BIDLINE_NODE names one outright."""
    env = os.environ.get("BIDLINE_NODE")
    if env and os.path.isfile(env):
        return env
    found = shutil.which("node")
    if found:
        return found
    if os.name == "nt":
        for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"), os.path.join(os.environ.get("LOCALAPPDATA") or "", "Programs")):
            cand = os.path.join(base or "", "nodejs", "node.exe")
            if base and os.path.isfile(cand):
                return cand
    return None


def _npm(node_path):
    names = ("npm.cmd", "npm") if os.name == "nt" else ("npm",)
    for n in names:
        cand = os.path.join(os.path.dirname(node_path), n)
        if os.path.isfile(cand):
            return cand
    return shutil.which("npm")


def _quiet():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}       # no console window flashing up on Windows


def node_version(path):
    try:
        out = subprocess.run([path, "--version"], capture_output=True, text=True, timeout=15, **_quiet()).stdout.strip()
        return out.lstrip("v")
    except Exception:           # noqa: BLE001
        return ""


def installed():
    mods = os.path.join(home(), "agent", "node_modules")
    return all(os.path.isdir(os.path.join(mods, *n.split("/"))) for n in NEEDS)


def status():
    n = node()
    ver = node_version(n) if n else ""
    try:
        major = int(ver.split(".")[0])
    except (ValueError, IndexError):
        major = 0
    there = os.path.isfile(server_js())
    inst = there and installed()
    if not there:
        why = "The agent server's files are missing from this copy of Bidline."
    elif not n:
        why = "Node.js is not on this computer. Install it from https://nodejs.org (the LTS version), then press Set up."
    elif major < MIN_NODE:
        why = f"Node.js {ver} is too old for the agent server. Install version {MIN_NODE} or newer from https://nodejs.org."
    elif not inst:
        why = "Its libraries are not installed yet. Press Set up (needs the internet this one time)."
    else:
        why = ""
    return {"node": n, "node_version": ver, "node_ok": major >= MIN_NODE, "present": there, "installed": bool(inst), "ready": not why, "why": why,
            "folder": os.path.join(home(), "agent"), "setup": dict(SETUP), "running": sorted(SESSIONS)}


def setup(wait=False):
    """Install the agent server's libraries with npm, in the background. Returns at once unless wait is set."""
    n = node()
    if not n:
        raise ValueError("Node.js is not on this computer. Install it from https://nodejs.org (the LTS version) first.")
    npm = _npm(n)
    if not npm:
        raise ValueError("npm, which comes with Node.js, was not found beside it. Install Node.js again from https://nodejs.org.")
    with _lock:
        if SETUP["running"]:
            return dict(SETUP)
        SETUP.update(running=True, ok=None, log="Installing the agent server's libraries ...", at=time.strftime("%Y-%m-%d %H:%M"))

    def run():
        try:
            env = dict(os.environ, PATH=os.path.dirname(n) + os.pathsep + os.environ.get("PATH", ""))
            # --ignore-scripts: none of the libraries needs an install script to run, so none is allowed to
            r = subprocess.run([npm, "ci", "--omit=dev", "--no-audit", "--no-fund", "--ignore-scripts"], cwd=os.path.join(home(), "agent"), capture_output=True, text=True,
                               timeout=900, env=env, **_quiet())
            ok = r.returncode == 0 and installed()
            SETUP.update(ok=ok, log=("Installed." if ok else "The install did not finish: " + ((r.stderr or r.stdout or "").strip()[-600:] or "npm gave no reason")))
        except Exception as e:  # noqa: BLE001
            SETUP.update(ok=False, log=f"The install did not finish: {e}")
        finally:
            SETUP["running"] = False

    t = threading.Thread(target=run, daemon=True)
    t.start()
    if wait:
        t.join()
    return dict(SETUP)


def connection(pid):
    """What an agent application needs to start this server on this project itself."""
    try:        # the library beside the projects, where the server's look_up_library reads it
        import lookup
        lookup.export()
    except Exception:       # noqa: BLE001 - the server measures without it
        pass
    n = node() or "node"
    args = [server_js(), "--bidline-project", store.project_path(pid)]
    return {"command": n, "args": args, "staged_args": args + ["--staged"], "opentakeoff_names_args": args + ["--opentakeoff-names"],
            "config": json.dumps({"mcpServers": {"bidline-takeoff": {"command": n, "args": args}}}, indent=2)}


class AgentError(Exception):
    pass


class Session:
    """One agent server running on one project, spoken to over its standard input and output."""

    def __init__(self, pid, staged=False):
        st = status()
        if not st["ready"]:
            raise AgentError(st["why"])
        self.pid, self.staged, self.used, self._id, self.tools = pid, staged, time.time(), 0, []
        self._lock = threading.Lock()
        self._lines = queue.Queue()
        self.proc = subprocess.Popen([st["node"]] + (connection(pid)["staged_args"] if staged else connection(pid)["args"]), stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8", bufsize=1, **_quiet())
        threading.Thread(target=self._read, daemon=True).start()
        try:
            self._rpc("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "Bidline", "version": "1"}}, 60)
            self._send({"jsonrpc": "2.0", "method": "notifications/initialized"})
            self.list_tools()
        except Exception:
            self.stop()
            raise

    def _read(self):
        try:
            for line in self.proc.stdout:
                self._lines.put(line)
        finally:
            self._lines.put(None)

    def _send(self, msg):
        try:
            self.proc.stdin.write(json.dumps(msg) + "\n")
            self.proc.stdin.flush()
        except (OSError, ValueError):
            raise AgentError("The agent server has stopped.") from None

    def _rpc(self, method, params, timeout):
        with self._lock:
            self._id += 1
            want = self._id
            self._send({"jsonrpc": "2.0", "id": want, "method": method, "params": params})
            end = time.time() + timeout
            while True:
                try:
                    line = self._lines.get(timeout=max(0.05, end - time.time()))
                except queue.Empty:
                    self.stop()
                    raise AgentError(f"The agent server did not answer within {int(timeout)} seconds, so it was stopped.") from None
                if line is None:
                    raise AgentError("The agent server stopped before it answered. Check that Node.js and its libraries are installed (Set up).")
                try:
                    msg = json.loads(line)
                except ValueError:
                    continue
                if msg.get("id") != want:           # a notification, or an answer nobody is waiting for
                    continue
                if "error" in msg:
                    raise AgentError(str((msg["error"] or {}).get("message") or "The agent server refused that."))
                self.used = time.time()
                return msg.get("result") or {}

    def list_tools(self):
        self.tools = [{"name": t["name"], "description": t.get("description", "")} for t in self._rpc("tools/list", {}, 60).get("tools", [])]
        return self.tools

    def call(self, name, arguments=None, timeout=300):
        r = self._rpc("tools/call", {"name": str(name), "arguments": arguments if isinstance(arguments, dict) else {}}, timeout)
        text = "\n".join(c.get("text", "") for c in r.get("content") or [] if c.get("type") == "text")
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if name == "open_tools":
            self.list_tools()
        return {"ok": not r.get("isError"), "text": text, "json": parsed,
                "images": [{"mimeType": c.get("mimeType"), "data": c.get("data")} for c in r.get("content") or [] if c.get("type") == "image"]}

    def alive(self):
        return self.proc.poll() is None

    def stop(self):
        try:
            self.proc.stdin.close()
        except Exception:       # noqa: BLE001
            pass
        try:
            self.proc.terminate()
            self.proc.wait(timeout=5)
        except Exception:       # noqa: BLE001
            try:
                self.proc.kill()
            except Exception:   # noqa: BLE001
                pass


def _reap():
    now = time.time()
    for pid in [k for k, s in SESSIONS.items() if not s.alive() or now - s.used > IDLE_S]:
        SESSIONS.pop(pid).stop()


def session(p, staged=False, fresh=False):
    """The agent server running on this project, started if it is not. Makes the PDF copies of TIFF plans first."""
    with _lock:
        _reap()
        s = SESSIONS.get(p["id"])
        if s and (fresh or s.staged != staged):
            SESSIONS.pop(p["id"]).stop()
            s = None
        if not s:
            workbench.pdf_copies(p)
            s = SESSIONS[p["id"]] = Session(p["id"], staged)
        return s


def running(pid):
    with _lock:
        _reap()
        return SESSIONS.get(pid)


def stop(pid=None):
    with _lock:
        for k in ([pid] if pid else list(SESSIONS)):
            s = SESSIONS.pop(k, None)
            if s:
                s.stop()


atexit.register(stop)
