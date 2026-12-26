/* Bidline Finance: the twelve finance modules and the full development model (devmodel.js) in one window. The server (finmodules.py, on devfinance.py) does every
   calculation; this page draws each module's inputs from the schema, sends them as they change and shows the results.
   Opened from a project (?pid=) the inputs are saved with the project; opened on its own they stay in this browser. */
'use strict';
const PID = new URLSearchParams(location.search).get('pid');
const $ = id => document.getElementById(id);
const { esc } = Shell;
const toast = (msg, ms = 4200, act = null) => Shell.toast(msg, ms, act && { label: act.label, run: act.fn });
const LS = 'bl.finance.inputs';
let MODS = [], BY = {}, inputs = {}, view = 'overview', last = {}, seq = 0, info = {}, bidTotal = 0;

/* ------------------------------------------------------------ number formats */
const isN = v => typeof v === 'number' && isFinite(v);
function fmt(v, f) {
  if (v === null || v === undefined) return '—';
  if (f === 'text' || typeof v === 'string') return String(v);
  if (!isN(v)) return '—';
  switch (f) {
    case '$': return (v < 0 ? '-$' : '$') + Math.abs(Math.round(v)).toLocaleString('en-US');
    case '$2': return (v < 0 ? '-$' : '$') + Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 });
    case '%': return (v * 100).toFixed(2) + '%';
    case 'x': return v.toFixed(2) + 'x';
    case 'yr': return v.toFixed(1) + ' years';
    case 'n1': return v.toLocaleString('en-US', { maximumFractionDigits: 1 });
    case 'n': return Math.abs(v) >= 100 ? Math.round(v).toLocaleString('en-US') : v.toLocaleString('en-US', { maximumFractionDigits: 2 });
    default: return String(v);
  }
}
const short = v => (Math.abs(v) >= 1e6 ? '$' + (v / 1e6).toFixed(1) + 'M' : Math.abs(v) >= 1e3 ? '$' + Math.round(v / 1e3) + 'K' : '$' + Math.round(v));

/* ------------------------------------------------------------ inputs: shown as the user types them (8 for 8%), kept as fractions */
const shown = (v, f) => (f === '%' ? +(v * 100).toFixed(6) : v);
function parseIn(t, f) {
  const s = String(t ?? '').replace(/[$,%\sx]/g, '');
  if (s === '') return null;
  const x = Number(s);
  if (!isFinite(x)) return null;
  return f === '%' ? x / 100 : x;
}
const valOf = (key, k) => { const own = (inputs[key] || {})[k]; return own !== undefined ? own : BY[key].inputs[k].default; };

/* ------------------------------------------------------------ saving */
let saveT = null;
function persist() {
  Shell.saving(true); clearTimeout(saveT);
  saveT = setTimeout(async () => {
    saveT = null;
    if (!PID) { try { localStorage.setItem(LS, JSON.stringify(inputs)); } catch (e) { /* private window */ } Shell.saving(false); return; }
    try {
      const r = await fetch(`/api/projects/${encodeURIComponent(PID)}/finance/state`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs }) });
      if (!r.ok) throw new Error(r.status);
      Shell.saving(false);
    } catch (e) { toast('The finance inputs could not be saved. Is Bidline still running?', 7000); }
  }, 500);
}
addEventListener('pagehide', () => {
  if (!saveT) return;
  clearTimeout(saveT);
  if (!PID) { try { localStorage.setItem(LS, JSON.stringify(inputs)); } catch (e) { /* private window */ } return; }
  fetch(`/api/projects/${encodeURIComponent(PID)}/finance/state`, { method: 'PUT', keepalive: true, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs }) });
});

/* ------------------------------------------------------------ navigation */
const GROUPS = ['Contractor', 'Development & investment', 'Debt', 'Risk', 'Sectors'];
function buildNav() {
  Shell.setNav([
    { title: 'Finance', items: [{ id: 'overview', label: 'All twelve modules', icon: 'dashboard' }] },
    ...GROUPS.map(g => ({ title: g, items: (g === 'Development & investment' ? [{ id: 'devmodel', label: 'Development model (monthly)', icon: 'cash' }] : [])
      .concat(MODS.filter(m => m.group === g).map(m => ({ id: m.key, label: m.title, icon: m.icon }))) })),
    { title: 'Bidline', items: [PID ? { id: 'project', label: 'Back to the project', icon: 'home', href: `/#p/${encodeURIComponent(PID)}` } : null,
      { id: 'library', label: 'Knowledge library', icon: 'docs', href: '/#knowledge' }].filter(Boolean) },
  ]);
}
function route(id) {
  if (id === 'devmodel') { view = 'devmodel'; Shell.setTitle('Development model (monthly)', 'Costs, loan, taxes, sale, waterfall and risk, month by month'); $('bidtag').textContent = ''; $('bidsub').textContent = ''; DevModel.render(); window.scrollTo(0, 0); return; }
  if (id === 'overview' || !BY[id]) { view = 'overview'; Shell.setTitle('Finance', PID ? info.name || '' : 'Twelve finance modules'); $('bidtag').textContent = ''; $('bidsub').textContent = ''; overview(); return; }
  view = id; Shell.setTitle(BY[id].title, BY[id].blurb); renderModule(id); window.scrollTo(0, 0);
}

/* ------------------------------------------------------------ the overview: one card per module with its headline */
async function overview() {
  const el = Shell.screen('overview');
  const dev = k => `<a class="fm-card" href="#devmodel" data-mod="devmodel"><span class="gr">Development & investment</span><h3>Development model (monthly)</h3><p>The full month-by-month model: costs, construction loan, property and income taxes, sale, waterfall, stress tests and Monte Carlo.</p>${!k ? '<b class="muted">…</b>' : k.error ? `<span class="err">${esc(k.error)}</span>` : `<b>${esc(fmt(k.value, k.fmt))}</b><small>${esc(k.label)}</small>`}</a>`;
  const cards = h => dev(last.devHead) + MODS.map(m => {
    const k = h && h[m.key];
    const big = !k ? '<b class="muted">…</b>' : k.error ? `<span class="err">${esc(k.error)}</span>` : `<b class="${k.tone === 'bad' ? 'bad' : k.tone === 'good' ? 'good' : ''}">${esc(fmt(k.value, k.fmt))}</b><small>${esc(k.label)}</small>`;
    return `<a class="fm-card" href="#${m.key}" data-mod="${m.key}"><span class="gr">${esc(m.group)}</span><h3>${esc(m.title)}</h3><p>${esc(m.blurb)}</p>${big}</a>`;
  }).join('');
  el.innerHTML = Shell.head('Finance', `Twelve calculators for bidding, building, financing and selling, and the full monthly development model. Each one starts from an example${PID ? ' and saves your inputs with this project' : ' and keeps your inputs in this browser'}; open one to change its numbers. The rates in the examples are illustrative, not market terms.`) +
    `<div class="fm-cards" id="fmCards">${cards(last.overview)}</div>`;
  const my = ++seq;
  try {
    const [r, dh] = await Promise.all([fetch('/api/finance/overview', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs }) }), DevModel.headline()]);
    const h = await r.json();
    if (my !== seq || view !== 'overview') return;
    last.overview = h; last.devHead = dh;
    $('fmCards').innerHTML = cards(h);
  } catch (e) { toast('Bidline is not answering: the numbers could not be worked out.', 7000); }
}

/* ------------------------------------------------------------ one module */
function field(key, k, spec) {
  const id = `in-${key}-${k}`, v = valOf(key, k), own = (inputs[key] || {})[k] !== undefined;
  const unit = { '%': ' (%)', x: ' (x)' }[spec.fmt] || '';
  const help = spec.help ? `<small>${esc(spec.help)}</small>` : '';
  const ctl = spec.fmt === 'select'
    ? `<select id="${id}" data-k="${esc(k)}">${spec.options.map(([o, l]) => `<option value="${esc(o)}"${o === v ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`
    : `<input id="${id}" data-k="${esc(k)}" type="text" inputmode="decimal" value="${esc(shown(v, spec.fmt))}">`;
  return `<div class="sh-field${own ? ' key' : ''}"><label for="${id}">${esc(spec.label + unit)}</label>${ctl}${help}</div>`;
}
function renderModule(key) {
  const m = BY[key], el = Shell.screen('mod');
  const nm = m.ref_names || {};
  const refs = (m.refs || []).map(r => `<li><a href="/#knowledge/r/${encodeURIComponent(r)}" target="_blank" rel="noopener" title="${esc(r)}">${esc(nm[r] || r)}</a></li>`).join('');
  el.innerHTML = Shell.head(m.title, esc(m.blurb), `<button type="button" class="sh-btn ghost" id="btnReset">Reset to the example</button>`) +
    `<div class="grid g-5-7" style="margin-top:16px"><div>` +
    Shell.card('Inputs', `<div class="sh-form" id="fmForm">${(m.order || Object.keys(m.inputs)).map(k => field(key, k, m.inputs[k])).join('')}</div>`, { sub: 'Percentages as percent (8 for 8%). A highlighted box is one you changed.' }) +
    Shell.card('Methods', `<ul class="ql fm-refs">${refs}</ul><p class="note" style="margin:10px 0 0">The knowledge library records behind this screen: formulas, worked tests and the books they come from.</p>`) +
    `</div><div id="fmOut"><p class="muted">Working…</p></div></div>`;
  el.querySelectorAll('#fmForm [data-k]').forEach(c => {
    const k = c.dataset.k, spec = m.inputs[k];
    const on = () => {
      let v;
      if (spec.fmt === 'select') v = c.value;
      else { v = parseIn(c.value, spec.fmt); if (v === null) { c.setAttribute('aria-invalid', 'true'); return; } c.removeAttribute('aria-invalid'); }
      inputs[key] = inputs[key] || {};
      if (v === spec.default) delete inputs[key][k]; else inputs[key][k] = v;
      c.closest('.sh-field').classList.toggle('key', inputs[key][k] !== undefined);
      persist(); compute(key);
    };
    c.addEventListener(spec.fmt === 'select' ? 'change' : 'input', on);
  });
  $('btnReset').addEventListener('click', () => {
    const before = inputs[key];
    delete inputs[key]; persist(); renderModule(key);
    toast(`${m.title} is back to the example.`, 8000, before ? { label: 'Undo', fn: () => { inputs[key] = before; persist(); renderModule(key); } } : null);
  });
  if (last[key]) show(key, last[key]);
  compute(key);
}
let compT = null;
function compute(key) {
  clearTimeout(compT);
  compT = setTimeout(async () => {
    const my = ++seq;
    let r, d;
    try { r = await fetch(`/api/finance/run/${encodeURIComponent(key)}`, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ inputs: inputs[key] || {} }) }); d = await r.json(); }
    catch (e) { d = { error: 'Bidline is not answering.' }; r = { ok: false }; }
    if (my !== seq || view !== key) return;
    if (!r.ok) { const o = $('fmOut'); if (o) o.querySelector('.fm-err') ? o.querySelector('.fm-err').textContent = d.error || 'These inputs do not work.' : o.insertAdjacentHTML('afterbegin', `<div class="fm-err" role="alert">${esc(d.error || 'These inputs do not work.')}</div>`); return; }
    last[key] = d; show(key, d);
  }, 180);
}
const COLORS = ['#2563EB', '#EB6834', '#16A34A', '#9333EA'];
function chartHTML(c) {
  if (!c) return '';
  const yfmt = c.yfmt === 'n' ? (v => Math.round(v).toLocaleString('en-US')) : short;
  const body = c.type === 'line'
    ? Shell.lineChart(c.labels, c.series.map((s, i) => ({ name: s.name, values: s.values, color: COLORS[i % COLORS.length], dash: i > 0 })), { yfmt, label: c.title })
    : Shell.columnChart(c.labels.map((l, i) => ({ label: l, value: c.series[0].values[i], color: c.series[0].values[i] < 0 ? '#DC2626' : '#2563EB' })), { yfmt, vfmt: yfmt, label: c.title });
  return Shell.card(c.title, body);
}
function tableHTML(t) {
  const cols = t.cols.map(([l, f]) => ({ label: l, cls: f === 'text' ? '' : 'n' }));
  const rows = t.rows.map((r, i) => ({ cls: /^total|^minimum acceptable|^total development/i.test(String(r[0])) && i === t.rows.length - 1 ? 'tot' : '', cells: r.map((v, j) => esc(fmt(v, t.cols[j] ? t.cols[j][1] : 'text'))) }));
  return Shell.card(t.title, Shell.table(cols, rows, { maxh: t.rows.length > 14 ? '460px' : '' }), { cls: 'flush' });
}
function show(key, d) {
  const o = $('fmOut'); if (!o) return;
  const k = d.kpis.map(x => ({ label: x.label, value: fmt(x.value, x.fmt), sub: x.sub || '', cls: x.tone || '' }));
  o.innerHTML = Shell.kpis(k) + (d.notes && d.notes.length ? Shell.card('What it says', `<div class="fm-notes">${d.notes.map(n => `<p>${esc(n)}</p>`).join('')}</div>`) : '') +
    chartHTML(d.chart) + d.tables.map(tableHTML).join('');
  const hero = d.kpis.find(x => x.tone === 'hero') || d.kpis[0];
  $('bidtag').textContent = fmt(hero.value, hero.fmt); $('bidsub').textContent = hero.label;
}

/* ------------------------------------------------------------ export and files */
function csvOf(key) {
  const d = last[key]; if (!d) return '';
  const q = v => { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const out = [[BY[key].title], [], ['Inputs'], ...Object.entries(BY[key].inputs).map(([k, s]) => [s.label, d.inputs[k]]), [], ['Results'], ...d.kpis.map(x => [x.label, x.value])];
  for (const t of d.tables) out.push([], [t.title], t.cols.map(c => c[0]), ...t.rows);
  return out.map(r => r.map(q).join(',')).join('\r\n');
}
const fileBase = () => (PID && info.name ? info.name.replace(/[^\w\- ]+/g, ' ').trim().slice(0, 50) + ' - ' : '');
function exportItems() {
  const mod = BY[view];
  return [
    { h: 'This module' },
    ...(view === 'devmodel' ? [DevModel.exportItem()] : [
    { icon: 'xls', label: mod ? `${mod.title} (CSV)` : 'Open a module first', sub: 'Inputs, results and every table, for Excel', disabled: !mod || !last[view], why: 'Open a module to export it.',
      action: () => Shell.saveBlob(`${fileBase()}${mod.title}.csv`, new Blob([csvOf(view)], { type: 'text/csv' })) }]),
    { h: 'All modules' },
    { icon: 'download', label: 'Save the inputs (JSON)', sub: 'Every module\'s changed inputs, to keep or move to another computer',
      action: () => Shell.saveBlob(`${fileBase()}finance inputs.json`, new Blob([JSON.stringify({ bidline_finance: 1, inputs }, null, 1)], { type: 'application/json' })) },
  ];
}
function moreItems() {
  return [
    { icon: 'upload', label: 'Load saved inputs…', sub: 'Replaces the inputs of every module in the file', action: () => $('fileIn').click() },
    { icon: 'reset', label: 'Reset every module to the examples', action: () => {
      const before = inputs; inputs = {}; persist(); route(view);
      toast('Every module is back to its example.', 9000, { label: 'Undo', fn: () => { inputs = before; persist(); route(view); } });
    } },
    { sep: true }, { icon: 'home', label: 'All projects', href: '/' },
  ];
}
$('fileIn').addEventListener('change', async e => {
  const f = e.target.files[0]; e.target.value = ''; if (!f) return;
  try {
    const d = JSON.parse(await f.text());
    if (!d || d.bidline_finance !== 1 || typeof d.inputs !== 'object') throw new Error('not ours');
    inputs = {};
    for (const [key, vals] of Object.entries(d.inputs)) if (BY[key] && vals && typeof vals === 'object')
      inputs[key] = Object.fromEntries(Object.entries(vals).filter(([k, v]) => BY[key].inputs[k] && (isN(v) || typeof v === 'string')));
    if (d.inputs.devmodel && typeof d.inputs.devmodel === 'object') inputs.devmodel = d.inputs.devmodel;   // checked by the server when it runs
    persist(); route(view); toast(`Loaded ${f.name}.`);
  } catch (err) { toast('That file is not a set of Bidline finance inputs. Nothing changed.', 7000); }
});

/* ------------------------------------------------------------ start */
(async () => {
  try {
    const r = await fetch('/api/finance/modules');
    MODS = (await r.json()).modules; BY = Object.fromEntries(MODS.map(m => [m.key, m]));
    if (PID) {
      const p = await fetch(`/api/projects/${encodeURIComponent(PID)}/finance`);
      if (!p.ok) throw new Error('project');
      const d = await p.json(); info = d.info || {}; bidTotal = +d.bid_total || 0;
      inputs = (d.state && d.state.inputs) || {};
      $('projname').textContent = info.name || 'Project'; $('projsub').textContent = 'Finance';
    } else {
      try { inputs = JSON.parse(localStorage.getItem(LS) || '{}') || {}; } catch (e) { inputs = {}; }
    }
  } catch (e) { $('loading').textContent = 'Finance could not start: is Bidline running?'; return; }
  buildNav();
  Shell.menu($('btnExport'), $('exportMenu'), exportItems);
  Shell.menu($('btnMore'), $('moreMenu'), moreItems);
  Shell.start(route, 'overview');
  $('loading').remove();
  window.BidFinance = { get inputs() { return inputs; }, get last() { return last; }, fmt };   // for the browser test
})();
