/* Bidline Finance: the full monthly development model, with property and income taxes, stress tests and a Monte Carlo.
   The server (devmodel.py on devfinance.py) does every calculation. Loaded after app.js and shares its state: the
   changed inputs live in inputs.devmodel and are saved with the other modules' inputs (persist). */
'use strict';
const DevModel = (() => {
  const K = 'devmodel';
  let S = null, F = {}, res = null, mc = null, mcStale = false, mcBusy = false, mySeq = 0, tm = null;
  const own = () => inputs[K] || {};
  const isOwn = k => own()[k] !== undefined;
  const val = k => (isOwn(k) ? own()[k] : F[k].default);
  const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const p6 = v => +(+v).toFixed(6);
  const listTxt = (v, f) => (v || []).map(x => (f === 'ramp' ? p6(x * 100) : p6(x))).join(', ');
  const domId = k => 'dm-' + k.replace(/\./g, '-');
  const pc = v => (isN(v) ? fmt(v, '%') : '—');
  const money = v => fmt(v, '$');
  const sh = v => (v < 0 ? '-' : '') + short(Math.abs(v));
  const H = { 'Content-Type': 'application/json' };

  async function load() {
    if (S) return;
    const r = await fetch('/api/devmodel/schema');
    if (!r.ok) throw new Error('schema');
    S = await r.json();
    F = Object.fromEntries(S.groups.flatMap(g => g.fields).map(f => [f.key, f]));
  }

  /* ------------------------------------------------------------ inputs */
  function set(k, v) {
    inputs[K] = inputs[K] || {};
    if (same(v, F[k].default)) delete inputs[K][k]; else inputs[K][k] = v;
    if (!Object.keys(inputs[K]).length) delete inputs[K];
    const el = document.querySelector(`#dmForm [data-f="${k}"]`);
    if (el) el.classList.toggle('key', isOwn(k));
    persist(); mcStale = !!mc; run();
  }
  function tiersHTML(v) {
    return `<table class="dm-tiers"><thead><tr><th>Hurdle (%)</th><th>LP share (%)</th><th></th></tr></thead><tbody>${v.map((t, i) =>
      `<tr><td><input type="text" inputmode="decimal" data-ti="${i}" data-tp="hurdle" aria-label="Tier ${i + 1} hurdle" value="${p6(t.hurdle * 100)}"></td>` +
      `<td><input type="text" inputmode="decimal" data-ti="${i}" data-tp="lp_share" aria-label="Tier ${i + 1} LP share" value="${p6(t.lp_share * 100)}"></td>` +
      `<td>${v.length > 1 ? `<button type="button" class="sh-btn ghost sm" data-tdel="${i}" aria-label="Remove tier ${i + 1}">Remove</button>` : ''}</td></tr>`).join('')}</tbody></table>` +
      (v.length < 5 ? `<button type="button" class="sh-btn ghost sm" id="dmTierAdd">Add a tier</button>` : '');
  }
  function fieldHTML(f) {
    const id = domId(f.key), v = val(f.key);
    const unit = { '%': ' (%)', x: ' (x)' }[f.fmt] || '';
    let ctl, wide = false, extra = '';
    if (f.fmt === 'bool') ctl = `<select id="${id}" data-k="${f.key}"><option value="1"${v ? ' selected' : ''}>Yes</option><option value="0"${v ? '' : ' selected'}>No</option></select>`;
    else if (f.fmt === 'select') ctl = `<select id="${id}" data-k="${f.key}">${f.options.map(([o, l]) => `<option value="${esc(o)}"${o === v ? ' selected' : ''}>${esc(l)}</option>`).join('')}</select>`;
    else if (f.fmt === 'curve' || f.fmt === 'ramp') {
      wide = true;
      ctl = `<input id="${id}" data-k="${f.key}" type="text" value="${esc(listTxt(v, f.fmt))}">`;
      if (f.fmt === 'curve') extra = `<small id="dmCurveSum"></small><span class="dm-inline">Spread as an S-curve over <input type="text" inputmode="numeric" id="dmCurveN" aria-label="Construction months" value="${v.length}"> months <button type="button" class="sh-btn ghost sm" id="dmCurveMake">Spread</button></span>`;
    } else if (f.fmt === 'tiers') { wide = true; ctl = `<div id="dmTiers">${tiersHTML(v)}</div>`; }
    else ctl = `<input id="${id}" data-k="${f.key}" type="text" inputmode="decimal" value="${esc(f.fmt === '%' ? p6(v * 100) : f.fmt === '$' || f.fmt === 'n' ? v.toLocaleString('en-US', { maximumFractionDigits: 4 }) : v)}">`;
    if (f.key === 'hard_budget' && PID && bidTotal > 0) extra = `<button type="button" class="sh-btn ghost sm" id="dmUseBid">Use this project's bid, ${esc(money(bidTotal))}</button>`;
    const lab = f.fmt === 'tiers' ? `<span>${esc(f.label)}</span>` : `<label for="${id}">${esc(f.label + unit)}</label>`;
    return `<div class="sh-field${isOwn(f.key) ? ' key' : ''}${wide ? ' wide' : ''}" data-f="${f.key}">${lab}${ctl}${f.help ? `<small>${esc(f.help)}</small>` : ''}${extra}</div>`;
  }
  const groupsHTML = () => S.groups.map(g => `<details class="card dm-g" data-g="${g.key}"${g.open ? ' open' : ''}><summary><h2>${esc(g.title)}</h2></summary><div class="sh-form">${g.fields.map(fieldHTML).join('')}</div></details>`).join('');

  function parseList(t, f) {
    const parts = String(t).split(/[,;\s]+/).filter(Boolean);
    if (!parts.length) return null;
    const xs = parts.map(s => Number(s.replace(/%/g, '')));
    if (xs.some(x => !isFinite(x) || x < 0)) return null;
    return f === 'ramp' ? xs.map(x => x / 100) : xs;
  }
  function curveSum() {
    const o = $('dmCurveSum'); if (!o) return;
    const v = val('hard_curve'), s = v.reduce((a, b) => a + b, 0);
    o.textContent = `${v.length} construction months; adds to ${p6(s)}%` + (Math.abs(s - 100) > 1e-9 ? ' (must be 100)' : '');
    o.classList.toggle('bad', Math.abs(s - 100) > 1e-9);
  }
  function sCurve(n) {
    const w = Array.from({ length: n }, (_, i) => Math.sin(Math.PI * (i + 0.5) / n));
    const t = w.reduce((a, b) => a + b, 0);
    const v = w.map(x => Math.round(x / t * 10000) / 100);
    const big = v.indexOf(Math.max(...v));
    v[big] = Math.round((100 - v.reduce((a, b, i) => (i === big ? a : a + b), 0)) * 100) / 100;
    return v;
  }
  function readTiers() {
    const rows = [...document.querySelectorAll('#dmTiers tbody tr')];
    const out = [];
    for (const tr of rows) {
      const h = parseIn(tr.querySelector('[data-tp="hurdle"]').value, '%'), l = parseIn(tr.querySelector('[data-tp="lp_share"]').value, '%');
      if (h === null || l === null) return null;
      out.push({ hurdle: h, lp_share: l });
    }
    return out;
  }
  function wireTiers() {
    const box = $('dmTiers'); if (!box) return;
    box.querySelectorAll('input').forEach(c => c.addEventListener('input', () => {
      const v = readTiers();
      box.querySelectorAll('input').forEach(x => x.removeAttribute('aria-invalid'));
      if (!v) { c.setAttribute('aria-invalid', 'true'); return; }
      set('tiers', v);
    }));
    box.querySelectorAll('[data-tdel]').forEach(b => b.addEventListener('click', () => {
      const v = val('tiers').filter((_, i) => i !== +b.dataset.tdel); set('tiers', v); box.innerHTML = tiersHTML(v); wireTiers();
    }));
    const add = $('dmTierAdd');
    if (add) add.addEventListener('click', () => {
      const v = val('tiers'), last = v[v.length - 1];
      const nv = [...v, { hurdle: Math.round((last.hurdle + 0.04) * 1e6) / 1e6, lp_share: Math.max(0, Math.round((last.lp_share - 0.1) * 1e6) / 1e6) }];
      set('tiers', nv); box.innerHTML = tiersHTML(nv); wireTiers();
    });
  }
  function wire() {
    document.querySelectorAll('#dmForm [data-k]').forEach(c => {
      const k = c.dataset.k, f = F[k];
      const on = () => {
        let v;
        if (f.fmt === 'bool') v = c.value === '1';
        else if (f.fmt === 'select') v = c.value;
        else if (f.fmt === 'curve' || f.fmt === 'ramp') v = parseList(c.value, f.fmt);
        else { v = parseIn(c.value, f.fmt === '$2' ? '$' : f.fmt); if (f.fmt === 'int' && v !== null && !Number.isInteger(v)) v = null; }
        if (v === null) { c.setAttribute('aria-invalid', 'true'); return; }
        c.removeAttribute('aria-invalid');
        set(k, v);
        if (k === 'hard_curve') { curveSum(); if ($('dmCurveN')) $('dmCurveN').value = v.length; }
      };
      c.addEventListener(c.tagName === 'SELECT' ? 'change' : 'input', on);
    });
    wireTiers();
    const mk = $('dmCurveMake');
    if (mk) mk.addEventListener('click', () => {
      const n = parseInt($('dmCurveN').value, 10);
      if (!(n >= 1 && n <= 120)) { $('dmCurveN').setAttribute('aria-invalid', 'true'); return; }
      $('dmCurveN').removeAttribute('aria-invalid');
      const v = sCurve(n); set('hard_curve', v); $(domId('hard_curve')).value = listTxt(v, 'curve'); curveSum();
    });
    const ub = $('dmUseBid');
    if (ub) ub.addEventListener('click', () => { set('hard_budget', bidTotal); $(domId('hard_budget')).value = bidTotal.toLocaleString('en-US', { maximumFractionDigits: 4 }); toast('The hard cost budget is now this project\'s bid.'); });
    curveSum();
  }

  /* ------------------------------------------------------------ running */
  function run() {
    clearTimeout(tm);
    tm = setTimeout(async () => {
      const my = ++mySeq;
      let r, d;
      try { r = await fetch('/api/devmodel/run', { method: 'POST', headers: H, body: JSON.stringify({ inputs: own() }) }); d = await r.json(); }
      catch (e) { r = { ok: false }; d = { error: 'Bidline is not answering.' }; }
      if (my !== mySeq || view !== K) return;
      const box = $('dmErr');
      if (!r.ok) { if (box) box.innerHTML = `<div class="fm-err" role="alert">${esc(d.error || 'These inputs do not work.')}</div>`; return; }
      if (box) box.innerHTML = '';
      res = d; draw();
    }, 220);
  }
  async function runMC() {
    if (mcBusy) return;
    mcBusy = true; drawMC();
    let r, d;
    try { r = await fetch('/api/devmodel/simulate', { method: 'POST', headers: H, body: JSON.stringify({ inputs: own() }) }); d = await r.json(); }
    catch (e) { r = { ok: false }; d = { error: 'Bidline is not answering.' }; }
    mcBusy = false;
    if (!r.ok) { toast(d.error || 'The Monte Carlo could not run.', 7000); drawMC(); return; }
    mc = d; mcStale = false;
    if (view === K) drawMC();
  }

  /* ------------------------------------------------------------ results */
  const T = (cols, rows, o = {}) => Shell.table(cols.map(([l, c]) => ({ label: l, cls: c === 't' ? '' : 'n' })), rows, o);
  const R = (cells, cls = '') => ({ cells: cells.map(x => (typeof x === 'string' ? x : esc(String(x)))), cls });
  function draw() {
    if (!res || !$('dmOut')) return;
    const s = res.summary, a = res.case, at = s.after_tax, rows = res.rows;
    $('dmKpis').innerHTML = Shell.kpis(res.kpis.map(x => ({ label: x.label, value: fmt(x.value, x.fmt), sub: x.sub || '', cls: x.tone || '' })));
    const hero = res.kpis[0];
    $('bidtag').textContent = fmt(hero.value, hero.fmt); $('bidsub').textContent = hero.label;
    const step = Math.max(1, Math.ceil(rows.length / 24));
    const eqv = rows.map(r => (at ? r.after_tax_equity_cf : r.equity_cf));
    const cols = rows.map((r, i) => ({ label: `Month ${r.month}`, short: r.month % step === 0 ? String(r.month) : ' ', value: eqv[i], color: eqv[i] < 0 ? '#DC2626' : '#2563EB' }));
    let cum = 0, cumT = 0;
    const net = rows.map(r => (cum += r.equity_cf)), netT = at ? rows.map(r => (cumT += r.after_tax_equity_cf)) : null;
    const lines = [{ name: 'Loan balance', values: rows.map(r => r.closing), color: COLORS[0] }, { name: 'Net equity position (before tax)', values: net, color: COLORS[1] }];
    if (netT) lines.push({ name: 'Net equity position (after tax)', values: netT, color: COLORS[2], dash: true });
    const warn = res.warnings.length ? `<div class="dm-warn" role="status">${res.warnings.map(w => `<p>${esc(w)}</p>`).join('')}</div>` : '';
    const uses = res.uses, usesTot = uses.reduce((t, u) => t + u[1], 0);
    const su = T([['Uses', 't'], ['Amount', 'n'], ['Share', 'n']], [...uses.filter(u => u[1]).map(u => R([u[0], money(u[1]), pc(u[1] / usesTot)])), R(['Total development cost', money(usesTot), pc(1)], 'tot'),
      R(['<b>Sources</b>', '', '']), R(['Equity before the loan', money(s.equity_first_loss_used), pc(s.equity_first_loss_used / usesTot)]),
      R(['Construction loan', money(s.loan_for_cost), pc(s.loan_for_cost / usesTot)]), ...(s.cost_shortfall > 1 ? [R(['More equity (the loan ran out)', money(s.cost_shortfall), pc(s.cost_shortfall / usesTot)])] : []),
      R(['Interest drawn on the loan', money(s.interest_drawn), '']), R(['Interest paid by equity', money(s.interest_paid_by_equity), ''])]);
    let tax = '', taxYears = '';
    if (at) {
      const e = at.equity, p = at.property, sch = e.schedule;
      const rowsT = [['IRR before tax', pc(s.equity_cf.irr), pc(s.property_cf.irr)], ['IRR after tax', pc(e.irr), pc(p.irr)], ['NPV after tax', money(e.npv), money(p.npv)],
        ['Multiple after tax', e.multiple ? fmt(e.multiple, 'x') : '—', p.multiple ? fmt(p.multiple, 'x') : '—'], ['Income tax, total', money(e.tax_total), money(p.tax_total)],
        ['Tax on the sale', money(e.tax_on_sale), money(p.tax_on_sale)], ['Depreciable building basis', money(e.building_basis), money(p.building_basis)],
        ['Interest and fees in the basis', money(e.capitalized_interest), money(p.capitalized_interest)], ['Depreciation taken', money(e.depreciation), money(p.depreciation)],
        ['Gain on the sale', money(e.gain), money(p.gain)], ['Taxed as recapture', money(e.recapture), money(p.recapture)]];
      const last = sch[sch.length - 1];
      taxYears = Shell.card('Tax by year (equity)', T([['Year', 't'], ['NOI', 'n'], ['Interest and fees', 'n'], ['Depreciation', 'n'], ['Taxable income', 'n'], ['Losses carried', 'n'], ['Tax', 'n']],
          sch.map(y => R([`Year ${y.year}${y === last ? ' (sale)' : ''}`, money(y.noi), money(y.interest), money(y.depreciation), money(y.taxable_income), money(y.suspended), money(y.tax)]))) +
          `<p class="note dm-foot">The sale year's tax holds the tax on the sale: ${money(last.recapture)} of recapture, ${money(last.capital_gain)} of capital gain${last.released_losses ? `, less ${money(last.released_losses)} of carried losses released` : ''}.</p>`, { cls: 'flush' });
      tax = Shell.card('Income tax', T([['', 't'], ['Equity (levered)', 'n'], ['Property (unlevered)', 'n']], rowsT.map(x => R(x))) +
        `<p class="note dm-foot">Rates with state and investment income tax: ordinary ${pc(at.rates.ordinary)}, capital gains ${pc(at.rates.capital_gains)}, recapture ${pc(at.rates.recapture)}. ` +
        `Leverage adds to the after-tax return while the loan rate is below ${pc(at.leverage_break_even_rate)}. A planning estimate under simplified U.S. federal rules, not tax advice.</p>`, { cls: 'flush' });
    } else tax = Shell.card('Income tax', '<p class="note">After-tax returns are off. Turn on Work out after-tax returns under Income tax.</p>');
    let wf;
    if (s.waterfall_error) wf = Shell.card('Partnership waterfall', `<p class="bad">${esc(s.waterfall_error)}.</p><p class="note">The partners' returns are left out until the waterfall inputs work for these cash flows.</p>`);
    else {
      const tiers = a.tiers;
      wf = Shell.card('Partnership waterfall', T([['', 't'], ['LP', 'n'], ['GP', 'n']], [R(['IRR (before tax)', pc(s.lp_cf.irr), pc(s.gp_cf.irr)]), R(['Paid in', money(s.lp_cf.out), money(s.gp_cf.out)]),
        R(['Paid out', money(s.lp_cf.inflow), money(s.gp_cf.inflow)]), R(['Multiple', s.lp_cf.multiple ? fmt(s.lp_cf.multiple, 'x') : '—', s.gp_cf.multiple ? fmt(s.gp_cf.multiple, 'x') : '—'])]) +
        T([['Tier', 't'], ['Paid', 'n'], ['LP share', 'n']], s.tiers.map((v, i) => R([i < tiers.length ? `Up to a ${pc(tiers[i].hurdle)} return` : 'Above the last hurdle', money(v), pc(i < tiers.length ? tiers[i].lp_share : a.residual_lp_share)]))), { cls: 'flush' });
    }
    const tk = s.takeout, lim = { ltv: 'Loan to value', coverage: 'Debt service coverage', debt_yield: 'Debt yield' };
    const tko = Shell.card('Permanent loan screen', T([['Limit', 't'], ['Loan it allows', 'n']], [...Object.keys(lim).map(k => R([lim[k] + (tk.binding === k ? ' (binding)' : ''), money(tk[k])], tk.binding === k ? 'tot' : '')),
      R(['Construction loan to repay', money(s.loan_payoff)]), R([`Coverage at the ${money(a.takeout.test_loan)} test loan`, fmt(tk.dscr_at_test_loan, 'x')])]), { cls: 'flush', sub: 'Sized on stabilized NOI.' });
    const sc = Shell.card('Stress tests', T([['Case', 't'], ['Cost', 'n'], ['Yield on cost', 'n'], ['Equity calls', 'n'], ['Property IRR', 'n'], ['Equity IRR', 'n'], ['After tax', 'n'], ['Equity NPV', 'n']],
      res.scenarios.map(x => x.error ? R([x.name, `<span class="bad">${esc(x.error)}</span>`, '', '', '', '', '', '']) :
        R([x.name + (x.moved ? ` (sale ${x.moved} mo later)` : ''), money(x.cost), pc(x.yield_on_cost), money(x.gross_calls), pc(x.property_irr), pc(x.equity_irr), pc(x.after_tax_equity_irr), money(x.equity_npv)]))),
      { cls: 'flush', sub: 'Each stress is relative to your case; change the sizes under Stress tests and Monte Carlo.' });
    $('dmOut').innerHTML = warn + Shell.card('What it says', `<div class="fm-notes">${res.notes.map(n => `<p>${esc(n)}</p>`).join('')}</div>`) +
      Shell.card(at ? 'Equity cash flow by month (after tax)' : 'Equity cash flow by month', Shell.columnChart(cols, { yfmt: sh, vfmt: v => money(v), label: 'Equity cash flow by month' })) +
      Shell.card('Loan balance and net equity position', Shell.lineChart(rows.map(r => String(r.month)), lines, { yfmt: sh, label: 'Loan balance and net equity position by month' })) +
      Shell.card('Sources and uses', su, { cls: 'flush' }) + tax + wf + tko;
    const ann = res.annual, taxed = !!at;
    const acols = [['Year', 't'], ['Cost', 'n'], ['NOI', 'n'], ['Capital', 'n'], ['Sale', 'n'], ['Loan draws', 'n'], ['Interest', 'n'], ['Loan payoff', 'n'], ['Loan, year end', 'n'], ['Equity', 'n']].concat(taxed ? [['Income tax', 'n'], ['Equity after tax', 'n']] : []);
    const arows = ann.map(y => R([`Year ${y.year}${y.months !== 12 ? ` (${y.months} months)` : ''}`, money(y.spend), money(y.noi), money(y.capex), money(y.net_sale), money(y.draw), money(y.interest), money(y.payoff), money(y.closing), money(y.equity_cf)].concat(taxed ? [money(y.tax), money(y.after_tax_equity_cf)] : [])));
    const mcols = LEDGER.filter(c => taxed || !c[2]);
    $('dmWide').innerHTML = `<div id="dmMC"></div>` + sc + taxYears + Shell.card('Cash flow by year', T(acols, arows), { cls: 'flush' }) +
      Shell.card('Monthly ledger', T(mcols.map(c => [c[1], c[0] === 'month' ? 't' : 'n']), rows.map(r => R(mcols.map(c => c[0] === 'month' ? r.month : c[0] === 'occupancy' ? pc(r.occupancy) : money(r[c[0]])))), { maxh: '520px' }), { cls: 'flush', sub: 'Month 0 is closing. Export it to Excel from Export.' });
    drawMC();
  }
  const LEDGER = [['month', 'Month'], ['land', 'Land'], ['soft', 'Soft'], ['hard', 'Hard'], ['extension', 'Delay'], ['ti_lc', 'TI and LC'], ['financing', 'Loan fees'], ['property_tax', 'Property tax'],
    ['spend', 'Total cost'], ['occupancy', 'Occupancy'], ['noi', 'NOI'], ['capex', 'Capital'], ['net_sale', 'Net sale'], ['property_cf', 'Property cash flow'], ['draw', 'Draw'],
    ['interest', 'Interest'], ['payoff', 'Payoff'], ['closing', 'Loan balance'], ['equity_cf', 'Equity cash flow'], ['tax', 'Income tax', 1], ['after_tax_equity_cf', 'Equity after tax', 1]];
  function drawMC() {
    const box = $('dmMC'); if (!box) return;
    const n = val('mc_trials');
    const btn = `<button type="button" class="sh-btn ${mc ? 'ghost' : 'primary'} sm" id="dmMCRun"${mcBusy ? ' disabled' : ''}>${mcBusy ? `Running ${n.toLocaleString('en-US')} trials…` : `Run ${n.toLocaleString('en-US')} trials`}</button>`;
    let body = '';
    if (!mc) body = `<p class="note">Shakes rent, exit cap rate, hard cost and the opening date together around your case and shows the spread of returns. The spreads are assumptions you can change under Stress tests and Monte Carlo; a percentile depends on them and is not a guarantee.</p>`;
    else {
      const rowsP = [['Equity IRR', 'equity_irr', '%'], ['Equity IRR after tax', 'after_tax_equity_irr', '%'], ['Property IRR', 'property_irr', '%'], ['Equity NPV', 'equity_npv', '$'],
        ['Equity NPV after tax', 'after_tax_equity_npv', '$'], ['Property NPV', 'property_npv', '$'], ['Equity calls', 'gross_calls', '$'], ['Peak loan balance', 'peak_debt', '$'], ['Interest', 'interest', '$']]
        .filter(x => mc[x[1]]).map(([l, k, f]) => { const d = mc[k]; return R([l, fmt(d.p5, f), fmt(d.p50, f), fmt(d.p95, f), fmt(d.mean, f), d.negative_fraction !== undefined ? pc(d.negative_fraction) : '']); });
      const h = mc.histogram;
      const hist = Shell.columnChart(h.counts.map((c, i) => ({ label: `${money(h.edges[i])} to ${money(h.edges[i + 1])}`, short: i % 4 === 0 ? sh(h.edges[i]) : ' ', value: c, color: h.edges[i + 1] <= 0 ? '#DC2626' : '#2563EB' })),
        { yfmt: v => Math.round(v).toLocaleString('en-US'), vfmt: v => `${Math.round(v)} trials`, label: 'Trials by equity NPV' });
      const drv = Shell.bars(mc.drivers.map(d => ({ label: d.driver, value: Math.abs(d.correlation), text: (d.correlation >= 0 ? '+' : '') + d.correlation.toFixed(2), color: d.correlation < 0 ? '#DC2626' : '#16A34A' })), { max: 1 });
      body = (mcStale ? `<p class="dm-stale">The inputs changed since this run. Run it again to update.</p>` : '') +
        T([['Result', 't'], ['5th pct', 'n'], ['Median', 'n'], ['95th pct', 'n'], ['Mean', 'n'], ['Below 0', 'n']], rowsP) +
        `<p class="note" style="margin:12px 0">${mc.ran.toLocaleString('en-US')} trials, seed ${mc.seed}. Equity calls go over ${money(mc.calls_limit)} in ${pc(mc.calls_over_limit)} of them.` +
        (mc.failed ? ` ${mc.failed} trials could not run (NOI at or below zero) and are left out.` : '') + (mc.sale_moved ? ` In ${mc.sale_moved} the delay pushed the sale later.` : '') + `</p>` +
        `<div class="grid g-7-5"><div><h3 class="dm-h3">Trials by equity NPV${mc.taxed ? ' after tax' : ''}</h3>${hist}</div>` +
        `<div><h3 class="dm-h3">What moves the equity NPV (correlation)</h3>${drv}<p class="note">Positive: a higher value raises the NPV. ` +
        `Shocks: rent ${pc(mc.settings.mc_rent_sd)} of the rent, exit cap ${(mc.settings.mc_cap_sd * 1e4).toFixed(0)} bp with a ${mc.settings.mc_cap_corr} correlation to rent, ` +
        `hard cost ${pc(mc.settings.mc_cost_sd)}, delays of ${mc.settings.mc_delay_short} or ${mc.settings.mc_delay_long} months.</p></div></div>`;
    }
    box.innerHTML = Shell.card('Monte Carlo', body, { actions: btn });
    $('dmMCRun').addEventListener('click', runMC);
  }

  /* ------------------------------------------------------------ the screen */
  async function render() {
    const el = Shell.screen(K);
    if (!S) el.innerHTML = '<p class="muted">Loading the model…</p>';
    try { await load(); } catch (e) { el.innerHTML = '<div class="fm-err">The model could not load. Is Bidline still running?</div>'; return; }
    if (view !== K) return;
    el.innerHTML = Shell.head('Development model (monthly)', 'Every month from closing to sale: costs, the construction loan, leasing, property tax, the sale, income tax, the partnership waterfall, stress tests and a Monte Carlo. ' +
      'It starts from the finance kit\'s invented retail example; ' + (PID ? 'your changes are saved with this project.' : 'your changes stay in this browser.'),
      `<button type="button" class="sh-btn ghost" id="dmReset">Reset to the example</button>`) +
      `<div id="dmErr"></div><div id="dmKpis"></div><div class="grid g-5-7" style="margin-top:16px"><div id="dmForm">${groupsHTML()}` +
      Shell.card('', `<p class="note" style="margin:0">${S.notes.map(esc).join(' ')} Percentages as percent (8 for 8%). A highlighted box is one you changed.</p>`) +
      `</div><div id="dmOut"><p class="muted">Working…</p></div></div><div id="dmWide" style="margin-top:16px"></div>`;
    wire();
    $('dmReset').addEventListener('click', () => {
      const before = inputs[K];
      delete inputs[K]; persist(); mc = null; render();
      toast('The development model is back to the example.', 8000, before ? { label: 'Undo', fn: () => { inputs[K] = before; persist(); render(); } } : null);
    });
    if (res) draw();
    run();
  }

  /* ------------------------------------------------------------ export */
  function csv() {
    if (!res) return '';
    const q = v => { const s = v === null || v === undefined ? '' : String(v); return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
    const s = res.summary, at = s.after_tax;
    const out = [['Development model (monthly)'], [], ['Inputs'], ...S.groups.flatMap(g => g.fields.map(f => [f.label, JSON.stringify(val(f.key)).replace(/^"|"$/g, '')])),
      [], ['Results'], ...res.kpis.map(x => [x.label, x.value]), [], ['Warnings'], ...res.warnings.map(w => [w]), [], ['Uses'], ...res.uses];
    out.push([], ['Cash flow by year'], ['Year', 'Months', 'Cost', 'NOI', 'Capital', 'Sale', 'Loan draws', 'Interest', 'Loan payoff', 'Loan at year end', 'Equity', 'Income tax', 'Equity after tax'],
      ...res.annual.map(y => [y.year, y.months, y.spend, y.noi, y.capex, y.net_sale, y.draw, y.interest, y.payoff, y.closing, y.equity_cf, y.tax ?? '', y.after_tax_equity_cf ?? '']));
    if (at) out.push([], ['Tax by year (equity)'], ['Year', 'NOI', 'Interest and fees', 'Depreciation', 'Taxable income', 'Losses carried', 'Tax'],
      ...at.equity.schedule.map(y => [y.year, y.noi, y.interest, y.depreciation, y.taxable_income, y.suspended, y.tax]));
    out.push([], ['Stress tests'], ['Case', 'Cost', 'Yield on cost', 'Equity calls', 'Property IRR', 'Equity IRR', 'Equity IRR after tax', 'Equity NPV'],
      ...res.scenarios.map(x => x.error ? [x.name, x.error] : [x.name, x.cost, x.yield_on_cost, x.gross_calls, x.property_irr, x.equity_irr, x.after_tax_equity_irr ?? '', x.equity_npv]));
    const cols = LEDGER.filter(c => at || !c[2]);
    out.push([], ['Monthly ledger'], cols.map(c => c[1]), ...res.rows.map(r => cols.map(c => r[c[0]])));
    if (mc && !mcStale) {
      out.push([], [`Monte Carlo (${mc.ran} trials, seed ${mc.seed})`], ['Result', 'P5', 'Median', 'P95', 'Mean', 'Below zero']);
      for (const k of ['equity_irr', 'after_tax_equity_irr', 'property_irr', 'equity_npv', 'after_tax_equity_npv', 'property_npv', 'gross_calls', 'peak_debt', 'interest'])
        if (mc[k]) out.push([k, mc[k].p5, mc[k].p50, mc[k].p95, mc[k].mean, mc[k].negative_fraction ?? '']);
    }
    out.push([], ['Tax results are a planning estimate under simplified U.S. federal rules, not tax advice.']);
    return out.map(r => r.map(q).join(',')).join('\r\n');
  }
  function exportItem() {
    return { icon: 'xls', label: 'Development model (CSV)', sub: 'Inputs, results, the yearly and monthly cash flow, taxes and stress tests, for Excel', disabled: !res, why: 'Wait for the model to finish.',
      action: () => Shell.saveBlob(`${fileBase()}Development model.csv`, new Blob([csv()], { type: 'text/csv' })) };
  }
  async function headline() {
    try {
      const r = await fetch('/api/devmodel/run', { method: 'POST', headers: H, body: JSON.stringify({ inputs: own(), brief: true }) });
      const d = await r.json();
      return r.ok ? d.kpis[0] : { error: d.error || 'These inputs do not work.' };
    } catch (e) { return { error: 'Bidline is not answering.' }; }
  }
  return { render, exportItem, headline, csv, get last() { return res; }, get mc() { return mc; } };
})();
