/* Bidline's two PowerPoint exports, the same for every project type, built with PptxGenJS (shell/lib/pptxgen.bundle.js):
     BidDeck.proposal(brief)  a client proposal deck: the project, the price, scope, allowances and alternates, schedule
     BidDeck.status(brief)    a monthly owner status deck: cost report, earned value, change orders, contingency and risk
   Each model page turns its own workbook into the same "brief" (see brief fields below); a slide with nothing to show is
   left out rather than shown empty. Both return a Blob (.pptx). Browser global: window.BidDeck. */
(function (root) {
  'use strict';
  const C = { navy: '14213D', navy2: '1E3A5F', blue: '2563EB', blueT: '1D4ED8', sky: '93C5FD', orange: 'EB6834', body: '334155', muted: '64748B',
    rule: 'E2E8F0', alt: 'F1F5F9', tot: 'DBEAFE', light: 'FFFFFF', pale: 'F8FAFC', good: '15803D', goodBg: 'DCFCE7', bad: 'B42318', badBg: 'FEE2E2', warn: '9A6700', warnBg: 'FEF3C7' };
  const F = 'Segoe UI';
  const isNum = v => typeof v === 'number' && isFinite(v);
  const money = v => (isNum(v) ? (v < 0 ? '(' : '') + '$' + Math.round(Math.abs(v)).toLocaleString('en-US') + (v < 0 ? ')' : '') : '—');
  const mm = v => { if (!isNum(v)) return '—'; const a = Math.abs(v), s = v < 0 ? '−' : ''; return a >= 1e9 ? s + '$' + (a / 1e9).toFixed(2) + 'B' : a >= 1e6 ? s + '$' + (a / 1e6).toFixed(a >= 1e8 ? 0 : 1) + 'M' : a >= 1e4 ? s + '$' + Math.round(a / 1e3) + 'K' : money(v); };
  const pct = (v, d = 1) => (isNum(v) ? (v * 100).toFixed(d) + '%' : '—');
  const XL0 = Date.UTC(1899, 11, 30);
  const toDate = v => (isNum(v) ? new Date(XL0 + Math.round(v) * 864e5) : typeof v === 'string' && /^\d{4}-\d{2}-\d{2}/.test(v) ? new Date(v.slice(0, 10) + 'T00:00:00Z') : v instanceof Date ? v : null);
  const dstr = v => { const d = toDate(v); return d && !isNaN(d) ? d.toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' }) : (v ? String(v) : '—'); };
  const today = () => new Date().toLocaleDateString('en-US', { month: 'long', day: 'numeric', year: 'numeric' });
  const clip = (s, n) => { s = String(s === null || s === undefined ? '' : s).replace(/\s+/g, ' ').trim(); return s.length > n ? s.slice(0, n - 1) + '…' : s; };

  function deck(brief, kind) {
    const PptxGenJS = root.PptxGenJS;
    if (typeof PptxGenJS !== 'function') throw new Error('the PowerPoint library did not load');
    const pptx = new PptxGenJS();
    pptx.layout = 'LAYOUT_WIDE';   // 13.33 x 7.5 in
    const P = brief.project || {};
    pptx.author = P.preparedBy || ''; pptx.company = P.preparedBy || ''; pptx.title = `${P.name || 'Project'} — ${kind}`;
    const footer = [P.name, P.location, P.preparedBy].filter(Boolean).join(' · ');
    pptx.defineSlideMaster({ title: 'BODY', background: { color: C.light },
      objects: [{ rect: { x: 0, y: 0, w: 13.33, h: 0.12, fill: { color: C.blue } } },
        { text: { text: footer, options: { x: 0.6, y: 7.0, w: 10.6, h: 0.3, fontFace: F, fontSize: 9, color: C.muted } } }],
      slideNumber: { x: 12.2, y: 7.0, w: 0.55, h: 0.3, fontFace: F, fontSize: 9, color: C.muted, align: 'right' } });
    pptx.defineSlideMaster({ title: 'DARK', background: { color: C.navy } });
    const S = { pptx };
    S.slide = (eyebrow, title, master = 'BODY') => {
      const s = pptx.addSlide({ masterName: master });
      if (eyebrow) s.addText(eyebrow.toUpperCase(), { x: 0.6, y: 0.4, w: 12.1, h: 0.3, fontFace: F, fontSize: 11, bold: true, color: master === 'DARK' ? C.sky : C.blueT, charSpacing: 1.5, margin: 0 });
      if (title) s.addText(title, { x: 0.6, y: 0.72, w: 12.1, h: 0.7, fontFace: F, fontSize: 28, bold: true, color: master === 'DARK' ? 'FFFFFF' : C.navy, margin: 0, valign: 'top' });
      return s;
    };
    S.text = (s, t, o) => s.addText(t, Object.assign({ fontFace: F, fontSize: 13, color: C.body, margin: 0, valign: 'top' }, o));
    S.kpi = (s, x, y, w, label, value, sub, tone) => {
      s.addShape(pptx.ShapeType.roundRect, { x, y, w, h: 1.2, fill: { color: C.pale }, line: { color: C.rule, width: 0.75 }, rectRadius: 0.08 });
      s.addShape(pptx.ShapeType.rect, { x, y: y + 0.18, w: 0.06, h: 0.84, fill: { color: tone === 'bad' ? C.bad : tone === 'good' ? C.good : C.blue }, line: { width: 0, color: C.blue } });
      S.text(s, label, { x: x + 0.22, y: y + 0.14, w: w - 0.32, h: 0.28, fontSize: 10.5, color: C.muted, bold: true });
      S.text(s, value, { x: x + 0.22, y: y + 0.4, w: w - 0.32, h: 0.46, fontSize: 22, bold: true, color: tone === 'bad' ? C.bad : tone === 'good' ? C.good : C.navy, fit: 'shrink' });
      if (sub) S.text(s, sub, { x: x + 0.22, y: y + 0.86, w: w - 0.32, h: 0.26, fontSize: 9.5, color: C.muted });
    };
    S.kpiRow = (s, items, y = 1.6) => {
      const list = items.filter(Boolean).slice(0, 6); if (!list.length) return;
      const gap = 0.2, w = (12.13 - gap * (list.length - 1)) / list.length;
      list.forEach((k, i) => S.kpi(s, 0.6 + i * (w + gap), y, w, k.label, k.value, k.sub, k.tone));
    };
    // rows: arrays; first row is the header. o: {x,y,w,colW,right:[cols],tot:[rows],fontSize,rowH}
    S.table = (s, rows, o) => {
      const right = new Set(o.right || []), tot = new Set(o.tot || []), fs = o.fontSize || 11;
      const data = rows.map((row, i) => row.map((cell, j) => {
        const base = cell && typeof cell === 'object' && cell.text !== undefined ? cell : { text: cell === null || cell === undefined ? '' : String(cell) };
        const opt = Object.assign({ fontFace: F, fontSize: fs, color: C.body, valign: 'middle', align: right.has(j) ? 'right' : 'left', margin: [0.04, 0.08, 0.04, 0.08] }, base.options || {});
        if (i === 0) Object.assign(opt, { bold: true, color: 'FFFFFF', fill: { color: C.navy }, fontSize: Math.max(fs - 1.5, 9) });
        else if (tot.has(i)) Object.assign(opt, { bold: true, fill: { color: C.tot } });
        else if (!opt.fill) opt.fill = { color: i % 2 === 0 ? C.alt : 'FFFFFF' };
        return { text: base.text, options: opt };
      }));
      s.addTable(data, { x: o.x, y: o.y, w: o.w, colW: o.colW, rowH: o.rowH || 0.3, border: { type: 'solid', pt: 0.5, color: C.rule }, autoPage: false });
    };
    S.bullets = (s, items, o) => {
      const list = items.filter(Boolean);
      if (!list.length) return;
      s.addText(list.map(t => ({ text: clip(t, o.max || 160), options: { bullet: { code: '25AA' }, paraSpaceAfter: 5 } })),
        Object.assign({ fontFace: F, fontSize: 12.5, color: C.body, valign: 'top', margin: 0.02 }, o));
    };
    S.box = (s, x, y, w, h, title) => {
      s.addShape(pptx.ShapeType.roundRect, { x, y, w, h, fill: { color: C.pale }, line: { color: C.rule, width: 0.75 }, rectRadius: 0.08 });
      if (title) S.text(s, title, { x: x + 0.25, y: y + 0.18, w: w - 0.5, h: 0.34, fontSize: 14, bold: true, color: C.navy });
    };
    S.gantt = (s, tasks, o) => {   // phases as bars on a month scale
      const t = tasks.map(x => Object.assign({}, x, { a: toDate(x.start), b: toDate(x.finish) })).filter(x => x.a && x.b && !isNaN(x.a) && !isNaN(x.b)).slice(0, o.max || 14);
      if (!t.length) return false;
      const lo = Math.min(...t.map(x => x.a.getTime())), hi = Math.max(...t.map(x => x.b.getTime())), span = Math.max(864e5, hi - lo);
      const LX = o.x, LW = o.labelW || 3.6, BX = LX + LW + 0.1, BW = o.w - LW - 0.1, rowH = Math.min(0.36, (o.h - 0.35) / t.length);
      const X = d => BX + (d - lo) / span * BW;
      const months = span / (30.4 * 864e5), step = months > 48 ? 6 : months > 24 ? 3 : months > 10 ? 2 : 1;
      const d = new Date(lo); d.setUTCDate(1);
      while (d.getTime() <= hi) {
        if (d.getTime() >= lo) {
          s.addShape(pptx.ShapeType.line, { x: X(d.getTime()), y: o.y + 0.3, w: 0, h: rowH * t.length, line: { color: C.rule, width: 0.5 } });
          S.text(s, d.toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', year: '2-digit' }), { x: X(d.getTime()) - 0.4, y: o.y, w: 0.8, h: 0.25, fontSize: 8.5, color: C.muted, align: 'center' });
        }
        d.setUTCMonth(d.getUTCMonth() + step);
      }
      t.forEach((x, i) => {
        const y = o.y + 0.3 + i * rowH;
        S.text(s, clip(x.name, 46), { x: LX, y: y + 0.03, w: LW, h: rowH - 0.04, fontSize: 10.5, color: C.body, valign: 'middle', bold: !!x.phase });
        if (x.milestone) s.addShape(pptx.ShapeType.diamond, { x: X(x.b.getTime()) - 0.09, y: y + rowH / 2 - 0.09, w: 0.18, h: 0.18, fill: { color: C.navy }, line: { color: C.navy, width: 0 } });
        else s.addShape(pptx.ShapeType.roundRect, { x: X(x.a.getTime()), y: y + rowH * 0.25, w: Math.max(0.05, X(x.b.getTime()) - X(x.a.getTime())), h: rowH * 0.5, fill: { color: x.crit ? 'E26D5A' : x.phase ? C.navy2 : C.blue }, line: { width: 0, color: C.blue }, rectRadius: 0.04 });
      });
      return true;
    };
    S.out = async (name) => pptx.write({ outputType: 'blob' });
    return S;
  }

  /* ---------------------------------------------------------------- client proposal */
  async function proposal(brief) {
    const S = deck(brief, 'Proposal'), P = brief.project || {}, total = brief.total;
    // 1 cover
    let s = S.slide(null, null, 'DARK');
    S.text(s, (brief.kind || 'Construction').toUpperCase() + ' · PROPOSAL', { x: 0.7, y: 0.75, w: 8, h: 0.35, fontSize: 13, bold: true, color: C.sky, charSpacing: 2 });
    S.text(s, P.name || 'Project', { x: 0.7, y: 1.6, w: 8.2, h: 1.9, fontSize: 40, bold: true, color: 'FFFFFF', valign: 'bottom', fit: 'shrink' });
    S.text(s, [P.location, P.client ? 'Prepared for ' + P.client : ''].filter(Boolean).join('  ·  '), { x: 0.7, y: 3.65, w: 8.2, h: 0.4, fontSize: 16, color: 'C7D2E0' });
    S.text(s, [P.preparedBy ? 'Prepared by ' + P.preparedBy : '', P.date || today()].filter(Boolean).join('  ·  '), { x: 0.7, y: 6.3, w: 8.2, h: 0.35, fontSize: 12, color: '9FB0C3' });
    s.addShape(S.pptx.ShapeType.roundRect, { x: 9.3, y: 2.3, w: 3.4, h: 2.2, fill: { color: C.navy2 }, line: { color: '2F4E73', width: 1 }, rectRadius: 0.12 });
    S.text(s, brief.totalLabel || 'Proposed price', { x: 9.55, y: 2.55, w: 2.9, h: 0.32, fontSize: 12, bold: true, color: C.sky });
    S.text(s, mm(total), { x: 9.55, y: 2.95, w: 2.9, h: 0.75, fontSize: 34, bold: true, color: 'FFFFFF', fit: 'shrink' });
    S.text(s, money(total), { x: 9.55, y: 3.75, w: 2.9, h: 0.3, fontSize: 11, color: 'C7D2E0' });
    // 2 at a glance
    s = S.slide('Project at a glance', P.name || 'The project');
    S.kpiRow(s, (brief.metrics || []).slice(0, 5).map(m => ({ label: m.label, value: m.value, sub: m.sub })), 1.6);
    const facts = [['Location', P.location], ['Owner / client', P.client || P.owner], ['Delivery', P.delivery], ['Start', P.start ? dstr(P.start) : ''], ['Completion', P.finish ? dstr(P.finish) : ''], ['Architect / engineer', P.designer]].filter(f => f[1]);
    if (facts.length) S.table(s, [['', '']].concat(facts).map((r, i) => i === 0 ? [{ text: 'Project facts', options: { colspan: 2 } }] : r), { x: 0.6, y: 3.15, w: 5.6, colW: [2.0, 3.6], fontSize: 11.5, rowH: 0.34 });
    if (brief.description) S.text(s, clip(brief.description, 900), { x: 6.6, y: 3.15, w: 6.1, h: 3.4, fontSize: 13, color: C.body, paraSpaceAfter: 6 });
    // 3 price summary
    const secs = (brief.sections || []).filter(x => isNum(x.amount) && Math.abs(x.amount) > 0.5).sort((a, b) => b.amount - a.amount);
    if (secs.length) {
      s = S.slide('Price summary', `${brief.totalLabel || 'Proposed price'}: ${money(total)}`);
      const top = secs.slice(0, 13), rest = secs.slice(13).reduce((a, x) => a + x.amount, 0);
      const rows = [['Cost section', 'Amount', '% of total']].concat(top.map(x => [clip(x.name, 44), money(x.amount), pct(total ? x.amount / total : 0)]));
      if (rest) rows.push([`All other (${secs.length - 13} sections)`, money(rest), pct(total ? rest / total : 0)]);
      rows.push(['Total', money(total), '100.0%']);
      S.table(s, rows, { x: 0.6, y: 1.6, w: 6.6, colW: [3.9, 1.65, 1.05], right: [1, 2], tot: [rows.length - 1], fontSize: 10.5, rowH: 0.3 });
      const ch = top.slice(0, 8);
      s.addChart(S.pptx.ChartType.bar, [{ name: 'Amount', labels: ch.map(x => clip(x.name, 26)), values: ch.map(x => Math.round(x.amount)) }], {
        x: 7.5, y: 1.55, w: 5.3, h: 5.1, barDir: 'bar', chartColors: [C.blue], showLegend: false, catAxisOrientation: 'maxMin', catAxisLabelFontFace: F, catAxisLabelFontSize: 9.5,
        valAxisLabelFontSize: 8.5, valAxisLabelFormatCode: '$#,##0,,"M"', valGridLine: { color: 'E5E8EB', size: 0.5 }, showValue: false, barGapWidthPct: 55 });
    }
    // 4 scope
    const inc = (brief.scope && brief.scope.inclusions) || [], exc = (brief.scope && brief.scope.exclusions) || [];
    if (inc.length || exc.length) {
      s = S.slide('Scope', 'What the price includes, and what it does not');
      S.box(s, 0.6, 1.6, 5.95, 5.15, 'Included'); S.box(s, 6.75, 1.6, 5.95, 5.15, 'Not included');
      S.bullets(s, inc.slice(0, 12).concat(inc.length > 12 ? [`…and ${inc.length - 12} more items in the written proposal`] : []), { x: 0.85, y: 2.15, w: 5.5, h: 4.45, fontSize: 11.5, max: 120 });
      S.bullets(s, exc.slice(0, 12).concat(exc.length > 12 ? [`…and ${exc.length - 12} more in the written proposal`] : []), { x: 7.0, y: 2.15, w: 5.5, h: 4.45, fontSize: 11.5, max: 120 });
    }
    // 5 assumptions and clarifications
    const asm = [].concat((brief.scope && brief.scope.assumptions) || [], (brief.scope && brief.scope.clarifications) || []);
    if (asm.length) {
      s = S.slide('Basis of the price', 'Assumptions and clarifications');
      const half = Math.ceil(Math.min(asm.length, 20) / 2);
      S.bullets(s, asm.slice(0, half), { x: 0.6, y: 1.65, w: 5.95, h: 5.1, fontSize: 11.5, max: 150 });
      S.bullets(s, asm.slice(half, 20), { x: 6.75, y: 1.65, w: 5.95, h: 5.1, fontSize: 11.5, max: 150 });
    }
    // 6 allowances and alternates
    const al = (brief.allowances || []).filter(x => x.name), alt = (brief.alternates || []).filter(x => x.name);
    if (al.length || alt.length) {
      s = S.slide('Allowances and alternates', 'Carried allowances, and options the owner can add or deduct');
      if (al.length) {
        const rows = [['Allowance', 'Amount']].concat(al.slice(0, 14).map(x => [clip(x.name, 46), money(x.amount)]));
        rows.push(['Total allowances', money(al.reduce((a, x) => a + (isNum(x.amount) ? x.amount : 0), 0))]);
        S.table(s, rows, { x: 0.6, y: 1.6, w: 5.95, colW: [4.3, 1.65], right: [1], tot: [rows.length - 1], fontSize: 10.5, rowH: 0.29 });
      }
      if (alt.length) {
        const rows = [['Alternate', 'Add / (deduct)', 'Status']].concat(alt.slice(0, 14).map(x => [clip(x.name, 38), money(x.amount), x.accepted ? 'Accepted' : 'Open']));
        S.table(s, rows, { x: al.length ? 6.75 : 0.6, y: 1.6, w: 5.95, colW: [3.4, 1.55, 1.0], right: [1], fontSize: 10.5, rowH: 0.29 });
      }
    }
    // 7 schedule
    const sch = (brief.schedule || []).filter(x => x.start || x.finish);
    if (sch.length) {
      s = S.slide('Schedule', P.start && P.finish ? `${dstr(P.start)} to ${dstr(P.finish)}` : 'Phases and milestones');
      S.gantt(s, sch, { x: 0.6, y: 1.6, w: 12.1, h: 5.1, max: 14 });
    }
    // 8 next steps
    s = S.slide('Next steps', 'Moving forward');
    const steps = (brief.nextSteps && brief.nextSteps.length ? brief.nextSteps : [
      'Review this proposal, the scope clarifications and the alternates.',
      'Confirm the alternates and allowances to carry in the contract.',
      'Issue a letter of intent or notice to proceed.',
      'Hold a kickoff meeting to confirm the schedule, submittals and long-lead procurement.']);
    steps.slice(0, 6).forEach((t, i) => {
      const y = 1.7 + i * 0.78;
      s.addShape(S.pptx.ShapeType.ellipse, { x: 0.65, y, w: 0.5, h: 0.5, fill: { color: C.blue }, line: { color: C.blue, width: 0 } });
      S.text(s, String(i + 1), { x: 0.65, y: y + 0.06, w: 0.5, h: 0.38, fontSize: 15, bold: true, color: 'FFFFFF', align: 'center' });
      S.text(s, clip(t, 140), { x: 1.4, y: y + 0.08, w: 6.4, h: 0.6, fontSize: 14, color: C.body });
    });
    const T = brief.team || {};
    S.box(s, 8.3, 1.6, 4.4, 3.2, 'Contact');
    S.text(s, [T.company || P.preparedBy, T.contact, T.phone, T.email, T.license ? 'License ' + T.license : ''].filter(Boolean).join('\n'), { x: 8.55, y: 2.1, w: 3.95, h: 2.5, fontSize: 13, color: C.body, paraSpaceAfter: 4 });
    if (brief.validity) S.text(s, brief.validity, { x: 8.3, y: 5.0, w: 4.4, h: 0.8, fontSize: 11, color: C.muted });
    return S.out();
  }

  /* ---------------------------------------------------------------- monthly owner status */
  async function status(brief) {
    const S = deck(brief, 'Monthly status'), P = brief.project || {}, st = brief.status || {};
    const ev = st.evm || {};
    const period = st.dataDate ? dstr(st.dataDate) : today();
    // 1 cover
    let s = S.slide(null, null, 'DARK');
    S.text(s, 'MONTHLY OWNER STATUS REPORT', { x: 0.7, y: 0.75, w: 9, h: 0.35, fontSize: 13, bold: true, color: C.sky, charSpacing: 2 });
    S.text(s, P.name || 'Project', { x: 0.7, y: 1.6, w: 11.5, h: 1.9, fontSize: 40, bold: true, color: 'FFFFFF', valign: 'bottom', fit: 'shrink' });
    S.text(s, [P.location, 'Data date ' + period].filter(Boolean).join('  ·  '), { x: 0.7, y: 3.65, w: 11.5, h: 0.4, fontSize: 16, color: 'C7D2E0' });
    S.text(s, [P.preparedBy ? 'Prepared by ' + P.preparedBy : '', P.client ? 'for ' + P.client : ''].filter(Boolean).join(' '), { x: 0.7, y: 6.3, w: 11, h: 0.35, fontSize: 12, color: '9FB0C3' });
    // 2 executive summary
    s = S.slide('Executive summary', 'Where the project stands');
    const bac = isNum(ev.bac) ? ev.bac : brief.total, eac = isNum(ev.eac) ? ev.eac : null, vac = isNum(ev.vac) ? ev.vac : isNum(eac) && isNum(bac) ? bac - eac : null;
    S.kpiRow(s, [
      { label: 'Budget at completion', value: mm(bac) },
      eac !== null ? { label: 'Forecast at completion', value: mm(eac), sub: vac !== null ? (vac >= 0 ? mm(vac) + ' under budget' : mm(-vac) + ' over budget') : '', tone: vac !== null && vac < 0 ? 'bad' : 'good' } : null,
      isNum(ev.cpi) ? { label: 'Cost performance (CPI)', value: ev.cpi.toFixed(2), tone: ev.cpi < 0.98 ? 'bad' : 'good' } : null,
      isNum(ev.spi) ? { label: 'Schedule performance (SPI)', value: ev.spi.toFixed(2), tone: ev.spi < 0.98 ? 'bad' : 'good' } : null,
      isNum(st.percentComplete) ? { label: 'Complete', value: pct(st.percentComplete, 1) } : null,
      st.contingency && isNum(st.contingency.remaining) ? { label: 'Contingency left', value: mm(st.contingency.remaining), sub: isNum(st.contingency.pctUsed) ? pct(st.contingency.pctUsed, 0) + ' used' : '' } : null,
    ], 1.6);
    const notes = [].concat(st.headlines || []);
    if (st.costStatus) notes.push('Cost: ' + st.costStatus);
    if (st.scheduleStatus) notes.push('Schedule: ' + st.scheduleStatus);
    if (st.coTotals) notes.push(`Change orders: ${mm(st.coTotals.approved || 0)} approved, ${mm(st.coTotals.pending || 0)} pending.`);
    if (notes.length) S.bullets(s, notes, { x: 0.6, y: 3.2, w: 12.1, h: 3.4, fontSize: 14, max: 200 });
    // 3 cost report
    const cr = (st.costReport || []).filter(x => x.name);
    if (cr.length) {
      s = S.slide('Cost report', 'Budget, commitments and forecast by division');
      const top = cr.slice(0, 14);
      const rows = [['Division', 'Current budget', 'Committed', 'Actual to date', 'Forecast final', 'Variance']].concat(top.map(x => [clip(x.name, 34), money(x.budget), money(x.committed), money(x.actual), money(x.forecast),
        { text: money(x.variance), options: isNum(x.variance) && Math.abs(x.variance) > 0.5 ? { color: x.variance < 0 ? C.bad : C.good, fill: { color: x.variance < 0 ? C.badBg : C.goodBg } } : {} }]));
      const sum = k => cr.reduce((a, x) => a + (isNum(x[k]) ? x[k] : 0), 0);
      rows.push(['Total', money(sum('budget')), money(sum('committed')), money(sum('actual')), money(sum('forecast')), money(sum('variance'))]);
      S.table(s, rows, { x: 0.6, y: 1.6, w: 12.1, colW: [3.7, 1.7, 1.7, 1.7, 1.7, 1.6], right: [1, 2, 3, 4, 5], tot: [rows.length - 1], fontSize: 10, rowH: 0.29 });
      S.text(s, 'Variance = budget less forecast: green under budget, red over.', { x: 0.6, y: 6.6, w: 12, h: 0.3, fontSize: 9.5, color: C.muted });
    }
    // 4 earned value
    const sc = st.scurve;
    if (sc && sc.labels && sc.labels.length) {
      s = S.slide('Earned value', 'Planned, earned and actual cost to date');
      const ser = [{ name: 'Planned value (PV)', labels: sc.labels, values: sc.pv }, { name: 'Earned value (EV)', labels: sc.labels, values: sc.ev }, { name: 'Actual cost (AC)', labels: sc.labels, values: sc.ac }]
        .filter(x => x.values && x.values.some(isNum)).map(x => Object.assign(x, { values: x.values.map(v => (isNum(v) ? Math.round(v) : null)) }));
      s.addChart(S.pptx.ChartType.line, ser, { x: 0.6, y: 1.55, w: 7.9, h: 5.2, chartColors: [C.blue, C.good, C.orange], lineSize: 2, lineDataSymbol: 'none', showLegend: true, legendPos: 'b', legendFontSize: 10,
        catAxisLabelFontSize: 9, valAxisLabelFontSize: 9, valAxisLabelFormatCode: '$#,##0,,"M"', valGridLine: { color: 'E5E8EB', size: 0.5 }, catGridLine: { style: 'none' }, displayBlanksAs: 'gap' });
      const er = [['Measure', 'Value']];
      [['BAC — budget at completion', mm(ev.bac)], ['PV — planned value', mm(ev.pv)], ['EV — earned value', mm(ev.ev)], ['AC — actual cost', mm(ev.ac)], ['CV — cost variance', mm(ev.cv)], ['SV — schedule variance', mm(ev.sv)],
        ['CPI', isNum(ev.cpi) ? ev.cpi.toFixed(3) : '—'], ['SPI', isNum(ev.spi) ? ev.spi.toFixed(3) : '—'], ['EAC — estimate at completion', mm(ev.eac)], ['VAC — variance at completion', mm(ev.vac)]].forEach(r => { if (r[1] !== '—') er.push(r); });
      if (er.length > 1) S.table(s, er, { x: 8.8, y: 1.6, w: 3.9, colW: [2.6, 1.3], right: [1], fontSize: 10.5, rowH: 0.32 });
    }
    // 5 change orders
    const cos = (st.cos || []).filter(x => x.no || x.desc);
    if (cos.length) {
      s = S.slide('Change orders', `${cos.length} change orders logged`);
      const rows = [['CO', 'Description', 'Amount', 'Status']].concat(cos.slice(0, 15).map(x => [clip(x.no, 10), clip(x.desc, 70), money(x.amount),
        { text: x.status || '', options: /approv/i.test(x.status || '') ? { color: C.good, bold: true } : /pend|open/i.test(x.status || '') ? { color: C.warn, bold: true } : {} }]));
      S.table(s, rows, { x: 0.6, y: 1.6, w: 8.6, colW: [0.9, 5.0, 1.6, 1.1], right: [2], fontSize: 10.5, rowH: 0.3 });
      const t = st.coTotals || {};
      S.kpi(s, 9.5, 1.6, 3.2, 'Approved', mm(t.approved || 0)); S.kpi(s, 9.5, 3.0, 3.2, 'Pending', mm(t.pending || 0), '', (t.pending || 0) > 0 ? 'bad' : null);
      if (st.contingency && isNum(st.contingency.drawn)) S.kpi(s, 9.5, 4.4, 3.2, 'Drawn from contingency', mm(st.contingency.drawn));
    }
    // 6 contingency and risk
    const rk = (st.risks || []).filter(x => x.name);
    if (rk.length || st.contingency) {
      s = S.slide('Contingency and risk', 'What is left to cover what could still happen');
      const c = st.contingency || {};
      S.kpiRow(s, [isNum(c.budget) ? { label: 'Contingency carried', value: mm(c.budget) } : null, isNum(c.drawn) ? { label: 'Drawn', value: mm(c.drawn) } : null,
        isNum(c.remaining) ? { label: 'Remaining', value: mm(c.remaining), tone: c.remaining < 0 ? 'bad' : null } : null, isNum(st.riskEMV) ? { label: 'Open risk (expected value)', value: mm(st.riskEMV), tone: isNum(c.remaining) && st.riskEMV > c.remaining ? 'bad' : null } : null], 1.6);
      if (rk.length) {
        const rows = [['Risk', 'Probability', 'Expected cost', 'Status']].concat(rk.sort((a, b) => (b.emv || 0) - (a.emv || 0)).slice(0, 10).map(x => [clip((x.id ? x.id + '  ' : '') + x.name, 62), pct(x.prob, 0), money(x.emv), x.status || '']));
        S.table(s, rows, { x: 0.6, y: 3.1, w: 12.1, colW: [7.3, 1.4, 1.9, 1.5], right: [1, 2], fontSize: 10.5, rowH: 0.3 });
      }
    }
    // 7 schedule
    const ms = (st.milestones || []).filter(x => x.name);
    const ph = (brief.schedule || []).filter(x => x.start || x.finish);
    if (ms.length || ph.length) {
      s = S.slide('Schedule', st.scheduleStatus || 'Milestones against the baseline');
      if (ms.length) {
        const rows = [['Milestone', 'Baseline', 'Forecast', 'Variance (days)']].concat(ms.slice(0, 14).map(x => [clip(x.name, 50), dstr(x.baseline), dstr(x.forecast),
          { text: isNum(x.variance) ? (x.variance > 0 ? '+' : '') + Math.round(x.variance) : '—', options: isNum(x.variance) && x.variance > 0 ? { color: C.bad, bold: true } : {} }]));
        S.table(s, rows, { x: 0.6, y: 1.6, w: ph.length ? 6.6 : 12.1, colW: ph.length ? [3.3, 1.1, 1.1, 1.1] : [6.1, 2, 2, 2], right: [3], fontSize: 10, rowH: 0.3 });
      }
      if (ph.length) S.gantt(s, ph, ms.length ? { x: 7.5, y: 1.6, w: 5.2, h: 5.1, labelW: 1.9, max: 12 } : { x: 0.6, y: 1.6, w: 12.1, h: 5.1 });
    }
    // 8 decisions and next steps
    s = S.slide('Decisions and next steps', 'For the owner this month');
    const asks = [].concat(st.decisions || []);
    if (!asks.length) {
      const pend = cos.filter(x => /pend|open/i.test(x.status || ''));
      if (pend.length) asks.push(`Approve or reject ${pend.length} pending change order${pend.length > 1 ? 's' : ''} (${mm(pend.reduce((a, x) => a + (x.amount || 0), 0))}).`);
      const late = ms.filter(x => isNum(x.variance) && x.variance > 0);
      if (late.length) asks.push(`Review recovery for ${late.length} milestone${late.length > 1 ? 's' : ''} forecast late, the worst ${Math.round(Math.max(...late.map(x => x.variance)))} days.`);
      const open = rk.filter(x => /open/i.test(x.status || ''));
      if (open.length) asks.push(`Agree responses for ${open.length} open risk${open.length > 1 ? 's' : ''}.`);
      asks.push('Confirm the next pay application and the cash flow for the coming month.');
    }
    S.bullets(s, asks, { x: 0.6, y: 1.65, w: 12.1, h: 5.0, fontSize: 15, max: 220 });
    return S.out();
  }

  root.BidDeck = { proposal, status };
})(typeof window !== 'undefined' ? window : globalThis);
