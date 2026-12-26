/* Workbook engine: Excel-compatible values, functions, recalculation and number formats.
   Works in the browser (window.WallEngine) and in Node (module.exports). */
(function (root) {
  'use strict';

  class XErr { constructor(code) { this.code = code; } toString() { return this.code; } }
  const ERR = {};
  for (const c of ['#N/A', '#VALUE!', '#REF!', '#DIV/0!', '#NUM!', '#NAME?', '#NULL!']) ERR[c] = new XErr(c);
  const isErr = v => v instanceof XErr;

  class Rng {
    constructor(si, r1, c1, r2, c2) { this.si = si; this.r1 = r1; this.c1 = c1; this.r2 = r2; this.c2 = c2; }
    get rows() { return this.r2 - this.r1 + 1; }
    get cols() { return this.c2 - this.c1 + 1; }
  }
  const KEY = (si, r, c) => (si * 10000 + r) * 1000 + c;
  const DAY0 = Date.UTC(1899, 11, 30);
  const toDate = s => new Date(DAY0 + Math.round(s * 86400000));
  const toSerial = d => (d - DAY0) / 86400000;
  const MON = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

  /* ---------------------------------------------------------------- rounding like Excel (15 digits, half away from zero) */
  function p15(x) { return parseFloat(x.toPrecision(15)); }
  function roundTo(x, n) {
    const m = Math.pow(10, n);
    const y = p15(Math.abs(x) * m);
    return Math.sign(x) * Math.floor(y + 0.5) / m;
  }
  function roundUp(x, n) { const m = Math.pow(10, n); return Math.sign(x) * Math.ceil(p15(Math.abs(x) * m)) / m; }

  /* ---------------------------------------------------------------- number formats */
  const fmtCache = new Map();
  function splitSections(f) {
    const out = []; let cur = '', q = false;
    for (let i = 0; i < f.length; i++) {
      const ch = f[i];
      if (ch === '"') q = !q;
      if (ch === '\\' && !q) { cur += ch + (f[i + 1] || ''); i++; continue; }
      if (ch === ';' && !q) { out.push(cur); cur = ''; continue; }
      cur += ch;
    }
    out.push(cur);
    return out;
  }
  function compileSection(sec) {
    const toks = [];               // {t:'lit',v} | {t:'num'} | {t:'date',v} | {t:'text'}
    let i = 0, numStart = -1, isDate = false;
    const num = { dec: 0, intZeros: 0, group: false, scale: 0, pct: 0 };
    const bare = sec.replace(/"[^"]*"/g, '').replace(/\[[^\]]*\]/g, '');
    const dateMode = /[ymd]/i.test(bare) && !/[0#?]/.test(bare);
    while (i < sec.length) {
      const ch = sec[i];
      if (dateMode && (ch === ',' || ch === '.')) { toks.push({ t: 'lit', v: ch }); i++; continue; }
      if (ch === '"') { const j = sec.indexOf('"', i + 1); toks.push({ t: 'lit', v: sec.slice(i + 1, j < 0 ? sec.length : j) }); i = j < 0 ? sec.length : j + 1; continue; }
      if (ch === '\\') { toks.push({ t: 'lit', v: sec[i + 1] || '' }); i += 2; continue; }
      if (ch === '[') { const j = sec.indexOf(']', i); i = j < 0 ? sec.length : j + 1; continue; }
      if (ch === '_') { toks.push({ t: 'lit', v: ' ' }); i += 2; continue; }
      if (ch === '*') { i += 2; continue; }
      if (ch === '@') { toks.push({ t: 'text' }); i++; continue; }
      if (ch === '%') { num.pct++; toks.push({ t: 'lit', v: '%' }); i++; continue; }
      if ('0#?.,'.includes(ch)) {
        // numeric block: digits, dot and commas
        let j = i, seenDot = false, block = '';
        while (j < sec.length && '0#?.,'.includes(sec[j])) { block += sec[j]; j++; }
        // trailing commas scale by 1000 each
        let k = block.length;
        while (k > 0 && block[k - 1] === ',') { num.scale++; k--; }
        const core = block.slice(0, k);
        num.group = core.includes(',');
        const [ip, dp = ''] = core.replace(/,/g, '').split('.');
        seenDot = core.includes('.');
        num.dec = seenDot ? dp.length : 0;
        num.intZeros = (ip.match(/0/g) || []).length;
        if (numStart < 0) { numStart = toks.length; toks.push({ t: 'num' }); }
        i = j; continue;
      }
      const low = ch.toLowerCase();
      if ('ymdhs'.includes(low)) {
        let j = i; while (j < sec.length && sec[j].toLowerCase() === low) j++;
        toks.push({ t: 'date', v: sec.slice(i, j).toLowerCase() }); isDate = true; i = j; continue;
      }
      toks.push({ t: 'lit', v: ch }); i++;
    }
    return { toks, num, isDate, hasNum: numStart >= 0 };
  }
  function getFmt(f) {
    let c = fmtCache.get(f);
    if (!c) {
      const secs = splitSections(f);
      c = { secs: secs.map(compileSection), raw: secs };
      fmtCache.set(f, c);
    }
    return c;
  }
  function groupInt(s) { return s.replace(/\B(?=(\d{3})+(?!\d))/g, ','); }
  function fmtNumber(x, n) {
    let v = x * Math.pow(100, n.pct) / Math.pow(1000, n.scale);
    v = roundTo(v, n.dec);
    let s = Math.abs(v).toFixed(n.dec);
    let [ip, dp] = s.split('.');
    if (n.intZeros === 0 && ip === '0') ip = '';
    while (ip.length < n.intZeros) ip = '0' + ip;
    if (n.group) ip = groupInt(ip);
    return dp !== undefined ? ip + '.' + dp : ip;
  }
  function fmtDate(serial, tok) {
    const d = toDate(serial);
    const Y = d.getUTCFullYear(), M = d.getUTCMonth(), D = d.getUTCDate();
    switch (tok) {
      case 'yyyy': case 'yyy': return String(Y);
      case 'yy': case 'y': return String(Y).slice(-2);
      case 'mmmm': return MONTHS[M];
      case 'mmm': return MON[M];
      case 'mm': return String(M + 1).padStart(2, '0');
      case 'm': return String(M + 1);
      case 'dddd': return d.toLocaleDateString('en-US', { weekday: 'long', timeZone: 'UTC' });
      case 'ddd': return d.toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' });
      case 'dd': return String(D).padStart(2, '0');
      case 'd': return String(D);
      default: return '';
    }
  }
  function general(v) {
    if (typeof v !== 'number') return str(v);
    if (Number.isInteger(v) && Math.abs(v) < 1e15) return String(v);
    const a = Math.abs(v);
    if (a !== 0 && (a < 1e-9 || a >= 1e11)) return v.toExponential(5).replace(/\.?0+e/, 'E').replace('E+', 'E+');
    return String(parseFloat(v.toPrecision(10)));
  }
  function format(v, f) {
    if (v === null || v === undefined) return '';
    if (isErr(v)) return v.code;
    if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
    if (!f || f === 'General') return typeof v === 'number' ? general(v) : String(v);
    const c = getFmt(f);
    if (typeof v === 'string') {
      const s = c.secs[3] || (c.secs.length === 1 && c.secs[0].toks.some(t => t.t === 'text') ? c.secs[0] : null);
      if (!s) return c.raw.length >= 3 && c.raw.every(x => x === '') ? '' : v;
      return s.toks.map(t => t.t === 'text' ? v : t.t === 'lit' ? t.v : '').join('');
    }
    let sec, x = v;
    if (c.secs.length === 1) sec = c.secs[0];
    else if (c.secs.length === 2) { sec = v < 0 ? c.secs[1] : c.secs[0]; if (v < 0) x = -v; }
    else { sec = v > 0 ? c.secs[0] : v < 0 ? c.secs[1] : c.secs[2]; if (v < 0) x = -v; }
    if (!sec) return '';
    if (sec.isDate) return sec.toks.map(t => t.t === 'date' ? fmtDate(v, t.v) : t.t === 'lit' ? t.v : '').join('');
    if (!sec.hasNum) return sec.toks.map(t => t.t === 'lit' ? t.v : '').join('');
    const neg = c.secs.length === 1 && x < 0 && roundTo(Math.abs(x) * Math.pow(100, sec.num.pct) / Math.pow(1000, sec.num.scale), sec.num.dec) !== 0;
    const body = sec.toks.map(t => t.t === 'num' ? fmtNumber(Math.abs(x), sec.num) : t.t === 'lit' ? t.v : '').join('');
    return neg ? '-' + body : body;
  }

  /* ---------------------------------------------------------------- coercion */
  const stats = { emptyStrArith: 0, boolSumproduct: 0 };
  function str(v) {
    if (v === null || v === undefined) return '';
    if (typeof v === 'string') return v;
    if (typeof v === 'boolean') return v ? 'TRUE' : 'FALSE';
    if (typeof v === 'number') {
      if (Number.isInteger(v)) return String(v);
      return String(parseFloat(v.toPrecision(15)));
    }
    return String(v);
  }
  function toNum(v) {
    if (typeof v === 'number') return v;
    if (v === null || v === undefined) return 0;
    if (typeof v === 'boolean') return v ? 1 : 0;
    if (isErr(v)) return v;
    if (typeof v === 'string') {
      const t = v.trim();
      if (t === '') { stats.emptyStrArith++; return 0; }
      const n = Number(t.replace(/,/g, ''));
      if (!isNaN(n)) return n;
      if (/^-?[\d.]+%$/.test(t)) return parseFloat(t) / 100;
      return ERR['#VALUE!'];
    }
    return ERR['#VALUE!'];
  }
  function truth(v) {
    if (typeof v === 'boolean') return v;
    if (typeof v === 'number') return v !== 0;
    if (v === null || v === undefined) return false;
    if (isErr(v)) return v;
    if (typeof v === 'string') {
      const u = v.toUpperCase();
      if (u === 'TRUE') return true;
      if (u === 'FALSE') return false;
      return ERR['#VALUE!'];
    }
    return ERR['#VALUE!'];
  }
  function approxEq(a, b) {
    if (a === b) return true;
    const d = Math.abs(a - b);
    return d <= Math.max(Math.abs(a), Math.abs(b)) * 3.6e-15;
  }
  function cmp(x, y) {
    if (x === null || x === undefined) x = typeof y === 'string' ? '' : typeof y === 'boolean' ? false : 0;
    if (y === null || y === undefined) y = typeof x === 'string' ? '' : typeof x === 'boolean' ? false : 0;
    const tx = typeof x, ty = typeof y;
    if (tx !== ty) {
      const rank = t => (t === 'number' ? 0 : t === 'string' ? 1 : 2);
      return rank(tx) < rank(ty) ? -1 : 1;
    }
    if (tx === 'string') { const a = x.toLowerCase(), b = y.toLowerCase(); return a < b ? -1 : a > b ? 1 : 0; }
    if (tx === 'boolean') return x === y ? 0 : x ? 1 : -1;
    if (approxEq(x, y)) return 0;
    return x < y ? -1 : 1;
  }
  function wildRe(s) {
    let out = '';
    for (let i = 0; i < s.length; i++) {
      const ch = s[i];
      if (ch === '~' && i + 1 < s.length) { out += s[i + 1].replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); i++; }
      else if (ch === '*') out += '.*';
      else if (ch === '?') out += '.';
      else out += ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    }
    return new RegExp('^' + out + '$', 'i');
  }

  /* ---------------------------------------------------------------- engine */
  function Engine(model, makeFX) {
    const base = new Map();
    for (const k in model.consts) base.set(+k, model.consts[k]);
    const vals = new Map(base);
    const overrides = new Map();
    const order = model.order;
    let FX = null;

    const g = (si, r, c) => { const v = vals.get(KEY(si, r, c)); return v === undefined ? null : v; };
    const R = (si, r1, c1, r2, c2) => new Rng(si, r1, c1, r2, c2);
    function arr(x) {
      if (x instanceof Rng) {
        const out = new Array(x.rows);
        for (let i = 0; i < x.rows; i++) {
          const row = new Array(x.cols);
          for (let j = 0; j < x.cols; j++) row[j] = g(x.si, x.r1 + i, x.c1 + j);
          out[i] = row;
        }
        return out;
      }
      if (Array.isArray(x)) return x;
      return [[x]];
    }
    function flat(x) { const a = arr(x); const out = []; for (const row of a) for (const v of row) out.push(v); return out; }
    function pick(m, i, j) {
      const row = m.length === 1 ? m[0] : m[i];
      if (!row) return ERR['#N/A'];
      const v = row.length === 1 ? row[0] : row[j];
      return v === undefined ? ERR['#N/A'] : v;
    }
    function lift2(a, b, f) {
      if (a instanceof Rng) a = arr(a);
      if (b instanceof Rng) b = arr(b);
      const A = Array.isArray(a), B = Array.isArray(b);
      if (!A && !B) return f(a, b);
      const aa = A ? a : [[a]], bb = B ? b : [[b]];
      const rows = Math.max(aa.length, bb.length), cols = Math.max(aa[0].length, bb[0].length);
      const out = [];
      for (let i = 0; i < rows; i++) { const row = []; for (let j = 0; j < cols; j++) row.push(f(pick(aa, i, j), pick(bb, i, j))); out.push(row); }
      return out;
    }
    function lift1(a, f) {
      if (a instanceof Rng) a = arr(a);
      if (Array.isArray(a)) return a.map(row => row.map(f));
      return f(a);
    }
    const arith = op => (x, y) => {
      if (isErr(x)) return x; if (isErr(y)) return y;
      const a = toNum(x); if (isErr(a)) return a;
      const b = toNum(y); if (isErr(b)) return b;
      return op(a, b);
    };
    const comp = test => (x, y) => { if (isErr(x)) return x; if (isErr(y)) return y; return test(cmp(x, y)); };
    function scalarArg(v) {
      if (v instanceof Rng) return v.rows === 1 && v.cols === 1 ? g(v.si, v.r1, v.c1) : ERR['#VALUE!'];
      if (Array.isArray(v)) return v[0][0];
      return v;
    }
    function num1(v) { v = scalarArg(v); return toNum(v); }
    function eachVal(args, onRangeVal, onScalar) {
      for (const a of args) {
        if (a instanceof Rng || Array.isArray(a)) { for (const v of flat(a)) { const r = onRangeVal(v); if (r) return r; } }
        else { const r = onScalar(a); if (r) return r; }
      }
      return null;
    }
    function makeCrit(c) {
      c = scalarArg(c);
      if (isErr(c)) return () => false;
      if (c === null || c === undefined) c = 0;
      if (typeof c === 'number') return v => (typeof v === 'number' && approxEq(v, c)) || (typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) && approxEq(Number(v), c));
      if (typeof c === 'boolean') return v => v === c;
      let s = String(c), op = '=';
      const m = s.match(/^(<=|>=|<>|=|<|>)([\s\S]*)$/);
      if (m) { op = m[1]; s = m[2]; }
      const isNum = s.trim() !== '' && !isNaN(Number(s));
      if (isNum) {
        const n = Number(s);
        const numOf = v => (typeof v === 'number' ? v : typeof v === 'string' && v.trim() !== '' && !isNaN(Number(v)) ? Number(v) : null);
        switch (op) {
          case '=': return v => { const x = numOf(v); return x !== null && approxEq(x, n); };
          case '<>': return v => { const x = numOf(v); return !(x !== null && approxEq(x, n)); };
          case '<': return v => typeof v === 'number' && v < n && !approxEq(v, n);
          case '>': return v => typeof v === 'number' && v > n && !approxEq(v, n);
          case '<=': return v => typeof v === 'number' && (v < n || approxEq(v, n));
          case '>=': return v => typeof v === 'number' && (v > n || approxEq(v, n));
        }
      }
      if (op === '=' || op === '<>') {
        let eq;
        if (s === '') eq = v => v === null || v === '';
        else if (/[*?~]/.test(s)) { const re = wildRe(s); eq = v => typeof v === 'string' && re.test(v); }
        else { const low = s.toLowerCase(); const b = low === 'true' ? true : low === 'false' ? false : null; eq = v => (typeof v === 'string' && v.toLowerCase() === low) || (b !== null && v === b); }
        return op === '=' ? eq : v => !eq(v);
      }
      const low = s.toLowerCase();
      const t = { '<': x => x < 0, '>': x => x > 0, '<=': x => x <= 0, '>=': x => x >= 0 }[op];
      return v => typeof v === 'string' && t(v.toLowerCase() < low ? -1 : v.toLowerCase() > low ? 1 : 0);
    }
    function critMask(pairs) {   // [[range, crit], ...] -> {n, ok(i)}
      const cols = pairs.map(([r, c]) => ({ v: flat(r), f: makeCrit(c) }));
      const n = cols.length ? cols[0].v.length : 0;
      return { n, ok: i => cols.every(cl => cl.f(cl.v[i])) };
    }
    function serialArg(v) { v = num1(v); return isErr(v) ? v : Math.floor(v); }

    const F = {
      err: c => ERR[c] || new XErr(c),
      add: (a, b) => lift2(a, b, arith((x, y) => x + y)),
      sub: (a, b) => lift2(a, b, arith((x, y) => x - y)),
      mul: (a, b) => lift2(a, b, arith((x, y) => x * y)),
      div: (a, b) => lift2(a, b, arith((x, y) => (y === 0 ? ERR['#DIV/0!'] : x / y))),
      pow: (a, b) => lift2(a, b, arith((x, y) => { const r = Math.pow(x, y); return isFinite(r) ? r : ERR['#NUM!']; })),
      neg: a => lift1(a, x => { const n = toNum(x); return isErr(n) ? n : -n; }),
      cat: (a, b) => lift2(a, b, (x, y) => (isErr(x) ? x : isErr(y) ? y : str(x) + str(y))),
      eq: (a, b) => lift2(a, b, comp(c => c === 0)),
      ne: (a, b) => lift2(a, b, comp(c => c !== 0)),
      lt: (a, b) => lift2(a, b, comp(c => c < 0)),
      gt: (a, b) => lift2(a, b, comp(c => c > 0)),
      le: (a, b) => lift2(a, b, comp(c => c <= 0)),
      ge: (a, b) => lift2(a, b, comp(c => c >= 0)),

      IF(c, a, b) {
        let v = c();
        if (v instanceof Rng) v = arr(v);
        if (Array.isArray(v)) {
          const A = a ? a() : true, B = b ? b() : false;
          return lift2(lift2(v, A, (x, y) => [x, y]), B, (xy, z) => { const t = isErr(xy[0]) ? xy[0] : truth(xy[0]); return isErr(t) ? t : t ? xy[1] : z; });
        }
        if (isErr(v)) return v;
        const t = truth(v);
        if (isErr(t)) return t;
        if (t) return a ? (a() ?? 0) : true;
        return b ? (b() ?? 0) : false;
      },
      IFERROR(a, b) {
        let v = a();
        if (v instanceof Rng) v = arr(v);
        if (Array.isArray(v)) return v.map(row => row.map(x => (isErr(x) ? b() : x)));
        return isErr(v) ? b() : v;
      },
      AND(...args) {
        let any = false, res = true;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number' || typeof v === 'boolean') { any = true; if (!truth(v)) res = false; } return null; },
          v => { if (isErr(v)) return v; if (v === null) return null; const t = truth(v); if (isErr(t)) return t; any = true; if (!t) res = false; return null; });
        if (e) return e;
        return any ? res : ERR['#VALUE!'];
      },
      OR(...args) {
        let any = false, res = false;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number' || typeof v === 'boolean') { any = true; if (truth(v)) res = true; } return null; },
          v => { if (isErr(v)) return v; if (v === null) return null; const t = truth(v); if (isErr(t)) return t; any = true; if (t) res = true; return null; });
        if (e) return e;
        return any ? res : ERR['#VALUE!'];
      },
      SUM(...args) {
        let s = 0;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number') s += v; return null; },
          v => { const n = toNum(v); if (isErr(n)) return n; s += n; return null; });
        return e || s;
      },
      PRODUCT(...args) {
        let p = 1, any = false;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number') { p *= v; any = true; } return null; },
          v => { const n = toNum(v); if (isErr(n)) return n; p *= n; any = true; return null; });
        return e || (any ? p : 0);
      },
      MAX(...args) {
        let m = -Infinity;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number' && v > m) m = v; return null; },
          v => { if (v === null) return null; const n = toNum(v); if (isErr(n)) return n; if (n > m) m = n; return null; });
        return e || (m === -Infinity ? 0 : m);
      },
      MIN(...args) {
        let m = Infinity;
        const e = eachVal(args,
          v => { if (isErr(v)) return v; if (typeof v === 'number' && v < m) m = v; return null; },
          v => { if (v === null) return null; const n = toNum(v); if (isErr(n)) return n; if (n < m) m = n; return null; });
        return e || (m === Infinity ? 0 : m);
      },
      COUNTA(...args) {
        let n = 0;
        for (const a of args) { if (a instanceof Rng || Array.isArray(a)) { for (const v of flat(a)) if (v !== null) n++; } else if (a !== null) n++; }
        return n;
      },
      SUMPRODUCT(...args) {
        const arrs = args.map(arr);
        const rows = arrs[0].length, cols = arrs[0][0].length;
        for (const a of arrs) if (a.length !== rows || a[0].length !== cols) return ERR['#VALUE!'];
        let s = 0;
        for (let i = 0; i < rows; i++) for (let j = 0; j < cols; j++) {
          let p = 1;
          for (const a of arrs) {
            const v = a[i][j];
            if (isErr(v)) return v;
            if (typeof v === 'number') p *= v;
            else { if (typeof v === 'boolean') stats.boolSumproduct++; p = 0; }
          }
          s += p;
        }
        return s;
      },
      SUMIF(range, crit, sumRange) {
        const vs = flat(range), f = makeCrit(crit);
        const ss = sumRange ? arr(sumRange instanceof Rng ? new Rng(sumRange.si, sumRange.r1, sumRange.c1, sumRange.r1 + (range.rows || 1) - 1, sumRange.c1 + (range.cols || 1) - 1) : sumRange).flat() : vs;
        let s = 0;
        for (let i = 0; i < vs.length; i++) if (f(vs[i])) { const v = ss[i]; if (isErr(v)) return v; if (typeof v === 'number') s += v; }
        return s;
      },
      SUMIFS(sumRange, ...pairs) {
        const ss = flat(sumRange), P = [];
        for (let i = 0; i < pairs.length; i += 2) P.push([pairs[i], pairs[i + 1]]);
        const m = critMask(P);
        let s = 0;
        for (let i = 0; i < ss.length; i++) if (m.ok(i)) { const v = ss[i]; if (isErr(v)) return v; if (typeof v === 'number') s += v; }
        return s;
      },
      COUNTIF(range, crit) { const vs = flat(range), f = makeCrit(crit); let n = 0; for (const v of vs) if (f(v)) n++; return n; },
      COUNTIFS(...pairs) {
        const P = []; for (let i = 0; i < pairs.length; i += 2) P.push([pairs[i], pairs[i + 1]]);
        const m = critMask(P); let n = 0; for (let i = 0; i < m.n; i++) if (m.ok(i)) n++; return n;
      },
      MINIFS(minRange, ...pairs) {
        const ss = flat(minRange), P = [];
        for (let i = 0; i < pairs.length; i += 2) P.push([pairs[i], pairs[i + 1]]);
        const m = critMask(P);
        let best = Infinity;
        for (let i = 0; i < ss.length; i++) if (m.ok(i)) { const v = ss[i]; if (isErr(v)) return v; if (typeof v === 'number' && v < best) best = v; }
        return best === Infinity ? 0 : best;
      },
      AVERAGEIF(range, crit, avgRange) {
        const vs = flat(range), f = makeCrit(crit), ss = avgRange ? flat(avgRange) : vs;
        let s = 0, n = 0;
        for (let i = 0; i < vs.length; i++) if (f(vs[i])) { const v = ss[i]; if (typeof v === 'number') { s += v; n++; } }
        return n ? s / n : ERR['#DIV/0!'];
      },
      INDEX(a, r, c) {
        const cGiven = c !== undefined;
        r = r === undefined || r === null ? 0 : num1(r); if (isErr(r)) return r;
        c = c === undefined || c === null ? 0 : num1(c); if (isErr(c)) return c;
        r = Math.trunc(r); c = Math.trunc(c);
        if (a instanceof Rng) {
          if (!cGiven) { if (a.rows === 1 && a.cols > 1) { c = r; r = 1; } else if (a.cols === 1) c = 1; }
          if (r < 0 || c < 0 || r > a.rows || c > a.cols) return ERR['#REF!'];
          if (r === 0 && c === 0) return a;
          if (r === 0) return new Rng(a.si, a.r1, a.c1 + c - 1, a.r2, a.c1 + c - 1);
          if (c === 0) return new Rng(a.si, a.r1 + r - 1, a.c1, a.r1 + r - 1, a.c2);
          return g(a.si, a.r1 + r - 1, a.c1 + c - 1);
        }
        const m = arr(a);
        if (!cGiven) { if (m.length === 1 && m[0].length > 1) { c = r; r = 1; } else if (m[0].length === 1) c = 1; }
        if (r === 0 && c === 0) return m;
        if (r === 0) return m.map(row => [row[c - 1]]);
        if (c === 0) return [m[r - 1]];
        if (r > m.length || c > m[0].length || r < 1 || c < 1) return ERR['#REF!'];
        return m[r - 1][c - 1];
      },
      refIdx(a, r, c) {
        r = Math.trunc(num1(r)); c = c === undefined ? 1 : Math.trunc(num1(c));
        if (a.rows === 1 && c === 1 && r > 1 && a.cols > 1) { c = r; r = 1; }
        return { si: a.si, r: a.r1 + r - 1, c: a.c1 + c - 1 };
      },
      mkRange(p, q) { return new Rng(p.si, Math.min(p.r, q.r), Math.min(p.c, q.c), Math.max(p.r, q.r), Math.max(p.c, q.c)); },
      MATCH(x, a, type) {
        x = scalarArg(x);
        if (isErr(x)) return x;
        type = type === undefined || type === null ? 1 : num1(type);
        const vs = flat(a);
        if (x === null) return ERR['#N/A'];
        if (type === 0) {
          if (typeof x === 'string' && /[*?~]/.test(x)) { const re = wildRe(x); for (let i = 0; i < vs.length; i++) if (typeof vs[i] === 'string' && re.test(vs[i])) return i + 1; return ERR['#N/A']; }
          for (let i = 0; i < vs.length; i++) { const v = vs[i]; if (v !== null && typeof v === typeof x && cmp(v, x) === 0) return i + 1; }
          return ERR['#N/A'];
        }
        let best = -1;
        for (let i = 0; i < vs.length; i++) {
          const v = vs[i];
          if (v === null || typeof v !== typeof x) continue;
          const c2 = cmp(v, x);
          if (type > 0) { if (c2 <= 0) best = i; else break; }
          else { if (c2 >= 0) best = i; else break; }
        }
        return best < 0 ? ERR['#N/A'] : best + 1;
      },
      LARGE(a, k) {
        k = num1(k); if (isErr(k)) return k;
        const vs = flat(a).filter(v => typeof v === 'number').sort((p, q) => q - p);
        k = Math.ceil(k);
        return k >= 1 && k <= vs.length ? vs[k - 1] : ERR['#NUM!'];
      },
      ROWS(a) { if (a instanceof Rng) return a.rows; return arr(a).length; },
      ROUND(x, n) { x = num1(x); if (isErr(x)) return x; n = num1(n ?? 0); if (isErr(n)) return n; return roundTo(x, Math.trunc(n)); },
      ROUNDUP(x, n) { x = num1(x); if (isErr(x)) return x; n = num1(n ?? 0); if (isErr(n)) return n; return roundUp(x, Math.trunc(n)); },
      INT(x) { return lift1(x, v => { const n = toNum(v); return isErr(n) ? n : Math.floor(n); }); },
      ABS(x) { return lift1(x, v => { const n = toNum(v); return isErr(n) ? n : Math.abs(n); }); },
      SQRT(x) { x = num1(x); if (isErr(x)) return x; return x < 0 ? ERR['#NUM!'] : Math.sqrt(x); },
      // trigonometry (radians, as in Excel) and the exponent, for the Geotechnical Check
      TAN(x) { x = num1(x); if (isErr(x)) return x; return Math.tan(x); },
      ATAN(x) { x = num1(x); if (isErr(x)) return x; return Math.atan(x); },
      SIN(x) { x = num1(x); if (isErr(x)) return x; return Math.sin(x); },
      COS(x) { x = num1(x); if (isErr(x)) return x; return Math.cos(x); },
      EXP(x) { x = num1(x); if (isErr(x)) return x; const r = Math.exp(x); return isFinite(r) ? r : ERR['#NUM!']; },
      // logarithms, inverse sine and two-argument arctangent for the Geo calculators (v1.8). ATAN2 takes Excel's order (x, y).
      LN(x) { x = num1(x); if (isErr(x)) return x; return x > 0 ? Math.log(x) : ERR['#NUM!']; },
      LOG10(x) { x = num1(x); if (isErr(x)) return x; return x > 0 ? Math.log10(x) : ERR['#NUM!']; },
      ASIN(x) { x = num1(x); if (isErr(x)) return x; return x >= -1 && x <= 1 ? Math.asin(x) : ERR['#NUM!']; },
      ATAN2(x, y) { x = num1(x); if (isErr(x)) return x; y = num1(y); if (isErr(y)) return y; return x === 0 && y === 0 ? ERR['#DIV/0!'] : Math.atan2(y, x); },
      RADIANS(x) { x = num1(x); if (isErr(x)) return x; return x * Math.PI / 180; },
      DEGREES(x) { x = num1(x); if (isErr(x)) return x; return x * 180 / Math.PI; },
      YEAR(s) { s = serialArg(s); return isErr(s) ? s : toDate(s).getUTCFullYear(); },
      MONTH(s) { s = serialArg(s); return isErr(s) ? s : toDate(s).getUTCMonth() + 1; },
      DATE(y, m, d) {
        y = num1(y); m = num1(m); d = num1(d);
        for (const v of [y, m, d]) if (isErr(v)) return v;
        y = Math.trunc(y); if (y < 1900) y += 1900;
        return toSerial(Date.UTC(y, Math.trunc(m) - 1, Math.trunc(d)));
      },
      EDATE(s, m) {
        s = serialArg(s); m = num1(m);
        if (isErr(s)) return s; if (isErr(m)) return m;
        const d = toDate(s);
        const y = d.getUTCFullYear(), mo = d.getUTCMonth() + Math.trunc(m), day = d.getUTCDate();
        const last = new Date(Date.UTC(y, mo + 1, 0)).getUTCDate();
        return toSerial(Date.UTC(y, mo, Math.min(day, last)));
      },
      WORKDAY(s, n) {
        s = serialArg(s); n = num1(n);
        if (isErr(s)) return s; if (isErr(n)) return n;
        n = Math.trunc(n);
        let d = s; const step = n < 0 ? -1 : 1; let left = Math.abs(n);
        while (left > 0) { d += step; const wd = toDate(d).getUTCDay(); if (wd !== 0 && wd !== 6) left--; }
        return d;
      },
      TEXT(v, f) { v = scalarArg(v); f = scalarArg(f); if (isErr(v)) return v; if (typeof v === 'string') { const n = toNum(v); if (!isErr(n)) v = n; } return format(v, str(f)); },
      LEFT(s, n) { s = scalarArg(s); if (isErr(s)) return s; n = n === undefined ? 1 : num1(n); if (isErr(n)) return n; return str(s).slice(0, Math.max(0, Math.trunc(n))); },
      ISNA(v) { v = scalarArg(v); return isErr(v) && v.code === '#N/A'; },
      NORMSINV(p) { p = num1(p); if (isErr(p)) return p; if (p <= 0 || p >= 1) return ERR['#NUM!']; return normsinv(p); },
      NORMSDIST(z) { z = num1(z); if (isErr(z)) return z; return normsdist(z); },
      // Excel IRR: numbers in the range only (text and blanks ignored); Newton from the guess, bisection as a fallback
      IRR(values, guess) {
        const vs = [];
        for (const v of flat(values)) { if (isErr(v)) return v; if (typeof v === 'number') vs.push(v); }
        if (!vs.some(v => v > 0) || !vs.some(v => v < 0)) return ERR['#NUM!'];
        const npv = x => { let s = 0, d = 1; for (const v of vs) { s += v / d; d *= 1 + x; } return s; };
        const dnpv = x => { let s = 0, d = (1 + x) * (1 + x); for (let i = 1; i < vs.length; i++) { s -= i * vs[i] / d; d *= 1 + x; } return s; };
        let r = guess === undefined || guess === null ? 0.1 : num1(guess);
        if (isErr(r)) return r;
        for (let it = 0; it < 100; it++) {
          const f = npv(r), fp = dnpv(r);
          if (!isFinite(f) || !isFinite(fp) || fp === 0) break;
          let nr = r - f / fp;
          if (nr <= -1) nr = (r - 1) / 2;
          if (Math.abs(nr - r) < 1e-13) return nr;
          r = nr;
        }
        let lo = -0.999999, hi = 1, flo = npv(lo), fhi = npv(hi);
        for (let k = 0; k < 60 && flo * fhi > 0; k++) { hi *= 2; fhi = npv(hi); }
        if (flo * fhi > 0) return ERR['#NUM!'];
        for (let k = 0; k < 300; k++) {
          const m = (lo + hi) / 2, fm = npv(m);
          if (fm === 0 || hi - lo < 1e-15) return m;
          if (flo * fm < 0) { hi = m; fhi = fm; } else { lo = m; flo = fm; }
        }
        return (lo + hi) / 2;
      },
    };

    function normsdist(x) {   // Hart / West double-precision cumulative normal
      const z = Math.abs(x);
      let c = 0;
      if (z <= 37) {
        const e = Math.exp(-z * z / 2);
        if (z < 7.07106781186547) {
          let n = 3.52624965998911e-02 * z + 0.700383064443688;
          n = n * z + 6.37396220353165; n = n * z + 33.912866078383; n = n * z + 112.079291497871;
          n = n * z + 221.213596169931; n = n * z + 220.206867912376;
          let d = 8.83883476483184e-02 * z + 1.75566716318264;
          d = d * z + 16.064177579207; d = d * z + 86.7807322029461; d = d * z + 296.564248779674;
          d = d * z + 637.333633378831; d = d * z + 793.826512519948; d = d * z + 440.413735824752;
          c = e * n / d;
        } else {
          let b = z + 0.65; b = z + 4 / b; b = z + 3 / b; b = z + 2 / b; b = z + 1 / b;
          c = e / b / 2.506628274631;
        }
      }
      return x > 0 ? 1 - c : c;
    }

    function normsinv(p) {   // Acklam's algorithm with one Halley refinement step
      const a = [-3.969683028665376e+01, 2.209460984245205e+02, -2.759285104469687e+02, 1.383577518672690e+02, -3.066479806614716e+01, 2.506628277459239e+00];
      const b = [-5.447609879822406e+01, 1.615858368580409e+02, -1.556989798598866e+02, 6.680131188771972e+01, -1.328068155288572e+01];
      const c = [-7.784894002430293e-03, -3.223964580411365e-01, -2.400758277161838e+00, -2.549732539343734e+00, 4.374664141464968e+00, 2.938163982698783e+00];
      const d = [7.784695709041462e-03, 3.224671290700398e-01, 2.445134137142996e+00, 3.754408661907416e+00];
      const pl = 0.02425; let q, x;
      if (p < pl) { q = Math.sqrt(-2 * Math.log(p)); x = (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
      else if (p <= 1 - pl) { q = p - 0.5; const r = q * q; x = (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1); }
      else { q = Math.sqrt(-2 * Math.log(1 - p)); x = -(((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1); }
      // one Halley step against Marsaglia's normal CDF takes Acklam's 1e-9 to double precision
      let s = x, t = 0, bb = x; const qq = x * x; let i = 1;
      while (s !== t) { t = s; i += 2; bb *= qq / i; s = t + bb; }
      const e = 0.5 + s * Math.exp(-0.5 * qq - 0.91893853320467274178) - p;
      const u = e * Math.sqrt(2 * Math.PI) * Math.exp(qq / 2);
      return x - u / (1 + x * u / 2);
    }

    function recalc() {
      if (!FX) FX = makeFX(g, R, F);
      const errors = [];
      for (const k of order) {
        let v;
        try { v = FX[k](); } catch (e) { v = ERR['#VALUE!']; errors.push([k, String(e)]); }
        if (v instanceof Rng) v = v.rows === 1 && v.cols === 1 ? g(v.si, v.r1, v.c1) : ERR['#VALUE!'];
        else if (Array.isArray(v)) v = v[0][0];
        if (v === undefined || v === null) v = 0;
        vals.set(k, v);
      }
      return errors;
    }
    function setInput(k, v) {
      const nv = v === undefined || v === '' ? null : v;
      const b = base.has(k) ? base.get(k) : null;
      if (nv === b) overrides.delete(k); else overrides.set(k, nv);
      if (nv === null) vals.delete(k); else vals.set(k, nv);
    }
    // change a default input value (what resetInputs returns to); an overridden input keeps its override
    function setBase(k, v) {
      const nv = v === undefined || v === '' ? null : v;
      if (nv === null) base.delete(k); else base.set(k, nv);
      if (overrides.has(k)) { if (overrides.get(k) === nv) overrides.delete(k); return; }
      if (nv === null) vals.delete(k); else vals.set(k, nv);
    }
    function resetInputs() { for (const k of overrides.keys()) { const b = base.get(k); if (b === undefined) vals.delete(k); else vals.set(k, b); } overrides.clear(); }
    const names = model.names;
    function name(n) { const t = names[n]; if (!t) return undefined; return t[1] === t[3] && t[2] === t[4] ? g(t[0], t[1], t[2]) : arr(new Rng(t[0], t[1], t[2], t[3], t[4])); }
    function nameKey(n) { const t = names[n]; return t ? KEY(t[0], t[1], t[2]) : undefined; }

    return { g, R, F, arr, recalc, setInput, setBase, resetInputs, overrides, base, vals, name, nameKey, KEY, stats, format, isErr, Rng };
  }

  const api = { Engine, format, KEY, XErr, isErr, toDate, toSerial, roundTo, general };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.WallEngine = api;
})(typeof window !== 'undefined' ? window : globalThis);
