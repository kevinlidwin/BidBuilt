// The data center estimator's engine against LibreOffice's recalculation of the same workbook: every one of the 59,957
// formulas, for the template as published and for three changed sets of inputs (p1 every scenario switch, p2 eighty inputs
// across the workbook moved 13%, p3 the schedule data date and the private-equity inputs that drive the dated cash-flow cycle).
// Run: node tests/test_dc_engine.js
const fs = require('fs'), path = require('path'), vm = require('vm'), zlib = require('zlib');
const APP = path.join(__dirname, '..', 'app', 'static', 'datacenter');
const DC = path.join(__dirname, 'dc');
const ctx = { window: {}, console };
vm.createContext(ctx);
for (const f of ['engine.js', 'model.js']) vm.runInContext(fs.readFileSync(path.join(APP, f), 'utf8'), ctx, { filename: f });
const W = ctx.window.WBEngine, M = ctx.window.DC_MODEL, makeFX = ctx.window.makeDCFX;
const names = M.sheets.map(s => s.name);
const colName = c => { let s = ''; while (c > 0) { const m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = Math.floor((c - 1) / 26); } return s; };
const addr = k => `${names[Math.floor(k / 10000000)]}!${colName(k % 1000)}${Math.floor(k / 1000) % 10000}`;
// where the engine follows Excel and LibreOffice (the reference) rounds differently: TEXT() of a value one ulp below .5
const KNOWN = new Set(['Schedule Update Review!AE33', 'Capability Map!E175', 'Capability Map!E194', 'Site Strategy & Market!F198']);
function same(a, b) {
  if (b === null || b === undefined) return a === '' || a === 0 || a === null || a === undefined;
  if (W.isErr(a)) return typeof b === 'string' && b === a.code;
  if (typeof a === 'boolean' && typeof b === 'number') return (a ? 1 : 0) === b;
  // differences of large dollar totals carry rounding noise; a check cell that should be zero can read up to a few hundred-thousandths of a dollar
  // (2N Ultra, Model Integrity K71: 0.0000119 here against 0.0000008 in LibreOffice on three sums of -$210M)
  if (typeof a === 'number' && typeof b === 'number' && Math.abs(a) < 1e-4 && Math.abs(b) < 1e-4) return true;
  if (typeof b === 'number') return typeof a === 'number' && (a === b || Math.abs(a - b) <= Math.max(1e-9 * Math.max(1, Math.abs(a), Math.abs(b)), 1e-6));
  return a === b;
}
let fails = 0;
for (const [label, exp, ov] of [['template as published', 'expected', null], ['p1: every scenario switch moved', 'expected_p1', 'ov_p1'],
  ['p2: 80 inputs across the workbook moved 13%', 'expected_p2', 'ov_p2'], ['p3: data date and the private-equity cycle', 'expected_p3', 'ov_p3']]) {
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
