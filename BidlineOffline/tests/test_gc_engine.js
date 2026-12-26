// The residential & commercial development model's engine against the workbook's values: every one of the 32,525 formulas
// (31,163 in the 28 published tabs, 1,361 in the Project Finance tab Bidline adds, and the Index row that lists it), for
// the template (the published tabs' own values; LibreOffice's for Project Finance) and for three changed sets of inputs
// recalculated by LibreOffice (g1 project finance on an annuity with a distribution lock-up, g2 a loan-to-value case and 60
// inputs across the workbook moved 13%, g3 the pipeline and Sound Shore's program).
// Run: node tests/test_gc_engine.js
const fs = require('fs'), path = require('path'), vm = require('vm'), zlib = require('zlib');
const APP = path.join(__dirname, '..', 'app', 'static', 'gc');
const DC = path.join(__dirname, 'gc');
const ctx = { window: {}, console };
vm.createContext(ctx);
for (const f of ['engine.js', 'model.js']) vm.runInContext(fs.readFileSync(path.join(APP, f), 'utf8'), ctx, { filename: f });
const W = ctx.window.WBEngine, M = ctx.window.GC_MODEL, makeFX = ctx.window.makeGCFX;
const names = M.sheets.map(s => s.name);
const colName = c => { let s = ''; while (c > 0) { const m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = Math.floor((c - 1) / 26); } return s; };
const addr = k => `${names[Math.floor(k / 10000000)]}!${colName(k % 1000)}${Math.floor(k / 1000) % 10000}`;
const KNOWN = new Set();
function same(a, b) {
  if (b === null || b === undefined) return a === '' || a === 0 || a === null || a === undefined;
  if (W.isErr(a)) return typeof b === 'string' && b === a.code;
  if (typeof a === 'boolean' && typeof b === 'number') return (a ? 1 : 0) === b;
  // differences of large dollar totals carry ~1e-7 of rounding noise; a check cell that should be zero can read a few millionths
  if (typeof a === 'number' && typeof b === 'number' && Math.abs(a) < 1e-5 && Math.abs(b) < 1e-5) return true;
  if (typeof b === 'number') return typeof a === 'number' && (a === b || Math.abs(a - b) <= Math.max(1e-9 * Math.max(1, Math.abs(a), Math.abs(b)), 1e-6));
  return a === b;
}
let fails = 0;
for (const [label, exp, ov] of [['template as published', 'expected', null], ['g1: project finance, annuity, lock-up', 'expected_g1', 'ov_g1'],
  ['g2: a loan-to-value case and 60 inputs moved 13%', 'expected_g2', 'ov_g2'], ['g3: the pipeline and Sound Shore\'s program', 'expected_g3', 'ov_g3']]) {
  const E = W.Engine(M, makeFX);
  if (ov) { const o = JSON.parse(fs.readFileSync(path.join(DC, ov + '.json'), 'utf8')); for (const k in o) E.setInput(+k, o[k]); }
  const t = Date.now();
  const thrown = E.recalc();
  const ms = Date.now() - t;
  const expected = JSON.parse(zlib.gunzipSync(fs.readFileSync(path.join(DC, exp + '.json.gz'))).toString('utf8'));
  let n = 0, bad = [];
  for (const k in expected) { n++; const a = E.vals.get(+k); if (!same(a, expected[k]) && !KNOWN.has(addr(+k))) bad.push(`${addr(+k)} engine=${JSON.stringify(W.isErr(a) ? a.code : a)} expected=${JSON.stringify(expected[k])}`); }
  const ok = bad.length === 0 && thrown.length === 0 && n === M.order.length;
  if (!ok) fails++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${label}: ${n.toLocaleString()} formulas, ${bad.length} differ, ${thrown.length} errors thrown (${ms} ms)`);
  for (const x of bad.slice(0, 8)) console.log('      ' + x);
}
console.log(fails ? `\n${fails} FAILED` : '\nall passed');
process.exit(fails ? 1 : 0);
