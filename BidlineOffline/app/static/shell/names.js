/* Contractor names in a model window. Bidline keeps every company name a project shows in one place (names.py: the
   Contractor names page and its linked workbook). This file shows those names wherever their placeholders sit in the
   window's workbook ([GC Company Name], [Excavation Sub], Contractor A, the Company Profile's name...), lets a name typed
   into any linked cell change it everywhere, follows changes made elsewhere within a few seconds, and carries the names
   into the Excel export on a Names tab that every linked cell reads with a formula.

     BidNames.attach(win)      win: {E, keyOf, addrOf, FORMULA, model, pid, refresh(), toast()}   once the saved state is in
     BidNames.edit(k, v)       from the window's setCell: true when k is a linked name (the window then keeps no override)
     BidNames.isName(k)        a linked name cell
     BidNames.workbook(wb, h)  from the window's Excel export: adds the Names tab and links the name cells to it
     BidNames.watch(pid, fn)   a window without a workbook (FrameOps): fn(view) whenever a name changes
   Browser global: window.BidNames. */
(function (root) {
  'use strict';
  const POLL_MS = 4000;
  let A = null, view = null, fixed = {}, managed = new Map(), ver = -1, timer = null, putT = null, pending = {}, watchers = [];
  const esc = s => String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const blank = v => v === null || v === undefined || v === '';
  async function getJSON(u, o) { const r = await fetch(u, o); if (!r.ok) throw new Error(r.status); return r.json(); }
  const own = k => (A.E.overrides.has(k) ? A.E.overrides.get(k) : (A.E.base.has(k) ? A.E.base.get(k) : null));
  const shown = slot => { const v = view && view.resolved[slot]; return blank(v) ? '' : String(v); };
  // which name wins when two show the same text (a general contractor that is your own company)
  const PRI = s => (s === 'company.name' ? 0 : /^owner\./.test(s) ? 1 : /^gc\./.test(s) ? 2 : /^architect\./.test(s) ? 3 : 4);

  /* the cells that show a name: the model's own name cells, every placeholder, and every cell that still shows a name
     (or an earlier name) word for word */
  function scan() {
    managed = new Map();
    const byText = new Map();
    // word-for-word matches only for the proper names (yours, the owner's, the GC's, the architect's): a sub named like a
    // trade ("Concrete") must not take over every cell labelled with that trade
    const add = (t, slot) => { t = String(t || '').trim(); if (t.length >= 4 && (!byText.has(t) || PRI(slot) < PRI(byText.get(t)))) byText.set(t, slot); };
    const PROPER = /^(company|owner|gc|architect)\.name$/;
    for (const [slot, arr] of Object.entries(view.history || {})) if (PROPER.test(slot)) for (const x of arr) add(x, slot);
    for (const [slot, v] of Object.entries(view.resolved || {})) if (PROPER.test(slot)) add(v, slot);
    for (const [addr, slot] of Object.entries(fixed)) { const k = A.keyOf(addr); if (k !== null && k !== undefined && !A.FORMULA.has(k)) managed.set(k, slot); }
    const tok = view.tokens || {};
    for (const k of new Set([...A.E.base.keys(), ...A.E.overrides.keys()])) {
      if (managed.has(k) || A.FORMULA.has(k)) continue;
      const v = own(k);
      if (typeof v !== 'string') continue;
      const t = v.trim();
      if (!t) continue;
      const slot = tok[t] || byText.get(t);
      if (slot) managed.set(k, slot);
    }
  }
  // show each name in its cells; a name not entered yet leaves the cell's own text (its placeholder)
  function paint() {
    for (const [k, slot] of managed) {
      const v = shown(slot);
      if (v) A.E.vals.set(k, v);
      else { const o = own(k); if (blank(o)) A.E.vals.delete(k); else A.E.vals.set(k, o); }
    }
  }
  // a name typed into a model's own name cell before the names were kept in one place: it becomes the name
  function adopt() {
    const out = {};
    for (const [addr, slot] of Object.entries(fixed)) {
      const k = A.keyOf(addr);
      if (k === null || k === undefined || !A.E.overrides.has(k) || shown(slot)) continue;
      const v = A.E.overrides.get(k);
      if (typeof v === 'string' && v.trim() && !(view.tokens || {})[v.trim()] && !/^\[.*\]$/.test(v.trim())) out[slot] = v.trim();
    }
    return out;
  }
  function save(changes) {
    Object.assign(pending, changes);
    clearTimeout(putT);
    putT = setTimeout(async () => {
      const ch = pending; pending = {};
      try {
        const v = await getJSON(`/api/projects/${encodeURIComponent(A.pid)}/names`, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ changes: ch }) });
        take(v);
      } catch (e) { if (A.toast) A.toast('The name was not saved: Bidline did not answer.'); }
    }, 350);
  }
  function take(v) {
    view = v; ver = v.version;
    scan(); paint();
    if (A.refresh) A.refresh();
    banner();
  }
  async function poll() {
    clearTimeout(timer);
    timer = setTimeout(async () => {
      try {
        const v = await getJSON('/api/names/version');
        if (v.v !== ver && !Object.keys(pending).length) {
          if (A && A.pid) take(await getJSON(`/api/projects/${encodeURIComponent(A.pid)}/names`));
          for (const w of watchers) w.fn(await getJSON(`/api/projects/${encodeURIComponent(w.pid)}/names`));
          ver = v.v;
          bannerFrom(v.demo);
        }
      } catch (e) { /* Bidline busy or closed: try again */ }
      poll();
    }, document.hidden ? POLL_MS * 3 : POLL_MS);
  }

  // demo mode: a slim bar on every window that shows a prospect's company in place of yours
  function bannerFrom(name) {
    let b = document.getElementById('bnDemo');
    if (!name) { if (b) b.remove(); document.body.classList.remove('bn-demo'); return; }
    if (document.body.classList.contains('embed')) return;   // inside Bidline's own window: its bar says it
    if (!b) {
      b = document.createElement('div'); b.id = 'bnDemo';
      b.setAttribute('role', 'status');
      b.style.cssText = 'position:fixed;left:50%;transform:translateX(-50%);top:6px;z-index:9999;background:#7C2D12;color:#fff;font:600 12.5px/1.2 "Segoe UI",system-ui,sans-serif;padding:6px 12px;border-radius:999px;box-shadow:0 2px 10px rgba(0,0,0,.25);display:flex;gap:10px;align-items:center';
      document.body.appendChild(b);
    }
    b.innerHTML = `<span>Demo: showing Bidline as <b>${esc(name)}</b></span><button type="button" style="background:#fff;color:#7C2D12;border:0;border-radius:999px;padding:3px 10px;font-weight:700;cursor:pointer">Switch back</button>`;
    b.querySelector('button').onclick = async () => {
      try { await getJSON('/api/names/demo', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ active: null }) }); } catch (e) { /* */ }
      ver = -1; poll();
    };
    document.body.classList.add('bn-demo');
  }
  function banner() { const d = view && view.demo; bannerFrom(d && d.on && d.company ? d.company.name : ''); }

  const NM = {};
  NM.attach = async function (win) {
    A = win;
    if (!A || !A.pid) return false;
    try {
      const [v, m] = await Promise.all([getJSON(`/api/projects/${encodeURIComponent(A.pid)}/names`), getJSON('/static/shell/names-map.json')]);
      view = v; ver = v.version; fixed = (m.fixed || {})[A.model] || {};
    } catch (e) { A = null; return false; }
    scan();
    const ad = adopt();
    if (Object.keys(ad).length) { Object.assign(view.resolved, ad); save(ad); }
    paint();
    // whatever the window writes in bulk (a sample project, a reset, an opened workbook), the names show again before
    // every recalculation
    const recalc = A.E.recalc;
    A.E.recalc = function () { paint(); return recalc.apply(this, arguments); };
    banner();
    poll();
    return true;
  };
  NM.isName = k => !!(A && managed.has(k));
  NM.slotOf = k => (A ? managed.get(k) || null : null);
  NM.count = () => managed.size;
  /* a value typed into a cell: when the cell shows a name, the name changes (everywhere) and the window keeps no override.
     Putting a cell back (its placeholder, its template text or nothing) is the window's own business: the name stays. */
  NM.edit = function (k, v) {
    if (!A || !managed.has(k)) return false;
    const slot = managed.get(k), t = blank(v) ? '' : String(v).trim();
    if (!t || (view.tokens || {})[t] || /^\[.*\]$/.test(t) || t === String(A.E.base.get(k) ?? '').trim()) return false;
    if (t !== shown(slot)) {
      view.resolved[slot] = t;
      if (slot === 'company.prepared_by') { const [who, ...rest] = t.split(','); view.resolved['company.contact'] = who.trim(); if (rest.length) view.resolved['company.title'] = rest.join(',').trim(); }
      paint();
      save({ [slot]: t });
      if (A.toast) A.toast(`${t}: changed everywhere this name shows, in this window, the other models and the Contractor names list.`, 6000);
    }
    return true;
  };
  NM.view = () => view;

  /* ------------------------------------------------------------ the Excel export: a Names tab and formula links */
  const NSR = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const NSP = 'http://schemas.openxmlformats.org/package/2006/relationships';
  const NSCT = 'http://schemas.openxmlformats.org/package/2006/content-types';
  const COLS = { name: 'C', contact: 'D', phone: 'E', email: 'F', title: 'G', license: 'H', street: 'I', city: 'J', state: 'K', zip: 'L', website: 'M' };
  const COMPANY_FIELDS = ['name', 'contact', 'title', 'phone', 'email', 'license', 'street', 'city', 'state', 'zip', 'website'];
  const xq = s => String(s || '').replace(/"/g, '""');
  const xe = s => String(s === null || s === undefined ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function namesRows() {
    const rows = [{ id: 'company', role: 'Your company', trade: '', fields: COMPANY_FIELDS }];
    for (const x of view.parties || []) rows.push({ id: x.id, role: x.role_label, trade: ['owner', 'gc', 'architect'].includes(x.role) ? '' : x.label, fields: x.fields });
    return rows;
  }
  // the Names tab's sheet XML and {slot: reference}
  function namesSheet(title) {
    const refs = {}, rows = [];
    const cellS = (ref, v, s) => (blank(v) ? (s ? `<c r="${ref}" s="${s}"/>` : '') : `<c r="${ref}" t="inlineStr"${s ? ` s="${s}"` : ''}><is><t xml:space="preserve">${xe(v)}</t></is></c>`);
    rows.push(`<row r="1">${cellS('A1', 'Contractor names', NM._st.title)}</row>`);
    rows.push(`<row r="2">${cellS('A2', 'Type a name in the yellow cells: every cell in this workbook that shows it reads it from here. Bidline\'s Contractor names page and its linked workbook keep the master copy.', NM._st.note)}</row>`);
    const heads = ['Role', 'Trade / scope', 'Company / name', 'Contact', 'Phone', 'Email', 'Title', 'License', 'Street', 'City', 'State', 'ZIP', 'Website'];
    rows.push(`<row r="4">${heads.map((h, i) => cellS(String.fromCharCode(65 + i) + '4', h, NM._st.head)).join('')}</row>`);
    let r = 5;
    for (const x of namesRows()) {
      const cs = [cellS('A' + r, x.role, 0), cellS('B' + r, x.trade, 0)];
      for (const f of Object.keys(COLS)) {
        const L = COLS[f];
        if (!x.fields.includes(f)) continue;
        const slot = `${x.id}.${f}`;
        cs.push(cellS(L + r, shown(slot), NM._st.input));
        refs[slot] = `'${title.replace(/'/g, "''")}'!$${L}$${r}`;
      }
      const cells = cs.filter(Boolean).sort((a, b) => { const ca = /r="([A-Z]+)/.exec(a)[1], cb = /r="([A-Z]+)/.exec(b)[1]; return ca.length - cb.length || (ca < cb ? -1 : ca > cb ? 1 : 0); });
      rows.push(`<row r="${r}">${cells.join('')}</row>`);
      r++;
    }
    const widths = [22, 24, 32, 22, 16, 28, 18, 26, 26, 14, 7, 8, 22];
    const xml = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' +
      `<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="${NSR}">` +
      '<sheetViews><sheetView workbookViewId="0"><pane xSplit="2" ySplit="4" topLeftCell="C5" activePane="bottomRight" state="frozen"/></sheetView></sheetViews>' +
      `<cols>${widths.map((w, i) => `<col min="${i + 1}" max="${i + 1}" width="${w}" customWidth="1"/>`).join('')}</cols>` +
      `<sheetData>${rows.join('')}</sheetData></worksheet>`;
    return { xml, refs };
  }
  // four cell formats in the workbook's styles: a title, a note, a header and a yellow input
  function addStyles(zip, stylesXml, parse) {
    const doc = parse(stylesXml), M = doc.documentElement.namespaceURI;
    const el = (n) => doc.getElementsByTagNameNS(M, n)[0];
    const fonts = el('fonts'), fills = el('fills'), xfs = el('cellXfs');
    const font = (b, sz, color, it) => { const f = doc.createElementNS(M, 'font'); if (b) f.appendChild(doc.createElementNS(M, 'b')); if (it) f.appendChild(doc.createElementNS(M, 'i'));
      const s = doc.createElementNS(M, 'sz'); s.setAttribute('val', sz); f.appendChild(s); const c = doc.createElementNS(M, 'color'); c.setAttribute('rgb', 'FF' + color); f.appendChild(c);
      const n = doc.createElementNS(M, 'name'); n.setAttribute('val', 'Arial'); f.appendChild(n); fonts.appendChild(f); return fonts.getElementsByTagNameNS(M, 'font').length - 1; };
    const fill = rgb => { const f = doc.createElementNS(M, 'fill'), p = doc.createElementNS(M, 'patternFill'); p.setAttribute('patternType', 'solid'); const fg = doc.createElementNS(M, 'fgColor'); fg.setAttribute('rgb', 'FF' + rgb); p.appendChild(fg); f.appendChild(p); fills.appendChild(f); return fills.getElementsByTagNameNS(M, 'fill').length - 1; };
    const xf = (fontId, fillId) => { const x = doc.createElementNS(M, 'xf'); x.setAttribute('numFmtId', '0'); x.setAttribute('fontId', fontId); x.setAttribute('fillId', fillId); x.setAttribute('borderId', '0'); x.setAttribute('xfId', '0'); x.setAttribute('applyFont', '1'); if (fillId) x.setAttribute('applyFill', '1'); xfs.appendChild(x); return xfs.getElementsByTagNameNS(M, 'xf').length - 1; };
    const st = { title: xf(font(true, 14, '000000'), 0), note: xf(font(false, 9, '475467', true), 0), head: xf(font(true, 10, 'FFFFFF'), fill('1E3A5F')), input: xf(font(false, 10, '0000FF'), fill('FFF2CC')) };
    for (const [n, tag] of [[fonts, 'font'], [fills, 'fill'], [xfs, 'xf']]) n.setAttribute('count', n.getElementsByTagNameNS(M, tag).length);
    zip.file('xl/styles.xml', new XMLSerializer().serializeToString(doc));
    return st;
  }
  /* wb: the window's open workbook {zip, wbx, sheets: {name: {path, doc, cells}}}; h: {NS, setXmlCell, parseXml, colL}.
     Call it after the window has written its values and before it serialises the workbook. Returns the cells linked. */
  NM.workbook = async function (wb, h) {
    if (!A || !view || !managed.size) return 0;
    const parse = h.parseXml || (s => new DOMParser().parseFromString(s, 'application/xml'));
    const names = new Set([...wb.wbx.getElementsByTagNameNS(h.NS, 'sheet')].map(s => s.getAttribute('name')));
    let title = 'Names';
    if (names.has(title) && !wb.namesTab) title = names.has('Contractor names') ? 'Names (Bidline)' : 'Contractor names';
    const sx = wb.zip.file('xl/styles.xml');
    NM._st = sx ? addStyles(wb.zip, await sx.async('string'), parse) : { title: 0, note: 0, head: 0, input: 0 };
    const { xml, refs } = namesSheet(title);
    // the tab: a new part, or the one an earlier export added
    const rels = parse(await wb.zip.file('xl/_rels/workbook.xml.rels').async('string'));
    let path = null;
    const sheetEl = [...wb.wbx.getElementsByTagNameNS(h.NS, 'sheet')].find(s => s.getAttribute('name') === title);
    if (sheetEl) {
      const rid = sheetEl.getAttributeNS(NSR, 'id') || sheetEl.getAttribute('r:id');
      const rel = [...rels.getElementsByTagNameNS(NSP, 'Relationship')].find(x => x.getAttribute('Id') === rid);
      if (rel) { const t = rel.getAttribute('Target'); path = t.startsWith('/') ? t.slice(1) : 'xl/' + t.replace(/^\.\//, ''); }
    }
    if (!path) {
      let n = 1; while (wb.zip.file(`xl/worksheets/sheet${n}.xml`)) n++;
      path = `xl/worksheets/sheet${n}.xml`;
      const ids = [...rels.getElementsByTagNameNS(NSP, 'Relationship')].map(x => x.getAttribute('Id'));
      let rid = 'rIdNames'; let i = 1; while (ids.includes(rid)) rid = 'rIdNames' + (i++);
      const rel = rels.createElementNS(NSP, 'Relationship');
      rel.setAttribute('Id', rid); rel.setAttribute('Type', 'http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet'); rel.setAttribute('Target', `worksheets/sheet${n}.xml`);
      rels.documentElement.appendChild(rel);
      wb.zip.file('xl/_rels/workbook.xml.rels', new XMLSerializer().serializeToString(rels));
      const ct = parse(await wb.zip.file('[Content_Types].xml').async('string'));
      const ov = ct.createElementNS(NSCT, 'Override');
      ov.setAttribute('PartName', '/' + path); ov.setAttribute('ContentType', 'application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml');
      ct.documentElement.appendChild(ov);
      wb.zip.file('[Content_Types].xml', new XMLSerializer().serializeToString(ct));
      const sheets = wb.wbx.getElementsByTagNameNS(h.NS, 'sheets')[0];
      const maxId = Math.max(0, ...[...sheets.getElementsByTagNameNS(h.NS, 'sheet')].map(s => +s.getAttribute('sheetId') || 0));
      const s = wb.wbx.createElementNS(h.NS, 'sheet');
      s.setAttribute('name', title); s.setAttribute('sheetId', maxId + 1); s.setAttributeNS(NSR, 'r:id', rid);
      sheets.appendChild(s);
    }
    wb.zip.file(path, xml);
    wb.namesTab = title;
    // each name cell reads the tab: =IF('Names'!$C$7="","[Owner]",'Names'!$C$7)
    let n = 0;
    for (const [k, slot] of managed) {
      const a = A.addrOf(k), i = a.lastIndexOf('!'), sh = wb.sheets[a.slice(0, i)];
      if (!sh) continue;
      const addr = a.slice(i + 1), fb = own(k), fbs = typeof fb === 'string' && !shown(slot) ? fb : (typeof fb === 'string' && /^\[.*\]$|^Contractor [A-D]$/.test(fb.trim()) ? fb : '');
      let f;
      if (slot === 'company.prepared_by') { const c = refs['company.contact'], t = refs['company.title']; if (!c) continue; f = `IF(${c}="","${xq(fbs)}",${c}&IF(${t}="","",", "&${t}))`; }
      else { const ref = refs[slot]; if (!ref) continue; f = `IF(${ref}="","${xq(fbs)}",${ref})`; }
      const v = A.E.vals.get(k);
      h.setXmlCell(sh, addr, blank(v) ? '' : String(v), true);
      const c = sh.cells.get(addr); if (!c) continue;
      for (const ch of [...c.childNodes]) if (ch.nodeType === 1 && ch.localName === 'f') c.removeChild(ch);
      const fe = sh.doc.createElementNS(h.NS, 'f'); fe.textContent = f;
      c.insertBefore(fe, c.firstChild);
      n++;
    }
    return n;
  };

  /* a window with no workbook (FrameOps): told whenever a name changes */
  NM.watch = function (pid, fn) {
    if (!pid) return;
    watchers.push({ pid, fn });
    getJSON(`/api/projects/${encodeURIComponent(pid)}/names`).then(v => { ver = v.version; view = view || v; const d = v.demo; bannerFrom(d && d.on && d.company ? d.company.name : ''); }).catch(() => {});
    poll();
  };
  root.BidNames = NM;
})(window);
