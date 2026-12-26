{
'use strict';
const M = window.WALL_MODEL;
const W = window.WallEngine;
const E = W.Engine(M, window.makeFX);
/* staff sized to the job (staff.js): the estimate is worked out, the staff lines take the job's share, and it is worked out again */
let STAFF = null;
const workOut = E.recalc;
E.recalc = () => { const r = workOut(); return STAFF && WallStaff.apply(E, STAFF, readiness().ok) ? workOut() : r; };
const KEY = W.KEY;
const SHEETS = M.sheets;
const SI = Object.fromEntries(SHEETS.map((s, i) => [s.name, i]));
const STY = M.styles, FMTS = M.fmts;
const INPUTS = new Set(M.inputs);
const FORMULA = new Set(M.order);          // computed cells: they stay as they are
const EDITABLE = k => !FORMULA.has(k);     // every other cell can be typed over: inputs, labels, figures and blank cells
const LS = 'rwe-1.8-edits', LS17 = 'rwe-1.7-edits', LS16 = 'rwe-1.6-edits', LS15 = 'rwe-1.5-edits', LS14 = 'rwe-1.4-edits', LS13 = 'rwe-1.3-edits', LS12 = 'rwe-1.2-blank-edits';
const MODEL_VER = '1.8';
const HOST = (window.WALL_HOST && window.WALL_HOST.kind) || 'web';
const PID = HOST === 'bidline' ? new URLSearchParams(location.search).get('pid') : null;
let BL = null;                 // Bidline project {id, info, reading, state}
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const colL = c => { let s = ''; while (c) { const m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = (c - 1 - m) / 26; } return s; };
const parseA1 = a => { const m = /^([A-Z]+)(\d+)$/.exec(a); let c = 0; for (const ch of m[1]) c = c * 26 + ch.charCodeAt(0) - 64; return [+m[2], c]; };
const slug = s => s.toLowerCase().replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const money = v => W.format(v, '$#,##0;($#,##0);"-"');
const fmt = (v, f) => W.format(v, f);
const nm = n => E.name(n);
const str = v => (v === null || v === undefined ? '' : String(v));
const isBlank = v => v === null || v === undefined || v === '';
// Saved edits are keyed by sheet address ("Project Setup!C9"). Addresses saved by an older version are moved to their current
// rows one version at a time (v1.3 -> v1.4 -> v1.5 -> v1.6 -> v1.7 -> v1.8); numeric keys come from v1.2 (before the Locations tab) and go v1.2 -> v1.3
// first, with a v1.2 union
// market becoming its location.
const addrOf = k => `${SHEETS[Math.floor(k / 10000000)].name}!${colL(k % 1000)}${Math.floor(k / 1000) % 10000}`;
function keyOf(a) { const i = String(a).lastIndexOf('!'); if (i < 0) return null; const sh = a.slice(0, i); const m = /^([A-Z]+)(\d+)$/.exec(a.slice(i + 1)); if (!(sh in SI) || !m) return null; return KEY(SI[sh], ...parseA1(a.slice(i + 1))); }
const MIG = M.migrate12 || { sheets: [], map: {} };
const MIG13 = M.migrate13 || { map: {}, olddef: {} };
const MIG14 = M.migrate14 || { map: {}, olddef: {} };
const MIG15 = M.migrate15 || { map: {}, olddef: {} };
const MIG16 = M.migrate16 || { map: {}, olddef: {} };
const MIG17 = M.migrate17 || { map: {}, olddef: {} };
const MKT13 = 'Project Setup!C13';  // v1.3 address of the v1.2 union market (a formula from v1.3 on; still SelMarket's cell)
// The steps from each older layout to this one. Each maps an input's address to the next version's address and lists the
// defaults that changed (by new address), so an older file's untouched default gives way to the new one.
const STEPS = { '1.3': [MIG13, MIG14, MIG15, MIG16, MIG17], '1.4': [MIG14, MIG15, MIG16, MIG17], '1.5': [MIG15, MIG16, MIG17], '1.6': [MIG16, MIG17], '1.7': [MIG17] };
// an older address -> its current address (null when the input no longer exists)
function upAddr(a, from) {
  if (from === MODEL_VER || a === MKT13) return a;
  for (const s of STEPS[from] || []) { a = s.map[a]; if (!a) return null; }
  return a;
}
// true when v is an older layout's default that a later version changed (the new default applies)
function staleDefault(a, v, from) {
  if (a === MKT13) return false;
  for (const s of STEPS[from] || []) { a = s.map[a]; if (!a) return false; if (a in s.olddef && v === s.olddef[a]) return true; }
  return false;
}
function migrateEntries(list, from = MODEL_VER) {
  const out = [];
  for (const [k0, v0] of list || []) {
    let k = null, v = v0;
    if (typeof k0 === 'string' && k0.includes('!')) k = keyOf(upAddr(k0, from) || '');
    else if (isFinite(+k0)) {
      const n = +k0, sh = MIG.sheets[Math.floor(n / 10000000)];
      const a12 = sh ? `${sh}!${colL(n % 1000)}${Math.floor(n / 1000) % 10000}` : null;
      const a15 = a12 && MIG.map[a12] && upAddr(MIG.map[a12], '1.3');
      if (!a15) continue;
      k = keyOf(a15);
      if (k === E.nameKey('SelMarket')) { k = E.nameKey('SelLoc'); v = cbaLocation(v0); if (!v) continue; }
    }
    if (k !== null && k !== undefined && EDITABLE(k)) out.push([k, v]);
  }
  return out;
}
// The staff setting is kept by cell address, as the edits are. An estimate saved before staff was sized to the job keeps its price:
// its staff stays as it was until someone presses the button on Setup. A new one starts sized to the job.
const byAddr = (o, f) => Object.fromEntries(Object.entries(o || {}).map(([a, v]) => [f(a), v]).filter(([a]) => a !== null && a !== undefined));
const staffOut = () => (STAFF ? { on: STAFF.on, set: byAddr(STAFF.set, a => addrOf(+a)), hand: byAddr(STAFF.hand, a => addrOf(+a)) } : null);
function staffIn(x) {   // after an estimate's own figures are in
  STAFF = null; E.recalc();
  STAFF = x && typeof x.on === 'boolean' ? { on: x.on, set: byAddr(x.set, keyOf), hand: byAddr(x.hand, keyOf) } : WallStaff.fresh(!readiness().ok);
}
const isStaff = k => WallStaff.cells(E).some(c => c[0] === k);
const savedEntries = () => [...E.overrides.entries()].map(([k, v]) => [addrOf(k), v]);
// The Company Profile is entered once: it survives "Start a blank project", "Load the sample project" and opening an older
// workbook (which has no company profile of its own).
const CO_SHEET = SI['Company Profile'];
const companyEdits = () => [...E.overrides.entries()].filter(([k]) => Math.floor(k / 10000000) === CO_SHEET);
function resetKeepCompany() { const keep = companyEdits(); E.resetInputs(); for (const [k, v] of keep) E.setInput(k, v); }
let LOCS = null;   // location picker options, from the Locations tab
const locOptions = () => (LOCS = LOCS || options(dvIndex.get(E.nameKey('SelLoc')) || []));
// "North New Jersey" (a v1.2 market or a reading) -> "NJ | North New Jersey - union CBA rates"
const cbaLocation = m => (m ? locOptions().find(o => o.endsWith(' | ' + m + ' - union CBA rates')) || null : null);
const ST_NAMES = { AL: 'Alabama', AK: 'Alaska', AZ: 'Arizona', AR: 'Arkansas', CA: 'California', CO: 'Colorado', CT: 'Connecticut', DE: 'Delaware', DC: 'District of Columbia',
  FL: 'Florida', GA: 'Georgia', HI: 'Hawaii', ID: 'Idaho', IL: 'Illinois', IN: 'Indiana', IA: 'Iowa', KS: 'Kansas', KY: 'Kentucky', LA: 'Louisiana', ME: 'Maine', MD: 'Maryland',
  MA: 'Massachusetts', MI: 'Michigan', MN: 'Minnesota', MS: 'Mississippi', MO: 'Missouri', MT: 'Montana', NE: 'Nebraska', NV: 'Nevada', NH: 'New Hampshire', NJ: 'New Jersey',
  NM: 'New Mexico', NY: 'New York', NC: 'North Carolina', ND: 'North Dakota', OH: 'Ohio', OK: 'Oklahoma', OR: 'Oregon', PA: 'Pennsylvania', RI: 'Rhode Island', SC: 'South Carolina',
  SD: 'South Dakota', TN: 'Tennessee', TX: 'Texas', UT: 'Utah', VT: 'Vermont', VA: 'Virginia', WA: 'Washington', WV: 'West Virginia', WI: 'Wisconsin', WY: 'Wyoming', PR: 'Puerto Rico' };
// Cities inside each CBA market's area (the market's own wage library applies there)
const CBA_CITIES = {
  NYC: ['new york', 'manhattan', 'brooklyn', 'queens', 'bronx', 'staten island', 'long island city', 'flushing', 'jamaica', 'astoria'],
  NNJ: ['newark', 'jersey city', 'paterson', 'elizabeth', 'clifton', 'passaic', 'bayonne', 'hoboken', 'hackensack', 'paramus', 'garfield', 'fair lawn',
    'union city', 'kearny', 'east orange', 'west orange', 'montclair', 'wayne', 'morristown', 'parsippany', 'edison', 'new brunswick', 'woodbridge', 'perth amboy',
    'linden', 'rahway', 'secaucus', 'fort lee', 'englewood', 'teaneck', 'ridgewood', 'mahwah', 'bloomfield', 'nutley', 'belleville', 'livingston', 'summit',
    'westfield', 'plainfield', 'somerville', 'bridgewater', 'piscataway', 'sayreville', 'freehold', 'lyndhurst', 'rutherford', 'lodi', 'little falls', 'totowa'],
  BOS: ['boston', 'cambridge', 'somerville', 'quincy', 'newton', 'brookline', 'medford', 'malden', 'waltham', 'chelsea', 'everett', 'revere', 'watertown',
    'dedham', 'braintree', 'woburn', 'lynn', 'framingham', 'needham', 'arlington', 'lexington', 'burlington'],
  CHI: ['chicago', 'evanston', 'cicero', 'skokie', 'oak park', 'schaumburg', 'des plaines', 'arlington heights', 'palatine', 'orland park', 'tinley park',
    'oak lawn', 'berwyn', 'mount prospect', 'hoffman estates', 'northbrook', 'elk grove'],
  SEA: ['seattle', 'bellevue', 'kent', 'renton', 'redmond', 'kirkland', 'auburn', 'federal way', 'shoreline', 'burien', 'sammamish', 'issaquah', 'tukwila',
    'seatac', 'bothell', 'kenmore', 'mercer island', 'des moines', 'covington', 'maple valley'],
};
function cbaRows() {   // [code, state, location name] for every filled CBA slot on the Locations tab
  const si = SI.Locations, out = [];
  for (let r = 6; r <= SHEETS[si].maxR; r++) { const code = E.g(si, r, 6); if (typeof code === 'string' && code) out.push([code, str(E.g(si, r, 3)), str(E.g(si, r, 2))]); }
  return out;
}
// Best location for free text such as "Paterson, NJ", "Houston TX 77002" or "North New Jersey": an exact option, a CBA market name,
// a city inside a CBA market, then a metro in the stated state whose name contains the city, then the state's average.
function resolveLocation(text) {
  const t = String(text || '').trim(); if (!t) return null;
  const opts = locOptions();
  const lc = t.toLowerCase();
  const exact = opts.find(o => o.toLowerCase() === lc); if (exact) return exact;
  const cba = cbaLocation(t); if (cba) return cba;
  let st = null;
  const m = /(?:,|\s)\s*([A-Z]{2})(?:\s+\d{5}(?:-\d{4})?)?\s*$/.exec(t);
  if (m && ST_NAMES[m[1]]) st = m[1];
  if (!st) for (const [c, n] of Object.entries(ST_NAMES)) if (new RegExp('\\b' + n + '\\b', 'i').test(t)) { st = c; break; }
  if (!st) { const hit = opts.find(o => !/statewide/i.test(o) && o.split(' | ')[1] && o.split(' | ')[1].toLowerCase().includes(lc)); return hit || null; }
  const city = t.replace(/\d{5}(-\d{4})?/, '').split(',')[0].replace(new RegExp('\\b(' + st + '|' + ST_NAMES[st] + ')\\b', 'gi'), '').trim().toLowerCase();
  const inSt = opts.filter(o => o.startsWith(st + ' | '));
  if (city.length >= 3) {
    for (const [code, cst, name] of cbaRows()) if (cst === st && (CBA_CITIES[code] || []).includes(city) && opts.includes(name)) return name;
    const hit = inSt.find(o => !/statewide|union CBA/i.test(o) && o.toLowerCase().includes(city)); if (hit) return hit;
  }
  return inSt.find(o => /statewide/i.test(o)) || null;
}

const KEYIN = new Set(), XS = new Set(), EXT = new Set(), FEED = new Set(), VARS = new Map();   // the colour convention's sets, filled below
/* ------------------------------------------------------------ cell styles -> CSS
   The workbook's structure (bold, size, alignment, indents, rules, section shading) in the app's own type and palette.
   The workbook's own colours are dropped: text colour comes from what the cell is (the convention above), and section
   fills become two neutral tints, so yellow, green and red stay free for key inputs and variances. */
const hexRGB = h => { const n = parseInt(String(h).slice(-6), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255]; };
const lumOf = h => { const [r, g, b] = hexRGB(h); return (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255; };
const greyish = h => { if (!h) return false; const [r, g, b] = hexRGB(h); return Math.max(r, g, b) - Math.min(r, g, b) < 28 && r > 70 && r < 200; };
{
  const css = STY.map((s, i) => {
    const p = [];
    if (s.b) p.push('font-weight:650');
    if (s.i) p.push('font-style:italic');
    if (s.u) p.push('text-decoration:underline');
    if (s.sz && Math.abs(s.sz - 10) > 0.4) p.push(`font-size:${Math.min(26, Math.max(11, Math.round(s.sz * 1.3)))}px`);
    const bg = String(s.bg || '').toUpperCase().slice(-6);
    if (bg && bg !== 'FFFFFF' && bg !== 'FFF2CC' && bg !== 'FFFF00') p.push(`background:var(${lumOf(bg) < 0.62 ? '--t2' : '--t1'})`);
    if (s.ha) p.push(`text-align:${s.ha === 'centerContinuous' ? 'center' : s.ha}`);
    if (s.va) p.push(`vertical-align:${s.va === 'center' ? 'middle' : s.va}`);
    if (s.in) p.push(`padding-left:${8 + s.in * 10}px`);
    for (const [k, side] of [['bt', 'top'], ['bb', 'bottom'], ['bl', 'left'], ['br', 'right']]) {
      if (s[k]) { const st = s[k].split(':')[0]; p.push(`border-${side}:${/medium|thick|double/.test(st) ? '2px solid var(--r2)' : '1px solid var(--r1)'}`); }
    }
    return `table.xl td.s${i}{${p.join(';')}}`;
  }).join('\n');
  const el = document.createElement('style'); el.textContent = css; document.head.appendChild(el);
}
// what a cell is, under the convention: its classes (k-* sets the text colour; k-key the yellow fill)
function kindOf(k, cl) {
  if (INPUTS.has(k)) return KEYIN.has(k) ? 'k k-in k-key in' : 'k k-in in';
  if (cl && cl[3] === 1) {
    if (EXT.has(k)) return 'k k-e';
    if (FEED.has(k)) return 'k k-d';
    if (XS.has(k) || linkIndex.has(k)) return 'k k-x';
    return 'k k-f';
  }
  if (linkIndex.has(k)) return 'k k-x';
  const st = cl ? STY[cl[2]] : null;
  return st && greyish(st.fc) ? 'k k-l k-m' : 'k k-l';
}
const VAR_EPS = 1e-6;
const varClass = (v, pol) => { if (typeof v !== 'number' || !isFinite(v) || !pol) return ''; const x = v * pol; return x > VAR_EPS ? 'vp' : x < -VAR_EPS ? 'vn' : ''; };

/* ------------------------------------------------------------ indexes */
const cellIndex = SHEETS.map(sh => { const m = new Map(); for (const cl of sh.cells) m.set(cl[0] * 1000 + cl[1], cl); return m; });
// a cell nobody types into, so it doesn't answer a click: a formula (a link to another tab still opens that tab when it shows
// something), and an empty cell that is not an input, a drop-down or a cell changed before
const isBlankV = v => v === null || v === undefined || v === '';
function locked(k) {
  if (window.BidNames && BidNames.isName(k)) return false;   // a contractor name can always be typed over
  const v = E.vals.get(k);
  if (FORMULA.has(k)) return !(linkIndex.has(k) && !isBlankV(v));
  return isBlankV(v) && !INPUTS.has(k) && !dvIndex.has(k) && !E.overrides.has(k);
}
const dvIndex = new Map();
for (const d of M.dv) { const [si, r1, c1, r2, c2, src] = d; for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) dvIndex.set(KEY(si, r, c), src); }
const linkIndex = new Map(M.links.map(l => [KEY(l[0], l[1], l[2]), l[3]]));
// key inputs (the cells the workbook shades cream or yellow for entry) and formulas that read another tab, for the colour convention
{
  const yellow = h => { h = String(h || '').toUpperCase().slice(-6); if (h.length !== 6) return false; const n = parseInt(h, 16), r = n >> 16 & 255, g = n >> 8 & 255, b = n & 255; return r >= 230 && g >= 200 && b <= 215 && r - b >= 40 && Math.abs(r - g) <= 45; };
  for (const k of INPUTS) { const cl = cellIndex[Math.floor(k / 10000000)].get((Math.floor(k / 1000) % 10000) * 1000 + k % 1000); if (cl && yellow(STY[cl[2]].bg)) KEYIN.add(k); }
  try {
    const src = String(window.makeFX || ''), re = /^(\d+):\(\)=>(.*),$/gm, ref = /\b(?:g|R)\((\d+),/g;
    let m;
    while ((m = re.exec(src))) { const k = +m[1], si = Math.floor(k / 10000000); ref.lastIndex = 0; let x; while ((x = ref.exec(m[2]))) if (+x[1] !== si) { XS.add(k); break; } }
  } catch (e) { /* no formula source: every formula shows as calculated on its own tab */ }
}
const nfOf = (si, r, c) => { const cl = cellIndex[si].get(r * 1000 + c); const st = cl ? STY[cl[2]] : null; return st && st.nf !== undefined ? FMTS[st.nf] : 'General'; };
function options(src) {
  if (Array.isArray(src) && typeof src[0] === 'string') return src;
  const [si, r1, c1, r2, c2] = src;
  const out = [];
  for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) { const v = E.g(si, r, c); if (v !== null && v !== '' && !out.includes(v)) out.push(v); }
  return out;
}
function findRow(si, col, re, from = 1) {
  const sh = SHEETS[si];
  for (let r = from; r <= sh.maxR; r++) { const v = E.g(si, r, col); if (typeof v === 'string' && re.test(v)) return r; }
  return 0;
}

/* ------------------------------------------------------------ state */
let view = '';
let baseline = null;           // bid price at load / import, for the change tag
let loaded = null;             // imported workbook {name, zip, sheets, strings, fileVals}
const GROUPS = [
  ['Start', ['Cover', 'Company Profile', 'Dashboard']],
  ['Inputs', ['Project Setup', 'Wall Schedule', 'Pavers', 'Labor Rates', 'Locations', 'Labor Burden', 'Crews', 'Productivity', 'Equipment', 'Materials']],
  ['Quantities & pricing', ['Takeoff', 'Geotechnical Check', 'Estimate', 'General Conditions', 'Alternates & VE']],
  ['Geotechnical engineering', ['Geo Formula Index', 'Geo Soil & Exploration', 'Geo Earthwork & Water', 'Geo Stress & Settlement', 'Geo Bearing Capacity', 'Geo Earth Pressure', 'Geo Slope Stability']],
  ['Bid decision', ['Bid Summary', 'Profitability', 'Scope Checklist', 'Market Compare', 'Risk & Contingency', 'Bid Register']],
  ['After award', ['Schedule & Cash', 'Build Plan & Procurement', 'SOV & Pay App', 'Job Cost & WIP', 'Change Orders']],
  ['Assurance', ['PW Compliance', 'Model Checks', 'Basis of Estimate']],
  ['Data', ['Lists', 'Geo Tables', 'Chart Data']],
];
const QUICK = ['Company Profile', 'Project Setup', 'Wall Schedule', 'Pavers', 'Locations', 'Estimate', 'Bid Summary', 'Profitability', 'Scope Checklist', 'Build Plan & Procurement', 'Model Checks'];

const toast = (msg, ms = 4200, act = null) => Shell.toast(msg, ms, act && { label: act.label, run: act.fn });
let saveT = null, saving = null;
function persist() {
  if (PID) {
    Shell.saving(true);
    clearTimeout(saveT);
    saveT = setTimeout(saveNow, 600);
    return;
  }
  try { localStorage.setItem(LS, JSON.stringify(savedEntries())); localStorage.setItem(LS + '-staff', JSON.stringify(staffOut())); } catch (e) { /* storage unavailable */ }
}
const isoDay = v => { const d = Shell.xlDate(v); return d && !isNaN(d) ? d.toISOString().slice(0, 10) : ''; };
const flushPersist = () => (PID && saveT ? saveNow() : saving || Promise.resolve());
// the window closing or the page changing within the save delay: send what is waiting, with keepalive so it arrives
addEventListener('pagehide', () => { if (PID && saveT) saveNow(true); });
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  {
    {
      const ok = readiness().ok;
      const body = { model: MODEL_VER, overrides: savedEntries(), staff: staffOut(), bid: ok ? nm('BidPrice') : null,
        summary: ok ? { location: str(nm('SelLoc')), 'union scaling': fmt(nm('UnionScale'), '0%'), 'face SF': Math.round(num(nm('FaceSF_Total'))), ...wallWork(), 'direct cost': Math.round(num(nm('DirectCost'))), 'gross margin': fmt(nm('GrossMarginPct'), '0.0%'),
          start: isoDay(nm('FieldStart')), finish: isoDay(nm('FieldFinish')), sov: sovLines(), scope: scopeItems() } : {} };
      saving = fetch(`/api/projects/${encodeURIComponent(PID)}/walls/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
        .then(r => { if (!r.ok) throw new Error(r.status); }).catch(() => toast('Could not save to Bidline. Is it still running?'))
        .finally(() => { saving = null; if (!saveT) Shell.saving(false); });
      return saving;
    }
  }
}

// For Bidline's proposals and billing: the schedule of values (SOV & Pay App tab, lines 9-20) and the scope checklist's
// statuses (inclusions and exclusions on the proposal)
function sovLines() {
  const si = SI['SOV & Pay App'], out = [];
  if (si === undefined) return out;
  for (let r = 9; r <= 20; r++) { const d = E.g(si, r, 2), v = E.g(si, r, 3); if (!isBlank(d) && typeof v === 'number' && Math.abs(v) >= 0.005) out.push({ desc: str(d), value: Math.round(v * 100) / 100 }); }
  return out;
}
// which wall systems and site work the job has, so a proposal names no work it does not include
function wallWork() {
  const rows = [6, 7, 8, 9, 10, 11, 12, 13].filter(r => { const t = E.g(WS, r, 4); return !isBlank(t) && t !== 'None' && num(E.g(WS, r, 5)) > 0; }), sum = c => rows.reduce((a, r) => a + num(E.g(WS, r, c)), 0);
  return { systems: [...new Set(rows.map(r => str(E.g(WS, r, 4))))], site: { clear_w: sum(12), trees: sum(13), pave_sf: sum(14), shoring_lf: sum(15) } };
}
function scopeItems() {
  const si = SI['Scope Checklist'], t = M.names.SC_Item, out = [];
  if (si === undefined) return out;
  for (let r = t ? t[1] : 22, r1 = t ? t[3] : 125; r <= r1 && out.length < 150; r++) {
    const item = E.g(si, r, 4), st = E.g(si, r, 5);
    if (!isBlank(item) && !isBlank(st)) out.push({ item: str(item), status: str(st), note: str(E.g(si, r, 8) ?? '') });
  }
  return out;
}

/* ------------------------------------------------------------ recalculation + refresh */
function recalcAll() {
  E.recalc();
  refreshHeader();
  rerender();
  persist();
}
const KIND_LABEL = { walls: 'Retaining walls', shoring: 'Shoring & excavation support', foundations: 'Foundations', slopes: 'Slopes & embankments', earthwork: 'Earthwork & dewatering' };
let KIND = 'walls';
function refreshHeader() {
  const st = readiness();
  const bid = nm('BidPrice');
  if (st.ok && baseline === null) baseline = bid;   // first complete price is the starting point for the change tag
  if (st.ok) {
    $('bidtag').textContent = money(bid);
    const d = typeof baseline === 'number' ? bid - baseline : 0;
    $('bidsub').textContent = `${fmt(nm('BidPSF'), '$#,##0')} / SF · ${str(nm('SelMktCode')) === 'LOC' ? str(nm('SelLoc')).slice(0, 2) + ' factor-based' : str(nm('SelMktCode'))}${num(nm('UnionScale')) < 0.995 ? ` · ${fmt(nm('UnionScale'), '0%')} union` : ''}` +
      (Math.abs(d) >= 0.5 ? ` · ${d > 0 ? '+' : '−'}${money(Math.abs(d))} vs start` : '');
  } else {
    $('bidtag').textContent = '—';
    $('bidsub').textContent = 'Fill in Setup to see the bid';
  }
  $('projline').textContent = [str(nm('CO_Name')), str(nm('ProjName')), str(nm('SelLoc'))].filter(Boolean).join(' · ') || 'New project';
  $('projname').textContent = str(nm('ProjName')).replace(/^SAMPLE\s*-\s*/i, 'Sample: ') || 'Retaining wall estimate';
  $('projsub').textContent = [KIND_LABEL[KIND] || 'Retaining walls', str(nm('SelLoc')).replace(/^([A-Z]{2}) \| (.*)$/, '$2, $1')].filter(Boolean).join(' · ');
}

/* ------------------------------------------------------------ screens and navigation */
function buildTabs() { /* the program's sidebar replaces the tab row */ }
const SLUGS = Object.fromEntries(SHEETS.map((s, i) => [slug(s.name), i]));
const GEO_START = { shoring: 'report/geo-earth-pressure', foundations: 'report/geo-bearing-capacity', slopes: 'report/geo-slope-stability', earthwork: 'report/geo-earthwork-and-water' };
const SCREEN_TITLE = { setup: 'Setup', dashboard: 'Bid dashboard', reports: 'Reports' };
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['walls', 'Walls read from the plans', 'walls'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['structural', 'Structural quantities', 'walls'], ['tradebid', 'Trade windows', 'bids'], ['level', 'Trade bid leveling', 'bids'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['client', 'Client package', 'bill'], ['bill', 'Proposals & billing', 'bill']];
const rep = ([name, label, icon]) => ({ id: 'report/' + slug(name), label, icon });
// the read-plans page says what it holds: walls, or the soil values and walls for the other geotechnical types
const pageLabel = t => (t === 'walls' && !['walls', 'shoring'].includes(KIND) ? 'Soil & walls read' : PAGES.find(p => p[0] === t)[1]);
// the workbook tabs the sidebar lists (the others are under Reports); every window arranges its screens by the standard
// modules (A to H), so the order here does not matter: Shell.setNav sorts them into their modules
const NAV_TABS = [['Bid Register', 'Bid register', 'bids'], ['Wall Schedule', 'Wall schedule', 'walls'], ['Scope Checklist', 'Scope checklist', 'scope'],
  ['Geotechnical Check', 'Geotechnical check', 'check'], ['Geo Earth Pressure', 'Earth pressure', 'walls'], ['Geo Bearing Capacity', 'Bearing capacity', 'geo'],
  ['Geo Slope Stability', 'Slope stability', 'geo'], ['Geo Earthwork & Water', 'Earthwork & water', 'geo'], ['Geo Stress & Settlement', 'Stress & settlement', 'geo'],
  ['Geo Soil & Exploration', 'Soil & exploration', 'geo'], ['Geo Formula Index', 'Geo formula index', 'geo'], ['Takeoff', 'Quantity takeoff', 'takeoff'],
  ['Estimate', 'Estimate', 'estimate'], ['Pavers', 'Pavers', 'walls'], ['Model Checks', 'Model checks', 'check'], ['Basis of Estimate', 'Basis of estimate', 'docs'],
  ['Market Compare', 'Market compare', 'cost'], ['Bid Summary', 'Bid summary', 'money'], ['General Conditions', 'General conditions', 'estimate'],
  ['Alternates & VE', 'Alternates & VE', 'allow'], ['Crews', 'Crews', 'company'], ['Productivity', 'Productivity', 'forecast'], ['Labor Rates', 'Labor rates', 'money'],
  ['Labor Burden', 'Labor burden', 'money'], ['Locations', 'Locations', 'geo'], ['Equipment', 'Equipment', 'procure'], ['Materials', 'Materials', 'procure'],
  ['PW Compliance', 'Prevailing wage compliance', 'review'], ['Build Plan & Procurement', 'Build plan & procurement', 'procure'],
  ['Schedule & Cash', 'Schedule & cash', 'schedule'], ['Risk & Contingency', 'Risk & contingency', 'risk'], ['Change Orders', 'Change orders', 'cos'],
  ['SOV & Pay App', 'SOV & pay app', 'bill'], ['Job Cost & WIP', 'Job cost & WIP', 'cost'], ['Profitability', 'Profitability', 'profit'],
  ['Company Profile', 'Company profile', 'company']];
function buildNav() {
  const has = x => x[0] in SI;
  Shell.setNav([
    { title: 'Bid', items: [{ id: 'setup', label: 'Setup', icon: 'setup' }, { id: 'dashboard', label: 'Bid dashboard', icon: 'dashboard' }].concat(NAV_TABS.filter(has).map(rep)) },
    { title: 'Detail', items: [{ id: 'reports', label: 'Reports (all tabs)', icon: 'reports' }] },
    Shell.controlsNav(PID),
    PID ? { title: 'Project', items: PAGES.map(([t, , i]) => ({ id: 'page/' + t, label: pageLabel(t), icon: i })) } : null,
  ], 'walls');
}
// a plan reading made on the Plans & uploads page is offered once, when you come back from the page to the estimate
let seenReading = null;
async function offerNewReading() {
  if (!PID) return;
  try {
    const R = (await loadBidline()).reading;
    if (R && (R.walls || []).length && (R.read_at || '') !== seenReading) { seenReading = R.read_at || ''; openReading({ ...R, source: 'Bidline Offline' }); }
  } catch (e) { /* Bidline did not answer; the More menu still has Read plans */ }
}
function route(id) {
  const i = id.indexOf('/'), base = i < 0 ? id : id.slice(0, i), arg = i < 0 ? '' : id.slice(i + 1);
  closeEditor(false);
  if (view.startsWith('page/') && base !== 'page') offerNewReading();
  const tab = arg.split('/')[0];   // a page, or a place inside it (page/docs/divs/32)
  if (base === 'ctl' && Shell.controlsRoute(id, PID, flushPersist)) { view = id; return; }   // project controls, in this window
  if (base === 'page' && PID && PAGES.some(p => p[0] === tab)) {
    view = id; Shell.setTitle(pageLabel(tab));
    flushPersist().then(() => Shell.showFrame(`/?embed=1#p/${encodeURIComponent(PID)}/${arg}`));
    return;
  }
  if (base === 'report' && arg in SLUGS) {
    view = id; Shell.screen('report'); renderSheet(SLUGS[arg]); Shell.setTitle(SHEETS[SLUGS[arg]].name); window.scrollTo(0, 0);
    return;
  }
  if (base === 'overview') { Shell.go(readiness().ok ? 'dashboard' : 'setup'); return; }
  if (!(base in SCREEN_TITLE)) { Shell.go(base in SLUGS ? 'report/' + base : 'setup'); return; }   // an old link to a tab opens its report
  view = base; Shell.setTitle(SCREEN_TITLE[base]); rerender(); window.scrollTo(0, 0);
}
function rerender() {
  if (view.startsWith('page/')) return;
  if (view.startsWith('report/')) { updateSheet(); return; }
  const el = Shell.screen(view);
  const ae = document.activeElement, focusK = ae && ae.dataset && ae.dataset.k;
  if (view === 'setup') renderSetup(el); else if (view === 'dashboard') renderDash(el); else renderReports(el);
  if (focusK) { const f = el.querySelector(`[data-k="${focusK}"]`); if (f) f.focus(); }
}
// an internal jump: 'overview' is the bid, a tab's slug is its report
function go(v) { if (v === 'overview') Shell.go(readiness().ok ? 'dashboard' : 'setup'); else if (v in SLUGS) Shell.go('report/' + v); else Shell.go(v); }   // a tab's slug always means its report

/* ------------------------------------------------------------ overview */
const PROJ_FIELDS = [
  ['CO_Name', 'Your company (full details on the Company Profile tab)', 'text', true, true],
  ['ProjName', 'Project', 'text', true], ['ClientName', 'Bid to (owner or GC)', 'text'], ['PreparedBy', 'Prepared by', 'text'],
  ['SelLoc', 'Project location', 'location', true], ['UnionScale', 'Union scaling (0% market, 100% union)', 'pct', false, true], ['OwnerType', 'Owner type', 'select'], ['BidDate', 'Bid date', 'date'],
  ['AwardDate', 'Award / notice to proceed', 'date'], ['StartDate', 'Field start', 'date'],
  ['ContLevel', 'Contingency confidence', 'select'], ['InclFinance', 'Include financing cost?', 'select'],
  ['OH_Pct', 'Home-office overhead %', 'pct'], ['Profit_Pct', 'Profit %', 'pct'],
];
const WS = SI['Wall Schedule'];
const WALL_ROWS = [6, 7, 8, 9, 10, 11, 12, 13];
const LAGGINGS = ['Precast', 'Timber', 'Timber + precast face'];   // Lists!D5:D8 without n/a
const LANDING = [];   // inputs that start blank
const SAMPLE = new Map();   // their values in the sample project, for "Load the sample project"
// An unused wall's type is "None" in the workbook. Its site items (clearing, trees, paving, shoring) are 0, as on the
// workbook's spare rows: a blank shoring length would count as the full wall length, since Excel's MIN skips blanks.
const blankOf = k => { if (Math.floor(k / 10000000) !== WS) return null; const c = k % 1000; return c === 4 ? 'None' : c >= 12 && c <= 15 ? 0 : null; };
const WALL_COLS = [['C', 'Location', 'text', 120], ['D', 'Type', 'wtype', 150], ['E', 'Length LF', 'num', 70], ['F', 'Avg ht', 'num', 58],
  ['G', 'Max ht', 'num', 58], ['H', 'Cut/fill', 'select', 70], ['I', 'Difficulty', 'num', 64, 'placeholder="1.00"'], ['J', 'Lagging', 'select', 124], ['P', 'Rail zone', 'select', 64], ['R', 'Sheet buried', 'num', 58, 'placeholder="est."'], ['S', 'Agency wall', 'select', 64]];
// column S: Yes prices a soldier pile wall as a highway agency specifies it (design, galvanized piles, studs, stone, face cut, heavier piles when tall)
// column R: how deep a sheet pile wall goes below the ground in front of it; blank = the Takeoff rule, 1.5 x the exposed height
function setupLanding() {
  for (const [n, , , , keep] of PROJ_FIELDS) if (!keep) LANDING.push(E.nameKey(n));
  for (const r of WALL_ROWS) for (let c = 3; c <= 17; c++) { const k = KEY(WS, r, c); if (INPUTS.has(k)) LANDING.push(k); }
  for (const k of LANDING) { SAMPLE.set(k, E.base.has(k) ? E.base.get(k) : null); E.setBase(k, blankOf(k)); }
}
const num = v => (typeof v === 'number' && isFinite(v) ? v : 0);
const noWalls = () => WALL_ROWS.every(r => { const t = E.g(WS, r, 4); return isBlank(t) || t === 'None'; });
// walls read from this project's plans that are not in the estimate yet: a window closed too early must not lose them
const wallsWaiting = () => (BL && BL.reading && (BL.reading.walls || []).length && noWalls() ? BL.reading.walls.length : 0);
function readiness() {
  const miss = [];
  for (const [n, label] of [['SelLoc', 'Project location'], ['ContLevel', 'Contingency confidence'], ['BidDate', 'Bid date'], ['AwardDate', 'Award / notice to proceed'], ['StartDate', 'Field start'], ['OH_Pct', 'Home-office overhead %'], ['Profit_Pct', 'Profit %']])
    if (isBlank(E.vals.get(E.nameKey(n)))) miss.push(label);
  let walls = 0;
  for (const r of WALL_ROWS) {
    const t = E.g(WS, r, 4);
    if (isBlank(t) || t === 'None') continue;
    walls++;
    const gaps = [];
    if (!(num(E.g(WS, r, 5)) > 0)) gaps.push('length');
    if (!(num(E.g(WS, r, 6)) > 0)) gaps.push('average height');
    if (!(num(E.g(WS, r, 7)) > 0)) gaps.push('max height');
    if (isBlank(E.g(WS, r, 8))) gaps.push('cut or fill');
    if (!(num(E.g(WS, r, 9)) > 0)) gaps.push('difficulty factor');
    if (t === 'Soldier Pile & Lagging' && !LAGGINGS.includes(E.g(WS, r, 10))) gaps.push('lagging type');
    if (gaps.length) miss.push(`${E.g(WS, r, 2) || 'Wall'}: ${gaps.join(', ')}`);
  }
  if (!walls) miss.push('At least one wall: pick a type, then enter its length and heights');
  const bid = nm('BidPrice');
  const ok = !miss.length && typeof bid === 'number' && isFinite(bid) && bid > 0;
  if (!miss.length && !ok) miss.push('The bid did not compute. Open Model Checks to see why.');
  return { ok, miss };
}
function inputFor(k, kind, label, attrs = '') {
  const v = E.vals.get(k) ?? null;
  const [si, r, c] = [Math.floor(k / 10000000), Math.floor(k / 1000) % 10000, k % 1000];
  if (kind === 'select' || kind === 'wtype') {
    const src = dvIndex.get(k); let opts = src ? options(src) : [];
    const cur = kind === 'wtype' && v === 'None' ? null : v;
    if (kind === 'wtype') opts = opts.filter(o => o !== 'None');
    if (cur !== null && !opts.includes(cur)) opts.unshift(cur);
    return `<select data-k="${k}" data-kind="${kind}" aria-label="${esc(label)}" ${attrs}><option value=""${cur === null ? ' selected' : ''}></option>${opts.map(o => `<option${o === cur ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select>`;
  }
  if (kind === 'location') {
    if (!$('loclist')) { const dl = document.createElement('datalist'); dl.id = 'loclist'; dl.innerHTML = locOptions().map(o => `<option value="${esc(o)}">`).join(''); document.body.appendChild(dl); }
    return `<input list="loclist" data-k="${k}" data-kind="location" value="${esc(v ?? '')}" placeholder="Type a city or state, e.g. Houston or NJ" autocomplete="off" aria-label="${esc(label)}" ${attrs}>`;
  }
  if (kind === 'date') {
    const s = typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : '';
    return `<input type="date" data-k="${k}" data-kind="date" value="${s}" aria-label="${esc(label)}" ${attrs}>`;
  }
  if (kind === 'pct') return `<input inputmode="decimal" data-k="${k}" data-kind="pct" value="${typeof v === 'number' ? +(v * 100).toFixed(4) : ''}" aria-label="${esc(label)}" ${attrs}>`;
  if (kind === 'num') return `<input inputmode="decimal" data-k="${k}" data-kind="num" value="${v ?? ''}" aria-label="${esc(label)}" ${attrs}>`;
  return `<input data-k="${k}" data-kind="text" value="${esc(v ?? '')}" aria-label="${esc(label)}" ${attrs}>`;
}
function renderSetup(el) {
  const ws = WS;
  const st = readiness();
  const touched = LANDING.some(k => (E.vals.has(k) ? E.vals.get(k) : null) !== blankOf(k));
  const proj = PROJ_FIELDS.map(([n, label, kind, wide]) => `<label class="fld${wide ? ' wide' : ''}">${esc(label)}${inputFor(E.nameKey(n), kind, label)}</label>`).join('');
  const walls = [];
  for (let r = 6; r <= 13; r++) {
    const id = E.g(ws, r, 2);
    walls.push(`<tr><td class="id">${esc(str(id))}</td>${WALL_COLS.map(([col, label, kind, w, attrs]) => {
      const [, c] = parseA1(col + r); const k = KEY(ws, r, c);
      return `<td style="min-width:${w}px">${INPUTS.has(k) ? inputFor(k, kind, `${id} ${label}`, attrs || '') : esc(fmt(E.g(ws, r, c), nfOf(ws, r, c)))}</td>`;
    }).join('')}<td style="text-align:right;white-space:nowrap">${esc(fmt(num(E.g(ws, r, 11)), '#,##0;(#,##0);"-"'))}</td></tr>`);
  }
  el.innerHTML = Shell.head('Setup', 'The project and its walls. Fill these in first: the bid, the reports and every export follow. Every other input (rates, crews, productivity, materials, risk) is on its report.') +
    `<div class="grid g-7-5"><div style="display:grid;gap:16px;align-content:start">
      <div class="card"><h2>Project</h2><div class="fields" style="margin-top:12px">${proj}</div>
        ${st.ok || touched ? `<div class="row" style="justify-content:flex-start;margin-top:14px">
          ${st.ok ? '<button class="btn ghost" type="button" data-act="sample">Load the sample project</button>' : ''}
          <button class="btn ghost" type="button" data-act="blank">Start a blank project</button></div>` : ''}</div>
    </div>
    ${st.ok ? `<div style="display:grid;gap:16px;align-content:start"><div class="card"><div class="hero"><div><div class="sub">Bid price, ${esc(str(nm('SelLoc')))}</div><div class="big">${esc(money(nm('BidPrice')))}</div>
        <div class="sub">${esc(fmt(nm('BidPSF'), '$#,##0'))} per SF of face · gross margin ${esc(fmt(nm('GrossMarginPct'), '0.0%'))}</div></div></div>
        <a class="sh-btn primary" href="#dashboard">Open the bid dashboard</a></div>
        <div class="card"><h2>Job staff</h2><p class="note" style="margin:8px 0 12px">${esc(staffWords().long)}</p>
          <button class="btn ghost" type="button" data-act="staff">${esc(staffWords().button)}</button></div></div>` : emptyHTML(st.miss)}
      <div class="card" style="grid-column:1/-1"><h2>Walls</h2><div class="scroll" style="margin-top:10px"><table class="walls"><thead><tr><th>Wall</th>${WALL_COLS.map(w => `<th>${esc(w[1])}</th>`).join('')}<th style="text-align:right">Face SF</th></tr></thead><tbody>${walls.join('')}</tbody></table></div>
        <p class="note" style="margin:10px 0 0">Pick a type, then enter the length and heights. Difficulty fills in as 1.00 (a typical site) when you pick a type. Site items (clearing, trees, paving, shoring) are on the <a href="#report/wall-schedule">Wall Schedule</a> report.</p></div></div>`;
}
// the project manager, superintendent, engineer, safety visits and pickups on the General Conditions report
function staffWords() {
  const s = WallStaff.share(E), c = WallStaff.crew(E), pct = Math.round(s * 100), men = c < 10 ? c.toFixed(1) : String(Math.round(c));
  const hand = Object.keys(STAFF.hand).length, own = hand ? ` ${hand === 1 ? 'One staff figure you typed stays' : `${hand} staff figures you typed stay`} as typed.` : '';
  if (!STAFF.on) return { short: 'Staff of a large job', button: 'Size the staff to the job', long: `This estimate carries the staff of a large job. About ${men} people work on this one on average, ${s < 1 ? `so ${pct}% of that staff would do` : 'so the staff would stay the same'}.${own}` };
  return { short: s < 1 ? `Staff sized to the job: ${pct}%` : 'Full staff', button: 'Use the staff of a large job',
    long: (s < 1 ? `Sized to the job: about ${men} people work on it on average, so it carries ${pct}% of the staff of a large job, as if the staff also ran other jobs. Pickups shrink less. To change one line, type it on the General Conditions report.`
      : `Full staff: about ${men} people work on this job on average, which keeps a superintendent busy full time.`) + own };
}
function switchStaff() {
  const was = num(nm('BidPrice'));
  STAFF.on = !STAFF.on; recalcAll();
  toast(`${STAFF.on ? 'Staff sized to the job' : 'Back to the staff of a large job'}: the bid went from ${money(was)} to ${money(num(nm('BidPrice')))}.`, 8000);
}
function renderDash(el) {
  const st = readiness();
  el.innerHTML = Shell.head('Bid dashboard', st.ok ? esc([str(nm('ProjName')), str(nm('ClientName')) && 'bid to ' + str(nm('ClientName')), str(nm('SelLoc'))].filter(Boolean).join(' · ')) : 'The bid appears once Setup is filled in.') +
    (st.ok ? resultsHTML() : `<div class="grid g2">${emptyHTML(st.miss)}</div>`);
}
let repQuery = '';
function renderReports(el) {
  const listed = new Set(GROUPS.flatMap(g => g[1])), other = SHEETS.map(s => s.name).filter(n => !listed.has(n));
  const groups = other.length ? GROUPS.concat([['Other', other]]) : GROUPS, q = repQuery.trim().toLowerCase();
  const html = groups.map(([g, list]) => {
    const items = list.filter(n => n in SI && (!q || n.toLowerCase().includes(q) || descOf(n).toLowerCase().includes(q)));
    return items.length ? `<div class="rep-group">${esc(g)}</div><div class="rep-list">${items.map(n => `<a class="rep" href="#report/${esc(slug(n))}"><b>${esc(n)}</b><span>${esc(descOf(n) || ' ')}</span></a>`).join('')}</div>` : '';
  }).join('');
  el.innerHTML = Shell.head('Reports', 'Every tab of the retaining wall workbook, laid out as a report: blue inputs, black calculations, green figures pulled from another tab.',
    `<input class="sh-search" id="repq" type="search" placeholder="Find a report" value="${esc(repQuery)}" aria-label="Find a report">`) + (html || '<p class="sh-empty">No report matches.</p>');
  const qi = el.querySelector('#repq');
  qi.addEventListener('input', () => { repQuery = qi.value; const p = qi.selectionStart; rerender(); const n = $('repq'); n.focus(); n.setSelectionRange(p, p); });
}

/* ------------------------------------------------------------ the export brief: one summary of the bid for both PowerPoint decks */
function brief() {
  const bs = SI['Bid Summary'], r0 = findRow(bs, 2, /^Wall$/, 40) + 1;
  const walls = [];
  for (let r = r0; r < r0 + 8; r++) { const p = E.g(bs, r, 8); if (typeof p === 'number' && p > 0) walls.push({ name: `${String(E.g(bs, r, 2)).replace(/\s+/g, ' ')} · ${str(E.g(bs, r, 3))}`, amount: p }); }
  if (num(nm('PV_Price')) > 0) walls.push({ name: `Pavers, ${fmt(nm('PV_SF_Total'), '#,##0')} SF`, amount: num(nm('PV_Price')) });
  const sc = scopeItems();
  const pick = re => sc.filter(x => re.test(x.status));
  const jc = SI['Job Cost & WIP'], co = SI['Change Orders'], sov = SI['SOV & Pay App'];
  const jrow = jc === undefined ? 0 : findRow(jc, 2, /^Total job$/, 5);
  const jrows = []; if (jc !== undefined) for (let r = 6; r < (jrow || 20); r++) { const n = str(E.g(jc, r, 2)); if (n) jrows.push(r); }
  const sovTot = sov === undefined ? 0 : findRow(sov, 2, /^Totals$/, 8);
  const g = (si, r, c) => num(E.g(si, r, c));
  const loc = str(nm('SelLoc')).replace(/^([A-Z]{2}) \| (.*)$/, '$2, $1');
  return {
    kind: KIND_LABEL[KIND] || 'Retaining walls',
    project: { name: str(nm('ProjName')).replace(/^SAMPLE\s*-\s*/i, '') || 'Retaining wall project', location: loc, client: str(nm('ClientName')), preparedBy: str(nm('CO_Name')) || str(nm('PreparedBy')),
      start: nm('FieldStart'), finish: nm('FieldFinish'), date: new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }), delivery: str(nm('RateBasis')) },
    total: num(nm('BidPrice')), totalLabel: 'Bid price',
    metrics: [{ label: 'Face area', value: fmt(nm('FaceSF_Total'), '#,##0') + ' SF' }, { label: 'Price per SF of face', value: fmt(nm('BidPSF'), '$#,##0') }, { label: 'Price per LF', value: fmt(nm('BidPLF'), '$#,##0') },
      { label: 'In the field', value: fmt(nm('ProjDurWeeks'), '0') + ' weeks' }, { label: 'Field man-hours', value: fmt(nm('TotalMH'), '#,##0') }],
    description: `${walls.filter(w => !/^Pavers/.test(w.name)).length} retaining walls priced on ${str(nm('RateBasis')) || 'union rates'} at ${loc}, union scaling ${fmt(nm('UnionScale'), '0%')}. ${str(nm('ContLevel')) ? 'Contingency at the ' + str(nm('ContLevel')).toLowerCase() + ' confidence level. ' : ''}Field work ${fmt(nm('FieldStart'), 'mmm d, yyyy')} to ${fmt(nm('FieldFinish'), 'mmm d, yyyy')}.`,
    sections: walls,
    scope: { inclusions: pick(/^Included/i).map(x => x.item), exclusions: pick(/^(Excluded|By others|Owner)/i).map(x => x.item + (/others/i.test(x.status) ? ' (by others)' : /owner/i.test(x.status) ? ' (by the owner)' : '')),
      clarifications: pick(/^(Verify|Unit price|Alternate)/i).map(x => `${x.item} (${x.status.toLowerCase()})`) },
    allowances: [], alternates: [],
    schedule: [{ name: 'Bid', start: nm('BidDate'), finish: nm('BidDate'), milestone: true }, { name: 'Award / notice to proceed', start: nm('AwardDate'), finish: nm('AwardDate'), milestone: true },
      { name: 'Field work', start: nm('FieldStart'), finish: nm('FieldFinish'), phase: true }].filter(x => typeof x.finish === 'number'),
    team: { company: str(nm('CO_Name')), contact: str(nm('PreparedBy')) },
    validity: 'Pricing is valid for 30 days and assumes the walls, quantities and scope shown.',
    status: jc === undefined ? {} : {
      dataDate: W.toSerial(Date.now()), percentComplete: sovTot ? g(sov, sovTot, 9) / (g(sov, sovTot, 3) || 1) : null,
      evm: jrow ? { bac: g(jc, jrow, 5), ev: g(jc, jrow, 9), ac: g(jc, jrow, 7), cpi: g(jc, jrow, 10), eac: g(jc, jrow, 11), vac: g(jc, jrow, 12) } : {},
      costReport: jrows.map(r => ({ name: str(E.g(jc, r, 2)), budget: g(jc, r, 5), committed: g(jc, r, 6), actual: g(jc, r, 7), forecast: g(jc, r, 11), variance: g(jc, r, 12) })),
      cos: co === undefined ? [] : [13, 14, 15, 16, 17, 18, 19, 20].filter(r => str(E.g(co, r, 3))).map(r => ({ no: str(E.g(co, r, 2)), desc: str(E.g(co, r, 3)), amount: g(co, r, 17), status: str(E.g(co, r, 5)) })),
      coTotals: { approved: num(nm('CO_ApprovedTotal')), pending: num(nm('CO_PendingTotal')) },
      contingency: jrow ? (() => { const cr = findRow(jc, 2, /^Contingency \(unallocated\)$/, 6); return cr ? { budget: g(jc, cr, 3), drawn: g(jc, cr, 3) - g(jc, cr, 5), remaining: g(jc, cr, 5) } : undefined; })() : undefined,
    },
  };
}

/* ------------------------------------------------------------ export and more menus */
const fileBase = () => (str(nm('ProjName')).replace(/^SAMPLE\s*-\s*/i, '').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Retaining wall bid');
async function buildDeck(which) {
  const st = readiness();
  if (!st.ok) { toast(`Fill in Setup first. Still needed: ${st.miss.slice(0, 3).join('; ')}${st.miss.length > 3 ? '; and more' : ''}.`, 8000); Shell.go('setup'); return; }
  toast(which === 'status' ? 'Building the monthly status deck…' : 'Building the proposal deck…', 20000);
  try {
    const blob = await (which === 'status' ? BidDeck.status(brief()) : BidDeck.proposal(brief()));
    const name = `${fileBase()} - ${which === 'status' ? 'monthly status' : 'proposal'}.pptx`;
    Shell.saveBlob(name, blob);
    toast(`Saved ${name}.`, 6000);
  } catch (e) { toast('The PowerPoint could not be built: ' + e.message, 8000); }
}
async function serverFile(path, name) {
  if (!PID) { toast('Open this estimate from a Bidline project to make its PDFs and QuickBooks files.'); return; }
  if (!readiness().ok) { toast('Fill in Setup first: the documents need a complete bid.', 7000); Shell.go('setup'); return; }
  toast('Making ' + name + '…', 20000);
  try { await flushPersist(); await Shell.download(`/api/projects/${encodeURIComponent(PID)}/${path}`, name); toast('Saved ' + name + '.', 5000); }
  catch (e) { toast(e.message, 9000); }
}
function exportItems() {
  const need = !PID ? 'Open this estimate from a Bidline project to make it.' : '';
  return [
    { h: 'Excel' }, { icon: 'xls', label: 'Excel workbook', sub: 'The wall workbook with your inputs, recalculated in Excel', action: () => $('btnSave').click() },
    { h: 'PDF' },
    { icon: 'pdf', label: 'Bid submission package', sub: 'Cover sheet, bid form, proposal letter and estimate summary in one PDF', action: () => serverFile('billing/bid_package.pdf', `${fileBase()} - bid package.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Bid form', sub: 'Base bid in figures and words, alternates, allowances, addenda, signature', action: () => serverFile('billing/bid_form.pdf', `${fileBase()} - bid form.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Proposal letter', action: () => serverFile('billing/proposal.pdf', `${fileBase()} - proposal.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Client estimate summary', action: () => serverFile('billing/estimate.pdf', `${fileBase()} - estimate summary.pdf`), disabled: !PID, why: need },
    { h: 'PowerPoint' }, { icon: 'ppt', label: 'Client proposal deck', sub: 'Project, price by wall, scope, schedule', action: () => buildDeck('proposal') },
    { icon: 'ppt', label: 'Monthly owner status deck', sub: 'Job cost, earned value, change orders', action: () => buildDeck('status') },
    { icon: 'ppt', label: 'Detailed wall bid deck…', sub: 'Pick sections: prices, profitability, labor, risk, schedule, cash', action: () => $('btnPpt').click() },
    { h: 'QuickBooks' },
    { icon: 'qb', label: 'Customer and products (QuickBooks Online)', sub: 'Two CSV files to import before the first invoice', action: async () => { await serverFile('qb/customers.csv', 'customers.csv'); await serverFile('qb/items.csv', 'products and services.csv'); }, disabled: !PID, why: need },
    { icon: 'qb', label: 'Invoices (QuickBooks Online)', sub: 'One invoice per pay application, net of retainage (CSV)', action: () => serverFile('qb/invoices.csv', `${fileBase()} - QBO invoices.csv`), disabled: !PID, why: need },
    { icon: 'qb', label: 'QuickBooks Desktop file', sub: 'Customer, items, the estimate and the invoices in one IIF import', action: () => serverFile('qb/quickbooks.iif', `${fileBase()} - QuickBooks Desktop.iif`), disabled: !PID, why: need },
    { icon: 'qb', label: 'Pay applications…', sub: 'Make a pay application or pick which ones to export, on Proposals & billing', action: () => Shell.go('page/bill'), disabled: !PID, why: need },
  ];
}
function moreItems() {
  return [
    PID ? { icon: 'plan', label: 'Read plans from Bidline', sub: 'The walls and soil values read from this project\'s drawings', action: () => $('btnRead').click() } : null,
    PID ? { icon: 'cos', label: 'Bidline changes into the PCO log', sub: 'Addenda, change orders and RFI cost impacts', action: () => $('btnChanges').click() } : null,
    { icon: 'undo', label: 'Undo last change', sub: 'Ctrl+Z', action: undo, disabled: !undoStack.length, why: 'Nothing to undo.' },
    { icon: 'upload', label: 'Open an Excel workbook…', sub: 'Read the inputs, labels and figures of a saved copy of this workbook', action: () => $('btnOpen').click() },
    { icon: 'walls', label: 'Load the sample project', sub: 'Six walls in North New Jersey', action: () => { const b = document.createElement('button'); b.dataset.act = 'sample'; b.hidden = true; document.body.appendChild(b); b.click(); b.remove(); } },
    { icon: 'trash', label: 'Wipe the model…', sub: 'Clear this project and start over', action: () => $('btnWipe').click() },
    { sep: true }, { icon: 'home', label: 'All projects', href: '/' },
  ].filter(Boolean);
}

const isSample = () => LANDING.every(k => (E.vals.has(k) ? E.vals.get(k) : null) === SAMPLE.get(k));
// the overhead, profit, confidence and dates most bids start from, put only where nothing has been entered yet
function fillUsual() {
  const serial = d => Math.round(Date.UTC(d.getFullYear(), d.getMonth(), d.getDate()) / 864e5) + 25569;
  const val = n => E.vals.get(E.nameKey(n)), put = (n, v) => { if (isBlank(val(n))) E.setInput(E.nameKey(n), v); };
  const now = serial(new Date());
  put('ContLevel', SAMPLE.get(E.nameKey('ContLevel'))); put('OH_Pct', SAMPLE.get(E.nameKey('OH_Pct'))); put('Profit_Pct', SAMPLE.get(E.nameKey('Profit_Pct')));
  put('StartDate', now + 90);
  const start = Math.max(num(val('StartDate')), now + 2);
  put('BidDate', Math.min(now + 14, now + Math.floor((start - now) / 3)));
  put('AwardDate', Math.min(num(val('BidDate')) + 28, Math.max(num(val('BidDate')), start - 7)));
}
function emptyHTML(miss) {
  const mine = LANDING.some(k => (E.vals.has(k) ? E.vals.get(k) : null) !== blankOf(k));    // work already entered: the sample would replace it
  return `<div style="display:grid;gap:18px;align-content:start">
      <div class="card"><h2>Fill in the project to see the bid</h2>
        <p class="note" style="margin:6px 0 0">The bid, the cost breakdown and the model checks appear once these are filled in:</p>
        <ul class="todo">${miss.map(m => `<li>${esc(m)}</li>`).join('')}</ul>
        <div class="row" style="justify-content:flex-start;margin-top:16px">
          ${wallsWaiting() ? `<button class="btn solid" type="button" data-act="readwalls">Use the ${wallsWaiting() === 1 ? 'wall' : wallsWaiting() + ' walls'} read from your plans</button>` : ''}
          ${mine ? '<button class="btn solid" type="button" data-act="usual">Fill in usual starting values</button>' : '<button class="btn solid" type="button" data-act="sample">Load the sample project</button>'}
        </div>
        <p class="note" style="margin:8px 0 0">${mine ? 'Fills only what is still blank: 80% contingency confidence, 9% home-office overhead, 8% profit, and a bid date and award date before the field start. They are starting points, so change them to yours.' : 'The sample is a six-wall park-and-ride job priced in North New Jersey.'}</p>
      </div>
    </div>`;
}
function resultsHTML() {
  const ws = WS, bs = SI['Bid Summary'];
  // price by wall (Bid Summary section C)
  const r0 = findRow(bs, 2, /^Wall$/, 40) + 1;
  const pw = [];
  for (let r = r0; r < r0 + 8; r++) { const p = E.g(bs, r, 8); if (typeof p === 'number' && p > 0) pw.push([E.g(bs, r, 2), E.g(bs, r, 3), p, E.g(bs, r, 9)]); }
  if (num(nm('PV_Price')) > 0) pw.push([`Pavers, ${fmt(nm('PV_SF_Total'), '#,##0')} SF`, `${nm('PV_Areas')} area${nm('PV_Areas') === 1 ? '' : 's'} · per SF of pavers`, nm('PV_Price'), nm('PV_Price') / nm('PV_SF_Total')]);
  const pmax = Math.max(...pw.map(x => x[2]), 1);
  // unit prices by system (section D)
  const u0 = findRow(bs, 2, /^Wall system$/, 50) + 1;
  const ups = [];
  for (let r = u0; r < u0 + 6; r++) { const v = E.g(bs, r, 5); if (typeof v === 'number' && v > 0) ups.push([E.g(bs, r, 2), v]); }
  const umax = Math.max(...ups.map(x => x[1]), 1);
  // where the money goes
  const parts = [['Labor', nm('DirLab'), '#2475CB'], ['Materials', nm('DirMat'), '#8CC2F2'], ['Equipment', nm('DirEq'), '#1B3A4B'], ['Subcontracts', nm('DirSub'), '#5E6B76'],
    ['General conditions & tools', nm('GC_Total') + nm('SmallToolsAmt'), '#AEB9C3'], ['Contingency', nm('Contingency'), '#EDA100'],
    ['Overhead & profit', nm('OH_Amt') + nm('Profit_Amt'), '#EB6834'], ['Insurance, bond, tax, financing', nm('GL_Amt') + nm('Bond_Amt') + nm('GRT_Amt') + nm('FinanceAdd'), '#C8CFD6']];
  const bid = nm('BidPrice');
  // markets
  const mc = SI['Market Compare'];
  const mrow = findRow(mc, 2, /^Bid price/i, 17);
  const mk = [];
  if (mrow) for (let c = 4; c <= 9; c++) { const v = E.g(mc, mrow, c); if (typeof v === 'number') mk.push([E.g(mc, 5, c), E.g(mc, 6, c), v]); }
  const mmax = Math.max(...mk.map(x => x[2]), 1);
  // checks
  const ck = SI['Model Checks'];
  const warn = [];
  for (let r = 5; r <= 40; r++) { const s = E.g(ck, r, 5); if (s === 'CHECK' || s === 'FAIL') warn.push([E.g(ck, r, 3), s, E.g(ck, r, 4)]); }
  const start = nm('FieldStart'), fin = nm('FieldFinish');
  return `    <div style="display:grid;gap:18px">
      <div class="card">
        <div class="hero"><div><div class="sub">Bid price, ${esc(str(nm('SelLoc')))}</div><div class="big">${esc(money(bid))}</div>
          <div class="sub">${esc(str(nm('RateBasis')))} · union scaling ${esc(fmt(nm('UnionScale'), '0%'))}</div></div>
          <div class="sub">Rounded ${esc(money(nm('BidRounded')))}<br>${esc(fmt(nm('BidPSF'), '$#,##0'))} per SF of face · ${esc(fmt(nm('BidPLF'), '$#,##0'))} per LF${num(nm('PV_Price')) > 0 ? ' (walls; pavers left out)' : ''}</div></div>
        <div class="kpis">
          <div class="kpi"><span>Gross margin</span><b>${esc(fmt(nm('GrossMarginPct'), '0.0%'))}</b></div>
          <div class="kpi"><span>Direct cost</span><b>${esc(money(nm('DirectCost')))}</b></div>
          <div class="kpi"><span>Contingency (${esc(str(nm('ContLevel')))})</span><b>${esc(money(nm('Contingency')))}</b></div>
          <div class="kpi"><span>Field man-hours</span><b>${esc(fmt(nm('TotalMH'), '#,##0'))}</b></div>
          <div class="kpi"><span>In the field</span><b>${esc(fmt(nm('ProjDurWeeks'), '0'))} weeks</b><span>${esc(fmt(start, 'mmm d'))} – ${esc(fmt(fin, 'mmm d, yyyy'))}</span></div>
          <div class="kpi"><span>Peak working capital</span><b>${esc(money(nm('PeakCash')))}</b></div>
        </div>
      </div>
      <div class="card"><h2>Where the bid goes</h2>
        <div class="seg" role="img" aria-label="Bid split by cost type">${parts.map(p => `<div style="width:${(p[1] / bid * 100).toFixed(2)}%;background:${p[2]}" title="${esc(p[0])}: ${esc(money(p[1]))}"></div>`).join('')}</div>
        <div class="stack-legend">${parts.map(p => `<span><i style="background:${p[2]}"></i>${esc(p[0])} ${esc(money(p[1]))}</span>`).join('')}</div>
        <h3>Price by wall${num(nm('PV_Price')) > 0 ? ' and pavers' : ''}</h3>
        <div class="bars">${pw.map(([w, t, p, psf]) => `<div class="bar-row"><span>${esc(String(w).replace(/\s+/g, ' '))}<br><span class="note">${esc(t)}</span></span><div class="bar-track"><div class="bar-fill" style="width:${(p / pmax * 100).toFixed(1)}%"></div></div><span class="v">${esc(money(p))}<br><span class="note">${esc(fmt(psf, '$#,##0'))}/SF</span></span></div>`).join('')}</div>
        <h3>All-in price per SF of face, by system</h3>
        <div class="bars">${ups.map(([s, v]) => `<div class="bar-row"><span>${esc(s)}</span><div class="bar-track"><div class="bar-fill" style="width:${(v / umax * 100).toFixed(1)}%;background:var(--pri)"></div></div><span class="v">${esc(fmt(v, '$#,##0'))}</span></div>`).join('')}</div>
        ${mk.length ? `<h3>Same walls in every union market${str(nm('SelMktCode')) === 'LOC' ? ' and this location' : ' and ' + esc(str(nm('MC_CompareLoc')).replace(/^[A-Z]{2} \| /, ''))}</h3><div class="bars">${mk.map(([n, code, v]) => `<div class="bar-row"><span>${esc(n)}</span><div class="bar-track"><div class="bar-fill" style="width:${(v / mmax * 100).toFixed(1)}%;background:${code === nm('SelMktCode') ? 'var(--pri2)' : 'var(--pri)'}"></div></div><span class="v">${esc(money(v))}</span></div>`).join('')}</div>` : ''}
      </div>
      ${profitHTML()}
      <div class="card"><h2>Model checks</h2>
        <div class="checks"><span class="pill ${nm('Checks_Status') === 'PASS' ? 'pass' : 'fail'}">${esc(nm('Checks_Pass'))} of ${esc(nm('Checks_Count'))} pass</span>${warn.map(w => `<span class="pill ${w[1] === 'FAIL' ? 'fail' : 'check'}">${esc(w[1])}: ${esc(w[0])} (${esc(fmt(w[2], '#,##0'))})</span>`).join('')}</div>
        <div class="row" style="justify-content:flex-start;margin-top:14px">
          <button class="btn solid" type="button" data-go="model-checks">Open Model Checks</button>
        </div>
      </div>
    </div>`;
}
// what the job earns and how much can go wrong (Profitability tab)
function profitHTML() {
  const pf = SI['Profitability'], t = M.names.PL_TornadoTop;
  if (pf === undefined || !t) return '';
  const tor = [];
  for (let i = 0; i < 7; i++) { const r = t[1] + i, d = E.g(pf, r, 2); if (d) tor.push([d, num(E.g(pf, r, 3)), num(E.g(pf, r, 4))]); }
  const mx = Math.max(...tor.map(x => Math.max(Math.abs(x[1]), Math.abs(x[2]))), 1);
  const irr = nm('PL_IRR_OH');
  const k = (label, val, sub) => `<div class="kpi"><span>${esc(label)}</span><b>${esc(val)}</b>${sub ? `<span>${esc(sub)}</span>` : ''}</div>`;
  return `<div class="card"><h2>Profitability</h2>
        <div class="kpis">
          ${k('Net profit', money(nm('PL_NetProfit')), `${fmt(nm('PL_NetPct'), '0.0%')} of contract, after overhead`)}
          ${k('Expected profit', money(nm('PL_ExpProfit')), `Risk-adjusted · P10 ${money(nm('PL_P10'))}`)}
          ${k('Chance of a loss', fmt(nm('PL_PLoss'), '0.0%'), 'Register risk + productivity')}
          ${k('Break-even price', money(nm('PL_BreakEven')), `Margin of safety ${fmt(nm('PL_MoS'), '0.0%')}`)}
          ${k('Walk-away price', money(nm('PL_WalkAway')), 'Covers job cost, no overhead')}
          ${k('Productivity cushion', fmt(nm('PL_BE_Prod'), '0%'), `More hours before profit is gone; ${fmt(nm('PL_BE_ProdC'), '0%')} with contingency`)}
          ${k('Return on peak cash', fmt(nm('PL_ROPC'), '0.0%'), irr === 'n/a' ? 'IRR n/a' : `IRR after overhead ${fmt(irr, '0%')} a year`)}
          ${k('Contribution / man-hour', fmt(nm('PL_ContribMH'), '$#,##0.00'), `Net profit ${fmt(nm('PL_ProfitMH'), '$#,##0.00')} per man-hour`)}
          ${k('Bonding headroom', money(nm('PL_BondHead')), nm('PL_BondOk') === 'Yes' ? 'Within the single-job limit' : 'Over the single-job limit')}
        </div>
        <h3>Change in net profit when one driver moves ${esc(fmt(nm('PL_Step'), '0%'))}</h3>
        <div class="stack-legend"><span><i style="background:#E26D5A"></i>Adverse</span><span><i style="background:var(--pri)"></i>Favorable</span></div>
        <div class="tor">${tor.map(([d, a, f]) => `<div class="tor-row"><span>${esc(d)}</span><div class="tor-track" title="${esc(d)}: ${esc(money(a))} / ${esc(money(f))}"><div class="tor-neg" style="width:${(Math.abs(a) / mx * 50).toFixed(1)}%"></div><div class="tor-pos" style="width:${(Math.abs(f) / mx * 50).toFixed(1)}%"></div></div><span class="v">${esc(money(a))} / ${esc(money(f))}</span></div>`).join('')}</div>
        <div class="row" style="justify-content:flex-start;margin-top:14px">
          <button class="btn solid" type="button" data-go="profitability">Open Profitability</button>
        </div>
      </div>`;
}
document.addEventListener('change', e => {
  const t = e.target;
  if (!t.dataset || !t.dataset.k || !t.closest('#scr-setup, #scr-dashboard')) return;
  commit(+t.dataset.k, t.value, t.dataset.kind || 'select');
});
document.addEventListener('click', e => {
  const g = e.target.closest('[data-go]'); if (g) go(g.dataset.go);
  const a = e.target.closest('[data-act]'); if (!a) return;
  if (a.dataset.act === 'sample') {
    if (!a.dataset.armed && !isSample() && LANDING.some(k => (E.vals.has(k) ? E.vals.get(k) : null) !== blankOf(k))) {
      a.dataset.armed = '1'; a.textContent = 'Click again to replace this job'; toast('The sample would replace the walls and project details entered here.'); return;
    }
    resetKeepCompany(); STAFF = WallStaff.fresh(true);
    for (const k of LANDING) E.setInput(k, SAMPLE.get(k));
    E.recalc(); baseline = nm('BidPrice');
    recalcAll(); toast('Loaded the sample project: six walls in North New Jersey.');
  } else if (a.dataset.act === 'staff') switchStaff();
  else if (a.dataset.act === 'readwalls') openReading({ ...BL.reading, source: 'Bidline Offline' });
  else if (a.dataset.act === 'usual') {
    fillUsual(); recalcAll();
    const left = readiness().miss;
    toast(left.length ? `Filled in the usual values. Still needed: ${left.join('; ')}.` : 'Filled in the usual values. Check the overhead, profit and dates.');
  } else if (a.dataset.act === 'blank') openWipe();
});

/* ------------------------------------------------------------ wipe the model */
// "Wipe model" clears the project, the walls and every edit, plus the sample job's own records on the after-award, bid
// history and compliance tabs. The standard rates, locations, crews, productivity, equipment, materials, risk register, scope
// checklist and markups stay: the model needs them to price a bid. The Company Profile stays unless the user clears it too.
// rows found by their labels, so a line added above (v1.7's pavers) cannot shift a record range onto the wrong rows
const recRow = (sh, re, dflt) => (sh in SI ? findRow(SI[sh], 2, re) : 0) || dflt;
const RECORDS = [   // [tab, first row, last row, first column, last column, value after the wipe]
  ['Job Cost & WIP', recRow('Job Cost & WIP', /^Cost code \/ group$/, 5) + 1, recRow('Job Cost & WIP', /^Contingency \(unallocated\)$/, 19), 2, 19, null], // budget transfers, commitments, physical % complete
  ['Job Cost & WIP', recRow('Job Cost & WIP', /^Job$/, 25) + 2, recRow('Job Cost & WIP', /^Company total$/, 32) - 1, 2, 19, null],                         // the company's other jobs on the WIP schedule
  ['Change Orders', 13, 20, 3, 21, null],         // the change-order log (the markups above it stay)
  ['SOV & Pay App', recRow('SOV & Pay App', /^Line$/, 8) + 1, recRow('SOV & Pay App', /^Totals$/, 21) - 1, 3, 8, null], // billing progress and stored materials
  ['PW Compliance', 16, 23, 2, 9, null],          // the sample week of certified payroll
  ['PW Compliance', 29, 34, 3, 4, null],          // journeyworker and apprentice counts (the ratio rules stay)
  ['PW Compliance', 39, 54, 7, 7, 'Not started'], // compliance checklist status
  ['Bid Register', 6, 18, 3, 14, null],           // past bids
  ['Bid Register', 19, 19, 3, 7, null],           // this bid's date, project, customer and system (its status stays Pending)
];
function recordKeys() {
  const out = [];
  for (const [sh, r0, r1, c0, c1, v] of RECORDS) {
    const si = SI[sh]; if (si === undefined) continue;
    for (let r = r0; r <= r1; r++) for (let c = c0; c <= c1; c++) { const k = KEY(si, r, c); if (INPUTS.has(k)) out.push([k, v]); }
  }
  return out;
}
function openWipe() { $('wKeepCo').checked = true; $('wipeModal').classList.add('on'); $('wCancel').focus(); }
function wipeModel(keepCo) {
  const before = { staff: STAFF, edits: [...E.overrides.entries()], loaded, upgradedFrom, baseline };
  if (keepCo) resetKeepCompany(); else E.resetInputs();
  for (const [k, v] of recordKeys()) if ((E.base.has(k) ? E.base.get(k) : null) !== v) E.setInput(k, v);
  STAFF = WallStaff.fresh(true);
  loaded = null; upgradedFrom = null; baseline = null;   // Save now writes a new workbook, not into a file opened earlier
  $('btnSave').title = 'Save this estimate as an Excel workbook';
  go('overview'); recalcAll();
  toast(`Model wiped. ${keepCo ? 'Your Company Profile and the standard rates stay' : 'The standard rates stay'}: fill in the project and walls to price a new bid.`, 12000, {
    label: 'Undo', fn: () => {
      E.resetInputs(); for (const [k, v] of before.edits) E.setInput(k, v);
      STAFF = before.staff;
      loaded = before.loaded; upgradedFrom = before.upgradedFrom; baseline = before.baseline;
      recalcAll(); toast('The wipe was undone.');
    } });
}
$('btnWipe').addEventListener('click', openWipe);
$('wCancel').addEventListener('click', () => $('wipeModal').classList.remove('on'));
$('wGo').addEventListener('click', () => { $('wipeModal').classList.remove('on'); wipeModel($('wKeepCo').checked); });
$('wipeModal').addEventListener('keydown', e => { if (e.key === 'Escape') $('wipeModal').classList.remove('on'); });
function parseInput(raw, kind, nf) {
  const s = String(raw).trim();
  if (s === '') return null;
  if (kind === 'date') { const d = Date.parse(s + 'T00:00:00Z'); return isNaN(d) ? undefined : W.toSerial(d); }
  if (kind === 'text' || kind === 'select') { if (kind === 'select') return isNaN(Number(s)) || s === '' ? s : Number(s); return s; }
  const pct = kind === 'pct' || /%/.test(nf || '');
  const n = Number(s.replace(/[$,\s]/g, '').replace(/%$/, ''));
  if (isNaN(n)) return kind === 'num' ? undefined : s;
  return pct ? n / 100 : n;
}
/* ------------------------------------------------------------ edits and undo */
const undoStack = [];
let editGroup = 0;
function setCell(k, v, reset) {   // a change made on a screen or a report: kept so Ctrl+Z can take it back
  if (window.BidNames && BidNames.edit(k, v)) return;   // a contractor name: it changes everywhere it shows (shell/names.js)
  const staff = STAFF && isStaff(k);
  undoStack.push([editGroup, k, E.overrides.has(k), E.overrides.get(k), staff && !!STAFF.hand[k]]);
  if (staff) { if (reset) delete STAFF.hand[k]; else STAFF.hand[k] = true; }   // a staff figure someone typed is theirs to keep
  if (undoStack.length > 500) undoStack.shift();
  E.setInput(k, v);
}
function undo() {
  if (!undoStack.length) { toast('Nothing to undo.'); return; }
  const g = undoStack[undoStack.length - 1][0];
  let n = 0;
  while (undoStack.length && undoStack[undoStack.length - 1][0] === g) {
    const [, k, had, v, hand] = undoStack.pop();
    if (STAFF && isStaff(k)) { if (hand) STAFF.hand[k] = true; else { delete STAFF.hand[k]; if (had) STAFF.set[k] = v; } }
    E.setInput(k, had ? v : (E.base.has(k) ? E.base.get(k) : null));
    n++;
  }
  recalcAll();
  toast(n === 1 ? 'Last change undone.' : `Last change undone (${n} cells).`);
}
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'z' && !(e.target.closest && e.target.closest('input,textarea,select'))) { e.preventDefault(); undo(); }
});
function commit(k, raw, kind, nf) {
  editGroup++;
  if (kind === 'location') {
    const t = String(raw).trim();
    const loc = t ? resolveLocation(t) : null;
    if (t && !loc) { toast(`No location matches "${t}". Type a city or a state code and pick from the list.`, 6000); rerender(); return false; }
    if (loc && loc !== t) toast(`Priced as ${loc}.`);
    setCell(k, loc); recalcAll(); return true;
  }
  const v = kind === 'wtype' ? (String(raw).trim() || 'None') : parseInput(raw, kind, nf);
  if (v === undefined) { toast('That value is not a number. Nothing changed.'); return false; }
  setCell(k, v);
  if (kind === 'wtype' && v !== 'None') { const dk = KEY(WS, Math.floor(k / 1000) % 10000, 9); if (isBlank(E.vals.get(dk))) setCell(dk, 1); }
  recalcAll();
  return true;
}

/* ------------------------------------------------------------ sheet view */
let cur = null;
const cellText = (si, r, c, v) => (v === null || v === undefined ? '' : fmt(v, nfOf(si, r, c)));
let DESC = null;   // each tab's one-line description: the part of its title (row 1) after the dash
function descOf(name) {
  if (!DESC) DESC = {};
  if (!(name in DESC)) {
    const si = SI[name], t = si === undefined ? null : M.consts[String(KEY(si, 1, 2))];
    const m = typeof t === 'string' ? /\s[-–]\s(.+)$/.exec(t) : null;
    DESC[name] = m ? m[1].charAt(0).toUpperCase() + m[1].slice(1) + (/[.)]$/.test(m[1]) ? '' : '.') : '';
  }
  return DESC[name];
}
const COLW = 1.12;   // the app's type is wider than Excel's 10pt Arial: columns grow to match
const XL_FAM = "'Public Sans','Segoe UI',system-ui,-apple-system,Arial,sans-serif";   // as table.xl in the page
const sizeOf = st => (st && st.sz && Math.abs(st.sz - 10) > 0.4 ? Math.min(26, Math.max(11, Math.round(st.sz * 1.3))) : 13);
const fitCtx = document.createElement('canvas').getContext('2d');
let fitFont = '';
function needW(txt, st, isIn) {   // the width a figure needs in its cell: text (digits at their widest) plus the cell's padding
  const f = `${st && st.b ? 700 : isIn ? 600 : 400} ${sizeOf(st)}px ${XL_FAM}`;
  if (f !== fitFont) { fitCtx.font = f; fitFont = f; }
  return Math.ceil(fitCtx.measureText(String(txt).replace(/\d/g, '0')).width) + (st && st.in ? 8 + st.in * 10 : 8) + 8 + 4;
}
function fitCols(si, cols, covered, span) {
  const sh = SHEETS[si];
  for (const cl of sh.cells) {
    const r = cl[0], c = cl[1], pos = r * 1000 + c;
    if (covered.has(pos) || !sh.cols[c - 1]) continue;
    const k = KEY(si, r, c), v = E.vals.get(k);
    if (typeof v !== 'number' || !isFinite(v)) continue;
    const txt = cellText(si, r, c, v);
    if (!txt) continue;
    const sp = span.get(pos), c2 = sp ? Math.min(sh.maxC, c + sp[1] - 1) : c;
    let have = 0; for (let cc = c; cc <= c2; cc++) have += cols[cc - 1];
    const need = needW(txt, STY[cl[2]], INPUTS.has(k));
    if (need > have) cols[c2 - 1] += need - have;
  }
  return cols;
}
// The workbook's frozen panes, fitted to the window. A frozen block of rows taller than 40% of the sheet window (Pay App
// Review freezes 34 rows, the Construction Budget 735) would pin everything and nothing beneath it could be scrolled to:
// then only the headings at the foot of the block stay (a section title and its column headings, as long as they are text),
// and they stick to the top as the rows beneath them scroll. Frozen columns keep the leading ones that fit in half the window.
function fitFreeze(si, colLeft) {
  const sh = SHEETS[si], idx = cellIndex[si];
  let fr = sh.freeze ? sh.freeze[0] : 0, fc = sh.freeze ? sh.freeze[1] : 0, fr0 = 1;
  const pp = $('paper'), ph = (pp && pp.clientHeight) || window.innerHeight - 240, pw = (pp && pp.clientWidth) || window.innerWidth - 300;
  const rh = r => sh.rows[r] || 20;
  let h = 0; for (let r = 1; r <= fr; r++) h += rh(r);
  if (fr && h > ph * 0.4) {
    const heading = r => {
      let any = false;
      for (let c = 1; c <= sh.maxC; c++) {
        const cl = idx.get(r * 1000 + c); if (cl && cl[3] === 1) return false;
        const v = E.vals.get(KEY(si, r, c));
        if (typeof v === 'number') return false;
        if (v !== null && v !== undefined && v !== '') any = true;
      }
      return any;
    };
    let r = fr; h = 0;
    while (r >= 1 && fr - r < 3 && heading(r) && h + rh(r) <= ph * 0.4) { h += rh(r); r--; }
    fr0 = r + 1; if (fr0 > fr) { fr = 0; fr0 = 1; }
  }
  while (fc && colLeft[fc] > pw * 0.5) fc--;
  return { fr0, fr, fc };
}
// where the table under a band of kept headings ends: two empty rows in a row, or the next heading styled like the band's
// first row (the empty row before it, if there is one)
function bandEnd(si, fr0, fr) {
  const sh = SHEETS[si], idx = cellIndex[si];
  const has = (r, c) => { const v = E.vals.get(KEY(si, r, c)); return v !== null && v !== undefined && v !== ''; };
  const blank = r => { for (let c = 1; c <= sh.maxC; c++) if (has(r, c)) return false; return true; };
  const lead = r => { for (let c = 1; c <= sh.maxC; c++) if (has(r, c)) { const cl = idx.get(r * 1000 + c); return cl ? cl[2] : -1; } return null; };
  const head = lead(fr0);
  for (let r = fr + 1; r <= sh.maxR; r++) {
    if (r < sh.maxR && blank(r) && blank(r + 1)) return r;
    if (head !== null && lead(r) === head) return r - 1 > fr && blank(r - 1) ? r - 1 : r;
  }
  return sh.maxR + 1;
}
// is there anything in rows r .. r+n-1 to the right of column c2 (a value, a formula, an input or another merged cell)?
function besides(si, r, c2, n) {
  const sh = SHEETS[si], idx = cellIndex[si];
  for (let rr = r; rr < r + n; rr++) for (let c = c2 + 1; c <= sh.maxC; c++) {
    const k = KEY(si, rr, c), cl = idx.get(rr * 1000 + c), v = E.vals.get(k);
    if ((cl && cl[3] === 1) || INPUTS.has(k) || (v !== null && v !== undefined && v !== '')) return true;
  }
  return false;
}
function bandScroll() {
  const B = cur && cur.band; if (!B) return;
  const s = Math.max(-B.h - 40, Math.min(0, B.end - $('paper').scrollTop - B.h));
  if (s === B.shift) return;
  B.shift = s;
  B.cells.forEach((td, i) => { td.style.top = (B.base[i] + s) + 'px'; });
}
function renderSheet(si) {
  const sh = SHEETS[si];
  $('sheetname').textContent = sh.name;
  $('locbar').hidden = sh.name !== 'Locations';
  sheetNote(si);
  const idx = cellIndex[si];
  const covered = new Set(), span = new Map();
  for (const [r1, c1, r2, c2] of sh.merges) {
    span.set(r1 * 1000 + c1, [r2 - r1 + 1, c2 - c1 + 1]);
    for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) if (r !== r1 || c !== c1) covered.add(r * 1000 + c);
  }
  const cols = fitCols(si, sh.cols.map(w => Math.round(w * COLW)), covered, span);
  const colLeft = [0]; for (let c = 1; c <= sh.maxC; c++) colLeft[c] = colLeft[c - 1] + cols[c - 1];
  const { fr0, fr, fc } = fitFreeze(si, colLeft);
  const html = [`<table class="xl" style="width:${colLeft[sh.maxC]}px"><colgroup>${cols.map(w => `<col style="width:${w}px">`).join('')}</colgroup><tbody>`];
  for (let r = 1; r <= sh.maxR; r++) {
    const h = sh.rows[r];
    html.push(`<tr${h ? ` style="height:${h}px"` : ' style="height:20px"'}>`);
    for (let c = 1; c <= sh.maxC; c++) {
      const pos = r * 1000 + c;
      if (covered.has(pos)) continue;
      const cl = idx.get(pos), k = KEY(si, r, c), v = E.vals.get(k), st = cl ? STY[cl[2]] : null;
      const cls = [];
      if (cl) cls.push('s' + cl[2]);
      if (st && st.wr) cls.push('wr');
      if (cl || INPUTS.has(k)) cls.push(kindOf(k, cl));
      if (linkIndex.has(k)) cls.push('lnk');
      if (E.overrides.has(k)) cls.push('chg');
      if (locked(k)) cls.push('lock');
      const isVar = VARS.has(k);
      if (isVar) { cls.push('var'); const vc = varClass(v, VARS.get(k)); if (vc) cls.push(vc); }
      // pinned cells stack: frozen rows over everything that scrolls beneath them, and within each, the pinned columns over
      // the rest (a pinned cell's text running on past its column one step higher)
      let sty = '';
      const pinR = r >= fr0 && r <= fr, pinC = c <= fc, sp = span.get(pos);
      if (pinR || pinC) { cls.push('fz'); sty += `${pinR ? 'top:0;' : ''}${pinC ? `left:${colLeft[c - 1]}px;` : ''}z-index:${pinR ? (pinC ? 6 : 4) : 2};`; }
      if (!(st && st.ha) && v !== null && v !== undefined) sty += typeof v === 'number' ? 'text-align:right;' : typeof v === 'boolean' ? 'text-align:center;' : '';
      const txt = v === null || v === undefined ? '' : cellText(si, r, c, v);
      let inner = esc(txt);
      if (txt && typeof v === 'string' && !(st && st.wr) && !(st && st.ha && st.ha !== 'left' && st.ha !== 'general') && !sp) {
        let w = cols[c - 1], stop = sh.maxC + 1;
        for (let cc = c + 1; cc <= sh.maxC; cc++) {
          const p = r * 1000 + cc;
          if (covered.has(p) || span.has(p)) { stop = cc; break; }
          const nb = idx.get(p);
          if (nb && (nb[3] === 1 || INPUTS.has(KEY(si, r, cc)))) { stop = cc; break; }
          const vv = E.vals.get(KEY(si, r, cc));
          if (vv !== undefined && vv !== null && vv !== '') { stop = cc; break; }
          w += cols[cc - 1];
        }
        // text in a frozen column that runs past the freeze line, in a row with figures further right: shown in full until
        // the sheet scrolls sideways, then cut at the freeze line so the figures scrolling beneath it stay readable (a
        // title or banner with nothing beside it keeps its full width)
        const clip = c <= fc && stop <= sh.maxC && stop > fc + 1 ? colLeft[fc] - colLeft[c - 1] : 0;
        if (w > cols[c - 1]) { inner = `<div class="ovf${clip ? ' fzc' : ''}" style="width:${w - 16}px${clip ? `;--clip:${clip - 16}px` : ''}">${inner}</div>`; cls.push('ox'); if (pinR || pinC) sty += `z-index:${pinR ? (pinC ? 7 : 5) : 3};`; }
      }
      // a merged cell that starts in a frozen column and runs past the freeze line is split there: the frozen part stays
      // put and shows the text across the whole merge, and the rest is a blank part with the same fill that slides with the
      // columns beneath it. With more of the table beside it (a "Line" heading over three columns, then the figures'
      // headings) the text is cut at the freeze line once the sheet slides, so headings stay over their own columns; a
      // title, banner or note with nothing beside it stays whole and in place. (Pinned whole, a merge as wide as the sheet
      // could not stay put at all: a pinned cell cannot leave its table.)
      if (sp && pinC && c + sp[1] - 1 > fc) {
        const c2 = c + sp[1] - 1, full = colLeft[c2] - colLeft[c - 1], keep = colLeft[fc] - colLeft[c - 1];
        const rs = sp[0] > 1 ? ` rowspan="${sp[0]}"` : '', cut = besides(si, r, c2, sp[0]);
        inner = `<div class="ovf${cut ? ' fzc' : ''}" style="width:${full - 16}px${cut ? `;--clip:${keep - 16}px` : ''}">${inner}</div>`;
        cls.push('ox'); sty += `z-index:${pinR ? 7 : 3};`;
        html.push(`<td data-k="${k}" data-fw="${full}" class="${cls.join(' ')}"${rs}${fc - c + 1 > 1 ? ` colspan="${fc - c + 1}"` : ''} style="${sty}">${inner}</td>`);
        const rest = cls.filter(x => !['chg', 'lnk', 'var', 'vp', 'vn', 'ox', 'fz', 'lock'].includes(x)).concat(pinR ? ['fzf', 'lock', 'fz'] : ['fzf', 'lock']);
        html.push(`<td class="${rest.join(' ')}"${rs}${c2 - fc > 1 ? ` colspan="${c2 - fc}"` : ''}${pinR ? ' style="top:0;z-index:4"' : ''}></td>`);
        continue;
      }
      html.push(`<td data-k="${k}"${cls.length ? ` class="${cls.join(' ')}"` : ''}${sp ? `${sp[0] > 1 ? ` rowspan="${sp[0]}"` : ''}${sp[1] > 1 ? ` colspan="${sp[1]}"` : ''}` : ''}${sty ? ` style="${sty}"` : ''}>${inner}</td>`);
    }
    html.push('</tr>');
  }
  html.push('</tbody></table>');
  const paper = $('paper');
  paper.innerHTML = html.join('');
  paper.classList.toggle('sx', paper.scrollLeft > 0);
  const table = paper.firstElementChild;
  const els = new Map();
  for (const td of table.querySelectorAll('td[data-k]')) els.set(+td.dataset.k, td);
  cur = { si, table, els, colLeft, cols, span, frz: [fr0, fr, fc].join(), band: null };
  // frozen rows: read every row's offset first (one layout), then pin the cells; reading inside the loop re-laid out the
  // whole sheet for each cell (over a minute on the 852-row Construction Budget)
  // (rounded down from the rows' exact positions: a row 27.6px tall pinned 28px above the next left a hairline gap that let
  // the rows scrolling beneath show through)
  if (fr) { const y = []; for (let r = fr0; r <= fr; r++) y.push(table.rows[r - 1] ? table.rows[r - 1].getBoundingClientRect().top : 0);
    const yEnd = table.rows[fr - 1] ? table.rows[fr - 1].getBoundingClientRect().bottom : y[0];
    for (let r = fr0; r <= fr; r++) { const tr = table.rows[r - 1]; if (tr) for (const td of tr.cells) td.style.top = Math.floor(y[r - fr0] - y[0]) + 'px'; }
    // headings kept from a tall frozen block stay only over their own table: the next heading of the same kind (or two
    // empty rows) pushes them up and out of view
    if (fr0 > 1) {
      const e = bandEnd(si, fr0, fr), trE = table.rows[e - 1], cells = [];
      for (let r = fr0; r <= fr; r++) { const tr = table.rows[r - 1]; if (tr) cells.push(...tr.cells); }
      cur.band = { cells, base: cells.map(td => parseFloat(td.style.top) || 0), h: yEnd - y[0], end: trE ? trE.offsetTop : Infinity, shift: 0 };
      bandScroll();
    } }
  applyCF();
  drawSheetCharts();
}
function sheetNote(si) {
  const sh = SHEETS[si];
  let nIn = 0, nKey = 0, nF = 0, nX = 0, nE = 0, nD = 0, nV = 0;
  for (const cl of sh.cells) {
    const k = KEY(si, cl[0], cl[1]);
    if (INPUTS.has(k)) { nIn++; if (KEYIN.has(k)) nKey++; }
    else if (cl[3] === 1) { if (EXT.has(k)) nE++; else if (FEED.has(k)) nD++; else if (XS.has(k) || linkIndex.has(k)) nX++; else nF++; }
    if (VARS.has(k)) nV++;
  }
  const n = x => x.toLocaleString();
  const dsc = descOf(sh.name) + (readiness().ok ? '' : (descOf(sh.name) ? ' ' : '') + 'Fill in Setup to price the project; until then many figures show #N/A or zero.');
  $('sheetdesc').textContent = dsc; $('sheetdesc').title = dsc;
  // the colour key for this tab: only the colours it uses
  const chip = (x, cls, one, many) => (x ? `<span class="kk ${cls}">${n(x)} ${x === 1 ? one : many}</span>` : '');
  $('sheetnote').innerHTML = chip(nIn, 'k-in', 'input', 'inputs') + chip(nKey, 'k-key', 'key input', 'key inputs') +
    chip(nF, 'k-f', 'calculation on this tab', 'calculations on this tab') + chip(nX, 'k-x', 'pulled from another tab', 'pulled from other tabs') +
    chip(nE, 'k-e', 'link to another file', 'links to other files') + chip(nD, 'k-d', 'live feed', 'live feeds') +
    (nV ? `<span class="kk vp">Favourable variance</span><span class="kk vn">Unfavourable variance</span>` : '') + '<span id="chgNote"></span>';
  noteChanges(si);
}
// how many cells of this tab differ from the template, and a way to put them all back (Ctrl+Z brings them back again)
function noteChanges(si) {
  const el = $('chgNote'); if (!el) return;
  const keys = [...E.overrides.keys()].filter(k => Math.floor(k / 10000000) === si && !(STAFF && k in STAFF.set && !STAFF.hand[k]));
  el.innerHTML = keys.length ? `<span class="kk chg">${keys.length.toLocaleString()} changed on this tab</span><button type="button" class="sh-btn sm" id="resetTab">Put this tab back</button>` : '';
  if (si === SI['General Conditions'] && readiness().ok) el.innerHTML += `<span class="kk">${esc(staffWords().short)}</span><button type="button" class="sh-btn sm" data-act="staff">${esc(staffWords().button)}</button>`;
  const b = $('resetTab');
  if (b) b.onclick = () => { editGroup++; for (const k of keys) setCell(k, E.base.has(k) ? E.base.get(k) : null, true); recalcAll(); toast(`${keys.length} cell${keys.length === 1 ? '' : 's'} on this tab put back to the template. Ctrl+Z undoes it.`, 7000); };
}
function updateSheet() {
  if (!cur) return;
  const si = cur.si, idx = cellIndex[si];
  let refit = false;
  for (const [k, td] of cur.els) {
    const r = Math.floor(k / 1000) % 10000, c = k % 1000, v = E.vals.get(k);
    const txt = v === null || v === undefined ? '' : cellText(si, r, c, v);
    const box = td.firstElementChild && td.firstElementChild.classList.contains('ovf') ? td.firstElementChild : td;
    if (box.textContent !== txt) {
      box.textContent = txt;
      if (typeof v === 'number' && txt && !refit) {   // a figure that has grown past its column: lay the tab out again
        const cl = idx.get(r * 1000 + c), sp = cur.span.get(r * 1000 + c);
        let have = 0; for (let cc = c; cc <= (sp ? c + sp[1] - 1 : c); cc++) have += cur.cols[cc - 1] || 0;
        if (needW(txt, cl ? STY[cl[2]] : null, INPUTS.has(k)) > have) refit = true;
      }
    }
    if (VARS.has(k)) { const vc = varClass(v, VARS.get(k)); td.classList.toggle('vp', vc === 'vp'); td.classList.toggle('vn', vc === 'vn'); }
    td.classList.toggle('chg', E.overrides.has(k));
    td.classList.toggle('lock', locked(k));
  }
  noteChanges(si);
  if (refit) { const p = $('paper'), t = p.scrollTop, l = p.scrollLeft; renderSheet(si); p.scrollTop = t; p.scrollLeft = l; return; }
  applyCF();
  drawSheetCharts();
}
function cfShade(fill, font) {
  const h = fill || font;
  if (!h) return '';
  const [r, g, b] = hexRGB(h), mx = Math.max(r, g, b), mn = Math.min(r, g, b);
  if (mx - mn < 30) return 'cf-n';
  let hue = mx === r ? ((g - b) / (mx - mn)) * 60 : mx === g ? (2 + (b - r) / (mx - mn)) * 60 : (4 + (r - g) / (mx - mn)) * 60;
  if (hue < 0) hue += 360;
  return hue >= 75 && hue <= 170 ? 'cf-g' : hue < 20 || hue > 335 ? 'cf-r' : hue < 70 ? 'cf-a' : 'cf-n';
}
function applyCF() {
  const si = cur.si;
  for (const td of cur.table.querySelectorAll('td[data-cf]')) { td.classList.remove('cf-g', 'cf-r', 'cf-a', 'cf-n', 'cf-b'); td.removeAttribute('data-cf'); }
  for (const [s, r1, c1, r2, c2, op, vals, fill, font, bold] of M.cf) {
    if (s !== si) continue;
    for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) {
      const td = cur.els.get(KEY(si, r, c)); if (!td) continue;
      const v = E.vals.get(KEY(si, r, c)) ?? null;
      let hit = false;
      if (op === 'equal') hit = typeof vals[0] === 'string' ? typeof v === 'string' && v.toLowerCase() === vals[0].toLowerCase() : typeof v === 'number' && Math.abs(v - vals[0]) < 1e-9;
      else if (op === 'lessThan') hit = typeof v === 'number' && v < vals[0];
      else if (op === 'greaterThan') hit = typeof v === 'number' && v > vals[0];
      else if (op === 'between') hit = typeof v === 'number' && v >= vals[0] && v <= vals[1];
      else if (op === 'greaterThanOrEqual') hit = typeof v === 'number' && v >= vals[0];
      else if (op === 'lessThanOrEqual') hit = typeof v === 'number' && v <= vals[0];
      if (!hit) continue;
      const sh = cfShade(fill, font);
      if (sh) td.classList.add(sh);
      if (bold) td.classList.add('cf-b');
      td.dataset.cf = '1';
    }
  }
}
/* ------------------------------------------------------------ small SVG charts (Dashboard tab) */
const PAL = ['#2A78D6', '#EB6834', '#1BAF7A', '#EDA100', '#E87BA4', '#008300', '#6250D6', '#E34948'];
function compact(v) { const a = Math.abs(v); return a >= 1e6 ? (v / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? (v / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'K' : String(Math.round(v * 10) / 10); }
function niceStep(span) { if (!(span > 0)) return 1; const raw = span / 5, p = Math.pow(10, Math.floor(Math.log10(raw))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= raw - 1e-12) return m * p; return 10 * p; }
function seriesData(ch) {
  return ch.series.map((s, i) => {
    const [vs, vr1, vc1, vr2, vc2] = s.val; const [cs, cr1, cc1, cr2, cc2] = s.cat;
    const vals = [], cats = [];
    for (let r = vr1, cr = cr1; r <= vr2; r++, cr++) { const v = E.g(vs, r, vc1); vals.push(typeof v === 'number' ? v : 0); cats.push(String(E.g(cs, cr, cc1) ?? '')); }
    const name = s.name ? String(E.g(s.name[0], s.name[1], s.name[2]) ?? `Series ${i + 1}`) : `Series ${i + 1}`;
    return { name, vals, cats, color: s.color || PAL[i % PAL.length] };
  });
}
function drawChart(ch, w, h) {
  const S = seriesData(ch);
  const cats = S[0] ? S[0].cats : [];
  const n = cats.length;
  const pad = { l: ch.kind === 'bar' ? 150 : 54, r: 16, t: 30, b: ch.kind === 'bar' ? 28 : 46 };
  const legend = S.length > 1;
  if (legend) pad.b += 22;
  const iw = w - pad.l - pad.r, ih = h - pad.t - pad.b;
  let lo = 0, hi = 0;
  for (let i = 0; i < n; i++) {
    if (ch.stacked) { let p = 0, q = 0; for (const s of S) { const v = s.vals[i]; if (v >= 0) p += v; else q += v; } hi = Math.max(hi, p); lo = Math.min(lo, q); }
    else for (const s of S) { hi = Math.max(hi, s.vals[i]); lo = Math.min(lo, s.vals[i]); }
  }
  const step = niceStep(hi - lo);
  hi = Math.max(step, Math.ceil(hi / step - 1e-9) * step); lo = lo < 0 ? Math.floor(lo / step + 1e-9) * step : 0;
  const out = [`<svg width="${w}" height="${h}" viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(ch.title)}" style="display:block;font:10px Arial,sans-serif">`];
  const ticks = Math.round((hi - lo) / step);
  const vpos = v => (v - lo) / (hi - lo);
  if (ch.kind === 'bar') {
    for (let t = 0; t <= ticks; t++) { const v = lo + (hi - lo) * t / ticks, x = pad.l + vpos(v) * iw; out.push(`<line x1="${x}" x2="${x}" y1="${pad.t}" y2="${pad.t + ih}" stroke="#E5E8EB"/><text x="${x}" y="${pad.t + ih + 14}" text-anchor="middle" fill="#5E6B76">${esc(compact(v))}</text>`); }
    const bh = ih / Math.max(n, 1);
    for (let i = 0; i < n; i++) {
      const y0 = pad.t + i * bh;
      out.push(`<text x="${pad.l - 6}" y="${y0 + bh / 2 + 3}" text-anchor="end" fill="#1B2A33">${esc(cats[i].length > 26 ? cats[i].slice(0, 25) + '…' : cats[i])}</text>`);
      if (ch.stacked) { let ap = 0, an = 0; for (const s of S) { const v = s.vals[i]; const acc = v >= 0 ? ap : an; const x0 = pad.l + vpos(acc) * iw, x1 = pad.l + vpos(acc + v) * iw; out.push(`<rect x="${Math.min(x0, x1)}" y="${y0 + bh * 0.18}" width="${Math.max(0, Math.abs(x1 - x0) - 1)}" height="${bh * 0.64}" fill="${s.color}"/>`); if (v >= 0) ap += v; else an += v; } }
      else S.forEach((s, j) => { const bw = bh * 0.7 / S.length; const x0 = pad.l + vpos(0) * iw, x1 = pad.l + vpos(s.vals[i]) * iw; out.push(`<rect x="${Math.min(x0, x1)}" y="${y0 + bh * 0.15 + j * bw}" width="${Math.abs(x1 - x0)}" height="${bw - 1}" fill="${s.color}" rx="2"/>`); });
    }
  } else {
    for (let t = 0; t <= ticks; t++) { const v = lo + (hi - lo) * t / ticks, y = pad.t + ih - vpos(v) * ih; out.push(`<line x1="${pad.l}" x2="${pad.l + iw}" y1="${y}" y2="${y}" stroke="${v === 0 ? '#8E9AA5' : '#E5E8EB'}"/><text x="${pad.l - 6}" y="${y + 3}" text-anchor="end" fill="#5E6B76">${esc(compact(v))}</text>`); }
    const bw = iw / Math.max(n, 1);
    const every = Math.ceil(n / Math.max(1, Math.floor(iw / 46)));
    for (let i = 0; i < n; i++) if (i % every === 0) { const x = pad.l + i * bw + bw / 2; out.push(`<text x="${x}" y="${pad.t + ih + 14}" text-anchor="middle" fill="#1B2A33">${esc(cats[i].length > 10 ? cats[i].slice(0, 9) + '…' : cats[i])}</text>`); }
    if (ch.kind === 'col') {
      for (let i = 0; i < n; i++) {
        const x0 = pad.l + i * bw;
        if (ch.stacked) { let ap = 0, an = 0; for (const s of S) { const v = s.vals[i]; const acc = v >= 0 ? ap : an; const y0 = pad.t + ih - vpos(acc) * ih, y1 = pad.t + ih - vpos(acc + v) * ih; out.push(`<rect x="${x0 + bw * 0.18}" y="${Math.min(y0, y1)}" width="${bw * 0.64}" height="${Math.max(0, Math.abs(y1 - y0) - 1)}" fill="${s.color}"/>`); if (v >= 0) ap += v; else an += v; } }
        else S.forEach((s, j) => { const cw = bw * 0.7 / S.length; const y0 = pad.t + ih - vpos(0) * ih, y1 = pad.t + ih - vpos(s.vals[i]) * ih; out.push(`<rect x="${x0 + bw * 0.15 + j * cw}" y="${Math.min(y0, y1)}" width="${cw - 1}" height="${Math.abs(y1 - y0)}" fill="${s.color}" rx="2"/>`); });
      }
    } else {
      for (const s of S) out.push(`<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${s.vals.map((v, i) => `${pad.l + i * bw + bw / 2},${pad.t + ih - vpos(v) * ih}`).join(' ')}"/>`);
    }
  }
  if (legend) { let x = pad.l; for (const s of S) { out.push(`<rect x="${x}" y="${h - 16}" width="10" height="10" fill="${s.color}" rx="2"/><text x="${x + 14}" y="${h - 7}" fill="#1B2A33">${esc(s.name)}</text>`); x += 24 + s.name.length * 5.6; } }
  out.push('</svg>');
  return out.join('');
}
function drawSheetCharts() {
  if (!cur) return;
  const paper = $('paper');
  for (const el of paper.querySelectorAll('.chartbox')) el.remove();
  for (const ch of M.charts) {
    if (ch.sheet !== cur.si) continue;
    const tr = cur.table.rows[ch.r - 1];
    const top = tr ? tr.offsetTop : 0, left = cur.colLeft[ch.c - 1] || 0;
    const box = document.createElement('div');
    box.className = 'chartbox';
    box.style.cssText = `left:${left}px;top:${top}px;width:${ch.w}px;height:${ch.h}px`;
    box.innerHTML = `<div class="ct">${esc(ch.title)}</div>${drawChart(ch, ch.w - 2, ch.h - 30)}`;
    paper.appendChild(box);
  }
}

/* ------------------------------------------------------------ in-cell editing */
let editor = null;
function openEditor(td) {
  closeEditor(false);
  const k = +td.dataset.k;
  const si = Math.floor(k / 10000000), r = Math.floor(k / 1000) % 10000, c = k % 1000;
  const nf = nfOf(si, r, c);
  const v = E.vals.get(k) ?? null;
  const paper = $('paper');
  const src = dvIndex.get(k);
  let el;
  const isDate = /[dmy]/i.test(nf.replace(/"[^"]*"/g, '')) && !/[0#]/.test(nf);
  const isPct = /%/.test(nf);
  if (src) {
    el = document.createElement('select');
    const opts = options(src); if (v !== null && !opts.includes(v)) opts.unshift(v);
    el.innerHTML = `<option value=""${v === null ? ' selected' : ''}></option>` + opts.map(o => `<option${o === v ? ' selected' : ''}>${esc(o)}</option>`).join('');
  } else if (isDate) {
    el = document.createElement('input'); el.type = 'date';
    el.value = typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : '';
  } else if (typeof v === 'string' && (v.length > 24 || v.includes('\n') || td.classList.contains('wr'))) {
    el = document.createElement('textarea');
    el.value = v;
    el.rows = Math.min(8, Math.max(2, Math.ceil(v.length / 38) + (v.match(/\n/g) || []).length));
  } else {
    el = document.createElement('input');
    el.value = v === null ? '' : typeof v === 'number' ? String(isPct ? +(v * 100).toFixed(6) : +v.toPrecision(15)) : String(v);
    if (isPct) el.placeholder = 'percent';
  }
  el.className = 'cellin';
  const rect = td.getBoundingClientRect(), pr = paper.getBoundingClientRect();
  el.style.left = (rect.left - pr.left + paper.scrollLeft) + 'px';
  el.style.top = (rect.top - pr.top + paper.scrollTop) + 'px';
  const ta = el.tagName === 'TEXTAREA';
  el.style.width = Math.max(rect.width, paper.scrollLeft ? 0 : +td.dataset.fw || 0, src ? 160 : isDate ? 150 : ta ? 300 : 90) + 'px';
  if (!ta) el.style.height = Math.max(rect.height, 26) + 'px';
  paper.appendChild(el);
  editor = { el, td, k, kind: src ? 'select' : isDate ? 'date' : ta ? 'text' : 'cell', nf };
  td.classList.add('sel');
  el.focus({ preventScroll: true }); if (el.select) el.select();
  el.addEventListener('keydown', e => {
    if (e.key === 'Enter' && !(ta && e.shiftKey)) { e.preventDefault(); closeEditor(true); }
    else if (e.key === 'Escape') { e.preventDefault(); closeEditor(false); }
    else if (e.key === 'Tab') { e.preventDefault(); const next = nextInput(td, e.shiftKey); closeEditor(true); if (next) openEditor(cur.els.get(next)); }
  });
  el.addEventListener('blur', () => setTimeout(() => { if (editor && editor.el === el) closeEditor(true); }, 0));
  if (src) el.addEventListener('change', () => closeEditor(true));
}
function closeEditor(save) {
  if (!editor) return;
  const { el, td, k, kind, nf } = editor;
  editor = null;
  td.classList.remove('sel');
  const raw = el.value;
  el.remove();
  if (save) {
    const prev = E.vals.get(k) ?? null;
    const v = kind === 'text' ? (raw.trim() === '' ? null : raw) : parseInput(raw, kind === 'cell' ? 'auto' : kind, nf);
    if (v === undefined) { toast('That entry is not valid here. Nothing changed.'); return; }
    if (v !== prev) { editGroup++; setCell(k, v); recalcAll(); }
  }
}
function nextInput(td, back) {
  const keys = [...cur.els.keys()].filter(k => INPUTS.has(k)).sort((a, b) => a - b);
  const i = keys.indexOf(+td.dataset.k);
  return keys[i + (back ? -1 : 1)];
}
$('paper').addEventListener('click', e => {
  const td = e.target.closest('td[data-k]');
  if (!td || td.classList.contains('lock')) return;
  const k = +td.dataset.k;
  if (linkIndex.has(k)) { go(slug(SHEETS[linkIndex.get(k)].name)); return; }
  if (FORMULA.has(k)) { toast('That figure is a formula: it is worked out from other cells, so it stays as it is. Change the cells it reads.', 5000); return; }
  openEditor(td);
});
// the editor sits inside the scrolling paper, so it moves with its cell; only a frozen cell's editor would drift
$('paper').addEventListener('scroll', () => { if (editor && editor.td.classList.contains('fz')) closeEditor(true); }, { passive: true });

/* ------------------------------------------------------------ location table CSV (refresh each year from the BLS file) */
const LOC_COLS = [['name', 2], ['state', 3], ['type', 4], ['code', 5], ['emp', 7], ['lf', 8], ['cov', 9], ['ur_ovr', 10], ['ur', 11], ['matf', 12], ['eqf', 13],
  ['dispf', 14], ['tax', 15], ['frost', 16], ['suta', 17], ['suta_base', 18], ['wc', 19], ['esc', 20], ['pf', 21], ['glm', 22], ['grt', 23], ['note', 24]];
const locFactorRows = () => { const n = M.names.LocFactorList; return [n[0], n[1], n[3]]; };   // [sheet, first row, last row]
const csvCell = v => { if (v === null || v === undefined) return ''; const t = typeof v === 'number' ? String(+v.toPrecision(12)) : String(v); return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t; };
function parseCsv(text) {
  const rows = []; let row = [], f = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (q) { if (ch === '"') { if (text[i + 1] === '"') { f += '"'; i++; } else q = false; } else f += ch; continue; }
    if (ch === '"') q = true; else if (ch === ',') { row.push(f); f = ''; } else if (ch === '\n' || ch === '\r') { if (ch === '\r' && text[i + 1] === '\n') i++; row.push(f); rows.push(row); row = []; f = ''; } else f += ch;
  }
  if (f !== '' || row.length) { row.push(f); rows.push(row); }
  return rows.filter(r => r.some(x => String(x).trim() !== ''));
}
$('btnLocOut').addEventListener('click', () => {
  const [si, r1, r2] = locFactorRows();
  const lines = [LOC_COLS.map(c => c[0]).join(',')];
  for (let r = r1; r <= r2; r++) if (!isBlank(E.g(si, r, 2))) lines.push(LOC_COLS.map(([, c]) => csvCell(E.g(si, r, c))).join(','));
  saveFile('Location factors.csv', new Blob([lines.join('\r\n') + '\r\n'], { type: 'text/csv' }), `Exported ${lines.length - 1} locations to Location factors.csv.`);
});
$('btnLocIn').addEventListener('click', () => $('locIn').click());
$('locIn').addEventListener('change', async e => {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  const rows = parseCsv(await f.text());
  if (rows.length < 2) { toast('That CSV has no rows.'); return; }
  const [si, r1, r2] = locFactorRows();
  const lab = new Map(LOC_COLS.map(([k, c]) => [str(E.g(si, 5, c)).toLowerCase().replace(/\s+/g, ' ').trim(), k]));
  const keys = rows[0].map(h => { const t = String(h).toLowerCase().replace(/\s+/g, ' ').trim(); return LOC_COLS.some(c => c[0] === t) ? t : lab.get(t) || null; });
  if (!keys.includes('name') && !(keys.includes('code') && keys.includes('state'))) { toast('The CSV needs a "name" column (or "code" and "state"). Export the table here to see the layout.', 7000); return; }
  const byName = new Map(), byCode = new Map();
  for (let r = r1; r <= r2; r++) { byName.set(str(E.g(si, r, 2)).toLowerCase(), r); byCode.set(`${str(E.g(si, r, 5))}|${str(E.g(si, r, 3))}`, r); }
  const colOf = Object.fromEntries(LOC_COLS);
  let hit = 0, vals = 0; const miss = [];
  for (const row of rows.slice(1)) {
    const rec = Object.fromEntries(keys.map((k, i) => [k, row[i]]).filter(([k]) => k));
    const r = byName.get(String(rec.name || '').trim().toLowerCase()) || byCode.get(`${String(rec.code || '').trim()}|${String(rec.state || '').trim()}`);
    if (!r) { miss.push(rec.name || rec.code || '?'); continue; }
    hit++;
    for (const [k, raw] of Object.entries(rec)) {
      const key = KEY(si, r, colOf[k]); if (!INPUTS.has(key) || k === 'ur') continue;
      const t = String(raw ?? '').trim();
      let v = t === '' ? null : ['name', 'state', 'type', 'code', 'note'].includes(k) ? t : Number(t.replace(/[$,%\s]/g, '')) / (/%$/.test(t) ? 100 : 1);
      if (typeof v === 'number' && !isFinite(v)) continue;
      if (v !== (E.vals.get(key) ?? null)) { E.setInput(key, v); vals++; }
    }
  }
  LOCS = null; const dl = $('loclist'); if (dl) dl.remove();
  recalcAll();
  toast(`Updated ${hit} location${hit === 1 ? '' : 's'} (${vals} value${vals === 1 ? '' : 's'} changed).${miss.length ? ` ${miss.length} row${miss.length === 1 ? '' : 's'} not in the table: ${miss.slice(0, 3).join('; ')}${miss.length > 3 ? '…' : ''}. New metros need the Excel workbook.` : ''}`, 9000);
});

/* ------------------------------------------------------------ Excel import / export */
const NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const parseXml = s => new DOMParser().parseFromString(s, 'application/xml');
function relPath(t) { if (t.startsWith('/')) return t.slice(1); return 'xl/' + t.replace(/^\.\//, ''); }
async function readWorkbook(file) {
  const zip = await JSZip.loadAsync(await file.arrayBuffer());
  const wbx = parseXml(await zip.file('xl/workbook.xml').async('string'));
  const rels = parseXml(await zip.file('xl/_rels/workbook.xml.rels').async('string'));
  const tgt = {};
  for (const r of rels.getElementsByTagName('Relationship')) tgt[r.getAttribute('Id')] = relPath(r.getAttribute('Target'));
  const strings = [];
  const sstF = zip.file('xl/sharedStrings.xml');
  if (sstF) { const sst = parseXml(await sstF.async('string')); for (const si of sst.getElementsByTagName('si')) { let t = ''; for (const x of si.getElementsByTagName('t')) t += x.textContent; strings.push(t); } }
  const sheets = {};
  for (const s of wbx.getElementsByTagName('sheet')) {
    const rid = s.getAttribute('r:id') || s.getAttributeNS('http://schemas.openxmlformats.org/officeDocument/2006/relationships', 'id');
    const name = s.getAttribute('name');
    if (!(name in SI)) continue;
    const path = tgt[rid];
    const doc = parseXml(await zip.file(path).async('string'));
    const cells = new Map();
    for (const c of doc.getElementsByTagName('c')) cells.set(c.getAttribute('r'), c);
    sheets[name] = { path, doc, cells };
  }
  return { name: file.name, zip, wbx, sheets, strings };
}
function xmlValue(c, strings) {
  if (!c) return null;
  const t = c.getAttribute('t');
  const vEl = c.getElementsByTagName('v')[0];
  if (t === 'inlineStr') { let s = ''; for (const x of c.getElementsByTagName('t')) s += x.textContent; return s; }
  if (!vEl) return null;
  const raw = vEl.textContent;
  if (t === 's') return strings[+raw] ?? '';
  if (t === 'str') return raw;
  if (t === 'b') return raw === '1';
  if (t === 'e') return { err: raw };
  const n = Number(raw);
  return isNaN(n) ? raw : n;
}
// a current-layout file: every cell that is not a formula (inputs, and labels or figures changed in Excel), and the template
// cells it leaves empty
function currentPairs(wb) {
  const keys = new Set();
  for (const [name, sh] of Object.entries(wb.sheets)) {
    const si = SI[name]; if (si === undefined) continue;
    for (const [addr, el] of sh.cells) { if (el.getElementsByTagName('f').length) continue; const [r, c] = parseA1(addr), k = KEY(si, r, c); if (EDITABLE(k)) keys.add(k); }
  }
  for (const k of E.base.keys()) if (EDITABLE(k)) keys.add(k);
  return [...keys].map(k => [addrOf(k), k, null, null]);
}
async function openWorkbook(file) {
  let wb;
  if (typeof JSZip === 'undefined') { toast('The Excel reader did not load. Check the connection and reload the page.'); return; }
  try { wb = await readWorkbook(file); } catch (e) { toast('That file could not be read as an Excel workbook.'); return; }
  const ws = wb.sheets['Wall Schedule'], ps = wb.sheets['Project Setup'];
  const sig = ws && ps && /^wall$/i.test(String(xmlValue(ws.cells.get('B5'), wb.strings))) && /market|location/i.test(String(xmlValue(ps.cells.get('B9'), wb.strings)));
  if (!sig) { toast('This does not look like the retaining-wall workbook (v1.2 to v1.8). Nothing was loaded.', 6000); return; }
  const v12 = !wb.sheets.Locations, v13 = !v12 && !wb.sheets.Profitability, v14 = !v12 && !v13 && !wb.sheets['Company Profile'];
  const v15 = !v12 && !v13 && !v14 && !wb.sheets['Geotechnical Check'];
  const v16 = !v12 && !v13 && !v14 && !v15 && !wb.sheets.Pavers;
  const v17 = !v12 && !v13 && !v14 && !v15 && !v16 && !wb.sheets['Geo Bearing Capacity'];
  // a v1.8 workbook saved before soil nail and sheet pile walls were priced lacks their rows: its inputs load at their own
  // addresses, and Save writes a new workbook with the rows
  const pre101 = !(v12 || v13 || v14 || v15 || v16 || v17) && !(wb.sheets.Lists && wb.sheets.Lists.cells.get('B11') && wb.sheets.Takeoff && wb.sheets.Takeoff.cells.get('B140'));
  const older = v12 || v13 || v14 || v15 || v16 || v17;
  const fromVer = v12 ? 'v1.2' : v13 ? 'v1.3' : v14 ? 'v1.4' : v15 ? 'v1.5' : v16 ? 'v1.6' : v17 ? 'v1.7' : '';
  const hadEdits = E.overrides.size > 0;
  const keepCo = older ? companyEdits() : [];
  STAFF = WallStaff.fresh(false);   // a workbook opens at the price it was saved with
  E.resetInputs();
  for (const [k, v] of keepCo) E.setInput(k, v);
  let n = 0;
  // Current files: every input at its own address. Older files: each input at its current address, one version at a time;
  // a v1.2 file goes v1.2 -> v1.3 first and its union market becomes its location. [file address, key, address the version
  // steps start from, the version they start from]
  const pairs = v12 ? Object.entries(MIG.map).map(([a12, a13]) => [a12, keyOf(upAddr(a13, '1.3') || ''), a13, '1.3'])
    : v13 ? Object.keys(MIG13.map).map(a13 => [a13, keyOf(upAddr(a13, '1.3') || ''), a13, '1.3'])
    : v14 ? Object.keys(MIG14.map).map(a14 => [a14, keyOf(upAddr(a14, '1.4') || ''), a14, '1.4'])
    : v15 ? Object.keys(MIG15.map).map(a15 => [a15, keyOf(upAddr(a15, '1.5') || ''), a15, '1.5'])
    : v16 ? Object.keys(MIG16.map).map(a16 => [a16, keyOf(upAddr(a16, '1.6') || ''), a16, '1.6'])
    : v17 ? Object.keys(MIG17.map).map(a17 => [a17, keyOf(upAddr(a17, '1.7') || ''), a17, '1.7'])
    : currentPairs(wb);
  for (const [addr, k0, chainAddr, chainFrom] of pairs) {
    const market = v12 && k0 === E.nameKey('SelMarket');
    if (k0 === null || k0 === undefined || (!EDITABLE(k0) && !market)) continue;
    const i = addr.lastIndexOf('!'), sh = wb.sheets[addr.slice(0, i)]; if (!sh) continue;
    const el = sh.cells.get(addr.slice(i + 1));
    if (el && el.getElementsByTagName('f').length) continue;
    let v = xmlValue(el, wb.strings), k = k0;
    if (v && typeof v === 'object') continue;
    if (market) { k = E.nameKey('SelLoc'); v = cbaLocation(v); if (!v) continue; }
    if (chainAddr && staleDefault(chainAddr, v, chainFrom)) continue;
    const was = E.base.get(k) ?? null;
    if (v !== was && !(typeof v === 'number' && typeof was === 'number' && Math.abs(v - was) < 1e-12)) { E.setInput(k, v); n++; }
  }
  E.recalc();
  const t = M.names.BidPrice, bcell = wb.sheets[SHEETS[t[0]].name]?.cells.get(colL(t[2]) + t[1]);
  const saved = xmlValue(bcell, wb.strings);
  const bid = nm('BidPrice');
  loaded = older || pre101 ? null : wb;
  upgradedFrom = older || pre101 ? wb.name : null;
  baseline = readiness().ok ? bid : null;
  $('btnSave').disabled = false; $('btnSave').title = older || pre101 ? 'Save as a new v1.8 workbook' : `Write your changes into ${wb.name}`;
  recalcAll();
  const ok = readiness().ok;
  const match = ok && typeof saved === 'number' ? (Math.abs(saved - bid) < 0.01 ? ' It matches the price Excel saved.' : ` Excel last saved ${money(saved)}; open and save it in Excel to refresh.`) : '';
  toast(`Loaded ${wb.name}${older ? ` (${fromVer} layout, carried into v1.8; Save writes a new v1.8 workbook)` : pre101 ? ' (made before soil nail, sheet pile and agency soldier pile walls were priced; Save writes a new workbook with them)' : ''}. ${ok ? `Bid ${money(bid)}.` : 'Some project fields are blank, so there is no bid yet.'}${older ? '' : match}${hadEdits ? ' Edits made here before opening it were replaced by the file\'s values.' : ''}`, 9000);
}
function setXmlCell(sh, addr, v, keepFormula) {
  const doc = sh.doc;
  let c = sh.cells.get(addr);
  if (!c) {
    if (v === null) return;
    const [r, col] = parseA1(addr);
    const sd = doc.getElementsByTagNameNS(NS, 'sheetData')[0];
    let row = null;
    for (const x of sd.getElementsByTagNameNS(NS, 'row')) { const rn = +x.getAttribute('r'); if (rn === r) { row = x; break; } if (rn > r) { row = doc.createElementNS(NS, 'row'); row.setAttribute('r', r); sd.insertBefore(row, x); break; } }
    if (!row) { row = doc.createElementNS(NS, 'row'); row.setAttribute('r', r); sd.appendChild(row); }
    c = doc.createElementNS(NS, 'c'); c.setAttribute('r', addr);
    let before = null; for (const x of row.getElementsByTagNameNS(NS, 'c')) { if (parseA1(x.getAttribute('r'))[1] > col) { before = x; break; } }
    row.insertBefore(c, before);
    sh.cells.set(addr, c);
  }
  for (const ch of [...c.childNodes]) { if (ch.nodeType === 1 && (ch.localName === 'v' || ch.localName === 'is' || (!keepFormula && ch.localName === 'f'))) c.removeChild(ch); }
  c.removeAttribute('t');
  if (v === null || v === undefined) return;
  if (typeof v === 'object' && v.code) { c.setAttribute('t', 'e'); const x = doc.createElementNS(NS, 'v'); x.textContent = v.code; c.appendChild(x); return; }
  if (typeof v === 'number') { const x = doc.createElementNS(NS, 'v'); x.textContent = String(v); c.appendChild(x); return; }
  if (typeof v === 'boolean') { c.setAttribute('t', 'b'); const x = doc.createElementNS(NS, 'v'); x.textContent = v ? '1' : '0'; c.appendChild(x); return; }
  if (keepFormula) { c.setAttribute('t', 'str'); const x = doc.createElementNS(NS, 'v'); x.textContent = v; c.appendChild(x); return; }
  c.setAttribute('t', 'inlineStr');
  const is = doc.createElementNS(NS, 'is'), t = doc.createElementNS(NS, 't');
  t.setAttribute('xml:space', 'preserve'); t.textContent = v; is.appendChild(t); c.appendChild(is);
}
let upgradedFrom = null;      // name of an older (v1.2 to v1.7) workbook opened here; saving writes a new v1.8 workbook
// The blank v1.8 workbook: template.xlsx where it is served (Bidline), otherwise template.js (base64, loaded on first use)
async function templateBlob() {
  const isZip = async b => { const h = new Uint8Array(await b.slice(0, 2).arrayBuffer()); return h[0] === 0x50 && h[1] === 0x4b; };
  if (HOST === 'bidline') try { const r = await fetch('template.xlsx'); if (r.ok) { const b = await r.blob(); if (await isZip(b)) return b; } } catch (e) { /* fall back to template.js */ }
  if (!window.WALL_TEMPLATE_B64) await new Promise(res => { const sc = document.createElement('script'); sc.src = 'template.js'; sc.onload = sc.onerror = res; document.head.appendChild(sc); });
  if (!window.WALL_TEMPLATE_B64) return null;
  const bin = atob(window.WALL_TEMPLATE_B64), u = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) u[i] = bin.charCodeAt(i);
  return new Blob([u]);
}
async function saveWorkbook() {
  if (!loaded) {
    if (!readiness().ok && !upgradedFrom) { toast('Fill in the project first, or open your workbook to write into it.', 6000); return; }
    try {
      const b = await templateBlob(); if (!b) throw new Error('no template');
      loaded = await readWorkbook(new File([b], 'template.xlsx'));
      loaded.fromTemplate = true;
    } catch (e) { toast('The workbook template could not be loaded. Open your workbook first; the app writes your changes into it.', 7000); return; }
  }
  const wb = loaded;
  let n = 0;
  for (const k of new Set([...M.inputs, ...E.overrides.keys()])) {
    if (!EDITABLE(k)) continue;
    const si = Math.floor(k / 10000000), r = Math.floor(k / 1000) % 10000, c = k % 1000;
    const sh = wb.sheets[SHEETS[si].name]; if (!sh) continue;
    const addr = colL(c) + r, el = sh.cells.get(addr);
    if (el && el.getElementsByTagName('f').length) continue;
    const v = E.vals.get(k) ?? null, was = xmlValue(el, wb.strings);
    if (v === was || (typeof v === 'number' && typeof was === 'number' && Math.abs(v - was) < 1e-12)) continue;
    setXmlCell(sh, addr, v, false); n++;
  }
  // refresh cached results so the file reads correctly even before Excel recalculates
  for (const k of M.order) {
    const si = Math.floor(k / 10000000), r = Math.floor(k / 1000) % 10000, c = k % 1000;
    const sh = wb.sheets[SHEETS[si].name]; if (!sh) continue;
    const el = sh.cells.get(colL(c) + r);
    if (el && el.getElementsByTagName('f').length) setXmlCell(sh, colL(c) + r, E.vals.get(k) ?? null, true);
  }
  if (window.BidNames) await BidNames.workbook(wb, { NS, setXmlCell, parseXml });   // a Names tab every name cell reads
  let calc = wb.wbx.getElementsByTagNameNS(NS, 'calcPr')[0];
  if (!calc) { calc = wb.wbx.createElementNS(NS, 'calcPr'); wb.wbx.documentElement.appendChild(calc); }
  calc.setAttribute('fullCalcOnLoad', '1');
  const ser = new XMLSerializer();
  wb.zip.file('xl/workbook.xml', ser.serializeToString(wb.wbx));
  for (const sh of Object.values(wb.sheets)) wb.zip.file(sh.path, ser.serializeToString(sh.doc));
  if (wb.zip.file('xl/calcChain.xml')) wb.zip.remove('xl/calcChain.xml');
  const blob = await wb.zip.generateAsync({ type: 'blob', compression: 'DEFLATE', mimeType: 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet' });
  const out = upgradedFrom ? upgradedFrom.replace(/\.xls[xm]$/i, '').replace(/\s*-\s*v1\.[2-8]$/i, '') + ' - v1.8.xlsx'
    : wb.fromTemplate ? `${(str(nm('ProjName')).replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Retaining wall')} - estimate.xlsx` : wb.name.replace(/\.xls[xm]$/i, '') + ' - updated.xlsx';
  await saveFile(out, blob, `${n} changed cell${n === 1 ? '' : 's'} written into ${out}. Excel recalculates it on opening.`);
}
// Files leave the page through the viewer's downloads capability; a standalone copy of the page uses a plain browser download.
const IN_HOST = !!(window.claude && typeof window.claude.use === 'function');
const DL = IN_HOST ? Promise.resolve().then(() => window.claude.use('downloads')).catch(() => null) : Promise.resolve(null);
if (IN_HOST) DL.then(dl => {
  if (dl) return;
  for (const id of ['btnSave', 'btnPpt']) $(id).hidden = true;
  toast('Saving files is not available in this view. Open the page on claude.ai to build PowerPoints or save to Excel.', 7000);
});
const DL_MSG = {
  declined: 'Download cancelled.',
  rate_limited: 'A save prompt is already open. Finish it, then try again.',
  host_unavailable: 'This app cannot save files. Open the page in a browser or on a computer to save it.',
  extension_not_enabled: 'This file type cannot be saved in this view.',
  too_large: 'The file is too large to save here.',
};
async function saveFile(filename, blob, okMsg) {
  const dl = await DL;
  if (dl) {
    try { await dl.save({ filename, data: blob }); toast(okMsg || `Saved ${filename}.`); }
    catch (e) { const code = e && e.code; toast(DL_MSG[code] || `The download did not go through (${code || 'unavailable'}).`, 6000); }
    return;
  }
  if (IN_HOST) { toast('Saving files is not available in this view.'); return; }
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a'); a.href = url; a.download = filename; document.body.appendChild(a); a.click();
  setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 4000);
  toast(okMsg || `Saved ${filename}.`);
}
$('btnOpen').addEventListener('click', () => $('fileIn').click());
$('fileIn').addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; if (f) openWorkbook(f); });
document.addEventListener('dragover', e => { if (e.dataTransfer && [...e.dataTransfer.types].includes('Files')) e.preventDefault(); });
document.addEventListener('drop', e => { const f = e.dataTransfer && e.dataTransfer.files[0]; if (f && /\.xls[xm]$/i.test(f.name)) { e.preventDefault(); openWorkbook(f); } });
$('btnSave').addEventListener('click', () => saveWorkbook().catch(err => toast('Saving failed: ' + err.message)));

/* ------------------------------------------------------------ plan reading */
// A reading is {source, read_at, documents[], project{name,location,market,start_date}, walls[], scope[], geotech[], questions[]}.
const SYSTEMS = ['CIP Cantilever', 'SRW / Geogrid (MSE)', 'Soldier Pile & Lagging', 'Modular Block Gravity', 'Soil Nail', 'Sheet Pile'];
const SC = SI['Scope Checklist'];
// every row of the checklist (its SC_Item range: v1.7 has 113 items), by item number
function scopeRows() {
  const out = new Map(), t = M.names.SC_Item, r0 = t ? t[1] : 22, r1 = t ? t[3] : 125;
  for (let r = r0; r <= r1; r++) { const no = E.g(SC, r, 2); if (typeof no === 'number') out.set(no, { row: r, item: str(E.g(SC, r, 4)), sk: KEY(SC, r, 5), nk: KEY(SC, r, 8) }); }
  return out;
}
const posNum = v => { const n = typeof v === 'number' ? v : parseFloat(String(v ?? '').replace(/,/g, '')); return isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : null; };
function normalizeReading(R) {
  R = R || {};
  const SR = scopeRows();
  const walls = (Array.isArray(R.walls) ? R.walls : []).filter(w => w && w.id).map(w => {
    const type = SYSTEMS.includes(w.type) ? w.type : null;
    const lag = w.lagging === 'Timber + precast face' || (/timber|wood/i.test(w.lagging || '') && /precast|face|facing/i.test(w.lagging || '')) ? 'Timber + precast face'
      : /timber|wood/i.test(w.lagging || '') ? 'Timber' : /precast|concrete/i.test(w.lagging || '') ? 'Precast' : null;
    return { id: String(w.id).toUpperCase().replace(/\s+/g, '').slice(0, 12), type, location: w.location ? String(w.location).slice(0, 60) : null,
      length: posNum(w.length), avg_ht: posNum(w.avg_ht), max_ht: posNum(w.max_ht), cond: /^cut/i.test(w.cond || '') ? 'Cut' : /^fill/i.test(w.cond || '') ? 'Fill' : null,
      lagging: type === 'Soldier Pile & Lagging' ? lag : null, embed_ft: type === 'Sheet Pile' ? posNum(w.embed_ft) : null, rail: /^y/i.test(String(w.rail ?? '')) || w.rail === true ? 'Yes' : 'No', shoring_lf: posNum(w.shoring_lf),
      clear_w: posNum(w.clear_w), trees: posNum(w.trees) === null ? null : Math.round(posNum(w.trees)), pave_sf: posNum(w.pave_sf),
      stations: Array.isArray(w.profile) ? w.profile.filter(x => Array.isArray(x) && x.length >= 4 && x.every(n => typeof n === 'number' && isFinite(n))).length : 0,
      sheets: Array.isArray(w.sheets) ? w.sheets.map(String) : [], basis: w.basis && typeof w.basis === 'object' ? w.basis : {}, also: w.also && typeof w.also === 'object' ? w.also : {},
      confidence: ['high', 'medium', 'low'].includes(w.confidence) ? w.confidence : 'low' };
  });
  const STATUSES = ['Included', 'Switched off', 'Unit price', 'Alternate', 'Owner', 'By others', 'Excluded', 'Verify'];
  // a reading names each item: match on the name, so a reading made against another version's numbering (items added since
  // shift the numbers) still lands on the right row; the number is the fallback for a reading without names
  const byName = new Map([...SR].map(([no, sr]) => [sr.item.trim().toLowerCase(), no]));
  const noOf = x => { const k = x && x.item ? String(x.item).trim().toLowerCase() : ''; return k && byName.has(k) ? byName.get(k) : x && !x.item && SR.has(+x.no) ? +x.no : null; };
  const scope = (Array.isArray(R.scope) ? R.scope : []).filter(x => noOf(x) !== null).map(x => {
    const no = noOf(x), sr = SR.get(no);
    return { no, item: sr.item, current: str(E.g(SC, sr.row, 5)), status: STATUSES.includes(x.status) && INPUTS.has(sr.sk) ? x.status : null,
      notes: (Array.isArray(x.notes) ? x.notes : x.note ? [x.note] : []).map(n => String(n).slice(0, 240)).slice(0, 4), noteOk: INPUTS.has(sr.nk) };
  }).filter(x => x.status || (x.notes.length && x.noteOk));
  const P = R.project || {};
  return { source: str(R.source) || 'the plan reader', read_at: str(R.read_at), documents: (R.documents || []).map(String), walls, scope,
    project: { name: P.name ? String(P.name).slice(0, 90) : '', market: resolveLocation(P.market) || resolveLocation(P.location) || '', start_date: /^\d{4}-\d{2}-\d{2}/.test(P.start_date || '') ? P.start_date.slice(0, 10) : '' },
    geotech: (R.geotech || []).filter(g => g && g.finding).map(g => ({ topic: str(g.topic), finding: String(g.finding).slice(0, 300), basis: str(g.basis) })),
    soil: (R.soil || []).filter(x => x && x.label && x.display).map(x => ({ label: str(x.label).slice(0, 40), display: str(x.display).slice(0, 60), basis: str(x.basis).slice(0, 80) })),
    inputs: (R.inputs || []).filter(x => x && SOIL_INPUTS[x.name] && typeof x.value === 'number' && x.value >= SOIL_INPUTS[x.name][0] && x.value <= SOIL_INPUTS[x.name][1])
      .map(x => ({ name: x.name, label: SOIL_INPUTS[x.name][2], value: x.value, why: str(x.why).slice(0, 240), nf: SOIL_INPUTS[x.name][3] })),
    pavers: PAV ? (R.pavers || []).filter(q => q && q.id && PAV.systems.includes(q.system)).slice(0, 8).map(q => ({ id: str(q.id).slice(0, 8), desc: str(q.desc).slice(0, 60), system: q.system,
      use: PAV.uses.includes(q.use) ? q.use : 'Pedestrian', pattern: PAV.patterns.includes(q.pattern) ? q.pattern : PAV.patterns[0], area: posNum(q.area), geotextile: ['Yes', 'No'].includes(q.geotextile) ? q.geotextile : null,
      seal: q.seal === 'Yes' ? 'Yes' : 'No', why: [str(q.sheet), str(q.from)].filter(Boolean).join(': ').slice(0, 160) })) : [],
    questions: (R.questions || []).filter(q => q && (q.subject || q.question)).map(q => ({ subject: str(q.subject), question: str(q.question) })) };
}
let READING = null;
// the Pavers report: its input rows, found by their labels, and the choices its lists hold
const PAV = 'Pavers' in SI ? (() => {
  const s = SI.Pavers, at = re => findRow(s, 2, re), names = (re, n) => { const r = at(re); return [...Array(n)].map((_, i) => str(E.g(s, r + i, 2))); };
  return { s, desc: at(/^Description$/), system: at(/^Paver system$/), use: at(/^Use \(/), area: at(/^Paver area$/), edge: at(/^Edge needing/), pattern: at(/^Laying pattern$/), geotextile: at(/^Geotextile under/), seal: at(/^Clean & seal$/),
    systems: names(/^Concrete pavers 60 mm$/, 4), patterns: names(/^Running bond/, 5), uses: ['Pedestrian', 'Residential driveway', 'Vehicular / commercial'] };
})() : null;
const SOIL_INPUTS = { GEO_Reuse: [0, 1, 'Excavated soil reusable as backfill', '0%'], GEO_Slope: [0.25, 2, 'Temporary back-cut slope (H:V)', '0.00'],
  // Geotechnical Check soil values (Das & Sobhan methods) read from the soil report
  GT_G1: [90, 150, 'Backfill unit weight (pcf)', '0'], GT_Phi1: [20, 45, 'Backfill friction angle (deg)', '0'],
  GT_G2: [90, 150, 'Foundation soil unit weight (pcf)', '0'], GT_Phi2: [0, 45, 'Foundation soil friction angle (deg)', '0'],
  GT_C2: [0, 5000, 'Foundation soil cohesion (psf)', '#,##0'], GT_Qall: [500, 20000, 'Allowable bearing pressure (psf)', '#,##0'],
  GT_EFP: [20, 120, 'Active equivalent fluid pressure (pcf)', '0'], GT_Mu: [0.15, 0.9, 'Base friction coefficient', '0.00'],
  GT_Dw: [0, 100, 'Groundwater depth below grade (ft)', '0.0'], GT_Kh: [0, 0.6, 'Horizontal seismic coefficient kh', '0.00'] };
const siteItems = w => [w.shoring_lf && `${fmt(w.shoring_lf, '#,##0')} LF shoring`, w.trees && `${w.trees} trees`, w.pave_sf && `${fmt(w.pave_sf, '#,##0')} SF paving`,
  w.clear_w && `${fmt(w.clear_w, '0')} ft clearing`].filter(Boolean).join(' · ');
function openReading(R) {
  READING = normalizeReading(R);
  const Rd = READING;
  $('rdTitle').textContent = `Plans read by ${Rd.source}`;
  $('rdSub').textContent = [Rd.documents.join(', '), Rd.read_at && `read ${Rd.read_at}`].filter(Boolean).join(' · ');
  const v = (x, f) => x === null || x === undefined || x === '' ? '<span class="miss">—</span>' : esc(f ? f(x) : x);
  const tip = (w, k) => { const b = w.basis[k] || '', a = (w.also[k] || []).join('; '); return esc(b + (a ? `\nAlso read: ${a}` : '')); };
  const wrows = Rd.walls.map((w, i) => `<tr><td><input type="checkbox" data-w="${i}" checked aria-label="Use ${esc(w.id)}"></td><td><b>${esc(w.id)}</b></td>
    <td title="${tip(w, 'type')}">${v(w.type)}</td><td title="${tip(w, 'location')}">${v(w.location)}</td><td class="n" title="${tip(w, 'length')}">${v(w.length, x => fmt(x, '#,##0'))}</td>
    <td class="n" title="${tip(w, 'avg_ht')}">${v(w.avg_ht, x => fmt(x, '0.0'))}</td><td class="n" title="${tip(w, 'max_ht')}">${v(w.max_ht, x => fmt(x, '0.0'))}</td><td title="${tip(w, 'cond')}">${v(w.cond)}</td>
    <td>${w.type === 'Soldier Pile & Lagging' ? v(w.lagging) : '<span class="note">n/a</span>'}</td><td>${esc(w.rail)}</td><td>${esc(siteItems(w)) || '<span class="note">none</span>'}</td>
    <td><span class="conf ${w.confidence}">${w.confidence}</span></td></tr>`).join('');
  const P = Rd.project, pf = [P.name && `project "${P.name}"`, P.market && `location ${P.market}`, P.start_date && `field start ${fmt(W.toSerial(Date.parse(P.start_date + 'T00:00:00Z')), 'mmm d, yyyy')}`].filter(Boolean);
  $('rdBody').innerHTML = `
    <h3>Walls (${Rd.walls.length})</h3>
    ${Rd.walls.length ? `<div class="scroll"><table class="rd"><thead><tr><th></th><th>Wall</th><th>System</th><th>Location</th><th style="text-align:right">Length LF</th><th style="text-align:right">Avg ht</th><th style="text-align:right">Max ht</th><th>Cut/fill</th><th>Lagging</th><th>Rail</th><th>Site items</th><th>Confidence</th></tr></thead><tbody>${wrows}</tbody></table></div>
      <p class="note" style="margin:6px 0 0">Hover a value to see the sheet it came from. Applying replaces all eight wall rows${Rd.walls.length > 8 ? '; the estimator holds 8 walls, so ticked walls of one system and nearly one height are put on one row, with their lengths added and the height averaged by length' : ''}. Difficulty is set to 1.00; site items the drawings don't mention start at zero.</p>`
      : '<p class="note">No retaining walls were found.</p>'}
    ${pf.length ? `<h3>Project</h3><ul class="rdl"><li><input type="checkbox" id="rdProj" checked aria-label="Fill the project fields"><span>Fill in ${esc(pf.join(', '))}</span></li></ul>` : ''}
    <h3>Scope checklist (${Rd.scope.length})</h3>
    ${Rd.scope.length ? `<ul class="rdl">${Rd.scope.map((x, i) => `<li><input type="checkbox" data-s="${i}" checked aria-label="Apply to item ${x.no}"><span><b>#${x.no} ${esc(x.item)}</b>: ${x.status && x.status !== x.current ? `${esc(x.current)} → <b>${esc(x.status)}</b>` : `stays ${esc(x.current)}`}${x.noteOk && x.notes.length ? ', note added' : ''}</span>${x.notes.length ? `<span class="sub">${x.notes.map(esc).join('<br>')}</span>` : ''}</li>`).join('')}</ul>`
      : '<p class="note">No notes matched the scope checklist.</p>'}
    ${Rd.pavers.length ? `<h3>Pavers (${Rd.pavers.length})</h3><ul class="rdl">${Rd.pavers.map((q, i) => `<li><input type="checkbox" data-p="${i}" ${q.area ? 'checked' : ''} aria-label="Price ${esc(q.id)}"><span><b>${esc(q.id)} ${esc(q.desc)}</b>: ${q.area ? `${esc(fmt(q.area, '#,##0'))} SF` : 'area not read'}, ${esc(q.system)}, ${esc(q.use.toLowerCase())}, ${esc(q.pattern.toLowerCase())}</span><span class="sub">${esc(q.why)}</span></li>`).join('')}</ul>
      <p class="note" style="margin:6px 0 0">Applying puts the ticked areas on the <a href="#report/pavers">Pavers</a> report, where the edge length, cuts and base depth can be set, and adds them to the bid. Untick them if someone else carries the paving.</p>` : ''}
    ${Rd.inputs.length ? `<h3>Estimate inputs from the soil report</h3><ul class="rdl">${Rd.inputs.map((x, i) => `<li><input type="checkbox" data-i="${i}" checked aria-label="Change ${esc(x.label)}"><span><b>${esc(x.label)}</b>: ${esc(fmt(nm(x.name), x.nf))} → <b>${esc(fmt(x.value, x.nf))}</b></span><span class="sub">${esc(x.why)}</span></li>`).join('')}</ul>` : ''}
    ${Rd.soil.length ? `<h3>Soil report values</h3><ul class="rdl">${Rd.soil.map(x => `<li><span></span><span><b>${esc(x.label)}</b>: ${esc(x.display)}</span><span class="sub">${esc(x.basis)}</span></li>`).join('')}</ul>` : ''}
    ${Rd.geotech.length ? `<h3>Soil report (${Rd.geotech.length})</h3><ul class="rdl">${Rd.geotech.map(g => `<li><span></span><span><b>${esc(g.topic)}</b>: ${esc(g.finding)}</span>${g.basis ? `<span class="sub">${esc(g.basis)}</span>` : ''}</li>`).join('')}</ul>` : ''}
    ${Rd.questions.length ? `<h3>Open questions (${Rd.questions.length})</h3><ul class="rdl">${Rd.questions.map(q => `<li><span></span><span><b>${esc(q.subject)}</b>${q.question ? `: ${esc(q.question)}` : ''}</span></li>`).join('')}</ul>
      <p class="note" style="margin:6px 0 0">${HOST === 'bidline' ? 'Draft these as RFIs on the Bidline project\'s Retaining walls tab.' : 'Send these to the engineer before you bid.'}</p>` : ''}`;
  $('rdApply').hidden = false;
  $('readModal').classList.add('on');
  $('rdApply').focus();
}
// The estimator holds 8 walls. More than that: walls of one system, side and lagging share a row, the two nearest in height first.
function fitWalls(list, most) {
  const rows = list.map(w => ({ ...w, ids: [w.id] })), left = [];
  const same = (a, b) => a.length > 0 && b.length > 0 && a.avg_ht > 0 && b.avg_ht > 0 && a.type && ['type', 'cond', 'lagging', 'rail'].every(k => (a[k] || '') === (b[k] || ''));
  while (rows.length > most) {
    let best = null;
    for (let i = 0; i < rows.length; i++) for (let j = i + 1; j < rows.length; j++) if (same(rows[i], rows[j])) {
      const d = Math.abs(rows[i].avg_ht - rows[j].avg_ht); if (!best || d < best[0] - 1e-9) best = [d, i, j];
    }
    if (!best) { left.push(...rows.splice(most)); break; }
    const [, i, j] = best, a = rows[i], b = rows[j], L = a.length + b.length, sum = k => (a[k] || 0) + (b[k] || 0);
    const ids = [...a.ids, ...b.ids], rank = { low: 0, medium: 1, high: 2 };
    rows[i] = { ...a, ids, id: ids[0] + ids.slice(1).map(x => ', ' + x.replace(/^RW-/, '')).join(''), length: Math.round(L * 10) / 10,
      avg_ht: Math.round((a.length * a.avg_ht + b.length * b.avg_ht) / L * 100) / 100, max_ht: Math.max(a.max_ht || 0, b.max_ht || 0) || null,
      location: [a.location, b.location].filter(Boolean).join('; ').slice(0, 80) || null, embed_ft: a.embed_ft && b.embed_ft ? Math.round((a.length * a.embed_ft + b.length * b.embed_ft) / L * 100) / 100 : null, trees: sum('trees'), pave_sf: sum('pave_sf'), shoring_lf: sum('shoring_lf'),
      clear_w: Math.max(a.clear_w || 0, b.clear_w || 0), sheets: [...new Set([...a.sheets, ...b.sheets])], confidence: rank[a.confidence] <= rank[b.confidence] ? a.confidence : b.confidence };
    rows.splice(j, 1);
  }
  return { rows, left };
}
function applyReading() {
  const Rd = READING; if (!Rd) return;
  const ticked = [...$('rdBody').querySelectorAll('[data-w]:checked')].map(x => Rd.walls[+x.dataset.w]), fitted = fitWalls(ticked, 8), wsel = fitted.rows;
  const set = (k, v) => { if (INPUTS.has(k)) E.setInput(k, v === undefined ? null : v); };
  if (Rd.walls.length) {
    WALL_ROWS.forEach((r, i) => {
      const w = wsel[i], c = col => KEY(WS, r, col);
      if (!w) { set(c(2), `RW-${i + 1}`); for (let col = 3; col <= 19; col++) set(c(col), blankOf(c(col))); return; }
      set(c(2), w.id); set(c(3), w.location); set(c(4), w.type || 'None'); set(c(5), w.length); set(c(6), w.avg_ht); set(c(7), w.max_ht); set(c(8), w.cond);
      set(c(9), w.type ? 1 : null); set(c(10), w.type === 'Soldier Pile & Lagging' ? w.lagging : w.type ? 'n/a' : null);
      set(c(12), w.clear_w || 0); set(c(13), w.trees || 0); set(c(14), w.pave_sf || 0); set(c(15), w.shoring_lf || 0); set(c(16), w.rail); set(c(18), w.embed_ft || null); set(c(19), null);
      set(c(17), `From the plans: ${w.sheets.join(', ') || 'see reading'} (${w.confidence} confidence)`);
    });
  }
  const pj = $('rdProj');
  if (pj && pj.checked) {
    const P = Rd.project;
    if (P.name) set(E.nameKey('ProjName'), P.name);
    if (P.market) set(E.nameKey('SelLoc'), P.market);
    if (P.start_date) set(E.nameKey('StartDate'), W.toSerial(Date.parse(P.start_date + 'T00:00:00Z')));
  }
  const SR = scopeRows();
  let ns = 0;
  for (const x of [...$('rdBody').querySelectorAll('[data-s]:checked')].map(x => Rd.scope[+x.dataset.s])) {
    const sr = SR.get(x.no);
    if (x.status) set(sr.sk, x.status);
    if (x.noteOk && x.notes.length) set(sr.nk, ('From the plans: ' + x.notes.join(' | ')).slice(0, 300));
    ns++;
  }
  let ni = 0;
  for (const x of [...$('rdBody').querySelectorAll('[data-i]:checked')].map(x => Rd.inputs[+x.dataset.i])) { set(E.nameKey(x.name), x.value); ni++; }
  const psel = [...$('rdBody').querySelectorAll('[data-p]:checked')].map(x => Rd.pavers[+x.dataset.p]);
  if (Rd.pavers.length) for (let i = 0; i < 8; i++) {
    const q = psel[i], c = r => KEY(PAV.s, r, 5 + i);
    set(c(PAV.desc), q ? `${q.id} ${q.desc}` : null); set(c(PAV.system), q ? q.system : 'None'); set(c(PAV.area), q ? q.area || 0 : 0); set(c(PAV.edge), null);
    if (q) { set(c(PAV.use), q.use); set(c(PAV.pattern), q.pattern); set(c(PAV.seal), q.seal); if (q.geotextile) set(c(PAV.geotextile), q.geotextile); }
  }
  // A reading prices a new job, so the after-award and history tabs drop the shipped sample job's records (job cost,
  // change orders, pay application, certified payroll, bid history), as "Wipe model" does. Records someone entered stay.
  for (const [k, v] of recordKeys()) if (!E.overrides.has(k) && (E.base.has(k) ? E.base.get(k) : null) !== v) E.setInput(k, v);
  $('readModal').classList.remove('on');
  E.recalc(); baseline = null;
  recalcAll(); go('overview');
  const st = readiness();
  toast(`Applied ${ticked.length - fitted.left.length} wall${ticked.length - fitted.left.length === 1 ? '' : 's'}${fitted.left.length || wsel.length < ticked.length ? ` on ${wsel.length} rows` : ''}${fitted.left.length ? `, NOT ${fitted.left.map(w => w.id).join(', ')}: no room for ${fitted.left.length === 1 ? 'it' : 'them'}` : ''}${psel.length ? `, ${psel.length} paver area${psel.length === 1 ? '' : 's'}` : ''}, ${ns} scope item${ns === 1 ? '' : 's'}${ni ? ` and ${ni} soil input${ni === 1 ? '' : 's'}` : ''} from ${Rd.source}. ${st.ok ? 'Check the Verify items on the Scope Checklist.' : 'Still needed: ' + st.miss.slice(0, 3).join('; ') + '.'}`, 9000);
}
$('rdCancel').addEventListener('click', () => $('readModal').classList.remove('on'));
$('readModal').addEventListener('keydown', e => { if (e.key === 'Escape') $('readModal').classList.remove('on'); });
$('rdApply').addEventListener('click', () => applyReading());

// Bidline Offline serves this page at /walls/?pid=<project>: the reading and the saved estimate live with the project
async function bidlineProjectPicker() {
  try {
    const list = await (await fetch('/api/projects')).json();
    const ws = list.filter(p => p.kind === 'walls'), other = list.filter(p => p.kind !== 'walls');
    $('rdTitle').textContent = 'Choose a Bidline project';
    $('rdSub').textContent = 'Its drawings are read on the Bidline project page; the estimate you build here is saved with the project.';
    const li = p => `<li><span></span><span><a href="/walls/?pid=${encodeURIComponent(p.id)}">${esc(p.name)}</a> <span class="note">${p.kind === 'walls' ? 'retaining walls' : 'retail fit-out'} · ${esc(p.created)}</span></span></li>`;
    $('rdBody').innerHTML = (ws.length ? `<h3>Retaining-wall projects</h3><ul class="rdl">${ws.map(li).join('')}</ul>` : '<p class="note">No retaining-wall projects yet. Create one in Bidline, upload the civil set and the soil report, and press Read.</p>')
      + (other.length ? `<h3>Other projects</h3><ul class="rdl">${other.map(li).join('')}</ul>` : '');
    $('rdApply').hidden = true;
    $('readModal').classList.add('on');
  } catch (e) { toast('Bidline did not answer.'); }
}
async function loadBidline() {
  const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/walls`);
  if (!r.ok) throw new Error(r.status);
  BL = await r.json();
  return BL;
}
async function hostStart() {
  if (HOST !== 'bidline') return;
  const rb = $('btnRead');
  rb.hidden = false; rb.textContent = 'Plans from Bidline';
  $('btnSave').disabled = false; $('btnSave').title = 'Save this estimate as an Excel workbook';
  if (!PID) { rb.onclick = bidlineProjectPicker; return; }
  const back = $('btnBack');
  back.hidden = false; back.href = `/#p/${encodeURIComponent(PID)}/walls`;
  const cb = $('btnChanges');
  if (cb) { cb.hidden = false; cb.onclick = importBidlineChanges; }
  rb.onclick = async () => {
    try { const d = await loadBidline(); if (d.reading) openReading({ ...d.reading, source: 'Bidline Offline' }); else toast('Bidline has not read walls for this project yet. Upload the civil set and press Read on the project page.', 7000); }
    catch (e) { toast('Bidline did not answer.'); }
  };
  try {
    const d = await loadBidline();
    seenReading = (d.reading && d.reading.read_at) || null;
    back.textContent = `← ${d.info && d.info.name ? d.info.name : 'Bidline project'}`;
    if (d.info && d.info.kind && KIND_LABEL[d.info.kind]) { KIND = d.info.kind; refreshHeader(); }
    if (d.state && Array.isArray(d.state.overrides)) {
      if ((d.state.model || '1.2') === MODEL_VER) E.resetInputs(); else resetKeepCompany();
      for (const [k, v] of migrateEntries(d.state.overrides, d.state.model || '1.2')) E.setInput(k, v);
      staffIn(d.state.staff);
      E.recalc(); baseline = readiness().ok ? nm('BidPrice') : null;
      refreshHeader(); rerender();
      toast(`Loaded the estimate saved in Bidline${d.state.saved ? ' on ' + d.state.saved : ''}.`);
    } else {
      STAFF = WallStaff.fresh(true);
      // a new project: its name, location, start date and labor basis from the start screen go on Setup
      const i = d.info || {}, put = (n, v) => { const k = E.nameKey(n); if (k !== undefined && k !== null && INPUTS.has(k) && v !== undefined && v !== null && v !== '') E.setInput(k, v); };
      put('ProjName', i.name);
      put('SelLoc', i.location ? resolveLocation(i.location) : null);
      if (/^\d{4}-\d{2}-\d{2}/.test(i.start_date || '')) put('StartDate', W.toSerial(Date.parse(i.start_date.slice(0, 10) + 'T00:00:00Z')));
      if (i.labor === 'Open shop') put('UnionScale', 0);
      E.recalc(); refreshHeader(); rerender();
    }
    if (PID && window.BidNames) await BidNames.attach({ E, keyOf, addrOf, FORMULA, model: 'walls', pid: PID, toast, refresh: () => { E.recalc(); refreshHeader(); rerender(); } });   // contractor names
    E.recalc(); refreshHeader(); rerender();
    // the plans read for this project, when they are newer than the estimate saved with it
    if (d.reading && (d.reading.walls || []).length && (!d.state || noWalls() || (d.reading.read_at && d.state.saved && d.reading.read_at > d.state.saved)))
      openReading({ ...d.reading, source: 'Bidline Offline' });
  } catch (e) { toast('Bidline did not answer; this estimate will not be saved to the project.', 7000); }
}

// Bidline's forecast items (addendum changes, change orders, RFI cost impacts, carried scope allowances) go into the
// Change Orders tab's PCO log as subcontract-dollar lines, so the estimator's own change-order totals, job cost and EAC carry them.
async function importBidlineChanges() {
  let items;
  try { items = await (await fetch(`/api/projects/${encodeURIComponent(PID)}/forecast/pcos`)).json(); }
  catch (e) { toast('Bidline did not answer.'); return; }
  if (!Array.isArray(items) || !items.length) { toast('Bidline has no priced changes for this project yet (addenda, change orders, RFI cost impacts or carried scope allowances).', 7000); return; }
  const si = SI['Change Orders'], rows = [13, 14, 15, 16, 17, 18, 19, 20];
  const set = (r, c, v) => { const k = KEY(si, r, c); if (INPUTS.has(k)) E.setInput(k, v); };
  const desc = r => { const v = E.vals.get(KEY(si, r, 3)); return v == null ? '' : String(v); };
  const ours = r => /^(ADD|CO|RFI|G|REM)-/.test(desc(r)) || desc(r).startsWith('Bidline: ');
  let free = rows.filter(r => !desc(r) || ours(r) || !E.overrides.has(KEY(si, r, 3)));   // empty, ours, or the shipped sample job
  if (free.length < items.length && !confirm(`The PCO log has room for ${free.length} of ${items.length} Bidline items without overwriting your own lines. Overwrite from the first row?`)) items = items.slice(0, free.length);
  else if (free.length < items.length) free = rows;
  items.slice(0, free.length).forEach((it, i) => {
    const r = free[i];
    set(r, 3, ('Bidline: ' + it.desc).slice(0, 90)); set(r, 4, it.reason); set(r, 5, it.status);
    for (const c of [6, 7, 8, 10, 12]) set(r, c, 0);
    set(r, 13, it.sub);
  });
  // the shipped sample job's PCO lines that were not overwritten are cleared, so the log holds only this project's items
  for (const r of free.slice(items.length)) if (!E.overrides.has(KEY(si, r, 3))) for (let c = 3; c <= 13; c++) { const k = KEY(si, r, c); if (INPUTS.has(k)) E.setInput(k, blankOf(k)); }
  E.recalc(); recalcAll(); go(slug('Change Orders'));
  toast(`Added ${Math.min(items.length, free.length)} Bidline change item${items.length === 1 ? '' : 's'} to the PCO log as subcontract dollars. Save the estimate to keep them.`, 8000);
}

/* ------------------------------------------------------------ PowerPoint */
const SECTIONS = [['summary', 'Summary, walls and bid build-up', true], ['prices', 'Prices by wall, system and segment', true],
  ['profit', 'Profitability: P&L, break-even, sensitivity, returns', true], ['labor', 'Labor and union markets', true],
  ['risk', 'Risk, scope and bid-form prices', true], ['schedule', 'Phased build-out and procurement', true], ['cash', 'Cash flow and model checks', true],
  ['guide', 'Field guide: systems, plan and soil-report review, lead times', false]];
$('btnPpt').addEventListener('click', () => {
  const st = readiness();
  if (!st.ok) { toast(`Fill in the project first. Still needed: ${st.miss.slice(0, 3).join('; ')}${st.miss.length > 3 ? '; and more in Setup' : ''}.`, 8000); Shell.go('setup'); return; }
  $('pTitle').value = $('pTitle').value || 'Retaining wall bid proposal';
  $('pFor').value = str(nm('ClientName'));
  $('pBy').value = str(nm('CO_Name')) || str(nm('PreparedBy'));
  $('pSections').innerHTML = SECTIONS.map(([k, label, on]) => `<label><input type="checkbox" value="${k}"${on ? ' checked' : ''}>${esc(label)}</label>`).join('');
  $('pptModal').classList.add('on');
  $('pGo').focus();
});
$('pCancel').addEventListener('click', () => $('pptModal').classList.remove('on'));
$('pptModal').addEventListener('keydown', e => { if (e.key === 'Escape') $('pptModal').classList.remove('on'); });
$('pGo').addEventListener('click', async () => {
  const secs = [...$('pSections').querySelectorAll('input:checked')].map(i => i.value);
  const btn = $('pGo'); btn.disabled = true; btn.textContent = 'Building…';
  try {
    const { blob, slides } = await window.WallDeck.build({ E, M, SI, W, title: $('pTitle').value, preparedFor: $('pFor').value, preparedBy: $('pBy').value, company: str(nm('CO_Name')), sections: secs, findRow });
    $('pptModal').classList.remove('on');
    const fname = `${str(nm('ProjName')).replace(/^SAMPLE\s*-\s*/i, '').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Retaining wall bid'} - bid deck.pptx`;
    await saveFile(fname, blob, `PowerPoint ready: ${slides} slides, ${fname}.`);
  } catch (err) { toast('The PowerPoint could not be built: ' + err.message, 7000); console.error(err); }
  btn.disabled = false; btn.textContent = 'Build and download';
});

/* ------------------------------------------------------------ start */
$('paper').addEventListener('scroll', () => { const p = $('paper'), sx = p.scrollLeft > 0; if (p.classList.contains('sx') !== sx) p.classList.toggle('sx', sx); }, { passive: true });
$('paper').addEventListener('scroll', bandScroll, { passive: true });
// the frozen panes are fitted to the window: when a resize changes what fits, lay the tab out again where it was
{ let t = 0; window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => {
  const p = $('paper'); if (!cur || !p || !p.offsetParent) return;
  const f = fitFreeze(cur.si, cur.colLeft); if ([f.fr0, f.fr, f.fc].join() === cur.frz) return;
  if (editor) closeEditor(true);
  const top = p.scrollTop, left = p.scrollLeft; renderSheet(cur.si); p.scrollTop = top; p.scrollLeft = left;
}, 250); }); }
setupLanding();
STAFF = WallStaff.fresh(true);
E.recalc();
if (!PID) try {
  let raw = localStorage.getItem(LS), old = false, from = MODEL_VER;
  if (!raw && localStorage.getItem(LS17)) { raw = localStorage.getItem(LS17); old = true; from = '1.7'; }
  else if (!raw && localStorage.getItem(LS16)) { raw = localStorage.getItem(LS16); old = true; from = '1.6'; }
  else if (!raw && localStorage.getItem(LS15)) { raw = localStorage.getItem(LS15); old = true; from = '1.5'; }
  else if (!raw && localStorage.getItem(LS14)) { raw = localStorage.getItem(LS14); old = true; from = '1.4'; }
  else if (!raw && localStorage.getItem(LS13)) { raw = localStorage.getItem(LS13); old = true; from = '1.3'; }
  else if (!raw && localStorage.getItem(LS12)) { raw = localStorage.getItem(LS12); old = true; from = '1.2'; }
  const saved = migrateEntries(JSON.parse(raw || '[]'), from);
  if (saved.length) {
    for (const [k, v] of saved) E.setInput(k, v);
    let kept = null; try { kept = JSON.parse(localStorage.getItem(LS + '-staff')); } catch (e) { /* none */ }
    staffIn(kept);
    E.recalc();
    // a wiped sample record is not an edit of the user's: count only the rest
    const wiped = new Map(recordKeys()), n = saved.filter(([k, v]) => !(wiped.has(k) && wiped.get(k) === v)).length;
    if (n) setTimeout(() => toast(`Restored ${n} edit${n === 1 ? '' : 's'} from your last visit${old ? ' (carried over from the previous version)' : ''}. "Wipe model" at the top clears them.`, 6500), 400);
  }
  if (old) { localStorage.setItem(LS, JSON.stringify(savedEntries())); localStorage.removeItem(LS12); localStorage.removeItem(LS13); localStorage.removeItem(LS14); localStorage.removeItem(LS15); localStorage.removeItem(LS16); localStorage.removeItem(LS17); }
} catch (e) { /* no stored edits */ }
baseline = readiness().ok ? nm('BidPrice') : null;
buildNav();
Shell.menu($('btnExport'), $('exportMenu'), exportItems);
Shell.menu($('btnMore'), $('moreMenu'), moreItems);
refreshHeader();
(async () => {
  await hostStart();
  buildNav();   // the project's type is known now
  refreshHeader();
  Shell.start(route, GEO_START[KIND] || (readiness().ok ? 'dashboard' : 'setup'));
})();
window.WallApp = { E, staff: () => STAFF, switchStaff, setCell, undo, M, SI, go, recalcAll, wipeModel, recordKeys, openWorkbook, saveWorkbook, findRow, readiness, LANDING, SAMPLE, openReading, applyReading: () => applyReading(), brief, SLUGS, SHEETS, KEYIN, XS };
}
