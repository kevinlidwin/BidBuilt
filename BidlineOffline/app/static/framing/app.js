{
'use strict';
/* FrameOps — the framing subcontractor's window in Bidline (/framing/?pid=<project>). One Bidline project is one framing bid:
   its scope and quantities, the estimate (a crew's lump-sum quote or unit rates, materials with waste, equipment, delivery,
   supervision, contingency and overhead) priced at four gross-margin scenarios, and the proposal. Around it, the business:
   the bid register (every framing project in Bidline), the crew bench with certificate and vetting checks, the side-business
   and full-time financial models, pricing settings and the company / compliance checklist, shared by every framing bid and
   kept on this computer. The price of the selected scenario is the project's price for Bidline's proposals, bid forms,
   billing and QuickBooks. The pricing rule is the same as framing.py's (the server re-prices saved bids with it). */
const PID = new URLSearchParams(location.search).get('pid');
const $ = id => document.getElementById(id);
const { esc, money, money2, mmoney } = Shell;
const toast = (msg, ms = 4200, act = null) => Shell.toast(msg, ms, act && { label: act.label, run: act.fn });
let OPT = {
  markets: [['North / Central NJ', 1], ['NYC five boroughs', 1.12], ['North NJ / NYC fringe', 1.06], ['South / West NJ', 0.98]],
  systems: ['Wood framing', 'Light-gauge metal framing', 'Mixed wood + metal'], bases: ['Labor and materials', 'Labor only'],
  methods: ['Crew quote (hired crew)', 'Unit rates'], statuses: ['Estimating', 'Submitted', 'Negotiation', 'Awarded', 'Lost', 'On hold'],
  scenarios: ['Aggressive', 'Competitive', 'Target', 'Premium'],
};
const SOURCES = ['GC referral', 'Lumber yard / supplier', 'Other sub referral', 'Job posting (Indeed etc.)', 'Facebook / Craigslist', 'Vo-tech / trade school', 'Job-site walk', 'Other'];
const TRADES = ['Wood', 'Metal', 'Wood + metal'];
const ENTITIES = ['LLC', 'Corporation', 'Sole proprietor', 'Individual (no entity)'];
const CREW_ST = ['Prospect', 'Vetting', 'Approved', 'Inactive'];
const OPEN = ['Estimating', 'Submitted', 'Negotiation', 'On hold'];
let info = {}, company = {}, biz = null, est = null, prop = null, reg = null, view = 'setup';

/* ------------------------------------------------------------ numbers */
const n = v => { const x = typeof v === 'number' ? v : parseFloat(String(v ?? '').replace(/[$,%\s]/g, '')); return isFinite(x) ? x : 0; };
const parseNum = v => { const t = String(v ?? '').replace(/[$,%\s]/g, ''); if (t === '') return 0; const x = Number(t); return isFinite(x) ? x : null; };
const pc = (v, d = 1) => (isFinite(v) ? Number(v).toFixed(d) + '%' : '—');
const qty = v => Math.round(n(v)).toLocaleString('en-US');
const today = () => new Date(new Date().toDateString());
const coiDays = d => { if (!d) return null; const t = new Date(d + 'T00:00:00'); return isNaN(t) ? null : Math.round((t - today()) / 864e5); };

/* ------------------------------------------------------------ the pricing rule (framing.py's price()) */
const factor = m => { const f = OPT.markets.find(x => x[0] === m); return f ? n(f[1]) : 1; };
function calc(e = est) {
  const m = factor(e.market), waste = 1 + n(e.waste) / 100, cx = 1 + n(e.complexity) / 100;
  const unit = (n(e.wood) * n(e.woodLabor) + n(e.metal) * n(e.metalLabor) + n(e.wall) * n(e.wallLabor) + n(e.sheath) * n(e.sheathLabor) + n(e.open) * n(e.openingLabor)) * m * cx;
  const crew = String(e.laborMethod || '').startsWith('Crew');
  const labor = crew ? n(e.crewQuote) : unit;
  const burden = labor * (crew ? n(e.crewIns) : n(e.burden)) / 100;
  const material = e.basis === 'Labor only' ? 0 : (n(e.wood) * n(e.woodMat) + n(e.metal) * n(e.metalMat) + n(e.sheath) * n(e.sheathMat) + n(e.open) * n(e.openingMat)) * waste * m;
  const equipment = n(e.equipment), delivery = n(e.delivery), supervision = n(e.supervision), other = n(e.otherDirect);
  const direct = labor + burden + material + equipment + delivery + supervision + other;
  const contingency = direct * n(e.contingency) / 100, overhead = (direct + contingency) * n(e.overhead) / 100, cost = direct + contingency + overhead;
  const M = biz.settings.margins, min = n(biz.settings.minimum);
  const scenarios = OPT.scenarios.map(s => { const mg = n(M[s]), price = mg < 100 ? cost / (1 - mg / 100) : 0; return { name: s, margin: mg, price, gp: price - cost, low: mg < min }; });
  const sel = scenarios.find(s => s.name === e.selected) || scenarios[1];
  const unitCheck = unit * (1 + n(e.burden) / 100);
  return { m, unit, crew, labor, burden, material, equipment, delivery, supervision, other, direct, contingency, overhead, cost, scenarios, sel, unitCheck,
    gap: crew && unitCheck > 0 && n(e.crewQuote) > 0 ? n(e.crewQuote) / unitCheck - 1 : null };
}
const crewOf = id => (biz.crews || []).find(c => String(c.id) === String(id));
function crewFlags(c) {
  const f = [];
  for (const [k, lab] of [['gl', 'GL'], ['wc', 'WC']]) { const d = coiDays(c[k]); if (d === null) f.push(`No ${lab} COI`); else if (d < 0) f.push(`${lab} expired`); else if (d <= 30) f.push(`${lab} expires in ${d}d`); }
  if (c.w9 !== 'Yes') f.push('No W-9');
  if (c.agree !== 'Yes') f.push('No sub agreement');
  if (c.entity === 'Individual (no entity)') f.push('Classification review');
  return f;
}
const coiAlert = c => { const a = coiDays(c.gl), b = coiDays(c.wc); return c.status !== 'Inactive' && ((a !== null && a <= 30) || (b !== null && b <= 30)); };

// the schedule of values: each cost line carries its share of contingency, overhead and margin, so the lines add to the price
function sovLines(r = calc()) {
  const price = Math.round(r.sel.price * 100) / 100, f = r.direct > 0 ? r.sel.price / r.direct : 0, c = crewOf(est.crewId);
  const parts = [['LAB', r.crew ? `Framing labor${c ? ' — ' + c.name : ''} (crew quote with insurance)` : 'Framing labor (unit rates with payroll burden)', r.labor + r.burden],
    ['MAT', 'Framing materials, with waste', r.material], ['EQP', 'Equipment and rentals', r.equipment], ['DEL', 'Delivery and freight', r.delivery],
    ['SUP', 'Supervision and field overhead', r.supervision], ['ODC', 'Other direct costs', r.other]].filter(x => Math.abs(x[2]) >= 0.005);
  const out = parts.map(([code, name, a]) => ({ code, name, amount: Math.round(a * f * 100) / 100 }));
  if (out.length) { const d = price - out.reduce((s, x) => s + x.amount, 0); out[out.length - 1].amount = Math.round((out[out.length - 1].amount + d) * 100) / 100; }
  return out;
}
const splitList = t => String(t || '').split(/\n|;\s*/).map(x => x.trim().replace(/\.$/, '')).filter(Boolean).map(x => x[0].toUpperCase() + x.slice(1));
const QTY = [['wood', 'wood framing', 'SF'], ['metal', 'light-gauge metal framing', 'SF'], ['wall', 'wall framing', 'LF'], ['sheath', 'sheathing', 'SF'], ['open', 'door and window openings', 'EA']];
function scopeText() {
  const q = QTY.filter(([k]) => n(est[k]) > 0).map(([k, d, u]) => `${qty(est[k])} ${u} of ${d}`);
  return `${est.type} for ${info.name || 'the project'}${info.location ? ' at ' + info.location : ''}, ${String(est.basis || '').toLowerCase()}${q.length ? ': ' + q.join(', ') : ''}`
    + `${n(est.floors) > 1 ? `, over ${qty(est.floors)} floors` : ''}.${est.notes ? ' ' + est.notes.trim() : ''}`;
}
function summary() {
  const r = calc(), c = crewOf(est.crewId);
  return { project: info.name, client: est.client, location: info.location, market: est.market, factor: r.m, type: est.type, basis: est.basis, method: est.laborMethod,
    crew: c ? c.name : '', status: est.status, due: est.due, floors: n(est.floors), selected: r.sel.name, margin: r.sel.margin, price: r.sel.price, cost: r.cost, gp: r.sel.gp,
    direct: r.direct, labor: r.labor, burden: r.burden, material: r.material, equipment: r.equipment, delivery: r.delivery, supervision: r.supervision, other: r.other,
    contingency: r.contingency, overhead: r.overhead, scenarios: r.scenarios.map(s => ({ name: s.name, margin: s.margin, price: s.price, gp: s.gp })),
    quantities: QTY.filter(([k]) => n(est[k]) > 0).map(([k, d, u]) => ({ desc: d[0].toUpperCase() + d.slice(1), qty: n(est[k]), unit: u })),
    lines: sovLines(r), scope: scopeText(), inclusions: splitList(prop.inclusions), exclusions: splitList(prop.exclusions), clarifications: prop.clarifications || '',
    schedule: prop.schedule || '', terms: prop.terms || '', valid: n(prop.valid), prepared: prop.prepared || '', number: prop.number || '', notes: est.notes || '', winProb: n(est.winProb) };
}

/* ------------------------------------------------------------ saving */
let saveT = null, saving = null, bizT = null, bizSaving = null;
function saveNow(leaving) {   // leaving: the page is going away, so the request must outlive it (keepalive)
  clearTimeout(saveT); saveT = null;
  if (!PID) return Promise.resolve();
  const body = { est, proposal: prop, total: calc().sel.price, summary: summary() };
  saving = fetch(`/api/projects/${encodeURIComponent(PID)}/framing/state`, { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    .then(r => { if (!r.ok) throw new Error(r.status); reg = null; }).catch(() => toast('Could not save to Bidline. Is it still running?'))
    .finally(() => { saving = null; if (!saveT && !bizT) Shell.saving(false); });
  return saving;
}
function saveBiz(leaving) {
  clearTimeout(bizT); bizT = null;
  const { settings, rates, proposal, crews, side, full, checklist } = biz;
  bizSaving = fetch('/api/framing/business', { method: 'PUT', keepalive: !!leaving, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ settings, rates, proposal, crews, side, full, checklist }) })
    .then(r => { if (!r.ok) throw new Error(r.status); reg = null; }).catch(() => toast('Could not save the FrameOps settings. Is Bidline still running?'))
    .finally(() => { bizSaving = null; if (!saveT && !bizT) Shell.saving(false); });
  return bizSaving;
}
const persist = () => { Shell.saving(true); clearTimeout(saveT); saveT = setTimeout(saveNow, 600); };
const persistBiz = () => { Shell.saving(true); clearTimeout(bizT); bizT = setTimeout(saveBiz, 600); };
const flushPersist = () => Promise.all([saveT ? saveNow() : saving || null, bizT ? saveBiz() : bizSaving || null]);
// the window closing or the page changing within the save delay: send what is waiting, with keepalive so it arrives
addEventListener('pagehide', () => { if (PID && saveT) saveNow(true); if (bizT) saveBiz(true); });

/* ------------------------------------------------------------ header, navigation */
function refreshHeader() {
  const r = calc();
  $('bidtag').textContent = money(r.sel.price);
  $('bidsub').textContent = `${r.sel.name} · ${pc(r.sel.margin)} margin · cost ${money(r.cost)}`;
  $('projname').textContent = info.name || 'Framing bid';
  $('projsub').textContent = ['FrameOps', est.client].filter(Boolean).join(' · ');
  $('projline').textContent = [est.type, est.basis, est.status].filter(Boolean).join(' · ');
}
const SCREENS = {
  setup: { title: 'Project & scope', icon: 'setup' }, estimate: { title: 'Estimate', icon: 'estimate' }, proposal: { title: 'Proposal', icon: 'docs' },
  dashboard: { title: 'Business dashboard', icon: 'dashboard' }, register: { title: 'Bid register', icon: 'bids' }, crews: { title: 'Crews & sourcing', icon: 'procure' },
  finance: { title: 'Financial model', icon: 'cash' }, settings: { title: 'Rates & settings', icon: 'review' },
};
const PAGES = [['parties', 'Contractor names', 'company'], ['overview', 'Plans & uploads', 'plan'], ['docs', 'Documents', 'docs'], ['legend', 'Legend & abbreviations', 'legend'], ['review', 'Review', 'review'], ['scope', 'Scope sheets', 'scope'],
  ['takeoff', 'Takeoff', 'takeoff'], ['structural', 'Structural quantities', 'walls'], ['tradebid', 'Trade windows', 'bids'], ['level', 'Trade bid leveling', 'bids'], ['rfis', 'RFI drafts', 'rfis'], ['forecast', 'Forecast', 'forecast'], ['client', 'Client package', 'bill'], ['bill', 'Proposals & billing', 'bill']];
function buildNav() {
  const it = id => ({ id, label: SCREENS[id].title, icon: SCREENS[id].icon });
  const alerts = (biz.crews || []).filter(coiAlert).length;
  Shell.setNav([   // arranged by the standard modules (A to H), the same in every model's window
    { title: 'This bid', items: ['setup', 'estimate', 'proposal'].map(it) },
    { title: 'FrameOps business', items: ['dashboard', 'register', Object.assign(it('crews'), alerts ? { count: alerts, warn: true } : {}), 'finance', 'settings'].map(x => (typeof x === 'string' ? it(x) : x)) },
    Shell.controlsNav(PID),
    PID ? { title: 'Project', items: PAGES.map(([t, l, i]) => ({ id: 'page/' + t, label: l, icon: i })) } : null,
  ], 'framing');
}
function route(id) {
  const i = id.indexOf('/'), base = i < 0 ? id : id.slice(0, i), arg = i < 0 ? '' : id.slice(i + 1), tab = arg.split('/')[0];
  if (base === 'ctl' && Shell.controlsRoute(id, PID, flushPersist)) { view = id; return; }   // project controls, in this window
  if (base === 'page' && PID && PAGES.some(p => p[0] === tab)) {
    view = id; Shell.setTitle(PAGES.find(p => p[0] === tab)[1]);
    flushPersist().then(() => Shell.showFrame(`/?embed=1#p/${encodeURIComponent(PID)}/${arg}`));
    return;
  }
  if (!(base in SCREENS)) { Shell.go('setup'); return; }
  view = base; Shell.setTitle(SCREENS[base].title); rerender(); window.scrollTo(0, 0);
}
function rerender() {
  if (view.startsWith('page/')) return;
  const el = Shell.screen(view), a = document.activeElement, id = a && a.id, sel = a && 'selectionStart' in a ? [a.selectionStart, a.selectionEnd] : null;
  RENDER[view](el);
  if (id) { const f = document.getElementById(id); if (f && el.contains(f)) { f.focus(); try { if (sel && f.setSelectionRange) f.setSelectionRange(sel[0], sel[1]); } catch (e) { /* not a text field */ } } }
}

/* ------------------------------------------------------------ form fields: data-o names the record, data-f the field */
function tgt(o) { return { est, prop, margins: biz.settings.margins, settings: biz.settings, rates: biz.rates, bprop: biz.proposal, side: biz.side, full: biz.full }[o] || null; }
function fld(o, k, label, opt = {}) {
  const obj = tgt(o), v = obj ? obj[k] : '', t = opt.type || 'number', id = `f-${o}-${k}`;
  const cls = `sh-field${opt.wide ? ' wide' : ''}${opt.key ? ' key' : ''}`, help = opt.help ? `<small>${esc(opt.help)}</small>` : '';
  let ctl;
  if (t === 'select') ctl = `<select id="${id}" data-o="${o}" data-f="${k}" data-t="text">${opt.options.map(x => { const [val, lab] = Array.isArray(x) ? x : [x, x]; return `<option value="${esc(val)}"${String(val) === String(v ?? '') ? ' selected' : ''}>${esc(lab)}</option>`; }).join('')}</select>`;
  else if (t === 'textarea') ctl = `<textarea id="${id}" data-o="${o}" data-f="${k}" data-t="text" rows="${opt.rows || 3}">${esc(v ?? '')}</textarea>`;
  else ctl = `<input id="${id}" data-o="${o}" data-f="${k}" data-t="${t === 'number' ? 'number' : 'text'}" type="${t === 'date' ? 'date' : 'text'}"${t === 'number' ? ' inputmode="decimal"' : ''} value="${esc(v ?? '')}"${opt.ph ? ` placeholder="${esc(opt.ph)}"` : ''}>`;
  return `<div class="${cls}"><label for="${id}">${esc(label)}</label>${ctl}${help}</div>`;
}
const calcF = (label, value, help) => `<div class="sh-field"><span>${esc(label)}</span><div class="calc">${esc(value)}</div>${help ? `<small>${esc(help)}</small>` : ''}</div>`;
const form = (...f) => `<div class="sh-form">${f.join('')}</div>`;
const grid = (cls, ...c) => `<div class="grid ${cls}" style="margin-top:16px">${c.join('')}</div>`;
const tableHTML = (cols, rows, o) => Shell.table(cols.map(c => (typeof c === 'string' ? { label: c } : c)), rows, o);

/* ------------------------------------------------------------ the screens */
const RENDER = {};
RENDER.setup = el => {
  const r = calc();
  el.innerHTML = Shell.head('Project & scope', 'The bid\'s GC, market and scope quantities. Validate every quantity against the drawings: the estimate prices what is entered here, it does not take it off.') +
    grid('g-7-5',
      Shell.card('Project', form(calcF('Project', info.name || '—', 'The Bidline project; rename it on Plans & uploads.'), fld('est', 'client', 'GC / client', { type: 'text', ph: 'General contractor' }),
        fld('est', 'market', 'Location / market', { type: 'select', options: OPT.markets.map(([m, f]) => [m, `${m} (× ${n(f).toFixed(2)})`]), help: 'Scales labor and materials.' }),
        fld('est', 'due', 'Bid due', { type: 'date' }), fld('est', 'type', 'Framing system', { type: 'select', options: OPT.systems }),
        fld('est', 'basis', 'Contract basis', { type: 'select', options: OPT.bases, help: 'Labor only drops the materials.' }),
        fld('est', 'status', 'Status', { type: 'select', options: OPT.statuses }), fld('est', 'winProb', 'Target win probability (%)', { help: 'For the weighted pipeline.' }))) +
      Shell.card('Where this bid stands', Shell.kpis([{ label: `${r.sel.name} price`, value: money(r.sel.price), sub: `${pc(r.sel.margin)} gross margin`, cls: 'hero' },
        { label: 'Estimated cost', value: money(r.cost) }, { label: 'Weighted value', value: money(r.sel.price * n(est.winProb) / 100), sub: `at ${pc(n(est.winProb), 0)} to win` }]) +
        `<p class="note" style="margin:10px 0 0">Price it on <a href="#estimate">Estimate</a>; write the proposal on <a href="#proposal">Proposal</a>. The register of every framing bid is on <a href="#register">Bid register</a>.</p>`)) +
    Shell.card('Quantities and factors', form(fld('est', 'wood', 'Wood framing area (SF)'), fld('est', 'metal', 'Metal framing area (SF)'), fld('est', 'wall', 'Wall framing (LF)'),
      fld('est', 'sheath', 'Sheathing (SF)'), fld('est', 'open', 'Doors / openings (EA)'), fld('est', 'floors', 'Floors / levels'),
      fld('est', 'waste', 'Waste factor (%)', { help: 'On materials.' }), fld('est', 'complexity', 'Complexity factor (%)', { help: 'On unit-rate labor.' }),
      fld('est', 'notes', 'Scope notes and assumptions', { type: 'textarea', wide: true, rows: 3 })), { sub: 'Square feet of framed area, linear feet of wall, sheathing area and openings, as taken off the drawings.' }) +
    Shell.card('Bid discipline', `<ul class="ql">${['Lock a written crew quote (or unit rates) before you submit; mark up the crew, don\'t guess it.', 'Price labor-only and labor-plus-material separately.',
      'Confirm drawings, addenda, inclusions, exclusions, access, lifts, hoisting, layout, protection and schedule.', 'Do not treat the estimate as a takeoff check: validate quantities and scope.',
      'Set minimum margin and cash requirements before award.', 'Use written change orders for scope growth and concealed conditions.'].map(t => `<li>${esc(t)}</li>`).join('')}</ul>`);
};

RENDER.estimate = el => {
  const r = calc(), c = crewOf(est.crewId), flags = c ? crewFlags(c) : [];
  const crews = (biz.crews || []).filter(x => x.status !== 'Inactive' || String(x.id) === String(est.crewId));
  const crewOpts = [['', '— Unassigned —']].concat(crews.map(x => [String(x.id), `${x.name} · ${x.status}${crewFlags(x).length ? ' · ' + crewFlags(x).length + ' open item' + (crewFlags(x).length === 1 ? '' : 's') : ''}`]));
  const cards = r.scenarios.map(s => `<button type="button" class="scn${s.name === r.sel.name ? ' on' : ''}${s.low ? ' low' : ''}" data-scn="${esc(s.name)}" aria-pressed="${s.name === r.sel.name}">
      <span class="nm">${esc(s.name)} <span class="pill${s.low ? ' bad' : ''}">${pc(s.margin)} GM</span></span><b>${money(s.price)}</b><small>Gross profit ${money(s.gp)}${s.low ? ' · below your minimum' : ''}</small></button>`).join('');
  const rows = [['Labor', r.crew ? `Crew lump-sum quote${c ? ' — ' + c.name : ''}` : 'Unit rates × market × complexity', r.labor], ['Burden', r.crew ? `Insurance audit at ${pc(n(est.crewIns))}` : `Payroll burden at ${pc(n(est.burden))}`, r.burden],
    ['Materials', est.basis === 'Labor only' ? 'Labor-only bid' : `With ${pc(n(est.waste), 0)} waste, × ${r.m.toFixed(2)} market`, r.material], ['Equipment / rentals', '', r.equipment], ['Delivery / freight', '', r.delivery],
    ['Supervision / field overhead', '', r.supervision], ['Other direct costs', '', r.other], ['Direct cost', '', r.direct, 'sub'], ['Contingency', pc(n(est.contingency)), r.contingency],
    ['Overhead allocation', pc(n(est.overhead)), r.overhead], ['Total estimated cost', '', r.cost, 'tot'], [`Price — ${r.sel.name}`, `${pc(r.sel.margin)} gross margin`, r.sel.price, 'tot'], ['Gross profit', '', r.sel.gp]];
  const gap = r.gap;
  const warn = [];
  if (r.crew && !(n(est.crewQuote) > 0)) warn.push('Enter the crew\'s lump-sum quote, or switch the labor method to unit rates.');
  if (gap !== null && Math.abs(gap) > 0.2) warn.push(`The crew's quote is ${pc(Math.abs(gap) * 100, 0)} ${gap > 0 ? 'above' : 'below'} the unit-rate cross-check (${money(r.unitCheck)}): recheck the scope with the crew.`);
  if (r.sel.low) warn.push(`The ${r.sel.name} margin is below your ${pc(n(biz.settings.minimum))} minimum.`);
  if (c && flags.length) warn.push(`${c.name}: ${flags.join(', ')}.`);
  el.innerHTML = Shell.head('Estimate', 'Labor from the crew\'s quote (unit rates become a cross-check) or from unit rates with payroll burden; materials with waste and the market factor; then contingency, overhead and four margin scenarios. Pick the scenario you will bid.') +
    `<div class="scns">${cards}</div>` + (warn.length ? `<div class="sh-warn">${warn.map(w => `<p>${esc(w)}</p>`).join('')}</div>` : '') +
    grid('g-5-7',
      `<div>` + Shell.card('Labor', form(fld('est', 'laborMethod', 'Labor pricing method', { type: 'select', options: OPT.methods, wide: true }),
        fld('est', 'crewId', 'Assigned crew', { type: 'select', options: crewOpts, wide: true, help: 'From the crew bench; approved crews only on site.' }),
        r.crew ? fld('est', 'crewQuote', 'Crew lump-sum labor quote ($)', { key: true }) : '', r.crew ? fld('est', 'crewIns', 'Insurance audit / GL on crew cost (%)', { help: 'What your carriers may charge at audit on sub payments.' }) : '',
        fld('est', 'woodLabor', 'Wood labor ($/SF)'), fld('est', 'metalLabor', 'Metal labor ($/SF)'), fld('est', 'wallLabor', 'Wall labor ($/LF)'), fld('est', 'sheathLabor', 'Sheathing labor ($/SF)'),
        fld('est', 'openingLabor', 'Opening labor ($/EA)'), fld('est', 'burden', 'Payroll burden on unit-rate labor (%)')),
        { sub: r.crew ? 'The crew carries its own payroll and comp, so its price replaces unit-rate labor and burden; the unit rates check it.' : 'Unit rates × quantities × market × complexity, plus payroll burden.' }) +
      Shell.card('Materials and other costs', form(fld('est', 'woodMat', 'Wood material ($/SF)'), fld('est', 'metalMat', 'Metal material ($/SF)'), fld('est', 'sheathMat', 'Sheathing material ($/SF)'),
        fld('est', 'openingMat', 'Opening material ($/EA)'), fld('est', 'equipment', 'Equipment / rentals ($)'), fld('est', 'delivery', 'Delivery / freight ($)'), fld('est', 'supervision', 'Supervision / field overhead ($)'),
        fld('est', 'otherDirect', 'Other direct costs ($)'), fld('est', 'contingency', 'Contingency (%)'), fld('est', 'overhead', 'General overhead allocation (%)'))) + `</div>`,
      `<div>` + Shell.card('Cost build-up', tableHTML(['Line', 'Basis', { label: 'Amount', cls: 'n' }], rows.map(([a, b, v, cls]) => ({ cls: cls || '', cells: [esc(a), esc(b), esc(money(v))] })))
        , { cls: 'flush' }) +
      Shell.card('Cross-check', Shell.kpis([{ label: 'Unit-rate labor with burden', value: money(r.unitCheck) }, { label: 'Crew quote vs the cross-check', value: gap === null ? '—' : (gap >= 0 ? '+' : '') + pc(gap * 100, 0), cls: gap !== null && Math.abs(gap) > 0.2 ? 'bad' : '' },
        { label: 'Price per SF framed', value: n(est.wood) + n(est.metal) > 0 ? money2(r.sel.price / (n(est.wood) + n(est.metal))) : '—' }])) +
      Shell.card('Schedule of values', tableHTML(['Code', 'Line', { label: 'Amount', cls: 'n' }], sovLines(r).map(x => ({ cells: [esc(x.code), esc(x.name), esc(money2(x.amount))] }))),
        { cls: 'flush', sub: 'What Bidline bills from: each cost line carries its share of contingency, overhead and margin.' }) + `</div>`);
  el.querySelectorAll('[data-scn]').forEach(b => b.addEventListener('click', () => { est.selected = b.dataset.scn; persist(); refreshHeader(); rerender(); }));
};

function proposalHTML() {
  const s = summary(), co = company || {}, date = new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  const li = a => a.map(t => `<li>${esc(t)}</li>`).join('');
  return `<div class="prop"><div class="ph"><div><b>${esc(co.name || 'Your company')}</b><span>${esc([co.street, [co.city, co.state, co.zip].filter(Boolean).join(', ')].filter(Boolean).join(' · '))}</span></div>
    <div class="pr"><span>Proposal ${esc(prop.number || 'draft')}</span><span>${esc(date)}</span><span>Valid ${esc(String(n(prop.valid) || 30))} days</span></div></div>
    <p><b>To:</b> ${esc(est.client || 'General contractor')}<br><b>Project:</b> ${esc(info.name || '')}${info.location ? ', ' + esc(info.location) : ''}</p>
    <div class="pp"><span>Lump-sum price for the scope below</span><b>${money(s.price)}</b></div>
    <h4>Scope</h4><p>${esc(s.scope)}</p>
    ${s.quantities.length ? `<table class="pq"><tbody>${s.quantities.map(q => `<tr><td>${esc(q.desc)}</td><td class="n">${qty(q.qty)} ${esc(q.unit)}</td></tr>`).join('')}</tbody></table>` : ''}
    <div class="g2c"><div><h4>Inclusions</h4><ul>${li(s.inclusions)}</ul></div><div><h4>Exclusions</h4><ul>${li(s.exclusions)}</ul></div></div>
    <h4>Clarifications</h4><p>${esc(s.clarifications)}</p>
    <h4>Schedule and payment</h4><p>${esc(s.schedule)}. ${esc(s.terms)}.</p>
    <div class="sig"><div><span>Submitted by</span><b>${esc(prop.prepared || co.contact || '')}</b><small>${esc(co.name || '')}</small></div><div><span>Accepted by</span><b>&nbsp;</b><small>${esc(est.client || 'General contractor')} · date</small></div></div></div>`;
}
RENDER.proposal = el => {
  el.innerHTML = Shell.head('Proposal', 'The proposal to the GC for the selected scenario. The wording starts from your defaults on Rates & settings; edit it here for this bid. Bidline\'s bid package, bid form and proposal letter PDFs use the same scope, inclusions and exclusions.',
    `<div style="display:flex;gap:8px;flex-wrap:wrap"><button class="sh-btn" type="button" id="pPdf">Proposal letter (PDF)</button><button class="sh-btn primary" type="button" id="pPkg">Bid submission package (PDF)</button></div>`) +
    grid('g-5-7', Shell.card('Proposal details', form(fld('prop', 'number', 'Proposal number', { type: 'text', ph: 'FO-2027-001' }), fld('prop', 'prepared', 'Prepared by', { type: 'text' }),
        fld('prop', 'valid', 'Valid for (days)'), fld('prop', 'terms', 'Payment terms', { type: 'text', wide: true }), fld('prop', 'schedule', 'Schedule / duration', { type: 'text', wide: true }),
        fld('prop', 'inclusions', 'Inclusions (one per line or separated by ;)', { type: 'textarea', wide: true, rows: 4 }), fld('prop', 'exclusions', 'Exclusions', { type: 'textarea', wide: true, rows: 5 }),
        fld('prop', 'clarifications', 'Clarifications / assumptions', { type: 'textarea', wide: true, rows: 4 })), { sub: `Price: ${calc().sel.name} scenario, ${money(calc().sel.price)}. Change it on Estimate.` }),
      Shell.card('Preview', proposalHTML(), { sub: 'Your company comes from the company profile on Proposals & billing.' }));
  el.querySelector('#pPdf').addEventListener('click', () => serverFile('billing/proposal.pdf', `${fileBase()} - proposal.pdf`));
  el.querySelector('#pPkg').addEventListener('click', () => serverFile('billing/bid_package.pdf', `${fileBase()} - bid package.pdf`));
};

async function loadReg(force) {
  if (reg && !force) return reg;
  await flushPersist();
  const r = await fetch('/api/framing/register');
  reg = r.ok ? await r.json() : [];
  if (view === 'dashboard' || view === 'register') rerender();
  return reg;
}
function regKpis(R) {
  const open = R.filter(x => OPEN.includes(x.status)), crews = biz.crews || [];
  return [{ label: 'Framing bids', value: String(R.length), sub: `${open.length} open` }, { label: 'Total bid value', value: mmoney(R.reduce((s, x) => s + x.price, 0)) },
    { label: 'Weighted pipeline', value: mmoney(open.reduce((s, x) => s + x.price * x.winProb, 0)), cls: 'hero', sub: 'open bids × win probability' },
    { label: 'Estimated gross profit', value: mmoney(R.reduce((s, x) => s + x.gp, 0)) }, { label: 'Awarded value', value: mmoney(R.filter(x => x.status === 'Awarded').reduce((s, x) => s + x.price, 0)) },
    { label: 'Approved crews', value: String(crews.filter(c => c.status === 'Approved').length), sub: `${crews.filter(c => c.status === 'Vetting').length} in vetting` },
    { label: 'COI alerts', value: String(crews.filter(coiAlert).length), sub: 'expired or within 30 days', cls: crews.some(coiAlert) ? 'bad' : '' }];
}
const regRow = (x, edit) => ({ cls: x.id === PID ? 'tot' : '', cells: [`<a href="/framing/?pid=${encodeURIComponent(x.id)}#estimate">${esc(x.name || 'Untitled')}</a>${x.id === PID ? ' <span class="pill blue">this bid</span>' : ''}`,
  esc(x.client || '—'), esc(x.market || ''), esc([x.type, x.basis].filter(Boolean).join(' · ')), esc(x.crew || '—'), esc(x.due || '—'),
  edit ? `<select class="cin" data-reg="${esc(x.id)}" aria-label="Status of ${esc(x.name)}">${OPT.statuses.map(s => `<option${s === x.status ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>` : `<span class="pill">${esc(x.status)}</span>`,
  esc(x.selected), esc(money(x.price)), esc(pc(x.winProb * 100, 0)), esc(OPEN.includes(x.status) ? money(x.price * x.winProb) : '—')], tdcls: ['', '', '', '', '', '', '', '', 'n', 'n', 'n'] });
const REG_COLS = ['Project', 'GC / client', 'Market', 'System · basis', 'Crew', 'Due', 'Status', 'Scenario', { label: 'Bid price', cls: 'n' }, { label: 'Win', cls: 'n' }, { label: 'Weighted', cls: 'n' }];
RENDER.dashboard = el => {
  if (!reg) { el.innerHTML = Shell.head('Business dashboard', 'Loading the register…'); loadReg(); return; }
  el.innerHTML = Shell.head('Business dashboard', 'You own the estimate, the GC relationship and the cash; vetted crews you hire per job do the installation. Keep the day job until backlog and collections prove the model.') +
    Shell.kpis(regKpis(reg)) +
    Shell.card('Recent bids', tableHTML(REG_COLS, reg.slice().sort((a, b) => String(b.saved).localeCompare(String(a.saved))).slice(0, 8).map(x => regRow(x, false)), { empty: 'No framing bids yet.' }), { cls: 'flush' }) +
    grid('g2', Shell.card('Operating playbook', tableHTML(['Stage', 'Operating rule'], [
      ['Find crews', 'Build a bench of 3–5 framing crews that run as their own businesses (LLC/corp, own GL + workers\' comp, own tools). Test each on a small job before a big one.'],
      ['Win work', 'Bid evenings/weekends to 5–10 GCs. Get a firm crew price before you submit so your number is backed by a real quote.'],
      ['Run jobs', 'Owner-side controls: weekly site check or photo report, % complete billing, crew paid against approved progress, lien waivers every draw.'],
      ['Controls', 'No crew on site without signed sub agreement, current COIs naming you, scope matched to your GC contract, and a change-order process.'],
      ['Scale', 'Add a lead foreman/super before taking more concurrent jobs than you can visit; quit the day job only on a cash-backed backlog.']].map(([a, b]) => ({ cells: [`<b>${esc(a)}</b>`, esc(b)] }))), { cls: 'flush' }),
      Shell.card('Compliance', `<p style="margin:0 0 8px"><span class="pill ${biz.checklist.every(Boolean) ? 'good' : 'warn'}">${biz.checklist.filter(Boolean).length} of ${biz.checklist.length} done</span></p>` +
        `<ul class="ql">${(biz.checklist_items || []).map((t, i) => biz.checklist[i] ? '' : `<li>${esc(t)}</li>`).join('')}</ul><p class="note">Tick items off on <a href="#settings">Rates & settings</a>.</p>`)) +
    `<p class="note">Starter assumptions are editable placeholders, not verified supplier quotes, union or prevailing-wage rates, or legal or tax advice. Validate each bid against the plans, local labor rules, insurance and supplier pricing.</p>`;
};
let regFilter = 'All', regQ = '';
RENDER.register = el => {
  if (!reg) { el.innerHTML = Shell.head('Bid register', 'Loading…'); loadReg(); return; }
  const q = regQ.trim().toLowerCase(), list = reg.filter(x => (regFilter === 'All' || x.status === regFilter) && (!q || `${x.name} ${x.client} ${x.market} ${x.crew}`.toLowerCase().includes(q)));
  el.innerHTML = Shell.head('Bid register', 'Every framing bid in Bidline, with its status, the scenario you bid, the price and the chance of winning. Change a status here; open a bid to price it.',
    `<div style="display:flex;gap:8px;flex-wrap:wrap"><select id="regF" class="sh-search" aria-label="Filter by status"><option>All</option>${OPT.statuses.map(s => `<option${s === regFilter ? ' selected' : ''}>${esc(s)}</option>`).join('')}</select>
     <input class="sh-search" id="regQ" type="search" placeholder="Find a bid, GC or crew" value="${esc(regQ)}" aria-label="Find a bid"><button class="sh-btn" type="button" id="regCsv">Download CSV</button>
     <a class="sh-btn primary" href="/">New framing bid</a></div>`) +
    Shell.kpis(regKpis(reg)) + Shell.card('', tableHTML(REG_COLS, list.map(x => regRow(x, true)), { empty: 'No bid matches.', maxh: 'calc(100vh - 330px)' }), { cls: 'flush' });
  el.querySelector('#regF').addEventListener('change', e => { regFilter = e.target.value; rerender(); });
  const qi = el.querySelector('#regQ');
  qi.addEventListener('input', () => { regQ = qi.value; const p = qi.selectionStart; rerender(); const x = $('regQ'); x.focus(); x.setSelectionRange(p, p); });
  el.querySelector('#regCsv').addEventListener('click', () => {
    const rows = [['Project', 'GC / client', 'Market', 'Framing system', 'Contract basis', 'Crew', 'Bid due', 'Status', 'Scenario', 'Bid price', 'Win probability', 'Weighted value']].concat(reg.map(x =>
      [x.name, x.client, x.market, x.type, x.basis, x.crew, x.due, x.status, x.selected, x.price.toFixed(2), x.winProb.toFixed(2), OPEN.includes(x.status) ? (x.price * x.winProb).toFixed(2) : '0']));
    Shell.saveBlob('FrameOps bid register.csv', new Blob([rows.map(r => r.map(v => /[",\n]/.test(String(v ?? '')) ? `"${String(v).replace(/"/g, '""')}"` : String(v ?? '')).join(',')).join('\r\n')], { type: 'text/csv' }));
  });
};
async function regStatus(id, status) {
  if (id === PID) { est.status = status; persist(); refreshHeader(); }
  else {
    const r = await fetch(`/api/projects/${encodeURIComponent(id)}/framing/status`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ status }) });
    if (!r.ok) { toast('That bid could not be updated.'); return; }
  }
  const x = (reg || []).find(y => y.id === id); if (x) x.status = status;
  toast(`Status set to ${status}.`); rerender();
}

RENDER.crews = el => {
  const order = { Approved: 0, Vetting: 1, Prospect: 2, Inactive: 3 };
  const arr = [...(biz.crews || [])].sort((a, b) => (order[a.status] ?? 9) - (order[b.status] ?? 9) || n(b.rating) - n(a.rating));
  const rows = arr.map(c => { const f = crewFlags(c); return { cells: [`<b>${esc(c.name)}</b><br><span class="muted">${esc([c.lead, c.contact].filter(Boolean).join(' · '))}</span><br><small class="muted">Found via ${esc(c.source || '—')} · ${n(c.jobs)} jobs · ★${n(c.rating) || '—'}</small>`,
    `${esc(c.trade || '')}<br><span class="muted">${n(c.size) || '—'} people · ${esc(c.entity || '')}</span>`, [n(c.day) ? money(n(c.day)) + '/day' : '', n(c.wood) ? money2(n(c.wood)) + '/SF wood' : '', n(c.metal) ? money2(n(c.metal)) + '/SF metal' : ''].filter(Boolean).map(esc).join('<br>') || '—',
    `GL ${esc(c.gl || '—')}<br>WC ${esc(c.wc || '—')}`, `<span class="pill${c.status === 'Approved' ? ' good' : c.status === 'Inactive' ? '' : ' blue'}">${esc(c.status || '')}</span>`,
    f.length ? f.map(x => `<span class="${/expired|No |Classification/.test(x) ? 'bad' : 'muted'}">${esc(x)}</span>`).join('<br>') : '<span class="good">Clear</span>',
    `<button class="sh-btn sm" type="button" data-edit="${esc(String(c.id))}">Edit</button> <button class="sh-btn sm ghost danger" type="button" data-del="${esc(String(c.id))}">Delete</button>`] }; });
  const all = biz.crews || [];
  el.innerHTML = Shell.head('Crews & sourcing', 'Framing crews that run as their own businesses, vetted before they go on site: certificates of insurance naming you, a W-9, a signed sub agreement and references.',
    `<button class="sh-btn primary" type="button" id="crewAdd">Add a crew</button>`) +
    Shell.kpis([{ label: 'Approved', value: String(all.filter(c => c.status === 'Approved').length), cls: 'hero' }, { label: 'In vetting', value: String(all.filter(c => c.status === 'Vetting').length) },
      { label: 'Prospects', value: String(all.filter(c => c.status === 'Prospect').length) }, { label: 'COI alerts', value: String(all.filter(coiAlert).length), cls: all.some(coiAlert) ? 'bad' : '' }]) +
    Shell.card('Crew bench', tableHTML(['Crew', 'Trade / size', 'Pricing', 'COIs', 'Status', 'Open items', ''], rows, { empty: 'No crews yet. Add your first prospect.' }), { cls: 'flush' }) +
    grid('g2', Shell.card('Where to find crews', tableHTML(['Channel', 'How to work it'], [
      ['GCs you bid to', 'Ask the superintendent which framing crews they liked but who were too small to hold a direct contract. Highest-quality leads.'],
      ['Lumber yards & metal-stud suppliers', 'Counter staff and outside sales know who buys framing material every week and pays on time.'],
      ['Other trades', 'Drywall, roofing and window installers work beside framers and know who is reliable.'],
      ['Job postings', 'Post "framing subcontractor crews wanted — NJ/NYC, steady GC work" and ask for COI + references up front.'],
      ['Facebook groups / Craigslist', 'Local contractor groups surface crews looking for work; screen hard on paperwork.'],
      ['County vo-tech / trade programs', 'Better for growing your own laborers later than for a turnkey crew.'],
      ['Job-site walks', 'Framing crews on active residential/light-commercial sites; leave a card with the lead.']].map(([a, b]) => ({ cells: [`<b>${esc(a)}</b>`, esc(b)] }))), { cls: 'flush' }),
      Shell.card('Vetting steps before "Approved"', `<ol class="ql">${['Entity + W-9; crew runs as its own business (own tools, own other clients, sets own methods).',
        'GL and workers\' comp COIs from their agent, naming you (and the GC as required) as additional insured.', 'Two GC/builder references; look at a current job in person.',
        'Signed sub agreement: scope, price, pay terms tied to your GC pay, lien waivers, safety, back-charges.', 'Small test job before a large one.'].map(t => `<li>${esc(t)}</li>`).join('')}</ol>
        <p class="note">NJ uses a strict "ABC" test for whether a worker is an employee. An individual with no business of their own, paid by the day and directed by you, is likely your employee — needing payroll and your own workers' comp. Have a CPA or attorney confirm before paying anyone as a 1099.</p>`));
  el.querySelector('#crewAdd').addEventListener('click', () => editCrew(null));
  el.querySelectorAll('[data-edit]').forEach(b => b.addEventListener('click', () => editCrew(b.dataset.edit)));
  el.querySelectorAll('[data-del]').forEach(b => b.addEventListener('click', async () => {
    const c = crewOf(b.dataset.del); if (!c) return;
    if (!(await Shell.modal({ title: `Delete ${c.name}?`, body: '<p>The crew comes off the bench. Bids that named it keep their price.</p>', ok: 'Delete', danger: true }))) return;
    biz.crews = biz.crews.filter(x => String(x.id) !== String(c.id)); persistBiz(); buildNav(); rerender();
  }));
};
async function editCrew(id) {
  const c0 = id ? crewOf(id) : null, c = Object.assign({ id: Date.now(), name: '', lead: '', contact: '', source: SOURCES[0], trade: TRADES[0], size: 4, entity: ENTITIES[0], day: 0, wood: 0, metal: 0, gl: '', wc: '', w9: 'No', agree: 'No', rating: 3, status: 'Prospect', jobs: 0, notes: '' }, c0 || {});
  const inp = (k, label, t = 'text', opts) => `<div class="sh-field${k === 'notes' || k === 'name' ? ' wide' : ''}"><label for="cr-${k}">${esc(label)}</label>${opts ? `<select id="cr-${k}">${opts.map(o => `<option${o === c[k] ? ' selected' : ''}>${esc(o)}</option>`).join('')}</select>`
    : t === 'area' ? `<textarea id="cr-${k}" rows="2">${esc(c[k] || '')}</textarea>` : `<input id="cr-${k}" type="${t}" value="${esc(c[k] ?? '')}">`}</div>`;
  const body = `<div class="sh-form">${inp('name', 'Crew / company name')}${inp('lead', 'Crew lead')}${inp('contact', 'Phone / email')}${inp('source', 'Found via', 'text', SOURCES)}${inp('trade', 'Trade', 'text', TRADES)}
    ${inp('size', 'Crew size', 'number')}${inp('entity', 'Entity type', 'text', ENTITIES)}${inp('day', 'Day rate ($)', 'number')}${inp('wood', 'Wood labor ($/SF)', 'number')}${inp('metal', 'Metal labor ($/SF)', 'number')}
    ${inp('gl', 'GL COI expires', 'date')}${inp('wc', 'WC COI expires', 'date')}${inp('w9', 'W-9 on file', 'text', ['No', 'Yes'])}${inp('agree', 'Signed sub agreement', 'text', ['No', 'Yes'])}
    ${inp('rating', 'Rating (1–5)', 'number')}${inp('status', 'Status', 'text', CREW_ST)}${inp('jobs', 'Jobs completed', 'number')}${inp('notes', 'Notes', 'area')}</div>`;
  let vals = null;
  const ok = await Shell.modal({ title: c0 ? `Edit ${c0.name}` : 'Add a crew', body, ok: 'Save crew', onOpen: box => {
    box.classList.add('wide');
    box.querySelector('[data-r="1"]').addEventListener('click', () => { vals = {}; box.querySelectorAll('[id^="cr-"]').forEach(x => { vals[x.id.slice(3)] = x.value; }); }, true);
  } });
  if (!ok || !vals) return;
  for (const k of ['size', 'day', 'wood', 'metal', 'rating', 'jobs']) vals[k] = n(vals[k]);
  if (!String(vals.name || '').trim()) { toast('Enter a crew name. Nothing was saved.'); return; }
  const cnew = Object.assign({}, c, vals, { id: c.id });
  if (cnew.status === 'Approved') {
    const f = crewFlags(cnew).filter(x => !/expires in/.test(x));
    if (f.length && !(await Shell.modal({ title: 'Approve with open items?', body: `<ul class="ql">${f.map(x => `<li>${esc(x)}</li>`).join('')}</ul>`, ok: 'Approve anyway' }))) return;
  }
  const i = biz.crews.findIndex(x => String(x.id) === String(cnew.id));
  if (i >= 0) biz.crews[i] = cnew; else biz.crews.push(cnew);
  persistBiz(); buildNav(); rerender();
  if (String(est.crewId) === String(cnew.id)) { refreshHeader(); persist(); }
  toast(`${cnew.name} saved.`);
}

function sideModel(s = biz.side) {
  const bids = n(s.bidsMo) * 12, win = n(s.win) / 100, avg = n(s.avg), gm = n(s.gm) / 100, fixed = n(s.fixed), draw = n(s.draw);
  const jobs = bids * win, rev = jobs * avg, gross = rev * gm, net = gross - fixed - draw, hrs = bids * n(s.hrsBid) + jobs * n(s.hrsJob);
  return { bids, jobs, rev, gross, net, hrs, wk: hrs / 50, perHr: hrs ? (net + draw) / hrs : 0, breakeven: avg * gm ? fixed / (avg * gm) : 0,
    cash: rev * (1 - gm) * Math.max(n(s.dso) - n(s.crewPay), 0) / 365 + rev * n(s.retain) / 100 * 0.35, use: n(s.crews) * n(s.capacity) ? rev / (n(s.crews) * n(s.capacity)) : 0 };
}
function fullModel(f = biz.full) {
  const rev = n(f.revenue), gm = n(f.gm) / 100, gross = rev * gm, cap = n(f.crews) * n(f.capacity);
  return { gross, op: gross - n(f.overhead) - n(f.owner), bids: Math.ceil(rev / Math.max(n(f.avg), 1) / Math.max(n(f.win) / 100, 0.01)), cap,
    wc: rev * (1 - gm) * n(f.dso) / 365 + rev * n(f.retain) / 100 * 0.35, use: cap ? rev / cap : 0 };
}
RENDER.finance = el => {
  const S = sideModel(), F = fullModel();
  const plan = (rows, heads) => tableHTML(heads, rows.map(r => ({ cells: r.map((x, i) => (i ? esc(x) : `<b>${esc(x)}</b>`)) })));
  el.innerHTML = Shell.head('Financial model', 'Year one as a side business while keeping the day job, and the full-time contractor it could become. Planning proxies, not cash forecasts: build a job-by-job 13-week cash forecast before hiring crews or taking large contracts.') +
    grid('g-5-7', Shell.card('Side business — assumptions', form(fld('side', 'bidsMo', 'Bids submitted per month'), fld('side', 'win', 'Bid win rate (%)'), fld('side', 'avg', 'Average job size ($)'),
        fld('side', 'gm', 'Gross margin (%)'), fld('side', 'fixed', 'Annual fixed costs ($)', { help: 'GL policy, any comp minimum premium, registrations, accounting, software, phone, vehicle.' }), fld('side', 'draw', 'Owner draw ($ / yr)'),
        fld('side', 'hrsBid', 'Your hours per bid'), fld('side', 'hrsJob', 'Your hours per job managed'), fld('side', 'dso', 'GC payment cycle (days)'), fld('side', 'crewPay', 'Crew pay terms (days)'),
        fld('side', 'retain', 'Retainage (%)'), fld('side', 'crews', 'Approved crews'), fld('side', 'capacity', 'Revenue capacity per crew per year ($)'))),
      Shell.card('Side business — year one', Shell.kpis([{ label: 'Jobs won per year', value: S.jobs.toFixed(1), sub: `${Math.round(S.bids)} bids` }, { label: 'Revenue', value: money(S.rev), cls: 'hero' },
        { label: 'Gross profit', value: money(S.gross) }, { label: 'Net after fixed costs & draw', value: money(S.net), cls: S.net >= 0 ? 'good' : 'bad', sub: 'pre-tax' },
        { label: 'Your time', value: `${Math.round(S.hrs).toLocaleString()} hrs`, sub: `${S.wk.toFixed(1)} a week over 50 weeks` }, { label: 'What your hours earn', value: money(S.perHr) + '/hr', cls: S.perHr >= 0 ? 'good' : 'bad', sub: '(net + draw) ÷ hours' },
        { label: 'Jobs to cover fixed costs', value: S.breakeven.toFixed(1) }, { label: 'Cash tied up', value: money(S.cash), sub: 'crew-pay gap + about a third of a year\'s retainage' },
        { label: 'Revenue vs crew capacity', value: pc(S.use * 100, 0), cls: S.use > 1 ? 'bad' : '' }]) +
        plan([['Months 0–6: set up & first wins', 'Insurance bound, 2 approved crews, 3–5 GCs inviting you to bid, first 1–2 small jobs paid in full', 'You (nights/weekends), outside CPA, insurance broker, FrameOps', 'Underpricing, unvetted crews, day-job conflict'],
          ['Months 6–18: repeatable', 'Repeat GC awards, gross margin holding on closed jobs, crew bench of 3–4', 'Lead foreman you trust to run site days; bookkeeper', 'Slow GC pay vs weekly crew pay, retainage, time on site'],
          ['18+ months: decide', 'Signed backlog covering 6+ months of your salary, positive cash after retainage', 'Go full-time or hire a project manager', 'Customer concentration, overexpansion, safety exposure']],
          ['Stage', 'Trigger to move on', 'People / systems', 'Key risk']))) +
    grid('g-5-7', Shell.card('Full-time contractor — assumptions', form(fld('full', 'revenue', 'Annual revenue target ($)'), fld('full', 'gm', 'Gross margin target (%)'), fld('full', 'overhead', 'Annual fixed overhead ($)'),
        fld('full', 'owner', 'Owner salary ($)'), fld('full', 'avg', 'Average project size ($)'), fld('full', 'win', 'Bid win rate (%)'), fld('full', 'dso', 'Average collection cycle (days)'),
        fld('full', 'retain', 'Retainage (%)'), fld('full', 'crews', 'Crews at launch'), fld('full', 'capacity', 'Revenue capacity per crew per year ($)'))),
      Shell.card('Full-time — startup to scale', Shell.kpis([{ label: 'Gross profit', value: money(F.gross) }, { label: 'Operating profit after salary & overhead', value: money(F.op), cls: F.op >= 0 ? 'good' : 'bad' },
        { label: 'Bids required per year', value: String(F.bids), cls: 'hero' }, { label: 'Crew revenue capacity', value: money(F.cap) }, { label: 'Working-capital exposure', value: money(F.wc), sub: 'indicative' },
        { label: 'Revenue target vs crew capacity', value: pc(F.use * 100, 0), cls: F.use > 1 ? 'bad' : '' }]) +
        plan([['0–12 months: validate', '1–2 crews; repeat GC demand; positive job cash flow', 'Owner-estimator, lead carpenter/foreman, bookkeeper, outside CPA/payroll, safety consultant', 'Underpricing, slow pay, scope gaps, worker classification'],
          ['12–24 months: systemize', 'Backlog supports 2–4 crews and field supervision', 'Dedicated superintendent, part-time estimator/admin, standardized job-cost codes', 'Quality drift, labor availability, retainage and working capital'],
          ['24–36 months: scale', 'Stable gross margin, reliable collections, diversified GC base', 'Estimator, operations lead, multiple foremen, controller/bookkeeping support', 'Overexpansion, safety exposure, customer concentration']],
          ['Stage', 'Scale trigger', 'People / systems', 'Key risk'])));
};

RENDER.settings = el => {
  el.innerHTML = Shell.head('Rates & settings', 'Shared by every framing bid on this computer. Margins re-price every saved bid; default rates and wording fill new bids. These defaults are planning placeholders: replace them with local quotes, payroll burden, union or prevailing-wage requirements and project productivity.') +
    grid('g2', Shell.card('Margin scenarios (gross margin on the price)', form(...OPT.scenarios.map(s => fld('margins', s, `${s} margin (%)`)), fld('settings', 'minimum', 'Minimum gross margin (%)', { key: true }),
        fld('settings', 'market', 'Default market for new bids', { type: 'select', options: OPT.markets.map(m => m[0]) }))),
      Shell.card('Company and compliance checklist', `<div class="chk">${(biz.checklist_items || []).map((t, i) => `<label><input type="checkbox" data-chk="${i}"${biz.checklist[i] ? ' checked' : ''}> <span>${esc(t)}</span></label>`).join('')}</div>
        <p class="note">NJ and NYC projects can have materially different wage, tax, registration, safety, insurance and public-works requirements. Have construction counsel, a CPA, an insurance broker and a payroll provider validate the setup before the first contract.</p>`)) +
    Shell.card('Default unit rates and costs for new bids', form(fld('rates', 'woodLabor', 'Wood labor ($/SF)'), fld('rates', 'metalLabor', 'Metal labor ($/SF)'), fld('rates', 'wallLabor', 'Wall labor ($/LF)'),
      fld('rates', 'sheathLabor', 'Sheathing labor ($/SF)'), fld('rates', 'openingLabor', 'Opening labor ($/EA)'), fld('rates', 'burden', 'Payroll burden (%)'), fld('rates', 'crewIns', 'Insurance audit on crew cost (%)'),
      fld('rates', 'woodMat', 'Wood material ($/SF)'), fld('rates', 'metalMat', 'Metal material ($/SF)'), fld('rates', 'sheathMat', 'Sheathing material ($/SF)'), fld('rates', 'openingMat', 'Opening material ($/EA)'),
      fld('rates', 'equipment', 'Equipment / rentals ($)'), fld('rates', 'delivery', 'Delivery / freight ($)'), fld('rates', 'supervision', 'Supervision ($)'), fld('rates', 'otherDirect', 'Other direct ($)'),
      fld('rates', 'waste', 'Waste (%)'), fld('rates', 'complexity', 'Complexity (%)'), fld('rates', 'contingency', 'Contingency (%)'), fld('rates', 'overhead', 'Overhead (%)'), fld('rates', 'winProb', 'Win probability (%)')),
      { sub: 'This bid keeps its own rates: change them on Estimate. Use “Reset this bid to the default rates” in More to bring new defaults into it.' }) +
    Shell.card('Default proposal wording', form(fld('bprop', 'prepared', 'Prepared by', { type: 'text' }), fld('bprop', 'valid', 'Valid for (days)'), fld('bprop', 'terms', 'Payment terms', { type: 'text', wide: true }),
      fld('bprop', 'schedule', 'Schedule / duration', { type: 'text', wide: true }), fld('bprop', 'inclusions', 'Inclusions', { type: 'textarea', wide: true, rows: 3 }),
      fld('bprop', 'exclusions', 'Exclusions', { type: 'textarea', wide: true, rows: 4 }), fld('bprop', 'clarifications', 'Clarifications', { type: 'textarea', wide: true, rows: 3 })));
};

/* ------------------------------------------------------------ changes */
$('content').addEventListener('change', e => {
  const t = e.target;
  if (t.dataset.reg) { regStatus(t.dataset.reg, t.value); return; }
  if (t.dataset.chk !== undefined) { biz.checklist[+t.dataset.chk] = t.checked; persistBiz(); return; }
  const o = t.dataset.o, k = t.dataset.f, obj = o && tgt(o);
  if (!obj || !k) return;
  let v = t.value;
  if (t.dataset.t === 'number') { v = parseNum(v); if (v === null) { toast('That entry is not a number. Nothing changed.'); rerender(); return; } }
  if (obj[k] === v) return;
  obj[k] = v;
  if (o === 'est' || o === 'prop') persist();
  else { persistBiz(); if (o === 'margins' || o === 'settings') persist(); }
  if (o === 'est' && k === 'laborMethod' && String(v).startsWith('Crew') && !(n(est.crewQuote) > 0)) toast('Enter the crew\'s lump-sum quote on this screen.');
  refreshHeader(); rerender();
});

/* ------------------------------------------------------------ export and more */
const fileBase = () => ((info.name || 'Framing bid').replace(/[^\w\- ]+/g, ' ').replace(/\s+/g, ' ').trim().slice(0, 60) || 'Framing bid');
async function serverFile(path, name) {
  if (!PID) { toast('Open FrameOps from a Bidline project to make its files.'); return; }
  toast('Making ' + name + '…', 20000);
  try { await flushPersist(); await Shell.download(`/api/projects/${encodeURIComponent(PID)}/${path}`, name); toast('Saved ' + name + '.', 5000); }
  catch (e) { toast(e.message, 9000); }
}
function brief() {
  const s = summary(), co = company || {};
  return { kind: 'Framing subcontract',
    project: { name: info.name || 'Framing bid', location: info.location || '', client: est.client || '', owner: est.client || '', preparedBy: co.name || '', start: null, finish: null, designer: '',
      date: new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' }) },
    total: s.price, totalLabel: 'Lump-sum framing price',
    metrics: [{ label: 'System', value: est.type }, { label: 'Basis', value: est.basis }, n(est.wood) + n(est.metal) > 0 ? { label: 'Framed area', value: `${qty(n(est.wood) + n(est.metal))} SF` } : null,
      n(est.wood) + n(est.metal) > 0 ? { label: 'Per SF framed', value: money2(s.price / (n(est.wood) + n(est.metal))) } : null, { label: 'Market', value: est.market }].filter(Boolean),
    description: s.scope, sections: s.lines.map(x => ({ name: x.name, amount: x.amount })),
    scope: { inclusions: s.inclusions, exclusions: s.exclusions, assumptions: splitList(s.clarifications) },
    allowances: [], alternates: [], schedule: [],
    team: { company: co.name || '', contact: [co.contact, co.title].filter(Boolean).join(', '), phone: co.phone || '', license: co.license || '' },
    validity: `Pricing is valid for ${n(prop.valid) || 30} days. ${prop.terms || ''}.`.replace(/\.\.$/, '.') };
}
async function buildDeck() {
  toast('Building the proposal deck…', 20000);
  try {
    await Shell.loadScript('/static/shell/lib/pptxgen.bundle.js');
    const blob = await BidDeck.proposal(brief()), name = `${fileBase()} - proposal.pptx`;
    Shell.saveBlob(name, blob); toast(`Saved ${name}.`, 6000);
  } catch (e) { toast('The PowerPoint could not be built: ' + e.message, 8000); }
}
function exportItems() {
  const need = !PID ? 'Open FrameOps from a Bidline project to make it.' : '';
  return [
    { h: 'Excel' }, { icon: 'xls', label: 'FrameOps workbook', sub: 'This estimate with live formulas, the bid register, the crews, both financial models and the checklist', action: () => serverFile('framing/export.xlsx', `${fileBase()} - FrameOps.xlsx`), disabled: !PID, why: need },
    { h: 'PDF' },
    { icon: 'pdf', label: 'Bid submission package', sub: 'Cover sheet, bid form, proposal letter and estimate summary in one PDF', action: () => serverFile('billing/bid_package.pdf', `${fileBase()} - bid package.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Bid form', action: () => serverFile('billing/bid_form.pdf', `${fileBase()} - bid form.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Proposal letter', action: () => serverFile('billing/proposal.pdf', `${fileBase()} - proposal.pdf`), disabled: !PID, why: need },
    { icon: 'pdf', label: 'Client estimate summary', action: () => serverFile('billing/estimate.pdf', `${fileBase()} - estimate summary.pdf`), disabled: !PID, why: need },
    { h: 'PowerPoint' }, { icon: 'ppt', label: 'Client proposal deck', sub: 'Project, price, schedule of values, scope, exclusions', action: () => buildDeck() },
    { h: 'QuickBooks' },
    { icon: 'qb', label: 'Customer and products (QuickBooks Online)', sub: 'Two CSV files to import before the first invoice', action: async () => { await serverFile('qb/customers.csv', 'customers.csv'); await serverFile('qb/items.csv', 'products and services.csv'); }, disabled: !PID, why: need },
    { icon: 'qb', label: 'Invoices (QuickBooks Online)', sub: 'One invoice per pay application, net of retainage (CSV)', action: () => serverFile('qb/invoices.csv', `${fileBase()} - QBO invoices.csv`), disabled: !PID, why: need },
    { icon: 'qb', label: 'QuickBooks Desktop file', sub: 'Customer, items, the estimate and the invoices in one IIF import', action: () => serverFile('qb/quickbooks.iif', `${fileBase()} - QuickBooks Desktop.iif`), disabled: !PID, why: need },
    { icon: 'qb', label: 'Pay applications…', sub: 'Make a pay application or pick which ones to export, on Proposals & billing', action: () => Shell.go('page/bill'), disabled: !PID, why: need },
  ];
}
const RATE_KEYS = Object.keys({ woodLabor: 0, metalLabor: 0, wallLabor: 0, sheathLabor: 0, openingLabor: 0, burden: 0, woodMat: 0, metalMat: 0, sheathMat: 0, openingMat: 0, equipment: 0, delivery: 0,
  supervision: 0, otherDirect: 0, overhead: 0, contingency: 0, waste: 0, complexity: 0, winProb: 0, crewIns: 0 });
function moreItems() {
  return [
    { icon: 'reset', label: 'Reset this bid to the default rates', sub: 'Unit rates, costs and percentages from Rates & settings; quantities and the crew quote stay', action: () => {
      const before = Object.fromEntries(RATE_KEYS.map(k => [k, est[k]]));
      for (const k of RATE_KEYS) est[k] = biz.rates[k];
      persist(); refreshHeader(); rerender();
      toast('This bid now uses the default rates.', 9000, { label: 'Undo', fn: () => { Object.assign(est, before); persist(); refreshHeader(); rerender(); } });
    } },
    { icon: 'download', label: 'Download a FrameOps backup (JSON)', sub: 'Settings, crews, financial models and checklist', action: () => {
      const { settings, rates, proposal, crews, side, full, checklist } = biz;
      Shell.saveBlob('frameops-backup.json', new Blob([JSON.stringify({ settings, rates, proposal, crews, side, full, checklist, exported: new Date().toISOString() }, null, 1)], { type: 'application/json' }));
    } },
    { icon: 'upload', label: 'Restore a FrameOps backup…', sub: 'Replaces the settings, crews, models and checklist', action: () => $('fileIn').click() },
    { sep: true }, { icon: 'home', label: 'All projects', href: '/' },
  ];
}
$('fileIn').addEventListener('change', async e => {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  try {
    const d = JSON.parse(await f.text());
    if (!d || typeof d !== 'object' || !(d.settings || d.crews)) throw new Error('not a backup');
    for (const k of ['settings', 'rates', 'proposal', 'side', 'full']) if (d[k] && typeof d[k] === 'object') Object.assign(biz[k], d[k]);
    if (Array.isArray(d.crews)) biz.crews = d.crews;
    if (Array.isArray(d.checklist)) biz.checklist = biz.checklist.map((x, i) => !!d.checklist[i]);
    await saveBiz(); persist(); buildNav(); refreshHeader(); rerender();
    toast(`Restored ${f.name}: ${biz.crews.length} crew${biz.crews.length === 1 ? '' : 's'}.`, 7000);
  } catch (err) { toast('That file is not a FrameOps backup. Nothing changed.', 7000); }
});

/* ------------------------------------------------------------ start */
(async () => {
  let isNew = false;
  try {
    if (!PID) throw new Error('no project');
    const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/framing`);
    if (!r.ok) throw new Error(r.status);
    const d = await r.json();
    info = d.info || {}; company = d.company || {}; biz = d.business; if (d.options) OPT = Object.assign(OPT, d.options);
    const st = d.state || {};
    isNew = !st.est;
    est = Object.assign({ client: d.client || '', market: biz.settings.market || OPT.markets[0][0], due: '', type: OPT.systems[0], basis: OPT.bases[0], laborMethod: OPT.methods[0], crewId: '', crewQuote: 0,
      wood: 0, metal: 0, wall: 0, sheath: 0, open: 0, floors: 1, notes: '', status: 'Estimating', selected: 'Competitive' }, biz.rates, st.est || {});
    prop = Object.assign({ number: '' }, biz.proposal, st.proposal || {});
  } catch (e) {
    $('loading').textContent = 'FrameOps opens from a Bidline project: create a "Framing subcontract (FrameOps)" project on the start screen.';
    return;
  }
  buildNav();
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  refreshHeader();
  Shell.start(route, isNew ? 'setup' : 'estimate');
  window.FrameOps = { calc, summary, sovLines, crewFlags, get est() { return est; }, get biz() { return biz; } };   // for the browser tests
  if (window.BidNames) BidNames.watch(PID, v => {   // contractor names changed elsewhere: the GC it bids to, your company
    const r = v.resolved || {}; let ch = false;
    if (typeof r['gc.name'] === 'string' && r['gc.name'] !== (est.client || '')) { est.client = r['gc.name']; ch = true; }
    for (const f of ['name', 'contact', 'title', 'phone', 'email', 'license']) if ((company[f] || '') !== (r['company.' + f] || '')) { company[f] = r['company.' + f] || ''; ch = true; }
    if (ch) { refreshHeader(); rerender(); }
  });
  $('loading').remove();
  if (isNew) { persist(); toast('New framing bid: enter the GC and the scope quantities here, then price it on Estimate.', 8000); }
})();
}
