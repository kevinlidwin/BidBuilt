{
'use strict';
/* Residential & commercial development model: the 29-tab builder-developer workbook — nine residential, commercial and
   mixed-use projects from pipeline to pro forma; a conceptual estimator on a historical cost database; Sound Shore Lofts
   priced in full (program and takeoff, detailed estimate, GMP, bid packages, leveling, cost-loaded schedule); buyout and
   long-lead, change-order pricing, risk, labor and methods; owner and contractor cash flow, returns and project finance —
   every formula live (engine.js + model.js compiled from the workbook), in a program window. Inside Bidline it is served
   at /gc/?pid=<project>: the model is saved with the project, and the project's price is the current estimate of the
   pipeline project it stands for (Sound Shore Lofts, the detailed GMP, unless you pick another on Setup). */
const M = window.GC_MODEL;
const W = window.WBEngine;
const E = W.Engine(M, window.makeGCFX);
const KEY = W.KEY;
window.GCE = Object.freeze({ value: k => E.vals.get(k) });   // read-only view of the calculated values, for the page tests
const SHEETS = M.sheets;
const SI = Object.fromEntries(SHEETS.map((s, i) => [s.name, i]));
const STY = M.styles, FMTS = M.fmts;
const INPUTS = new Set(M.inputs);
const FORMULA = new Set(M.order);          // computed cells: they stay as they are
const EDITABLE = k => !FORMULA.has(k);     // every other cell can be typed over: inputs, labels, figures and blank cells
// The financial-model colour convention, decided from each cell's formula when the workbook was compiled (build_gc_web.py).
const CODING = M.coding || { cross: [], key: [], promoted: [], external: [], feeds: [], variance: [], audit: null };
const XS = new Set(CODING.cross), KEYIN = new Set(CODING.key), EXT = new Set(CODING.external), FEED = new Set(CODING.feeds);
const VARS = new Map(CODING.variance);
const MODEL_VER = 'gc-1.0';
const LS = 'gce-1.0-edits';
const HOST = (window.GC_HOST && window.GC_HOST.kind) || 'web';
const PID = HOST === 'bidline' ? new URLSearchParams(location.search).get('pid') : null;
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const colL = c => { let s = ''; while (c) { const m = (c - 1) % 26; s = String.fromCharCode(65 + m) + s; c = (c - 1 - m) / 26; } return s; };
const parseA1 = a => { const m = /^([A-Z]+)(\d+)$/.exec(a); let c = 0; for (const ch of m[1]) c = c * 26 + ch.charCodeAt(0) - 64; return [+m[2], c]; };
const slug = s => s.toLowerCase().replace(/&/g, 'and').replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
const fmt = (v, f) => W.format(v, f);
const money = v => fmt(v, '$#,##0;($#,##0);"-"');
const mmoney = v => (typeof v === 'number' && isFinite(v) ? (v < 0 ? '−' : '') + (Math.abs(v) >= 1e9 ? '$' + (Math.abs(v) / 1e9).toFixed(2) + 'B' : '$' + (Math.abs(v) / 1e6).toFixed(Math.abs(v) >= 1e8 ? 0 : 1) + 'M') : '—');
const str = v => (v === null || v === undefined ? '' : String(v));
const num = v => (typeof v === 'number' && isFinite(v) ? v : 0);
const isBlank = v => v === null || v === undefined || v === '';
const addrOf = k => `${SHEETS[Math.floor(k / 10000000)].name}!${colL(k % 1000)}${Math.floor(k / 1000) % 10000}`;
function keyOf(a) { const i = String(a).lastIndexOf('!'); if (i < 0) return null; const sh = a.slice(0, i); const m = /^([A-Z]+)(\d+)$/.exec(a.slice(i + 1)); if (!(sh in SI) || !m) return null; return KEY(SI[sh], ...parseA1(a.slice(i + 1))); }
const V = a => { const v = E.vals.get(keyOf(a)); return v === undefined ? null : v; };
const savedEntries = () => [...E.overrides.entries()].map(([k, v]) => [addrOf(k), v]);

/* ------------------------------------------------------------ the cells the screens read and write */
const PP = 'Project Pipeline', CE = 'Conceptual Estimator', PF = 'Development Pro Forma', PFIN = 'Project Finance', PS = 'Portfolio Summary';
const GMP = 'Sound Shore GMP Summary', DE = 'Sound Shore Detailed Estimate', PT = 'Sound Shore Program & Takeoff';
const C = {
  asOf: `${PP}!D6`, esc: `${PP}!D7`, stall: `${PP}!D8`, ceProject: `${CE}!C5`, pfProject: `${PFIN}!D6`,
  gmp: `${GMP}!D22`, gmpGSF: `${GMP}!C6`, gmpUnit: `${GMP}!E6`, gmpVsPF: `${GMP}!G6`, gmpClass: `${GMP}!I6`,
  checks: `${PS}!G71`, ssChecks: `${GMP}!C133`,
};
const FIRST_ROW = 12, LAST_ROW = 20, DETAIL_ROW = 13;   // Project Pipeline: the nine projects; row 13, Sound Shore Lofts, has the detailed GMP
const PIPE_ROWS = [12, 13, 14, 15, 16, 17, 18, 19, 20];
const pipeName = r => str(E.g(SI[PP], r, 2)).trim();
let focus = DETAIL_ROW;     // the pipeline project this Bidline project stands for
let company = {}, projInfo = {};
function focusInfo(r = focus) {
  const si = SI[PP], g = c => E.g(si, r, c);
  return { row: r, name: pipeName(r), town: str(g(3)), submarket: str(g(4)), family: str(g(5)), type: str(g(6)), stories: g(7), units: num(g(8)),
    stalls: num(g(11)), stage: str(g(12)), start: g(13), months: num(g(14)), detail: g(15), rsf: num(g(16)), cls: str(g(17)), gsf: num(g(18)),
    parametric: num(g(25)), total: num(g(26)), perGSF: num(g(27)), perUnit: g(28), low: num(g(29)), high: num(g(30)), detailed: r === DETAIL_ROW };
}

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
const nfOf = (si, r, c) => { const cl = cellIndex[si].get(r * 1000 + c); const st = cl ? STY[cl[2]] : null; return st && st.nf !== undefined ? FMTS[st.nf] : 'General'; };
function options(src) {
  if (Array.isArray(src) && typeof src[0] === 'string') return src;
  const [si, r1, c1, r2, c2] = src;
  const out = [];
  for (let r = r1; r <= r2; r++) for (let c = c1; c <= c2; c++) { const v = E.g(si, r, c); if (v !== null && v !== '' && !out.includes(v)) out.push(v); }
  return out;
}

/* ------------------------------------------------------------ tabs, grouped as the workbook's Index groups them */
const GROUPS = [
  ['Start here', ['Index & Read Me', 'Portfolio Summary']],
  ['Portfolio & cost', ['Project Pipeline', 'Historical Cost Database', 'Conceptual Estimator', 'Cost Regression']],
  ['Profitability & cash flow', ['Development Pro Forma', 'Development Cash Flow', 'Contractor Cash Flow', 'ROIC & IRR Forecast', 'Project Finance', 'Opportunity Evaluation']],
  ['Construction controls', ['Buyout & Long-Lead', 'Change Order Pricing', 'Risk & Key Issues']],
  ['Sound Shore Lofts — the detailed GMP', ['Sound Shore Program & Takeoff', 'Sound Shore Detailed Estimate', 'Sound Shore General Conditions', 'Sound Shore GMP Summary',
    'Sound Shore Bid Packages', 'Sound Shore Bid Leveling', 'Sound Shore Cash Flow', 'Sound Shore Reconciliation']],
  ['Labor & methods', ['Crew Build-Ups & Production', 'Labor Escalation & Premium Time', 'Means, Methods & Sequence']],
  ['Team, standards & reference', ['Estimating Team & Actions', 'Estimating Standards', 'Location Factors']],
];

/* ------------------------------------------------------------ the detailed estimate's CSI divisions */
const DIVS = (() => {
  const si = SI[DE], out = [];
  let head = null;
  for (let r = 13; r <= SHEETS[si].maxR; r++) {
    const b = E.base.get(KEY(si, r, 2)), c = E.base.get(KEY(si, r, 3));
    const m = typeof b === 'string' ? /^Division\s+(\d{2})\s*[—-]\s*(.*)$/.exec(b.trim()) : null;
    if (m) { head = { row: r, code: m[1], name: m[2] }; continue; }
    if (head && typeof c === 'string' && /^Division\s+\d{2}\s+subtotal/i.test(c)) { out.push({ code: head.code, name: head.name, r0: head.row, r1: r, key: KEY(si, r, 8) }); head = null; }
  }
  return out;
})();
const divVals = () => DIVS.map(d => ({ code: d.code, name: d.name, amount: num(E.vals.get(d.key)) }));

// the GMP as a schedule of values: the direct trade cost by CSI division, then each markup line of the GMP build-up
const cut = s => str(s).replace(/\s*[(—].*$/, '').trim();
function gmpLines() {
  const g = SI[GMP], v = (r, c) => num(E.g(g, r, c)), out = [];
  for (let r = 42; r <= 61; r++) { const m = /^(\d{2})\s*[—-]\s*(.*)$/.exec(str(E.g(g, r, 2)).trim()); if (m && v(r, 3)) out.push({ code: m[1], name: m[2], amount: v(r, 3) }); }
  for (const [r, code] of [[11, 'VE'], [12, '01'], [14, 'ESC'], [16, 'CONT'], [17, 'CONT'], [19, 'INS'], [20, 'INS'], [21, 'FEE']]) {
    const a = v(r, 4); if (Math.abs(a) >= 0.5) out.push({ code, name: cut(E.g(g, r, 2)), amount: a });
  }
  return out;
}
// any other project: its conceptual cost groups when the Conceptual Estimator is pointed at it and ties to its price
function conceptLines(f) {
  const ce = SI[CE];
  if (str(E.g(ce, 5, 3)).trim() !== f.name || Math.abs(num(E.g(ce, 43, 5)) - f.total) > 1) return null;
  const out = [];
  for (let r = 27; r <= 38; r++) out.push({ code: str(E.g(ce, r, 3)), name: str(E.g(ce, r, 2)), amount: num(E.g(ce, r, 5)) });
  for (const r of [40, 42]) if (num(E.g(ce, r, 5))) out.push({ code: r === 40 ? 'PKG' : 'CONT', name: cut(E.g(ce, r, 2)), amount: num(E.g(ce, r, 5)) });
  return out;
}
function priceLines(f = focusInfo()) {
  if (f.detailed) return { basis: 'The detailed GMP: direct trade cost by CSI division, then general conditions, escalation, contingencies, insurance and fee', lines: gmpLines() };
  const cl = conceptLines(f);
  if (cl) return { basis: `The conceptual estimate (${f.cls}): cost by group from the historical cost database, escalated, with parking and design contingency`, lines: cl };
  return { basis: typeof f.detail === 'number' ? 'The detailed estimate carried on the Project Pipeline (lump sum)' : 'The parametric budget on the Project Pipeline (lump sum)',
    lines: [{ code: '01', name: `${f.name} — construction, current estimate (${f.cls})`, amount: f.total }] };
}

/* ------------------------------------------------------------ what Bidline keeps with the project */
const isoOf = v => (typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : str(v));
const listCol = (sheet, r1, r2, c) => { const si = SI[sheet], out = []; for (let r = r1; r <= r2; r++) { const t = str(E.g(si, r, c)).replace(/^\d+\.\s*/, '').trim(); if (t) out.push(t); } return out; };
function summary() {
  const f = focusInfo(), P = priceLines(f), g = SI[GMP];
  const finish = typeof f.start === 'number' && f.months ? isoOf(W.toSerial(Date.UTC(W.toDate(f.start).getUTCFullYear(), W.toDate(f.start).getUTCMonth() + f.months, W.toDate(f.start).getUTCDate()))) : '';
  return {
    project: f.name, location: f.town, total: f.total, focus: f.row, stage: f.stage, cls: f.cls, family: f.family, type: f.type, units: f.units, rsf: f.rsf, gsf: f.gsf,
    per_gsf: f.perGSF, per_unit: typeof f.perUnit === 'number' ? f.perUnit : 0, low: f.low, high: f.high, start: isoOf(f.start), finish, months: f.months,
    basis: P.basis, lines: P.lines, detailed: f.detailed,
    allowances: f.detailed ? [...Array(11).keys()].map(i => 99 + i).map(r => ({ desc: str(E.g(g, r, 2)), amount: num(E.g(g, r, 3)) })).filter(a => a.desc && a.amount) : [],
    alternates: f.detailed ? [...Array(10).keys()].map(i => 83 + i).map(r => ({ no: str(E.g(g, r, 2)).split(' · ')[0], desc: str(E.g(g, r, 2)).split(' · ').slice(1).join(' · ') || str(E.g(g, r, 2)),
      net: num(E.g(g, r, 11)), accepted: str(E.g(g, r, 9)) })).filter(a => a.desc) : [],
    inclusions: f.detailed ? listCol(GMP, 114, 122, 2) : [], exclusions: f.detailed ? listCol(GMP, 114, 122, 8) : [],
    checks: str(V(C.checks)), portfolio: { hard: num(E.g(SI[PS], 6, 5)), tdc: num(E.g(SI[PS], 6, 12)), profit: num(E.g(SI[PS], 8, 5)), units: num(E.g(SI[PP], 21, 8)) },
    finance: { project: str(V(C.pfProject)), loan: num(V(`${PFIN}!D42`)), binding: str(V(`${PFIN}!D43`)), min_adscr: num(V(`${PFIN}!D55`)), equity_irr: V(`${PFIN}!D62`) },
  };
}
let saveT = null, saving = null;
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  const body = { model: MODEL_VER, overrides: savedEntries(), total: focusInfo().total, focus, summary: summary() };
  saving = fetch(`/api/projects/${encodeURIComponent(PID)}/gc/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(r => { if (!r.ok) throw new Error(r.status); }).catch(() => toast('Could not save to Bidline. Is it still running?'))
    .finally(() => { saving = null; if (!saveT) Shell.saving(false); });
  return saving;
}
const flushPersist = () => (PID && saveT ? saveNow() : saving || Promise.resolve());
// the window closing or the page changing within the save delay: send what is waiting, with keepalive so it arrives
addEventListener('pagehide', () => { if (PID && saveT) saveNow(true); });
function persist() {
  if (PID) { Shell.saving(true); clearTimeout(saveT); saveT = setTimeout(saveNow, 700); return; }
  try { localStorage.setItem(LS, JSON.stringify({ edits: savedEntries(), focus })); } catch (e) { /* storage unavailable */ }
}

/* ------------------------------------------------------------ recalculation + refresh */
let view = 'dashboard', baseline = null, loaded = null;
const toast = (msg, ms = 4200, act = null) => Shell.toast(msg, ms, act && { label: act.label, run: act.fn });
function recalcAll() {
  E.recalc();
  refreshHeader();
  rerender();
  persist();
}
function refreshHeader() {
  const f = focusInfo(), tot = f.total;
  if (baseline === null) baseline = tot;
  $('bidtag').textContent = money(tot);
  const d = tot - baseline;
  $('bidsub').textContent = [f.name, f.gsf ? `${money(f.perGSF)}/GSF` : '', f.gsf ? fmt(f.gsf, '#,##0') + ' GSF' : '', Math.abs(d) >= 0.5 ? `${d > 0 ? '+' : '−'}${mmoney(Math.abs(d))} vs start` : ''].filter(Boolean).join(' · ');
  $('projname').textContent = projInfo.name || f.name || 'Development model';
  $('projsub').textContent = ['Residential & commercial', f.name].filter(Boolean).join(' · ');
  $('projline').textContent = [f.name, f.town, f.stage && f.cls ? `${f.stage} · ${f.cls}` : f.stage].filter(Boolean).join(' · ');
}

/* ------------------------------------------------------------ screens and navigation */
const SLUGS = Object.fromEntries(SHEETS.map((s, i) => [slug(s.name), i]));
const SCREENS = {
  setup: { title: 'Setup', icon: 'setup' }, dashboard: { title: 'Dashboard', icon: 'dashboard' }, pipeline: { title: 'Pipeline', icon: 'estimate' },
  concept: { title: 'Conceptual estimate', icon: 'ml' }, program: { title: 'Program & takeoff', icon: 'takeoff' }, estimate: { title: 'Detailed estimate', icon: 'estimate' },
  gmp: { title: 'GMP', icon: 'money' }, packages: { title: 'Bid packages', icon: 'procure' }, leveling: { title: 'Bid leveling', icon: 'bids' },
  buyout: { title: 'Buyout & long-lead', icon: 'procure' }, cos: { title: 'Change orders', icon: 'cos' }, risk: { title: 'Risk & key issues', icon: 'risk' },
  cash: { title: 'Cash flow', icon: 'cash' }, sequence: { title: 'Sequence & schedule', icon: 'schedule' }, proforma: { title: 'Pro forma & returns', icon: 'profit' },
  finance: { title: 'Project finance', icon: 'money' }, opps: { title: 'Opportunities', icon: 'review' }, reports: { title: 'Reports', icon: 'reports' },
};
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['structural', 'Structural quantities', 'walls'], ['tradebid', 'Trade windows', 'bids'], ['level', 'Trade bid leveling', 'bids'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['client', 'Client package', 'bill'], ['bill', 'Proposals & billing', 'bill']];
// workbook tabs the sidebar lists beside the screens (the rest are under Reports); Shell.setNav arranges everything by the
// standard modules (A to H), the same in every model's window
const NAV_TABS = [['Historical Cost Database', 'Historical cost database', 'cost'], ['Cost Regression', 'Cost regression', 'ml'],
  ['Sound Shore Reconciliation', 'Estimate reconciliation', 'check'], ['Sound Shore General Conditions', 'General conditions', 'estimate'],
  ['Crew Build-Ups & Production', 'Crew build-ups & production', 'company'], ['Labor Escalation & Premium Time', 'Labor escalation & premium time', 'money'],
  ['Location Factors', 'Location factors', 'geo'], ['Contractor Cash Flow', 'Contractor cash flow', 'cash'], ['ROIC & IRR Forecast', 'ROIC & IRR forecast', 'profit'],
  ['Estimating Team & Actions', 'Estimating team & actions', 'company'], ['Estimating Standards', 'Estimating standards', 'docs']];
function buildNav() {
  const it = id => ({ id, label: SCREENS[id].title, icon: SCREENS[id].icon });
  const tab = ([name, label, icon]) => ({ id: 'report/' + slug(name), label, icon });
  Shell.setNav([
    { title: 'Model', items: ['setup', 'dashboard', 'pipeline', 'concept', 'program', 'estimate', 'gmp', 'packages', 'leveling', 'buyout', 'cos', 'risk', 'cash',
      'sequence', 'proforma', 'finance', 'opps'].map(it).concat(NAV_TABS.filter(t => t[0] in SI).map(tab)) },
    { title: 'Detail', items: [{ id: 'reports', label: `Reports (all ${SHEETS.length} tabs)`, icon: 'reports' }] },
    Shell.controlsNav(PID),
    PID ? { title: 'Project', items: PAGES.map(([t, l, i]) => ({ id: 'page/' + t, label: l, icon: i })) } : null,
  ], 'gc');
}

function route(id) {
  const i = id.indexOf('/'), base = i < 0 ? id : id.slice(0, i), arg = i < 0 ? '' : id.slice(i + 1);
  closeEditor(false);
  const tab = arg.split('/')[0];
  if (base === 'ctl' && Shell.controlsRoute(id, PID, flushPersist)) { view = id; return; }   // project controls, in this window
  if (base === 'page' && PID && PAGES.some(p => p[0] === tab)) {
    view = id; Shell.setTitle(PAGES.find(p => p[0] === tab)[1]);
    flushPersist().then(() => Shell.showFrame(`/?embed=1#p/${encodeURIComponent(PID)}/${arg}`));
    return;
  }
  if (base === 'report' && arg in SLUGS) {
    view = id; Shell.screen('report'); renderSheet(SLUGS[arg]); Shell.setTitle(SHEETS[SLUGS[arg]].name); window.scrollTo(0, 0);
    return;
  }
  if (!(base in SCREENS)) { Shell.go('dashboard'); return; }
  view = base; Shell.setTitle(SCREENS[base].title); rerender(); window.scrollTo(0, 0);
}
function rerender() {
  if (view.startsWith('page/')) return;
  if (view.startsWith('report/')) { updateSheet(); return; }
  const el = Shell.screen(view);
  const ae = document.activeElement, focusK = ae && ae.dataset && ae.dataset.k;
  RENDER[view](el);
  if (focusK) { const f = el.querySelector(`[data-k="${focusK}"]`); if (f) f.focus(); }
}

/* ------------------------------------------------------------ form controls bound to workbook cells */
const rcOf = k => [Math.floor(k / 10000000), Math.floor(k / 1000) % 10000, k % 1000];
const isDateNf = nf => /[dmy]/i.test(String(nf).replace(/"[^"]*"/g, '').replace(/\[[^\]]*\]/g, '')) && !/[0#]/.test(nf);
const tx = k => { const [si, r, c] = rcOf(k); return cellText(si, r, c, E.vals.get(k) ?? null); };
const vk = (sheet, a) => keyOf(`${sheet}!${a}`);
function controlHTML(k, o = {}) {   // the form control for one input cell: a list, a date or a text box showing the formatted value
  const [si, r, c] = rcOf(k), nf = nfOf(si, r, c), v = E.vals.get(k) ?? null, src = dvIndex.get(k);
  const key = (KEYIN.has(k) ? ' kin' : '') + (INPUTS.has(k) ? '' : ' soft') + (E.overrides.has(k) ? ' chg' : ''), idA = o.id ? ` id="${o.id}"` : '', lab = o.label ? ` aria-label="${esc(o.label)}"` : '';
  if (src) {
    const opts = options(src); if (v !== null && !opts.includes(v)) opts.unshift(v);
    return `<select class="${o.cls || ''}${key}"${idA}${lab} data-k="${k}" data-kind="select">${v === null ? '<option selected></option>' : ''}${opts.map(x => `<option${x === v ? ' selected' : ''}>${esc(x)}</option>`).join('')}</select>`;
  }
  if (isDateNf(nf)) return `<input type="date" class="${o.cls || ''}${key}"${idA}${lab} data-k="${k}" data-kind="date" value="${typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : ''}">`;
  const numeric = typeof v === 'number';
  if (typeof v === 'string' && (v.length > 28 || v.includes('\n')))
    return `<textarea class="${o.cls || ''} tx${key}"${idA}${lab} data-k="${k}" data-kind="cell" rows="1">${esc(v)}</textarea>`;
  return `<input class="${o.cls || ''}${numeric ? ' n' : ''}${key}"${idA}${lab} data-k="${k}" data-kind="cell"${numeric ? ' inputmode="decimal"' : ''} value="${esc(inputText(v, nf))}" title="${esc(numeric ? cellText(si, r, c, v) : '')}">`;
}
// what an input box shows: the whole number, never the cell's scaled display ($8.5M) that would read back wrong
function inputText(v, nf) {
  if (v === null || v === undefined) return '';
  if (typeof v !== 'number') return String(v);
  if (/%/.test(nf)) return +(v * 100).toFixed(6) + '%';
  const t = Math.abs(v).toLocaleString('en-US', { maximumFractionDigits: 6 });
  return (v < 0 ? '-' : '') + (/\$/.test(nf) ? '$' : '') + t;
}
// a labelled field: an input cell becomes a control, a formula shows its value (black, read-only)
function fieldHTML(a, label, o = {}) {
  const k = typeof a === 'number' ? a : keyOf(a); if (k === null || k === undefined) return '';
  const isIn = EDITABLE(k), id = 'f' + k;
  const cls = `sh-field${o.wide ? ' wide' : ''}${isIn && KEYIN.has(k) ? ' key' : ''}`;
  const help = o.help ? `<small>${esc(o.help)}</small>` : '';
  if (!isIn) return `<div class="${cls}"><span>${esc(label)}</span><div class="calc">${esc(tx(k)) || '—'}</div>${help}</div>`;
  return `<div class="${cls}"><label for="${id}">${esc(label)}</label>${controlHTML(k, { id })}${help}</div>`;
}
// one cell for a data table: inputs as controls, everything else as its formatted text; [html, td class]
function cellOut(k) {
  const v = E.vals.get(k) ?? null, n = typeof v === 'number' || (INPUTS.has(k) && typeof v === 'number');
  const vc = VARS.has(k) ? varClass(v, VARS.get(k)) : '';
  if (EDITABLE(k)) return [controlHTML(k, { cls: 'cin' }), `in-cell${n ? ' n' : ''}${INPUTS.has(k) ? '' : ' soft-cell'}`];
  const t = tx(k);
  return [esc(t), `${n ? 'n' : t.length > 22 ? 'wrap' : 'nw'}${vc ? ' ' + vc : ''}`];
}
const colN = L => { let c = 0; for (const ch of L) c = c * 26 + ch.charCodeAt(0) - 64; return c; };
const headText = (si, r, c) => str(E.vals.get(KEY(si, r, c))).replace(/\s+/g, ' ').trim();
// rows of a tab as a data table. cols: column letters; o.head: header row; o.labels: {letter: label}; o.tot: rows styled as totals
function sheetTable(sheet, rows, cols, o = {}) {
  const si = SI[sheet];
  const head = cols.map(L => ({ label: (o.labels && o.labels[L]) || (o.head ? headText(si, o.head, colN(L)) : L), cls: (o.num || []).includes(L) ? 'n' : '' }));
  const body = rows.map(r => {
    const outs = cols.map(L => cellOut(KEY(si, r, colN(L))));
    return { cls: (o.tot || []).includes(r) ? 'tot' : '', cells: outs.map(x => x[0]), tdcls: outs.map(x => x[1]) };
  });
  return Shell.table(head, body, { maxh: o.maxh, empty: o.empty });
}
// the rows from r1 to r2 whose column L holds something
function rowsWith(sheet, r1, r2, L) { const si = SI[sheet], c = colN(L), out = []; for (let r = r1; r <= r2; r++) if (!isBlank(E.vals.get(KEY(si, r, c)))) out.push(r); return out; }
// label / value pairs down a column: KPI tiles
function kpiPairs(sheet, rows, labelL, valueL) {
  const si = SI[sheet];
  return rows.map(r => ({ label: str(E.vals.get(KEY(si, r, colN(labelL)))).replace(/\s+/g, ' ').replace(/[:：]\s*$/, ''), value: tx(KEY(si, r, colN(valueL))) || '—' }));
}
function parseFor(k, raw, kind) {
  const [si, r, c] = rcOf(k), nf = nfOf(si, r, c), prev = E.vals.get(k) ?? null, s = String(raw).trim();
  if (s === '') return null;
  if (kind === 'date') { const d = Date.parse(s + 'T00:00:00Z'); return isNaN(d) ? undefined : W.toSerial(d); }
  if (kind === 'select') { const src = dvIndex.get(k), opts = src ? options(src) : []; const hit = opts.find(o => String(o) === s); return hit !== undefined ? hit : (isNaN(Number(s)) ? s : Number(s)); }
  const looksNum = typeof prev === 'number' || /[0#]/.test(nf);
  if (looksNum) {
    let t = s.replace(/[$,\s]/g, ''), neg = false;
    if (/^\(.*\)$/.test(t)) { neg = true; t = t.slice(1, -1); }
    const m = /^([-+]?(?:\d+\.?\d*|\.\d+)(?:e[-+]?\d+)?)\s*([kmb%]?)$/i.exec(t);
    if (!m) return typeof prev === 'number' ? undefined : s;
    let n = Number(m[1]) * ({ k: 1e3, m: 1e6, b: 1e9 }[m[2].toLowerCase()] || 1); if (neg) n = -n;
    if (/%/.test(nf) || m[2] === '%') n = n / 100;
    return n;
  }
  return s;
}
/* ------------------------------------------------------------ edits and undo */
const undoStack = [];
let editGroup = 0;
function setCell(k, v) {   // a change made on a screen or a report: kept so Ctrl+Z can take it back
  if (window.BidNames && BidNames.edit(k, v)) return;   // a contractor name: it changes everywhere it shows (shell/names.js)
  undoStack.push([editGroup, k, E.overrides.has(k), E.overrides.get(k)]);
  if (undoStack.length > 500) undoStack.shift();
  E.setInput(k, v);
}
function undo() {
  if (!undoStack.length) { toast('Nothing to undo.'); return; }
  const g = undoStack[undoStack.length - 1][0];
  let n = 0;
  while (undoStack.length && undoStack[undoStack.length - 1][0] === g) {
    const [, k, had, v] = undoStack.pop();
    E.setInput(k, had ? v : (E.base.has(k) ? E.base.get(k) : null));
    n++;
  }
  recalcAll();
  toast(n === 1 ? 'Last change undone.' : `Last change undone (${n} cells).`);
}
document.addEventListener('keydown', e => {
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === 'z' && !(e.target.closest && e.target.closest('input,textarea,select'))) { e.preventDefault(); undo(); }
});
/* the workbook types each project's name into the headers of other tabs and into lookups (the conceptual estimator's
   pick, the project-finance pick, long-lead items): a project renamed on the pipeline is renamed everywhere with it */
const NAME_KEYS = new Set(PIPE_ROWS.map(r => KEY(SI[PP], r, 2)));
function renameEverywhere(oldName, newName, skip) {
  if (!oldName || !newName || oldName === newName) return 0;
  let n = 0;
  for (const k of new Set([...E.base.keys(), ...E.overrides.keys()])) {
    if (k === skip || !EDITABLE(k)) continue;
    const v = E.vals.get(k);
    if (typeof v === 'string' && v.trim() === oldName) { setCell(k, newName); n++; }
  }
  return n;
}
function applyEdit(k, v) {   // one change from a screen, a report cell or the editor, with what follows from it
  const prev = E.vals.get(k) ?? null;
  editGroup++;
  setCell(k, v);
  let n = 0;
  if (NAME_KEYS.has(k) && typeof prev === 'string') n = renameEverywhere(prev.trim(), str(v).trim(), k);
  recalcAll();
  if (n) toast(`Renamed in ${n} other place${n === 1 ? '' : 's'} the workbook names this project (headers and picks). Ctrl+Z undoes it all.`, 7000);
}
function commitCell(k, raw, kind) {
  if (!EDITABLE(k)) return;
  const v = parseFor(k, raw, kind);
  if (v === undefined) { toast('That entry is not a number. Nothing changed.'); rerender(); return; }
  const prev = E.vals.get(k) ?? null;
  if (v === prev || (typeof v === 'number' && typeof prev === 'number' && Math.abs(v - prev) < 1e-12)) { rerender(); return; }
  applyEdit(k, v);
}
// the project this Bidline project stands for: its current estimate is the price on proposals and billing
function setFocus(r) {
  r = +r; if (!(r >= FIRST_ROW && r <= LAST_ROW) || r === focus) return;
  focus = r; baseline = null;
  const name = pipeName(r), keys = [keyOf(C.ceProject), keyOf(C.pfProject)];
  editGroup++;
  for (const k of keys) if (str(E.vals.get(k)).trim() !== name) setCell(k, name);
  recalcAll();
  toast(`This project is now ${name}: its current estimate, ${money(focusInfo().total)}, is the price in Bidline. The conceptual estimator and the project-finance tab look at it too.`, 8000);
}
$('content').addEventListener('change', e => {
  const el = e.target.closest('[data-k]');
  if (!el || el.closest('#paper')) return;
  commitCell(+el.dataset.k, el.value, el.dataset.kind);
});
$('content').addEventListener('keydown', e => {
  const el = e.target.closest('input[data-k], textarea[data-k]');
  if (el && e.key === 'Enter' && !(el.tagName === 'TEXTAREA' && e.shiftKey)) { e.preventDefault(); el.blur(); }
});

/* ------------------------------------------------------------ the screens */
const RENDER = {};
const col = L => colN(L);
const T = (sheet, r, L) => tx(KEY(SI[sheet], r, colN(L)));
const G = (sheet, r, L) => E.g(SI[sheet], r, colN(L));
const card2 = (a, b, cls = 'g2') => `<div class="grid ${cls}" style="margin-top:16px">${a}${b}</div>`;
const fields = (sheet, rows, labelL, valueL, o = {}) => `<div class="sh-form">${rows.map(r => fieldHTML(KEY(SI[sheet], r, colN(valueL)), str(G(sheet, r, labelL)).replace(/\s+/g, ' ').trim(), { help: o.help && str(G(sheet, r, o.help)).slice(0, 140), wide: o.wide })).join('')}</div>`;
const link = (tab, text) => `<a href="#report/${esc(slug(tab))}">${esc(text || tab)}</a>`;
const pct1 = v => (typeof v === 'number' && isFinite(v) ? (v * 100).toFixed(1) + '%' : str(v) || '—');
const xv = v => (typeof v === 'number' && isFinite(v) ? v.toFixed(2) + 'x' : str(v) || '—');

RENDER.setup = el => {
  const f = focusInfo(), si = SI[PP], P = priceLines(f);
  const opts = PIPE_ROWS.map(r => `<option value="${r}"${r === focus ? ' selected' : ''}>${esc(pipeName(r))}${r === DETAIL_ROW ? ' — detailed GMP' : ''}</option>`).join('');
  const k = L => KEY(si, focus, colN(L));
  el.innerHTML = Shell.head('Setup', 'Pick the project this Bidline project stands for and set its program. Every screen and every report recalculates as you type; blue fields are inputs, yellow ones the key drivers.') +
    `<div class="grid g2">` +
    Shell.card('Your project in the model', `<div class="sh-form"><div class="sh-field wide key"><label for="focusSel">Priced as</label><select id="focusSel">${opts}</select>
        <small>Its current estimate is the price on Bidline's proposals, bid forms and billing. Sound Shore Lofts carries the full detailed estimate and GMP; the others carry a detailed estimate or a parametric budget.</small></div>
      ${fieldHTML(k('B'), 'Project name', { help: 'Renamed here, it is renamed everywhere the workbook names it.' })}${fieldHTML(k('C'), 'Town')}${fieldHTML(k('D'), 'Submarket (location factor)')}
      ${fieldHTML(k('E'), 'Building family')}${fieldHTML(k('F'), 'Construction type', { wide: true })}${fieldHTML(k('G'), 'Storeys')}${fieldHTML(k('H'), 'Residential units')}
      ${fieldHTML(k('I'), 'Average unit NRSF')}${fieldHTML(k('J'), 'Efficiency')}${fieldHTML(k('K'), 'Structured stalls')}${fieldHTML(k('P'), 'Commercial RSF')}
      ${fieldHTML(k('L'), 'Stage')}${fieldHTML(k('M'), 'Construction start')}${fieldHTML(k('N'), 'Duration (months)')}${fieldHTML(k('O'), 'Detailed estimate')}</div>
      ${f.detailed ? `<p class="note" style="margin:10px 0 0">Sound Shore's storeys, units, unit size, efficiency, stalls, duration and estimate come from its own <a href="#program">program and takeoff</a> and <a href="#gmp">GMP</a>: change them there.</p>` : ''}`) +
    `<div>` + Shell.card('The price in Bidline', `${Shell.kpis([{ label: 'Current estimate', value: money(f.total), cls: 'hero', sub: f.cls }, { label: 'Per GSF', value: money(f.perGSF) },
        { label: 'Per unit', value: typeof f.perUnit === 'number' ? money(f.perUnit) : '—' }, { label: 'Class range', value: `${mmoney(f.low)} – ${mmoney(f.high)}` }])}
      <p class="note" style="margin:10px 0 0">${esc(P.basis)}. ${P.lines.length > 1 ? `${P.lines.length} lines go to the schedule of values.` : ''}</p>`) +
    Shell.card('Portfolio assumptions', fields(PP, [6, 7, 8], 'B', 'D', { help: 'E' })) + `</div></div>` +
    Shell.card('Developer assumptions (Development Pro Forma)', fields(PF, [6, 7, 8, 9, 10, 11, 12, 13, 14, 15], 'B', 'D', { help: 'E' }),
      { sub: 'Timeline, soft-cost timing, loan fee, selling costs, retainage and the builder\'s fee. Each project\'s own land, soft costs, rents, cap rate and loan terms are on Pro forma & returns.' }) +
    Shell.card('More inputs', `<p style="margin:0">Every other input is on its screen or its report in <a href="#reports">Reports</a>: unit prices on the detailed estimate, bids on bid leveling, the historical cost database, crew rates, location factors and the rest. Click any figure that is not a formula to change it.</p>`);
  el.querySelector('#focusSel').addEventListener('change', e => setFocus(e.target.value));
};

RENDER.dashboard = el => {
  const s = SI[PS], f = focusInfo(), rows = [14, 15, 16, 17, 18, 19, 20, 21, 22];
  const chk = str(G(PS, 71, 'G')), ok = /^(\d+) of \1$/.test(chk.trim());
  const profit = rows.map(r => ({ label: str(G(PS, r, 'B')), value: num(G(PS, r, 'M')), color: num(G(PS, r, 'M')) < 0 ? '#C2410C' : '#2563EB', text: mmoney(num(G(PS, r, 'M'))) }));
  const yrs = ['D', 'E', 'F', 'G', 'H', 'I', 'J', 'K'], ylab = yrs.map(L => str(G(PS, 26, L)));
  el.innerHTML = Shell.head('Residential & commercial development', `Nine projects · status date ${esc(T(PP, 6, 'D'))} · the developer's and the contractor's view of every project.`) +
    Shell.kpis([{ label: `${f.name} — current estimate`, value: mmoney(f.total), sub: money(f.total), cls: 'hero' }, { label: 'Portfolio hard cost', value: mmoney(num(G(PS, 6, 'E'))), sub: str(G(PS, 5, 'L')) },
      { label: 'Total development cost', value: mmoney(num(G(PS, 6, 'L'))), sub: 'Value ' + mmoney(num(G(PS, 7, 'L'))) + ' · NOI ' + mmoney(num(G(PS, 7, 'E'))) + ' / yr' },
      { label: 'Development profit', value: mmoney(num(G(PS, 8, 'E'))), sub: 'Profit on cost · yield: ' + str(G(PS, 8, 'L')), cls: num(G(PS, 8, 'E')) < 0 ? 'bad' : '' },
      { label: 'IRR — equity · unlevered', value: str(G(PS, 9, 'L')) }, { label: 'Builder\'s fees', value: mmoney(num(G(PS, 23, 'S'))), sub: 'Contractor peak cash ' + mmoney(num(G(PS, 23, 'T'))) }]) +
    Shell.card('Projects — developer and contractor', sheetTable(PS, rows.concat([23]), ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'L', 'M', 'N', 'P', 'Q', 'R', 'S'],
      { head: 13, num: ['E', 'F', 'G', 'H', 'I', 'J', 'L', 'M', 'N', 'P', 'Q', 'S'], tot: [23] }), { cls: 'flush', sub: str(G(PS, 10, 'E')) }) +
    card2(Shell.card('Development profit by project', Shell.bars(profit), { sub: 'Stabilized value less total development cost' }),
      Shell.card('Annual cash flows — all projects', Shell.lineChart(ylab, [{ name: 'Developer — equity cash flow', values: yrs.map(L => num(G(PS, 33, L))), color: '#2563EB' },
        { name: 'Developer — unlevered cash flow', values: yrs.map(L => num(G(PS, 32, L))), color: '#93B4F0', dash: true }, { name: 'Contractor — net cash flow', values: yrs.map(L => num(G(PS, 36, L))), color: '#EB6834' }],
        { label: 'Annual cash flows', h: 260 })), 'g-7-5') +
    Shell.card('Model checks', `<p style="margin:0 0 10px"><span class="pill ${ok ? 'good' : 'warn'}">${esc(chk || '—')} checks passing</span> <span class="note">and ${esc(str(V(C.ssChecks)))} on the Sound Shore estimate</span></p>` +
      sheetTable(PS, [58, 59, 60, 61, 62, 63, 64, 65, 66, 67, 68, 69, 70], ['B', 'G', 'K'], { labels: { B: 'Check', G: 'Result', K: 'Tab' } }), { cls: 'flush' }) +
    codingCard();
};

RENDER.pipeline = el => {
  const s = SI[PP];
  el.innerHTML = Shell.head('Pipeline', 'Nine projects at every stage from conceptual to under construction. Program, stage and dates are inputs; GSF, escalation, the parametric budget and the current estimate follow.') +
    Shell.kpis([{ label: 'Projects', value: '9' }, { label: 'Units', value: fmt(num(G(PP, 21, 'H')), '#,##0') }, { label: 'Commercial RSF', value: fmt(num(G(PP, 21, 'P')), '#,##0') },
      { label: 'Current estimates', value: mmoney(num(G(PP, 21, 'Z'))), cls: 'hero' }, { label: 'Parametric budgets', value: mmoney(num(G(PP, 21, 'Y'))) }, { label: 'Per GSF', value: money(num(G(PP, 21, 'AA'))) }]) +
    Shell.card('Module inputs', fields(PP, [6, 7, 8], 'B', 'D', { help: 'E' })) +
    Shell.card('Projects', sheetTable(PP, PIPE_ROWS.concat([21]), ['B', 'C', 'E', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'Y', 'Z', 'AA', 'AC', 'AD', 'AF'],
      { head: 11, num: ['G', 'H', 'I', 'J', 'K', 'N', 'O', 'P', 'R', 'Y', 'Z', 'AA', 'AC', 'AD'], tot: [21], maxh: '60vh' }), { cls: 'flush', sub: 'Columns R onward are calculated; the full table, with escalation and location factors, is on the Project Pipeline report.' }) +
    Shell.card('By stage — estimate class and accuracy', sheetTable(PP, [25, 26, 27, 28, 29, 30, 31], ['B', 'D', 'E', 'F', 'G', 'H', 'J', 'L'], { head: 24, num: ['E', 'G', 'H', 'J', 'L'], tot: [31] }), { cls: 'flush' }) +
    `<p class="note">${link(PP, 'Project Pipeline report')} · the projects' program feeds the ${link(PF, 'Development Pro Forma')} and the ${link(CE, 'Conceptual Estimator')}.</p>`;
};

RENDER.concept = el => {
  const s = SI[CE], groups = [27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38];
  el.innerHTML = Shell.head('Conceptual estimate', 'Program in, budget out: cost by group from the historical cost database, escalated to the construction midpoint and adjusted for location, with parking and design contingency for the estimate class.') +
    `<div class="grid g2">` + Shell.card('Project and program', `<div class="sh-form">${fieldHTML(KEY(s, 5, 3), 'Pipeline project', { wide: true, help: 'Pick any project; an override replaces the pipeline value for this estimate only.' })}</div>` +
      sheetTable(CE, [7, 8, 9, 10, 11, 12, 13, 14, 15, 16], ['B', 'C', 'D', 'E', 'F'], { head: 6 }), { cls: '' }) +
    `<div>` + Shell.card('The budget', Shell.kpis([{ label: 'Conceptual budget (hard cost)', value: mmoney(num(G(CE, 43, 'E'))), sub: money(num(G(CE, 43, 'E'))), cls: 'hero' },
        { label: 'Per GSF', value: money(num(G(CE, 44, 'E'))) }, { label: 'Per unit', value: typeof G(CE, 45, 'E') === 'number' ? money(num(G(CE, 45, 'E'))) : '—' },
        { label: 'Class', value: str(G(CE, 18, 'E')) }]) + sheetTable(CE, [17, 18, 19, 20, 21, 23, 40, 41, 42, 43, 46, 47], ['B', 'E'], { labels: { B: 'Item', E: 'Value' }, num: ['E'] })) +
      Shell.card('Reconciliation to the pipeline', sheetTable(CE, [50, 51, 52, 53], ['B', 'E'], { labels: { B: 'Check', E: 'Result' } })) + `</div></div>` +
    card2(Shell.card('Cost by group', sheetTable(CE, groups.concat([39]), ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'], { head: 26, num: ['D', 'E', 'F', 'G', 'H', 'I'], tot: [39] }), { cls: 'flush' }),
      Shell.card('Share of building cost', Shell.bars(groups.map(r => ({ label: str(G(CE, r, 'B')), value: num(G(CE, r, 'E')) })))), 'g-7-5') +
    `<p class="note">The cost model is on the ${link('Historical Cost Database')}; a regression check on the same data is on ${link('Cost Regression')}.</p>`;
};

RENDER.program = el => {
  const s = SI[PT], rows = []; for (let r = 19; r <= 61; r++) if (!isBlank(E.g(s, r, 2))) rows.push(r);
  el.innerHTML = Shell.head('Program & takeoff', `${esc(T(PT, 5, 'D'))}. Program inputs drive the takeoff quantities, each with a key the estimate lines quote.`) +
    Shell.kpis([5, 6, 7, 8, 9, 10, 11].map(r => ({ label: str(G(PT, r, 'B')).replace(/\s*\(.*$/, ''), value: T(PT, r, 'D') || '—' }))) +
    Shell.card('Program inputs', sheetTable(PT, rows, ['B', 'C', 'D', 'E', 'F', 'G'], { head: 18, num: ['D'], maxh: '64vh' }), { cls: 'flush' }) +
    `<p class="note">The takeoff — ${link(PT, 'every quantity and how it is measured')} — and the ${link(DE, 'detailed estimate')} follow from these.</p>`;
};

let estQuery = '';
const openDivs = new Set();
let docDiv = null, docDivAt = 0;
function loadDocDivs() {
  if (!PID || Date.now() - docDivAt < 60000) return;
  docDivAt = Date.now();
  fetch(`/api/projects/${encodeURIComponent(PID)}/docs/divisions`).then(r => (r.ok ? r.json() : [])).then(R => {
    docDiv = {}; for (const x of R) docDiv[x.div] = x;
    if (view === 'estimate' && R.length) rerender();
  }).catch(() => {});
}
function docsLink(code) {
  const d = docDiv && docDiv[code];
  if (!d || !(d.specs.length || d.sheets.length)) return '';
  const parts = [d.specs.length && `${d.specs.length} spec section${d.specs.length === 1 ? '' : 's'}`, d.sheets.length && `${d.sheets.length} sheet${d.sheets.length === 1 ? '' : 's'}`].filter(Boolean);
  return ` <a class="docl" href="#page/docs/divs/${code}" title="The documents for Division ${code}">${parts.join(' · ')}</a>`;
}
RENDER.estimate = el => {
  const si = SI[DE], tot = num(G(DE, 5, 'D')), q = estQuery.trim().toLowerCase(), rows = [];
  for (const d of DIVS) {
    const amt = num(E.vals.get(d.key)), items = [];
    for (let r = d.r0 + 1; r < d.r1; r++) if (!isBlank(E.vals.get(KEY(si, r, 3))) && typeof E.vals.get(KEY(si, r, 8)) === 'number') items.push(r);
    const hit = q ? items.filter(r => `${str(E.vals.get(KEY(si, r, 2)))} ${str(E.vals.get(KEY(si, r, 3)))} ${str(E.vals.get(KEY(si, r, 12)))}`.toLowerCase().includes(q)) : items;
    if (q && !hit.length && !(`div ${d.code} ${d.name}`).toLowerCase().includes(q)) continue;
    const open = !!q || openDivs.has(d.key);
    rows.push({ cls: 'grp click' + (open ? ' open' : ''), attrs: `data-sec="${d.key}" tabindex="0" role="button" aria-expanded="${open}"`, cells: [`<span class="chev">▸</span> Div ${esc(d.code)}`, esc(d.name) + ` <span class="muted">(${items.length})</span>` + docsLink(d.code), '', '', '', esc(money(amt)), esc(pct1(tot ? amt / tot : 0)), '', ''], tdcls: ['', '', '', '', '', 'n', 'n', '', ''] });
    if (open) for (const r of (q ? hit : items)) {
      const o = ['B', 'C', 'E', 'F', 'G', 'H', 'J', 'K', 'L'].map(L => cellOut(KEY(si, r, colN(L))));
      rows.push({ cls: 'sub', cells: o.map(x => x[0]), tdcls: o.map(x => x[1]) });
    }
  }
  rows.push({ cls: 'tot', cells: ['', 'Total direct trade cost', '', '', '', esc(money(tot)), '100.0%', '', ''], tdcls: ['', '', '', '', '', 'n', 'n', '', ''] });
  loadDocDivs();
  el.innerHTML = Shell.head('Detailed estimate', `${esc(T(DE, 6, 'D'))}. Quantity × all-in unit price by CSI division; quantities come from the takeoff, and unit prices are inputs — replace them with bids as packages are bought out.`,
    `<div style="display:flex;gap:8px;flex-wrap:wrap"><input class="sh-search" id="estq" type="search" placeholder="Find a line, CSI code or package" value="${esc(estQuery)}" aria-label="Find a line item">
     <button class="sh-btn" type="button" id="estAll">${openDivs.size ? 'Close all' : 'Open all'}</button></div>`) +
    Shell.kpis([{ label: 'Direct trade cost', value: mmoney(tot), sub: money(tot), cls: 'hero' }, { label: 'Per GSF', value: T(DE, 7, 'D').split('·')[0] || '—', sub: (T(DE, 7, 'D').split('·')[1] || '').trim() },
      { label: 'Allowances in the direct cost', value: mmoney(num(G(DE, 8, 'D'))) }, { label: 'Escalated to package midpoints', value: mmoney(num(G(DE, 9, 'D'))) }, { label: 'GMP', value: mmoney(num(V(C.gmp))) }]) +
    `<div class="card flush">${Shell.table([{ label: 'CSI' }, { label: 'Description' }, { label: 'Qty', cls: 'n' }, { label: 'Unit' }, { label: 'Unit price', cls: 'n' }, { label: 'Amount', cls: 'n' }, { label: 'Share', cls: 'n' }, { label: 'Basis' }, { label: 'Package' }], rows, { maxh: 'calc(100vh - 300px)' })}</div>
    <p class="note">Takeoff keys, $/GSF, cost groups and the escalated amounts are on the ${link(DE, 'Detailed Estimate report')}; general conditions on ${link('Sound Shore General Conditions')}.</p>`;
  const toggle = tr => { const k = +tr.dataset.sec; if (openDivs.has(k)) openDivs.delete(k); else openDivs.add(k); rerender(); };
  el.querySelectorAll('tr[data-sec]').forEach(tr => { tr.addEventListener('click', e => { if (!e.target.closest('input,select,textarea,a')) toggle(tr); }); tr.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(tr); } }); });
  const qi = el.querySelector('#estq');
  qi.addEventListener('input', () => { estQuery = qi.value; const p = qi.selectionStart; rerender(); const n = $('estq'); n.focus(); n.setSelectionRange(p, p); });
  el.querySelector('#estAll').addEventListener('click', () => { if (openDivs.size) openDivs.clear(); else DIVS.forEach(d => openDivs.add(d.key)); rerender(); });
};

RENDER.gmp = el => {
  const g = SI[GMP], quals = listCol(GMP, 114, 122, 2), excl = listCol(GMP, 114, 122, 8);
  const divs = []; for (let r = 42; r <= 61; r++) divs.push({ label: str(G(GMP, r, 'B')), value: num(G(GMP, r, 'C')) });
  const grp = []; for (let r = 66; r <= 78; r++) grp.push({ label: str(G(GMP, r, 'B')).replace(/\s*\(.*$/, ''), value: num(G(GMP, r, 'C')) });
  el.innerHTML = Shell.head('GMP', 'The guaranteed maximum price: direct trade cost, accepted alternates and VE, general conditions, escalation to each package\'s work midpoint, contingencies, insurance and fee. Rates and owner decisions are inputs.') +
    Shell.kpis([{ label: 'Guaranteed maximum price', value: mmoney(num(V(C.gmp))), sub: money(num(V(C.gmp))), cls: 'hero' }, { label: 'Per GSF incl. parking', value: money(num(V(C.gmpGSF))) },
      { label: 'Per unit', value: money(num(V(C.gmpUnit))) }, { label: 'vs the pro forma', value: (num(V(C.gmpVsPF)) >= 0 ? '+' : '') + pct1(num(V(C.gmpVsPF))), cls: num(V(C.gmpVsPF)) > 0 ? 'bad' : 'good' },
      { label: 'Estimate class', value: str(V(C.gmpClass)) }, { label: 'VE accepted (direct)', value: mmoney(num(G(GMP, 6, 'K'))) }]) +
    Shell.card('GMP build-up', sheetTable(GMP, [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22], ['B', 'C', 'D', 'E', 'F', 'G', 'H'], { head: 9, num: ['C', 'D', 'E', 'F', 'G'], tot: [13, 15, 18, 22] }), { cls: 'flush' }) +
    card2(Shell.card('Against the pro forma', sheetTable(GMP, [24, 25, 26, 27, 28], ['B', 'C', 'D'], { labels: { B: 'Measure', C: 'CD estimate', D: 'GMP' }, num: ['C', 'D'] }) +
        sheetTable(GMP, [31, 32, 33, 34, 35, 36, 37, 38], ['B', 'D'], { labels: { B: 'Metric', D: 'Value' }, num: ['D'] })),
      Shell.card('GMP by cost group', Shell.bars(grp))) +
    card2(Shell.card('Direct cost by CSI division', Shell.bars(divs)), Shell.card('Allowances carried', sheetTable(GMP, [99, 100, 101, 102, 103, 104, 105, 106, 107, 108, 109, 110], ['B', 'C', 'D'], { head: 98, num: ['C'], tot: [110] }), { cls: 'flush' })) +
    Shell.card('Alternates & value engineering — owner decisions flow into the GMP', sheetTable(GMP, [83, 84, 85, 86, 87, 88, 89, 90, 91, 92, 93, 94, 95], ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'],
      { head: 82, num: ['C', 'E', 'F', 'J', 'K', 'L'], tot: [93, 94, 95] }), { cls: 'flush' }) +
    card2(Shell.card('Qualifications', `<ol class="ql">${quals.map(t => `<li>${esc(t)}</li>`).join('')}</ol>`), Shell.card('Exclusions', `<ol class="ql">${excl.map(t => `<li>${esc(t)}</li>`).join('')}</ol>`)) +
    Shell.card('Estimate checks', sheetTable(GMP, [125, 126, 127, 128, 129, 130, 131, 132, 133], ['B', 'C'], { labels: { B: 'Check', C: 'Result' } }), { cls: 'flush' });
};

RENDER.packages = el => {
  const rows = []; for (let r = 7; r <= 26; r++) rows.push(r);
  el.innerHTML = Shell.head('Bid packages', 'Every estimate line belongs to one of twenty packages: budget, accepted alternates and VE, the work window, escalation to its midpoint, bidders invited and the bid calendar. Windows, bidders and award timing are inputs.') +
    Shell.kpis([{ label: 'Trade cost', value: mmoney(num(G('Sound Shore Bid Packages', 27, 'E'))) }, { label: 'Net of alternates & VE', value: mmoney(num(G('Sound Shore Bid Packages', 27, 'G'))) },
      { label: 'Escalated budget', value: mmoney(num(G('Sound Shore Bid Packages', 27, 'L'))), cls: 'hero' }, { label: 'Bidders invited', value: fmt(num(G('Sound Shore Bid Packages', 27, 'N')), '#,##0') }]) +
    Shell.card('Packages', sheetTable('Sound Shore Bid Packages', rows.concat([27]), ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R'],
      { head: 6, num: ['D', 'E', 'F', 'G', 'H', 'I', 'K', 'L', 'M', 'N', 'O'], tot: [27], maxh: '64vh' }), { cls: 'flush' }) +
    `<p class="note">The scope responsibility matrix between packages and the bid calendar at the status date are on the ${link('Sound Shore Bid Packages', 'Bid Packages report')}; the monthly spend by package on ${link('Sound Shore Cash Flow')}.</p>`;
};

RENDER.leveling = el => {
  const BL = 'Sound Shore Bid Leveling', res = [40, 41, 42, 43];
  el.innerHTML = Shell.head('Bid leveling', `${esc(T(BL, 5, 'C'))}: base bids levelled with plugs at our estimate for excluded scope, prequalified, ranked, with a best-and-final target. Bids, inclusions and rules are inputs.`) +
    Shell.kpis([{ label: 'Recommended', value: T(BL, 45, 'C') || '—', cls: 'hero' }, { label: 'Levelled price', value: mmoney(num(G(BL, 46, 'C'))) }, { label: 'Best-and-final target', value: mmoney(num(G(BL, 47, 'C'))) },
      { label: 'Savings vs budget at the target', value: mmoney(num(G(BL, 48, 'C'))) }, { label: 'Budget (escalated)', value: mmoney(num(G(BL, 6, 'C'))), sub: T(BL, 7, 'C') }]) +
    card2(Shell.card('Rules', fields(BL, [8, 9, 10, 11, 12, 13], 'B', 'C')),
      Shell.card('Levelled vs base bid', Shell.bars(res.flatMap(r => [{ label: str(G(BL, r, 'B')) + ' — levelled', value: num(G(BL, r, 'G')), text: mmoney(num(G(BL, r, 'G'))) }])) +
        `<p class="note" style="margin:8px 0 0">${esc(str(G(BL, 50, 'C')))}</p>`)) +
    Shell.card('Levelling — base bid plus plugs for excluded scope', sheetTable(BL, [18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28], ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K'],
      { labels: { B: 'Scope item', C: 'Our plug', D: str(G(BL, 16, 'D')) + ' — incl.?', E: 'Adjustment', F: str(G(BL, 16, 'F')) + ' — incl.?', G: 'Adjustment', H: str(G(BL, 16, 'H')) + ' — incl.?', I: 'Adjustment', J: str(G(BL, 16, 'J')) + ' — incl.?', K: 'Adjustment' },
        num: ['C', 'E', 'G', 'I', 'K'], tot: [26] }), { cls: 'flush' }) +
    card2(Shell.card('Prequalification', sheetTable(BL, [32, 33, 34, 35, 36], ['B', 'C', 'D', 'F', 'H', 'J'], { head: 31, num: ['C', 'D', 'F', 'H', 'J'] }), { cls: 'flush' }),
      Shell.card('Result', sheetTable(BL, res, ['B', 'C', 'D', 'E', 'G', 'H', 'J', 'K'], { head: 39, num: ['C', 'D', 'E', 'G', 'H', 'K'] }) + `<p class="note" style="margin:8px 12px">${esc(T(BL, 52, 'B'))}</p>`, { cls: 'flush' })) +
    `<p class="note">A ${esc(str(G(BL, 5, 'C')).split('—')[0].trim())} award feeds the ${link('Buyout & Long-Lead', 'buyout log')}. Notes on each bidder are on the ${link(BL, 'Bid Leveling report')}.</p>`;
};

RENDER.buyout = el => {
  const BO = 'Buyout & Long-Lead', pk = []; for (let r = 8; r <= 21; r++) pk.push(r);
  const ll = []; for (let r = 35; r <= 44; r++) ll.push(r);
  el.innerHTML = Shell.head('Buyout & long-lead', `${esc(T(BO, 5, 'B'))} ${esc(mmoney(num(G(BO, 5, 'D'))))}: trade buyout — qualification, levelled bids, best-and-final and award — and long-lead releases across the pipeline. Bids, awards and dates are inputs.`) +
    Shell.kpis([24, 25, 26, 27, 28, 29, 31].map(r => ({ label: str(G(BO, r, 'B')).replace(/\s*\(.*$/, ''), value: T(BO, r, 'F') || '—' }))) +
    Shell.card('Trade buyout', sheetTable(BO, pk.concat([22]), ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q', 'R', 'S', 'T'],
      { head: 7, num: ['C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'M', 'O', 'P', 'Q'], tot: [22], maxh: '60vh' }), { cls: 'flush' }) +
    Shell.card('Long-lead releases — order-by = need date less lead and submittal time', sheetTable(BO, ll.concat([45]), ['B', 'C', 'E', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P'],
      { head: 34, num: ['H', 'I', 'J', 'N', 'P'], tot: [45] }), { cls: 'flush', sub: [46, 47, 48].map(r => `${str(G(BO, r, 'B'))}: ${T(BO, r, 'F')}`).join(' · ') });
};

RENDER.cos = el => {
  const CO = 'Change Order Pricing';
  el.innerHTML = Shell.head('Change orders', 'Independent change-order pricing on a project under construction: labour, material, tax, equipment and sub-tier at the subcontract\'s terms, against what the subcontractor asked, and the owner contingency that pays for it. Hours, materials and terms are inputs.') +
    Shell.kpis([26, 27, 28, 31, 33, 34].map(r => ({ label: str(G(CO, r, 'C')).replace(/\s*\(.*$/, ''), value: r === 34 ? fmt(num(G(CO, r, 'D')), '0.0') + ' days' : mmoney(num(G(CO, r, 'D'))), cls: r === 33 ? 'hero' : '' }))) +
    Shell.card('Change-order worksheet', sheetTable(CO, [17, 18, 19, 20, 21, 22, 23], ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q'],
      { head: 16, num: ['F', 'G', 'H', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Q'], tot: [23] }), { cls: 'flush', sub: str(G(CO, 15, 'A')).replace(/^\d+\s*·\s*/, '') }) +
    card2(Shell.card('Pricing terms', fields(CO, [6, 7, 8, 9, 10, 11, 12, 13], 'C', 'D')), Shell.card('Labour rates', sheetTable(CO, [6, 7, 8, 9, 10, 11], ['G', 'H', 'J'], { labels: { G: 'Code', H: 'Trade', J: '$ / hr' }, num: ['J'] }), { cls: 'flush' })) +
    Shell.card('Technical clarifications & negotiation log', sheetTable(CO, [41, 42, 43, 44, 45, 46, 47], ['B', 'C', 'D', 'E', 'G', 'H', 'I', 'J', 'K'], { head: 40, num: ['G', 'H', 'I', 'J'], tot: [47] }), { cls: 'flush' });
};

RENDER.risk = el => {
  const RK = 'Risk & Key Issues', rows = []; for (let r = 10; r <= 21; r++) rows.push(r);
  el.innerHTML = Shell.head('Risk & key issues', 'A three-point range on each cost group, combined with correlation into the contingency the GMP needs at the chosen confidence, and the key issues the estimate is watching. Ranges and assumptions are inputs.') +
    Shell.kpis([24, 25, 26, 27, 29, 30, 31, 32].map(r => ({ label: str(G(RK, r, 'B')).replace(/\s*\(.*$/, ''), value: r === 32 ? pct1(num(G(RK, r, 'D'))) : mmoney(num(G(RK, r, 'D'))), cls: r === 31 ? (num(G(RK, r, 'D')) < 0 ? 'bad' : 'good') : '' }))) +
    card2(Shell.card('Assumptions', fields(RK, [5, 6], 'B', 'D')), Shell.card('Key issues by status', sheetTable(RK, [17, 18, 19, 20], ['M', 'N'], { labels: { M: 'Status', N: 'Issues' }, num: ['N'] }), { cls: 'flush' })) +
    Shell.card('Range estimate by cost group', sheetTable(RK, rows.concat([22]), ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K'], { head: 9, num: ['D', 'E', 'F', 'G', 'H', 'I', 'J', 'K'], tot: [22] }), { cls: 'flush' }) +
    Shell.card('Key issues', sheetTable(RK, [6, 7, 8, 9, 10, 11, 12, 13, 14, 15], ['L', 'M', 'N', 'O', 'P', 'Q'], { head: 5, num: ['N'] }), { cls: 'flush' });
};

function monthSeries(sheet, labelRow, rows, c1, c2) {
  const si = SI[sheet], labels = [], series = rows.map(() => []);
  for (let c = c1; c <= c2; c++) {
    const d = E.g(si, labelRow, c);
    if (typeof d !== 'number') continue;
    labels.push(W.toDate(d).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', year: '2-digit' }));
    rows.forEach((r, i) => { const v = E.g(si, r, c); series[i].push(typeof v === 'number' && isFinite(v) ? v : null); });
  }
  return { labels, series };
}
RENDER.cash = el => {
  const SC = 'Sound Shore Cash Flow', ss = monthSeries(SC, 6, [30, 31], 4, SHEETS[SI[SC]].maxC - 1);
  const ct = monthSeries('Contractor Cash Flow', 5, [9, 10, 13], 4, SHEETS[SI['Contractor Cash Flow']].maxC);
  const dv = monthSeries('Development Cash Flow', 5, [16, 18], 4, SHEETS[SI['Development Cash Flow']].maxC);
  let cum = 0; const eqCum = dv.series[1].map(v => (cum += v || 0));
  el.innerHTML = Shell.head('Cash flow', 'Sound Shore\'s cost-loaded schedule, and the monthly cash flow of every project for the contractor and the developer. They follow every estimate, schedule and financing input.') +
    Shell.kpis([35, 36, 37, 38].map(r => { const t = T(SC, r, 'D'), i = t.indexOf(' — '); return { label: str(G(SC, r, 'C')).replace(/\s*\(.*$/, ''), value: r === 35 || r === 38 ? mmoney(num(G(SC, r, 'D'))) : i > 0 ? t.slice(0, i) : t, sub: r === 36 && i > 0 ? t.slice(i + 3) : '' }; })) +
    Shell.card('Sound Shore Lofts — monthly spend and cumulative (S-curve)', Shell.lineChart(ss.labels, [{ name: 'Monthly spend', values: ss.series[0], color: '#93B4F0' }, { name: 'Cumulative', values: ss.series[1], color: '#2563EB' }],
      { label: 'Sound Shore spend by month', h: 260 }), { sub: [39, 40, 41].map(r => `${str(G(SC, r, 'C'))}: ${mmoney(num(G(SC, r, 'D')))}`).join(' · ') }) +
    card2(Shell.card('Contractor — all projects, by month', Shell.lineChart(ct.labels, [{ name: 'Received from owners', values: ct.series[0], color: '#15803D' }, { name: 'Paid out', values: ct.series[1], color: '#EB6834', dash: true },
        { name: 'Cumulative cash position', values: ct.series[2], color: '#1E293B' }], { label: 'Contractor cash flow', h: 240 })),
      Shell.card('Developer — all projects, by month', Shell.lineChart(dv.labels, [{ name: 'Construction-loan balance', values: dv.series[0], color: '#EB6834' }, { name: 'Cumulative equity cash flow', values: eqCum, color: '#2563EB' }],
        { label: 'Developer cash flow', h: 240 }))) +
    Shell.card('Annual cash flows — all projects', sheetTable(PS, [27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37], ['B', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'], { head: 26, num: ['D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'] }), { cls: 'flush' }) +
    `<p class="note">Month by month and project by project: ${link('Development Cash Flow')} · ${link('Contractor Cash Flow')} · ${link(SC)}.</p>`;
};

RENDER.sequence = el => {
  const MM = 'Means, Methods & Sequence', si = SI[MM], acts = [];
  for (let r = 16; r <= 37; r++) { const id = str(E.g(si, r, 2)); if (!id) continue; acts.push({ r, label: `${id} ${str(E.g(si, r, 4))}`, sub: str(E.g(si, r, 3)), start: E.g(si, r, 27), finish: E.g(si, r, 28), crit: num(E.g(si, r, 26)) === 0 }); }
  el.innerHTML = Shell.head('Sequence & schedule', 'Each activity\'s method, production and crews give its duration; predecessors and lags give the critical path, the finish and the peak manpower against the site\'s capacity. Crews, lags and fixed durations are inputs.') +
    Shell.kpis([5, 6, 7, 8, 9, 10, 11, 12].map(r => ({ label: str(G(MM, r, 'D')).replace(/\s*\(.*$/, ''), value: T(MM, r, 'E') || '—', cls: r === 9 ? (num(G(MM, r, 'E')) < 0 ? 'bad' : 'good') : '' }))) +
    Shell.card('Timeline', `<div class="gantt-legend"><span><i style="background:#93B4F0"></i>Activity</span><span><i style="background:#E26D5A"></i>Critical (no float)</span></div>` + Shell.gantt(acts, { title: 'Activities' })) +
    Shell.card('Activities', sheetTable(MM, acts.map(a => a.r), ['B', 'C', 'D', 'E', 'F', 'G', 'I', 'J', 'K', 'L', 'M', 'N', 'O', 'P', 'Z', 'AA', 'AB'],
      { head: 15, num: ['F', 'I', 'J', 'K', 'L', 'M', 'P', 'Z'], maxh: '60vh' }), { cls: 'flush' }) +
    `<p class="note">Crews and production rates come from ${link('Crew Build-Ups & Production')}; premium time to accelerate the framing-to-finishes window is on ${link('Labor Escalation & Premium Time')}.</p>`;
};

RENDER.proforma = el => {
  const cols = ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M'], nums = ['D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M'];
  const sect = (title, head, r1, r2, tot) => { const rows = []; for (let r = r1; r <= r2; r++) if (!isBlank(G(PF, r, 'B'))) rows.push(r); return Shell.card(title, sheetTable(PF, rows, cols, { head, num: nums, tot: tot || [] }), { cls: 'flush' }); };
  const R = 'ROIC & IRR Forecast';
  el.innerHTML = Shell.head('Pro forma & returns', 'The developer\'s pro forma for every project: budget, revenue and NOI, value and development profit, financing and equity returns, and the contractor\'s fee and cash. Land, soft costs, rents, cap rates and loan terms are inputs.') +
    Shell.kpis([{ label: 'Total development cost', value: mmoney(num(G(PF, 50, 'M'))) }, { label: 'Stabilized NOI', value: mmoney(num(G(PF, 64, 'M'))) + ' / yr' }, { label: 'Value', value: mmoney(num(G(PF, 69, 'M'))) },
      { label: 'Development profit', value: mmoney(num(G(PF, 72, 'M'))), cls: 'hero' }, { label: 'Equity multiple', value: xv(G(PF, 85, 'M')) }, { label: 'Levered IRR', value: pct1(G(PF, 87, 'M')) }]) +
    sect('Program and timing', 19, 20, 33) + sect('Development budget', 36, 37, 51, [43, 47, 50]) + sect('Revenue and net operating income', 54, 55, 64, [64]) +
    sect('Value and development profit', 67, 68, 76, [72]) + sect('Financing and equity returns', 79, 80, 87, [87]) + sect('Contractor (from the contractor cash flow)', 90, 91, 98) +
    card2(Shell.card('ROIC assumptions', fields(R, [5, 6, 7, 8, 9, 10, 11, 12, 13, 15], 'B', 'D')),
      Shell.card('ROIC and IRR by project', sheetTable(R, [19, 21, 27, 28, 29, 30, 32, 33, 34, 35, 36], cols, { head: 18, num: nums }), { cls: 'flush' }), 'g-5-7') +
    `<p class="note">${esc(str(G(PF, 100, 'B')))}</p>`;
};

RENDER.finance = el => {
  const s = SI[PFIN], g = (r, c) => E.g(s, r, c), yrs = []; for (let c = 6; c <= 35; c++) yrs.push(c);
  const tenor = num(g(19, 4)), hold = num(g(29, 4)), lastY = Math.min(30, Math.max(tenor, hold) + 1);
  const shown = yrs.filter(c => num(g(70, c)) <= lastY);
  const lab = shown.map(c => 'Y' + num(g(70, c)));
  const ser = r => shown.map(c => { const v = g(r, c); return typeof v === 'number' && isFinite(v) ? v : null; });
  const schedCols = ['B', 'C', 'D', 'E'].concat(shown.map(c => colL(c)));
  const sched = []; for (let r = 71; r <= 116; r++) if (!isBlank(g(r, 2))) sched.push(r);
  const irr = v => (typeof v === 'number' ? pct1(v) : str(v) || '—');
  el.innerHTML = Shell.head('Project finance', `Refinance ${esc(str(g(6, 4)))} at stabilization with a non-recourse term loan sized on its cash flow, instead of selling it: debt sized by the lowest of a DSCR, a loan-to-value and a debt-yield limit, repaid on a sculpted or level profile, tested every year (ADSCR, LLCR, PLCR), with cash run through a cascade — debt service, the reserve account, a lock-up test — before it reaches equity.`) +
    Shell.kpis([{ label: 'Term loan', value: mmoney(num(g(42, 4))), sub: `${str(g(43, 4))} binds · ${pct1(num(g(44, 4)))} LTV`, cls: 'hero' }, { label: 'Cash to equity at the refinance', value: mmoney(num(g(50, 4))), cls: num(g(50, 4)) < 0 ? 'bad' : 'good', sub: num(g(50, 4)) < 0 ? 'equity puts money in' : 'cash out' },
      { label: 'Minimum ADSCR', value: xv(g(55, 4)), cls: num(g(55, 4)) + 5e-5 < num(g(20, 4)) ? 'bad' : 'good' }, { label: 'Minimum LLCR', value: xv(g(57, 4)) }, { label: 'PLCR', value: xv(g(59, 4)) },
      { label: 'Equity IRR — hold', value: irr(g(62, 4)), sub: `vs ${irr(g(16, 4))} sold at stabilization` }, { label: 'Equity multiple', value: xv(g(64, 4)) }]) +
    `<div class="grid g-5-7" style="margin-top:16px">` +
    Shell.card('Project and loan terms', `<div class="sh-form">${fieldHTML(KEY(s, 6, 4), 'Project', { wide: true, help: 'Any of the nine; its NOI, cost and value come from the pro forma.' })}${[18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33].map(r => fieldHTML(KEY(s, r, 4), str(g(r, 2)))).join('')}</div>`) +
    `<div>` + Shell.card('Cash flow and debt service', Shell.lineChart(lab, [{ name: 'CFADS', values: ser(77), color: '#15803D' }, { name: 'Debt service', values: ser(83), color: '#2563EB' }, { name: 'Distribution to equity', values: ser(106), color: '#EB6834', dash: true }],
        { label: 'CFADS and debt service by year', h: 230 }), { sub: `${str(g(23, 4))} repayment over ${tenor} years at ${pct1(num(g(18, 4)))}` }) +
      Shell.card('Loan balance', Shell.lineChart(lab, [{ name: 'Closing balance', values: ser(86), color: '#1E293B' }, { name: 'Debt-service reserve', values: ser(101), color: '#93B4F0' }], { label: 'Loan balance by year', h: 200 })) + `</div></div>` +
    card2(Shell.card('Debt sizing', sheetTable(PFIN, [8, 9, 10, 11, 12, 14, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 47, 48, 49, 50, 51], ['B', 'C', 'D', 'E'], { labels: { B: 'Item', C: 'Unit', D: 'Value', E: 'Basis' }, num: ['D'], tot: [42, 50] }), { cls: 'flush' }),
      Shell.card('Results', sheetTable(PFIN, [55, 56, 57, 58, 59, 60, 61, 62, 63, 64, 65, 66, 67], ['B', 'C', 'D', 'E'], { head: 54, num: ['D'], tot: [55, 62, 65] }), { cls: 'flush' })) +
    Shell.card(`Annual schedule — years 0 to ${lastY}`, sheetTable(PFIN, sched, schedCols, { head: 70, num: schedCols.slice(2), tot: [77, 83, 106, 113, 115], maxh: '62vh' }), { cls: 'flush', sub: `The ${link(PFIN, 'Project Finance report')} has all 30 years.`.replace(/<[^>]+>/g, '') }) +
    Shell.card('Refinance capacity — every project at the same terms', sheetTable(PFIN, [120, 121, 122, 123, 124, 125, 126, 127, 128, 129, 130, 131], ['B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M'],
      { head: 119, num: ['D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L', 'M'], tot: [126, 129] }), { cls: 'flush', sub: 'Annuity sizing on year-1 cash flow: a quick read across the portfolio; the full schedule above is for the project you pick.' }) +
    Shell.card('How it works', `<ul class="ql">${[134, 135, 136, 137, 138, 139].map(r => `<li>${esc(str(g(r, 2)))}</li>`).join('')}</ul>`);
};

RENDER.opps = el => {
  const OE = 'Opportunity Evaluation', site = []; for (let r = 15; r <= 62; r++) if (!isBlank(G(OE, r, 'B'))) site.push(r);
  const pur = []; for (let r = 71; r <= 86; r++) if (!isBlank(G(OE, r, 'B'))) pur.push(r);
  el.innerHTML = Shell.head('Opportunities', 'New development sites screened on cost, value, yield, ROIC and residual land value with a weighted score, and construction pursuits screened for expected fee, risk and estimating capacity (bid / no-bid). Every assumption is an input.') +
    card2(Shell.card('Screening rules — sites', fields(OE, [5, 6, 7, 8, 9, 10, 11], 'B', 'D')), Shell.card('Screening rules — pursuits', fields(OE, [65, 66, 67, 68], 'B', 'D'))) +
    Shell.card('New development sites', sheetTable(OE, site, ['B', 'C', 'D', 'E', 'F', 'G'], { head: 14, num: ['D', 'E', 'F', 'G'], tot: [47, 50, 61, 62], maxh: '64vh' }), { cls: 'flush' }) +
    Shell.card('Construction pursuits — bid / no-bid', sheetTable(OE, pur, ['B', 'C', 'D', 'E', 'F', 'G'], { head: 70, num: ['D', 'E', 'F', 'G'], tot: [81, 86] }), { cls: 'flush' });
};

let repQuery = '';
RENDER.reports = el => {
  const listed = new Set(GROUPS.flatMap(g => g[1])), other = SHEETS.map(s => s.name).filter(n => !listed.has(n));
  const groups = other.length ? GROUPS.concat([['Other', other]]) : GROUPS, q = repQuery.trim().toLowerCase();
  const html = groups.map(([g, list]) => {
    const items = list.filter(n => n in SI && (!q || n.toLowerCase().includes(q) || descOf(n).toLowerCase().includes(q)));
    return items.length ? `<div class="rep-group">${esc(g)}</div><div class="rep-list">${items.map(n => `<a class="rep" href="#report/${esc(slug(n))}"><b>${esc(n)}</b><span>${esc(descOf(n) || ' ')}</span></a>`).join('')}</div>` : '';
  }).join('');
  el.innerHTML = Shell.head('Reports', `Every tab of the development model, laid out as a report, grouped as the workbook's Index groups them. They follow the colour convention: blue inputs, black calculations, green figures pulled from another tab.`,
    `<input class="sh-search" id="repq" type="search" placeholder="Find a report" value="${esc(repQuery)}" aria-label="Find a report">`) + (html || '<p class="sh-empty">No report matches.</p>');
  const qi = el.querySelector('#repq');
  qi.addEventListener('input', () => { repQuery = qi.value; const p = qi.selectionStart; rerender(); const n = $('repq'); n.focus(); n.setSelectionRange(p, p); });
};

const PAL = ['#2A78D6', '#EB6834', '#1BAF7A', '#EDA100', '#E87BA4', '#008300', '#6250D6', '#E34948'];   // chart series on the reports, not text
function codingCard() {
  const A = CODING.audit || {}, n = x => Number(x || 0).toLocaleString();
  const nF = M.order.length, nX = XS.size;
  return `<div class="card"><h2>Model check: colour coding</h2>
    <p class="note" style="margin:0 0 8px">Each cell's colour comes from what its formula does, worked out for all ${SHEETS.length} tabs when the workbook was compiled, so the scheme is the same on every tab whatever colours the workbook file uses.</p>
    <div class="dt-wrap"><table class="dt"><thead><tr><th>Convention</th><th class="n">In this model</th><th>In the workbook file</th></tr></thead><tbody>
    <tr><td><span class="kk k-in">Blue</span> hard-coded inputs and assumptions</td><td class="n">${n(INPUTS.size)}</td><td>${n(A.inputs_blue)} of the ${n(A.inputs_marked)} inputs it marks are blue. ${n(A.promoted_num)} more typed numbers that formulas read (sample data such as the cost database and bids) and ${n(A.dv_choices)} dropdown choices are inputs here too.</td></tr>
    <tr><td><span class="kk k-key">Yellow</span> key inputs</td><td class="n">${n(KEYIN.size)}</td><td>${n(A.key_yellow)} inputs shaded cream or yellow.</td></tr>
    <tr><td><span class="kk k-f">Black</span> calculations on their own tab</td><td class="n">${n(nF - nX)}</td><td>${n(A.same_black)} black, ${n(A.same_green)} green, ${n(A.same_other)} in other colours (white on banners, greys, dark blue on key results).</td></tr>
    <tr><td><span class="kk k-x">Green</span> pulled from other tabs</td><td class="n">${n(nX)}</td><td>${n(A.cross_green)} green, ${n(A.cross_black)} black, ${n(A.cross_other)} in other colours.</td></tr>
    <tr><td><span class="kk k-e">Red</span> links to other files</td><td class="n">${n(EXT.size)}</td><td>None.</td></tr>
    <tr><td><span class="kk k-d">Purple</span> live data feeds</td><td class="n">${n(FEED.size)}</td><td>None.</td></tr>
    <tr><td><span class="kk vp">Green</span> <span class="kk vn">red</span> shading on favourable / unfavourable variances</td><td class="n">${n(VARS.size)}</td><td>Not shaded.</td></tr>
    </tbody></table></div>
    <p class="note">Each variance is read the way its tab defines it: budget less an award or commitment is favourable when positive; a bid, GMP or bottom-up estimate over its budget or the pro forma is unfavourable. Comparisons of two methods and statistics stay unshaded.</p></div>`;
}

/* ------------------------------------------------------------ the export brief: one summary of the model for both PowerPoint decks */
function brief() {
  const s = summary(), f = focusInfo(), MM = 'Means, Methods & Sequence', mm = SI[MM], co = SI['Change Order Pricing'], bo = SI['Buyout & Long-Lead'], rk = SI['Risk & Key Issues'];
  const firm = company.name || '';
  const phases = {};
  for (let r = 16; r <= 37; r++) { const d = str(E.g(mm, r, 3)), a = E.g(mm, r, 27), b = E.g(mm, r, 28); if (!d || typeof a !== 'number') continue; const p = phases[d] || (phases[d] = { name: d, start: a, finish: b, phase: true }); p.start = Math.min(p.start, a); p.finish = Math.max(p.finish, b); }
  const cg = num(E.g(co, 13, 4)), rem = num(E.g(co, 31, 4));
  return {
    kind: 'Residential & commercial',
    project: { name: projInfo.name || f.name, location: f.town || projInfo.location, client: projInfo.client || '', owner: projInfo.client || '', preparedBy: firm, start: f.start, finish: s.finish, designer: '',
      date: new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) },
    total: f.total, totalLabel: f.detailed ? 'Guaranteed maximum price' : 'Construction estimate',
    metrics: [{ label: 'Gross area', value: fmt(f.gsf, '#,##0') + ' GSF' }, { label: 'Per GSF', value: money(f.perGSF) }, f.units ? { label: 'Units', value: fmt(f.units, '#,##0') } : null,
      typeof f.perUnit === 'number' ? { label: 'Per unit', value: money(f.perUnit) } : null, { label: 'Estimate class', value: f.cls }].filter(Boolean),
    description: `${f.name}: ${f.type || f.family}${f.stories ? `, ${f.stories} storeys` : ''}${f.units ? `, ${fmt(f.units, '#,##0')} units` : ''}${f.rsf ? `, ${fmt(f.rsf, '#,##0')} RSF commercial` : ''}, in ${f.town}. ${s.basis}.`,
    sections: s.lines.filter(x => x.amount).map(x => ({ name: (/^\d{2}$/.test(x.code) ? 'Div ' + x.code + ' · ' : '') + x.name, amount: x.amount })),
    scope: { inclusions: s.inclusions, exclusions: s.exclusions, assumptions: [] },
    allowances: s.allowances.map(a => ({ name: a.desc, amount: a.amount })),
    alternates: s.alternates.map(a => ({ name: `${a.no} ${a.desc}`.trim(), amount: a.net, accepted: /^accept/i.test(a.accepted) })),
    schedule: Object.values(phases).sort((a, b) => a.start - b.start),
    team: { company: firm, contact: [company.contact, company.title].filter(Boolean).join(', '), phone: company.phone || '', license: company.license || '' },
    validity: 'Pricing is valid for 30 days and assumes the program, allowances, alternates and qualifications shown.',
    status: {
      dataDate: V(C.asOf), percentComplete: null, evm: null, scurve: null,
      headlines: [`Portfolio: ${str(E.g(SI[PS], 5, 5))}; hard cost ${mmoney(num(E.g(SI[PS], 6, 5)))}, development profit ${mmoney(num(E.g(SI[PS], 8, 5)))}.`,
        `${f.name}: ${f.stage} (${f.cls}), current estimate ${mmoney(f.total)}${f.detailed ? `, ${pct1(num(V(C.gmpVsPF)))} against the pro forma` : ''}.`,
        `Buyout (${str(E.g(bo, 5, 2)).split('—')[0].trim()}): ${str(E.g(bo, 28, 6))} packages awarded, ${mmoney(num(E.g(bo, 26, 6)))} projected savings; ${num(E.g(bo, 46, 6))} long-lead item${num(E.g(bo, 46, 6)) === 1 ? '' : 's'} to release now.`,
        `Key issues on the estimate: ${[17, 18, 19, 20].map(r => `${num(E.g(rk, r, 14))} ${str(E.g(rk, r, 13)).toLowerCase()}`).join(', ')}.`,
        `Model checks: ${str(V(C.checks))} passing.`],
      costStatus: '', scheduleStatus: (() => { const fl = num(E.g(mm, 9, 5)); return `Sound Shore's sequence finishes ${Math.abs(fl).toFixed(1)} months ${fl >= 0 ? 'inside' : 'beyond'} its ${num(E.g(mm, 8, 5))}-month plan; peak manpower ${fmt(num(E.g(mm, 11, 5)), '#,##0')} of ${fmt(num(E.g(mm, 12, 5)), '#,##0')} on site.`; })(),
      costReport: [...Array(14).keys()].map(i => 8 + i).map(r => ({ name: str(E.g(bo, r, 2)), budget: num(E.g(bo, r, 4)), committed: num(E.g(bo, r, 13)), actual: null, forecast: num(E.g(bo, r, 15)), variance: num(E.g(bo, r, 16)) })),
      cos: [...Array(6).keys()].map(i => 17 + i).map(r => ({ no: str(E.g(co, r, 2)), desc: str(E.g(co, r, 3)), amount: num(E.g(co, r, 15)), status: str(E.g(co, r, 4)) })).filter(x => x.desc),
      coTotals: { approved: num(E.g(co, 28, 4)), pending: num(E.g(co, 32, 4)) },
      contingency: { budget: cg, drawn: cg - rem, remaining: rem, pctUsed: cg ? (cg - rem) / cg : null },
      // the range estimate: each cost group's expected overrun (PERT mean less most likely) and its share of the variance
      risks: [...Array(12).keys()].map(i => 10 + i).map(r => ({ id: str(E.g(rk, r, 2)), name: str(E.g(rk, r, 3)), prob: null, emv: num(E.g(rk, r, 9)) - num(E.g(rk, r, 4)),
        status: `${(num(E.g(rk, r, 11)) * 100).toFixed(0)}% of the variance` })).filter(x => x.name),
      riskEMV: num(E.g(rk, 25, 4)) - num(E.g(rk, 24, 4)),
      milestones: [...Array(22).keys()].map(i => 16 + i).filter(r => str(E.g(mm, r, 2)) && num(E.g(mm, r, 26)) === 0).map(r => ({ name: `${str(E.g(mm, r, 2))} ${str(E.g(mm, r, 4))}`, baseline: E.g(mm, r, 28), forecast: E.g(mm, r, 28), variance: 0 })),
    },
  };
}

/* ------------------------------------------------------------ export and more menus */
const fileBase = () => ((projInfo.name || focusInfo().name || 'Development model').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Development model');
async function buildDeck(which) {
  toast(which === 'status' ? 'Building the monthly status deck…' : 'Building the proposal deck…', 20000);
  try {
    await Shell.loadScript('/static/shell/lib/pptxgen.bundle.js');
    const blob = await (which === 'status' ? BidDeck.status(brief()) : BidDeck.proposal(brief()));
    const name = `${fileBase()} - ${which === 'status' ? 'monthly status' : 'proposal'}.pptx`;
    Shell.saveBlob(name, blob);
    toast(`Saved ${name}.`, 6000);
  } catch (e) { toast('The PowerPoint could not be built: ' + e.message, 8000); }
}
async function serverFile(path, name) {
  if (!PID) { toast('Open this model from a Bidline project to make its PDFs and QuickBooks files.'); return; }
  toast('Making ' + name + '…', 20000);
  try { await flushPersist(); await Shell.download(`/api/projects/${encodeURIComponent(PID)}/${path}`, name); toast('Saved ' + name + '.', 5000); }
  catch (e) { toast(e.message, 9000); }
}
function exportItems() {
  const need = !PID ? 'Open this model from a Bidline project to make it.' : '';
  return [
    { h: 'Excel' }, { icon: 'xls', label: 'Excel workbook', sub: `The ${SHEETS.length}-tab workbook with your changes, recalculated in Excel`, action: () => saveWorkbook() },
    { h: 'PDF' },
    { icon: 'pdf', label: 'Bid submission package', sub: 'Cover sheet, bid form, proposal letter and estimate summary in one PDF', action: () => serverFile('billing/bid_package.pdf', `${fileBase()} - bid package.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Bid form', sub: 'Base bid in figures and words, alternates, allowances, addenda, signature', action: () => serverFile('billing/bid_form.pdf', `${fileBase()} - bid form.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Proposal letter', action: () => serverFile('billing/proposal.pdf', `${fileBase()} - proposal.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Client estimate summary', action: () => serverFile('billing/estimate.pdf', `${fileBase()} - estimate summary.pdf`), disabled: !PID, why: need },
    { h: 'PowerPoint' }, { icon: 'ppt', label: 'Client proposal deck', sub: 'Project, price, schedule of values, scope, allowances, alternates, schedule', action: () => buildDeck('proposal') },
    { icon: 'ppt', label: 'Monthly owner status deck', sub: 'Portfolio headlines, buyout, change orders, owner contingency, risk, critical path', action: () => buildDeck('status') },
    { h: 'QuickBooks' },
    { icon: 'qb', label: 'Customer and products (QuickBooks Online)', sub: 'Two CSV files to import before the first invoice', action: async () => { await serverFile('qb/customers.csv', 'customers.csv'); await serverFile('qb/items.csv', 'products and services.csv'); }, disabled: !PID, why: need },
    { icon: 'qb', label: 'Invoices (QuickBooks Online)', sub: 'One invoice per pay application, net of retainage (CSV)', action: () => serverFile('qb/invoices.csv', `${fileBase()} - QBO invoices.csv`), disabled: !PID, why: need },
    { icon: 'qb', label: 'QuickBooks Desktop file', sub: 'Customer, items, the estimate and the invoices in one IIF import', action: () => serverFile('qb/quickbooks.iif', `${fileBase()} - QuickBooks Desktop.iif`), disabled: !PID, why: need },
    { icon: 'qb', label: 'Pay applications…', sub: 'Make a pay application or pick which ones to export, on Proposals & billing', action: () => Shell.go('page/bill'), disabled: !PID, why: need },
  ];
}
function moreItems() {
  return [
    { icon: 'undo', label: 'Undo last change', sub: 'Ctrl+Z', action: undo, disabled: !undoStack.length, why: 'Nothing to undo.' },
    { icon: 'upload', label: 'Open an Excel workbook…', sub: 'Read the inputs, labels and figures of a saved copy of this workbook', action: () => $('fileIn').click() },
    { icon: 'reset', label: 'Reset every change', sub: 'Inputs, labels and figures back to the published workbook (Ctrl+Z undoes it)', action: () => {
      const keys = [...E.overrides.keys()];
      editGroup++; for (const k of keys) setCell(k, E.base.has(k) ? E.base.get(k) : null);
      recalcAll();
      toast(`${keys.length.toLocaleString()} changed cell${keys.length === 1 ? '' : 's'} put back to the published workbook.`, 10000, { label: 'Undo', fn: undo });
    } },
    { sep: true }, { icon: 'home', label: 'All projects', href: '/' },
  ];
}

/* ------------------------------------------------------------ sheet view */
let cur = null;
const cellText = (si, r, c, v) => (v === null || v === undefined ? '' : fmt(v, nfOf(si, r, c)));
let DESC = null;   // each tab's one-line description, from the Index & Read Me tab (its names are HYPERLINK formulas)
function descOf(name) {
  if (!DESC) {
    DESC = {};
    const si = SI['Index & Read Me'];
    if (si !== undefined) for (let r = 1; r <= SHEETS[si].maxR; r++) {
      const n = E.vals.get(KEY(si, r, 2)), d = E.vals.get(KEY(si, r, 3));
      if (typeof n === 'string' && n in SI && typeof d === 'string' && d) DESC[n] = d;
    }
  }
  return DESC[name] || '';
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
    if (typeof v === 'string' && STY[cl[2]] && STY[cl[2]].wr) {   // a wrapped heading: its longest word fits on one line
      const word = v.split(/\s+/).reduce((a, w) => (w.length > a.length ? w : a), '');
      if (word.length < 4) continue;
      const sp = span.get(pos), c2 = sp ? Math.min(sh.maxC, c + sp[1] - 1) : c;
      let have = 0; for (let cc = c; cc <= c2; cc++) have += cols[cc - 1];
      const need = needW(word, STY[cl[2]], false);
      if (need > have) cols[c2 - 1] += need - have;
      continue;
    }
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
  // whole sheet for each cell (over a minute on a long tab)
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
  $('sheetdesc').textContent = descOf(sh.name); $('sheetdesc').title = descOf(sh.name);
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
  const keys = [...E.overrides.keys()].filter(k => Math.floor(k / 10000000) === si);
  el.innerHTML = keys.length ? `<span class="kk chg">${keys.length.toLocaleString()} changed on this tab</span><button type="button" class="sh-btn sm" id="resetTab">Put this tab back</button>` : '';
  const b = $('resetTab');
  if (b) b.onclick = () => { editGroup++; for (const k of keys) setCell(k, E.base.has(k) ? E.base.get(k) : null); recalcAll(); toast(`${keys.length} cell${keys.length === 1 ? '' : 's'} on this tab put back to the template. Ctrl+Z undoes it.`, 7000); };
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
      if (op === 'fx') hit = E.rule(vals);
      else if (op === 'equal') hit = typeof vals[0] === 'string' ? typeof v === 'string' && v.toLowerCase() === vals[0].toLowerCase() : typeof v === 'number' && Math.abs(v - vals[0]) < 1e-9;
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
function compact(v) { const a = Math.abs(v); return a >= 1e9 ? (v / 1e9).toFixed(1) + 'B' : a >= 1e6 ? (v / 1e6).toFixed(a >= 1e7 ? 0 : 1) + 'M' : a >= 1e3 ? (v / 1e3).toFixed(a >= 1e4 ? 0 : 1) + 'K' : String(Math.round(v * 100) / 100); }
function niceStep(span) { if (!(span > 0)) return 1; const raw = span / 5, p = Math.pow(10, Math.floor(Math.log10(raw))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= raw - 1e-12) return m * p; return 10 * p; }
function seriesData(ch) {
  return ch.series.map((s, i) => {
    const [vs, vr1, vc1, vr2, vc2] = s.val; const [cs, cr1, cc1] = s.cat || s.val;
    const vals = [], cats = [];
    const horiz = vr1 === vr2 && vc2 > vc1;
    const n = horiz ? vc2 - vc1 + 1 : vr2 - vr1 + 1;
    for (let j = 0; j < n; j++) {
      const v = horiz ? E.g(vs, vr1, vc1 + j) : E.g(vs, vr1 + j, vc1);
      vals.push(typeof v === 'number' ? v : 0);
      const cv = s.cat ? (horiz && s.cat[1] === s.cat[3] ? E.g(cs, cr1, cc1 + j) : E.g(cs, cr1 + j, cc1)) : j + 1;
      cats.push(cv === null || cv === undefined ? '' : typeof cv === 'number' && cv > 30000 && cv < 80000 ? fmt(cv, 'mmm yy') : String(cv));
    }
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
  const ticks = Math.max(1, Math.round((hi - lo) / step));
  const vpos = v => (v - lo) / (hi - lo);
  if (ch.kind === 'bar') {
    for (let t = 0; t <= ticks; t++) { const v = lo + (hi - lo) * t / ticks, x = pad.l + vpos(v) * iw; out.push(`<line x1="${x}" x2="${x}" y1="${pad.t}" y2="${pad.t + ih}" stroke="#E5E8EB"/><text x="${x}" y="${pad.t + ih + 14}" text-anchor="middle" fill="#5E6B76">${esc(compact(v))}</text>`); }
    const bh = ih / Math.max(n, 1);
    for (let i = 0; i < n; i++) {
      const y0 = pad.t + i * bh;
      out.push(`<text x="${pad.l - 6}" y="${y0 + bh / 2 + 3}" text-anchor="end" fill="#1B2A33">${esc(cats[i].length > 26 ? cats[i].slice(0, 25) + '…' : cats[i])}</text>`);
      if (ch.stacked) { let ap = 0, an = 0; for (const s of S) { const v = s.vals[i]; const acc = v >= 0 ? ap : an; const x0 = pad.l + vpos(acc) * iw, x1 = pad.l + vpos(acc + v) * iw; out.push(`<rect x="${Math.min(x0, x1)}" y="${y0 + bh * 0.18}" width="${Math.max(0, Math.abs(x1 - x0) - 1)}" height="${bh * 0.64}" fill="${s.color}"/>`); if (v >= 0) ap += v; else an += v; } }
      else S.forEach((s, j) => { const bw = bh * 0.7 / S.length; const x0 = pad.l + vpos(0) * iw, x1 = pad.l + vpos(s.vals[i]) * iw; out.push(`<rect x="${Math.min(x0, x1)}" y="${y0 + bh * 0.15 + j * bw}" width="${Math.abs(x1 - x0)}" height="${Math.max(1, bw - 1)}" fill="${s.color}" rx="2"/>`); });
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
        else S.forEach((s, j) => { const cw = bw * 0.7 / S.length; const y0 = pad.t + ih - vpos(0) * ih, y1 = pad.t + ih - vpos(s.vals[i]) * ih; out.push(`<rect x="${x0 + bw * 0.15 + j * cw}" y="${Math.min(y0, y1)}" width="${Math.max(1, cw - 1)}" height="${Math.abs(y1 - y0)}" fill="${s.color}" rx="2"/>`); });
      }
    } else {
      for (const s of S) out.push(`<polyline fill="none" stroke="${s.color}" stroke-width="2" points="${s.vals.map((v, i) => `${pad.l + i * bw + bw / 2},${pad.t + ih - vpos(v) * ih}`).join(' ')}"/>`);
    }
  }
  if (legend) { let x = pad.l; for (const s of S) { out.push(`<rect x="${x}" y="${h - 16}" width="10" height="10" fill="${s.color}" rx="2"/><text x="${x + 14}" y="${h - 7}" fill="#1B2A33">${esc(s.name.slice(0, 40))}</text>`); x += 24 + Math.min(40, s.name.length) * 5.6; } }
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
    try { box.innerHTML = `<div class="ct">${esc(ch.title || '')}</div>${drawChart(ch, ch.w - 2, ch.h - 30)}`; } catch (e) { box.innerHTML = `<div class="ct">${esc(ch.title || '')}</div>`; }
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
function parseInput(raw, kind, nf) {
  const s = String(raw).trim();
  if (s === '') return null;
  if (kind === 'date') { const d = Date.parse(s + 'T00:00:00Z'); return isNaN(d) ? undefined : W.toSerial(d); }
  if (kind === 'select') return isNaN(Number(s)) ? s : Number(s);
  const pct = /%/.test(nf || '');
  const n = Number(s.replace(/[$,\s]/g, '').replace(/%$/, ''));
  if (isNaN(n)) return s;
  return pct ? n / 100 : n;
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
    if (v !== prev) applyEdit(k, v);
  }
}
function nextInput(td, back) {
  const keys = [...cur.els.keys()].filter(k => INPUTS.has(k)).sort((a, b) => a - b);
  const i = keys.indexOf(+td.dataset.k);
  return keys[i + (back ? -1 : 1)];
}
$('paper').addEventListener('scroll', () => { const p = $('paper'), sx = p.scrollLeft > 0; if (p.classList.contains('sx') !== sx) p.classList.toggle('sx', sx); }, { passive: true });
$('paper').addEventListener('scroll', bandScroll, { passive: true });
// the frozen panes are fitted to the window: when a resize changes what fits, lay the tab out again where it was
{ let t = 0; window.addEventListener('resize', () => { clearTimeout(t); t = setTimeout(() => {
  const p = $('paper'); if (!cur || !p || !p.offsetParent) return;
  const f = fitFreeze(cur.si, cur.colLeft); if ([f.fr0, f.fr, f.fc].join() === cur.frz) return;
  if (editor) closeEditor(true);
  const top = p.scrollTop, left = p.scrollLeft; renderSheet(cur.si); p.scrollTop = top; p.scrollLeft = left;
}, 250); }); }
$('paper').addEventListener('click', e => {
  const td = e.target.closest('td[data-k]');
  if (!td || td.classList.contains('lock')) return;
  const k = +td.dataset.k;
  if (linkIndex.has(k)) { Shell.go('report/' + slug(SHEETS[linkIndex.get(k)].name)); return; }
  if (FORMULA.has(k)) { toast('That figure is a formula: it is worked out from other cells, so it stays as it is. Change the cells it reads.', 5000); return; }
  openEditor(td);
});
$('paper').addEventListener('scroll', () => { if (editor && editor.td.classList.contains('fz')) closeEditor(true); }, { passive: true });

/* ------------------------------------------------------------ Excel import / export */
const NS = 'http://schemas.openxmlformats.org/spreadsheetml/2006/main';
const parseXml = s => new DOMParser().parseFromString(s, 'application/xml');
const relPath = t => (t.startsWith('/') ? t.slice(1) : 'xl/' + t.replace(/^\.\//, ''));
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
async function openWorkbook(file) {
  let wb;
  if (typeof JSZip === 'undefined') { toast('The Excel reader did not load. Reload the page.'); return; }
  try { wb = await readWorkbook(file); } catch (e) { toast('That file could not be read as an Excel workbook.'); return; }
  if (!wb.sheets[PP] || !wb.sheets[PF] || !wb.sheets[GMP]) { toast('This does not look like the residential & commercial development workbook. Nothing was loaded.', 6000); return; }
  const had = E.overrides.size > 0;
  E.resetInputs();
  let n = 0;
  const take = (k, v) => {
    if (v && typeof v === 'object') return;
    const was = E.base.get(k) ?? null;
    if (v !== was && !(typeof v === 'number' && typeof was === 'number' && Math.abs(v - was) < 1e-12)) { E.setInput(k, v); n++; }
  };
  for (const [name, sh] of Object.entries(wb.sheets)) {
    const si = SI[name]; if (si === undefined) continue;
    for (const [addr, el] of sh.cells) {
      if (el.getElementsByTagName('f').length) continue;
      const [r, c] = parseA1(addr), k = KEY(si, r, c);
      if (EDITABLE(k)) take(k, xmlValue(el, wb.strings));
    }
  }
  for (const k of E.base.keys()) {
    if (!EDITABLE(k)) continue;
    const a = addrOf(k), i = a.lastIndexOf('!'), sh = wb.sheets[a.slice(0, i)];
    if (sh && !sh.cells.has(a.slice(i + 1))) take(k, null);
  }
  loaded = wb; baseline = null;
  recalcAll();
  const f = focusInfo();
  toast(`Loaded ${wb.name}: ${n} cell${n === 1 ? '' : 's'} differ from the published workbook. ${f.name}: current estimate ${money(f.total)}.${had ? ' Changes made here before were replaced by the file\'s values.' : ''}${wb.sheets[PFIN] ? '' : ' The file has no Project Finance tab: that tab keeps its settings.'}`, 9000);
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
async function saveWorkbook() {
  toast('Building the Excel workbook…', 20000);
  try {
    if (!loaded) {
      const r = await fetch('template.xlsx');
      if (!r.ok) throw new Error('the workbook template is missing');
      loaded = await readWorkbook(new File([await r.blob()], 'template.xlsx'));
      loaded.fromTemplate = true;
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
    // refresh the cached results so the file reads correctly even before Excel recalculates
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
    const out = wb.fromTemplate ? `${(fileBase().replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Development model')} - model.xlsx` : wb.name.replace(/\.xls[xm]$/i, '') + ' - updated.xlsx';
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = out; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 4000);
    toast(`${n} changed cell${n === 1 ? '' : 's'} written into ${out}. Excel recalculates it on opening.`, 7000);
  } catch (err) { toast('Saving failed: ' + err.message, 7000); }
}
$('fileIn').addEventListener('change', e => { const f = e.target.files[0]; e.target.value = ''; if (f) openWorkbook(f); });
document.addEventListener('dragover', e => { if (e.dataTransfer && [...e.dataTransfer.types].includes('Files')) e.preventDefault(); });
document.addEventListener('drop', e => { const f = e.dataTransfer && e.dataTransfer.files[0]; if (f && /\.xls[xm]$/i.test(f.name)) { e.preventDefault(); openWorkbook(f); } });

/* ------------------------------------------------------------ Bidline */
function applyEntries(list) {
  for (const [a, v] of list || []) { const k = typeof a === 'string' && a.includes('!') ? keyOf(a) : null; if (k !== null && k !== undefined && EDITABLE(k)) E.setInput(k, v); }
}
async function hostStart() {
  if (HOST !== 'bidline' || !PID) return false;
  try {
    const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/gc`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    projInfo = d.info || {}; company = d.company || {};
    if (d.state && Array.isArray(d.state.overrides)) {
      applyEntries(d.state.overrides);
      const fr = +(d.state.focus || DETAIL_ROW); focus = fr >= FIRST_ROW && fr <= LAST_ROW ? fr : DETAIL_ROW;
      return `Loaded the model saved in Bidline${d.state.saved ? ' on ' + d.state.saved : ''}.`;
    }
    return 'New residential & commercial model: the published nine-project portfolio, with Sound Shore Lofts priced as a full GMP. On Setup, pick the project this one stands for: its current estimate is the price on your proposals and billing.';
  } catch (e) { return 'Bidline did not answer; this model will not be saved to the project.'; }
}

/* ------------------------------------------------------------ start */
(async () => {
  buildNav();
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  let msg = null;
  if (PID) msg = await hostStart();
  if (PID && window.BidNames) await BidNames.attach({ E, keyOf, addrOf, FORMULA, model: 'gc', pid: PID, toast, refresh: () => { E.recalc(); refreshHeader(); rerender(); } });   // contractor names (shell/names.js)
  else try {
    const raw = JSON.parse(localStorage.getItem(LS) || 'null');
    if (raw && Array.isArray(raw.edits)) { applyEntries(raw.edits); if (raw.focus) focus = +raw.focus; if (raw.edits.length) msg = `Restored ${raw.edits.length} change${raw.edits.length === 1 ? '' : 's'} from your last visit.`; }
  } catch (e) { /* nothing saved */ }
  const isNew = PID && msg && /^New residential/.test(msg);
  E.recalc();
  baseline = focusInfo().total;
  refreshHeader();
  Shell.start(route, isNew ? 'setup' : 'dashboard');
  window.GCApp = { E, keyOf, SLUGS, SHEETS, V, C, brief, summary, focusInfo, setFocus: r => setFocus(r) };   // for the browser tests
  $('loading').remove();
  if (PID && msg && !/did not answer/.test(msg)) persist();
  if (msg) toast(msg, 9000);
})();
}
