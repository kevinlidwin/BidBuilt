{
'use strict';
/* Data center estimator: the 90-tab data center workbook, every formula live (engine.js + model.js compiled from the
   workbook), in a program window: Setup, Dashboard (price, drivers, cost check against published benchmarks), Estimate and
   the project-control screens, every tab as a read-only report, and Export to Excel, PDF, PowerPoint and QuickBooks.
   Inside Bidline it is served at /datacenter/?pid=<project> and the estimate is saved with the project. */
const M = window.DC_MODEL;
const W = window.WBEngine;
const E = W.Engine(M, window.makeDCFX);
const KEY = W.KEY;
window.DCE = Object.freeze({ value: k => E.vals.get(k) });   // read-only view of the calculated values, for the page tests
const SHEETS = M.sheets;
const SI = Object.fromEntries(SHEETS.map((s, i) => [s.name, i]));
const STY = M.styles, FMTS = M.fmts;
const INPUTS = new Set(M.inputs);
const FORMULA = new Set(M.order);          // computed cells: they stay as they are
const EDITABLE = k => !FORMULA.has(k);     // every other cell can be typed over: inputs, labels, figures and blank cells
// The financial-model colour convention, decided from each cell's formula when the workbook was compiled (build_dc_web.py):
// blue = input (typed value), yellow fill = key input, black = calculation on its own tab, green = pulled from another tab or
// a link to one, red = link to another file, purple = live data feed, green / red shading = favourable / unfavourable variance,
// read the way each tab defines it (a cost, bid or date over its budget, estimate or baseline is unfavourable).
const CODING = M.coding || { cross: [], key: [], promoted: [], external: [], feeds: [], variance: [], audit: null };
const XS = new Set(CODING.cross), KEYIN = new Set(CODING.key), EXT = new Set(CODING.external), FEED = new Set(CODING.feeds);
const VARS = new Map(CODING.variance);   // cell -> +1 (a positive figure is favourable) or -1 (a positive figure is unfavourable)
const MODEL_VER = 'dc-1.0';
const LS = 'dce-1.0-edits';
const HOST = (window.DC_HOST && window.DC_HOST.kind) || 'web';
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

/* ------------------------------------------------------------ the cells the overview reads and writes */
const C = {
  total: 'Construction Budget!H842', perMW: 'Construction Budget!H843', perSF: 'Construction Budget!H844', perW: 'Construction Budget!H845',
  mw: 'Construction Budget!C9', gsf: 'Construction Budget!C6', pue: 'Construction Budget!C8',
  name: 'Construction Budget!C3', name2: 'Campus Rollup!B3', loc: 'Construction Budget!C4', loc2: 'Campus Rollup!B4', owner: 'Construction Budget!C5',
  start: 'Construction Budget!F3', finish: 'Construction Budget!F4', ae: 'Construction Budget!F5', cont: 'Construction Budget!F7', esc: 'Construction Budget!H7',
  archetype: 'Scenario & Presets!B5', pricing: 'Scenario & Presets!B15', cooling: 'Scenario & Presets!B16', tier: 'Scenario & Presets!B17',
  red: 'Scenario & Presets!B18', density: 'Scenario & Presets!B19', band: 'Scenario & Presets!B24', bandPos: 'Scenario & Presets!B25',
  tdc: 'Total Development Cost!C35', tdcMW: 'Total Development Cost!C38', land: 'Total Development Cost!C15', gcBase: 'Basis of Estimate!F67',
  csa: 'Campus Rollup!E16', mep: 'Campus Rollup!F16', other: 'Campus Rollup!G16',
  checks: 'Dashboard!B300', usable: 'Power & Space Capacity!B23', binding: 'Power & Space Capacity!B24', adequacy: 'Power & Space Capacity!B25',
  firm: 'Client Proposal!H2', firmSt: 'Client Proposal!H4', firmCity: 'Client Proposal!H6', firmPhone: 'Client Proposal!H8',
  bidContact: 'GC Bid Form!D17', bidAddr: 'GC Bid Form!D18', bidPhone: 'GC Bid Form!D19', bidLic: 'GC Bid Form!D20',
};
const PROGRAM_ROWS = [8, 9, 10, 11, 12, 13, 14];   // Campus Rollup: six buildings and the shared infrastructure (GBA in C, IT MW in D)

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

/* ------------------------------------------------------------ tabs, grouped */
const GROUPS = [
  ['Start', ['Index & Read Me', 'Dashboard', 'Scenario & Presets', 'Scenario Comparison']],
  ['Estimate', ['Construction Budget', 'Campus Rollup', 'CSA Summary', 'Elemental Summary (Uniformat)', 'Unit Cost Database', 'Location Factors',
    'Allowances & Alternates', 'Value Engineering', 'Basis of Estimate', 'Benchmark Library', 'Power & Space Capacity', 'Power Chain & Switchgear',
    'High-Density AI Scenario', 'Cost Bridge', 'Estimate Reconciliation', 'Services Cost Estimate (IGCE)']],
  ['Bid & proposal', ['Bid Cover Sheet', 'GC Bid Form', 'Bid Leveling', 'Bid Evaluation', 'Client Proposal', 'Client Brief & Term Sheet', 'Basis of Preparation',
    'Contract & Risk Transfer']],
  ['Procurement & schedule', ['Procurement & Long-Lead', 'Manufacturing, FAT & Logistics', 'Construction Schedule', 'Schedule Acceleration', 'Schedule Update Review',
    'Milestone Tracker', 'Commissioning & Turnover', 'Power Delivery & Delay']],
  ['Cost control & billing', ['Variance Tracker', 'Risk & Contingency', 'Change Order Log', 'Trend & PCO Register', 'Draw Schedule', 'Cash Flow & EVM', 'Cost Report',
    'Pay App Review', 'Forecast & Trend Analysis', 'Exception Screens', 'Project Close-out']],
  ['Owner & finance', ['Total Development Cost', 'Sources & Uses', 'Capital Stack & Returns', 'Investment Pro Forma', 'Variance-to-Return', 'IC Summary', 'TCO 8-Year',
    'Lifecycle & Capital Reserve', 'Phased Capital Plan', 'Capital Budget & Funding', 'Cost-Benefit & ROI', 'Tax & Incentives', 'PE Underwriting', 'PE Cash Flow (Monthly)',
    'Returns Tornado', 'Exit Cap Evidence', 'Lender Package', 'Investor Package', 'Developer Package', 'Deal Deck Builder']],
  ['Portfolio & governance', ['Regional Portfolio', 'Capacity Demand & Pipeline', 'Portfolio & Resource Plan', 'Site Strategy & Market', 'PPBE & Budget Justification',
    'Lean Portfolio (SAFe)', 'OKR & KPI Scorecard', 'Monthly Business Review', 'Stakeholder & Comms Plan', 'Performance Analytics', 'Capability Map',
    'Carbon & Sustainability', 'Reference Models', 'Glossary & Acronyms']],
  ['Data & assurance', ['Model Integrity', 'Link & Recalc Audit', 'Data Quality & Governance', 'Reference Data & DQ Trend', 'Data Extract (Power BI)',
    'BI Model & Automation', 'SQL & Python Results', '_ChartData']],
];
const QUICK = ['Dashboard', 'Scenario & Presets', 'Construction Budget', 'Campus Rollup', 'Allowances & Alternates', 'Basis of Estimate', 'Client Proposal',
  'GC Bid Form', 'Change Order Log', 'Draw Schedule', 'Pay App Review', 'Total Development Cost'];

/* ------------------------------------------------------------ budget sections (soft costs, general conditions, commissioning, CSI divisions) */
const ACRO = new Set(['HVAC', 'IT', 'MEP', 'GC', 'CSA', 'BMS', 'DCIM', 'EPMS', 'UPS', 'MV', 'LV', 'CX']);
const titleCase = s => s.toLowerCase().replace(/\b([a-z])([a-z]*)/g, (m, a, b) => (ACRO.has((a + b).toUpperCase()) ? (a + b).toUpperCase() : a.toUpperCase() + b));
const SECTIONS = (() => {
  const si = SI['Construction Budget'], out = [];
  let head = null;
  for (let r = 15; r <= 838; r++) {
    const a = E.base.get(KEY(si, r, 1)), b = E.base.get(KEY(si, r, 2)), c = E.base.get(KEY(si, r, 3)), d = E.base.get(KEY(si, r, 4));
    if (typeof a === 'string' && a === a.toUpperCase() && /[A-Z]{3}/.test(a) && b === undefined && d === undefined) head = { row: r, text: a, cat: str(E.base.get(KEY(si, r, 10))) };
    if (typeof c === 'string' && /^Subtotal/.test(c) && head) {
      const m = /DIVISION\s+(\d+)\s*[—-]\s*(.*)$/.exec(head.text);
      const code = m ? m[1] : head.cat === 'Soft' ? 'SC' : head.cat === 'GC' ? '01' : head.cat === 'Cx' ? 'CX' : '';
      const name = titleCase(m ? m[2] : head.text);
      out.push({ key: KEY(si, r, 8), code, name, cat: head.cat || (m ? '' : 'Other'), r0: head.row, r1: r });
      head = null;
    }
  }
  return out;
})();
const sectionVals = () => SECTIONS.map(s => ({ code: s.code, name: s.name, cat: s.cat, amount: num(E.vals.get(s.key)) }));

/* ------------------------------------------------------------ published benchmarks (checked December 2026) */
const BENCH_SRC = {
  tt: ['Turner & Townsend, Data center construction cost index 2026-27 (North American markets)', 'https://www.turnerandtownsend.com/en-us/news/surging-demand-for-ai-drives-delivery-of-data-center-mega-projects/'],
  ttus: ['Turner & Townsend, US data center construction trends from the 2026-27 index (23 Nov 2026)', 'https://www.turnerandtownsend.com/en-us/insights/us-data-center-construction-trends-from-our-2026-27-index/'],
  tt25: ['Turner & Townsend, Data centre construction cost index 2025-2026: cost trends (indicative US allocation)', 'https://reports.turnerandtownsend.com/data-centre-construction-cost-index-2025/data-centre-cost-trends'],
  cw: ["Cushman & Wakefield, 2026 Data Center Development Cost Guide (3 Sep 2026)", 'https://www.cushmanwakefield.com/en/united-states/insights/data-center-development-cost-guide'],
};
// US$ per watt of construction, typical 60 MW design
const TT_MARKETS = [['North Virginia', 11.80], ['Silicon Valley', 15.01], ['New Jersey', 14.22], ['Chicago', 13.28], ['Portland', 13.22], ['Toronto', 11.76],
  ['Columbus', 11.71], ['Indianapolis', 11.65], ['Phoenix', 11.05], ['Charlotte', 11.05], ['Atlanta', 10.91], ['Tulsa', 10.57], ['Dallas', 10.51], ['US average', 12.08]];
const TT_AI = [14.0, 16.0], TT_NA_YOY = 0.13, CW_ALLIN_MW = 17.6e6, CW_POWER_SHARE = 0.21, CW_LAND_MW = 584000;
const TT_SPLIT = { air: { elec: 0.54, mech: 0.22, shell: 0.14 }, liquid: { elec: 0.48, mech: 0.33, shell: 0.09 } };
const MARKET_HINTS = [[/\b(VA|Virginia|Loudoun|Ashburn|Manassas|Leesburg|Sterling)\b/i, 'North Virginia'], [/\b(NJ|New Jersey|Secaucus|Piscataway|Newark)\b/i, 'New Jersey'],
  [/\b(Santa Clara|San Jose|Silicon Valley|Sunnyvale|Milpitas)\b/i, 'Silicon Valley'], [/\b(Chicago|Elk Grove|IL|Illinois)\b/i, 'Chicago'],
  [/\b(Portland|Hillsboro|OR|Oregon)\b/i, 'Portland'], [/\b(Toronto|Ontario)\b/i, 'Toronto'], [/\b(Columbus|New Albany|OH|Ohio)\b/i, 'Columbus'],
  [/\b(Indianapolis|IN|Indiana)\b/i, 'Indianapolis'], [/\b(Phoenix|Mesa|Goodyear|AZ|Arizona)\b/i, 'Phoenix'], [/\b(Charlotte|NC|North Carolina)\b/i, 'Charlotte'],
  [/\b(Atlanta|GA|Georgia)\b/i, 'Atlanta'], [/\b(Tulsa|OK|Oklahoma)\b/i, 'Tulsa'], [/\b(Dallas|Fort Worth|Plano|TX|Texas)\b/i, 'Dallas']];
let market = null;     // the T&T market the estimate is compared with
const guessMarket = () => { const t = str(V(C.loc)); for (const [re, m] of MARKET_HINTS) if (re.test(t)) return m; return 'US average'; };
const marketRate = m => (TT_MARKETS.find(x => x[0] === m) || TT_MARKETS[TT_MARKETS.length - 1])[1];
const sharePct = v => (v * 100).toFixed(1) + '%';
const dPct = (a, b) => (b ? ((a / b - 1) * 100) : 0);
const sgn = d => (d >= 0 ? '+' : '−') + Math.abs(d).toFixed(1) + '%';
function benchmarks() {
  const S = sectionVals(), byCode = c => S.filter(s => s.code === c).reduce((a, s) => a + s.amount, 0);
  const mw = num(V(C.mw)), total = num(V(C.total)), soft = byCode('SC'), base = total - soft;
  const m = market || guessMarket(), rate = marketRate(m), us = marketRate('US average');
  const w = mw ? total / (mw * 1e6) : 0, wBase = mw ? base / (mw * 1e6) : 0;
  const cool = str(V(C.cooling)), liquid = /liquid|immersion|dlc/i.test(cool), ai = /AI|HPC/.test(str(V(C.archetype))) || /Ultra/.test(str(V(C.density)));
  const split = liquid ? TT_SPLIT.liquid : TT_SPLIT.air;
  const elec = byCode('26'), mech = byCode('21') + byCode('22') + byCode('23'), shell = ['03', '04', '05', '06', '07', '08', '09', '10', '11', '12', '14'].reduce((a, c) => a + byCode(c), 0);
  const tdc = num(V(C.tdc)), tdcMW = num(V(C.tdcMW)), land = num(V(C.land)), util = byCode('33');
  const escal = num(V(C.esc));
  const rows = [];
  const read = (d, tol) => (Math.abs(d) <= tol ? 'In line' : d > 0 ? 'Above' : 'Below');
  rows.push({ label: `Construction $/W vs ${m} (T&T)`, ours: `$${w.toFixed(2)}/W`, theirs: `$${rate.toFixed(2)}/W`, delta: sgn(dPct(w, rate)), d: dPct(w, rate),
    note: `${read(dPct(w, rate), 7.5)}. T&T prices a typical 60 MW design; the template's total includes ${mmoney(soft)} of soft and pre-construction cost.`, source: BENCH_SRC.tt[0], url: BENCH_SRC.tt[1] });
  rows.push({ label: 'Construction $/W excluding the soft-cost section', ours: `$${wBase.toFixed(2)}/W`, theirs: `$${rate.toFixed(2)}/W`, delta: sgn(dPct(wBase, rate)), d: dPct(wBase, rate),
    note: `${read(dPct(wBase, rate), 7.5)}. The closer like-for-like figure: GC base scope (Div 01–33 with commissioning).`, source: BENCH_SRC.tt[0], url: BENCH_SRC.tt[1] });
  rows.push({ label: 'Construction $/W vs US average', ours: `$${w.toFixed(2)}/W`, theirs: `$${us.toFixed(2)}/W`, delta: sgn(dPct(w, us)), d: dPct(w, us),
    note: ai ? `This configuration is AI-oriented: T&T puts the most advanced AI facilities at $${TT_AI[0].toFixed(2)}–$${TT_AI[1].toFixed(2)}/W, about a 10% premium.` : 'T&T’s US country average; the most advanced AI-specific facilities run $14.00–$16.00/W.', source: BENCH_SRC.ttus[0], url: BENCH_SRC.ttus[1] });
  rows.push({ label: 'All-in development cost per MW (C&W)', ours: mmoney(tdcMW) + '/MW', theirs: mmoney(CW_ALLIN_MW) + '/MW', delta: sgn(dPct(tdcMW, CW_ALLIN_MW)), d: dPct(tdcMW, CW_ALLIN_MW),
    note: `${read(dPct(tdcMW, CW_ALLIN_MW), 10)}. C&W's average for modern greenfield facilities excludes chips and GPUs; the template's TDC adds land, interconnection, owner costs, financing and owner contingency.`, source: BENCH_SRC.cw[0], url: BENCH_SRC.cw[1] });
  if (tdc) rows.push({ label: 'Power infrastructure share of all-in cost', ours: sharePct((elec + util) / tdc), theirs: sharePct(CW_POWER_SHARE), delta: sgn(((elec + util) / tdc - CW_POWER_SHARE) * 100).replace('%', ' pts'), d: ((elec + util) / tdc - CW_POWER_SHARE) * 100,
    note: 'Template: Div 26 electrical plus Div 33 utilities over total development cost. C&W: power infrastructure is the largest category at 21% on average.', source: BENCH_SRC.cw[0], url: BENCH_SRC.cw[1] });
  if (mw && land) rows.push({ label: 'Land per MW', ours: money(land / mw), theirs: money(CW_LAND_MW), delta: sgn(dPct(land / mw, CW_LAND_MW)), d: dPct(land / mw, CW_LAND_MW),
    note: 'C&W: powered land in primary US markets averaged $584K/MW in 2026 to date (35% above its five-year average).', source: BENCH_SRC.cw[0], url: BENCH_SRC.cw[1] });
  if (base) for (const [k, lab, ours] of [['elec', 'Electrical (Div 26)', elec], ['mech', 'Mechanical (Div 21–23)', mech], ['shell', 'Building shell (Div 03–14)', shell]]) {
    const o = ours / base, t = split[k];
    rows.push({ label: `${lab} share of construction`, ours: sharePct(o), theirs: sharePct(t) + (liquid ? ' (liquid-cooled)' : ' (air-cooled)'), delta: sgn((o - t) * 100).replace('%', ' pts'), d: (o - t) * 100,
      note: (Math.abs(o - t) <= 0.08 ? 'In line' : o > t ? 'Heavier than T&T’s allocation' : 'Lighter than T&T’s allocation') + '. Category boundaries differ between estimates; a gap of more than 8–10 points is worth a look.', source: BENCH_SRC.tt25[0], url: BENCH_SRC.tt25[1] });
  }
  rows.push({ label: 'Escalation carried', ours: sharePct(escal), theirs: sharePct(TT_NA_YOY) + ' (NA cost/W, past year)', delta: sgn((escal - TT_NA_YOY) * 100).replace('%', ' pts'), d: (escal - TT_NA_YOY) * 100,
    note: escal < 0.06 ? 'Below what the market has done recently: T&T reports North American cost per watt up 13% year on year (6% globally); C&W reports +21% per MW since Q4 2024.' : 'Consistent with recent North American inflation.', source: BENCH_SRC.ttus[0], url: BENCH_SRC.ttus[1] });
  return { market: m, rows };
}

/* ------------------------------------------------------------ what Bidline keeps with the project */
const BOE = SI['Basis of Estimate'], AA = SI['Allowances & Alternates'];
function boeList(re) {
  const out = []; let on = false;
  for (let r = 14; r <= SHEETS[BOE].maxR; r++) {
    const a = str(E.g(BOE, r, 1)), b = E.g(BOE, r, 2);
    if (/^\d+\.\s/.test(a)) { if (on) break; on = re.test(a); continue; }
    if (on && /^[A-Z]{1,2}\.\d+/.test(a) && !isBlank(b)) out.push(str(b));
  }
  return out;
}
const isoOf = v => (typeof v === 'number' ? W.toDate(v).toISOString().slice(0, 10) : str(v));
function summary() {
  const b = benchmarks();
  return {
    project: str(V(C.name)), location: str(V(C.loc)), owner: str(V(C.owner)), total: num(V(C.total)), per_mw: num(V(C.perMW)), per_w: num(V(C.perW)),
    per_sf: num(V(C.perSF)), mw: num(V(C.mw)), gsf: num(V(C.gsf)), tdc: num(V(C.tdc)), tdc_per_mw: num(V(C.tdcMW)), gc_base: num(V(C.gcBase)),
    archetype: str(V(C.archetype)), pricing_tier: str(V(C.pricing)), cooling: str(V(C.cooling)), tier: str(V(C.tier)), redundancy: str(V(C.red)),
    density: str(V(C.density)), contingency: num(V(C.cont)), escalation: num(V(C.esc)), start: isoOf(V(C.start)), finish: str(V(C.finish)),
    sections: sectionVals(), split: { csa: num(V(C.csa)), mep: num(V(C.mep)), other: num(V(C.other)) }, checks: str(V(C.checks)),
    allowances: [...Array(18).keys()].map(i => 5 + i).map(r => ({ no: str(E.g(AA, r, 1)), desc: str(E.g(AA, r, 2)), div: str(E.g(AA, r, 3)), amount: num(E.g(AA, r, 4)) })).filter(a => a.desc && a.amount),
    alternates: [...Array(12).keys()].map(i => 27 + i).map(r => ({ no: str(E.g(AA, r, 1)), desc: str(E.g(AA, r, 2)), div: str(E.g(AA, r, 3)), net: num(E.g(AA, r, 6)), accepted: str(E.g(AA, r, 7)) })).filter(a => a.desc),
    assumptions: boeList(/KEY ASSUMPTIONS/i), inclusions: boeList(/INCLUSIONS/i), exclusions: boeList(/EXCLUSIONS/i),
    market: b.market, bench: b.rows.map(({ d, ...x }) => x),
  };
}
let saveT = null, saving = null;
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  const body = { model: MODEL_VER, overrides: savedEntries(), total: num(V(C.total)), summary: summary(), site };
  saving = fetch(`/api/projects/${encodeURIComponent(PID)}/datacenter/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(r => { if (!r.ok) throw new Error(r.status); }).catch(() => toast('Could not save to Bidline. Is it still running?'))
    .finally(() => { saving = null; if (!saveT) Shell.saving(false); });
  return saving;
}
// before a project page (billing, documents) opens: the estimate it reads must be saved
const flushPersist = () => (PID && saveT ? saveNow() : saving || Promise.resolve());
// the window closing or the page changing within the save delay: send what is waiting, with keepalive so it arrives
addEventListener('pagehide', () => { if (PID && saveT) saveNow(true); });
function persist() {
  if (PID) {
    Shell.saving(true);
    clearTimeout(saveT);
    saveT = setTimeout(saveNow, 700);
    return;
  }
  try { localStorage.setItem(LS, JSON.stringify({ edits: savedEntries(), market, site })); } catch (e) { /* storage unavailable */ }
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
  const tot = num(V(C.total));
  if (baseline === null) baseline = tot;
  $('bidtag').textContent = money(tot);
  const d = tot - baseline;
  $('bidsub').textContent = `${mmoney(num(V(C.perMW)))}/MW · $${num(V(C.perW)).toFixed(2)}/W · ${fmt(num(V(C.mw)), '#,##0.0')} MW` +
    (Math.abs(d) >= 0.5 ? ` · ${d > 0 ? '+' : '−'}${mmoney(Math.abs(d))} vs start` : '');
  $('projname').textContent = str(V(C.name)) || 'Data center estimate';
  $('projsub').textContent = ['Data center', str(V(C.loc))].filter(Boolean).join(' · ');
  $('projline').textContent = [str(V(C.name)), str(V(C.loc)), str(V(C.owner))].filter(Boolean).join(' · ');
}

/* ------------------------------------------------------------ screens and navigation */
const SLUGS = Object.fromEntries(SHEETS.map((s, i) => [slug(s.name), i]));
const SCREENS = {
  setup: { title: 'Setup', icon: 'setup', sub: 'Project, campus program, configuration and your firm' },
  dashboard: { title: 'Dashboard', icon: 'dashboard', sub: 'The estimate at a glance' },
  estimate: { title: 'Estimate', icon: 'estimate', sub: 'Construction budget by section and line item' },
  allowances: { title: 'Allowances & alternates', icon: 'allow' },
  bids: { title: 'Bid leveling', icon: 'bids' },
  cos: { title: 'Change orders', icon: 'cos' },
  schedule: { title: 'Schedule', icon: 'schedule' },
  cost: { title: 'Cost report', icon: 'cost' },
  evm: { title: 'Cash flow & earned value', icon: 'cash' },
  risk: { title: 'Risk & contingency', icon: 'risk' },
  ops: { title: 'Energy & operations', icon: 'check' }, site: { title: 'Site selection', icon: 'geo' },
  reports: { title: 'Reports', icon: 'reports' },
};
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['structural', 'Structural quantities', 'walls'], ['tradebid', 'Trade windows', 'bids'], ['level', 'Trade bid leveling', 'bids'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['client', 'Client package', 'bill'], ['bill', 'Proposals & billing', 'bill']];
// workbook tabs the sidebar lists beside the screens (the rest are under Reports); Shell.setNav arranges everything by the
// standard modules (A to H), the same in every model's window
const NAV_TABS = [['Power & Space Capacity', 'Power & space capacity', 'dc'], ['Benchmark Library', 'Benchmark library', 'cost'],
  ['Elemental Summary (Uniformat)', 'Elemental summary (Uniformat)', 'estimate'], ['Basis of Estimate', 'Basis of estimate', 'docs'],
  ['Estimate Reconciliation', 'Estimate reconciliation', 'check'], ['Value Engineering', 'Value engineering', 'profit'], ['GC Bid Form', 'GC bid form', 'bids'],
  ['Bid Evaluation', 'Bid evaluation', 'bids'], ['Procurement & Long-Lead', 'Procurement & long-lead', 'procure'], ['Location Factors', 'Location factors', 'geo'],
  ['Commissioning & Turnover', 'Commissioning & turnover', 'check'], ['Forecast & Trend Analysis', 'Forecast & trend analysis', 'forecast'],
  ['Client Proposal', 'Client proposal', 'docs'], ['Pay App Review', 'Pay app review', 'bill'], ['Project Close-out', 'Project close-out', 'check'],
  ['Investment Pro Forma', 'Investment pro forma', 'profit'], ['Total Development Cost', 'Total development cost', 'money'],
  ['Capital Stack & Returns', 'Capital stack & returns', 'money'], ['Draw Schedule', 'Draw schedule', 'cash'], ['TCO 8-Year', 'TCO 8-year', 'cost'],
  ['Unit Cost Database', 'Unit cost database', 'estimate']];
function buildNav() {
  const it = id => ({ id, label: SCREENS[id].title, icon: SCREENS[id].icon });
  const tab = ([name, label, icon]) => ({ id: 'report/' + slug(name), label, icon });
  Shell.setNav([
    { title: 'Model', items: ['setup', 'dashboard', 'estimate', 'allowances', 'bids', 'cos', 'schedule', 'cost', 'evm', 'risk', 'ops', 'site'].map(it)
      .concat(NAV_TABS.filter(t => t[0] in SI).map(tab)) },
    { title: 'Detail', items: [{ id: 'reports', label: `Reports (all ${SHEETS.length} tabs)`, icon: 'reports' }] },
    Shell.controlsNav(PID),
    PID ? { title: 'Project', items: PAGES.map(([t, l, i]) => ({ id: 'page/' + t, label: l, icon: i })) } : null,
  ], 'datacenter');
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
function commitCell(k, raw, kind) {
  if (!EDITABLE(k)) return;
  const v = parseFor(k, raw, kind);
  if (v === undefined) { toast('That entry is not a number. Nothing changed.'); rerender(); return; }
  const prev = E.vals.get(k) ?? null;
  if (v === prev || (typeof v === 'number' && typeof prev === 'number' && Math.abs(v - prev) < 1e-12)) { rerender(); return; }
  editGroup++;
  setCell(k, v);
  if (k === keyOf(C.name)) setCell(keyOf(C.name2), v);
  if (k === keyOf(C.loc)) { setCell(keyOf(C.loc2), v); market = null; }
  if (PID && (k === keyOf(C.name) || k === keyOf(C.loc))) syncInfo();
  recalcAll();
}
let infoT = null;
function syncInfo() {   // the project list shows the estimate's name and location
  clearTimeout(infoT);
  infoT = setTimeout(() => fetch(`/api/projects/${encodeURIComponent(PID)}/info`, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name: str(V(C.name)) || undefined, location: str(V(C.loc)) || undefined }) }).catch(() => {}), 600);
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
const sec = s => (s.code && /^\d/.test(s.code) ? 'Div ' + s.code + ' · ' : s.code ? s.code + ' · ' : '') + s.name;

RENDER.setup = el => {
  const si = SI['Campus Rollup'];
  const prog = Shell.table([{ label: 'Building' }, { label: 'Gross area (SF)', cls: 'n' }, { label: 'IT load (MW)', cls: 'n' }],
    PROGRAM_ROWS.map(r => { const a = cellOut(KEY(si, r, 3)), b = cellOut(KEY(si, r, 4)); return { cells: [esc(str(E.g(si, r, 2))), a[0], b[0]], tdcls: ['lbl', a[1], b[1]] }; }));
  el.innerHTML = Shell.head('Setup', 'Fill these in first. Every screen and every report recalculates as you type; blue fields are inputs, yellow ones are the key drivers.') +
    `<div class="grid g2">` +
    Shell.card('Project', `<div class="sh-form">${fieldHTML(C.name, 'Project name', { wide: true })}${fieldHTML(C.loc, 'Location')}${fieldHTML(C.owner, 'Owner / client')}
      ${fieldHTML(C.start, 'Estimate / start date')}${fieldHTML(C.finish, 'Target completion')}${fieldHTML(C.ae, 'Architect / engineer')}</div>`) +
    Shell.card('Configuration', `<div class="sh-form">${fieldHTML(C.archetype, 'Archetype')}${fieldHTML(C.pricing, 'Pricing tier')}${fieldHTML(C.cooling, 'Cooling technology')}
      ${fieldHTML(C.tier, 'Resiliency tier')}${fieldHTML(C.red, 'Redundancy')}${fieldHTML(C.density, 'Rack density')}
      ${fieldHTML(C.cont, 'Contingency in line items')}${fieldHTML(C.esc, 'Escalation per year')}</div>
      <p class="note" style="margin:12px 0 0">${esc(str(V(C.band)))} · ${esc(str(V(C.bandPos)))}</p>`) +
    `</div><div class="grid g2" style="margin-top:16px">` +
    Shell.card('Campus program', prog + `<p class="note" style="margin:10px 0 0">Total ${esc(fmt(num(V(C.gsf)), '#,##0'))} SF and ${esc(fmt(num(V(C.mw)), '#,##0.0'))} MW of IT load. Usable IT ${esc(fmt(num(V(C.usable)), '#,##0.0'))} MW · binding: ${esc(str(V(C.binding)))}.</p>`, { sub: 'Six buildings and the shared infrastructure; the estimate scales from these.' }) +
    Shell.card('Your firm on the proposal and bid', `<div class="sh-form">${fieldHTML(C.firm, 'Firm name', { wide: true })}${fieldHTML(C.firmSt, 'Street address')}${fieldHTML(C.firmCity, 'City, state ZIP')}
      ${fieldHTML(C.firmPhone, 'Phone')}${fieldHTML(C.bidContact, 'Bid contact')}${fieldHTML(C.bidLic, 'License number')}</div>`,
      { sub: PID ? 'Blank fields are filled from your Bidline company profile.' : '' }) +
    `</div>` +
    Shell.card('More inputs', `<p style="margin:0">Every other input is on its report in <a href="#reports">Reports</a>: unit prices (Unit Cost Database), location factors, bidder prices, monthly actuals and the rest. Blue figures there are inputs too; turn on <b>Edit inputs on this page</b> to change them.</p>`);
};

RENDER.dashboard = el => {
  const tot = num(V(C.total)), mw = num(V(C.mw)), S = sectionVals().filter(s => s.amount);
  const top = S.slice().sort((a, b) => b.amount - a.amount), shown = top.slice(0, 12), rest = top.slice(12).reduce((a, s) => a + s.amount, 0);
  const split = [['CSA: civil, structural, architectural', num(V(C.csa)), '#2563EB'], ['MEP and critical systems', num(V(C.mep)), '#EB6834'], ['Commissioning, GC and soft costs', num(V(C.other)), '#94A3B8']];
  const st = split.reduce((a, s) => a + s[1], 0) || 1;
  const chk = str(V(C.checks)), ok = /^●|All \d+ cross-tab/.test(chk);
  const B = benchmarks();
  el.innerHTML = Shell.head(str(V(C.name)) || 'Data center estimate', esc([str(V(C.archetype)), str(V(C.tier)), str(V(C.red)) && str(V(C.red)) + ' redundancy', str(V(C.cooling))].filter(Boolean).join(' · '))) +
    Shell.kpis([{ label: 'Construction estimate', value: mmoney(tot), sub: money(tot), title: str(V(C.bandPos)), cls: 'hero' }, { label: 'Cost per MW', value: mmoney(num(V(C.perMW))) },
      { label: 'Cost per watt', value: '$' + num(V(C.perW)).toFixed(2) }, { label: 'Cost per SF', value: money(num(V(C.perSF))) }, { label: 'IT load', value: fmt(mw, '#,##0.0') + ' MW', sub: fmt(num(V(C.gsf)), '#,##0') + ' SF' },
      { label: 'All-in development cost', value: mmoney(num(V(C.tdc))), sub: mmoney(num(V(C.tdcMW))) + ' per MW' }]) +
    `<div class="grid g-7-5" style="margin-top:16px">` +
    Shell.card('Cost by section', Shell.bars(shown.map(s => ({ label: sec(s), value: s.amount })).concat(rest ? [{ label: `All other sections (${top.length - 12})`, value: rest, color: '#94A3B8' }] : [])),
      { actions: '<a class="sh-btn sm" href="#estimate">Open the estimate</a>' }) +
    `<div>` + Shell.card('Mix', `<div style="display:flex;height:14px;border-radius:999px;overflow:hidden;background:var(--tint2)">${split.map(s => `<span style="width:${(s[1] / st * 100).toFixed(2)}%;background:${s[2]}" title="${esc(s[0])}: ${esc(money(s[1]))}"></span>`).join('')}</div>
        <div class="bars" style="margin-top:12px">${split.map(s => `<div class="bar"><span class="lb"><i style="display:inline-block;width:10px;height:10px;border-radius:3px;background:${s[2]};margin-right:8px"></i>${esc(s[0])}</span><span></span><span class="v">${esc(sharePct(s[1] / st))}</span></div>`).join('')}</div>`) +
      Shell.card('Checks', `<p style="margin:0 0 8px"><span class="pill ${ok ? 'good' : 'warn'}">${esc(chk || 'Model checks')}</span></p>
        <p class="note" style="margin:0">Power and space: usable IT ${esc(fmt(num(V(C.usable)), '#,##0.0'))} MW, binding constraint ${esc(str(V(C.binding)))}. ${esc(str(V(C.adequacy)))}</p>`) +
    `</div></div>` +
    Shell.card('Cost check against published benchmarks', Shell.table([{ label: 'Measure' }, { label: 'This estimate', cls: 'n' }, { label: 'Published', cls: 'n' }, { label: 'Difference', cls: 'n' }, { label: 'Reading' }],
      B.rows.map(r => ({ cells: [esc(r.label), esc(r.ours), esc(r.theirs), `<span class="pill">${esc(r.delta)}</span>`, `${esc(r.note)}<div class="note"><a href="${esc(r.url)}" target="_blank" rel="noopener">${esc(r.source)}</a></div>`], tdcls: ['lbl', 'n', 'n', 'n', 'wrap'] }))),
      { sub: 'Market averages with their own scope definitions: a sense check, not a price. Current in December 2026.',
        actions: `<label class="sh-field" style="flex-direction:row;align-items:center;gap:8px"><span>Compare with</span><select id="mkt" style="min-height:34px">${TT_MARKETS.map(([n]) => `<option${n === B.market ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select></label>` }) +
    codingCard();
  el.querySelector('#mkt').addEventListener('change', e => { market = e.target.value; rerender(); persist(); });
};

// the project's documents for each CSI division (specification sections and drawings), linked from the Estimate's sections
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
let estQuery = '';
const openSecs = new Set();
RENDER.estimate = el => {
  const si = SI['Construction Budget'], tot = num(V(C.total)), q = estQuery.trim().toLowerCase();
  const rows = [];
  for (const s of SECTIONS) {
    const amt = num(E.vals.get(s.key));
    const items = [];
    for (let r = s.r0 + 1; r < s.r1; r++) { const d = E.vals.get(KEY(si, r, 3)); if (!isBlank(d) && typeof E.vals.get(KEY(si, r, 8)) === 'number') items.push(r); }
    const hit = q ? items.filter(r => `${str(E.vals.get(KEY(si, r, 2)))} ${str(E.vals.get(KEY(si, r, 3)))}`.toLowerCase().includes(q)) : items;
    if (q && !hit.length && !sec(s).toLowerCase().includes(q)) continue;
    const open = !!q || openSecs.has(s.key);
    rows.push({ cls: 'grp click' + (open ? ' open' : ''), attrs: `data-sec="${s.key}" tabindex="0" role="button" aria-expanded="${open}"`, cells: [`<span class="chev">▸</span> ${esc(s.code || '')}`, esc(s.name) + ` <span class="muted">(${items.length})</span>` + docsLink(s.code), '', '', '', '', esc(money(amt)), esc(sharePct(tot ? amt / tot : 0))], tdcls: ['', '', '', '', '', '', 'n', 'n'] });
    if (open) for (const r of (q ? hit : items)) {
      const o = ['B', 'C', 'D', 'E', 'F', 'G', 'H'].map(L => cellOut(KEY(si, r, colN(L))));
      const ext = num(E.vals.get(KEY(si, r, 8)));
      rows.push({ cls: 'sub', cells: o.map(x => x[0]).concat([esc(sharePct(tot ? ext / tot : 0))]), tdcls: o.map(x => x[1]).concat(['n']) });
    }
  }
  rows.push({ cls: 'tot', cells: ['', 'Total construction estimate', '', '', '', '', esc(money(tot)), '100.0%'], tdcls: ['', '', '', '', '', '', 'n', 'n'] });
  loadDocDivs();
  el.innerHTML = Shell.head('Estimate', `${SECTIONS.length} sections from the Construction Budget. Open a section to change its line items: quantities and unit costs in blue, and any code, description or figure that is not a formula.`,
    `<div style="display:flex;gap:8px;flex-wrap:wrap"><input class="sh-search" id="estq" type="search" placeholder="Find a line item or CSI code" value="${esc(estQuery)}" aria-label="Find a line item">
     <button class="sh-btn" type="button" id="estAll">${openSecs.size ? 'Close all' : 'Open all'}</button></div>`) +
    `<div class="card flush">${Shell.table([{ label: 'CSI code' }, { label: 'Description' }, { label: 'Qty', cls: 'n' }, { label: 'Unit' }, { label: 'Unit cost', cls: 'n' }, { label: 'Contingency', cls: 'n' }, { label: 'Extended cost', cls: 'n' }, { label: 'Share', cls: 'n' }], rows, { maxh: 'calc(100vh - 230px)' })}</div>
    <p class="note">Every line carries its contingency (Construction Budget column G). Building and scope assignments, and the rest of the columns, are on the <a href="#report/construction-budget">Construction Budget report</a>.</p>`;
  const toggle = tr => { const k = +tr.dataset.sec; if (openSecs.has(k)) openSecs.delete(k); else openSecs.add(k); rerender(); };
  el.querySelectorAll('tr[data-sec]').forEach(tr => { tr.addEventListener('click', e => { if (!e.target.closest('input,select,textarea,a')) toggle(tr); }); tr.addEventListener('keydown', e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(tr); } }); });
  const qi = el.querySelector('#estq');
  qi.addEventListener('input', () => { estQuery = qi.value; const p = qi.selectionStart; rerender(); const n = $('estq'); n.focus(); n.setSelectionRange(p, p); });
  el.querySelector('#estAll').addEventListener('click', () => { if (openSecs.size) openSecs.clear(); else SECTIONS.forEach(s => openSecs.add(s.key)); rerender(); });
};

RENDER.allowances = el => {
  const T = 'Allowances & Alternates', cols = ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'];
  const al = rowsWith(T, 5, 23, 'B'), alt = rowsWith(T, 27, 39, 'B');
  el.innerHTML = Shell.head('Allowances & alternates', 'Allowances carried in the estimate, and the alternates the owner can accept. Change amounts, actuals and statuses in the blue fields.') +
    Shell.kpis([{ label: 'Total allowances', value: money(num(E.g(SI[T], 23, 4))) }, { label: 'Allowances carried in the estimate', value: money(num(E.g(SI[T], 24, 4))) },
      { label: 'Accepted alternates (net)', value: money(num(E.g(SI[T], 39, 6))) }]) +
    Shell.card('Allowances', sheetTable(T, al, cols, { head: 4, num: ['D', 'E', 'F'], tot: [23] }), { cls: 'flush' }) +
    Shell.card('Alternates', sheetTable(T, alt, cols, { head: 26, num: ['D', 'E', 'F'], tot: [39] }), { cls: 'flush' });
};

RENDER.bids = el => {
  const T = 'Bid Leveling', si = SI[T];
  const trades = rowsWith(T, 13, 37, 'B'), names = ['D', 'E', 'F', 'G'].map(L => headText(si, 12, colN(L)));
  el.innerHTML = Shell.head('Bid leveling', 'General contractor bids by trade against the engineer\'s estimate. Bidder prices in blue are inputs; the low bid and its saving update as you type.') +
    Shell.kpis([{ label: 'Low bidder (price only)', value: tx(KEY(si, 7, 1)) || '—' }, { label: 'Low GMP', value: mmoney(num(E.g(si, 7, 3))) }, { label: 'Saving vs engineer\'s estimate', value: mmoney(num(E.g(si, 7, 5))) },
      { label: 'Engineer\'s estimate', value: mmoney(num(E.g(si, 7, 7))) }, { label: 'Bids received', value: tx(KEY(si, 7, 9)) || '—' }]) +
    `<div class="grid g-7-5" style="margin-top:16px">` +
    Shell.card('Totals by bidder', Shell.bars(['D', 'E', 'F', 'G'].map((L, i) => ({ label: names[i], value: num(E.g(si, 37, colN(L))) })).concat([{ label: 'Engineer\'s estimate', value: num(E.g(si, 37, 3)), color: '#94A3B8' }]))) +
    Shell.card('Fee and contingency', sheetTable(T, [38], ['B', 'D', 'E', 'F', 'G'], { labels: { B: 'Item', D: names[0], E: names[1], F: names[2], G: names[3] }, num: ['D', 'E', 'F', 'G'] })) +
    `</div>` +
    Shell.card('Trade-by-trade comparison', sheetTable(T, trades, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'], { head: 12, num: ['C', 'D', 'E', 'F', 'G', 'H', 'I'], tot: [37], maxh: '62vh' }), { cls: 'flush' }) +
    `<p class="note">The recommendation, qualifications and the weighted evaluation are on the <a href="#report/bid-evaluation">Bid Evaluation</a> and <a href="#report/bid-leveling">Bid Leveling</a> reports.</p>`;
};

RENDER.cos = el => {
  const T = 'Change Order Log', si = SI[T];
  const log = rowsWith(T, 8, 18, 'A');
  const k = (r, L) => KEY(si, r, colN(L));
  el.innerHTML = Shell.head('Change orders', 'The change order log and how much contingency is left. Dates, types, amounts, statuses and funding are inputs.') +
    Shell.kpis([{ label: 'Contingency carried', value: mmoney(num(E.g(si, 4, 4))) }, { label: 'Approved', value: mmoney(num(E.g(si, 21, 4))) }, { label: 'Pending', value: mmoney(num(E.g(si, 22, 4))) },
      { label: 'Contingency remaining', value: mmoney(num(E.g(si, 24, 4))), sub: tx(k(25, 'D')) + ' drawn' }, { label: 'Status', value: str(E.g(si, 27, 4)).replace(/\s+—.*$/, '') || '—', sub: str(E.g(si, 27, 4)).replace(/^[^—]*—\s*/, '') }]) +
    Shell.card('Change order log', sheetTable(T, log, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I'], { head: 7, num: ['E', 'H'] }), { cls: 'flush' }) +
    `<p class="note">Each change order's draw on contingency runs down column H. The trend and PCO register is on the <a href="#report/trend-and-pco-register">Trend &amp; PCO Register</a> report.</p>`;
};

let schedAll = false;
function scheduleTasks() {
  const si = SI['Construction Schedule'], out = [];
  for (let r = 7; r <= SHEETS[si].maxR; r++) {
    const wbs = str(E.g(si, r, 1)), name = str(E.g(si, r, 2)).trim();
    if (!wbs || !name) continue;
    const dur = E.g(si, r, 4), phase = /^\d+$/.test(wbs), ms = !phase && (/◆/.test(name) || dur === 0);
    out.push({ r, wbs, label: name.replace(/^◆\s*/, ''), sub: phase || /^[—-]?$/.test(str(E.g(si, r, 3)).trim()) ? '' : str(E.g(si, r, 3)), start: E.g(si, r, 5), finish: E.g(si, r, 6), baseline: E.g(si, r, 7), variance: E.g(si, r, 8), float: E.g(si, r, 10), phase, milestone: ms, crit: !phase && !ms && E.g(si, r, 10) === 0, dur });
  }
  return out;
}
RENDER.schedule = el => {
  const si = SI['Construction Schedule'], all = scheduleTasks();
  const shown = all.filter(t => schedAll || t.phase || t.milestone);
  const ms = all.filter(t => t.milestone);
  const late = ms.filter(t => typeof t.variance === 'number' && t.variance > 0);
  el.innerHTML = Shell.head('Schedule', `${all.length} activities from NTP to go-live. Durations are inputs; dates, float and the critical path follow.`,
    `<label class="switch"><input type="checkbox" id="schedAll"${schedAll ? ' checked' : ''}> Show every activity</label>`) +
    Shell.kpis([{ label: 'Data date', value: tx(KEY(si, 4, 2)) || '—' }, { label: 'Construction start (NTP)', value: tx(KEY(si, 5, 2)) || '—' }, { label: 'Scheduled go-live', value: tx(KEY(si, 5, 10)) || '—' },
      { label: 'Target completion', value: tx(KEY(si, 5, 8)) || '—' }, { label: 'Milestones forecast late', value: String(late.length), cls: late.length ? 'bad' : 'good' }]) +
    Shell.card('Timeline', `<div class="gantt-legend"><span><i style="background:#1E3A8A"></i>Phase</span><span><i style="background:#93B4F0"></i>Activity</span><span><i style="background:#E26D5A"></i>Critical (no float)</span><span><i style="background:#1E293B;transform:rotate(45deg);width:9px"></i>Milestone</span><span><i style="background:#EB6834;width:3px"></i>Data date</span></div>` +
      Shell.gantt(shown, { today: E.g(si, 4, 2), title: schedAll ? 'All activities' : 'Phases and milestones' })) +
    Shell.card('Durations', Shell.table([{ label: 'WBS' }, { label: 'Activity' }, { label: 'Trade / crew' }, { label: 'Days', cls: 'n' }, { label: 'Start' }, { label: 'Finish' }, { label: 'Var vs baseline (d)', cls: 'n' }, { label: 'Float (d)', cls: 'n' }],
      all.map(t => { const d = cellOut(KEY(si, t.r, 4)), v = cellOut(KEY(si, t.r, 8)); return { cls: t.phase ? 'grp' : '', cells: [esc(t.wbs), esc(t.label), esc(t.sub), d[0], esc(tx(KEY(si, t.r, 5))), esc(tx(KEY(si, t.r, 6))), v[0], esc(tx(KEY(si, t.r, 10)))], tdcls: ['', 'wrap', 'wrap', d[1], '', '', v[1], 'n'] }; }), { maxh: '60vh' }), { cls: 'flush' });
  el.querySelector('#schedAll').addEventListener('change', e => { schedAll = e.target.checked; rerender(); });
};

RENDER.cost = el => {
  const T = 'Cost Report', si = SI[T];
  const divs = rowsWith(T, 16, 41, 'B');
  el.innerHTML = Shell.head('Cost report', 'Budget, commitments, actuals and forecast final cost by CSI division at the program status date. Committed % and buyout variance are inputs.') +
    Shell.kpis([{ label: 'Current budget (work divisions)', value: mmoney(num(E.g(si, 45, 5))) }, { label: 'Committed to date', value: mmoney(num(E.g(si, 46, 5))), sub: str(E.g(si, 46, 6)).slice(0, 60) },
      { label: 'Actual cost to date', value: mmoney(num(E.g(si, 47, 5))) }, { label: 'Forecast final cost', value: mmoney(num(E.g(si, 48, 5))) },
      { label: 'Forecast overrun / (underrun)', value: mmoney(num(E.g(si, 49, 5))), cls: num(E.g(si, 49, 5)) > 0.5 ? 'bad' : 'good' }]) +
    Shell.card('By division', sheetTable(T, divs, ['A', 'B', 'E', 'F', 'G', 'H', 'K', 'L', 'M', 'N', 'O', 'P'], { head: 15, num: ['E', 'F', 'G', 'H', 'K', 'L', 'M', 'N', 'O'], tot: [41], maxh: '64vh' }), { cls: 'flush' }) +
    `<p class="note">Variance to budget is shaded green where the division is under budget and red where it is over. The contingency bottom line and the independent EVM cross-check are on the <a href="#report/cost-report">Cost Report</a>.</p>`;
};

function scurve() {
  const si = SI['Cash Flow & EVM'], rows = rowsWith('Cash Flow & EVM', 24, SHEETS[si].maxR, 'A');
  const f = v => (typeof v === 'number' && isFinite(v) ? v : null);
  return { rows, labels: rows.map(r => { const d = E.g(si, r, 2); return typeof d === 'number' ? W.toDate(d).toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', year: '2-digit' }) : String(E.g(si, r, 1)); }),
    pv: rows.map(r => f(E.g(si, r, 4))), ac: rows.map(r => f(E.g(si, r, 6))), ev: rows.map(r => f(E.g(si, r, 8))) };
}
RENDER.evm = el => {
  const T = 'Cash Flow & EVM', si = SI[T], S = scurve();
  const g = r => num(E.g(si, r, 2));
  el.innerHTML = Shell.head('Cash flow & earned value', `Data date month ${esc(tx(KEY(si, 5, 2)))} (${esc(tx(KEY(si, 5, 3)))}). Enter each month's actual cost and % complete; PV, EV, the indices and the forecast follow.`) +
    Shell.kpis([{ label: 'Budget at completion', value: mmoney(g(6)) }, { label: 'Earned value', value: mmoney(g(8)), sub: 'PV ' + mmoney(g(7)) + ' · AC ' + mmoney(g(9)) },
      { label: 'CPI', value: g(13).toFixed(3), cls: g(13) < 0.98 ? 'bad' : 'good', sub: str(E.g(si, 19, 2)) }, { label: 'SPI', value: g(12).toFixed(3), cls: g(12) < 0.98 ? 'bad' : 'good', sub: str(E.g(si, 18, 2)) },
      { label: 'Estimate at completion', value: mmoney(g(14)), sub: 'VAC ' + mmoney(g(16)) }, { label: 'To-complete index', value: g(17).toFixed(3) }]) +
    Shell.card('S-curve', Shell.lineChart(S.labels, [{ name: 'Planned value (PV)', values: S.pv, color: '#2563EB' }, { name: 'Earned value (EV)', values: S.ev, color: '#15803D' }, { name: 'Actual cost (AC)', values: S.ac, color: '#EB6834', dash: true }], { label: 'Cumulative planned value, earned value and actual cost' }),
      { sub: 'Cumulative, by month-end' }) +
    Shell.card('Monthly detail', sheetTable(T, S.rows, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'].filter(L => colN(L) <= SHEETS[si].maxC), { head: 23, num: ['C', 'D', 'E', 'F', 'G', 'H', 'I', 'J', 'K', 'L'], maxh: '60vh' }), { cls: 'flush' });
};

RENDER.risk = el => {
  const T = 'Risk & Contingency', si = SI[T];
  const reg = rowsWith(T, 6, 20, 'B');
  const emv = reg.filter(r => r !== 20).map(r => ({ label: `${str(E.g(si, r, 1))} ${str(E.g(si, r, 2))}`, value: num(E.g(si, r, 8)) })).sort((a, b) => b.value - a.value);
  el.innerHTML = Shell.head('Risk & contingency', 'The risk register with three-point costs and probabilities, and the contingency it calls for. Probabilities and costs are inputs.') +
    Shell.kpis([{ label: 'Expected risk cost (ΣEMV)', value: mmoney(num(E.g(si, 23, 3))) }, { label: 'P80 contingency', value: mmoney(num(E.g(si, 26, 3))) }, { label: 'P90 contingency', value: mmoney(num(E.g(si, 27, 3))) },
      { label: 'Contingency in the line items', value: mmoney(num(E.g(si, 32, 3))) }, { label: 'P80 as % of base', value: tx(KEY(si, 34, 3)) || '—', sub: str(E.g(si, 35, 3)).slice(0, 70) }]) +
    `<div class="grid g-7-5" style="margin-top:16px">` +
    Shell.card('Risk register', sheetTable(T, reg, ['A', 'B', 'C', 'D', 'E', 'F', 'G', 'H', 'J'], { head: 5, num: ['D', 'E', 'F', 'G', 'H'], tot: [20] }), { cls: 'flush' }) +
    Shell.card('Expected cost by risk', Shell.bars(emv.slice(0, 14))) + `</div>`;
};

/* ------------------------------------------------------------ energy & operations: design-basis checks on the configured campus
   Annual energy, water and carbon (PUE, WUE and CUE as the industry defines them), the cooling plant, generators, UPS and
   fuel at the configured redundancy, the downtime the tier's availability implies, rack density against the cooling
   technology, and the supply-air temperature against the recommended thermal envelope. Unit conversions and metric
   definitions only; every assumption is an input saved with the project, outside the workbook. */
/* ------------------------------------------------------------ energy & operations: the workbook's Energy & Operations tab
   (added to the program's copy of the workbook by add_energy_ops.py): the campus run for a year — energy, water, carbon,
   downtime, cooling, standby power and fuel — read live from the model, with the operating assumptions as the tab's blue
   cells. The methods are the standard data-center ones (PUE, WUE and CUE as ratios to IT energy, availability as minutes of
   downtime, N / N+1 / 2N unit counts); its planning values are typical figures to replace with the design's. */
const EO = 'Energy & Operations';
const eo = a => `${EO}!${a}`;
// assumptions saved by the earlier screen (ops in the project's saved state) move onto the tab once, unless already set there
const OPS_CELL = { wue: 'B18', waterPrice: 'B19', supplyF: 'B20', losses: 'B21', chillerTons: 'B22', genMW: 'B23', upsMW: 'B24', autonomy: 'B25', galPerKWh: 'B26', availability: 'B27', kwRack: 'B28' };
function migrateOps(old) {
  if (!old || typeof old !== 'object' || !(EO in SI)) return 0;
  let n = 0;
  for (const [k, a] of Object.entries(OPS_CELL)) {
    if (!(k in old) || old[k] === null || old[k] === '' || old[k] === undefined) continue;
    const key = keyOf(eo(a)); if (key === null || E.overrides.has(key)) continue;
    const v = k === 'losses' ? num(old[k]) / 100 : num(old[k]);
    if ((E.base.get(key) ?? null) !== v) { E.setInput(key, v); n++; }
  }
  return n;
}
RENDER.ops = el => {
  if (!(EO in SI)) { el.innerHTML = Shell.head('Energy & operations', 'This copy of the workbook has no Energy & Operations tab.'); return; }
  const G = a => V(eo(a)), n = a => num(G(a)), t = a => str(G(a)), f0 = v => fmt(v, '#,##0');
  const pill = (ok, txt) => `<span class="pill ${ok === true ? 'good' : ok === false ? 'bad' : 'warn'}">${esc(txt)}</span>`;
  const yes = a => /^(Yes|Consistent)/.test(t(a));
  const checks = [
    [yes('B56'), yes('B56') ? 'Cooling suits the density' : 'Density beyond the cooling', `${n('B53').toFixed(1)} kW per rack; ${t('B9')} handles about ${f0(n('B55'))} kW per rack comfortably.`],
    [yes('B62'), yes('B62') ? 'Supply air within the recommended envelope' : 'Supply air outside the recommended envelope', `${n('B20').toFixed(1)}°F (${n('B61').toFixed(1)}°C) against the recommended 64.4–80.6°F (18–27°C) IT inlet range. Warmer supply air within it saves cooling energy.`],
    [/^—/.test(t('B69')) ? null : yes('B69'), /^Consistent/.test(t('B69')) ? 'Generation matches the power chain' : 'Generation differs from the power chain', `${f0(n('B67'))} × ${fmt(n('B23'), '0.0#')} MW (${t('B11')}) = ${fmt(n('B68'), '#,##0.0')} MW installed for a ${fmt(n('B65'), '#,##0.0')} MW facility load; the power chain provisions ${fmt(n('B14'), '#,##0.0')} MW.`],
    [/^—/.test(t('B73')) ? null : yes('B73'), /^Consistent/.test(t('B73')) ? 'UPS covers the IT load' : 'UPS short of the IT load', `${f0(n('B71'))} × ${fmt(n('B24'), '0.0#')} MW modules = ${fmt(n('B72'), '#,##0.0')} MW; the power chain provisions ${fmt(n('B15'), '#,##0.0')} MW of UPS.`],
    [yes('B38'), yes('B38') ? 'Energy cost ties to the TCO' : 'Energy cost differs from the TCO', `${money(n('B33'))} a year here; the TCO tab's year-1 electricity is ${money(n('B37'))}.`],
    [n('B45') >= -0.25 * n('B44') ? true : null, n('B45') >= 0 ? 'Water cost within the TCO allowance' : 'Water above the TCO allowance', `${money(n('B43'))} a year at WUE ${n('B41').toFixed(2)} L/kWh; the TCO tab carries ${money(n('B44'))} in year 1.`],
  ];
  const F = (a, label, help) => fieldHTML(keyOf(eo(a)), label, { help });
  el.innerHTML = Shell.head('Energy & operations', `The workbook's Energy & Operations tab: the campus as configured, run for a year — energy, water and carbon, the cooling plant, generators, UPS and fuel at its redundancy, the downtime its tier implies, and whether the cooling suits the rack density. Standard methods; the planning values are typical figures to replace with the design's.`) +
    Shell.kpis([{ label: 'Energy cost a year', value: mmoney(n('B33')), cls: 'hero', sub: `${fmt(n('B32') / 1000, '#,##0.0')} GWh at $${n('B8').toFixed(3)}/kWh` }, { label: 'Each 0.1 of PUE', value: mmoney(n('B34')) + ' / yr' },
      { label: 'Water a year', value: `${fmt(n('B42') / 1e6, '#,##0.0')}M gal`, sub: `WUE ${n('B41').toFixed(2)} L/kWh · ${mmoney(n('B43'))}` }, { label: 'CUE (kgCO₂e per IT kWh)', value: n('B35').toFixed(3), sub: `${f0(n('B36'))} tCO₂e a year` },
      { label: 'Downtime implied', value: `${f0(n('B49'))} min / yr`, sub: `${t('B10')} at ${(n('B48') * 100).toFixed(3)}%` }, { label: 'Racks', value: f0(n('B54')), sub: `${n('B53').toFixed(1)} kW each` }]) +
    `<div class="grid g-5-7" style="margin-top:16px">` +
    Shell.card('Assumptions', `<div class="sh-form">${F('B19', 'Water + sewer ($ per 1,000 gal)')}${F('B18', 'WUE (L per IT kWh)', `Blank: ${n('B41')} for ${t('B9')}, a planning value; use the design's.`)}
      ${F('B20', 'Supply-air temperature (°F)')}${F('B28', 'Average kW per rack', `Blank: ${n('B53')} for ${t('B12')}.`)}
      ${F('B27', 'Availability target', `Blank: ${(n('B48') * 100).toFixed(3)}% for ${t('B10')}, the figure commonly quoted; the tier standard defines topology, not a percentage.`)}
      ${F('B21', 'Electrical losses added to the heat load')}${F('B22', 'Cooling unit size (tons)')}${F('B23', 'Generator size (MW)')}
      ${F('B24', 'UPS module size (MW)')}${F('B25', 'Fuel autonomy (hours at full load)')}${F('B26', 'Diesel use (gal per kWh)', 'About 0.07 for large diesels at full load; use the generator data sheet.')}</div>
      <p class="note" style="margin:10px 0 0">From the model: ${fmt(n('B5'), '#,##0.0')} MW IT · PUE ${n('B6').toFixed(2)} · ${(n('B7') * 100).toFixed(0)}% utilisation · ${esc(t('B9'))} · ${esc(t('B10'))} · ${esc(t('B11'))} · ${esc(t('B12'))}. Change them on <a href="#setup">Setup</a>; the planning values (WUE and rack density by technology, availability by tier) are on the <a href="#report/${slug(EO)}">tab</a>.</p>`) +
    `<div>` + Shell.card('Checks', `<div class="chkl">${checks.map(([ok, x, d]) => `<div>${pill(ok, x)}<p>${esc(d)}</p></div>`).join('')}</div>`) +
    Shell.card('Energy, water and carbon', Shell.table([{ label: 'Measure' }, { label: 'Value', cls: 'n' }, { label: 'How' }], [
      ['IT energy', `${f0(n('B31'))} MWh`, `${fmt(n('B5'), '#,##0.0')} MW × 8,760 h × ${(n('B7') * 100).toFixed(0)}% utilisation`], ['Facility energy', `${f0(n('B32'))} MWh`, `IT energy × PUE ${n('B6').toFixed(2)}`],
      ['Overhead energy (cooling, losses, lighting)', `${f0(n('B32') - n('B31'))} MWh`, 'Facility less IT'], ['Energy cost', money(n('B33')), `Facility energy × $${n('B8').toFixed(3)}/kWh (TCO 8-Year)`],
      ['Water', `${fmt(n('B42') / 1e6, '#,##0.00')}M gal`, `WUE ${n('B41').toFixed(2)} L/kWh × IT energy`], ['Water cost', money(n('B43')), `$${fmt(n('B19'), '#,##0.00')} per 1,000 gal`],
      ['Carbon usage effectiveness (CUE)', n('B35').toFixed(3), `kgCO₂e per IT kWh = grid ${n('B13').toFixed(3)} t/MWh after the PPA × PUE`],
    ].map(r => ({ cells: r.map(esc) })), {}), { cls: 'flush' }) + `</div></div>` +
    Shell.card(`Plant at ${t('B11')} redundancy`, Shell.table([{ label: 'System' }, { label: 'Load', cls: 'n' }, { label: 'Needed (N)', cls: 'n' }, { label: 'Installed', cls: 'n' }, { label: 'Basis' }], [
      ['Cooling', `${f0(n('B58'))} tons`, f0(n('B59')), f0(n('B60')), `IT load + ${fmt(n('B21') * 100, '0.#')}% as heat, ÷ 3.517 kW per ton; ${f0(n('B22'))}-ton units`],
      ['Standby generators', `${fmt(n('B65'), '#,##0.0')} MW`, f0(n('B66')), f0(n('B67')), `Facility load (IT × PUE); ${fmt(n('B23'), '0.0#')} MW sets`],
      ['UPS modules', `${fmt(n('B5'), '#,##0.0')} MW`, f0(n('B70')), f0(n('B71')), `IT load; ${fmt(n('B24'), '0.0#')} MW modules`],
      ['Diesel on site', `${f0(n('B74'))} gal`, '', '', `Facility load × ${n('B26')} gal/kWh × ${f0(n('B25'))} h`],
    ].map(r => ({ cells: r.map(esc) })), {}), { cls: 'flush', sub: 'Unit counts round up; N+1 adds one unit, 2N doubles, 2N+1 doubles and adds one.' }) +
    `<p class="note">Planning checks, not a design: the mechanical and electrical engineers' basis of design, the generator and UPS data sheets, and the utility's rates govern. Every figure here is a cell of the <a href="#report/${slug(EO)}">Energy &amp; Operations tab</a>, in the Excel export too.</p>`;
};

/* ------------------------------------------------------------ site selection: up to three candidate sites, scored the way the
   owner's retail site scorecard scores stores — categories with weights, each criterion 1–5 per site, weighted score =
   score × the category's weight ÷ its number of criteria, a composite out of 5, a rank and a recommendation — on the
   criteria a data center is sited by (the site-search criteria groups of the Data Center Handbook, 2nd ed.: power and
   utilities, connectivity, natural hazards and climate, man-made risks, real estate and construction, the business and
   political environment, workforce). The criteria and guidance are written for this program; the scores, weights and
   site names are yours, saved with the project. */
const SITE_CATS = [
  ['power', 'A. Power & utilities', 0.30, [
    ['mw', 'Utility power at the MW needed, by the date needed', '5 = Committed capacity on schedule · 3 = Upgrade within 24 months · 1 = Not available'],
    ['rate', 'Cost of power and tariff stability', '5 = Low, long-term contract · 3 = Market average · 1 = High or volatile'],
    ['feeds', 'Grid reliability: dual feeds, substation nearby', '5 = Two independent feeds · 3 = One feed, reliable grid · 1 = Weak grid'],
    ['green', 'Renewable supply (PPA, on-site options)', '5 = Contracted renewables · 3 = Available at a premium · 1 = None'],
    ['water', 'Water for cooling (if the design uses it)', '5 = Ample, permitted · 3 = Limited or costly · 1 = Restricted'],
  ]],
  ['net', 'B. Network connectivity', 0.15, [
    ['fiber', 'Fiber carriers on diverse routes into the site', '5 = 3+ carriers, diverse · 3 = 2 carriers · 1 = Single route'],
    ['latency', 'Latency to users and cloud regions', '5 = Within the target · 3 = Marginal · 1 = Outside the target'],
    ['ix', 'Distance to internet exchanges and carrier hotels', '5 = Metro · 3 = Regional · 1 = Remote'],
  ]],
  ['hazard', 'C. Natural hazards & climate', 0.15, [
    ['flood', 'Flood exposure (floodplain, storm surge)', '5 = Well outside · 3 = 500-year zone · 1 = 100-year zone'],
    ['quake', 'Seismic hazard', '5 = Low · 3 = Moderate · 1 = High'],
    ['weather', 'Severe weather and wildfire', '5 = Low exposure · 3 = Seasonal risk · 1 = Frequent'],
    ['climate', 'Climate for economizer (free-cooling) hours', '5 = Cool, dry most of the year · 3 = Mixed · 1 = Hot and humid'],
  ]],
  ['man', 'D. Man-made risks', 0.10, [
    ['transport', 'Airports, flight paths, rail and highways nearby', '5 = Clear of all · 3 = Some within a mile · 1 = Adjacent'],
    ['hazmat', 'Hazardous facilities, pipelines, emissions (corrosion, contamination)', '5 = None nearby · 3 = At a distance · 1 = Adjacent'],
    ['security', 'Security of the area and the site perimeter', '5 = Low risk, defensible · 3 = Average · 1 = High risk'],
  ]],
  ['re', 'E. Real estate & construction', 0.10, [
    ['land', 'Land: size for expansion, price', '5 = Room for future phases · 3 = Tight · 1 = No growth'],
    ['zoning', 'Zoning and permits (generators, noise, height)', '5 = Allowed by right · 3 = Approval likely · 1 = Uncertain'],
    ['build', 'Construction cost and labor availability', '5 = Low cost, labor available · 3 = Average · 1 = High cost, scarce labor'],
    ['ready', 'Site readiness: utilities to the site, soils, topography', '5 = Shovel-ready · 3 = Moderate site work · 1 = Major site work'],
  ]],
  ['biz', 'F. Business & political environment', 0.15, [
    ['tax', 'Incentives: sales tax on equipment, property tax', '5 = Strong incentives · 3 = Some · 1 = None'],
    ['policy', 'Political and regulatory stability', '5 = Stable, supportive · 3 = Neutral · 1 = Unstable or opposed'],
    ['opex', 'Operating cost: property tax, labor, insurance', '5 = Low · 3 = Average · 1 = High'],
  ]],
  ['people', 'G. Workforce & support', 0.05, [
    ['staff', 'Skilled operators and technicians available', '5 = Deep labor pool · 3 = Some · 1 = Must relocate staff'],
    ['life', 'Quality of life to attract staff', '5 = Strong · 3 = Average · 1 = Weak'],
    ['vendors', 'Vendor service and spare parts within reach', '5 = Local depots · 3 = Regional · 1 = Remote'],
  ]],
];
const SITE_DEFAULTS = () => ({ names: ['Site A', 'Site B', 'Site C'], weights: {}, scores: {} });
const site = SITE_DEFAULTS();
const siteW = cat => (site.weights && typeof site.weights[cat[0]] === 'number' ? site.weights[cat[0]] : cat[2]);
function siteCalc() {
  const tot = [0, 0, 0], cats = SITE_CATS.map(cat => {
    const w = siteW(cat), n = cat[3].length, rows = cat[3].map(([id, label, guide]) => {
      const sc = (site.scores && site.scores[id]) || [null, null, null];
      return { id, label, guide, sc, wt: sc.map(x => (typeof x === 'number' ? x * w / n : 0)) };
    });
    const sub = [0, 1, 2].map(i => rows.reduce((t, r) => t + r.wt[i], 0)), avg = [0, 1, 2].map(i => { const v = rows.map(r => r.sc[i]).filter(x => typeof x === 'number'); return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0; });
    sub.forEach((v, i) => { tot[i] += v; });
    return { id: cat[0], label: cat[1], w, rows, sub, avg };
  });
  const scored = [0, 1, 2].map(i => cats.some(c => c.rows.some(r => typeof r.sc[i] === 'number')));
  const rank = tot.map((v, i) => (scored[i] && v ? 1 + tot.filter((x, j) => scored[j] && x > v).length : null));
  const rec = tot.map((v, i) => (!scored[i] || !v ? '' : v >= 3.5 ? 'GO' : v >= 2.5 ? 'CONDITIONAL' : 'NO-GO'));
  const wsum = SITE_CATS.reduce((t, c) => t + siteW(c), 0);
  return { cats, tot, rank, rec, scored, wsum };
}
RENDER.site = el => {
  const o = siteCalc(), names = site.names, pick = (id, i, v) => `<select data-site="${id}|${i}" aria-label="${esc(names[i])}: ${esc(id)}"><option value=""${v === null ? ' selected' : ''}></option>${[1, 2, 3, 4, 5].map(x => `<option${x === v ? ' selected' : ''}>${x}</option>`).join('')}</select>`;
  const recPill = r => (r ? `<span class="pill ${r === 'GO' ? 'good' : r === 'CONDITIONAL' ? 'warn' : 'bad'}">${r}</span>` : '—');
  const best = o.tot.map((v, i) => [v, i]).filter(([v, i]) => o.scored[i] && v).sort((a, b) => b[0] - a[0])[0];
  const head = `<tr><th>Criterion</th><th class="n">Weight</th>${names.map((n, i) => `<th class="n"><input class="site-nm" data-sitename="${i}" value="${esc(n)}" aria-label="Name of site ${i + 1}"></th>`).join('')}${names.map(n => `<th class="n">Wtd. ${esc(n)}</th>`).join('')}<th>Scoring guidance</th></tr>`;
  const body = o.cats.map(c => `<tr class="site-cat"><td><b>${esc(c.label)}</b></td><td class="n"><input class="site-w" data-sitew="${c.id}" inputmode="decimal" value="${Math.round(c.w * 100)}%" aria-label="${esc(c.label)} weight"></td>${c.avg.map(v => `<td class="n">${v ? v.toFixed(1) : ''}</td>`).join('')}${c.sub.map(v => `<td class="n"><b>${v ? v.toFixed(2) : '—'}</b></td>`).join('')}<td></td></tr>` +
    c.rows.map(r => `<tr><td>${esc(r.label)}</td><td></td>${r.sc.map((v, i) => `<td class="n">${pick(r.id, i, v)}</td>`).join('')}${r.wt.map(v => `<td class="n">${v ? v.toFixed(2) : ''}</td>`).join('')}<td class="note">${esc(r.guide)}</td></tr>`).join('')).join('') +
    `<tr class="site-tot"><td><b>Composite weighted score (out of 5.0)</b></td><td class="n">${Math.round(o.wsum * 100)}%</td><td colspan="3"></td>${o.tot.map(v => `<td class="n"><b>${v ? v.toFixed(2) : '—'}</b></td>`).join('')}<td></td></tr>` +
    `<tr><td><b>Rank</b></td><td></td><td colspan="3"></td>${o.rank.map(v => `<td class="n">${v || '—'}</td>`).join('')}<td></td></tr>` +
    `<tr><td><b>Recommendation</b></td><td></td><td colspan="3"></td>${o.rec.map(v => `<td class="n">${recPill(v)}</td>`).join('')}<td class="note">GO at 3.5 or more, CONDITIONAL from 2.5</td></tr>`;
  el.innerHTML = Shell.head('Site selection', 'Score up to three candidate sites 1–5 on what a data center is sited by — power and utilities, connectivity, natural hazards and climate, man-made risks, real estate and construction, the business and political environment, workforce — in the layout of your retail site scorecard: each category carries a weight, a criterion\'s weighted score is its score × the weight ÷ the criteria in the category, and the composite is out of 5. Weights, scores and names are yours, saved with the project.') +
    Shell.kpis(names.map((n, i) => ({ label: n, value: o.scored[i] && o.tot[i] ? o.tot[i].toFixed(2) + ' / 5' : '—', sub: o.rank[i] ? `Rank ${o.rank[i]} · ${o.rec[i]}` : 'Not scored yet', cls: best && best[1] === i ? 'hero' : '' }))
      .concat([{ label: 'Weights', value: Math.round(o.wsum * 100) + '%', sub: Math.abs(o.wsum - 1) < 0.0005 ? 'Total 100%' : 'Should total 100%', cls: Math.abs(o.wsum - 1) < 0.0005 ? '' : 'bad' }])) +
    Shell.card('Scorecard', `<div class="dt-wrap"><table class="dt site-t"><thead>${head}</thead><tbody>${body}</tbody></table></div>`, { cls: 'flush', sub: 'Pick 1–5 for each site; blank leaves a criterion unscored. Rename a site in its column heading; change a category\'s weight beside it.' }) +
    `<p class="note">A ranking aid, not a decision: utility commitments, the hazard studies, carrier contracts and the incentive agreements govern. Eliminate sites that fail a must-have (power by the date, flood, zoning) before scoring the rest.</p>`;
};
document.addEventListener('change', e => {
  const t = e.target; if (!t.dataset) return;
  if (t.dataset.site) {
    const [id, i] = t.dataset.site.split('|'), v = t.value === '' ? null : Number(t.value);
    site.scores[id] = (site.scores[id] || [null, null, null]).slice(); site.scores[id][+i] = v;
  } else if (t.dataset.sitew) {
    const x = Number(t.value.replace(/[%\s]/g, ''));
    if (!isFinite(x) || x < 0) { toast('That weight is not a number. Nothing changed.'); rerender(); return; }
    site.weights[t.dataset.sitew] = x > 1 ? x / 100 : x;
  } else if (t.dataset.sitename !== undefined) {
    site.names[+t.dataset.sitename] = t.value.trim() || ['Site A', 'Site B', 'Site C'][+t.dataset.sitename];
  } else return;
  persist(); rerender();
});

let repQuery = '';
RENDER.reports = el => {
  const listed = new Set(GROUPS.flatMap(g => g[1])), other = SHEETS.map(s => s.name).filter(n => !listed.has(n));
  const groups = other.length ? GROUPS.concat([['Other', other]]) : GROUPS, q = repQuery.trim().toLowerCase();
  const html = groups.map(([g, list]) => {
    const items = list.filter(n => n in SI && (!q || n.toLowerCase().includes(q) || descOf(n).toLowerCase().includes(q)));
    return items.length ? `<div class="rep-group">${esc(g)}</div><div class="rep-list">${items.map(n => `<a class="rep" href="#report/${esc(slug(n))}"><b>${esc(n)}</b><span>${esc(descOf(n) || ' ')}</span></a>`).join('')}</div>` : '';
  }).join('');
  el.innerHTML = Shell.head('Reports', 'Every calculation tab of the data center model, laid out as a report. They follow the colour convention: blue inputs, black calculations, green figures pulled from another tab.',
    `<input class="sh-search" id="repq" type="search" placeholder="Find a report" value="${esc(repQuery)}" aria-label="Find a report">`) + (html || '<p class="sh-empty">No report matches.</p>');
  const qi = el.querySelector('#repq');
  qi.addEventListener('input', () => { repQuery = qi.value; const p = qi.selectionStart; rerender(); const n = $('repq'); n.focus(); n.setSelectionRange(p, p); });
};

const PAL = ['#2A78D6', '#EB6834', '#1BAF7A', '#EDA100', '#E87BA4', '#008300', '#6250D6', '#E34948'];   // chart series on the reports, not text
function codingCard() {
  const A = CODING.audit || {}, n = x => Number(x || 0).toLocaleString();
  const nF = M.order.length, nX = XS.size;
  const allBlue = A.inputs_blue === A.inputs_marked;
  return `<div class="card"><h2>Model check: colour coding</h2>
    <p class="note" style="margin:0 0 8px">Each cell's colour comes from what its formula does, worked out for all ${SHEETS.length} tabs when the workbook was compiled, so the scheme is the same on every tab whatever colours the workbook file uses.</p>
    <div class="dt-wrap"><table class="dt"><thead><tr><th>Convention</th><th class="n">In this estimator</th><th>In the workbook file</th></tr></thead><tbody>
    <tr><td><span class="kk k-in">Blue</span> hard-coded inputs and assumptions</td><td class="n">${n(INPUTS.size)}</td><td>${allBlue ? 'All ' + n(A.inputs_marked) : n(A.inputs_blue) + ' of the ' + n(A.inputs_marked)} inputs it marks are blue. ${n(A.promoted_num)} more typed numbers that formulas read, the Unit Cost Database's unit prices among them, are not marked as inputs (${n(A.promoted_black)} black, ${n(A.promoted_green)} green as if they were links, ${n((A.promoted_num || 0) - (A.promoted_black || 0) - (A.promoted_green || 0) - (A.promoted_blue || 0))} grey or other colours), nor are ${n(A.dv_choices)} choices made from dropdown lists (status, funding, building, scope): here all of them are blue inputs you can change.</td></tr>
    <tr><td><span class="kk k-key">Yellow</span> key inputs</td><td class="n">${n(KEYIN.size)}</td><td>${n(A.key_yellow)} inputs shaded yellow: ${n(A.key_yellow - (A.key_bright || 0))} cream, ${n(A.key_bright || 0)} bright yellow (contingency, escalation and other drivers). The project cover and firm cells are unshaded.</td></tr>
    <tr><td><span class="kk k-f">Black</span> calculations on their own tab</td><td class="n">${n(nF - nX)}</td><td>${n(A.same_black)} black, ${n(A.same_green)} green, ${n(A.same_other)} in other colours (white on banners, greys, reds).</td></tr>
    <tr><td><span class="kk k-x">Green</span> pulled from other tabs</td><td class="n">${n(nX)}</td><td>${n(A.cross_green)} green, ${n(A.cross_black)} black, ${n(A.cross_other)} in other colours.</td></tr>
    <tr><td><span class="kk k-e">Red</span> links to other files</td><td class="n">${n(EXT.size)}</td><td>None.</td></tr>
    <tr><td><span class="kk k-d">Purple</span> live data feeds</td><td class="n">${n(FEED.size)}</td><td>None.</td></tr>
    <tr><td><span class="kk vp">Green</span> <span class="kk vn">red</span> shading on favourable / unfavourable variances</td><td class="n">${n(VARS.size)}</td><td>Not shaded; a few status cells use conditional formats (shown here in the same greens and reds).</td></tr>
    <tr><td>Formulas that can be typed over</td><td class="n">0</td><td>Only inputs are editable here.</td></tr>
    </tbody></table></div>
    <p class="note">Each variance is read the way its tab defines it. Green is favourable: under budget, budget hours left, earned value ahead (CV, SV, VAC), returns up. Red is unfavourable: a cost, bid, date or spend over its budget, estimate, baseline or plan, even where that figure is positive. Tie-out differences that should be zero are checks, not variances, and stay unshaded.</p></div>`;
}

/* ------------------------------------------------------------ the export brief: one summary of the model for both PowerPoint decks */
function brief() {
  const s = summary(), si = n => SI[n];
  const S = scurve(), cf = si('Cash Flow & EVM'), g = r => num(E.g(cf, r, 2));
  const co = si('Change Order Log'), cr = si('Cost Report'), rk = si('Risk & Contingency');
  const tasks = scheduleTasks();
  const firm = str(V(C.firm));
  return {
    kind: 'Data center',
    project: { name: s.project || 'Data center', location: s.location, client: s.owner, owner: s.owner, preparedBy: firm, start: V(C.start), finish: V(C.finish), designer: str(V(C.ae)),
      date: new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) },
    total: s.total, totalLabel: 'Construction estimate',
    metrics: [{ label: 'IT load', value: fmt(s.mw, '#,##0.0') + ' MW' }, { label: 'Cost per MW', value: mmoney(s.per_mw) }, { label: 'Cost per watt', value: '$' + s.per_w.toFixed(2) },
      { label: 'Gross area', value: fmt(s.gsf, '#,##0') + ' SF' }, { label: 'All-in development', value: mmoney(s.tdc) }],
    description: `${s.archetype ? s.archetype + ' campus. ' : ''}${[s.tier, s.redundancy && s.redundancy + ' redundancy', s.cooling, s.density && s.density + ' racks'].filter(Boolean).join(', ')}. Priced at the ${s.pricing_tier || ''} tier with ${(s.contingency * 100).toFixed(0)}% contingency carried in the line items and ${(s.escalation * 100).toFixed(1)}% escalation per year.`,
    sections: s.sections.filter(x => x.amount).map(x => ({ name: sec(x), amount: x.amount })),
    scope: { inclusions: s.inclusions, exclusions: s.exclusions, assumptions: s.assumptions },
    allowances: s.allowances.map(a => ({ name: a.desc, amount: a.amount })),
    alternates: s.alternates.map(a => ({ name: a.desc, amount: a.net, accepted: /^y/i.test(a.accepted) })),
    schedule: tasks.filter(t => t.phase).map(t => ({ name: t.label, start: t.start, finish: t.finish, phase: true })),
    team: { company: firm, contact: str(V(C.bidContact)), phone: str(V(C.firmPhone)), license: str(V(C.bidLic)) },
    validity: 'Pricing is valid for 60 days and assumes the configuration, allowances and alternates shown.',
    status: {
      dataDate: E.g(cf, 5, 3), percentComplete: g(6) ? g(8) / g(6) : null,
      evm: { bac: g(6), pv: g(7), ev: g(8), ac: g(9), sv: g(10), cv: g(11), spi: g(12), cpi: g(13), eac: g(14), etc: g(15), vac: g(16) },
      scurve: { labels: S.labels, pv: S.pv, ev: S.ev, ac: S.ac },
      costStatus: str(E.g(cf, 19, 2)), scheduleStatus: str(E.g(cf, 18, 2)),
      costReport: rowsWith('Cost Report', 16, 39, 'B').map(r => ({ name: `${str(E.g(cr, r, 1))} ${str(E.g(cr, r, 2))}`.trim(), budget: num(E.g(cr, r, 5)), committed: num(E.g(cr, r, 8)), actual: num(E.g(cr, r, 11)), forecast: num(E.g(cr, r, 13)), variance: num(E.g(cr, r, 14)) })),
      cos: rowsWith('Change Order Log', 8, 18, 'A').map(r => ({ no: str(E.g(co, r, 1)), desc: str(E.g(co, r, 3)), amount: num(E.g(co, r, 5)), status: str(E.g(co, r, 6)) })),
      coTotals: { approved: num(E.g(co, 21, 4)), pending: num(E.g(co, 22, 4)) },
      contingency: { budget: num(E.g(co, 4, 4)), drawn: num(E.g(co, 23, 4)), remaining: num(E.g(co, 24, 4)), pctUsed: num(E.g(co, 25, 4)) },
      risks: rowsWith('Risk & Contingency', 6, 19, 'B').map(r => ({ id: str(E.g(rk, r, 1)), name: str(E.g(rk, r, 2)), prob: num(E.g(rk, r, 4)), emv: num(E.g(rk, r, 8)), status: str(E.g(rk, r, 10)) })),
      riskEMV: num(E.g(rk, 23, 3)),
      milestones: tasks.filter(t => t.milestone).map(t => ({ name: t.label, baseline: t.baseline, forecast: t.finish, variance: typeof t.variance === 'number' ? t.variance : null })),
    },
  };
}

/* ------------------------------------------------------------ export and more menus */
const fileBase = () => (str(V(C.name)).replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Data center');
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
  if (!PID) { toast('Open this estimate from a Bidline project to make its PDFs and QuickBooks files.'); return; }
  toast('Making ' + name + '…', 20000);
  try { await flushPersist(); await Shell.download(`/api/projects/${encodeURIComponent(PID)}/${path}`, name); toast('Saved ' + name + '.', 5000); }
  catch (e) { toast(e.message, 9000); }
}
function exportItems() {
  const need = !PID ? 'Open this estimate from a Bidline project to make it.' : '';
  return [
    { h: 'Excel' }, { icon: 'xls', label: 'Excel workbook', sub: `The ${SHEETS.length}-tab workbook with your inputs, recalculated in Excel`, action: () => saveWorkbook() },
    { h: 'PDF' },
    { icon: 'pdf', label: 'Bid submission package', sub: 'Cover sheet, bid form, proposal letter and estimate summary in one PDF', action: () => serverFile('billing/bid_package.pdf', `${fileBase()} - bid package.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Bid form', sub: 'Base bid in figures and words, alternates, allowances, addenda, signature', action: () => serverFile('billing/bid_form.pdf', `${fileBase()} - bid form.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Proposal letter', action: () => serverFile('billing/proposal.pdf', `${fileBase()} - proposal.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Client estimate summary', action: () => serverFile('billing/estimate.pdf', `${fileBase()} - estimate summary.pdf`), disabled: !PID, why: need },
    { h: 'PowerPoint' }, { icon: 'ppt', label: 'Client proposal deck', sub: 'Project, price, scope, allowances, alternates, schedule', action: () => buildDeck('proposal') },
    { icon: 'ppt', label: 'Monthly owner status deck', sub: 'Cost report, earned value, change orders, risk, milestones', action: () => buildDeck('status') },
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
    { icon: 'reset', label: 'Reset every change', sub: 'Inputs, labels and figures back to the template (Ctrl+Z undoes it)', action: () => {
      const keys = [...E.overrides.keys()];
      editGroup++; for (const k of keys) setCell(k, E.base.has(k) ? E.base.get(k) : null);
      market = null; recalcAll();
      toast(`${keys.length.toLocaleString()} changed cell${keys.length === 1 ? '' : 's'} put back to the template.`, 10000, { label: 'Undo', fn: undo });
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
    if (v !== prev) {
      editGroup++;
      setCell(k, v);
      if (k === keyOf(C.name)) setCell(keyOf(C.name2), v);
      if (k === keyOf(C.loc)) setCell(keyOf(C.loc2), v);
      recalcAll();
    }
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
  if (!wb.sheets['Construction Budget'] || !wb.sheets['Scenario & Presets'] || !wb.sheets['Campus Rollup']) { toast('This does not look like the data center workbook. Nothing was loaded.', 6000); return; }
  const had = E.overrides.size > 0;
  E.resetInputs();
  let n = 0;
  const take = (k, v) => {
    if (v && typeof v === 'object') return;
    const was = E.base.get(k) ?? null;
    if (v !== was && !(typeof v === 'number' && typeof was === 'number' && Math.abs(v - was) < 1e-12)) { E.setInput(k, v); n++; }
  };
  // every cell of the file that is not a formula: inputs, and labels or figures changed in Excel
  for (const [name, sh] of Object.entries(wb.sheets)) {
    const si = SI[name]; if (si === undefined) continue;
    for (const [addr, el] of sh.cells) {
      if (el.getElementsByTagName('f').length) continue;
      const [r, c] = parseA1(addr), k = KEY(si, r, c);
      if (EDITABLE(k)) take(k, xmlValue(el, wb.strings));
    }
  }
  // cells the template fills that the file leaves empty
  for (const k of E.base.keys()) {
    if (!EDITABLE(k)) continue;
    const a = addrOf(k), i = a.lastIndexOf('!'), sh = wb.sheets[a.slice(0, i)];
    if (sh && !sh.cells.has(a.slice(i + 1))) take(k, null);
  }
  loaded = wb; baseline = null; market = null;
  recalcAll();
  toast(`Loaded ${wb.name}: ${n} cell${n === 1 ? '' : 's'} differ from the template. Construction estimate ${money(num(V(C.total)))}.${had ? ' Edits made here before were replaced by the file\'s values.' : ''}`, 9000);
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
    const out = wb.fromTemplate ? `${(str(V(C.name)).replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Data center')} - estimate.xlsx` : wb.name.replace(/\.xls[xm]$/i, '') + ' - updated.xlsx';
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
    const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/datacenter`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    let msg;
    if (d.state && Array.isArray(d.state.overrides)) {
      applyEntries(d.state.overrides);
      market = (d.state.summary && d.state.summary.market) || null;
      if (d.state.ops && typeof d.state.ops === 'object') migrateOps(d.state.ops);   // the earlier screen's assumptions, onto the tab
      if (d.state.site && typeof d.state.site === 'object') Object.assign(site, SITE_DEFAULTS(), d.state.site);
      msg = `Loaded the estimate saved in Bidline${d.state.saved ? ' on ' + d.state.saved : ''}.`;
    } else {
      // a new project: its name and location go on the estimate's cover cells
      const i = d.info || {};
      if (i.name) { E.setInput(keyOf(C.name), i.name); E.setInput(keyOf(C.name2), i.name); }
      if (i.location) { E.setInput(keyOf(C.loc), i.location); E.setInput(keyOf(C.loc2), i.location); }
      msg = 'New data center estimate: the template\'s 90 MW campus with this project\'s name. Fill in Setup to make it yours.';
    }
    // the company profile fills the firm cells of the proposal and bid tabs when they are blank
    const co = d.company || {};
    const fill = [[C.firm, co.name], [C.firmSt, co.street], [C.firmCity, [co.city && co.city + ',', co.state, co.zip].filter(Boolean).join(' ')], [C.firmPhone, co.phone],
      [C.bidContact, [co.contact, co.title].filter(Boolean).join(', ')], [C.bidAddr, [co.street, [co.city && co.city + ',', co.state, co.zip].filter(Boolean).join(' ')].filter(Boolean).join(', ')],
      [C.bidPhone, [co.phone, co.email].filter(Boolean).join(' / ')], [C.bidLic, co.license]];
    let filled = 0;
    for (const [a, v] of fill) { const k = keyOf(a); if (v && INPUTS.has(k) && isBlank(E.vals.get(k))) { E.setInput(k, v); filled++; } }
    if (filled) msg += ` Your company profile filled ${filled} blank firm field${filled === 1 ? '' : 's'} on the proposal and bid tabs.`;
    return msg;
  } catch (e) { return 'Bidline did not answer; this estimate will not be saved to the project.'; }
}

/* ------------------------------------------------------------ start */
(async () => {
  buildNav();
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  let msg = null;
  if (PID) msg = await hostStart();
  if (PID && window.BidNames) await BidNames.attach({ E, keyOf, addrOf, FORMULA, model: 'datacenter', pid: PID, toast, refresh: () => { E.recalc(); refreshHeader(); rerender(); } });   // contractor names (shell/names.js)
  else try {
    const raw = JSON.parse(localStorage.getItem(LS) || 'null');
    if (raw && Array.isArray(raw.edits)) { applyEntries(raw.edits); market = raw.market || null; if (raw.ops) migrateOps(raw.ops); if (raw.site) Object.assign(site, SITE_DEFAULTS(), raw.site); if (raw.edits.length) msg = `Restored ${raw.edits.length} change${raw.edits.length === 1 ? '' : 's'} from your last visit.`; }
  } catch (e) { /* nothing saved */ }
  const isNew = PID && msg && /^New data center/.test(msg);
  E.recalc();
  baseline = num(V(C.total));
  refreshHeader();
  Shell.start(route, isNew ? 'setup' : 'dashboard');
  window.DCApp = { E, keyOf, SLUGS, SHEETS, V, C, brief };   // for the browser tests
  $('loading').remove();
  if (PID && msg && !/did not answer/.test(msg)) persist();
  if (msg) toast(msg, 9000);
})();
}
