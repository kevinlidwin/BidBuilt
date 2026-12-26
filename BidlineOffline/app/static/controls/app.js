{
'use strict';
/* Project controls: one workbook of logs and reports that every Bidline project type uses, whatever model prices it —
   RFIs, submittals, change orders, pay applications and draws, earned value and the WBS, bid comparison and procurement,
   certificates of insurance and the risk register, the punch list, closeout and lessons learned, and a status report
   across them all. Built from the owner's own twelve templates (ctlw/build_ctl_wb.py), every formula live (engine.js +
   model.js compiled from the workbook). Inside Bidline it is served at /controls/?pid=<project>, and the models show it
   in their own window (?embed=1): the same columns and the same reports for a retaining wall, a data center, a building,
   a framing subcontract or a store. Bidline fills in the project and the lists of trades and parties for its type. */
const M = window.CTL_MODEL;
const W = window.WBEngine;
const E = W.Engine(M, window.makeCTLFX);
const KEY = W.KEY;
window.CTLE = Object.freeze({ value: k => E.vals.get(k) });   // read-only view of the calculated values, for the page tests
const SHEETS = M.sheets;
const SI = Object.fromEntries(SHEETS.map((s, i) => [s.name, i]));
const STY = M.styles, FMTS = M.fmts;
const INPUTS = new Set(M.inputs);
const FORMULA = new Set(M.order);          // computed cells: they stay as they are
const EDITABLE = k => !FORMULA.has(k);     // every other cell can be typed over: entries, labels and blank rows
const CODING = M.coding || { cross: [], key: [], promoted: [], external: [], feeds: [], variance: [], audit: null };
const XS = new Set(CODING.cross), KEYIN = new Set(CODING.key), EXT = new Set(CODING.external), FEED = new Set(CODING.feeds);
const VARS = new Map(CODING.variance);
const MODEL_VER = 'ctl-1.0';
const LS = 'ctl-1.0-edits';
const HOST = (window.CTL_HOST && window.CTL_HOST.kind) || 'web';
const QS = new URLSearchParams(location.search);
const PID = HOST === 'bidline' ? QS.get('pid') : null;
const EMBED = QS.get('embed') === '1';      // shown inside a model's window: the model's sidebar is the navigation
if (EMBED) document.body.classList.add('embed');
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
const SU = 'Controls Setup', SR = 'Status Report';
const C = {
  name: `${SU}!C6`, location: `${SU}!C7`, owner: `${SU}!C8`, gc: `${SU}!C9`, architect: `${SU}!C10`, pm: `${SU}!C11`, contract: `${SU}!C12`,
  area: `${SU}!C13`, start: `${SU}!C14`, finish: `${SU}!C15`, rfiDays: `${SU}!C18`, subDays: `${SU}!C19`, retainage: `${SU}!C20`, coiWarn: `${SU}!C21`,
  rfiTotal: 'RFI Log!D8', rfiOpen: 'RFI Log!G8', rfiClosed: 'RFI Log!J8', rfiOverdue: 'RFI Log!D9', rfiAvg: 'RFI Log!G9', rfiOnTime: 'RFI Log!J9',
  rfiCost: 'RFI Log!M9', rfiSched: 'RFI Log!Q9',
  subTotal: 'Submittal Log!D8', subApproved: 'Submittal Log!G8', subReview: 'Submittal Log!J8', subResubmit: 'Submittal Log!N8', subRejected: 'Submittal Log!Q8',
  subNot: 'Submittal Log!D9', subOverdue: 'Submittal Log!G9', subPct: 'Submittal Log!N9',
  coCount: 'Change Order Log!D9', coApprovedN: 'Change Order Log!D10', coPendingN: 'Change Order Log!D11', coOriginal: 'Change Order Log!H9',
  coApproved: 'Change Order Log!H10', coRevised: 'Change Order Log!H11', coPct: 'Change Order Log!M9', coPending: 'Change Order Log!M10', coDays: 'Change Order Log!M11',
  payCompleted: 'Pay Application!H27', payRet: 'Pay Application!K27', payDue: 'Pay Application!H37', payPct: 'Pay Application!I27', paid: 'Draw History!I29',
  cpi: 'EVM Dashboard!G16', spi: 'EVM Dashboard!G18', eac: 'EVM Dashboard!C22', vac: 'EVM Dashboard!C27', health: 'EVM Dashboard!G25',
  riskTotal: 'Risk Register!D8', riskActive: 'Risk Register!D9', riskCrit: 'Risk Register!H8', riskHigh: 'Risk Register!H9', riskCost: 'Risk Register!M8',
  riskEMV: 'Risk Register!M10', riskDays: 'Risk Register!M9',
  coiParties: 'COI Tracker!D11', coiOK: 'COI Tracker!D12', coiPct: 'COI Tracker!O11', coiExpiring: 'COI Tracker!H12', coiExpired: 'COI Tracker!L12',
  coiMissing: 'COI Tracker!L11', coiNon: 'COI Tracker!H11',
  procTotal: 'Procurement Log!D8', procDelivered: 'Procurement Log!G8', procRisk: 'Procurement Log!M8', procPO: 'Procurement Log!J9', procPct: 'Procurement Log!M9',
  punchTotal: 'Punch List!D9', punchOpen: 'Punch List!D10', punchProg: 'Punch List!D11', punchCrit: 'Punch List!G10', punchPct: 'Punch List!G9', punchReady: 'Punch List!G11',
};
let company = {}, projInfo = {}, modelURL = '', kindLabel = '';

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

/* ------------------------------------------------------------ tabs, grouped the way the models' sidebars list them */
const NAVG = [   // [id, sidebar label, icon, tabs] — the same ids as Shell.CONTROLS, which every model's sidebar shows
  ['status', 'Status report', 'reports', ['Status Report', 'Controls Setup']],
  ['rfis', 'RFIs', 'rfis', ['RFI Log', 'RFI Summary', 'RFI Aging']],
  ['subs', 'Submittals', 'procure', ['Submittal Log', 'Submittal Summary']],
  ['cos', 'Change orders', 'cos', ['Change Order Log', 'CO Summary', 'CO Form']],
  ['pay', 'Pay applications', 'bill', ['Pay Application', 'Draw History', 'Lien Waivers']],
  ['evm', 'Earned value & WBS', 'cash', ['EVM Dashboard', 'EVM Periods', 'EVM by WBS', 'WBS Dictionary']],
  ['bids', 'Bids & procurement', 'bids', ['Bid Comparison', 'Bid Scorecard', 'Bid Notes', 'Procurement Log']],
  ['risk', 'Insurance & risk', 'risk', ['COI Tracker', 'COI Renewals', 'Insurance Requirements', 'Risk Register', 'Risk Heat Map', 'Risk Response Log']],
  ['closeout', 'Closeout & lessons', 'check', ['Punch List', 'Final Inspection', 'Closeout Checklist', 'Lessons Summary', 'Lessons Learned', 'Vendor Scorecard']],
];
const GROUPS = NAVG.map(g => [g[1], g[3]]);
const GROUP_OF = Object.fromEntries(NAVG.flatMap(g => g[3].map(n => [n, g[0]])));
const CTL_DESC = {
  'Controls Setup': 'The project, entered once, and the lists behind every dropdown and summary: trades, parties, punch areas, change reasons, risk categories, cost lines.',
  'Status Report': 'One page across every log: cost and change orders, payments, earned value, risk, RFIs and submittals, procurement, insurance, closeout.',
  'RFI Log': 'Every RFI from submission through response, with due dates, days open, cost and schedule impact.',
  'RFI Summary': 'RFIs by trade and by the party they are directed to: open, closed, response time, impacts.',
  'RFI Aging': 'Open RFIs by how long they have waited, by responsible party.',
  'Submittal Log': 'Shop drawings, product data and samples through review, with lead times and need-by dates.',
  'Submittal Summary': 'Submittal status by trade: approved, in review, resubmit, rejected, not submitted.',
  'Change Order Log': 'Every change: proposed and approved cost, days, status, the running total and the revised contract.',
  'CO Summary': 'Change orders by trade and by reason: proposed, approved, negotiated savings, days.',
  'CO Form': 'The change-order request form to attach to each change.',
  'COI Tracker': 'Certificates of insurance against the contract minimums: limits, additional insured, expiry, licenses.',
  'COI Renewals': 'Renewal requests and follow-up for expiring certificates.',
  'Insurance Requirements': 'The coverage the contract and lease require, for reference.',
  'Procurement Log': 'Materials and equipment from purchase order to delivery: lead times, need-by dates, status.',
  'Punch List': 'Deficiencies by area and trade through completion and verification.',
  'Final Inspection': 'The walkthrough checklist before accepting the work.',
  'Closeout Checklist': 'Inspections, documents, warranties and close-out items before final payment.',
  'Risk Register': 'Risks scored by probability and impact, with cost and schedule exposure and the response plan.',
  'Risk Heat Map': 'Probability against impact: how many risks sit in each cell.',
  'Risk Response Log': 'Mitigation actions, reviews and residual scores.',
  'Pay Application': 'Schedule of values and the payment due, in AIA G702/G703 form.',
  'Draw History': 'Every pay application from submission to payment, retainage and cumulative paid.',
  'Lien Waivers': 'Conditional and unconditional waivers from the contractor and each subcontractor.',
  'EVM Dashboard': 'Planned value, earned value and actual cost: CPI, SPI, estimates at completion and project health.',
  'EVM Periods': 'Cumulative PV, EV and AC each period: the S-curve.',
  'EVM by WBS': 'Earned value by work package, to see where cost or schedule slips.',
  'WBS Dictionary': 'Work packages with their cost codes, scope, budget, owner, duration and completion criteria.',
  'Bid Comparison': 'Bidders side by side: pricing by line, alternates, schedule, terms and references.',
  'Bid Scorecard': 'Weighted evaluation of each bidder: price, schedule, experience, team, subcontractors, terms.',
  'Bid Notes': 'Due-diligence notes and red flags for each bidder.',
  'Lessons Summary': 'The project against its plan: budget, change orders, schedule, RFIs, submittals, punch.',
  'Lessons Learned': 'What worked, what did not, and what to do differently next time.',
  'Vendor Scorecard': 'The contractor, subcontractors and vendors rated for the next project.',
};
const isoOf = v => (typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : str(v));

/* ------------------------------------------------------------ what Bidline keeps with the project */
function rowsOf(sheet, r1, r2, cols, need) {   // the filled rows of a log: {letter: value}
  const si = SI[sheet], out = [];
  for (let r = r1; r <= r2; r++) {
    const g = L => { const v = E.vals.get(KEY(si, r, colN(L))); return v === undefined ? null : v; };
    if (str(g(need)).trim() === '') continue;
    const o = { row: r };
    for (const [k, L] of Object.entries(cols)) o[k] = g(L);
    out.push(o);
  }
  return out;
}
function summary() {
  const n = a => num(V(a)), t = a => str(V(a));
  return {
    project: t(C.name), contract: n(C.contract), revised: n(C.coRevised),
    rfis: { total: n(C.rfiTotal), open: n(C.rfiOpen), overdue: n(C.rfiOverdue), avg_days: V(C.rfiAvg), cost: n(C.rfiCost), days: n(C.rfiSched) },
    submittals: { total: n(C.subTotal), approved: n(C.subApproved), in_review: n(C.subReview), overdue: n(C.subOverdue), not_submitted: n(C.subNot), complete: n(C.subPct) },
    cos: { count: n(C.coCount), approved: n(C.coApproved), approved_n: n(C.coApprovedN), pending: n(C.coPending), pending_n: n(C.coPendingN), pct: n(C.coPct), days: n(C.coDays) },
    pay: { completed: n(C.payCompleted), retainage: n(C.payRet), due: n(C.payDue), pct: n(C.payPct), paid: n(C.paid) },
    evm: { cpi: n(C.cpi), spi: n(C.spi), eac: n(C.eac), health: t(C.health) },
    risk: { total: n(C.riskTotal), active: n(C.riskActive), critical: n(C.riskCrit), high: n(C.riskHigh), exposure: n(C.riskCost), emv: n(C.riskEMV), days: n(C.riskDays) },
    coi: { parties: n(C.coiParties), compliant: n(C.coiOK), pct: n(C.coiPct), expiring: n(C.coiExpiring), expired: n(C.coiExpired), missing: n(C.coiMissing), noncompliant: n(C.coiNon) },
    procurement: { items: n(C.procTotal), delivered: n(C.procDelivered), at_risk: n(C.procRisk), po_value: n(C.procPO), pct: n(C.procPct) },
    punch: { items: n(C.punchTotal), open: n(C.punchOpen) + n(C.punchProg), critical: n(C.punchCrit), resolved: n(C.punchPct), ready: t(C.punchReady) },
    // the change orders and the RFIs with a cost or time impact: Bidline's forecast reads them
    co_log: rowsOf('Change Order Log', 15, 114, { no: 'B', date: 'C', desc: 'D', by: 'E', trade: 'F', reason: 'G', proposed: 'H', approved: 'I', days: 'J', status: 'K', approved_on: 'L' }, 'D')
      .map(o => ({ ...o, date: isoOf(o.date), approved_on: isoOf(o.approved_on) })),
    rfi_log: rowsOf('RFI Log', 12, 211, { no: 'B', date: 'C', by: 'D', to: 'E', trade: 'F', priority: 'G', question: 'H', due: 'I', answered: 'J', cost: 'N', days: 'O', status: 'P', co_ref: 'Q' }, 'H')
      .map(o => ({ ...o, date: isoOf(o.date), due: isoOf(o.due), answered: isoOf(o.answered) })),
  };
}
let saveT = null, saving = null;
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  const body = { model: MODEL_VER, overrides: savedEntries(), summary: summary() };
  saving = fetch(`/api/projects/${encodeURIComponent(PID)}/controls/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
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
  const rev = num(V(C.coRevised));
  $('bidtag').textContent = rev ? money(rev) : 'Project controls';
  $('bidsub').textContent = [rev ? 'Revised contract' : '', `${num(V(C.rfiOpen))} open RFI${num(V(C.rfiOpen)) === 1 ? '' : 's'}`,
    `${num(V(C.coPendingN))} change order${num(V(C.coPendingN)) === 1 ? '' : 's'} pending`].filter(Boolean).join(' · ');
  const nm = str(V(C.name)).replace(/^\[.*\]$/, '');
  $('projname').textContent = projInfo.name || nm || 'Project controls';
  $('projsub').textContent = ['Project controls', kindLabel].filter(Boolean).join(' · ');
  $('projline').textContent = [projInfo.name || nm, str(V(C.gc)).replace(/^\[.*\]$/, '')].filter(Boolean).join(' · ');
}

/* ------------------------------------------------------------ screens and navigation */
const SLUGS = Object.fromEntries(SHEETS.map((s, i) => [slug(s.name), i]));
const SCREENS = {
  status: { title: 'Status report', icon: 'reports' }, setup: { title: 'Setup & lists', icon: 'setup' }, reports: { title: 'All tabs', icon: 'reports' },
};
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['bill', 'Proposals & billing', 'bill']];
function buildNav() {   // Shell.setNav arranges the screens by the standard modules (A to H), the same in every window
  Shell.setNav([
    PID && modelURL ? { title: 'Model', keep: 'top', items: [{ id: 'model', label: 'Open the model', icon: 'estimate' }] } : null,
    { title: 'Project controls', items: [{ id: 'status', label: 'Status report', icon: 'reports' }, { id: 'setup', label: 'Setup & lists', icon: 'setup' }]
      .concat(NAVG.slice(1).map(([id, label, icon]) => ({ id: 'g/' + id, label, icon }))) },
    { title: 'Detail', items: [{ id: 'reports', label: `All ${SHEETS.length} tabs`, icon: 'reports' }] },
    PID ? { title: 'Project', items: PAGES.map(([t, l, i]) => ({ id: 'page/' + t, label: l, icon: i })) } : null,
  ], 'controls');
}
// the tabs of the open group, above the sheet: in a model's window they are the only way between them
function groupTabs(name) {
  const g = NAVG.find(x => x[0] === GROUP_OF[name]), el = $('grouptabs');
  if (!el) return;
  if (!g) { el.hidden = true; el.innerHTML = ''; return; }
  el.hidden = false;
  el.innerHTML = g[3].map(n => `<a href="#g/${g[0]}/${slug(n)}"${n === name ? ' aria-current="page"' : ''}>${esc(n)}</a>`).join('') +
    (EMBED ? `<span class="gt-sp"></span><a class="gt-x" href="#status">Status report</a><button type="button" class="sh-btn sm" id="gtXls">Excel workbook</button>` : '');
  const b = $('gtXls');
  if (b) b.onclick = () => saveWorkbook();
}
function routeCtl(id) {
  if (id === 'model') { if (modelURL) flushPersist().then(() => { location.href = modelURL; }); return; }
  if (id.startsWith('g/')) {
    const [, g, sl] = id.split('/'), grp = NAVG.find(x => x[0] === g);
    if (!grp) { Shell.go('status'); return; }
    const name = (sl && grp[3].find(n => slug(n) === sl)) || grp[3][0];
    if (g === 'status' && !sl) { routeCtl('status'); return; }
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
function applyEdit(k, v) {   // one change from a screen, a report cell or the editor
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
const pct0 = v => (typeof v === 'number' && isFinite(v) ? Math.round(v * 100) + '%' : '—');
const tab = (name, text) => `<a href="#g/${GROUP_OF[name]}/${esc(slug(name))}">${esc(text || name)}</a>`;
const blankish = v => str(v).replace(/^\[.*\]$/, '').trim();

RENDER.status = el => {
  const n = a => num(V(a));
  const health = str(V(C.health)), hcls = /^GREEN/.test(health) ? 'good' : /^YELLOW/.test(health) ? 'warn' : /^RED/.test(health) ? 'bad' : '';
  const tiles = [
    { label: 'Revised contract', value: mmoney(n(C.coRevised)), sub: `${mmoney(n(C.coApproved))} approved changes · ${pct0(n(C.coPct))} of the original`, cls: 'hero' },
    { label: 'Pending change orders', value: mmoney(n(C.coPending)), sub: `${n(C.coPendingN)} pending · ${n(C.coApprovedN)} approved` },
    { label: 'Open RFIs', value: String(n(C.rfiOpen)), sub: `${n(C.rfiOverdue)} overdue · ${n(C.rfiTotal)} logged`, cls: n(C.rfiOverdue) ? 'bad' : '' },
    { label: 'Submittals complete', value: pct0(n(C.subPct)), sub: `${n(C.subApproved)} approved · ${n(C.subOverdue)} overdue`, cls: n(C.subOverdue) ? 'bad' : '' },
    { label: 'Risk exposure (EMV)', value: mmoney(n(C.riskEMV)), sub: `${n(C.riskActive)} active · ${n(C.riskCrit)} critical` },
    { label: 'Insurance compliant', value: pct0(n(C.coiPct)), sub: `${n(C.coiExpired)} expired · ${n(C.coiMissing)} missing · ${n(C.coiExpiring)} expiring`, cls: n(C.coiExpired) ? 'bad' : '' },
  ];
  const tbl = (rows, col) => { const v = String.fromCharCode(col.charCodeAt(0) + 1); return sheetTable(SR, rows, [col, v], { labels: { [col]: 'Measure', [v]: 'Value' }, num: [v] }); };
  const links = list => `<p class="ctl-links">Open ${list.map(([nm, t]) => tab(nm, t)).join(' · ')}</p>`;
  el.innerHTML = Shell.head('Project controls — status report', `${esc(blankish(V(C.name)) || 'Your project')}${blankish(V(C.gc)) ? ' · ' + esc(blankish(V(C.gc))) : ''} · as of ${new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' })}. The same report for every project type; every figure links to its log.`) +
    Shell.kpis(tiles) +
    card2(Shell.card('Cost & change orders', tbl([8, 9, 10, 11, 12, 13, 14, 15, 16], 'B') + links([['Change Order Log', 'the change-order log'], ['Pay Application', 'the pay application'], ['Draw History', 'draws']]), { cls: 'flush' }),
      Shell.card('RFIs & submittals', tbl([8, 9, 10, 11, 12, 13, 14, 15, 16], 'E') + links([['RFI Log', 'the RFI log'], ['RFI Aging', 'RFI aging'], ['Submittal Log', 'the submittal log']]), { cls: 'flush' })) +
    card2(Shell.card('Earned value & risk', tbl([20, 21, 22, 23, 24, 28, 29, 30, 31, 32, 33], 'B') + (health ? `<p class="ctl-links"><span class="pill ${hcls}">${esc(health)}</span></p>` : '') +
      links([['EVM Dashboard', 'earned value'], ['Risk Register', 'the risk register'], ['Risk Heat Map', 'the heat map']]), { cls: 'flush' }),
      Shell.card('Procurement, insurance & closeout', tbl([20, 21, 22, 23, 24, 25, 26, 30, 31, 32, 33, 34, 35, 36], 'E') +
        links([['Procurement Log', 'procurement'], ['COI Tracker', 'certificates'], ['Punch List', 'the punch list']]), { cls: 'flush' })) +
    Shell.card('The logs', `<div class="rep-list">${NAVG.slice(1).map(([id, label, , list]) => `<a class="rep" href="#g/${id}"><b>${esc(label)}</b><span>${esc(list.join(' · '))}</span></a>`).join('')}</div>`);
};

RENDER.setup = el => {
  const si = SI[SU], k = a => keyOf(`${SU}!${a}`);
  const LISTS = [['E', 'Trades'], ['F', 'Raised by'], ['G', 'Directed to / reviewer'], ['H', 'Punch areas'], ['I', 'Change reasons'], ['J', 'Risk categories'], ['K', 'Cost breakdown lines']];
  const n = { E: 20, F: 10, G: 10, H: 20, I: 10, J: 12, K: 17 };
  const listCard = ([L, title]) => `<div class="ctl-list"><h3>${esc(title)}</h3>${Array.from({ length: n[L] }, (_, i) => controlHTML(KEY(si, 6 + i, colN(L)), { label: `${title} ${i + 1}` })).join('')}</div>`;
  el.innerHTML = Shell.head('Setup & lists', 'The project, entered once: every log, summary and the status report read it. The lists drive the dropdowns and the summaries; rename an entry and every log follows, blank it to drop it.') +
    `<div class="grid g2">` +
    Shell.card('Project', `<div class="sh-form">${fieldHTML(k('C6'), 'Project')}${fieldHTML(k('C7'), 'Location')}${fieldHTML(k('C8'), 'Owner / client')}
      ${fieldHTML(k('C9'), 'General contractor')}${fieldHTML(k('C10'), 'Architect / engineer of record')}${fieldHTML(k('C11'), 'Project manager')}
      ${fieldHTML(k('C12'), 'Original contract value')}${fieldHTML(k('C13'), 'Area for cost per SF')}${fieldHTML(k('C14'), 'Contract start')}${fieldHTML(k('C15'), 'Planned completion')}</div>`) +
    Shell.card('Contract terms', `<div class="sh-form">${fieldHTML(k('C18'), 'RFI response time (days)')}${fieldHTML(k('C19'), 'Submittal review period (days)')}
      ${fieldHTML(k('C20'), 'Retainage')}${fieldHTML(k('C21'), 'COI expiry warning (days)')}</div>
      <p class="note" style="margin:10px 0 0">RFIs are due this many days after they are submitted, submittals after they go in for review; the pay application holds this retainage; certificates within this many days of expiry are flagged.</p>`) +
    `</div>` +
    Shell.card('Lists', `<div class="ctl-lists">${LISTS.map(listCard).join('')}</div>`, { sub: 'Trades: the Trade column of the RFI, submittal, change-order, procurement and punch logs and their summaries. Raised by / Directed to: who asks and who answers, who reviews, who starts a change. Cost breakdown: the lines of the pay application, the bid comparison and earned value.' });
};

let repQuery = '';
RENDER.reports = el => {
  const q = repQuery.trim().toLowerCase();
  const html = GROUPS.map(([g, list]) => {
    const items = list.filter(n => n in SI && (!q || n.toLowerCase().includes(q) || descOf(n).toLowerCase().includes(q)));
    return items.length ? `<div class="rep-group">${esc(g)}</div><div class="rep-list">${items.map(n => `<a class="rep" href="#g/${GROUP_OF[n]}/${esc(slug(n))}"><b>${esc(n)}</b><span>${esc(descOf(n) || ' ')}</span></a>`).join('')}</div>` : '';
  }).join('');
  el.innerHTML = Shell.head('All tabs', `Every tab of the project-controls workbook, laid out as in Excel. Blue cells are entries; formulas are black, or green where they read another tab. Click any cell that is not a formula to change it.`,
    `<input class="sh-search" id="repq" type="search" placeholder="Find a tab" value="${esc(repQuery)}" aria-label="Find a tab">`) + (html || '<p class="sh-empty">No tab matches.</p>');
  const qi = el.querySelector('#repq');
  qi.addEventListener('input', () => { repQuery = qi.value; const p = qi.selectionStart; rerender(); const nn = $('repq'); nn.focus(); nn.setSelectionRange(p, p); });
};
const PAL = ['#2A78D6', '#EB6834', '#1BAF7A', '#EDA100', '#E87BA4', '#008300', '#6250D6', '#E34948'];

/* ------------------------------------------------------------ export and more menus */
const fileBase = () => ((projInfo.name || blankish(V(C.name)) || 'Project').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Project');
function exportItems() {
  return [
    { h: 'Excel' }, { icon: 'xls', label: 'Project controls workbook', sub: `All ${SHEETS.length} tabs with your entries, recalculated in Excel`, action: () => saveWorkbook() },
  ];
}
function moreItems() {
  return [
    { icon: 'undo', label: 'Undo last change', sub: 'Ctrl+Z', action: undo, disabled: !undoStack.length, why: 'Nothing to undo.' },
    { icon: 'upload', label: 'Open an Excel workbook…', sub: 'Read the entries of a saved copy of this workbook', action: () => $('fileIn').click() },
    { icon: 'reset', label: 'Reset every change', sub: 'Every entry back to the blank logs (Ctrl+Z undoes it)', action: () => {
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
  if (!wb.sheets['RFI Log'] || !wb.sheets['Change Order Log'] || !wb.sheets[SU]) { toast('This does not look like the project-controls workbook. Nothing was loaded.', 6000); return; }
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
  loaded = wb;
  recalcAll();
  toast(`Loaded ${wb.name}: ${nn} cell${nn === 1 ? '' : 's'} differ from the blank logs.${had ? ' Changes made here before were replaced by the file\'s values.' : ''}`, 9000);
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
    const out = wb.fromTemplate ? `${(fileBase().replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Project')} - project controls.xlsx` : wb.name.replace(/\.xls[xm]$/i, '') + ' - updated.xlsx';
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
    const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/controls`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    projInfo = d.info || {}; company = d.company || {}; modelURL = d.model_url || ''; kindLabel = d.kind_label || '';
    if (d.state && Array.isArray(d.state.overrides)) {
      applyEntries(d.state.overrides);
      return `Loaded the project controls saved in Bidline${d.state.saved ? ' on ' + d.state.saved : ''}.`;
    }
    applyEntries(d.seed || []);
    return `New project controls for ${projInfo.name || 'this project'}: the project, its ${kindLabel ? kindLabel.toLowerCase() + ' ' : ''}trades and parties, and starter entries are filled in from Bidline. Change anything on Setup & lists or in the logs.`;
  } catch (e) { return 'Bidline did not answer; these logs will not be saved to the project.'; }
}

/* ------------------------------------------------------------ start */
(async () => {
  DESC = CTL_DESC;
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  let msg = null;
  if (PID) msg = await hostStart();
  if (PID && window.BidNames) await BidNames.attach({ E, keyOf, addrOf, FORMULA, model: 'controls', pid: PID, toast, refresh: () => { E.recalc(); refreshHeader(); rerender(); } });   // contractor names (shell/names.js)
  else try {
    const raw = JSON.parse(localStorage.getItem(LS) || 'null');
    if (raw && Array.isArray(raw.edits)) { applyEntries(raw.edits); if (raw.edits.length) msg = `Restored ${raw.edits.length} change${raw.edits.length === 1 ? '' : 's'} from your last visit.`; }
  } catch (e) { /* nothing saved */ }
  buildNav();
  const isNew = PID && msg && /^New project controls/.test(msg);
  E.recalc();
  refreshHeader();
  Shell.start(routeCtl, 'status');
  window.CTLApp = { E, keyOf, SLUGS, SHEETS, V, C, summary, NAVG };   // for the browser tests
  $('loading').remove();
  if (PID && isNew) persist();
  if (msg && !EMBED) toast(msg, 9000);
  else if (msg && isNew) toast(msg, 9000);
})();
}
