{
'use strict';
/* Retail store: the owner's model for opening a store — site selection, the location pro forma (assumptions, opening costs,
   lease, five-year P&L, year-one monthly), the project timeline and build-out budget, staffing and training, the opening
   day and the first months after it — built from the owner's own six retail workbooks (rsw/build_rs_wb.py), every formula
   live (engine.js + model.js compiled from the workbook). Inside Bidline it is served at /retail/?pid=<project>; the
   project's price there is the store's total net investment, and the project controls (RFIs, change orders, pay
   applications...) are the same as for every other project type. */
const M = window.RS_MODEL;
const W = window.WBEngine;
const E = W.Engine(M, window.makeRSFX);
const KEY = W.KEY;
window.RSE = Object.freeze({ value: k => E.vals.get(k) });   // read-only view of the calculated values, for the page tests
const SHEETS = M.sheets;
const SI = Object.fromEntries(SHEETS.map((s, i) => [s.name, i]));
const STY = M.styles, FMTS = M.fmts;
const INPUTS = new Set(M.inputs);
const FORMULA = new Set(M.order);
const EDITABLE = k => !FORMULA.has(k);
const CODING = M.coding || { cross: [], key: [], promoted: [], external: [], feeds: [], variance: [], audit: null };
const XS = new Set(CODING.cross), KEYIN = new Set(CODING.key), EXT = new Set(CODING.external), FEED = new Set(CODING.feeds);
const VARS = new Map(CODING.variance);
const MODEL_VER = 'rs-1.0';
const LS = 'rs-1.0-edits';
const HOST = (window.RS_HOST && window.RS_HOST.kind) || 'web';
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
const AS = 'Assumptions', OC = 'Store Opening Costs', LA = 'Lease Analysis', PL = '5-Year P&L', Y1 = 'Year 1 Monthly', TL = 'Project Timeline', BB = 'Build-Out Budget';
const C = {
  name: `${AS}!C6`, gla: `${AS}!C7`, selling: `${AS}!C8`, rent: `${AS}!C9`, start: `${TL}!D5`, opening: `${TL}!H5`,
  invest: `${OC}!C24`, hard: `${OC}!C12`, soft: `${OC}!C19`, cont: `${OC}!C21`, ti: `${OC}!C22`,
  ebitda1: `${PL}!C38`, ebitda2: `${PL}!D38`, margin2: `${PL}!D39`, roic2: `${PL}!D46`, sales1: `${PL}!C8`, sales2: `${PL}!D8`, psf2: `${PL}!D47`,
  occ2: `${LA}!D16`, occCost2: `${LA}!D14`,
  tlDays: `${TL}!E92`, tlDone: `${TL}!E93`, tlLate: `${TL}!E94`, tlPct: `${TL}!E95`,
  budget: `${BB}!C56`, actual: `${BB}!D56`,
  heads: 'Staffing Plan!D8', payroll: 'Staffing Plan!H10', hired: 'Staffing Plan!K8', open: 'Staffing Plan!K9',
  readyPct: 'Opening Day Checklist!F9', readyIssues: 'Opening Day Checklist!F10',
};
let company = {}, projInfo = {};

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

/* ------------------------------------------------------------ tabs, grouped by the stage of the store */
const NAVG = [   // [id, sidebar label, icon, tabs]
  ['site', 'Site selection', 'geo', ['Site Scorecard', 'Site Data', 'Site Instructions']],
  ['proforma', 'Pro forma', 'profit', ['Assumptions', 'Store Opening Costs', 'Lease Analysis', '5-Year P&L', 'Year 1 Monthly']],
  ['timeline', 'Timeline & budget', 'schedule', ['Project Timeline', 'Build-Out Budget', 'Key Contacts']],
  ['staffing', 'Staffing & training', 'company', ['Staffing Plan', 'Hiring Timeline', 'Training Curriculum', 'Interview Scorecard']],
  ['opening', 'Opening day', 'check', ['Opening Day Checklist', 'Emergency Contacts', 'Opening Week Log']],
  ['post', 'After opening', 'dashboard', ['Monthly Dashboard', 'Daily Sales Tracker', '12-Month Trend']],
];
const GROUPS = NAVG.map(g => [g[1], g[3]]);
const GROUP_OF = Object.fromEntries(NAVG.flatMap(g => g[3].map(n => [n, g[0]])));
const RS_DESC = {
  'Site Scorecard': 'Up to three sites scored 1–5 on demographics, traffic, co-tenancy, access, the space and the deal: weighted composite, rank and GO / NO-GO.',
  'Site Data': 'The raw data behind each site\'s scores.', 'Site Instructions': 'How to use the site scorecard.',
  'Assumptions': 'The store, its lease, sales, margins, operating costs and opening costs: every pro forma figure starts here.',
  'Store Opening Costs': 'One-time capital: build-out, fixtures, signage, lighting, POS, security, inventory, soft costs, contingency, less the TI allowance.',
  'Lease Analysis': 'Ten years of base rent, free rent, CAM and percentage rent, and occupancy cost as a share of sales.',
  '5-Year P&L': 'Sales, cost of goods, payroll, occupancy and operating costs to store-level EBITDA, the return on the investment and sales per SF.',
  'Year 1 Monthly': 'The first year month by month, with the sales seasonality.',
  'Project Timeline': 'Lease execution to grand opening: tasks, owners, dates and status on a week-by-week chart.',
  'Build-Out Budget': 'Budget against actual by line, with the variance and status.', 'Key Contacts': 'The project team.',
  'Staffing Plan': 'Roles, headcount, pay, hours and hire-by dates, with the annual payroll.', 'Hiring Timeline': 'When each role is sourced, hired and trained.',
  'Training Curriculum': 'The two-week pre-opening training program.', 'Interview Scorecard': 'A weighted scorecard for each interview.',
  'Opening Day Checklist': 'The opening day hour by hour.', 'Emergency Contacts': 'Who to call on opening day.', 'Opening Week Log': 'The first seven days\' sales, traffic and labor.',
  'Monthly Dashboard': 'A month against plan: sales, traffic and conversion, margin, operating costs, EBITDA and productivity.',
  'Daily Sales Tracker': 'Daily actuals with the KPIs and the month to date.', '12-Month Trend': 'The first year\'s metrics month over month.',
};
const isoOf = v => (typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : str(v));
const dateText = v => (typeof v === 'number' ? W.toDate(v).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'long', day: 'numeric', year: 'numeric' }) : '—');

/* ------------------------------------------------------------ what Bidline keeps with the project */
function summary() {
  const n = a => num(V(a));
  const oc = SI[OC], lines = [];
  for (const r of [6, 7, 8, 9, 10, 11, 14, 15, 16, 17, 18, 21, 22]) { const a = num(E.g(oc, r, 3)); if (a) lines.push({ code: String(r), name: str(E.g(oc, r, 2)), amount: a }); }
  return {
    store: str(V(C.name)), gla: n(C.gla), selling: n(C.selling), total: n(C.invest), opening: isoOf(V(C.opening)), start: isoOf(V(C.start)),
    ebitda2: n(C.ebitda2), margin2: n(C.margin2), roic2: n(C.roic2), sales2: n(C.sales2), psf2: n(C.psf2), occ2: n(C.occ2),
    budget: n(C.budget), actual: n(C.actual), timeline_pct: n(C.tlPct), hired: n(C.hired), open_roles: n(C.open), ready_pct: n(C.readyPct), lines,
  };
}
let saveT = null, saving = null;
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  const body = { model: MODEL_VER, overrides: savedEntries(), total: num(V(C.invest)), summary: summary() };
  saving = fetch(`/api/projects/${encodeURIComponent(PID)}/retail/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(r => { if (!r.ok) throw new Error(r.status); }).catch(() => toast('Could not save to Bidline. Is it still running?'))
    .finally(() => { saving = null; if (!saveT) Shell.saving(false); });
  return saving;
}
const flushPersist = () => (PID && saveT ? saveNow() : saving || Promise.resolve());
// the window closing or the page changing within the save delay: send what is waiting, with keepalive so it arrives
addEventListener('pagehide', () => { if (PID && saveT) saveNow(true); });
function persist() {
  if (PID) { Shell.saving(true); clearTimeout(saveT); saveT = setTimeout(saveNow, 700); return; }
  try { localStorage.setItem(LS, JSON.stringify({ edits: savedEntries() })); } catch (e) { /* storage unavailable */ }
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
  const inv = num(V(C.invest));
  if (baseline === null) baseline = inv;
  $('bidtag').textContent = money(inv);
  const d = inv - baseline;
  $('bidsub').textContent = ['Total net investment', num(V(C.gla)) ? `${fmt(num(V(C.gla)), '#,##0')} SF` : '', typeof V(C.opening) === 'number' ? 'opens ' + dateText(V(C.opening)) : '',
    Math.abs(d) >= 0.5 ? `${d > 0 ? '+' : '−'}${mmoney(Math.abs(d))} vs start` : ''].filter(Boolean).join(' · ');
  const nm = str(V(C.name));
  $('projname').textContent = projInfo.name || nm || 'Retail store';
  $('projsub').textContent = ['Retail store', nm && nm !== projInfo.name ? nm : ''].filter(Boolean).join(' · ');
  $('projline').textContent = [nm, projInfo.location].filter(Boolean).join(' · ');
}

/* ------------------------------------------------------------ screens and navigation */
const SLUGS = Object.fromEntries(SHEETS.map((s, i) => [slug(s.name), i]));
const SCREENS = {
  setup: { title: 'Setup', icon: 'setup' }, dashboard: { title: 'Dashboard', icon: 'dashboard' }, schedule: { title: 'Opening schedule', icon: 'schedule' },
  reports: { title: 'All tabs', icon: 'reports' },
};
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['structural', 'Structural quantities', 'walls'], ['tradebid', 'Trade windows', 'bids'], ['level', 'Trade bid leveling', 'bids'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['client', 'Client package', 'bill'], ['bill', 'Proposals & billing', 'bill']];
function buildNav() {
  const g = id => { const x = NAVG.find(n => n[0] === id); return { id: 'g/' + id, label: x[1], icon: x[2] }; };
  Shell.setNav([   // arranged by the standard modules (A to H), the same in every model's window
    { title: 'Store', items: [{ id: 'setup', label: 'Setup', icon: 'setup' }, { id: 'dashboard', label: 'Dashboard', icon: 'dashboard' }, g('site'), g('proforma'),
      { id: 'schedule', label: 'Opening schedule', icon: 'schedule' }, g('timeline'), g('staffing'), g('opening'), g('post')] },
    { title: 'Detail', items: [{ id: 'reports', label: `All ${SHEETS.length} tabs`, icon: 'reports' }] },
    Shell.controlsNav(PID),
    PID ? { title: 'Project', items: PAGES.map(([t, l, i]) => ({ id: 'page/' + t, label: l, icon: i })) } : null,
  ], 'store');
}
function groupTabs(name) {
  const g = NAVG.find(x => x[0] === GROUP_OF[name]), el = $('grouptabs');
  if (!el) return;
  if (!g) { el.hidden = true; el.innerHTML = ''; return; }
  el.hidden = false;
  el.innerHTML = g[3].map(n => `<a href="#g/${g[0]}/${slug(n)}"${n === name ? ' aria-current="page"' : ''}>${esc(n)}</a>`).join('');
}
function routeRS(id) {
  if (id.startsWith('g/')) {
    const [, g, sl] = id.split('/'), grp = NAVG.find(x => x[0] === g);
    if (!grp) { Shell.go('dashboard'); return; }
    const name = (sl && grp[3].find(n => slug(n) === sl)) || grp[3][0];
    closeEditor(false);
    view = 'report/' + slug(name);
    Shell.screen('report'); renderSheet(SI[name]); Shell.setTitle(grp[1], undefined);
    groupTabs(name);
    window.scrollTo(0, 0);
    return;
  }
  const el = $('grouptabs'); if (el) { el.hidden = true; el.innerHTML = ''; }
  route(id);
  if (id.startsWith('report/')) { const si = SLUGS[id.slice(7)]; if (si !== undefined) groupTabs(SHEETS[si].name); }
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
function applyEdit(k, v) {
  editGroup++;
  setCell(k, v);
  recalcAll();
}
function commitCell(k, raw, kind) {
  if (!EDITABLE(k)) return;
  const v = parseFor(k, raw, kind);
  if (v === undefined) { toast('That entry is not a number. Nothing changed.'); rerender(); return; }
  const prev = E.vals.get(k) ?? null;
  if (v === prev || (typeof v === 'number' && typeof prev === 'number' && Math.abs(v - prev) < 1e-12)) { rerender(); return; }
  applyEdit(k, v);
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
const T = (sheet, r, L) => tx(KEY(SI[sheet], r, colN(L)));
const G = (sheet, r, L) => E.g(SI[sheet], r, colN(L));
const card2 = (a, b, cls = 'g2') => `<div class="grid ${cls}" style="margin-top:16px">${a}${b}</div>`;
const pct1 = v => (typeof v === 'number' && isFinite(v) ? (v * 100).toFixed(1) + '%' : '—');
const tab = (name, text) => `<a href="#g/${GROUP_OF[name]}/${esc(slug(name))}">${esc(text || name)}</a>`;
const fields = (sheet, rows, labelL, valueL, o = {}) => `<div class="sh-form">${rows.map(r => fieldHTML(KEY(SI[sheet], r, colN(valueL)), str(G(sheet, r, labelL)).replace(/\s+/g, ' ').trim(), { help: o.help && str(G(sheet, r, o.help)).slice(0, 140) })).join('')}</div>`;

RENDER.setup = el => {
  el.innerHTML = Shell.head('Setup', 'The store and its lease, the sales plan and the project start. Everything else — operating costs, opening costs, the timeline\'s tasks, staffing, the checklists — is on its own tab; click any figure that is not a formula to change it.') +
    `<div class="grid g2">` +
    Shell.card('The store and its lease', fields(AS, [6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16], 'B', 'C', { help: 'E' })) +
    `<div>` + Shell.card('Sales', fields(AS, [19, 20, 21, 22, 23, 24], 'B', 'C', { help: 'E' })) +
    Shell.card('Project start', `<div class="sh-form">${fieldHTML(keyOf(C.start), 'Project start (lease execution)', { help: 'Every task on the timeline is dated from this day.' })}</div>
      <p class="note" style="margin:10px 0 0">Grand opening: <b>${esc(dateText(V(C.opening)))}</b>, from the timeline's Grand Opening Event. The staffing plan, the training program, the opening-day checklist and the monthly dashboard read it.</p>`) +
    Shell.card('More inputs', `<p style="margin:0">Margins, operating costs and opening costs: ${tab('Assumptions', 'the Assumptions tab')}. Task durations: ${tab('Project Timeline', 'the timeline')}. Budget lines: ${tab('Build-Out Budget', 'the build-out budget')}. Roles and pay: ${tab('Staffing Plan', 'the staffing plan')}.</p>`) +
    `</div></div>`;
};

RENDER.dashboard = el => {
  const n = a => num(V(a));
  const yrs = ['C', 'D', 'E', 'F', 'G'], ebitda = yrs.map(L => num(G(PL, 38, L))), sales = yrs.map(L => num(G(PL, 8, L)));
  const months = 'CDEFGHIJKLMN'.split(''), mlab = months.map(L => str(G(Y1, 4, L))), msales = months.map(L => num(G(Y1, 7, L))), mebitda = months.map(L => num(G(Y1, 31, L)));
  const sites = ['H', 'I', 'J'].map((L, i) => ({ name: str(G('Site Scorecard', 6, ['D', 'E', 'F'][i])), score: num(G('Site Scorecard', 50, L)), rec: str(G('Site Scorecard', 52, L)) }));
  const best = sites.filter(s => s.score).sort((a, b) => b.score - a.score)[0];
  const over = n(C.actual) > n(C.budget) && n(C.actual) > 0;
  el.innerHTML = Shell.head(`${esc(str(V(C.name)) || 'Retail store')}`, `${num(V(C.gla)) ? fmt(n(C.gla), '#,##0') + ' SF GLA · ' : ''}grand opening ${esc(dateText(V(C.opening)))}. The pro forma, the opening schedule, the build-out budget, staffing and opening readiness, from your retail workbooks.`) +
    Shell.kpis([{ label: 'Total net investment', value: mmoney(n(C.invest)), sub: `Hard ${mmoney(n(C.hard))} · soft ${mmoney(n(C.soft))} · TI ${mmoney(n(C.ti))}`, cls: 'hero' },
      { label: 'Store EBITDA — year 2', value: mmoney(n(C.ebitda2)), sub: `${pct1(n(C.margin2))} of ${mmoney(n(C.sales2))} sales`, cls: n(C.ebitda2) < 0 ? 'bad' : '' },
      { label: 'Return on investment — year 2', value: pct1(n(C.roic2)), sub: 'EBITDA ÷ net investment', cls: n(C.roic2) < 0 ? 'bad' : '' },
      { label: 'Sales per SF — year 2', value: money(n(C.psf2)), sub: `Occupancy ${pct1(n(C.occ2))} of sales` },
      { label: 'Build-out budget', value: mmoney(n(C.budget)), sub: n(C.actual) ? `${mmoney(n(C.actual))} spent${over ? ' — over' : ''}` : 'Nothing spent yet', cls: over ? 'bad' : '' },
      { label: 'Opening schedule', value: pct1(n(C.tlPct)), sub: `complete · ${n(C.tlLate)} task${n(C.tlLate) === 1 ? '' : 's'} delayed`, cls: n(C.tlLate) ? 'bad' : '' }]) +
    card2(Shell.card('Five-year store P&L', Shell.lineChart(yrs.map((L, i) => 'Year ' + (i + 1)), [{ name: 'Sales', values: sales, color: '#2563EB' }, { name: 'Store EBITDA', values: ebitda, color: '#EB6834' }], { label: 'Five-year store P&L', h: 240 })
      + `<p class="ctl-links">Open ${tab('5-Year P&L', 'the P&L')} or ${tab('Assumptions', 'the assumptions')}.</p>`, { sub: 'Sales and store-level EBITDA from the pro forma' }),
      Shell.card('Year one by month', Shell.lineChart(mlab, [{ name: 'Gross sales', values: msales, color: '#2563EB' }, { name: 'EBITDA', values: mebitda, color: '#EB6834' }], { label: 'Year one by month', h: 240 }),
        { sub: 'Seasonality from the Assumptions' })) +
    card2(Shell.card('Readiness', Shell.table([{ label: 'Measure' }, { label: 'Status', cls: 'n' }], [
      ['Site', best ? `${best.name || 'Best site'} · ${best.score.toFixed(2)} / 5 · ${best.rec}` : 'Not scored'],
      ['Opening schedule', `${pct1(n(C.tlPct))} complete · ${fmt(n(C.tlDays), '#,##0')} days`],
      ['Staffing', `${n(C.hired)} hired · ${n(C.open)} open · ${n(C.heads)} roles`], ['Annual store payroll (staffing plan)', money(n(C.payroll))],
      ['Opening-day checklist', `${pct1(n(C.readyPct))} done · ${n(C.readyIssues)} issues`],
    ].map(r => ({ cells: r.map(esc) })), {}), { cls: 'flush' }),
      Shell.card('Opening costs', sheetTable(OC, [6, 7, 8, 9, 10, 11, 12, 14, 15, 16, 17, 18, 19, 21, 22, 24], ['B', 'C', 'D'], { labels: { B: 'Line item', C: 'Amount', D: '% of total' }, num: ['C', 'D'], tot: [12, 19, 24] }), { cls: 'flush' }));
};

RENDER.schedule = el => {
  const si = SI[TL], acts = [];
  let phase = '';
  for (let r = 9; r <= 89; r++) {
    const no = E.g(si, r, 2), task = str(E.g(si, r, 3)), s0 = E.g(si, r, 5), f0 = E.g(si, r, 6);
    if (!no && task) { phase = task; acts.push({ label: task, phase: true, start: null, finish: null }); continue; }
    if (!task || typeof s0 !== 'number') continue;
    acts.push({ label: `${no}. ${task}`, sub: [str(E.g(si, r, 4)), str(E.g(si, r, 8))].filter(Boolean).join(' · '), start: s0, finish: f0, milestone: /^MILESTONE/i.test(task) || s0 === f0, crit: /Delayed/i.test(str(E.g(si, r, 8))) });
  }
  const dated = acts.filter(a => !a.phase);
  el.innerHTML = Shell.head('Opening schedule', `From lease execution on ${esc(dateText(V(C.start)))} to the grand opening on ${esc(dateText(V(C.opening)))}: every task of the timeline, dated from the project start. Change a task's offset, owner or status on ${tab('Project Timeline', 'the timeline tab')}.`) +
    Shell.kpis([{ label: 'Grand opening', value: dateText(V(C.opening)), cls: 'hero' }, { label: 'Project duration', value: `${fmt(num(V(C.tlDays)), '#,##0')} days` },
      { label: 'Tasks complete', value: `${num(V(C.tlDone))} of ${dated.length}`, sub: pct1(num(V(C.tlPct))) }, { label: 'Delayed', value: String(num(V(C.tlLate))), cls: num(V(C.tlLate)) ? 'bad' : '' }]) +
    Shell.card('Timeline', `<div class="gantt-legend"><span><i style="background:#93B4F0"></i>Task</span><span><i style="background:#E26D5A"></i>Delayed</span></div>` +
      Shell.gantt(acts.filter(a => !a.phase), { title: 'Tasks', today: W.toSerial(Date.now()) }));
};

let repQuery = '';
RENDER.reports = el => {
  const q = repQuery.trim().toLowerCase();
  const html = GROUPS.map(([g, list]) => {
    const items = list.filter(n => n in SI && (!q || n.toLowerCase().includes(q) || descOf(n).toLowerCase().includes(q)));
    return items.length ? `<div class="rep-group">${esc(g)}</div><div class="rep-list">${items.map(n => `<a class="rep" href="#g/${GROUP_OF[n]}/${esc(slug(n))}"><b>${esc(n)}</b><span>${esc(descOf(n) || ' ')}</span></a>`).join('')}</div>` : '';
  }).join('');
  el.innerHTML = Shell.head('All tabs', 'Every tab of the retail store model, laid out as in Excel. Blue cells are entries; formulas are black, or green where they read another tab. Click any cell that is not a formula to change it.',
    `<input class="sh-search" id="repq" type="search" placeholder="Find a tab" value="${esc(repQuery)}" aria-label="Find a tab">`) + (html || '<p class="sh-empty">No tab matches.</p>');
  const qi = el.querySelector('#repq');
  qi.addEventListener('input', () => { repQuery = qi.value; const p = qi.selectionStart; rerender(); const nn = $('repq'); nn.focus(); nn.setSelectionRange(p, p); });
};
const PAL = ['#2A78D6', '#EB6834', '#1BAF7A', '#EDA100', '#E87BA4', '#008300', '#6250D6', '#E34948'];

/* ------------------------------------------------------------ export and more menus */
const fileBase = () => ((projInfo.name || str(V(C.name)) || 'Retail store').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Retail store');
function exportItems() {
  return [{ h: 'Excel' }, { icon: 'xls', label: 'Retail store workbook', sub: `All ${SHEETS.length} tabs with your entries, recalculated in Excel`, action: () => saveWorkbook() }];
}
function moreItems() {
  return [
    { icon: 'undo', label: 'Undo last change', sub: 'Ctrl+Z', action: undo, disabled: !undoStack.length, why: 'Nothing to undo.' },
    { icon: 'upload', label: 'Open an Excel workbook…', sub: 'Read the entries of a saved copy of this workbook', action: () => $('fileIn').click() },
    { icon: 'reset', label: 'Reset every change', sub: 'Every entry back to the published workbook (Ctrl+Z undoes it)', action: () => {
      const keys = [...E.overrides.keys()];
      editGroup++; for (const kk of keys) setCell(kk, E.base.has(kk) ? E.base.get(kk) : null);
      recalcAll();
      toast(`${keys.length.toLocaleString()} changed cell${keys.length === 1 ? '' : 's'} put back.`, 10000, { label: 'Undo', fn: undo });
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
  if (!wb.sheets[AS] || !wb.sheets[PL]) { toast('This does not look like the retail store workbook (or the pro forma). Nothing was loaded.', 6000); return; }
  const had = E.overrides.size > 0;
  E.resetInputs();
  let nn = 0;
  const take = (k, v) => {
    if (v && typeof v === 'object') return;
    const was = E.base.get(k) ?? null;
    if (v !== was && !(typeof v === 'number' && typeof was === 'number' && Math.abs(v - was) < 1e-12)) { E.setInput(k, v); nn++; }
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
  toast(`Loaded ${wb.name}: ${nn} cell${nn === 1 ? '' : 's'} differ from the published workbook.${had ? ' Changes made here before were replaced by the file\'s values.' : ''}`, 9000);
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
    const out = wb.fromTemplate ? `${(fileBase().replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Store')} - retail store.xlsx` : wb.name.replace(/\.xls[xm]$/i, '') + ' - updated.xlsx';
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
    const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/retail`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    projInfo = d.info || {}; company = d.company || {};
    if (d.state && Array.isArray(d.state.overrides)) {
      applyEntries(d.state.overrides);
      return `Loaded the store model saved in Bidline${d.state.saved ? ' on ' + d.state.saved : ''}.`;
    }
    if (projInfo.name) E.setInput(keyOf(C.name), projInfo.name);
    return `New retail store: your retail workbooks with ${projInfo.name ? projInfo.name + ' as the store' : 'their sample store'}. Start on Setup: the store, its lease and the sales plan.`;
  } catch (e) { return 'Bidline did not answer; this model will not be saved to the project.'; }
}

/* ------------------------------------------------------------ start */
(async () => {
  DESC = RS_DESC;
  buildNav();
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  let msg = null;
  if (PID) msg = await hostStart();
  if (PID && window.BidNames) await BidNames.attach({ E, keyOf, addrOf, FORMULA, model: 'retail', pid: PID, toast, refresh: () => { E.recalc(); refreshHeader(); rerender(); } });   // contractor names (shell/names.js)
  else try {
    const raw = JSON.parse(localStorage.getItem(LS) || 'null');
    if (raw && Array.isArray(raw.edits)) { applyEntries(raw.edits); if (raw.edits.length) msg = `Restored ${raw.edits.length} change${raw.edits.length === 1 ? '' : 's'} from your last visit.`; }
  } catch (e) { /* nothing saved */ }
  const isNew = PID && msg && /^New retail store/.test(msg);
  E.recalc();
  baseline = num(V(C.invest));
  refreshHeader();
  Shell.start(routeRS, isNew ? 'setup' : 'dashboard');
  window.RSApp = { E, keyOf, SLUGS, SHEETS, V, C, summary, NAVG };   // for the browser tests
  $('loading').remove();
  if (PID && isNew) persist();
  if (msg) toast(msg, 9000);
})();
}
