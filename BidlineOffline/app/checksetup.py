"""Setup's own check that every library Bidline needs really opens, run by setup.bat right after pip.
With --program: that Bidline itself starts, run by setup.bat once the models are trained.

The PDF library needs Microsoft's C++ runtime (msvcp140.dll). Most PCs have it because some other program put it there,
but Windows does not come with it, and without it the library installs and then fails to open. scikit-learn brings its
own copy of that file, so the first fix is to put the same file next to the PDF library: no download and no
administrator password. If that is not enough, the message names the one thing to install."""
import importlib.util
import os
import shutil
import subprocess
import sys

NEEDED = (("flask", "Flask"), ("numpy", "numpy"), ("sklearn", "scikit-learn"), ("openpyxl", "openpyxl"),
          ("PIL", "Pillow"), ("requests", "requests"), ("pymupdf", "PyMuPDF"))
RUNTIME = "https://aka.ms/vs/17/release/vc_redist.x64.exe"


def opens(module):
    """(True, "") when a fresh Python can import the module, else (False, the last line of the error)."""
    r = subprocess.run([sys.executable, "-c", f"import {module}"], capture_output=True, text=True, errors="replace")
    lines = (r.stderr or "").strip().splitlines()
    return r.returncode == 0, lines[-1] if lines else ""


def folder(module):
    spec = importlib.util.find_spec(module)
    return os.path.dirname(spec.origin) if spec and spec.origin else ""


def lend_runtime(source=None, target=None):
    """Copies scikit-learn's msvcp140.dll next to the PDF library when it has none. True when a copy was made."""
    source = source or os.path.join(folder("sklearn"), ".libs", "msvcp140.dll")
    target = os.path.join(target or folder("pymupdf"), "msvcp140.dll")
    if not os.path.isfile(source) or os.path.exists(target):
        return False
    shutil.copyfile(source, target)
    return True


def starts(app=None, limit=300):
    """(True, "") when Bidline's own program loads in a fresh Python, else (False, the last line of the error). A library
    can open and the program still not: files written for a newer Python than this PC's stop with a SyntaxError at start,
    after setup has said it finished. The whole error goes to setup_check.log in the user folder."""
    app = app or os.path.dirname(os.path.abspath(__file__))
    home = os.environ.get("BIDLINE_HOME") or os.path.join(os.path.dirname(app), "userdata")
    try:
        r = subprocess.run([sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import server", app],
                           cwd=os.path.dirname(app), capture_output=True, text=True, errors="replace", timeout=limit)
    except subprocess.TimeoutExpired:
        return False, f"no answer in {limit} seconds"
    if r.returncode == 0:
        return True, ""
    try:
        os.makedirs(home, exist_ok=True)
        with open(os.path.join(home, "setup_check.log"), "w", encoding="utf-8") as f:
            f.write(f"Python {sys.version}\n{r.stderr or r.stdout or ''}")
    except OSError:
        pass
    lines = (r.stderr or "").strip().splitlines()
    return False, lines[-1] if lines else ""


def program(app=None):
    """The last check of setup.bat: does Bidline itself start here? 0 when it does, 1 with a plain message when not."""
    ok, why = starts(app)
    if ok:
        print("    Bidline starts on this PC.")
        return 0
    print("\n  The libraries are in, but Bidline itself does not start on this PC:")
    print(f"    {why or 'it stopped without a message'}")
    print(f"  This is a fault in Bidline, not something you did. This PC's Python is {sys.version.split()[0]}.")
    print("  The whole message is in userdata\\setup_check.log. Your projects are safe.")
    return 1


def main():
    if "--program" in sys.argv[1:]:
        return program()
    bad = []
    for module, name in NEEDED:
        ok, why = opens(module)
        if not ok and module == "pymupdf" and "DLL" in why and lend_runtime():
            ok, why = opens(module)
        if not ok:
            bad.append((name, why))
    if not bad:
        return 0
    print("\n  These libraries were installed but do not open on this PC:")
    for name, why in bad:
        print(f"    {name}: {why or 'it stopped without a message'}")
    if any("DLL" in why for _, why in bad):
        print(f"  Install Microsoft's C++ runtime from {RUNTIME}\n  (free, takes a minute), then run setup.bat again.")
    else:
        print("  Close Bidline, delete the folder .venv next to setup.bat, then run setup.bat again.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
