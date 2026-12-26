"""Workbook formula -> the JavaScript the wall estimate runs (app/static/walls/model.js). Same output, character for character,
as the shipped functions, so a formula can be changed in the workbook and in the page together. `python xl2js.py` checks that."""
import json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
WALLS = os.path.join(HERE, "..", "..", "app", "static", "walls")
TOK = re.compile(r"""\s*(?:(?P<num>\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)(?![A-Za-z(])|(?P<str>"(?:[^"]|"")*")|(?P<err>\#(?:N/A|REF!|VALUE!|DIV/0!|NUM!|NAME\?))
  |(?P<ref>(?:(?:'(?:[^']|'')+'|[A-Za-z_][\w.]*)!)?\$?[A-Z]{1,3}\$?\d+(?::\$?[A-Z]{1,3}\$?\d+)?)(?![\w(.])
  |(?P<fn>[A-Za-z_][\w.]*)\(|(?P<name>[A-Za-z_][\w.]*)|(?P<op><=|>=|<>|[-+*/^&=<>(),%]))""", re.X)
LAZY = {"IF", "IFERROR", "CHOOSE", "IFS"}
OPS = [{"=": "eq", "<>": "ne", "<": "lt", ">": "gt", "<=": "le", ">=": "ge"}, {"&": "cat"}, {"+": "add", "-": "sub"}, {"*": "mul", "/": "div"}, {"^": "pow"}]


def col(s):
    n = 0
    for ch in s:
        n = n * 26 + ord(ch) - 64
    return n


class Compiler:
    def __init__(self, model):
        self.si = {s["name"]: i for i, s in enumerate(model["sheets"])}
        self.names = model["names"]

    def __call__(self, formula, sheet, row=0):
        self.row = row
        self.sheet, self.t, i, src = self.si[sheet], [], 0, formula.lstrip("=").strip()
        while i < len(src):
            m = TOK.match(src, i)
            if not m:
                raise ValueError(f"cannot read {src[i:i + 40]!r}")
            self.t.append((m.lastgroup, m.group(m.lastgroup))); i = m.end()
        self.p = 0
        out = self.level(0)
        if self.p != len(self.t):
            raise ValueError(f"left over {self.t[self.p:]}")
        return out

    def peek(self):
        return self.t[self.p] if self.p < len(self.t) else (None, None)

    def take(self, v=None):
        t = self.peek()
        if v is not None and t[1] != v:
            raise ValueError(f"wanted {v}, got {t}")
        self.p += 1
        return t

    def level(self, n):
        if n == len(OPS):
            return self.unary()
        a = self.level(n + 1)
        while self.peek()[0] == "op" and self.peek()[1] in OPS[n]:
            f = OPS[n][self.take()[1]]
            a = f"F.{f}({a},{self.level(n + 1)})"
        return a

    def unary(self):
        if self.peek() == ("op", "-"):
            self.take()
            return f"F.neg({self.unary()})"
        if self.peek() == ("op", "+"):
            self.take()
            return self.unary()
        a = self.atom()
        while self.peek() == ("op", "%"):
            self.take(); a = f"F.pct({a})"
        return a

    def rng(self, si, r1, c1, r2, c2, many=False):
        return f"g({si},{r1},{c1})" if (r1, c1) == (r2, c2) and not many else f"R({si},{r1},{c1},{r2},{c2})"

    def atom(self):
        k, v = self.take()
        if k == "num":
            return repr(float(v)) if "." in v or "e" in v.lower() else v
        if k == "str":
            return json.dumps(v[1:-1].replace('""', '"'), ensure_ascii=False)
        if k == "op" and v == "(":
            a = self.level(0); self.take(")")
            return a
        if k == "ref":
            si = self.sheet
            if "!" in v:
                s, v = v.rsplit("!", 1)
                si = self.si[s[1:-1].replace("''", "'") if s[0] == "'" else s]
            q = [re.match(r"([A-Z]+)(\d+)", x.replace("$", "")).groups() for x in v.split(":")]
            return self.rng(si, int(q[0][1]), col(q[0][0]), int(q[-1][1]), col(q[-1][0]), len(q) > 1)
        if k == "name":
            if v.upper() in ("TRUE", "FALSE"):
                return v.lower()
            return self.rng(*self.names[v])
        if k == "fn":
            f, a = v.upper().removeprefix("_XLFN.").replace(".", "_"), []
            while self.peek()[1] != ")" or self.peek()[0] != "op":
                a.append("null" if self.peek() == ("op", ",") else self.level(0))
                if self.peek() == ("op", ","):
                    self.take()
            self.take(")")
            if f == "PI":
                return "Math.PI"
            if f == "ROW" and not a:
                return str(self.row)
            if f in ("ROWS", "COLUMNS") and a[0].startswith("R("):
                q = [int(x) for x in a[0][2:-1].split(",")]
                return str(q[3] - q[1] + 1 if f == "ROWS" else q[4] - q[2] + 1)
            return f"F.{f}({','.join(('()=>' + x) if f in LAZY else x for x in a)})"
        raise ValueError(f"unexpected {v}")


def load(path=None):
    """The page's model: the data on the first line and one function to a line after it."""
    lines = open(path or os.path.join(WALLS, "model.js"), encoding="utf-8", newline="").read().split("\n")
    head = lines[0].index("{")
    end = lines[0].rindex("}") + 1
    model = json.loads(lines[0][head:end])
    first = next(i for i, x in enumerate(lines) if x.startswith("function makeFX"))
    last = next(i for i, x in enumerate(lines) if x.startswith("};}"))
    fx = {}
    for x in lines[first + 1:last]:
        k, body = x.split(":", 1)
        fx[int(k)] = body.rstrip(",").removeprefix("()=>")
    return model, fx, (lines[0][:head], lines[0][end:], lines[1:first + 1], lines[last:])


def main():
    import openpyxl
    model, fx, _ = load()
    wb = openpyxl.load_workbook(os.path.join(WALLS, "template.xlsx"))
    c, bad, n = Compiler(model), [], 0
    for ws in wb:
        for row in ws.iter_rows():
            for x in row:
                f = getattr(x.value, "text", x.value)
                if not (isinstance(f, str) and f.startswith("=")):
                    continue
                k, n = (c.si[ws.title] * 10000 + x.row) * 1000 + x.column, n + 1
                try:
                    js = c(f, ws.title, x.row)
                except Exception as e:
                    js = f"error: {e}"
                if js.startswith("error: cannot read ':INDEX(") and k in fx:
                    continue                                     # INDEX():INDEX() ranges on Chart Data, written by hand in model.js
                if js != fx.get(k):
                    bad.append((ws.title, x.coordinate, f[:140], js[:200], str(fx.get(k))[:200]))
    print(f"{n} formulas, {len(fx)} functions, {len(bad)} differ")
    for b in bad[:25]:
        print(*b, sep="\n   ")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
