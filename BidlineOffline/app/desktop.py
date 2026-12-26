"""Bidline Offline as a desktop application.

The "Bidline Offline" shortcut (or Bidline.bat) runs this file with pythonw: Bidline's local server starts inside this
process and the program opens in its own window, with no browser tabs or address bar. Closing the window closes Bidline.

The window is Microsoft Edge WebView2, through the pywebview library that setup.bat installs. If pywebview is missing or
cannot open a window, Bidline opens in an Edge (or Chrome) app window instead, and the server stops by itself a few
seconds after the last Bidline window closes.

    pythonw app\\desktop.py                            Bidline
    pythonw app\\desktop.py --estimator PAGE.html      the offline wall estimator page in its own window
    python  app\\desktop.py --browser                  use the Edge app window (troubleshooting)

Messages go to desktop.log in the user folder: BidlineOffline\\userdata for a source install, %LOCALAPPDATA%\\Bidline Offline
for the .exe.
"""
import importlib.util, json, os, pathlib, shutil, socket, subprocess, sys, threading, time, urllib.request, webbrowser

FROZEN = getattr(sys, "frozen", False)   # True inside BidlineOffline.exe (PyInstaller)
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(sys.executable) if FROZEN else os.path.dirname(HERE)


def user_root():
    """This computer's own Bidline data: projects, settings, the window's saved state and this log. The same rule as
    store._user_root: BIDLINE_HOME if set; the .exe uses %LOCALAPPDATA%\\Bidline Offline (never its temporary unpack
    folder, which Windows may clean up); a source install keeps BidlineOffline\\userdata."""
    env = os.environ.get("BIDLINE_HOME")
    if env:
        return env
    if FROZEN:
        if os.name == "nt":
            return os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "Bidline Offline")
        return os.path.join(os.path.expanduser("~"), ".bidline-offline")
    return os.path.join(ROOT, "userdata")


USER = user_root()
os.makedirs(USER, exist_ok=True)
LOG = os.path.join(USER, "desktop.log")

if sys.stdout is None or sys.stderr is None:   # pythonw has no console
    sys.stdout = sys.stderr = open(LOG, "a", encoding="utf-8", buffering=1)

PAGE = """<!doctype html><meta charset="utf-8"><body style="margin:0;height:100vh;display:grid;place-items:center;
background:{bg};color:{fg};font:16px/1.5 'Segoe UI',Arial,sans-serif"><div style="text-align:center;max-width:560px;padding:24px">
<div style="font:700 28px 'Segoe UI',Arial,sans-serif;letter-spacing:.02em">{title}</div><p style="opacity:.8">{text}</p></div></body>"""


def log(*a):
    print(time.strftime("%Y-%m-%d %H:%M:%S"), *a, flush=True)


def tell(msg):
    """A message the user sees even without a console."""
    log(msg)
    if os.name == "nt" and not os.environ.get("BIDLINE_NO_LAUNCH"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, msg, "Bidline Offline", 0x40)
        except Exception:
            pass


def status_ok(port, timeout=3.0):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/status", timeout=timeout) as r:
            return r.status == 200 and "ollama" in json.loads(r.read().decode("utf-8", "replace"))
    except Exception:
        return False


def port_free(port):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        s.close()


def ollama_exe():
    """Ollama's program. Also found when it was installed after this process started, before PATH caught up."""
    exe = shutil.which("ollama")
    if exe:
        return exe
    for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("ProgramFiles")):
        if base:
            for p in (os.path.join(base, "Programs", "Ollama", "ollama.exe"), os.path.join(base, "Ollama", "ollama.exe")):
                if os.path.isfile(p):
                    return p
    return None


def start_ollama():
    """As run.bat does: start Ollama in the background if it is installed and not running."""
    try:
        urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1).close()
        return
    except Exception:
        pass
    exe = ollama_exe()
    if not exe:
        return
    try:
        subprocess.Popen([exe, "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=0x08000000 if os.name == "nt" else 0)   # CREATE_NO_WINDOW
    except Exception as e:
        log("could not start Ollama:", repr(e))


# ------------------------------------------------------------------ the local AI model (Ollama)
# Bidline reads scanned sheets and photos with a vision model that runs on this PC through Ollama. Digital PDF plans are
# measured without it. The model is about 6 GB, so it is not inside the program: on the first run Bidline asks whether to
# download and set it up now, and the "Local AI setup" page can do it any time later.

def vision_model():
    try:
        import store
        return store.get_settings().get("vision_model", "qwen2.5vl:7b")
    except Exception:
        return "qwen2.5vl:7b"


def ollama_has_model(model):
    """True when the vision model is already on this PC. Looks for its manifest on disk first, so the answer is right
    even while Ollama is not running; otherwise asks Ollama (starting it if needed)."""
    name, _, tag = model.partition(":")
    store_dir = os.environ.get("OLLAMA_MODELS") or os.path.join(os.path.expanduser("~"), ".ollama", "models")
    if os.path.isfile(os.path.join(store_dir, "manifests", "registry.ollama.ai", "library", name, tag or "latest")):
        return True
    if not ollama_exe():
        return False
    for i in range(6):   # Ollama starts with Windows and may still be starting
        try:
            with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=2) as r:
                names = [m.get("name", "") for m in json.loads(r.read().decode("utf-8", "replace")).get("models", [])]
            return any(n == model or n.split(":")[0] == name for n in names)
        except Exception:
            if i == 0:
                start_ollama()
            time.sleep(1)
    return False


def self_command(*args, console=False):
    """The command that runs this program again with these arguments: the .exe itself when frozen; otherwise Python with
    this script (python.exe rather than pythonw.exe when a console is needed)."""
    if FROZEN:
        return [sys.executable, *args]
    exe = sys.executable
    if console and os.path.basename(exe).lower() == "pythonw.exe":
        alt = os.path.join(os.path.dirname(exe), "python.exe")
        if os.path.isfile(alt):
            exe = alt
    return [exe, os.path.abspath(__file__), *args]


def attach_console():
    """Gives this process a console to print to and read from (the .exe and pythonw.exe have none of their own)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        k = ctypes.windll.kernel32
        if not k.GetConsoleWindow():
            k.AllocConsole()
        k.SetConsoleTitleW("Bidline Offline - local AI model setup")
        sys.stdout = sys.stderr = open("CONOUT$", "w", encoding="utf-8", errors="replace", buffering=1)
        sys.stdin = open("CONIN$", "r", encoding="utf-8", errors="replace")
    except Exception:
        pass


def ask_yes_no(title, text):
    if os.name != "nt" or os.environ.get("BIDLINE_NO_LAUNCH"):
        return False
    try:
        import ctypes
        return ctypes.windll.user32.MessageBoxW(0, text, title, 0x4 | 0x20 | 0x10000) == 6   # YesNo, question, topmost -> IDYES
    except Exception:
        return False


def offer_ai_setup():
    """On the first run, offer to download and set up the local AI model. Runs at most once (a marker in the user folder)."""
    if os.name != "nt" or os.environ.get("BIDLINE_NO_LAUNCH"):
        return
    marker = os.path.join(USER, "ai_offer_done")
    model = vision_model()
    if os.path.exists(marker) or ollama_has_model(model):
        return
    try:
        open(marker, "w").close()   # offer only once, whatever the answer
    except Exception:
        pass
    text = ("Bidline can read scanned drawings and photos with a vision model that runs entirely on this PC (Ollama, "
            f"about 6 GB for {model}). Digital PDF plans are measured without it.\n\n"
            "Download and set it up now? It runs in a separate window and Bidline keeps opening meanwhile. "
            "You can also do this later on the Local AI setup page.")
    if ask_yes_no("Bidline Offline - local AI model", text):
        try:
            subprocess.Popen(self_command("--setup-ai", console=True),
                             creationflags=0x00000010 if os.name == "nt" else 0)   # CREATE_NEW_CONSOLE
        except Exception as e:
            log("could not start the AI setup:", repr(e))


def run_ai_setup():
    """Downloads/install Ollama (via winget, else from ollama.com) and pulls the vision model, in a visible console."""
    attach_console()
    try:
        open(os.path.join(USER, "ai_offer_done"), "w").close()   # the first-run question is answered
    except Exception:
        pass
    model = vision_model()
    print("\n  BIDLINE OFFLINE - LOCAL AI MODEL SETUP")
    print("  ======================================\n")
    if not ollama_exe():
        if shutil.which("winget"):
            print("  Installing Ollama with winget (needs internet) ...\n")
            subprocess.call(["winget", "install", "-e", "--id", "Ollama.Ollama",
                             "--accept-package-agreements", "--accept-source-agreements"])
        else:
            print("  Opening the Ollama download page. Install Ollama, then come back here.\n")
            webbrowser.open("https://ollama.com/download")
            input("  Press Enter once Ollama is installed ... ")
    exe = ollama_exe()
    if not exe:
        print("\n  Ollama is still not installed. Get it from https://ollama.com/download and open Local AI setup again.")
        input("\n  Press Enter to close ... ")
        return
    start_ollama()
    print("  Waiting for Ollama to start ...")
    for _ in range(30):
        try:
            urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1).close()
            break
        except Exception:
            time.sleep(1)
    print(f"\n  Downloading the vision model {model} (about 6 GB, needs internet once) ...\n")
    subprocess.call([exe, "pull", model])
    print("\n  Done. Bidline will use the local AI model the next time it reads drawings.")
    input("\n  Press Enter to close ... ")


INFO = os.path.join(USER, "desktop.json")   # {"pid", "port", "mode"} of the Bidline running from this folder


def write_info(**info):
    tmp = INFO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(info, f)
    os.replace(tmp, INFO)


def read_info():
    try:
        with open(INFO, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


class InstanceLock:
    """Held for the life of the Bidline that runs the server for this folder; a second launch finds it taken."""
    def __init__(self):
        self.f = None

    def acquire(self):
        f = open(os.path.join(USER, "desktop.lock"), "a+")
        try:
            if os.name == "nt":
                import msvcrt
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        self.f = f   # released when the process ends
        return True


def focus_window(title):
    """Brings an open window with this title to the front (Windows)."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        u = ctypes.windll.user32
        h = u.FindWindowW(None, title)
        if not h:
            return False
        u.ShowWindow(h, 9)   # SW_RESTORE
        u.SetForegroundWindow(h)
        return True
    except Exception:
        return False


def join_running():
    """Another launch from this folder runs Bidline: show its window instead of starting a second one."""
    info = {}
    for _ in range(80):   # up to 40 seconds while it starts
        info = read_info()
        if info.get("port") and info.get("mode") != "starting" and status_ok(info["port"], 1.0):
            break
        time.sleep(0.5)
    else:
        tell("Bidline is still starting in the background. Wait a moment, then try again.")
        return 1
    log("Bidline is already running:", info)
    if info.get("mode") == "app":
        app_window(f"http://127.0.0.1:{info['port']}/")
    elif info.get("mode") == "closing":
        tell("Bidline is finishing a drawing read in the background. Try again in a minute.")
    elif not focus_window("Bidline Offline"):
        tell("Bidline Offline is already open. Look for its window on the taskbar.")
    return 0


class Bidline:
    """Starts Bidline's server in this process. Safe to call from two threads."""
    def __init__(self, mode):
        self.lock = threading.Lock()
        self.mode = mode     # "native" (its own window) or "app" (Edge app windows)
        self.url = None
        self.server = None   # the server module

    def up(self):
        with self.lock:
            if self.url:
                return self.url
            port = int(os.environ.get("BIDLINE_PORT", "8765"))
            if not port_free(port):   # used by another program, or by Bidline from another folder
                port = next((p for p in range(port + 1, port + 40) if port_free(p)), port)
            start_ollama()
            sys.path.insert(0, HERE)
            import server   # Bidline's Flask app
            threading.Thread(target=server.ml.bundle, daemon=True).start()   # trains the seed models on first run
            threading.Thread(target=lambda: server.app.run(host="127.0.0.1", port=port, debug=False, threaded=True,
                                                           use_reloader=False), daemon=True).start()
            for _ in range(150):   # up to 30 seconds
                if status_ok(port, 1.0):
                    self.server, self.url = server, f"http://127.0.0.1:{port}/"
                    write_info(pid=os.getpid(), port=port, mode=self.mode)
                    log("Bidline at", self.url, "|", self.mode)
                    return self.url
                time.sleep(0.2)
            raise RuntimeError("the server did not start")

    def wait_for_jobs(self, limit=900):
        """Let a drawing read that is still running finish before the process ends."""
        busy = lambda: self.server and any(j.get("status") == "running" for j in self.server.engine.JOBS.values())
        if busy():
            write_info(pid=os.getpid(), port=int(self.url.rsplit(":", 1)[1].strip("/")), mode="closing")
        t = time.time()
        while busy() and time.time() - t < limit:
            time.sleep(1)


def native_window(title, target, background, foreground):
    """Opens a native window and returns when it closes. target is a URL, or a function that returns one (the window shows
    "Starting..." until it does). Raises if pywebview cannot open a window."""
    import webview   # pywebview, installed by setup.bat
    try:
        webview.settings["ALLOW_DOWNLOADS"] = True   # Save to Excel, Build PowerPoint, Export Excel
    except Exception:
        pass
    win = webview.create_window(title, html=PAGE.format(bg=background, fg=foreground, title=title, text="Starting..."),
                                width=1440, height=900, min_size=(1024, 680), maximized=True,
                                text_select=True, zoomable=True, background_color=background)

    def boot():
        try:
            win.load_url(target() if callable(target) else target)
        except Exception as e:
            log("could not start:", repr(e))
            win.load_html(PAGE.format(bg=background, fg=foreground, title=title,
                                      text="It could not start. Open the BidlineOffline folder and double-click run.bat to see "
                                           f"what went wrong. Details are in {LOG}."))

    started = time.time()
    try:
        webview.start(boot, gui="edgechromium" if os.name == "nt" else None, private_mode=False,
                      storage_path=os.path.join(USER, "window"))
    except Exception as e:
        if time.time() - started < 2:   # no window could be opened
            raise
        log("the window closed with an error:", repr(e))   # it was open and in use: treat it as closed
    if time.time() - started < 2:   # returned at once: no window was shown
        raise RuntimeError("the window closed immediately")


def app_browser():
    bases = [os.environ.get(k) for k in ("PROGRAMFILES(X86)", "PROGRAMFILES", "LOCALAPPDATA")]
    for rel in (("Microsoft", "Edge", "Application", "msedge.exe"), ("Google", "Chrome", "Application", "chrome.exe")):
        for b in bases:
            if b and os.path.exists(os.path.join(b, *rel)):
                return os.path.join(b, *rel)
    return shutil.which("msedge") or shutil.which("chrome")


def app_window(url):
    """An Edge or Chrome window with no tabs or address bar; the default browser if neither is found."""
    if os.environ.get("BIDLINE_NO_LAUNCH"):   # tests open the page themselves
        log("window:", url)
        return
    exe = app_browser()
    if exe:
        subprocess.Popen([exe, f"--app={url}", "--start-maximized", "--no-first-run", "--no-default-browser-check"])
    else:
        webbrowser.open(url)


LOCK = None   # kept for the life of the process: the lock is released when its file closes


def main():
    args = sys.argv[1:]
    if args[:1] == ["--read-apart"]:   # the packaged program asked to read plans beside the one with the window (readapart.py)
        import readapart
        return readapart.main(args[1:])
    if "--setup-ai" in args:   # re-invoked by offer_ai_setup() in its own console window
        run_ai_setup()
        return 0
    os.chdir(ROOT)
    use_native = "--browser" not in args and importlib.util.find_spec("webview") is not None

    if "--estimator" in args:   # the offline wall estimator page: no server needed
        i = args.index("--estimator")
        page = os.path.abspath(args[i + 1]) if i + 1 < len(args) else ""
        if not os.path.exists(page):
            tell(f"The estimator page was not found:\n{page}")
            return 1
        url = pathlib.Path(page).as_uri()
        if use_native:
            try:
                native_window("Retaining Wall Estimator", url, "#F3F1EA", "#1B2A33")
                return 0
            except Exception as e:
                log("no native window, using an app window:", repr(e))
        app_window(url)
        return 0

    global LOCK
    LOCK = InstanceLock()
    if not LOCK.acquire():   # Bidline from this folder is already running
        return join_running()
    write_info(pid=os.getpid(), mode="starting")
    offer_ai_setup()   # first run only: ask about the local AI model while Bidline starts
    bl = Bidline("native" if use_native else "app")
    if use_native:
        try:
            native_window("Bidline Offline", bl.up, "#0B1824", "#E4ECF0")
            bl.wait_for_jobs()
            return 0
        except Exception as e:
            log("no native window, using an app window:", repr(e))
            bl.mode = "app"
            if bl.url:
                write_info(pid=os.getpid(), port=int(bl.url.rsplit(":", 1)[1].strip("/")), mode="app")
    try:
        url = bl.up()
    except Exception as e:
        tell(f"Bidline could not start ({e}). Open the BidlineOffline folder and double-click run.bat to see what went wrong.")
        return 1
    bl.server.AUTOSTOP = True     # pages report while they are open...
    bl.server.start_watchdog()    # ...and the server stops a few seconds after the last one closes
    app_window(url)
    threading.Event().wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
