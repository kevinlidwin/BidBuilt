"""Reading the plans in a program of its own, so Bidline's window keeps answering while a set is read.

Turning a page into a picture and reading the lettering on a scan hold up everything else in the program that does it,
for a minute or more on a large sheet. So the reading runs in a second copy of Python: it prints what it is doing, one
JSON line at a time, and leaves the finished sheets in a file. Pages that have to be read from their picture are shared
out between a few more copies.

    python readapart.py read <project id> <file for the result>
    python readapart.py ocr <pdf> <page index> <searchable pdf to write>

read() is what the engine calls. When no second program can be started it raises Unavailable, and the engine reads in
its own process as it always did.
"""
import atexit
import json
import os
import pickle
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
FLAG = "--read-apart"          # how the packaged .exe is asked to do this job (desktop.py)


class Unavailable(Exception):
    pass


def command(*args):
    if getattr(sys, "frozen", False):
        return [sys.executable, FLAG, *args]
    return [sys.executable, os.path.join(HERE, "readapart.py"), *args]


def _start(args, **kw):
    import store
    env = dict(os.environ, BIDLINE_HOME=store.USER_DIR, PYTHONIOENCODING="utf-8", OMP_THREAD_LIMIT="1")
    # below normal, so the window stays quick while every core is reading
    quiet = {"creationflags": 0x08000000 | 0x00004000} if os.name == "nt" else {}
    return subprocess.Popen(command(*args), stdin=subprocess.DEVNULL, env=env, cwd=HERE, **quiet, **kw)


def read(pid, tell):
    """The project's sheets, read in a second program. tell(event) gets each line it reports."""
    fd, out = tempfile.mkstemp(suffix=".read")
    os.close(fd)
    try:
        try:
            proc = _start(["read", pid, out], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except OSError as e:
            raise Unavailable(str(e))
        began = False
        with proc.stdout:
            for line in proc.stdout:
                try:
                    event = json.loads(line.decode("utf-8"))
                except ValueError:
                    continue            # a library's own chatter
                began = True
                tell(event)
        code = proc.wait()
        if code or not os.path.getsize(out):
            raise Unavailable(f"it stopped with code {code}" + ("" if began else " before it began"))
        with open(out, "rb") as f:      # written by the copy of Bidline just started, never by anyone else
            return pickle.load(f)
    finally:
        try:
            os.remove(out)
        except OSError:
            pass


class Pages:
    """Searchable copies of the pages that have no text, made ahead by a few programs working side by side."""

    def __init__(self, jobs):
        """jobs: [(key, pdf path, page index)] in the order they will be asked for."""
        self.dir = tempfile.mkdtemp(prefix="bidline_ocr_")
        self.waiting = list(jobs)
        self.running = {}
        self.many = max(1, min(4, (os.cpu_count() or 2) - 1))
        atexit.register(self.close)
        self.fill()

    def fill(self):
        for k in [k for k, p in self.running.items() if p.poll() is not None]:
            self.running.pop(k)
        while self.waiting and len(self.running) < self.many:
            key, path, pno = self.waiting.pop(0)
            try:
                self.running[key] = _start(["ocr", path, str(pno), self.path(key)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError:
                self.waiting = []

    def path(self, key):
        return os.path.join(self.dir, f"{key}.pdf")

    def get(self, key):
        """The searchable copy's path, waiting for it if need be; None when that page could not be read this way."""
        while True:
            self.fill()
            if key in self.running:
                try:
                    self.running[key].wait(0.5)         # and keep the others going meanwhile
                except subprocess.TimeoutExpired:
                    continue
            elif not any(j[0] == key for j in self.waiting):
                return self.path(key) if os.path.exists(self.path(key)) else None
            else:                                       # not started yet: wait for a free place
                next(iter(self.running.values())).wait()

    def close(self):
        import shutil
        for p in self.running.values():
            p.kill()
            p.wait()
        shutil.rmtree(self.dir, ignore_errors=True)


def main(args):
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import engine
    if args[0] == "ocr":
        import geometry
        import pymupdf
        doc = pymupdf.open(args[1])
        page, _text = engine.ocr_copy(geometry.upright(doc[int(args[2])]))
        if page is None:
            return 1
        page.parent.save(args[3] + ".part")
        os.replace(args[3] + ".part", args[3])          # there only when it is whole
        return 0
    import store
    say = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
    os.dup2(2, 1)                                       # what the PDF and lettering libraries print is not ours
    engine.TELL = lambda event: say.write(json.dumps(event) + "\n")
    pid = args[1]
    sheets = engine.ingest(store.load_project(pid), pid)
    with open(args[2], "wb") as f:
        pickle.dump(sheets, f)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
