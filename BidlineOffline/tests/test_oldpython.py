"""Setup accepts Python 3.10 and newer. Python 3.12 and later also allow the outer quote mark inside an f-string's braces, a
backslash there and a line break; 3.10 and 3.11 refuse to load such a file at all. This looks for them in every file of the app."""
import glob
import io
import os
import sys
import tokenize

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def newer(text):
    """[(line, what)] that only Python 3.12 and later understand."""
    out, open_ = [], []                                               # open_: the quote of each f-string being read
    for t in tokenize.generate_tokens(io.StringIO(text).readline):
        name = tokenize.tok_name[t.type]
        if name in ("FSTRING_START", "STRING") and open_:
            q = t.string.lstrip("rRbBuUfF")
            q = q[:3] if q[:3] in ('"""', "'''") else q[:1]
            for o in open_:
                if q == o or len(o) == 1 and o in t.string:
                    out.append((t.start[0], "the outer quote mark inside the braces"))
                elif "\\" in t.string:
                    out.append((t.start[0], "a backslash inside the braces"))
        if name == "FSTRING_START":
            q = t.string.lstrip("rRbBuUfF")
            open_.append(q)
        elif name == "FSTRING_END":
            open_.pop()
        elif name in ("NL", "COMMENT") and open_ and len(open_[-1]) == 1:
            out.append((t.start[0], "a line break inside the braces"))
    return out


if sys.version_info < (3, 12):
    print("SKIP: this Python would have refused the files itself")
    sys.exit(0)
assert newer('x = f"{a["b"]}"') and newer('x = f"{\'\\n\'.join(a)}"') and not newer('x = f"{a[\'b\']} {f\'{c}\'}"')
bad = []
for f in sorted(glob.glob(os.path.join(ROOT, "app", "**", "*.py"), recursive=True)):
    with open(f, encoding="utf-8") as h:
        bad += [f"{os.path.relpath(f, ROOT)}:{n}: {w}" for n, w in newer(h.read())]
print("\n".join(bad) or "OK: every file loads on Python 3.10 and newer")
sys.exit(bool(bad))
