/* Workbook engine: Excel-compatible values, functions, recalculation and number formats.
   Generalised from the retaining-wall estimator's engine for the data center template: lookups, text, statistics,
   finance and date functions, array (CSE) evaluation, and on-demand evaluation of a static cycle (model.lazy).
   Works in the browser (window.WBEngine) and in Node (module.exports). */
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
  const CP1252 = { 128: '\u20ac', 130: '\u201a', 131: '\u0192', 132: '\u201e', 133: '\u2026', 134: '\u2020', 135: '\u2021', 136: '\u02c6', 137: '\u2030', 138: '\u0160', 139: '\u2039', 140: '\u0152', 142: '\u017d', 145: '\u2018', 146: '\u2019', 147: '\u201c', 148: '\u201d', 149: '\u2022', 150: '\u2013', 151: '\u2014', 152: '\u02dc', 153: '\u2122', 154: '\u0161', 155: '\u203a', 156: '\u0153', 158: '\u017e', 159: '\u0178' };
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
  function approx48(a, b) { if (a === b) return true; const d = Math.abs(a - b); return d < Math.abs(a) * (1 / (16777216 * 16777216)); }
  function cmp(x, y) {
    if (x === null || x === undefined) x = typeof y === 'string' ? '' : typeof y === 'boolean' ? false : 0;
    if (y === null || y === undefined) y = typeof x === 'string' ? '' : typeof x === 'boolean' ? false : 0;
    // TRUE/FALSE compare as 1/0 against numbers, as in LibreOffice (the template's cached values follow it)
    if (typeof x === 'boolean' && typeof y === 'number') x = x ? 1 : 0;
    else if (typeof y === 'boolean' && typeof x === 'number') y = y ? 1 : 0;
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

    const lazySet = new Set(model.lazy || []);
    let pending = null;
    const busy = new Set();
    const g = (si, r, c) => {
      const k = KEY(si, r, c);
      if (pending !== null && pending.has(k)) evalLazy(k);
      const v = vals.get(k);
      return v === undefined ? null : v;
    };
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
      // like LibreOffice and Excel, a sum or difference of two nearly equal values (15+ digits) is exactly zero
      add: (a, b) => lift2(a, b, arith((x, y) => (((x < 0 && y > 0) || (x > 0 && y < 0)) && approx48(x, -y) ? 0 : x + y))),
      sub: (a, b) => lift2(a, b, arith((x, y) => (((x < 0 && y < 0) || (x > 0 && y > 0)) && approx48(x, y) ? 0 : x - y))),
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
        if (isMulti(crit)) return lift1(crit, c => F.SUMIF(range, c, sumRange));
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
      COUNTIF(range, crit) {
        if (isMulti(crit)) return lift1(crit, c => F.COUNTIF(range, c));     // one count per criterion (array formulas)
        const vs = flat(range), f = makeCrit(crit); let n = 0; for (const v of vs) if (f(v)) n++; return n;
      },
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
        if ((x instanceof Rng && (x.rows > 1 || x.cols > 1)) || Array.isArray(x)) return lift1(x, v => F.MATCH(v, a, type));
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
      YEAR(s) { if (isMulti(s)) return lift1(s, x => F.YEAR(x)); s = serialArg(s); return isErr(s) ? s : toDate(s).getUTCFullYear(); },
      MONTH(s) { if (isMulti(s)) return lift1(s, x => F.MONTH(x)); s = serialArg(s); return isErr(s) ? s : toDate(s).getUTCMonth() + 1; },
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
      LEFT(s, n) { if (isMulti(s)) return lift1(s, x => F.LEFT(x, n)); s = scalarArg(s); if (isErr(s)) return s; n = n === undefined ? 1 : num1(n); if (isErr(n)) return n; return str(s).slice(0, Math.max(0, Math.trunc(n))); },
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
        // Excel's method: Newton's iteration from the guess, at most 20 tries, to within 0.00001 percent;
        // with several sign changes it returns the root Excel returns (which can be below -100%), or #NUM!
        for (let it = 0; it < 20; it++) {
          const f = npv(r), fp = dnpv(r);
          if (!isFinite(f) || !isFinite(fp) || fp === 0) return ERR['#NUM!'];
          const nr = r - f / fp;
          if (!isFinite(nr)) return ERR['#NUM!'];
          if (Math.abs(nr - r) < 1e-7) return nr;
          r = nr;
        }
        return ERR['#NUM!'];
      },

      /* ---------- added for the data center template ---------- */
      MOD(a, b) {
        return lift2(a, b, (x, y) => {
          x = toNum(x); if (isErr(x)) return x; y = toNum(y); if (isErr(y)) return y;
          if (y === 0) return ERR['#DIV/0!'];
          const r = x - y * Math.floor(x / y);
          return Math.abs(r) < 1e-12 * Math.max(1, Math.abs(y)) ? 0 : p15(r);
        });
      },
      COLUMNS(a) { if (a instanceof Rng) return a.cols; return arr(a)[0].length; },
      NA() { return ERR['#N/A']; },
      NOT(v) { return lift1(v, x => { if (isErr(x)) return x; const t = truth(x === null ? false : x); return isErr(t) ? t : !t; }); },
      ISNUMBER(v) { if (v instanceof Rng && (v.rows > 1 || v.cols > 1)) return lift1(v, x => typeof x === 'number'); v = Array.isArray(v) ? v : scalarArg(v); return lift1(v, x => typeof x === 'number'); },
      ISTEXT(v) { if (v instanceof Rng && (v.rows > 1 || v.cols > 1)) return lift1(v, x => typeof x === 'string'); v = Array.isArray(v) ? v : scalarArg(v); return lift1(v, x => typeof x === 'string'); },
      ISERROR(v) { if (v instanceof Rng && (v.rows > 1 || v.cols > 1)) return lift1(v, x => isErr(x)); v = Array.isArray(v) ? v : scalarArg(v); return lift1(v, x => isErr(x)); },
      ISBLANK(v) { v = scalarArg(v); return v === null; },
      ISLOGICAL(v) { v = scalarArg(v); return typeof v === 'boolean'; },
      IFNA(a, b) { let v = a(); if (v instanceof Rng) v = arr(v); if (Array.isArray(v)) return v.map(row => row.map(x => (isErr(x) && x.code === '#N/A' ? b() : x))); return isErr(v) && v.code === '#N/A' ? b() : v; },
      N(v) { v = scalarArg(v); if (typeof v === 'number') return v; if (typeof v === 'boolean') return v ? 1 : 0; if (isErr(v)) return v; return 0; },
      VALUE(v) {
        return lift1(Array.isArray(v) || (v instanceof Rng && (v.rows > 1 || v.cols > 1)) ? v : scalarArg(v), x => {
          if (isErr(x)) return x; if (typeof x === 'number') return x; if (x === null) return 0;
          const t = str(x).trim().replace(/[$,]/g, '');
          if (t === '') return ERR['#VALUE!'];
          if (/^\(.*\)$/.test(t)) { const n = Number(t.slice(1, -1)); return isNaN(n) ? ERR['#VALUE!'] : -n; }
          if (/%$/.test(t)) { const n = Number(t.slice(0, -1)); return isNaN(n) ? ERR['#VALUE!'] : n / 100; }
          const n = Number(t); return isNaN(n) ? ERR['#VALUE!'] : n;
        });
      },
      TRIM(v) { return lift1(textArg(v), x => (isErr(x) ? x : str(x).replace(/ +/g, ' ').trim())); },
      LEN(v) { return lift1(textArg(v), x => (isErr(x) ? x : str(x).length)); },
      LOWER(v) { return lift1(textArg(v), x => (isErr(x) ? x : str(x).toLowerCase())); },
      UPPER(v) { return lift1(textArg(v), x => (isErr(x) ? x : str(x).toUpperCase())); },
      PROPER(v) { return lift1(textArg(v), x => (isErr(x) ? x : str(x).toLowerCase().replace(/(^|[^a-z])([a-z])/g, (m, p, c) => p + c.toUpperCase()))); },
      RIGHT(s, n) { if (isMulti(s)) return lift1(s, x => F.RIGHT(x, n)); s = scalarArg(s); if (isErr(s)) return s; n = n === undefined ? 1 : num1(n); if (isErr(n)) return n; const t = str(s); n = Math.max(0, Math.trunc(n)); return n === 0 ? '' : t.slice(-n); },
      MID(s, a, n) { if (isMulti(s)) return lift1(s, x => F.MID(x, a, n)); s = scalarArg(s); if (isErr(s)) return s; a = num1(a); n = num1(n); if (isErr(a)) return a; if (isErr(n)) return n; if (a < 1 || n < 0) return ERR['#VALUE!']; return str(s).substr(Math.trunc(a) - 1, Math.trunc(n)); },
      REPT(s, n) { s = scalarArg(s); if (isErr(s)) return s; n = num1(n); if (isErr(n)) return n; n = Math.trunc(n); return n < 0 ? ERR['#VALUE!'] : str(s).repeat(n); },
      CHAR(n) { n = num1(n); if (isErr(n)) return n; n = Math.trunc(n); if (n < 1 || n > 255) return ERR['#VALUE!']; return CP1252[n] || String.fromCharCode(n); },
      CONCATENATE(...a) { let out = ''; for (let x of a) { x = scalarArg(x); if (isErr(x)) return x; out += str(x); } return out; },
      TEXTJOIN(d, ign, ...a) {
        d = scalarArg(d); if (isErr(d)) return d; ign = truth(scalarArg(ign)); const parts = [];
        for (const x of a) { const vs = (x instanceof Rng || Array.isArray(x)) ? flat(x) : [x]; for (const v of vs) { if (isErr(v)) return v; const t = str(v); if (ign && t === '') continue; parts.push(t); } }
        return parts.join(str(d));
      },
      SUBSTITUTE(s, o, n, inst) {
        s = scalarArg(s); o = scalarArg(o); n = scalarArg(n);
        for (const x of [s, o, n]) if (isErr(x)) return x;
        s = str(s); o = str(o); n = str(n);
        if (o === '') return s;
        if (inst === undefined || inst === null) return s.split(o).join(n);
        inst = Math.trunc(num1(inst)); let idx = -1;
        for (let i = 0; i < inst; i++) { idx = s.indexOf(o, idx + 1); if (idx < 0) return s; }
        return s.slice(0, idx) + n + s.slice(idx + o.length);
      },
      rowArr(a, b) { const out = []; for (let r = a; r <= b; r++) out.push([r]); return out; },
      colArr(a, b) { const row = []; for (let c = a; c <= b; c++) row.push(c); return [row]; },
      SEARCH(f, w, st) {
        if (isMulti(f) || isMulti(w)) return lift2(f, w, (x, y) => F.SEARCH(x, y, st));
        f = scalarArg(f); w = scalarArg(w); if (isErr(f)) return f; if (isErr(w)) return w;
        st = st === undefined || st === null ? 1 : Math.trunc(num1(st));
        const hay = str(w), nd = str(f);
        if (st < 1 || st > hay.length + 1) return ERR['#VALUE!'];
        if (/[*?~]/.test(nd)) {
          const re = new RegExp(wildRe(nd).source.slice(1, -1), 'i');
          const m = re.exec(hay.slice(st - 1)); return m ? m.index + st : ERR['#VALUE!'];
        }
        const i = hay.toLowerCase().indexOf(nd.toLowerCase(), st - 1); return i < 0 ? ERR['#VALUE!'] : i + 1;
      },
      FIND(f, w, st) {
        if (isMulti(f) || isMulti(w)) return lift2(f, w, (x, y) => F.FIND(x, y, st));
        f = scalarArg(f); w = scalarArg(w); if (isErr(f)) return f; if (isErr(w)) return w;
        st = st === undefined || st === null ? 1 : Math.trunc(num1(st));
        const hay = str(w); if (st < 1 || st > hay.length + 1) return ERR['#VALUE!'];
        const i = hay.indexOf(str(f), st - 1); return i < 0 ? ERR['#VALUE!'] : i + 1;
      },
      CHOOSE(i, ...opts) {
        i = num1(i); if (isErr(i)) return i; i = Math.trunc(i);
        if (i < 1 || i > opts.length) return ERR['#VALUE!'];
        const v = opts[i - 1]; return v === null || v === undefined ? 0 : v;
      },
      VLOOKUP(x, t, col, approx) { return lookupTable(x, t, col, approx, false); },
      HLOOKUP(x, t, row, approx) { return lookupTable(x, t, row, approx, true); },
      LOOKUP(x, lv, rv) {
        x = scalarArg(x); if (isErr(x)) return x;
        const m = arr(lv); let vec = flat(lv), res;
        if (rv !== undefined) res = flat(rv);
        else if (m.length > 1 && m[0].length > 1) { // array form: search first row or column, return from last
          if (m[0].length > m.length) { vec = m[0]; res = m[m.length - 1]; } else { vec = m.map(r => r[0]); res = m.map(r => r[r.length - 1]); }
        } else res = vec;
        let best = -1;
        for (let i = 0; i < vec.length; i++) { const v = vec[i]; if (v === null || typeof v !== typeof x) continue; if (cmp(v, x) <= 0) best = i; }
        return best < 0 ? ERR['#N/A'] : (res[best] === undefined ? ERR['#N/A'] : res[best]);
      },
      COUNT(...args) {
        let n = 0;
        for (const a of args) { if (a instanceof Rng || Array.isArray(a)) { for (const v of flat(a)) if (typeof v === 'number') n++; } else if (typeof a === 'number' || (typeof a === 'string' && a.trim() !== '' && !isNaN(Number(a))) || typeof a === 'boolean') n++; }
        return n;
      },
      AVERAGE(...args) {
        let s = 0, n = 0;
        const e = eachVal(args, v => { if (isErr(v)) return v; if (typeof v === 'number') { s += v; n++; } return null; },
          v => { if (v === null) return null; const x = toNum(v); if (isErr(x)) return x; s += x; n++; return null; });
        if (e) return e; return n ? s / n : ERR['#DIV/0!'];
      },
      MEDIAN(...args) {
        const xs = []; const e = eachVal(args, v => { if (isErr(v)) return v; if (typeof v === 'number') xs.push(v); return null; }, v => { if (v === null) return null; const x = toNum(v); if (isErr(x)) return x; xs.push(x); return null; });
        if (e) return e; if (!xs.length) return ERR['#NUM!']; xs.sort((a, b) => a - b); const m = xs.length >> 1; return xs.length % 2 ? xs[m] : (xs[m - 1] + xs[m]) / 2;
      },
      SUMSQ(...args) {
        let t = 0; const e = eachVal(args, v => { if (isErr(v)) return v; if (typeof v === 'number') t += v * v; return null; }, v => { if (v === null) return null; const x = toNum(v); if (isErr(x)) return x; t += x * x; return null; });
        return e || t;
      },
      // LINEST(known_y, known_x, const, stats): least squares by the normal equations. Returns Excel's array: coefficients
      // m_n ... m_1, b in row 1; with stats, their standard errors (row 2), r2 and se_y (3), F and df (4), ss_reg and ss_resid (5)
      LINEST(ys, xs, cst, stats) {
        const Y = flat(ys), useC = cst === undefined || cst === null ? true : truth(scalarArg(cst)) === true, st = stats === undefined || stats === null ? false : truth(scalarArg(stats)) === true;
        let X;
        if (xs === undefined || xs === null) X = Y.map((_, i) => [i + 1]);
        else {
          const m = arr(xs);
          if (m.length === Y.length) X = m.map(row => row.slice());
          else if (m.length === 1 && m[0].length === Y.length) X = m[0].map(v => [v]);
          else return ERR['#REF!'];
        }
        const n = Y.length, k = X[0].length;
        for (let i = 0; i < n; i++) { if (typeof Y[i] !== 'number') return ERR['#VALUE!']; for (let j = 0; j < k; j++) if (typeof X[i][j] !== 'number') return ERR['#VALUE!']; }
        const p = k + (useC ? 1 : 0), rows = X.map(r => (useC ? r.concat([1]) : r));
        const A = Array.from({ length: p }, () => new Array(p).fill(0)), b = new Array(p).fill(0);
        for (let i = 0; i < n; i++) for (let a1 = 0; a1 < p; a1++) { b[a1] += rows[i][a1] * Y[i]; for (let a2 = 0; a2 < p; a2++) A[a1][a2] += rows[i][a1] * rows[i][a2]; }
        // invert X'X by Gauss-Jordan with partial pivoting
        const inv = A.map((r, i) => r.concat(Array.from({ length: p }, (_, j) => (i === j ? 1 : 0))));
        for (let c = 0; c < p; c++) {
          let piv = c; for (let r = c + 1; r < p; r++) if (Math.abs(inv[r][c]) > Math.abs(inv[piv][c])) piv = r;
          if (Math.abs(inv[piv][c]) < 1e-12) return ERR['#NUM!'];
          [inv[c], inv[piv]] = [inv[piv], inv[c]];
          const d = inv[c][c]; for (let j = 0; j < 2 * p; j++) inv[c][j] /= d;
          for (let r = 0; r < p; r++) if (r !== c) { const f = inv[r][c]; if (f) for (let j = 0; j < 2 * p; j++) inv[r][j] -= f * inv[c][j]; }
        }
        const I = inv.map(r => r.slice(p));
        const beta = I.map(r => r.reduce((t, v, j) => t + v * b[j], 0));
        const coef = beta.slice(0, k).reverse().concat([useC ? beta[k] : 0]);
        if (!st) return [coef];
        const ybar = Y.reduce((t, v) => t + v, 0) / n;
        let ssr = 0, sst = 0;
        for (let i = 0; i < n; i++) { const yh = rows[i].reduce((t, v, j) => t + v * beta[j], 0); ssr += (Y[i] - yh) ** 2; sst += useC ? (Y[i] - ybar) ** 2 : Y[i] ** 2; }
        const df = n - p, sey = df > 0 ? Math.sqrt(ssr / df) : ERR['#NUM!'];
        const se = I.map((r, i) => (df > 0 ? Math.sqrt(Math.max(0, r[i]) * ssr / df) : ERR['#NUM!']));
        const seOut = se.slice(0, k).reverse().concat([useC ? se[k] : ERR['#N/A']]);
        const ssreg = sst - ssr, r2 = sst ? ssreg / sst : 1, F = df > 0 && ssr > 0 ? (ssreg / k) / (ssr / df) : ERR['#NUM!'];
        const pad = v => [v[0], v[1]].concat(new Array(Math.max(0, k + 1 - 2)).fill(ERR['#N/A']));
        return [coef, seOut, pad([r2, sey]), pad([F, df]), pad([ssreg, ssr])];
      },
      // Student's t distribution (Excel's legacy TDIST and TINV): tails 1 or 2, degrees of freedom truncated
      TDIST(x, df, tails) {
        x = num1(x); if (isErr(x)) return x; df = num1(df); if (isErr(df)) return df; tails = num1(tails); if (isErr(tails)) return tails;
        df = Math.trunc(df); tails = Math.trunc(tails);
        if (x < 0 || df < 1 || (tails !== 1 && tails !== 2)) return ERR['#NUM!'];
        return tails * tUpper(x, df);
      },
      TINV(pr, df) {
        pr = num1(pr); if (isErr(pr)) return pr; df = num1(df); if (isErr(df)) return df;
        df = Math.trunc(df); if (pr <= 0 || pr > 1 || df < 1) return ERR['#NUM!'];
        let lo = 0, hi = 1;
        while (2 * tUpper(hi, df) > pr && hi < 1e8) hi *= 2;
        for (let i = 0; i < 200; i++) { const mid = (lo + hi) / 2; if (2 * tUpper(mid, df) > pr) lo = mid; else hi = mid; if (hi - lo < 1e-15 * Math.max(1, hi)) break; }
        return (lo + hi) / 2;
      },
      STDEV(...args) {
        const xs = []; const e = eachVal(args, v => { if (isErr(v)) return v; if (typeof v === 'number') xs.push(v); return null; }, v => { if (v === null) return null; const x = toNum(v); if (isErr(x)) return x; xs.push(x); return null; });
        if (e) return e; if (xs.length < 2) return ERR['#DIV/0!']; const mu = xs.reduce((a, b) => a + b, 0) / xs.length;
        return Math.sqrt(xs.reduce((a, b) => a + (b - mu) * (b - mu), 0) / (xs.length - 1));
      },
      SMALL(a, k) { k = num1(k); if (isErr(k)) return k; const vs = flat(a).filter(v => typeof v === 'number').sort((p, q) => p - q); k = Math.ceil(k); return k >= 1 && k <= vs.length ? vs[k - 1] : ERR['#NUM!']; },
      QUARTILE(a, q) { q = num1(q); if (isErr(q)) return q; q = Math.trunc(q); if (q < 0 || q > 4) return ERR['#NUM!']; return pctInc(flat(a), q / 4); },
      PERCENTILE(a, k) { k = num1(k); if (isErr(k)) return k; if (k < 0 || k > 1) return ERR['#NUM!']; return pctInc(flat(a), k); },
      RANK(x, ref, ord) {
        x = num1(x); if (isErr(x)) return x; ord = ord === undefined || ord === null ? 0 : num1(ord);
        const vs = flat(ref).filter(v => typeof v === 'number');
        if (!vs.some(v => approxEq(v, x))) return ERR['#N/A'];
        return 1 + vs.filter(v => (ord ? v < x : v > x) && !approxEq(v, x)).length;
      },
      MAXIFS(maxRange, ...pairs) {
        const ss = flat(maxRange), P = []; for (let i = 0; i < pairs.length; i += 2) P.push([pairs[i], pairs[i + 1]]);
        const m = critMask(P); let best = -Infinity;
        for (let i = 0; i < ss.length; i++) if (m.ok(i)) { const v = ss[i]; if (isErr(v)) return v; if (typeof v === 'number' && v > best) best = v; }
        return best === -Infinity ? 0 : best;
      },
      AVERAGEIFS(avgRange, ...pairs) {
        const ss = flat(avgRange), P = []; for (let i = 0; i < pairs.length; i += 2) P.push([pairs[i], pairs[i + 1]]);
        const m = critMask(P); let s = 0, n = 0;
        for (let i = 0; i < ss.length; i++) if (m.ok(i)) { const v = ss[i]; if (isErr(v)) return v; if (typeof v === 'number') { s += v; n++; } }
        return n ? s / n : ERR['#DIV/0!'];
      },
      AGGREGATE(fn, opt, ...rest) {
        fn = Math.trunc(num1(fn)); opt = Math.trunc(num1(opt)); const skipErr = [2, 3, 6, 7].includes(opt);
        const xs = [];
        for (const v of flat(rest[0])) { if (isErr(v)) { if (skipErr) continue; return v; } if (typeof v === 'number') xs.push(v); }
        const k = rest[1] !== undefined ? num1(rest[1]) : undefined;
        switch (fn) {
          case 1: return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : ERR['#DIV/0!'];
          case 2: return xs.length;
          case 4: return xs.length ? Math.max(...xs) : 0;
          case 5: return xs.length ? Math.min(...xs) : 0;
          case 9: return xs.reduce((a, b) => a + b, 0);
          case 12: { xs.sort((a, b) => a - b); const m = xs.length >> 1; return xs.length ? (xs.length % 2 ? xs[m] : (xs[m - 1] + xs[m]) / 2) : ERR['#NUM!']; }
          case 14: { xs.sort((a, b) => b - a); const kk = Math.ceil(k); return kk >= 1 && kk <= xs.length ? xs[kk - 1] : ERR['#NUM!']; }
          case 15: { xs.sort((a, b) => a - b); const kk = Math.ceil(k); return kk >= 1 && kk <= xs.length ? xs[kk - 1] : ERR['#NUM!']; }
          default: return ERR['#VALUE!'];
        }
      },
      SLOPE(y, x) { const r = regress(y, x); return isErr(r) ? r : r.b; },
      INTERCEPT(y, x) { const r = regress(y, x); return isErr(r) ? r : r.a; },
      RSQ(y, x) { const r = regress(y, x); return isErr(r) ? r : r.r2; },
      FORECAST(x0, y, x) { x0 = num1(x0); if (isErr(x0)) return x0; const r = regress(y, x); return isErr(r) ? r : r.a + r.b * x0; },
      ROUNDDOWN(x, n) { x = num1(x); if (isErr(x)) return x; n = num1(n ?? 0); if (isErr(n)) return n; const m = Math.pow(10, Math.trunc(n)); return Math.sign(x) * Math.floor(p15(Math.abs(x) * m)) / m; },
      TRUNC(x, n) { x = num1(x); if (isErr(x)) return x; n = n === undefined ? 0 : num1(n); const m = Math.pow(10, Math.trunc(n)); return Math.sign(x) * Math.floor(p15(Math.abs(x) * m)) / m; },
      CEILING(x, sig) { x = num1(x); sig = sig === undefined ? 1 : num1(sig); if (isErr(x)) return x; if (isErr(sig)) return sig; if (sig === 0) return 0; return p15(Math.ceil(p15(x / sig)) * sig); },
      FLOOR(x, sig) { x = num1(x); sig = sig === undefined ? 1 : num1(sig); if (isErr(x)) return x; if (isErr(sig)) return sig; if (sig === 0) return ERR['#DIV/0!']; return p15(Math.floor(p15(x / sig)) * sig); },
      MROUND(x, m) { x = num1(x); m = num1(m); if (isErr(x)) return x; if (isErr(m)) return m; if (m === 0) return 0; return p15(roundTo(x / m, 0) * m); },
      POWER(x, y) { return F.pow(x, y); },
      SIGN(x) { x = num1(x); return isErr(x) ? x : Math.sign(x); },
      LOG(x, b) { x = num1(x); b = b === undefined ? 10 : num1(b); if (isErr(x)) return x; if (x <= 0 || b <= 0 || b === 1) return ERR['#NUM!']; return Math.log(x) / Math.log(b); },
      DAY(s) { if (isMulti(s)) return lift1(s, x => F.DAY(x)); s = serialArg(s); return isErr(s) ? s : toDate(s).getUTCDate(); },
      WEEKDAY(s, t) { s = serialArg(s); if (isErr(s)) return s; t = t === undefined ? 1 : num1(t); const d = toDate(s).getUTCDay(); return t === 2 ? (d + 6) % 7 + 1 : t === 3 ? (d + 6) % 7 : d + 1; },
      DAYS(e, s) { e = serialArg(e); s = serialArg(s); if (isErr(e)) return e; if (isErr(s)) return s; return e - s; },
      NETWORKDAYS(s, e) { s = serialArg(s); e = serialArg(e); if (isErr(s)) return s; if (isErr(e)) return e; const sg = e >= s ? 1 : -1; let n = 0; for (let d = Math.min(s, e); d <= Math.max(s, e); d++) { const w = toDate(d).getUTCDay(); if (w !== 0 && w !== 6) n++; } return sg * n; },
      TODAY() { const n = new Date(); return Math.floor(toSerial(Date.UTC(n.getFullYear(), n.getMonth(), n.getDate()))); },
      EOMONTH(s, m) {
        s = serialArg(s); m = num1(m); if (isErr(s)) return s; if (isErr(m)) return m;
        const d = toDate(s); return toSerial(Date.UTC(d.getUTCFullYear(), d.getUTCMonth() + Math.trunc(m) + 1, 0));
      },
      PMT(rate, nper, pv, fv, type) {
        rate = num1(rate); nper = num1(nper); pv = num1(pv); fv = fv === undefined || fv === null ? 0 : num1(fv); type = type === undefined || type === null ? 0 : num1(type);
        for (const v of [rate, nper, pv, fv, type]) if (isErr(v)) return v;
        if (nper === 0) return ERR['#NUM!'];
        if (rate === 0) return -(pv + fv) / nper;
        const f = Math.pow(1 + rate, nper);
        return -(rate * (pv * f + fv)) / ((1 + rate * (type ? 1 : 0)) * (f - 1));
      },
      RATE(nper, pmt, pv, fv, type, guess) {
        nper = num1(nper); pmt = num1(pmt); pv = num1(pv); fv = fv === undefined || fv === null ? 0 : num1(fv); type = type === undefined || type === null ? 0 : num1(type);
        let r = guess === undefined || guess === null ? 0.1 : num1(guess);
        const f = x => x === 0 ? pv + pmt * nper + fv : pv * Math.pow(1 + x, nper) + pmt * (1 + x * type) * (Math.pow(1 + x, nper) - 1) / x + fv;
        for (let i = 0; i < 200; i++) {
          const y = f(r), h = 1e-7, d = (f(r + h) - f(r - h)) / (2 * h);
          if (!isFinite(y) || !isFinite(d) || d === 0) break;
          const nr = r - y / d; if (Math.abs(nr - r) < 1e-12) return nr; r = nr;
        }
        return Math.abs(f(r)) < 1e-6 ? r : ERR['#NUM!'];
      },
      NPV(rate, ...vals) {
        rate = num1(rate); if (isErr(rate)) return rate; let s = 0, i = 1;
        for (const a of vals) { const vs = (a instanceof Rng || Array.isArray(a)) ? flat(a) : [a]; for (const v of vs) { if (isErr(v)) return v; if (typeof v === 'number') { s += v / Math.pow(1 + rate, i); i++; } } }
        return s;
      },
      XNPV(rate, values, dates) {
        rate = num1(rate); if (isErr(rate)) return rate;
        const v = flat(values), d = flat(dates); if (v.length !== d.length) return ERR['#NUM!'];
        for (const x of v) if (isErr(x)) return x;
        const d0 = d[0]; let s = 0;
        for (let i = 0; i < v.length; i++) { if (typeof v[i] !== 'number') continue; s += v[i] / Math.pow(1 + rate, (Math.floor(d[i]) - Math.floor(d0)) / 365); }
        return s;
      },
      XIRR(values, dates, guess) {
        const v = flat(values), d = flat(dates);
        if (v.length !== d.length) return ERR['#NUM!'];
        for (const x of v) if (isErr(x)) return x;
        for (const x of d) if (isErr(x)) return x;
        const vv = [], dd = [];
        for (let i = 0; i < v.length; i++) if (typeof v[i] === 'number' && typeof d[i] === 'number') { vv.push(v[i]); dd.push(Math.floor(d[i])); }
        if (!vv.some(x => x > 0) || !vv.some(x => x < 0)) return ERR['#NUM!'];
        const d0 = dd[0];
        const f = r => { let s = 0; for (let i = 0; i < vv.length; i++) s += vv[i] / Math.pow(1 + r, (dd[i] - d0) / 365); return s; };
        const fp = r => { let s = 0; for (let i = 0; i < vv.length; i++) { const t = (dd[i] - d0) / 365; s -= t * vv[i] / Math.pow(1 + r, t + 1); } return s; };
        let r = guess === undefined || guess === null ? 0.1 : num1(guess);
        for (let it = 0; it < 100; it++) {
          const y = f(r), dy = fp(r);
          if (!isFinite(y) || !isFinite(dy) || dy === 0) break;
          let nr = r - y / dy; if (nr <= -1) nr = (r - 1) / 2;
          if (Math.abs(nr - r) < 1e-12) return nr;
          r = nr;
        }
        let lo = -0.999999, hi = 1, flo = f(lo), fhi = f(hi);
        for (let k = 0; k < 60 && flo * fhi > 0; k++) { hi *= 2; fhi = f(hi); }
        if (flo * fhi > 0) return ERR['#NUM!'];
        for (let k = 0; k < 300; k++) { const m = (lo + hi) / 2, fm = f(m); if (fm === 0 || hi - lo < 1e-15) return m; if (flo * fm < 0) { hi = m; fhi = fm; } else { lo = m; flo = fm; } }
        return (lo + hi) / 2;
      },
    };
    function isMulti(v) { return (v instanceof Rng && (v.rows > 1 || v.cols > 1)) || Array.isArray(v); }
    function textArg(v) { return (v instanceof Rng && (v.rows > 1 || v.cols > 1)) || Array.isArray(v) ? v : scalarArg(v); }
    function pctInc(vals, p) {
      const xs = vals.filter(v => typeof v === 'number').sort((a, b) => a - b);
      if (!xs.length) return ERR['#NUM!'];
      const h = (xs.length - 1) * p, lo = Math.floor(h), hi = Math.ceil(h);
      return xs[lo] + (h - lo) * (xs[hi] - xs[lo]);
    }
    function regress(y, x) {
      const ys = flat(y), xs = flat(x); if (ys.length !== xs.length) return ERR['#N/A'];
      const P = [];
      for (let i = 0; i < ys.length; i++) { if (isErr(ys[i])) return ys[i]; if (isErr(xs[i])) return xs[i]; if (typeof ys[i] === 'number' && typeof xs[i] === 'number') P.push([xs[i], ys[i]]); }
      if (P.length < 2) return ERR['#DIV/0!'];
      const mx = P.reduce((a, p) => a + p[0], 0) / P.length, my = P.reduce((a, p) => a + p[1], 0) / P.length;
      let sxx = 0, sxy = 0, syy = 0; for (const [a, b] of P) { sxx += (a - mx) * (a - mx); sxy += (a - mx) * (b - my); syy += (b - my) * (b - my); }
      if (sxx === 0) return ERR['#DIV/0!'];
      const b = sxy / sxx; return { b, a: my - b * mx, r2: syy === 0 ? ERR['#DIV/0!'] : (sxy * sxy) / (sxx * syy) };
    }
    function lookupTable(x, t, idx, approx, horiz) {
      x = scalarArg(x); if (isErr(x)) return x;
      idx = num1(idx); if (isErr(idx)) return idx; idx = Math.trunc(idx);
      const exact = approx !== undefined && approx !== null && !truth(scalarArg(approx));
      let keys, getRes, n, width;
      if (t instanceof Rng) {
        n = horiz ? t.cols : t.rows; width = horiz ? t.rows : t.cols;
        keys = i => (horiz ? g(t.si, t.r1, t.c1 + i) : g(t.si, t.r1 + i, t.c1));
        getRes = i => (horiz ? g(t.si, t.r1 + idx - 1, t.c1 + i) : g(t.si, t.r1 + i, t.c1 + idx - 1));
      } else {
        const m = arr(t); n = horiz ? m[0].length : m.length; width = horiz ? m.length : m[0].length;
        keys = i => (horiz ? m[0][i] : m[i][0]); getRes = i => (horiz ? m[idx - 1][i] : m[i][idx - 1]);
      }
      if (idx < 1) return ERR['#VALUE!']; if (idx > width) return ERR['#REF!'];
      if (x === null) return ERR['#N/A'];
      if (exact) {
        if (typeof x === 'string' && /[*?~]/.test(x)) { const re = wildRe(x); for (let i = 0; i < n; i++) { const k = keys(i); if (typeof k === 'string' && re.test(k)) return getRes(i) ?? 0; } return ERR['#N/A']; }
        for (let i = 0; i < n; i++) { const k = keys(i); if (k !== null && typeof k === typeof x && cmp(k, x) === 0) { const r = getRes(i); return r === null ? 0 : r; } }
        return ERR['#N/A'];
      }
      let best = -1;
      for (let i = 0; i < n; i++) { const k = keys(i); if (k === null || typeof k !== typeof x) continue; if (cmp(k, x) <= 0) best = i; else break; }
      if (best < 0) return ERR['#N/A'];
      const r = getRes(best); return r === null ? 0 : r;
    }

    // P(T > x) for Student's t with df degrees of freedom: half the regularized incomplete beta I_{df/(df+x^2)}(df/2, 1/2)
    function tUpper(x, df) { return 0.5 * ibeta(df / (df + x * x), df / 2, 0.5); }
    function lgamma(z) {   // Lanczos approximation (g = 7, n = 9)
      const c = [0.99999999999980993, 676.5203681218851, -1259.1392167224028, 771.32342877765313, -176.61502916214059,
        12.507343278686905, -0.13857109526572012, 9.9843695780195716e-6, 1.5056327351493116e-7];
      if (z < 0.5) return Math.log(Math.PI / Math.abs(Math.sin(Math.PI * z))) - lgamma(1 - z);
      z -= 1; let a = c[0]; const t = z + 7.5;
      for (let i = 1; i < 9; i++) a += c[i] / (z + i);
      return 0.5 * Math.log(2 * Math.PI) + (z + 0.5) * Math.log(t) - t + Math.log(a);
    }
    function ibeta(x, a, b) {   // regularized incomplete beta by its continued fraction (Numerical Recipes betacf)
      if (x <= 0) return 0; if (x >= 1) return 1;
      const bt = Math.exp(lgamma(a + b) - lgamma(a) - lgamma(b) + a * Math.log(x) + b * Math.log(1 - x));
      const cf = (x, a, b) => {
        const FPMIN = 1e-300; let qab = a + b, qap = a + 1, qam = a - 1, c = 1, d = 1 - qab * x / qap;
        if (Math.abs(d) < FPMIN) d = FPMIN; d = 1 / d; let h = d;
        for (let m = 1; m <= 300; m++) {
          const m2 = 2 * m; let aa = m * (b - m) * x / ((qam + m2) * (a + m2));
          d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN; c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN; d = 1 / d; h *= d * c;
          aa = -(a + m) * (qab + m) * x / ((a + m2) * (qap + m2));
          d = 1 + aa * d; if (Math.abs(d) < FPMIN) d = FPMIN; c = 1 + aa / c; if (Math.abs(c) < FPMIN) c = FPMIN; d = 1 / d;
          const del = d * c; h *= del; if (Math.abs(del - 1) < 3e-16) break;
        }
        return h;
      };
      return x < (a + 1) / (a + b + 2) ? bt * cf(x, a, b) / a : 1 - bt * cf(1 - x, b, a) / b;
    }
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

    let errors = [];
    function evalOne(k) {
      let v;
      try { v = FX[k](); } catch (e) { v = ERR['#VALUE!']; errors.push([k, String(e)]); }
      if (v instanceof Rng) v = v.rows === 1 && v.cols === 1 ? g(v.si, v.r1, v.c1) : ERR['#VALUE!'];
      else if (Array.isArray(v)) v = v[0][0];
      if (v === undefined || v === null) v = 0;
      vals.set(k, v);
    }
    // cells of a static cycle (a range that includes the cell itself, broken by INDEX at run time) are evaluated
    // when first read, like Excel's calculation chain; a true circular read returns the cell's previous value
    function evalLazy(k) {
      if (busy.has(k)) return;
      pending.delete(k);
      busy.add(k);
      evalOne(k);
      busy.delete(k);
    }
    function recalc() {
      if (!FX) FX = makeFX(g, R, F);
      errors = [];
      for (const k of order) {
        if (lazySet.has(k)) {
          if (pending === null) pending = new Set(lazySet);
          if (pending.has(k)) evalLazy(k);
          if (pending.size === 0) pending = null;
        } else evalOne(k);
      }
      pending = null;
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

    // a conditional format's formula rule, compiled like a cell formula (gen/fx.js, keys cf0, cf1, ...): true when it applies
    function rule(nm) {
      if (!FX) FX = makeFX(g, R, F);
      const f = FX[nm];
      if (!f) return false;
      try { let v = f(); if (v instanceof Rng) v = g(v.si, v.r1, v.c1); else if (Array.isArray(v)) v = v[0][0]; return v === true || (typeof v === 'number' && v !== 0); }
      catch (e) { return false; }
    }
    return { g, R, F, arr, recalc, setInput, setBase, resetInputs, overrides, base, vals, name, nameKey, KEY, stats, format, isErr, Rng, rule };
  }

  const api = { Engine, format, KEY, XErr, isErr, toDate, toSerial, roundTo, general };
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.WBEngine = api;
})(typeof window !== 'undefined' ? window : globalThis);
