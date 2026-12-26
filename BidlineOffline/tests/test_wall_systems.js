// Soil nail walls, sheet pile walls, precast faces on soldier piles (section 101) and the highway-agency soldier pile wall (107): the three
// starter prices land in the bid, every Model Check passes, the older systems keep their prices, the Excel workbook and the
// page carry the same formulas, and a plan reading with the new systems lands on the Wall Schedule.
// Run: node tests/test_wall_systems.js
const fs = require('fs'), path = require('path'), vm = require('vm'), assert = require('assert'), { execFileSync } = require('child_process');
const APP = path.join(__dirname, '..', 'app', 'static', 'walls');
const ctx = { console }; ctx.window = ctx;
vm.createContext(ctx);
for (const f of ['engine.js', 'staff.js', 'model.js']) vm.runInContext(fs.readFileSync(path.join(APP, f), 'utf8'), ctx, { filename: f });
const { WALL_MODEL: M, makeFX, WallStaff: S, WallEngine: W } = ctx;
const E = W.Engine(M, makeFX), si = n => M.sheets.findIndex(s => s.name === n);
const WS = si('Wall Schedule'), PS = si('Project Setup'), MC = si('Model Checks'), ES = si('Estimate'), BS = si('Bid Summary'), SC = si('Scope Checklist'), TK = si('Takeoff'), MT = si('Materials');
const near = (a, b, tol) => assert(Math.abs(a - b) <= tol, `${a} is not ${b} (within ${tol})`);
const fails = () => { const o = []; for (let r = 5; r <= 39; r++) if (E.g(MC, r, 5) === 'FAIL') o.push(E.g(MC, r, 3)); return o; };
function wall(type, lag, L = 300, H = 12, embed = null, agency = null) {
  E.setInput(W.KEY(PS, 9, 3), 'NJ | North New Jersey - union CBA rates');
  for (let i = 0; i < 8; i++) {
    const v = i ? ['None', 0, 0, 0, 'Fill', 1, 'n/a'] : [type, L, H, H + 2, 'Cut', 1, lag];
    v.forEach((x, j) => E.setInput(W.KEY(WS, 6 + i, 4 + j), x));
    for (let c = 12; c <= 15; c++) E.setInput(W.KEY(WS, 6 + i, c), 0);
    E.setInput(W.KEY(WS, 6 + i, 18), i ? null : embed); E.setInput(W.KEY(WS, 6 + i, 19), i ? null : agency);
  }
  E.recalc(); const st = S.fresh(true); if (S.apply(E, st, true)) E.recalc();
  return E.name('BidPrice') / (L * H);
}
// the sample job is untouched
assert.strictEqual(E.recalc().length, 0); assert.deepStrictEqual(fails(), []);
near(E.name('BidPrice'), 3280928.02, 0.01);
// today's systems keep their prices (bid $ per SF of face, 300 x 12 ft wall, North New Jersey union)
near(wall('Soldier Pile & Lagging', 'Timber'), 207.57, 0.01);
near(wall('Soldier Pile & Lagging', 'Precast'), 223.42, 0.01);
near(wall('CIP Cantilever', 'n/a'), 219.94, 0.01);
near(wall('Modular Block Gravity', 'n/a'), 197.26, 0.01);
// the new ones: starter price x location factor x markups, with the common lines
const K = () => E.g(MT, 63, 10) / E.g(MT, 63, 5);     // the location and escalation factor on subcontract prices (escalation follows the schedule)
const nail = wall('Soil Nail', 'n/a');
let k = K(); assert(k > 1.05 && k < 1.1, k);
assert(nail > 190 && nail < 205, nail); assert.deepStrictEqual(fails(), []);
near(E.g(ES, 136, 33), 125 * k * 3600, 1);           // E85: the whole face at the starter price
assert.strictEqual(E.g(ES, 110, 16) > 0 && E.g(ES, 136, 16), 3600);
assert.strictEqual(E.g(BS, 61, 2), 'Soil Nail'); near(E.g(BS, 61, 5), nail, 0.01);
assert.strictEqual(E.g(SC, 135, 5), 'Included'); assert.strictEqual(E.g(SC, 136, 5), 'N/A');
assert(E.g(si('Schedule & Cash'), 6, 8) >= 2, 'a subcontracted wall still takes time');
assert(E.name('GCL_drillmob') > 0, 'the rig mobilization is carried');
const sheet = wall('Sheet Pile', 'n/a');
assert(sheet > 200 && sheet < 215, sheet); assert.deepStrictEqual(fails(), []); k = K();
near(E.g(TK, 135, 5), 18, 1e-9);                        // buried 1.5 x 12 ft by the rule
near(E.g(TK, 136, 5), 300 * 30, 1e-6);                  // steel SF with the buried part
near(E.g(ES, 137, 33), 45 * k * 9000, 1);
assert(E.g(ES, 65, 33) > 0 && E.g(ES, 66, 33) > 0, 'the cap beam goes on the sheets');
const deeper = wall('Sheet Pile', 'n/a', 300, 12, 24);
near(E.g(TK, 135, 5), 24, 1e-9); assert(deeper > sheet, 'a deeper sheet costs more');
const face = wall('Soldier Pile & Lagging', 'Timber + precast face');
assert(face > 255 && face < 275, face); assert.deepStrictEqual(fails(), []);
assert(E.g(ES, 63, 33) === 0 && E.g(ES, 138, 33) > 0 && E.g(ES, 61, 33) > 0, 'timber lagging plus the precast face, no precast lagging');
near(E.g(ES, 138, 16), 3600, 1e-6);
// the highway-agency soldier pile wall (section 107): off or "No" changes nothing, "Yes" adds its four lines and sizes tall walls
near(wall('Soldier Pile & Lagging', 'Precast', 300, 12, null, 'No'), 223.42, 0.01);
const plain = wall('Soldier Pile & Lagging', 'Timber + precast face'), agency = wall('Soldier Pile & Lagging', 'Timber + precast face', 300, 12, null, 'Yes');
assert(agency > plain * 1.08 && agency < plain * 1.25, [plain, agency]); assert.deepStrictEqual(fails(), []);
for (const r of [139, 140, 141, 142]) assert(E.g(ES, r, 33) > 0, 'agency line ' + r);
near(E.g(ES, 140, 16), E.g(TK, 73, 5), 1e-9);           // every ton of pile is galvanized
assert(E.g(ES, 60, 33) > 0, 'the cut in front of the wall is carried');
assert.strictEqual(wall('CIP Cantilever', 'n/a', 300, 12, null, 'Yes') > 0 && E.g(ES, 139, 33), 0);   // only soldier pile walls
const tall = wall('Soldier Pile & Lagging', 'Timber + precast face', 300, 20, null, 'Yes');
assert(E.g(TK, 72, 5) === 117 && E.g(TK, 70, 5) === 51, 'closer, heavier piles on a 20 ft agency wall');
assert(tall > agency, 'an agency wall costs more per SF when it is taller');
assert(wall('Soldier Pile & Lagging', 'Timber + precast face', 300, 20) < plain && E.g(TK, 72, 5) === 89, 'the plain wall is as before');
wall('Soldier Pile & Lagging', 'Timber + precast face');
// two walls of different systems add up: every dollar lands on a wall and on the checklist
E.setInput(W.KEY(WS, 7, 4), 'Soil Nail'); for (const [c, v] of [[5, 100], [6, 8], [7, 9], [8, 'Cut'], [9, 1], [10, 'n/a']]) E.setInput(W.KEY(WS, 7, c), v);
E.recalc(); assert.deepStrictEqual(fails(), []); assert(E.g(ES, 110, 9) > 0, 'the second wall has a direct cost');
// a blank workbook: the Lists hold the new types and the names reach the new rows
assert.strictEqual(M.names.L_WallTypes.join(), [M.names.L_WallTypes[0], 5, 2, 11, 2].join()); assert.strictEqual(M.names.L_Lag.join(), [M.names.L_Lag[0], 5, 4, 8, 4].join());
assert.strictEqual(M.names.Sub_Code[3], 67); assert.strictEqual(M.names.Est_Tot[3], 142); assert.strictEqual(M.names.SC_Amt[3], 136);
assert(M.inputs.includes(W.KEY(WS, 6, 18)) && M.inputs.includes(W.KEY(MT, 63, 5)) && M.inputs.includes(W.KEY(MT, 64, 5)));
// the workbook file and the page agree formula for formula
const py = process.env.PYTHON || (fs.existsSync(path.join(__dirname, '..', '..', 'venv', 'bin', 'python')) ? path.join(__dirname, '..', '..', 'venv', 'bin', 'python') : 'python3');
try {
  const out = execFileSync(py, [path.join(__dirname, '..', 'packaging', 'walls', 'xl2js.py')], { encoding: 'utf8', stdio: ['ignore', 'pipe', 'pipe'] });
  const m = /(\d+) formulas, (\d+) functions, (\d+) differ/.exec(out);
  assert(m && m[1] === m[2] && m[3] === '0', out.slice(0, 300));
} catch (e) { if (!/openpyxl|No module|ENOENT/.test(String(e.stderr || e.message))) throw e; console.log('  (workbook check skipped: no Python with openpyxl)'); }
console.log('test_wall_systems: all passed');
