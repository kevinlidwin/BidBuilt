"""Spoken commands' speech recogniser, run inside Bidline.

The Takeoff Workbench can take spoken commands. It never uses the browser's own speech recognition, because that sends
the sound to an online service; it sends a short recording to a recogniser on this computer instead. This module is
that recogniser, so nothing else has to be installed and run beside Bidline:

  - status(): is the speech library here, is the speech model here;
  - setup(): fetch both, once, on request. That one step needs the internet: the library (sherpa-onnx, from the Python
    package index) and a small English speech model (Whisper tiny.en, from the sherpa-onnx project's releases on
    GitHub). The model file is checked against a known SHA-256 before anything is unpacked from it;
  - recognise(wav): what was said in a short WAV recording, worked out on this computer. Nothing leaves it.

Nothing here runs until someone presses Set up; setup.bat does not fetch any of it.
"""
import hashlib
import io
import os
import struct
import subprocess
import sys
import tarfile
import threading
import time
import urllib.request
import wave

import store

FOLDER = "speech"
MODEL_URL = "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/sherpa-onnx-whisper-tiny.en.tar.bz2"
MODEL_SHA256 = "2bd6cf965c8bb3e068ef9fa2191387ee63a9dfa2a4e37582a8109641c20005dd"
MODEL_MB = 113
LIBRARY = "sherpa-onnx>=2.0.4,<3"
FILES = {"encoder": "tiny.en-encoder.int8.onnx", "decoder": "tiny.en-decoder.int8.onnx", "tokens": "tiny.en-tokens.txt"}
MAX_BYTES = 2 * 1024 * 1024          # a spoken command is a few seconds: 16 kHz, 16-bit, one channel is 32 KB a second
MAX_SECONDS = 30
_lock = threading.RLock()
_rec = None
SETUP = {"running": False, "ok": None, "log": "", "at": ""}


def folder():
    return os.path.join(store.USER_DIR, FOLDER)


def library():
    try:
        import sherpa_onnx  # noqa: F401
        return True
    except Exception:  # noqa: BLE001
        return False


def model_ready():
    return all(os.path.isfile(os.path.join(folder(), n)) and os.path.getsize(os.path.join(folder(), n)) > 0 for n in FILES.values())


def status():
    lib, model, frozen = library(), model_ready(), bool(getattr(sys, "frozen", False))
    why = ""
    if not lib and frozen:
        why = "The single-file Bidline cannot add the speech library. Run Bidline from its folder (setup.bat, then Bidline.bat) to use its own recogniser."
    elif not lib or not model:
        why = f"Not set up yet. Set up fetches the speech library and a {MODEL_MB} MB English speech model, once; after that it works with no connection."
    return {"bidline_speech": True, "library": lib, "model": model, "ready": lib and model, "why": why, "model_mb": MODEL_MB,
            "can_setup": not (frozen and not lib), "folder": folder(), "setup": dict(SETUP)}


def _quiet():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


def _fetch_model(url, sha256, note):
    """Download the model archive, check it, and unpack only the three files the recogniser reads."""
    os.makedirs(folder(), exist_ok=True)
    part = os.path.join(folder(), "model.download")
    h, got = hashlib.sha256(), 0
    try:
        with urllib.request.urlopen(url, timeout=60) as r, open(part, "wb") as f:   # noqa: S310 (a fixed https address)
            while True:
                chunk = r.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > 400 * 1024 * 1024:
                    raise ValueError("the file is far larger than the speech model should be")
                h.update(chunk)
                f.write(chunk)
                note(f"Fetching the speech model: {got // (1 << 20)} of about {MODEL_MB} MB ...")
        if h.hexdigest() != sha256:
            raise ValueError("the file that arrived is not the speech model Bidline expects (its SHA-256 differs), so it was not used")
        note("Unpacking the speech model ...")
        want, done = set(FILES.values()), set()
        with tarfile.open(part, mode="r:bz2") as tar:
            for m in tar:
                base = os.path.basename(m.name)
                if not m.isfile() or base not in want or base in done:
                    continue
                src = tar.extractfile(m)
                tmp = os.path.join(folder(), base + ".part")
                with open(tmp, "wb") as out:               # written under a fixed name in Bidline's own folder: the archive's paths are not followed
                    while True:
                        chunk = src.read(1 << 20)
                        if not chunk:
                            break
                        out.write(chunk)
                os.replace(tmp, os.path.join(folder(), base))
                done.add(base)
        if done != want:
            raise ValueError("the speech model's files were not all in the download")
    finally:
        try:
            os.remove(part)
        except OSError:
            pass


def setup(wait=False, url=None, sha256=None):
    """Fetch the speech library and model, in the background. Returns at once unless wait is set."""
    if getattr(sys, "frozen", False) and not library():
        raise ValueError(status()["why"])
    with _lock:
        if SETUP["running"]:
            return dict(SETUP)
        SETUP.update(running=True, ok=None, log="Starting ...", at=time.strftime("%Y-%m-%d %H:%M"))

    def note(text):
        SETUP["log"] = text

    def run():
        global _rec
        try:
            if not library():
                note("Installing the speech library ...")
                # the version this was tested with, or a later one of the same series. It has ready-built files for 64-bit
                # Windows on Python 3.10 to 3.14 (checked against the package index), so nothing is compiled here
                r = subprocess.run([sys.executable, "-m", "pip", "install", "--disable-pip-version-check", "--no-input", "--only-binary=:all:", LIBRARY],
                                   capture_output=True, text=True, timeout=1200, **_quiet())
                if r.returncode != 0:
                    raise ValueError("the speech library could not be installed: " + ((r.stderr or r.stdout or "").strip()[-500:] or "pip gave no reason"))
                if not library():
                    raise ValueError("the speech library was installed but would not load. On Windows that usually means the Microsoft Visual C++ "
                                     "Redistributable (x64) is missing: install it from Microsoft, then press Set up again")
            if not model_ready():
                _fetch_model(url or MODEL_URL, sha256 or MODEL_SHA256, note)
            _rec = None
            SETUP.update(ok=True, log="Set up. Spoken commands now work with no connection.")
        except Exception as e:  # noqa: BLE001
            SETUP.update(ok=False, log=f"Set up did not finish: {e}")
        finally:
            SETUP["running"] = False

    t = threading.Thread(target=run, daemon=True)
    t.start()
    if wait:
        t.join()
    return dict(SETUP)


def _samples(data):
    """A WAV recording as 16 kHz mono floats between -1 and 1."""
    import numpy as np
    if len(data) > MAX_BYTES:
        raise ValueError("That recording is too long for a spoken command.")
    try:
        with wave.open(io.BytesIO(data)) as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(n)
    except (wave.Error, EOFError, struct.error) as e:
        raise ValueError("That is not a WAV recording.") from e
    if width != 2 or ch < 1 or ch > 2 or rate < 8000 or rate > 48000:
        raise ValueError("The recording must be 16-bit WAV, one or two channels, 8 to 48 kHz.")
    x = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if ch == 2:
        x = x[: len(x) // 2 * 2].reshape(-1, 2).mean(axis=1)
    if len(x) / rate > MAX_SECONDS:
        raise ValueError("That recording is too long for a spoken command.")
    if rate != 16000 and len(x):
        x = np.interp(np.linspace(0, len(x) - 1, int(len(x) * 16000 / rate)), np.arange(len(x)), x).astype(np.float32)
    return x


def _recogniser():
    global _rec
    with _lock:
        if _rec is None:
            import sherpa_onnx
            d = folder()
            _rec = sherpa_onnx.OfflineRecognizer.from_whisper(encoder=os.path.join(d, FILES["encoder"]), decoder=os.path.join(d, FILES["decoder"]),
                                                              tokens=os.path.join(d, FILES["tokens"]), language="en", task="transcribe",
                                                              num_threads=max(1, min(4, (os.cpu_count() or 2) - 1)))
        return _rec


def recognise(data):
    """The words in a short WAV recording. Raises ValueError with a plain reason when it cannot say."""
    if not (library() and model_ready()):
        raise ValueError("Bidline's speech recogniser is not set up yet.")
    x = _samples(data)
    if len(x) < 1600:                                      # under a tenth of a second
        return ""
    rec = _recogniser()
    with _lock:
        s = rec.create_stream()
        s.accept_waveform(16000, x)
        rec.decode_stream(s)
        return (s.result.text or "").strip()
