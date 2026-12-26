// Staff sized to the job in the retaining wall estimate (app/static/walls/staff.js): the big sample job keeps its full staff and
// its price, a small job carries less, a typed figure stays, and switching off brings back the exact price from before.
// Run: node tests/test_wall_staff.js
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert');
const APP = path.join(__dirname, '..', 'app', 'static', 'walls');
const ctx = { console }; ctx.window = ctx;
vm.createContext(ctx);
for (const f of ['engine.js', 'staff.js', 'model.js']) vm.runInContext(fs.readFileSync(path.join(APP, f), 'utf8'), ctx, { filename: f });
const { WALL_MODEL: M, makeFX, WallStaff: S } = ctx;
const W = Object.values(ctx).find(v => v && typeof v === 'object' && typeof v.Engine === 'function' && v.KEY);
const E = W.Engine(M, makeFX), WS = M.sheets.findIndex(s => s.name === 'Wall Schedule');
const bid = () => E.name('BidPrice'), near = (a, b, tol = 0.01) => assert(Math.abs(a - b) <= tol, `${a} is not ${b}`);
const run = (st, ok = true) => { E.recalc(); if (S.apply(E, st, ok)) E.recalc(); return bid(); };
const values = () => S.cells(E).map(([k]) => E.vals.get(k));
function walls(list) {
  for (let i = 0; i < 8; i++) {
    const w = list[i], set = (c, v) => E.setInput(W.KEY(WS, 6 + i, c), v);
    [w ? w[0] : 'None', w ? w[1] : null, w ? w[2] : null, w ? w[3] : null, 'Fill', 1, 'n/a'].forEach((v, j) => set(4 + j, v));
    for (let c = 12; c <= 15; c++) set(c, 0);
  }
}
// the cells are the staff lines of the General Conditions tab
assert.deepStrictEqual(Array.from(values()), [0.25, 1, 0.5, 0.1, 2]);
// the shipped job of six walls keeps its staff
E.recalc(); const sample = bid(); assert(sample > 1e6); assert(S.crew(E) > S.FULL_CREW); assert.strictEqual(S.share(E), 1);
near(run(S.fresh(true)), sample);
// low block walls: about one person at a time, so the least share
walls([[290, 2.58, 2.67], [67, 1.75, 2], [45, 1.17, 1.33], [338, 1.42, 1.5], [124, 0.58, 0.67], [50, 0.58, 0.67], [43, 0.58, 0.67], [38, 0.58, 0.67]].map(w => ['Modular Block Gravity', ...w]));
const st = S.fresh(false), full = run(st); assert.strictEqual(E.overrides.has(S.cells(E)[1][0]), false);
st.on = true; const sized = run(st);
assert.strictEqual(S.share(E), S.LEAST); assert(sized < full);
assert.deepStrictEqual(Array.from(values()), [0.05, 0.2, 0.1, 0.02, 1.2]);
near(run(st), sized);                                  // working it out again changes nothing
// a figure someone typed stays, sized or not
const sup = S.cells(E)[1][0]; E.setInput(sup, 0.6); st.hand[sup] = true; run(st); assert.strictEqual(E.vals.get(sup), 0.6);
st.on = false; run(st); assert.deepStrictEqual(Array.from(values()), [0.25, 0.6, 0.5, 0.1, 2]);
// off again: the old staff and the old price
delete st.hand[sup]; E.setInput(sup, 1); near(run(st), full); assert.deepStrictEqual({ ...st.set }, {});
// the share grows with the job and stops at the full staff
let last = 0;
for (const [l, h] of [[60, 4], [200, 6], [500, 10], [700, 16], [1500, 20]]) { walls([['SRW / Geogrid (MSE)', l, h, h + 3]]); st.on = true; run(st); const s = S.share(E); assert(s >= last && s <= 1, `${l} ft: ${s}`); last = s; }
assert.strictEqual(last, 1);
// an estimate that is not filled in yet keeps the template's staff
walls([]); run(st, false); assert.deepStrictEqual(Array.from(values()), [0.25, 1, 0.5, 0.1, 2]);
console.log('wall staff: all checks pass');
