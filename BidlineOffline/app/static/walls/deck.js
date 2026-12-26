/* Build a PowerPoint deck from the live workbook model with PptxGenJS. Browser: window.WallDeck.build(ctx). */
(function (root) {
  'use strict';
  const C = { navy: '1B3A4B', navy2: '234B60', blue: '2475CB', bluet: '1F65B0', orange: 'EB6834', sky: '8CC2F2', light: 'F7F6F2', tint: 'EAF0F4', body: '3D4A55', muted: '5E6B76', rule: 'D8DEE3', grey: 'AEB9C3', pale: 'F3F1EA', alt: 'E9EEF2', tot: 'CFDCE7', ondark: 'C9D6DF', good: '2E7D32', warnBg: 'FFF4CE', warn: '8A6100', badBg: 'F8D7DA', bad: 'B42318', okBg: 'E2F0D9' };
  const HF = 'Arial Narrow', BF = 'Arial';
  const SYS = [['CIP Cantilever', 'CIP cantilever'], ['SRW / Geogrid (MSE)', 'SRW / geogrid'], ['Soldier Pile & Lagging', 'Soldier pile'], ['Modular Block Gravity', 'Modular block'], ['Soil Nail', 'Soil nail'], ['Sheet Pile', 'Sheet pile']];
  const SEGS = ['Site prep, survey, design and restoration', 'Excavation and export', 'Foundation: footing, pad or drilled shafts', 'Wall: stem, units, piles and lagging, blocks', 'Drainage', 'Backfill, incl. reinforced fill'];
  const SEG = {};
  const put = (ids, s) => ids.forEach(i => { SEG[i] = s; });
  put(['E01', 'E02', 'E03', 'E04', 'E05', 'E06', 'E07', 'E08', 'E09', 'E61', 'E62'], 0);
  put(['E10', 'E11', 'E12', 'E13', 'E46'], 1);
  put(['E20', 'E21', 'E24', 'E27', 'E34', 'E35', 'E55', 'E56', 'E41', 'E42', 'E44', 'E45'], 2);
  put(['E16', 'E17', 'E18', 'E19', 'E37', 'E53'], 4);
  put(['E85', 'E86', 'E87', 'E88', 'E89', 'E90', 'E91'], 3);
  put(['E14', 'E15', 'E39'], 5);

  async function build(ctx) {
    const { E, SI, W, findRow } = ctx;
    const M = ctx.M || { names: {} };
    const PptxGenJS = root.PptxGenJS || (typeof require !== 'undefined' ? require('pptxgenjs') : null);
    if (typeof PptxGenJS !== 'function') throw new Error('the PowerPoint library did not load. Check the connection and reload the page');
    const pptx = new PptxGenJS();
    pptx.layout = 'LAYOUT_WIDE';
    pptx.author = ctx.preparedBy || '';
    pptx.company = ctx.company || ctx.preparedBy || '';
    pptx.title = ctx.title || 'Retaining wall bid';
    const g = (sh, r, c) => E.g(SI[sh], r, c);
    const nm = n => E.name(n);
    const num = v => (typeof v === 'number' && isFinite(v) ? v : 0);
    const fm = (v, f) => W.format(v, f);
    const usd = v => fm(v, '$#,##0;($#,##0);"-"');
    const usd2 = v => fm(v, '$#,##0.00;($#,##0.00);"-"');
    const pct1 = v => fm(v, '0.0%');
    const n0 = v => fm(v, '#,##0');
    const mny = v => { const a = Math.abs(v); return a >= 1e6 ? '$' + (v / 1e6).toFixed(2) + 'M' : a >= 1e4 ? '$' + Math.round(v / 1e3) + 'K' : usd(v); };
    const date = (v, f = 'mmm d, yyyy') => (typeof v === 'number' ? fm(v, f) : '');
    const project = String(nm('ProjName') || 'Retaining wall project');
    // "TX | Houston-Pasadena-The Woodlands" -> "Houston-Pasadena-The Woodlands, TX"; CBA markets keep their own name
    const loc = String(nm('SelLoc') || ''), isLoc = String(nm('SelMktCode')) === 'LOC';
    const market = isLoc ? loc.replace(/^([A-Z]{2}) \| (.*)$/, '$2, $1') : String(nm('SelMarket') || '');
    const scale = num(nm('UnionScale'));
    const basis = isLoc ? 'factor-based union rates (BLS wages x location labor factor x union ratio)' : 'union CBA rates';
    const today = W.toSerial(Date.UTC(new Date().getFullYear(), new Date().getMonth(), new Date().getDate()));
    const footer = `${project.replace(/^SAMPLE\s*-\s*/i, 'Sample: ')} · ${market} · generated ${date(today)}`;
    const on = s => ctx.sections.includes(s);
    let count = 0;

    pptx.defineSlideMaster({
      title: 'BODY', background: { color: C.light },
      objects: [{ text: { text: footer, options: { x: 0.6, y: 7.02, w: 10.5, h: 0.3, fontFace: BF, fontSize: 9, color: C.muted } } }],
      slideNumber: { x: 12.2, y: 7.02, w: 0.55, h: 0.3, fontFace: BF, fontSize: 9, color: C.muted, align: 'right' },
    });
    pptx.defineSlideMaster({ title: 'DARK', background: { color: C.navy } });

    const slide = (eyebrow, title, notes, master = 'BODY') => {
      const s = pptx.addSlide({ masterName: master });
      count++;
      if (eyebrow) s.addText(eyebrow, { x: 0.6, y: 0.38, w: 12.1, h: 0.32, fontFace: BF, fontSize: 12, bold: true, color: master === 'DARK' ? C.sky : C.bluet, margin: 0 });
      if (title) s.addText(title, { x: 0.6, y: 0.7, w: 12.1, h: 0.75, fontFace: HF, fontSize: 30, bold: true, color: master === 'DARK' ? C.pale : C.navy, margin: 0, valign: 'top' });
      if (notes) s.addNotes(notes);
      return s;
    };
    const text = (s, t, o) => s.addText(t, Object.assign({ fontFace: BF, fontSize: 13, color: C.body, margin: 0, valign: 'top' }, o));
    const note = (s, t, y = 6.55, h = 0.4) => text(s, t, { x: 0.6, y, w: 12.1, h, fontSize: 10.5, color: C.muted });
    const kpi = (s, x, y, w, label, value, sub, hot) => {
      s.addShape(pptx.ShapeType.rect, { x, y, w: 0.07, h: 1.05, fill: { color: hot ? C.navy : C.blue }, line: { color: hot ? C.navy : C.blue, width: 0 } });
      text(s, label, { x: x + 0.2, y, w: w - 0.25, h: 0.28, fontSize: 11, color: C.muted });
      text(s, value, { x: x + 0.2, y: y + 0.27, w: w - 0.25, h: 0.5, fontFace: HF, fontSize: 26, bold: true, color: C.navy });
      if (sub) text(s, sub, { x: x + 0.2, y: y + 0.77, w: w - 0.25, h: 0.28, fontSize: 10, color: C.muted });
    };
    // table rows: array of arrays; header row styled; opts.tot = set of row indexes styled as totals; opts.right = set of col indexes right-aligned
    const table = (s, rows, o) => {
      const right = new Set(o.right || []), tot = new Set(o.tot || []);
      const fs = o.fontSize || 11;
      const data = rows.map((row, i) => row.map((cell, j) => {
        const base = typeof cell === 'object' && cell !== null && cell.text !== undefined ? cell : { text: cell === null || cell === undefined ? '' : String(cell) };
        const opt = Object.assign({ fontFace: BF, fontSize: fs, color: C.body, valign: 'middle', align: right.has(j) ? 'right' : 'left', margin: [0.03, 0.07, 0.03, 0.07] }, base.options || {});
        if (i === 0) Object.assign(opt, { bold: true, color: 'FFFFFF', fill: { color: C.navy }, fontSize: Math.max(fs - 1, 9) });
        else if (tot.has(i)) Object.assign(opt, { bold: true, fill: { color: C.tot } });
        else if (i % 2 === 0) opt.fill = opt.fill || { color: C.alt };
        else opt.fill = opt.fill || { color: 'FFFFFF' };
        return { text: base.text, options: opt };
      }));
      s.addTable(data, { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH || 0.3, border: { type: 'solid', pt: 0.5, color: C.rule }, autoPage: false });
    };
    const barOpts = (o) => Object.assign({
      barDir: 'bar', barGrouping: 'clustered', chartColors: [C.blue], showLegend: false, catAxisOrientation: 'maxMin',
      catAxisLabelFontFace: BF, catAxisLabelFontSize: 10, catAxisLabelColor: C.body, valAxisLabelFontFace: BF, valAxisLabelFontSize: 9, valAxisLabelColor: C.muted,
      valGridLine: { color: 'E5E8EB', size: 0.5 }, catGridLine: { style: 'none' }, showValue: true, dataLabelFontFace: BF, dataLabelFontSize: 9, dataLabelColor: C.body,
      dataLabelFormatCode: '$#,##0', valAxisLabelFormatCode: '$#,##0', barGapWidthPct: 60, legendFontFace: BF, legendFontSize: 10, legendPos: 'b',
    }, o);

    /* ---------------- data shared by several slides */
    const bs = 'Bid Summary';
    const wallRow0 = findRow(SI[bs], 2, /^Wall$/, 40) + 1;
    const walls = [];
    for (let r = wallRow0, w = 6; r < wallRow0 + 8; r++, w++) {
      const price = num(g(bs, r, 8));
      if (price > 0) walls.push({ name: String(g(bs, r, 2)).replace(/\s+/g, ' '), id: String(g('Wall Schedule', w, 2)), type: g(bs, r, 3), lf: num(g(bs, r, 4)), face: num(g(bs, r, 5)), direct: num(g(bs, r, 6)), price, psf: num(g(bs, r, 9)), mh: num(g(bs, r, 11)), ht: num(g('Wall Schedule', w, 6)) });
    }
    const bid = num(nm('BidPrice')), direct = num(nm('DirectCost'));
    const sysRow0 = findRow(SI[bs], 2, /^Wall system$/, 50) + 1;
    const systems = [];
    for (let r = sysRow0; r < sysRow0 + 6; r++) { const v = num(g(bs, r, 5)); if (v > 0) systems.push({ name: g(bs, r, 2), face: num(g(bs, r, 3)), price: num(g(bs, r, 4)), psf: v, lo: num(g(bs, r, 6)), hi: num(g(bs, r, 7)) }); }

    function segmentTable() {
      const est = SI.Estimate;
      const cols = [];
      for (let c = 8; c <= 15; c++) cols.push({ c, diff: num(E.g(est, 6, c)) || 1, type: E.g(est, 7, c) });
      const faceRow = findRow(est, 4, /^Exposed face/, 60);
      const face = {}, segv = {};
      for (const w of cols) { if (!SYS.some(s => s[0] === w.type)) continue; face[w.type] = (face[w.type] || 0) + num(E.g(est, faceRow, w.c)); }
      for (let r = 8; r <= 79; r++) {
        const id = E.g(est, r, 2);
        if (typeof id !== 'string' || !/^E\d+$/.test(id)) continue;
        const q = cols.map(w => num(E.g(est, r, w.c)));
        const LE = num(E.g(est, r, 29)) + num(E.g(est, r, 30)), MS = num(E.g(est, r, 31)) + num(E.g(est, r, 32));
        const dq = q.reduce((a, x, i) => a + x * cols[i].diff, 0), tq = q.reduce((a, x) => a + x, 0);
        cols.forEach((w, i) => {
          if (!q[i] || !SYS.some(s => s[0] === w.type)) return;
          const v = (dq ? LE * q[i] * w.diff / dq : 0) + (tq ? MS * q[i] / tq : 0);
          const sg = SEG[id] === undefined ? 3 : SEG[id];
          segv[w.type] = segv[w.type] || [0, 0, 0, 0, 0, 0];
          segv[w.type][sg] += v;
        });
      }
      const mk = direct ? bid / direct : 1;
      const out = [];
      for (const [type, label] of SYS) {
        if (!face[type] || !segv[type]) continue;
        const F = face[type], per = segv[type].map(v => v / F), D = per.reduce((a, b) => a + b, 0);
        const target = Math.round(D), fl = per.map(Math.floor);
        let k = target - fl.reduce((a, b) => a + b, 0);
        per.map((v, i) => [v - fl[i], i]).sort((a, b) => b[0] - a[0]).forEach(([, i]) => { if (k > 0) { fl[i]++; k--; } });
        const allin = Math.round(D * mk);
        out.push({ type, label, per: fl, direct: target, markup: allin - target, allin, wallShare: segv[type][3] / segv[type].reduce((a, b) => a + b, 0) });
      }
      return out;
    }
    const lineRate = id => {   // direct $ per unit for an Estimate line
      const est = SI.Estimate;
      for (let r = 8; r <= 79; r++) if (E.g(est, r, 2) === id) { const q = num(E.g(est, r, 16)), t = num(E.g(est, r, 33)); return { rate: q ? t / q : 0, unit: E.g(est, r, 7), total: t }; }
      return { rate: 0, unit: '', total: 0 };
    };

    /* ================================================================ SUMMARY */
    if (on('summary')) {
      const s = slide(null, null, `Bid for ${project}. All figures come from the estimating workbook as configured for ${market}.`, 'DARK');
      s.addShape(pptx.ShapeType.rect, { x: 0.6, y: 0.6, w: 0.9, h: 0.09, fill: { color: C.sky }, line: { color: C.sky, width: 0 } });
      text(s, `${(ctx.title || 'Retaining wall bid proposal')} · ${date(today, 'mmmm yyyy')}`, { x: 0.6, y: 3.0, w: 12.1, h: 0.4, fontSize: 14, bold: true, color: C.sky });
      text(s, project.replace(/^SAMPLE\s*-\s*/i, ''), { x: 0.6, y: 3.45, w: 12.1, h: 1.3, fontFace: HF, fontSize: 44, bold: true, color: C.pale });
      text(s, `${walls.length} retaining walls · ${n0(nm('LF_Total'))} LF · ${n0(nm('FaceSF_Total'))} SF of exposed face · union labor, ${market}`, { x: 0.6, y: 4.85, w: 12.1, h: 0.5, fontSize: 18, color: C.ondark });
      s.addShape(pptx.ShapeType.line, { x: 0.6, y: 5.75, w: 12.1, h: 0, line: { color: '3E5A6B', width: 1 } });
      if (ctx.preparedFor) text(s, `Prepared for ${ctx.preparedFor}`, { x: 0.6, y: 5.95, w: 6, h: 0.4, fontSize: 14, color: 'DCE6EC' });
      if (ctx.preparedBy) text(s, `Prepared by ${ctx.preparedBy}`, { x: 6.7, y: 5.95, w: 6, h: 0.4, fontSize: 14, color: 'DCE6EC' });
      if (/^SAMPLE/i.test(project)) text(s, 'Sample project for illustration', { x: 0.6, y: 6.5, w: 6, h: 0.3, fontSize: 11, color: '9FB3C1' });

      // executive summary
      const top = walls.slice().sort((a, b) => b.price - a.price)[0];
      const cfRow = findRow(SI['Chart Data'], 2, /^Month$/, 30);
      const peakMonth = num(nm('PeakMonth'));
      const peakDate = cfRow ? g('Chart Data', cfRow + peakMonth, 2) : null;
      const s2 = slide('Executive summary', `${usd(bid)} bid at a ${pct1(nm('GrossMarginPct'))} gross margin`,
        `Bid price ${usd(bid)}, rounded to ${usd(nm('BidRounded'))}. Direct cost ${usd(direct)}; general conditions ${usd(nm('GC_Total'))}; contingency ${usd(nm('Contingency'))} at ${nm('ContLevel')}; overhead ${usd(nm('OH_Amt'))} and profit ${usd(nm('Profit_Amt'))}.`);
      const kx = [0.6, 4.75, 8.9];
      kpi(s2, kx[0], 1.75, 3.9, 'Bid price', usd(bid), `Rounded ${usd(nm('BidRounded'))}`, true);
      kpi(s2, kx[1], 1.75, 3.9, 'Per SF of exposed face', fm(nm('BidPSF'), '$#,##0'), `${fm(nm('BidPLF'), '$#,##0')} per LF of wall`);
      kpi(s2, kx[2], 1.75, 3.9, 'Gross margin', pct1(nm('GrossMarginPct')), `${usd(nm('GrossMargin'))} overhead and profit`);
      kpi(s2, kx[0], 3.2, 3.9, 'In the field', `${n0(nm('ProjDurWeeks'))} weeks`, `${date(nm('FieldStart'), 'mmm d')} to ${date(nm('FieldFinish'))}`);
      kpi(s2, kx[1], 3.2, 3.9, 'Field man-hours', n0(nm('TotalMH')), `${usd2(nm('AvgLabMH'))} average burdened cost per hour`);
      kpi(s2, kx[2], 3.2, 3.9, `Contingency at ${nm('ContLevel')}`, usd(nm('Contingency')), `${pct1(nm('Risk_SelPct'))} of direct cost, from the risk register`);
      const bullets = [
        top ? `Largest wall: ${top.name} at ${usd(top.price)}, ${pct1(top.price / bid)} of the bid.` : '',
        `Labor is ${pct1(num(nm('DirLab')) / direct)} of direct cost at ${market} ${basis}${scale < 0.995 ? `, scaled to ${pct1(scale)} of the union premium` : ''}; materials ${pct1(num(nm('DirMat')) / direct)}.`,
        `Peak working capital ${usd(nm('PeakCash'))}${peakDate ? ` in ${date(peakDate, 'mmmm yyyy')}` : ''}; retainage of ${usd(nm('CF_RetTotal'))} is released ${date(nm('RetRelease'))}.`,
        `${n0(nm('SC_Count'))} scope items checked; ${n0(nm('Checks_Pass'))} of ${n0(nm('Checks_Count'))} model checks pass.`,
      ].filter(Boolean);
      text(s2, bullets.map(b => ({ text: b, options: { bullet: { indent: 18 }, breakLine: true } })), { x: 0.6, y: 4.75, w: 12.1, h: 1.7, fontSize: 15, paraSpaceAfter: 6 });

      // walls table
      const s3 = slide('The walls', `${walls.length} walls, ${n0(nm('FaceSF_Total'))} SF of exposed face`, 'Prices include site items, general conditions, contingency, overhead, profit, insurance and bond, allocated to each wall by its direct cost.');
      const rows = [['Wall', 'System', 'Length LF', 'Avg ht ft', 'Face SF', 'Man-hours', 'Price', '$ / SF']];
      for (const w of walls) rows.push([w.name, w.type, n0(w.lf), fm(w.ht, '0.0'), n0(w.face), n0(w.mh), usd(w.price), fm(w.psf, '$#,##0')]);
      rows.push(['Total', '', n0(nm('LF_Total')), '', n0(nm('FaceSF_Total')), n0(nm('TotalMH')), usd(bid), fm(nm('BidPSF'), '$#,##0')]);
      table(s3, rows, { x: 0.6, y: 1.65, w: 12.1, colW: [3.3, 2.2, 1.05, 0.95, 1.05, 1.1, 1.45, 1.0], right: [2, 3, 4, 5, 6, 7], tot: [rows.length - 1], rowH: 0.36, fontSize: 12 });

      // bid build-up
      const s4 = slide('Bid build-up', `${pct1(nm('MarkupOnDirect'))} on top of ${usd(direct)} of direct cost`,
        'General conditions are time-based from the schedule; contingency comes from the risk register at the selected confidence level; insurance, bond and any gross-receipts tax are grossed up on the contract.');
      const parts = [['Labor, union burdened', nm('DirLab')], ['Materials', nm('DirMat')], ['Equipment', nm('DirEq')], ['Subcontracts', nm('DirSub')],
        ['General conditions and small tools', num(nm('GC_Total')) + num(nm('SmallToolsAmt'))], [`Contingency (${nm('ContLevel')} of the risk register)`, nm('Contingency')],
        [`Overhead (${fm(nm('OH_Pct'), '0.0%')} of cost)`, nm('OH_Amt')], [`Profit (${fm(nm('Profit_Pct'), '0.0%')} of cost and overhead)`, nm('Profit_Amt')],
        ['Liability insurance and bond', num(nm('GL_Amt')) + num(nm('Bond_Amt'))]];
      if (num(nm('GRT_Amt'))) parts.push(['Gross receipts / B&O tax', nm('GRT_Amt')]);
      if (num(nm('FinanceAdd'))) parts.push(['Financing cost', nm('FinanceAdd')]);
      const r4 = [['Cost element', 'Amount', '% of bid']].concat(parts.map(p => [p[0], usd(p[1]), pct1(num(p[1]) / bid)]), [['Bid price', usd(bid), '100%']]);
      table(s4, r4, { x: 0.6, y: 1.65, w: 7.4, colW: [4.3, 1.75, 1.35], right: [1, 2], tot: [r4.length - 1], rowH: 0.36, fontSize: 12 });
      s4.addChart(pptx.ChartType.doughnut, [{ name: 'Share of bid', labels: parts.map(p => p[0].replace(/ \(.*\)$/, '')), values: parts.map(p => Math.max(0, num(p[1]))) }], {
        x: 8.3, y: 1.55, w: 4.5, h: 4.9, holeSize: 55, showLegend: true, legendPos: 'b', legendFontFace: BF, legendFontSize: 9, showPercent: true, showValue: false, dataLabelColor: 'FFFFFF', dataLabelFontSize: 9,
        chartColors: [C.blue, C.sky, C.navy, C.muted, C.grey, 'EDA100', C.orange, 'F2A27F', 'C8CFD6', '8E9AA5', '6250D6'],
      });
    }

    /* ================================================================ PRICES */
    if (on('prices')) {
      const s = slide('Price by wall', `Direct cost by wall and cost type; all-in price on the right`, 'Bars show direct cost split into labor, equipment, materials and subcontracts. The table adds general conditions, contingency, overhead, profit, insurance and bond in proportion to direct cost.');
      const cd = 'Chart Data', c0 = findRow(SI[cd], 2, /^Wall$/, 3) + 1;
      const lbl = [], series = [[], [], [], []];
      for (let r = c0; r < c0 + 8; r++) { const nmw = g(cd, r, 2); if (!nmw) continue; lbl.push(String(nmw).replace(/\s+/g, ' ').slice(0, 30)); for (let j = 0; j < 4; j++) series[j].push(num(g(cd, r, 3 + j))); }
      const pv = num(nm('PV_Price')) > 0;          // pavers: one more bar and one more row, so the table still totals the bid
      if (pv) { lbl.push('Pavers'); ['PV_Lab', 'PV_Eq', 'PV_Mat', 'PV_Sub'].forEach((n, j) => series[j].push(num(nm(n)))); }
      s.addChart(pptx.ChartType.bar, ['Labor', 'Equipment', 'Materials', 'Subcontracts'].map((n, j) => ({ name: n, labels: lbl, values: series[j] })), barOpts({
        x: 0.5, y: 1.55, w: 7.4, h: 5.0, barGrouping: 'stacked', chartColors: [C.blue, C.navy, C.sky, C.grey], showLegend: true, showValue: false,
      }));
      const r = [['Wall', 'Direct cost', 'Price', '$ / SF']];
      for (const w of walls) r.push([w.id, usd(w.direct), usd(w.price), fm(w.psf, '$#,##0')]);
      if (pv) r.push(['Pavers', usd(num(nm('PV_Direct'))), usd(num(nm('PV_Price'))), fm(num(nm('PV_Price')) / num(nm('PV_SF_Total')), '$#,##0')]);
      r.push(['Total', usd(direct), usd(bid), fm(nm('BidPSF'), '$#,##0')]);
      table(s, r, { x: 8.2, y: 1.7, w: 4.55, colW: [0.9, 1.35, 1.4, 0.9], right: [1, 2, 3], tot: [r.length - 1], rowH: 0.36, fontSize: 11 });
      if (pv) note(s, 'Pavers are priced per SF of pavers; the total per SF of face covers the walls only.', 6.62);

      const s2 = slide('Unit prices by wall system', 'All-in price per SF of face, against public DOT unit bid prices',
        'Public unit bids come from large highway walls (often 10,000-50,000 SF on one contract) bid in 2018-2024 dollars, much of it outside union markets. A union subcontract of a few thousand SF carries more general conditions per SF, a union labor package and escalation, so 1.5x-2.5x the public high is normal; above that, look for a quantity or rate error.');
      const sd = systems.filter(x => x.psf > 0);
      s2.addChart(pptx.ChartType.bar, [
        { name: 'This bid, all-in', labels: sd.map(x => x.name), values: sd.map(x => x.psf) },
        { name: 'Public DOT unit bid, high', labels: sd.map(x => x.name), values: sd.map(x => x.hi) },
      ], barOpts({ x: 0.5, y: 1.55, w: 8.2, h: 4.9, chartColors: [C.blue, C.orange], showLegend: true, dataLabelFormatCode: '$#,##0;($#,##0);' }));
      const t2 = [['System', 'Face SF', 'Price', '$ / SF']].concat(sd.map(x => [x.name, n0(x.face), usd(x.price), fm(x.psf, '$#,##0')]));
      table(s2, t2, { x: 8.95, y: 1.7, w: 3.8, colW: [1.55, 0.7, 0.95, 0.6], right: [1, 2, 3], rowH: 0.42, fontSize: 9.5 });
      note(s2, 'Public unit bids: Tennessee DOT research report RES2021-11, Table I (WV, TX, WI, AR averages) and TxDOT contract estimates. Modular block walls have no separate public series.');

      const segs = segmentTable();
      if (segs.length) {
        const s3 = slide('How each segment is priced', `The wall itself is ${segs.map(x => Math.round(x.wallShare * 100)).sort((a, b) => a - b).filter((v, i, a) => i === 0 || i === a.length - 1).join(' to ')}% of direct cost`,
          'Every estimate line is a quantity from the wall geometry times crew-hours per unit at the burdened union crew rate, plus equipment, materials and subcontracts. Lines are allocated to walls by quantity, with labor and equipment weighted by each wall\'s site-difficulty factor.');
        const rows = [['$ per SF of exposed face'].concat(segs.map(x => x.label))];
        SEGS.forEach((nmS, i) => rows.push([nmS].concat(segs.map(x => (x.per[i] ? '$' + x.per[i] : '–')))));
        rows.push(['Direct cost'].concat(segs.map(x => '$' + x.direct)));
        rows.push(['GC, contingency, overhead, profit and bond'].concat(segs.map(x => '$' + x.markup)));
        rows.push(['All-in price per SF of face'].concat(segs.map(x => '$' + x.allin)));
        const wcol = (12.1 - 5.3) / segs.length;
        table(s3, rows, { x: 0.6, y: 1.6, w: 12.1, colW: [5.3].concat(segs.map(() => wcol)), right: segs.map((_, i) => i + 1), tot: [7, 9], rowH: 0.42, fontSize: 12.5 });
        note(s3, 'Each line = quantity × (crew-hours per unit × burdened crew rate + equipment) + materials + subcontracts. Figures are rounded so each column adds to its direct cost.', 6.4, 0.5);
      }
    }

    /* ================================================================ PROFITABILITY */
    if (on('profit') && M.names.PL_NetProfit) {
      const pf = 'Profitability';
      const at = n => (M.names[n] ? M.names[n][1] : 0);
      const irr = nm('PL_IRR_OH');
      const s = slide('Profitability', `${usd(nm('PL_NetProfit'))} net profit, ${pct1(nm('PL_NetPct'))} of the contract; ${pct1(nm('PL_PLoss'))} chance of a loss`,
        `Net profit is after general conditions, contingency, home-office overhead and the cost of financing working capital, with every contingency dollar spent. Expected profit gives back the contingency the register does not use on average (${nm('ContLevel')} carried vs the register mean). The chance of a loss combines the register with a ${fm(nm('PL_ProdSD'), '0%')} productivity uncertainty (normal approximation).`);
      const pl = [['Job P&L', 'Amount', '% of contract']];
      const tot = [];
      const add = (label, v, isTot) => { if (isTot) tot.push(pl.length); pl.push([label, usd(v), pct1(bid ? num(v) / bid : 0)]); };
      add('Contract value (bid price)', nm('PL_Rev'), true);
      add('Direct cost: labor, equipment, materials, subs', nm('PL_Direct'));
      add('Gross profit after direct cost', nm('PL_GP'), true);
      add('General conditions, small tools, insurance, bond, tax', num(nm('GC_Total')) + num(nm('SmallToolsAmt')) + num(nm('GL_Amt')) + num(nm('Bond_Amt')) + num(nm('GRT_Amt')));
      add(`Contingency (${nm('ContLevel')}), treated as spent`, nm('Contingency'));
      add('Contribution to overhead and profit', nm('PL_Contrib'), true);
      add('Home-office overhead', nm('OH_Amt'));
      add('Financing cost of working capital', nm('FinanceCost'));
      add('Net profit', nm('PL_NetProfit'), true);
      add('Expected net profit, risk-adjusted', nm('PL_ExpProfit'), true);
      table(s, pl, { x: 0.6, y: 1.65, w: 6.6, colW: [4.2, 1.35, 1.05], right: [1, 2], tot, rowH: 0.4, fontSize: 11.5 });
      const kx = [7.6, 10.25];
      kpi(s, kx[0], 1.75, 2.55, 'Break-even price', mny(nm('PL_BreakEven')), `Margin of safety ${pct1(nm('PL_MoS'))}`, true);
      kpi(s, kx[1], 1.75, 2.55, 'Productivity cushion', fm(nm('PL_BE_Prod'), '0%'), `More hours; ${fm(nm('PL_BE_ProdC'), '0%')} with contingency`);
      kpi(s, kx[0], 3.15, 2.55, 'Peak working capital', mny(nm('PeakCash')), `Return on it ${pct1(nm('PL_ROPC'))}`);
      kpi(s, kx[1], 3.15, 2.55, 'IRR after overhead', irr === 'n/a' ? 'n/a' : fm(irr, '0%'), `Annualized; hurdle ${fm(nm('PL_Hurdle'), '0%')}`);
      kpi(s, kx[0], 4.55, 2.55, 'Contribution / MH', usd2(nm('PL_ContribMH')), `Net profit ${usd2(nm('PL_ProfitMH'))} / MH`);
      kpi(s, kx[1], 4.55, 2.55, 'Walk-away price', mny(nm('PL_WalkAway')), 'Covers job cost, no overhead');
      note(s, `Profit range P10 ${usd(nm('PL_P10'))} to P90 ${usd(nm('PL_P90'))}. Company overhead rate ${pct1(nm('PL_CoOHRate'))} vs ${pct1(nm('PL_BidOHRate'))} recovered in this bid; bonding headroom after award ${usd(nm('PL_BondHead'))}.`, 6.15, 0.6);

      const t0 = at('PL_TornadoTop'), b0 = at('PL_BE_Prod');
      const tor = [];
      for (let i = 0; i < 7; i++) { const d = g(pf, t0 + i, 2); if (d) tor.push([String(d), num(g(pf, t0 + i, 3)), num(g(pf, t0 + i, 4))]); }
      const s2 = slide('What moves the profit', `${tor.length ? tor[0][0] : 'Price'} moves net profit the most; ${fm(nm('PL_Step'), '0%')} either way swings it ${usd(tor.length ? tor[0][2] - tor[0][1] : 0)}`,
        'Each driver moves on its own while the price stays fixed. Labor productivity moves labor, equipment and time-related general conditions together. The table shows how far each driver can go before net profit reaches zero.');
      if (tor.length) s2.addChart(pptx.ChartType.bar, [
        { name: 'Adverse', labels: tor.map(x => x[0]), values: tor.map(x => x[1]) },
        { name: 'Favorable', labels: tor.map(x => x[0]), values: tor.map(x => x[2]) },
      ], barOpts({ x: 0.5, y: 1.55, w: 7.4, h: 4.9, barGrouping: 'stacked', chartColors: [C.orange, C.blue], showLegend: true, showValue: false, valAxisLabelFormatCode: '$#,##0,"K"' }));
      const be = [['Break-even test', 'Profit only', 'With contingency']];
      const labels = ['Price cut', 'More labor hours', 'Wage & fringe', 'Material prices', 'Subcontract prices', 'Equipment rates'];
      const prow = at('PL_BE_Price');
      if (prow) {
        labels.forEach((l, i) => be.push([l, fm(g(pf, prow + i, 3), '0.0%'), fm(g(pf, prow + i, 4), '0.0%')]));
        be.push(['Weeks of overrun (GC)', fm(g(pf, prow + 6, 3), '0.0'), fm(g(pf, prow + 6, 4), '0.0')]);
      }
      table(s2, be, { x: 8.2, y: 1.7, w: 4.55, colW: [2.15, 1.2, 1.2], right: [1, 2], rowH: 0.42, fontSize: 10.5 });
      note(s2, `Net profit ${usd(nm('PL_NetProfit'))} before any driver moves. Profit + contingency applies when no register risk happens.`);
    }

    /* ================================================================ LABOR & MARKETS */
    if (on('labor')) {
      const cd = 'Chart Data';
      const m0 = findRow(SI[cd], 2, /^Trade$/, 48) + 1;
      const trades = [], mh = [];
      for (let r = m0; r < m0 + 8; r++) { if (!g(cd, r, 2)) continue; trades.push(String(g(cd, r, 2))); mh.push(num(g(cd, r, 3))); }
      const totalMH = mh.reduce((a, b) => a + b, 0) || 1;
      const lead = trades[mh.indexOf(Math.max(...mh))];
      const s = slide('Labor', `${n0(totalMH)} field man-hours; ${lead ? lead.toLowerCase() + 's carry ' + pct1(Math.max(...mh) / totalMH) : ''}`,
        `Burdened hourly cost = base wage + fringe benefits + payroll taxes and workers' compensation + overtime premium and other employer costs, for ${market} (${basis}${scale < 0.995 ? `, union scaling ${pct1(scale)}` : ''}).`);
      s.addChart(pptx.ChartType.bar, [{ name: 'Man-hours', labels: trades, values: mh }], barOpts({ x: 0.5, y: 1.55, w: 5.9, h: 5.0, dataLabelFormatCode: '#,##0', valAxisLabelFormatCode: '#,##0' }));
      const b0 = findRow(SI[cd], 2, /^Trade$/, m0 + 8) + 1;
      const comp = ['Base wage', 'Fringe benefits', 'Payroll taxes & WC', 'OT premium & other'];
      const lab = [], vals = [[], [], [], []];
      for (let r = b0; r < b0 + 8; r++) { if (!g(cd, r, 2)) continue; lab.push(String(g(cd, r, 2))); for (let j = 0; j < 4; j++) vals[j].push(num(g(cd, r, 3 + j))); }
      s.addChart(pptx.ChartType.bar, comp.map((n, j) => ({ name: n, labels: lab, values: vals[j] })), barOpts({
        x: 6.6, y: 1.55, w: 6.2, h: 5.0, barGrouping: 'stacked', chartColors: [C.navy, C.blue, C.sky, C.grey], showLegend: true, showValue: false, valAxisLabelFormatCode: '$#,##0',
      }));
      text(s, 'Man-hours by trade', { x: 0.6, y: 1.45, w: 5, h: 0.3, fontSize: 11, bold: true, color: C.navy });
      text(s, 'Burdened cost per hour by trade', { x: 6.7, y: 1.45, w: 5, h: 0.3, fontSize: 11, bold: true, color: C.navy });

      const mc = 'Market Compare', mrow = findRow(SI[mc], 2, /^Bid price/i, 17), prow = findRow(SI[mc], 2, /^Bid \$ \/ SF/i, 17), irow = findRow(SI[mc], 2, /^Index/i, 17);
      const mk = [];
      if (mrow) for (let c = 4; c <= 9; c++) { const v = num(g(mc, mrow, c)); if (v) mk.push({ name: String(g(mc, 5, c)).replace(/^([A-Z]{2}) \| (.*)$/, '$2, $1'), code: String(g(mc, 6, c)), v, psf: num(g(mc, prow, c)), idx: num(g(mc, irow, c)) }); }
      if (mk.length) {
        const lo = Math.min(...mk.map(x => x.v)), hi = Math.max(...mk.map(x => x.v));
        const s2 = slide('Union markets', `The same walls price from ${mny(lo)} to ${mny(hi)} across ${mk.length} markets`,
          'Market Compare re-prices the same quantities with each market\'s burdened rates, productivity factor, material and equipment location factors, sales tax, disposal and insurance. The last bar is a factor-based location (the project\'s, or the comparison location on that tab). Frost depth, local means and methods and trade jurisdiction are not re-run.');
        s2.addChart(pptx.ChartType.bar, [{ name: 'Bid price', labels: mk.map(x => x.name), values: mk.map(x => x.v) }], barOpts({
          x: 0.5, y: 1.55, w: 7.9, h: 4.9, chartColors: mk.map(x => (x.code === nm('SelMktCode') ? C.orange : C.blue)), valAxisLabelFormatCode: '$#,##0,"K"', dataLabelFormatCode: '$#,##0',
        }));
        const t = [['Market', 'Bid price', '$ / SF', 'Index']].concat(mk.map(x => [x.name, usd(x.v), fm(x.psf, '$#,##0'), fm(x.idx, '0.00')]));
        table(s2, t, { x: 8.6, y: 1.7, w: 4.15, colW: [1.75, 1.05, 0.7, 0.65], right: [1, 2, 3], rowH: 0.45, fontSize: 10 });
        note(s2, `Orange marks the market this bid is priced in (${market}). Spread between highest and lowest: ${usd(nm('MC_Spread'))} (${pct1(nm('MC_SpreadPct'))}).`);
      }
    }

    /* ================================================================ RISK, SCOPE, ALTERNATES */
    if (on('risk')) {
      const cd = 'Chart Data', r0 = findRow(SI[cd], 2, /^Risk$/, 70) + 1;
      const rk = [];
      for (let r = r0; r < r0 + 8; r++) { if (!g(cd, r, 2)) continue; rk.push([String(g(cd, r, 2)).slice(0, 48), num(g(cd, r, 3))]); }
      const s = slide('Risk and contingency', `Contingency ${usd(nm('Contingency'))} at ${nm('ContLevel')} of the risk register`,
        'Each risk has a probability and low, likely and high cost. Ground risks the owner carries are priced as bid-form unit prices instead of contingency.');
      s.addChart(pptx.ChartType.bar, [{ name: 'Expected value', labels: rk.map(x => x[0]), values: rk.map(x => x[1]) }], barOpts({ x: 4.3, y: 1.55, w: 8.5, h: 4.9 }));
      text(s, 'Top risks by expected value', { x: 4.4, y: 1.45, w: 6, h: 0.3, fontSize: 11, bold: true, color: C.navy });
      kpi(s, 0.6, 1.75, 3.5, 'Mean of carried risks', usd(nm('Risk_Mean')), `Standard deviation ${usd(nm('Risk_SD'))}`);
      kpi(s, 0.6, 3.15, 3.5, `Carried at ${nm('ContLevel')}`, usd(nm('Contingency')), `${pct1(nm('Risk_SelPct'))} of direct cost`, true);
      kpi(s, 0.6, 4.55, 3.5, 'P50 / P90', `${mny(nm('Risk_P50'))} / ${mny(nm('Risk_P90'))}`, 'Confidence levels you can select');

      const sc = 'Scope Checklist';
      const stat = [];
      for (let r = 7; r <= 16; r++) { const st = g(sc, r, 3); if (typeof st === 'string' && st && !/^Total/i.test(st)) stat.push([st, num(g(sc, r, 4)), num(g(sc, r, 5)), String(g(sc, r, 8) || '')]); }
      const verify = [];
      for (let r = 22; r <= 140; r++) if (g(sc, r, 5) === 'Verify') verify.push([String(g(sc, r, 4)), String(g(sc, r, 8) || '')]);
      const s2 = slide('Scope check', `${n0(nm('SC_Count'))} scope items checked; ${verify.length} to settle before bidding`,
        'Every item a union wall contractor pays for has a status and links to the line that prices it, so the checklist adds up to the bid price exactly.');
      const t = [['Status', 'Items', 'Amount', 'Meaning']].concat(stat.map(x => [x[0], n0(x[1]), x[2] ? usd(x[2]) : '–', x[3]]));
      table(s2, t, { x: 0.6, y: 1.6, w: 6.3, colW: [1.35, 0.65, 1.3, 3.0], right: [1, 2], rowH: 0.42, fontSize: 9.5 });
      text(s2, 'Open items (Verify)', { x: 7.2, y: 1.6, w: 5.5, h: 0.3, fontSize: 12, bold: true, color: C.navy });
      text(s2, verify.slice(0, 8).map(v => ({ text: v[0], options: { bullet: { indent: 16 }, breakLine: true } })), { x: 7.2, y: 1.95, w: 5.5, h: 4.4, fontSize: 12, paraSpaceAfter: 6 });

      const av = 'Alternates & VE';
      const alts = [], ups = [];
      for (let r = 6; r <= 13; r++) { const id = g(av, r, 2); if (typeof id === 'string' && /^(ALT|VE)-/.test(id)) alts.push([id, String(g(av, r, 3)).slice(0, 70), String(g(av, r, 4)), usd(g(av, r, 9))]); }
      const u0 = findRow(SI[av], 2, /^ID$/, 20) + 1;
      for (let r = u0; r <= u0 + 14; r++) { const id = g(av, r, 2); if (typeof id === 'string' && /^UP-/.test(id)) ups.push([id, String(g(av, r, 3)).slice(0, 52), String(g(av, r, 4)), usd2(g(av, r, 9))]); }
      if (alts.length || ups.length) {
        const s3 = slide('Alternates and bid-form unit prices', `${alts.length} priced options and ${ups.length} unit prices for the bid form`,
          'Alternates are priced with the full markup on their direct cost. Unit prices carry overhead, profit, insurance and bond but not general conditions or contingency.');
        if (alts.length) table(s3, [['ID', 'Alternate or value engineering', 'Type', 'Price change']].concat(alts), { x: 0.6, y: 1.6, w: 6.2, colW: [0.7, 3.8, 0.7, 1.0], right: [3], rowH: 0.48, fontSize: 9 });
        if (ups.length) table(s3, [['ID', 'Unit price item', 'Unit', 'Price']].concat(ups), { x: 7.0, y: 1.6, w: 5.75, colW: [0.65, 3.4, 0.6, 1.1], right: [3], rowH: 0.38, fontSize: 9 });
      }
    }

    /* ================================================================ SCHEDULE & PROCUREMENT */
    if (on('schedule')) {
      const bp = 'Build Plan & Procurement';
      const ph = [];
      const bpn = M.names.BP_Name, bp0 = bpn ? bpn[1] : 11, bp1 = bpn ? bpn[3] : 19;   // every phase row, however many there are
      for (let r = bp0; r <= bp1; r++) { const n = g(bp, r, 3), st = g(bp, r, 4), fi = g(bp, r, 5); if (typeof n === 'string' && typeof st === 'number' && typeof fi === 'number') ph.push({ num: String(g(bp, r, 2)), name: n, st, fi, wk: num(g(bp, r, 6)), work: String(g(bp, r, 7) || ''), hold: String(g(bp, r, 13) || '') }); }
      if (ph.length) {
        const award = num(nm('AwardDate')), finish = num(nm('FieldFinish'));
        const s = slide('Phased build-out', `${n0(nm('AwardToSC'))} weeks from award to substantial completion`,
          `Award ${date(award)}; field start ${date(nm('FieldStart'))}; substantial completion ${date(finish)}; retainage released ${date(nm('RetRelease'))}. Wall durations come from the estimate's crew-hours.`);
        const x0 = 4.2, x1 = 12.75, y0 = 1.95, rowH = Math.min(0.46, 4.15 / Math.max(1, ph.length));   // a pavers phase makes ten rows: keep clear of the note
        const t0 = Date.UTC(W.toDate(award).getUTCFullYear(), W.toDate(award).getUTCMonth(), 1);
        const tEnd = W.toDate(finish); const t1 = Date.UTC(tEnd.getUTCFullYear(), tEnd.getUTCMonth() + 1, 1);
        const s0 = W.toSerial(t0), s1 = W.toSerial(t1);
        const X = v => x0 + (v - s0) / (s1 - s0) * (x1 - x0);
        for (let d = new Date(t0); d.getTime() < t1; d.setUTCMonth(d.getUTCMonth() + 1)) {
          const sv = W.toSerial(d.getTime()), nx = new Date(d); nx.setUTCMonth(nx.getUTCMonth() + 1);
          s.addShape(pptx.ShapeType.line, { x: X(sv), y: y0 - 0.35, w: 0, h: rowH * ph.length + 0.45, line: { color: C.rule, width: 0.75 } });
          text(s, fm(sv, 'mmm'), { x: X(sv) + 0.05, y: y0 - 0.38, w: Math.max(0.4, X(W.toSerial(nx.getTime())) - X(sv) - 0.1), h: 0.28, fontSize: 10, color: C.muted });
        }
        ph.forEach((p, i) => {
          const y = y0 + i * rowH;
          text(s, `${p.num} · ${p.name.replace(/ - /, ': ')}`, { x: 0.6, y: y + 0.06, w: 3.5, h: 0.34, fontSize: 10.5, color: C.navy, fit: 'shrink' });
          const pre = /^0$/.test(p.num);
          s.addShape(pptx.ShapeType.rect, { x: X(p.st), y: y + 0.09, w: Math.max(0.06, X(p.fi + 1) - X(p.st)), h: 0.28, fill: { color: pre ? C.orange : C.blue }, line: { color: pre ? C.orange : C.blue, width: 0 } });
          const fitsRight = X(p.fi + 1) + 0.08 + 1.4 <= x1 + 0.05;
          text(s, `${date(p.st, 'mmm d')} – ${date(p.fi, 'mmm d')}`, { x: fitsRight ? X(p.fi + 1) + 0.08 : X(p.st) - 0.08 - 1.4, y: y + 0.08, w: 1.4, h: 0.3, fontSize: 9, color: C.muted, align: fitsRight ? 'left' : 'right' });
        });
        const yl = y0 + ph.length * rowH + 0.15;
        const ms = [[award, 'Award'], [num(nm('FieldStart')), 'Mobilize'], [finish, 'Substantial completion']];
        ms.forEach(([v, l], i) => {
          s.addShape(pptx.ShapeType.diamond, { x: X(v) - 0.09, y: yl, w: 0.18, h: 0.18, fill: { color: C.navy }, line: { color: C.navy, width: 0 } });
          const last = i === ms.length - 1;
          text(s, `${l} ${date(v, 'mmm d')}`, { x: last ? X(v) - 0.14 - 2.6 : X(v) + 0.14, y: yl - 0.04, w: 2.6, h: 0.28, fontSize: 9.5, color: C.navy, bold: true, align: last ? 'right' : 'left' });
        });
        note(s, `Orange: preconstruction (contract, submittals, long-lead orders, permits). Blue: field work. Retainage of ${usd(nm('CF_RetTotal'))} is released ${date(nm('RetRelease'))}.`, 6.45);

        // two slides so the table stays readable when presented
        const cut = Math.min(ph.length, Math.max(1, Math.ceil(ph.length * 0.45)));
        [ph.slice(0, cut), ph.slice(cut)].filter(part => part.length).forEach((part, k, all) => {
          const s2 = slide(`Phase by phase${all.length > 1 ? ` · ${k + 1} of ${all.length}` : ''}`, k === 0 ? 'Work, crews and hold points for each phase' : 'Walls, restoration and closeout',
            'Hold points are inspections or approvals the next step waits for; they should appear in the contract schedule.');
          const rows = [['Phase', 'Dates', 'Main work and crews', 'Hold points']].concat(part.map(p => [`${p.num} · ${p.name.replace(/ - /, ': ')}`, `${date(p.st, 'mmm d')} – ${date(p.fi, 'mmm d')}\n${p.wk} week${p.wk === 1 ? '' : 's'}`, p.work, p.hold]));
          table(s2, rows, { x: 0.6, y: 1.6, w: 12.1, colW: [2.3, 1.3, 5.6, 2.9], rowH: [0.34].concat(part.map(() => 0.6)), fontSize: 10.5 });
        });
      }
      const pr = [];
      for (let r = 27; r <= 45; r++) { const it = g(bp, r, 3), st = g(bp, r, 14); if (typeof it === 'string' && typeof st === 'string' && st !== 'N/A' && st !== '') pr.push({ it, need: g(bp, r, 10), ord: g(bp, r, 11), start: g(bp, r, 12), fl: num(g(bp, r, 13)), st }); }
      if (pr.length) {
        const tight = pr.filter(p => p.st !== 'OK');
        const s3 = slide('Procurement and lead times', tight.length ? `${tight.length} orders have less than ${n0(nm('TightWks'))} weeks of float from award` : 'Every long-lead item arrives in time',
          'Each item is scheduled backward from the day its wall needs it: fabrication and delivery, engineer review, then submittal preparation. Float is the time between award and the latest start.');
        const stCell = st => ({ text: st, options: { bold: true, align: 'center', color: st === 'OK' ? C.good : st === 'LATE' ? C.bad : C.warn, fill: { color: st === 'OK' ? C.okBg : st === 'LATE' ? C.badBg : C.warnBg } } });
        const rows = [['Item', 'Need on site', 'Order by', 'Start submittal', 'Float (wks)', 'Status']].concat(pr.map(p => [p.it, date(p.need, 'mmm d'), date(p.ord, 'mmm d'), date(p.start, 'mmm d'), fm(p.fl, '0.0'), stCell(p.st)]));
        table(s3, rows, { x: 0.6, y: 1.6, w: 12.1, colW: [5.0, 1.45, 1.35, 1.6, 1.3, 1.4], right: [1, 2, 3, 4], rowH: 0.36, fontSize: 11 });
        note(s3, 'Market lead times, 2026: rebar mills 4–10 weeks (SteelOrbis; Independent Steel Alliance); fabricated rebar about 15 business days after approved shop drawings (Linbeck, Q4 2025); structural mills 10–12-week rolling intervals (Skanska) and allocations (AGC, Oct 2026). Other durations are planning assumptions.', 6.25, 0.6);
      }
    }

    /* ================================================================ CASH & CHECKS */
    if (on('cash')) {
      const cd = 'Chart Data', r0 = findRow(SI[cd], 2, /^Month$/, 30) + 1;
      const lab = [], cost = [], bill = [], cash = [];
      let last = 0;
      for (let r = r0; r < r0 + 18; r++) { const m = g(cd, r, 2); if (typeof m !== 'number') continue; lab.push(fm(m, 'mmm yy')); cost.push(num(g(cd, r, 3))); bill.push(num(g(cd, r, 4))); cash.push(num(g(cd, r, 5))); }
      for (let i = 1; i < cash.length; i++) if (Math.abs(cash[i] - cash[i - 1]) > 0.5 || Math.abs(cost[i] - cost[i - 1]) > 0.5) last = i;
      const n = Math.min(cash.length, last + 2);
      const s = slide('Cash flow', `Peak working capital ${usd(nm('PeakCash'))}`, `Owner pays ${n0(nm('PayLag'))} months after billing, with ${fm(nm('Ret_Pct'), '0%')} retainage released ${n0(nm('RetLag'))} months after completion. Financing at ${fm(nm('CapRate'), '0.0%')} would cost ${usd(nm('FinanceCost'))}.`);
      s.addChart(pptx.ChartType.line, [
        { name: 'Cumulative cost', labels: lab.slice(0, n), values: cost.slice(0, n) },
        { name: 'Cumulative billing', labels: lab.slice(0, n), values: bill.slice(0, n) },
        { name: 'Cash position', labels: lab.slice(0, n), values: cash.slice(0, n) },
      ], { x: 0.5, y: 1.55, w: 8.4, h: 5.0, chartColors: [C.navy, C.blue, C.orange], lineSize: 2.5, lineDataSymbol: 'none', showLegend: true, legendPos: 'b', legendFontFace: BF, legendFontSize: 10,
        catAxisLabelFontFace: BF, catAxisLabelFontSize: 9, valAxisLabelFontFace: BF, valAxisLabelFontSize: 9, valAxisLabelFormatCode: '$#,##0,"K"', valGridLine: { color: 'E5E8EB', size: 0.5 }, catGridLine: { style: 'none' } });
      kpi(s, 9.2, 1.75, 3.6, 'Peak working capital', usd(nm('PeakCash')), 'Lowest cumulative cash position', true);
      kpi(s, 9.2, 3.15, 3.6, 'Retainage held', usd(nm('CF_RetTotal')), `Released ${date(nm('RetRelease'))}`);
      kpi(s, 9.2, 4.55, 3.6, `Financing at ${fm(nm('CapRate'), '0.0%')}`, usd(nm('FinanceCost')), num(nm('FinanceAdd')) ? 'Included in the bid' : 'Not included in the bid');

      const ck = 'Model Checks', rows = [['#', 'Check', 'Value', 'Status']];
      for (let r = 5; r <= 40; r++) { const st = g(ck, r, 5); if (st !== 'PASS' && st !== 'CHECK' && st !== 'FAIL') continue; if (!g(ck, r, 2)) continue; rows.push([String(g(ck, r, 2)), String(g(ck, r, 3)), n0(g(ck, r, 4)), { text: st, options: { bold: true, align: 'center', color: st === 'PASS' ? C.good : st === 'FAIL' ? C.bad : C.warn, fill: { color: st === 'PASS' ? C.okBg : st === 'FAIL' ? C.badBg : C.warnBg } } }]); }
      const s2 = slide('Model checks', `${n0(nm('Checks_Pass'))} of ${n0(nm('Checks_Count'))} integrity checks pass`, 'Warnings (CHECK) are planned items to settle before bidding; a FAIL means a number does not tie out.');
      table(s2, rows, { x: 0.6, y: 1.5, w: 12.1, colW: [0.5, 9.2, 1.1, 1.3], right: [2], rowH: Math.min(0.3, 5.3 / rows.length), fontSize: rows.length > 20 ? 9 : 10.5 });
    }

    /* ================================================================ FIELD GUIDE */
    if (on('guide')) {
      const figs = root.WALL_FIGS || {};
      const sp = {};
      systems.forEach(x => { sp[x.name] = x.psf; });
      const s = slide('Field guide · how retaining walls work', 'Four wall systems, four ways to hold back soil', 'Every wall has a foundation, the wall itself, drainage, backfill and the ground behind it; the system decides who builds it, in what order, and how it is priced.');
      const cards = [['CIP cantilever', 'CIP Cantilever', 'Reinforced concrete stem on a wide footing; the soil over the heel holds it in place.', '4–20 ft · cut or fill on tight sites · finished faces', 'Carpenters, ironworkers, masons, laborers, operators'],
        ['SRW / geogrid', 'SRW / Geogrid (MSE)', 'Stacked concrete units tied into layers of geogrid; the reinforced block of soil is the wall.', '3–20 ft · fill walls with room for the grid zone', 'Laborers and operators; setting varies by local'],
        ['Soldier pile', 'Soldier Pile & Lagging', 'Steel H-piles in drilled shafts with lagging between them; the embedded piles resist the soil.', '8–25 ft · cuts next to rail, roads or buildings', 'Pile drivers, operators and laborers'],
        ['Modular block', 'Modular Block Gravity', 'Large precast blocks heavy enough to resist the soil by their own weight, set by excavator.', '3–12 ft · low to mid-height walls built fast', 'Laborers and operators']];
      cards.forEach((c, i) => {
        const x = 0.6 + (i % 2) * 6.15, y = 1.6 + Math.floor(i / 2) * 2.55;
        s.addShape(pptx.ShapeType.rect, { x, y, w: 5.95, h: 2.35, fill: { color: 'FCFCFA' }, line: { color: C.rule, width: 0.75 } });
        s.addShape(pptx.ShapeType.rect, { x, y, w: 5.95, h: 0.07, fill: { color: C.blue }, line: { color: C.blue, width: 0 } });
        text(s, c[0], { x: x + 0.25, y: y + 0.25, w: 3.5, h: 0.5, fontFace: HF, fontSize: 24, bold: true, color: C.navy });
        text(s, sp[c[1]] ? fm(sp[c[1]], '$#,##0') + ' / SF' : 'not in this bid', { x: x + 3.6, y: y + 0.25, w: 2.1, h: 0.5, fontFace: HF, fontSize: 22, bold: true, color: C.navy, align: 'right' });
        text(s, c[2], { x: x + 0.25, y: y + 0.85, w: 5.45, h: 0.65, fontSize: 12.5 });
        text(s, c[3] + '\n' + c[4], { x: x + 0.25, y: y + 1.5, w: 5.45, h: 0.7, fontSize: 11, color: C.muted });
      });
      const SYSD = [
        ['cip', 'CIP Cantilever', 'Cast-in-place cantilever: the stem drives the cost', ['Excavate the back-cut to subgrade; place the mud mat', 'Form, tie rebar and pour the footing with its shear key', 'Gang-form the stem, set rebar and waterstop, pump the pour', 'Strip forms, rub the exposed face, dampproof the back', 'Place drain stone, fabric, underdrain and outlets', 'Backfill in 8-inch lifts, test each lift, restore grade'], [['Stem forms', ['E22', 'E23'], 'SFCA'], ['Stem rebar, placed', ['E25'], 'ton'], ['Stem concrete', ['E28'], 'CY']]],
        ['srw', 'SRW / Geogrid (MSE)', 'SRW / geogrid: the reinforced soil is the wall', ['Excavate to the base of the grid zone; compact the subgrade', 'Build the compacted aggregate leveling pad to line and grade', 'Set the buried first course; fill cores; lay the underdrain', 'Lay geogrid at each design layer; compact fill in 8-inch lifts', 'Repeat courses and grid layers to the top of the wall', 'Glue the cap units; finish grade and seed behind the wall'], [['SRW units, set', ['E36'], 'SF'], ['Geogrid, placed', ['E38'], 'SY'], ['Reinforced fill', ['E39'], 'CY']]],
        ['pile', 'Soldier Pile & Lagging', 'Soldier pile and lagging: built from the top down', ['Test-pit utilities; drill 30-inch shafts, cased where soils cave', 'Set the HP pile, align and brace it; concrete the shaft', 'Excavate the face in 4–5 ft lifts as the wall is exposed', 'Set precast lagging and drainage geocomposite in each lift', 'Form, reinforce and pour the cap beam over the piles', 'Grade the toe; railroad flagging and monitoring throughout'], [['Drilled shaft', ['E41'], 'LF'], ['HP piles, furnished', ['E43'], 'ton'], ['Precast lagging', ['E49'], 'SF']]],
        ['block', 'Modular Block Gravity', 'Modular block gravity: the weight does the work', ['Excavate and compact the subgrade below the leveling pad', 'Build the aggregate leveling pad to exact line and grade', 'Set the first course with an excavator and lifting clutch', 'Place drain stone and the underdrain behind each course', 'Backfill and compact behind the course, then set the next', 'Finish with the top course, final grade and seeding'], [['Blocks, furnished', ['E59'], 'each'], ['Set by excavator', ['E57'], 'each'], ['Leveling pad', ['E55'], 'LF']]],
      ];
      SYSD.forEach(([key, type, ttl, steps, rates], i) => {
        const sl = slide(`Field guide · wall system ${i + 1} of 4`, ttl, 'Numbers on the drawing match the build sequence. Rates are this estimate\'s direct cost per unit, before general conditions and markups.');
        if (figs[key]) sl.addImage({ data: figs[key], x: 0.55, y: 1.55, w: 5.4, h: 4.556 });
        text(sl, 'Build sequence', { x: 6.3, y: 1.55, w: 6.4, h: 0.3, fontSize: 12, bold: true, color: C.navy });
        steps.forEach((st, j) => {
          const y = 1.95 + j * 0.47;
          sl.addShape(pptx.ShapeType.ellipse, { x: 6.3, y, w: 0.34, h: 0.34, fill: { color: C.navy }, line: { color: C.navy, width: 0 } });
          text(sl, String(j + 1), { x: 6.3, y: y + 0.02, w: 0.34, h: 0.3, fontSize: 11, bold: true, color: 'FFFFFF', align: 'center' });
          text(sl, st, { x: 6.8, y: y + 0.03, w: 6.0, h: 0.32, fontSize: 12 });
        });
        text(sl, 'How it is priced: this estimate, direct cost', { x: 6.3, y: 4.9, w: 6.4, h: 0.3, fontSize: 12, bold: true, color: C.navy });
        rates.forEach(([lbl, ids, unit], j) => {
          let tot = 0, qty = 0;
          ids.forEach((id, k) => { const lr = lineRate(id); if (k === 0) { qty = lr.total && lr.rate ? lr.total / lr.rate : 0; } tot += lr.total; });
          const v = qty ? tot / qty : 0;
          const x = 6.3 + j * 2.17;
          sl.addShape(pptx.ShapeType.rect, { x, y: 5.28, w: 2.05, h: 0.95, fill: { color: 'FCFCFA' }, line: { color: C.rule, width: 0.75 } });
          sl.addShape(pptx.ShapeType.rect, { x, y: 5.28, w: 2.05, h: 0.06, fill: { color: C.blue }, line: { color: C.blue, width: 0 } });
          text(sl, lbl, { x: x + 0.12, y: 5.4, w: 1.85, h: 0.28, fontSize: 10, color: C.muted });
          text(sl, v ? `${v >= 100 ? fm(v, '$#,##0') : usd2(v)} / ${unit}` : 'not in this bid', { x: x + 0.12, y: 5.68, w: 1.9, h: 0.42, fontFace: HF, fontSize: 18, bold: true, color: C.navy });
        });
        const x = systems.find(y => y.name === type);
        note(sl, x ? `All-in price for this system in the bid: ${fm(x.psf, '$#,##0')} per SF of face over ${n0(x.face)} SF.` : 'This system is not used in the current bid.', 6.4);
      });
      const pr = slide('Plan review · drawings and specifications', 'Ten things to check on the drawings before pricing', 'Anything unresolved becomes a Verify item on the Scope Checklist.');
      const checks = [['Who designs the wall', 'Engineer of record or delegated design; delegated walls add a stamped design and field certification.'], ['Heights and lengths', 'Top- and bottom-of-wall elevations on the profile must match the grading plan; note buried height.'],
        ['Footing and foundation', 'Footing width, key and embedment; bearing pressure and any undercut-and-replace note.'], ['Reinforcing', 'Bar sizes, spacing and laps set pounds per CY; epoxy or galvanized coating adds cost and lead time.'],
        ['Drainage', 'Drain zone width, underdrain size, outlet spacing and where it discharges; weep holes on the face.'], ['Backfill specification', 'Select imported fill or site soil, compaction percentage, lift thickness and test frequency.'],
        ['Utilities and obstructions', 'Crossings under footings or through the pile line; test pits required before any drilling.'], ['Room to build', 'Space for a safe back-cut, or shoring next to roads, rail, buildings and walks; staging and access.'],
        ['Finishes and add-ons', 'Form liner or rubbed finish, coping, fence or railing on top, joints and sealant.'], ['Specs and front end', 'Who tests, tolerances, work hours, railroad or agency rules, liquidated damages and wage rates.']];
      checks.forEach(([h, t], i) => {
        const x = 0.6 + Math.floor(i / 5) * 6.15, y = 1.6 + (i % 5) * 0.98;
        text(pr, String(i + 1), { x, y, w: 0.5, h: 0.5, fontFace: HF, fontSize: 24, bold: true, color: C.bluet });
        text(pr, [{ text: h, options: { bold: true, color: C.navy, breakLine: true } }, { text: t }], { x: x + 0.55, y, w: 5.4, h: 0.9, fontSize: 12 });
      });
      const imp = lineRate('E14').rate, exp = lineRate('E13').rate;
      const gt = slide('Plan review · geotechnical report', 'Reading the soil report: what changes the price', 'If the report is missing, preliminary or old, price rock, groundwater and undercut as unit prices and mark the geotechnical review Verify.');
      const rows = [['Report item', 'What to look for', 'Where it lands in the bid'], ['Boring logs', 'Borings at each wall; layers, N-values, rock', `Rock unit price (${usd2(nm('UPB_Rock'))}/CY); drill method, casing`], ['Groundwater', 'Water in borings, seasonal high, perched water', `Dewatering unit price (${usd(nm('UPB_Dewater'))}/day); wet shaft pours`],
        ['Bearing capacity', 'Allowable bearing; soft, organic or fill soils', `Footing width; undercut unit price (${usd2(nm('UPB_Undercut'))}/CY)`], ['Design parameters', 'Unit weight, friction angle, earth pressures', 'Footing size, pile depth, grid length'],
        ['Backfill reuse', 'Can excavated soil go back as backfill?', `Import ${usd2(imp)}/CY and export ${usd2(exp)}/CY, or reuse`], ['Global stability', 'Slope and settlement checks behind the wall', 'Longer grid, deeper piles, staged fill'],
        ['Frost and seismic', 'Frost depth, seismic site class', 'Footing depth; design loads'], ['Soil chemistry', 'pH, resistivity, sulfates, chlorides', 'Coated steel, cement type, more cover'],
        ['Temporary cuts', 'OSHA soil type, safe back-cut slopes', 'Excavation volume or shoring'], ['Inspection and testing', 'Subgrade sign-off, compaction, shaft checks', 'Testing budget; schedule hold points']];
      table(gt, rows, { x: 0.6, y: 1.55, w: 12.1, colW: [2.5, 4.9, 4.7], rowH: 0.43, fontSize: 11.5 });
      const lt = slide('Procurement · lead times for critical items', 'Lead times to plan on: steel and precast first', 'Award to site = submittal preparation, engineer review, then fabrication and delivery, as planned on the Build Plan & Procurement tab.');
      const lrows = [['Item', 'What drives it in 2026'], ['Reinforcing steel', 'Mill lead times 4–10 weeks; fabricators about 15 business days after approval'], ['HP soldier piles', 'Mills stretched rolling cycles to 10–12 weeks; buy from distributor stock'],
        ['Precast lagging', 'Casting is scheduled only from approved shop drawings; prices up 10.5%'], ['Epoxy-coated rebar', 'Coating adds a step before fabrication; confirm with a certified plant'],
        ['Railroad entry', 'Apply at award with the stamped work plan; review varies by railroad'], ['SRW units and caps', 'Delegated design comes first; standard units from regional stock'],
        ['Large precast blocks', 'Made to order by the block licensee after design approval'], ['Mixes, drainage, geogrid', 'Stock items; approval of the mixes and the specified grid is the lead']];
      table(lt, lrows, { x: 0.6, y: 1.55, w: 12.1, colW: [3.0, 9.1], rowH: 0.45, fontSize: 12 });
      note(lt, 'Sources: SteelOrbis and Independent Steel Alliance (rebar mills, 2026); Linbeck (rebar fabrication, Q4 2025); Skanska Spring 2026 and AGC Data DIGest Oct 2026 (structural steel); Heldenfels and AGC Construction Inflation Alert Oct 2026 (precast). Rows without a source are planning assumptions to confirm with suppliers.', 5.75, 0.7);
    }

    const out = await pptx.write({ outputType: ctx.outputType || 'blob' });
    return { blob: out, slides: count };
  }
  root.WallDeck = { build };
  if (typeof module !== 'undefined' && module.exports) module.exports = { build };
})(typeof window !== 'undefined' ? window : globalThis);
