"""Spoken commands' speech recogniser inside Bidline (app/speech.py). Run: python tests/test_speech.py
  1. Before it is set up, Bidline says so and why, and refuses a recording with a plain reason.
  2. Only Bidline's own pages and programs on this computer can set it up or send it sound.
  3. Set up checks the speech model it fetched against a known SHA-256, refuses a file that differs, and unpacks only
     the three files the recogniser reads, under fixed names in Bidline's own folder (a stand-in archive on this
     computer is fetched here, never the internet).
  4. Where the speech library and the real model are on this computer (BL_SPEECH_MODEL names the model's folder) it
     recognises real recordings (BL_SPEECH_WAVS names a folder of WAV files with expected.json). Skipped otherwise."""
import hashlib, http.server, io, json, os, struct, sys, tarfile, tempfile, threading
HERE = os.path.dirname(os.path.abspath(__file__))
os.environ["BIDLINE_HOME"] = tempfile.mkdtemp(prefix="bidline_speech_test_")
sys.path.insert(0, os.path.join(HERE, "..", "app"))
import server, speech  # noqa: E402

FAILS = []


def check(label, ok, extra=""):
    print(f"{'PASS' if ok else 'FAIL'}  {label}" + (f"  | {extra}" if extra else ""))
    if not ok:
        FAILS.append(label)


def wav(seconds=1.0, rate=16000, width=2, ch=1):
    n = int(seconds * rate) * width * ch
    return b"RIFF" + struct.pack("<I", 36 + n) + b"WAVEfmt " + struct.pack("<IHHIIHH", 16, 1, ch, rate, rate * width * ch, width * ch, 8 * width) + b"data" + struct.pack("<I", n) + bytes(n)


c = server.app.test_client()
J = {"Content-Type": "application/json"}
send = lambda data, **h: c.post("/api/speech/inference", data={"file": (io.BytesIO(data), "command.wav")}, content_type="multipart/form-data", headers=h)

# ---- 1. before set-up
st = c.get("/api/speech").get_json()
check("Bidline says its recogniser is not set up, and what set-up will fetch", st["bidline_speech"] is True and st["model"] is False and st["ready"] is False and "MB" in st["why"] and st["can_setup"] is True, st["why"])
r = send(wav())
check("a recording sent before set-up is refused with the reason", r.status_code == 409 and "not set up" in r.get_json()["error"], r.get_json())

# ---- 2. who may use it
r = send(wav(), Origin="https://elsewhere.example.com")
check("a page from another address cannot send it sound", r.status_code == 403)
r = c.post("/api/speech/setup", data="{}", headers={**J, "Origin": "https://elsewhere.example.com"})
check("a page from another address cannot start set-up", r.status_code == 403)
r = c.post("/api/speech/setup", data="x=1", headers={"Content-Type": "application/x-www-form-urlencoded"})
check("set-up takes JSON only (a plain web form cannot start it)", r.status_code == 415)
r = c.post("/api/speech/inference", data={"note": "no file"}, content_type="multipart/form-data")
check("a request with no recording is refused", r.status_code == 400)

# ---- 3. set-up: the checksum, and what is unpacked
def archive(extra_bad=True):
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:bz2") as tar:
        def add(name, data):
            ti = tarfile.TarInfo(name); ti.size = len(data); tar.addfile(ti, io.BytesIO(data))
        for n in speech.FILES.values():
            add("model/" + n, b"stand-in " + n.encode())
        add("model/test_wavs/0.wav", b"not wanted")
        if extra_bad:
            add("../../outside.txt", b"must never be written")
            add("model/../../" + speech.FILES["tokens"], b"a second copy by a climbing path")
    return buf.getvalue()

good = archive()
served = {"/good.tar.bz2": good, "/bad.tar.bz2": good[:-20] + b"x" * 20}
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = served.get(self.path)
        self.send_response(200 if body else 404); self.send_header("Content-Length", str(len(body or b""))); self.end_headers(); self.wfile.write(body or b"")
    def log_message(self, *a):
        pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
url = f"http://127.0.0.1:{srv.server_address[1]}"
real_library = speech.library
speech.library = lambda: True                                    # the library's own install is pip's; this part is about the model
os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"
s = speech.setup(wait=True, url=url + "/bad.tar.bz2", sha256=hashlib.sha256(good).hexdigest())
check("a download that is not the expected file is refused and nothing is unpacked", speech.SETUP["ok"] is False and "SHA-256 differs" in speech.SETUP["log"] and not speech.model_ready()
      and not os.path.exists(os.path.join(speech.folder(), "model.download")), speech.SETUP["log"])
s = speech.setup(wait=True, url=url + "/good.tar.bz2", sha256=hashlib.sha256(good).hexdigest())
names = sorted(os.listdir(speech.folder()))
check("the expected file is unpacked: the three model files and nothing else", speech.SETUP["ok"] is True and names == sorted(speech.FILES.values()), str(names))
check("a file in the archive that tries to climb out of the folder is not written", not os.path.exists(os.path.join(os.path.dirname(os.path.dirname(speech.folder())), "outside.txt"))
      and not os.path.exists(os.path.join(os.path.dirname(speech.folder()), "outside.txt"))
      and open(os.path.join(speech.folder(), speech.FILES["tokens"]), "rb").read() == b"stand-in " + speech.FILES["tokens"].encode())
check("Bidline then reports the model as present", c.get("/api/speech").get_json()["model"] is True)
srv.shutdown()
r = send(b"this is not a recording")
check("something that is not a WAV recording is refused", r.status_code == 400 and "not a WAV" in r.get_json()["error"], r.get_json())
r = send(wav(40))
check("a recording far longer than a command is refused", r.status_code in (400, 413), str(r.status_code))
r = send(wav(1, width=1))
check("a recording in a format it does not take is refused with what it does take", r.status_code == 400 and "16-bit" in r.get_json()["error"])
speech.library = real_library

# ---- 4. the real thing, where it is here
model, wavs = os.environ.get("BL_SPEECH_MODEL"), os.environ.get("BL_SPEECH_WAVS")
if real_library() and model and wavs and all(os.path.isfile(os.path.join(model, n)) for n in speech.FILES.values()):
    import re, shutil
    for n in speech.FILES.values():
        shutil.copyfile(os.path.join(model, n), os.path.join(speech.folder(), n))
    speech._rec = None
    check("with the library and the real model in place it reports ready", c.get("/api/speech").get_json()["ready"] is True)
    words = lambda t: re.sub(r"[^a-z0-9/ ]", "", t.lower()).split()
    exp = json.load(open(os.path.join(wavs, "expected.json")))
    r = send(open(os.path.join(wavs, "human_0.wav"), "rb").read())
    got = r.get_json().get("text", "")
    check("a recording of a person reading a sentence comes back word for word", r.status_code == 200 and words(got) == words(exp["human_0.wav"]), got)
    heard = {}
    for name in sorted(exp):
        if name != "human_0.wav":
            heard[name] = send(open(os.path.join(wavs, name), "rb").read()).get_json().get("text", "")
    for name, text in heard.items():
        print(f"      heard {name}: {text!r}  (said: {exp[name]!r})")
    check("spoken commands in two test voices come back as text", all(isinstance(t, str) and t for t in heard.values()), str(len(heard)))
    check("a second of silence comes back as no command", len(words(send(wav(1)).get_json().get("text", ""))) <= 3)
    r = send(wav(0.05))
    check("a recording too short to hold a word comes back empty", r.status_code == 200 and r.get_json()["text"] == "")
else:
    print("SKIP  recognising real recordings: the speech library, BL_SPEECH_MODEL or BL_SPEECH_WAVS is not here")

print("\nALL PASS" if not FAILS else f"\n{len(FAILS)} FAILED: " + "; ".join(FAILS))
sys.exit(1 if FAILS else 0)
