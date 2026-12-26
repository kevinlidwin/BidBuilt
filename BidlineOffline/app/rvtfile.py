"""Opens .rvt files. The header (release, build, saved name) and the preview picture are read here by BidLine's own code.
The building itself is read by the open-source package "rvt" (project rvt-rs, Apache License 2.0), an optional library
that setup.bat or the modeler's Set up button installs: it turns the file into IFC on this computer, and bimifc.py opens
the result. No Autodesk software is used and nothing leaves the computer. That reader calls its support for Revit 2026
files experimental, so what it says it approximated is kept with the model and shown."""
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading

PACKAGE, VERSION = "rvt", "0.30.0"
_SIG = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
SETUP = {"state": "idle", "log": ""}


# ---------------------------------------------------------------- the container (a compound file: a small file system)
def streams(path, want):
    """The named streams of a compound file, as {name: bytes}."""
    with open(path, "rb") as f:
        head = f.read(512)
        if head[:8] != _SIG:
            raise ValueError("This is not a Revit file: it does not start the way .rvt files do.")
        ss = 1 << struct.unpack_from("<H", head, 30)[0]
        ms = 1 << struct.unpack_from("<H", head, 32)[0]
        nfat, dir0, cutoff, mini0, nmini, dif0, ndif = struct.unpack_from("<I", head, 44)[0], *struct.unpack_from("<I", head, 48), *struct.unpack_from("<IIIII", head, 56)
        size = os.path.getsize(path)

        def sector(i):
            f.seek((i + 1) * ss)
            return f.read(ss)
        dif = list(struct.unpack_from("<109I", head, 76))
        n = 0
        while dif0 < 0xFFFFFFFA and n <= ndif:
            x = struct.unpack(f"<{ss // 4}I", sector(dif0))
            dif += x[:-1]
            dif0 = x[-1]
            n += 1
        fat = []
        for i in [x for x in dif if x < 0xFFFFFFFA][:nfat]:
            fat += struct.unpack(f"<{ss // 4}I", sector(i))

        def chain(i, limit):
            out, left = [], limit
            while i < 0xFFFFFFFA and left > 0:
                out.append(sector(i))
                left -= ss
                i = fat[i] if i < len(fat) else 0xFFFFFFFE
            return b"".join(out)[:limit]
        d = chain(dir0, size)
        ent = []
        for k in range(0, len(d) - 127, 128):
            ln = struct.unpack_from("<H", d, k + 64)[0]
            ent.append((d[k:k + max(0, ln - 2)].decode("utf-16-le", "replace"), d[k + 66], struct.unpack_from("<I", d, k + 116)[0], struct.unpack_from("<Q", d, k + 120)[0]))
        root = next(e for e in ent if e[1] == 5)
        out, mini, mfat = {}, None, None
        for nm, kind, st, sz in ent:
            if kind != 2 or nm not in want or sz > 64_000_000:
                continue
            if sz >= cutoff:
                out[nm] = chain(st, sz)
            else:
                if mini is None:
                    mini = chain(root[2], root[3])
                    b = chain(mini0, nmini * ss)
                    mfat = struct.unpack(f"<{len(b) // 4}I", b)
                buf, i = [], st
                while i < 0xFFFFFFFA and len(buf) * ms < sz:
                    buf.append(mini[i * ms:(i + 1) * ms])
                    i = mfat[i] if i < len(mfat) else 0xFFFFFFFE
                out[nm] = b"".join(buf)[:sz]
        return out


def info(path):
    """What the file says about itself: {"release", "build", "saved_as"} and whether it holds a preview picture."""
    s = streams(path, {"BasicFileInfo", "RevitPreview4.0"})
    raw = s.get("BasicFileInfo", b"")
    text = max((raw[k:].decode("utf-16-le", "ignore") for k in (0, 1)), key=lambda t: len(re.findall(r"[ -~]", t)))
    both = raw.decode("utf-16-le", "ignore") + "\n" + raw[1:].decode("utf-16-le", "ignore")
    rel = re.search(r"Format:\s*(\d{4})", both) or re.search(r"Autodesk Revit\D{0,20}(\d{4})", both) or re.search(r"(20\d\d)", both)
    bld = re.search(r"Build:\s*([^\r\n]+)", both) or re.search(r"(\d{8}_\d{4}\(x64\))", both)
    sv = re.search(r"Last Save Path:\s*([^\r\n]+)", both)
    del text
    return {"release": rel.group(1) if rel else "", "build": bld.group(1).strip() if bld else "", "saved_as": re.split(r"[\\/]", sv.group(1).strip())[-1] if sv else "", "preview": preview(path, s) is not None}


def preview(path, s=None):
    """The preview picture kept in the file, as PNG bytes, or None."""
    d = (s or streams(path, {"RevitPreview4.0"})).get("RevitPreview4.0", b"")
    a = d.find(b"\x89PNG\r\n\x1a\n")
    b = d.rfind(b"IEND")
    return d[a:b + 8] if 0 <= a < b else None


# ---------------------------------------------------------------- family files (.rfa): one component with its types and sizes
_KIND = {"Doors": "door", "Windows": "window", "Structural Columns": "column", "Columns": "column"}
_UNIT = {"mm": 1 / 304.8, "cm": 1 / 30.48, "m": 1 / .3048, "\"": 1 / 12, "in": 1 / 12, "'": 1.0, "ft": 1.0}


def _feet(text, unit):
    """A length as Revit writes it (762.00, 400 mm, 2' - 6 1/2") in feet, or None."""
    text = text.strip()
    m = re.fullmatch(r"(-?\d+(?:\.\d+)?)\s*(mm|cm|m)?", text)
    if m:
        return float(m.group(1)) * _UNIT.get(m.group(2) or unit, 1.0)
    m = re.fullmatch(r"(?:(-?\d+(?:\.\d+)?)'\s*-?\s*)?(?:(\d+(?:\.\d+)?)?\s*(?:(\d+)/(\d+))?\")?", text)
    if m and text:
        frac = int(m.group(3)) / int(m.group(4)) if m.group(3) and int(m.group(4)) else 0
        return float(m.group(1) or 0) + (float(m.group(2) or 0) + frac) / 12
    return None


def family(path):
    """A family file's name, category, preview picture and types, each with its settings and the width, depth and height
    they state. The file keeps this as plain text next to the shape, so it is read exactly."""
    import base64
    import xml.etree.ElementTree as ET
    s = streams(path, {"PartAtom", "BasicFileInfo", "RevitPreview4.0"})
    raw = s.get("PartAtom", b"").strip(b"\0 \r\n\t")
    if not raw or b"<!DOCTYPE" in raw[:4000] or b"<!ENTITY" in raw:
        raise ValueError("This family file does not list its types.")
    try:
        root = ET.fromstring(raw)
    except ET.ParseError:
        raise ValueError("The list of types in this family file could not be read.")
    tag = lambda e: e.tag.split("}")[-1]
    kid = lambda e, n: next((c for c in e if tag(c) == n), None)
    text = lambda e: (e.text or "").strip() if e is not None else ""
    cat = ""
    for c in root:
        if tag(c) == "category" and "revit" in text(kid(c, "scheme")):
            cat = text(kid(c, "term"))
    fam = kid(root, "family")
    types = []
    for part in ([c for c in fam if tag(c) == "part"] if fam is not None else [])[:400]:
        rows, seen = [], set()
        for c in part:
            if tag(c) == "title":
                continue
            nm = c.get("displayName") or tag(c).replace("_", " ")
            val = text(c)
            if (nm, val) in seen or not val:
                continue
            seen.add((nm, val))
            r = {"name": nm[:80], "value": val[:200]}
            if c.get("typeOfParameter") in ("Length", "Duct Size", "Pipe Size", "Section Dimension"):
                ft = _feet(val, c.get("units") or "")
                if ft is not None:
                    r["ft"] = round(ft, 4)
            rows.append(r)
        size = {}
        for key, words in (("w", ("width", "overall width", "unit width", "rough width", "b")), ("d", ("depth", "length", "overall depth", "unit depth", "unit length", "thickness", "d")), ("h", ("height", "overall height", "unit height"))):
            hit = next((r["ft"] for w in words for r in rows if r["name"].lower() == w and r.get("ft", 0) > .02), None)
            if hit:
                size[key] = hit
        types.append({"name": text(kid(part, "title"))[:120] or "Type", "size": size, "params": rows[:120]})
    pic = preview(path, s)
    return {"name": os.path.splitext(text(kid(root, "title")))[0][:120], "category": cat, "kind": _KIND.get(cat, "item"), "types": types, "rvt": info(path), "preview": "data:image/png;base64," + base64.b64encode(pic).decode() if pic else ""}


# ---------------------------------------------------------------- the reader package
def installed():
    try:
        from importlib import metadata
        return metadata.version(PACKAGE)
    except Exception:   # noqa: BLE001 - not there, or a broken install: both mean it has to be set up
        return ""


def status():
    v = installed()
    return {"ready": bool(v), "version": v, "wanted": VERSION, "setup": dict(SETUP), "can_setup": not getattr(sys, "frozen", False)}


def _quiet():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}


def setup():
    """Installs the reader into BidLine's own Python environment, in the background. Only a ready-built copy is taken."""
    if getattr(sys, "frozen", False):
        raise ValueError("This copy of BidLine is a single program file, so the .rvt reader has to be built into it.")
    if SETUP["state"] == "running":
        return
    SETUP.update(state="running", log="")

    def run():
        try:
            r = subprocess.run([sys.executable, "-m", "pip", "install", "--only-binary", ":all:", "--disable-pip-version-check", f"{PACKAGE}=={VERSION}"], capture_output=True, text=True, timeout=600, **_quiet())
            SETUP.update(state="done" if r.returncode == 0 else "failed", log=(r.stdout + r.stderr)[-1500:])
        except (OSError, subprocess.SubprocessError) as e:
            SETUP.update(state="failed", log=str(e))
    threading.Thread(target=run, daemon=True).start()


def to_ifc(path, out, timeout=1800):
    """Reads the building out of a .rvt file into an IFC file. Returns the reader's own notes. Runs in a process of its own,
    so a file that trips the reader cannot take BidLine down with it."""
    if not installed():
        raise ValueError("The .rvt reader is not set up yet.")
    if getattr(sys, "frozen", False):
        return convert(path, out)
    r = subprocess.run([sys.executable, "-I", os.path.abspath(__file__), path, out], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **_quiet())
    if r.returncode != 0 or not os.path.exists(out):
        last = (r.stderr.strip().splitlines() or ["it stopped without a message"])[-1]
        raise ValueError(f"The .rvt reader could not read this file: {last[:300]}")
    try:
        return json.loads(r.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return []


def convert(path, out):
    import warnings
    import rvt as reader   # the package, not this file: this module is only ever imported as rvtfile or run as a script
    with warnings.catch_warnings(record=True) as w:
        warnings.simplefilter("always")
        f = reader.RevitFile(path)
        text = f.write_ifc()
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(out)))
    with os.fdopen(fd, "w", encoding="utf-8") as h:
        h.write(text)
    os.replace(tmp, out)
    return [str(x.message)[:600] for x in w][:20]


if __name__ == "__main__":
    print(json.dumps(convert(sys.argv[1], sys.argv[2])))
