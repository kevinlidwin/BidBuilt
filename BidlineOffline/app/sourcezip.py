"""Bidline's own source as one zip.

Bidline is free software under the GNU AGPL (NOTICE.txt): whoever gets it, or uses a changed copy over a network, can
get its source. The About & licenses page offers this zip; packaging/build.bat writes a copy into source/ before it
freezes the .exe, because the frozen program has no .py files of its own left to zip.

What goes in: the program (app/), how it is installed, started and packaged, and the license files. What never goes in:
the user's own data (projects, trained models, settings), wherever it is kept, and build leftovers.

    python sourcezip.py OUT.zip      writes the zip
"""
import io
import os
import sys
import zipfile

TOP = ("app", "packaging", "README.md", "LICENSE.txt", "NOTICE.txt", "THIRD-PARTY-NOTICES.txt", "requirements.txt",
       "setup.bat", "run.bat", "run.sh", "Bidline.bat", "workbench-agent")
SKIP_FILES = (".pyc", ".pyo")
SKIP_DIRS = {"__pycache__", ".venv", ".buildvenv", "build", "dist", "Output", "userdata", "node_modules", ".git"}
NAME = "bidline-source.zip"


def build(root, user_dir=None):
    """The zip's bytes, made from the Bidline folder `root`. `user_dir` (the folder with the user's data) is left out
    even when it sits inside `root`."""
    root = os.path.abspath(root)
    skip_abs = {os.path.normcase(os.path.abspath(user_dir))} if user_dir else set()
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for top in TOP:
            p = os.path.join(root, top)
            if os.path.isfile(p):
                z.write(p, "Bidline/" + top)
                continue
            for dp, dn, fn in os.walk(p):
                dn[:] = sorted(d for d in dn if d not in SKIP_DIRS
                               and os.path.normcase(os.path.abspath(os.path.join(dp, d))) not in skip_abs)
                for f in sorted(fn):
                    if f.endswith(SKIP_FILES):
                        continue
                    fp = os.path.join(dp, f)
                    z.write(fp, "Bidline/" + os.path.relpath(fp, root).replace(os.sep, "/"))
    return buf.getvalue()


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(here), "source", NAME)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    data = build(os.path.dirname(here), os.environ.get("BIDLINE_HOME") or os.path.join(os.path.dirname(here), "userdata"))
    with open(out, "wb") as fh:
        fh.write(data)
    print(f"{out}: {len(data) / 1e6:.1f} MB")
