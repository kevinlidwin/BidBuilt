/* Schedules of your own (app/bimlists.py): a schedule that starts from one of BidLine's own and shows only one level, only some types, only some
   columns, with a row per object or the objects counted together by type or level. Kept in model.lists. Loaded before app.js, which owns the model and helpers. */
'use strict';
const LIST_BY = [['', 'A row for every object'], ['type', 'Counted together by type'], ['type,level', 'By type on each level'], ['level', 'By level']];
const listCell = v => v == null ? '' : typeof v === 'number' ? num(v, 2).replace(/\.00$/, '') : esc(v);
function listCards() {
  const L = S.sol?.lists || [], any = (S.sol?.schedules || []).length;
  return `<div class="card" style="display:flex;gap:12px;align-items:center;justify-content:space-between"><p style="margin:0">A schedule of your own shows what you choose: one level, some types, some columns, every object or counts by type. It prints with the sheets and goes into the Excel file.</p><button class="sh-btn" data-list="new"${any ? '' : ' disabled'}>Add a schedule of your own</button></div>` +
    L.map(t => `<div class="card flush"><div class="card-h"><div><h2>${esc(t.title)}</h2><p>${t.rows.length} row${t.rows.length === 1 ? '' : 's'}${t.note ? `, ${esc(t.note)}` : ''}</p></div><span><button class="sh-btn sm" data-list="edit" data-i="${esc(t.id)}">Change</button> <button class="sh-btn sm" data-list="del" data-i="${esc(t.id)}">Delete</button></span></div><div class="dt-wrap"><table class="dt"><thead><tr>${t.head.map((c, i) => `<th${typeof (t.rows[0]?.cells[i] ?? t.total[i]) === 'number' ? ' class="n"' : ''}>${esc(c)}</th>`).join('')}</tr></thead><tbody>${t.rows.map(r => `<tr data-ids="${esc(r.ids.join(' '))}">${r.cells.map(v => `<td${typeof v === 'number' ? ' class="n"' : ''}>${listCell(v)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${t.head.length}">Nothing in the model fits this schedule.</td></tr>`}<tr class="tot">${t.total.map(v => `<td${typeof v === 'number' ? ' class="n"' : ''}>${listCell(v)}</td>`).join('')}</tr></tbody></table></div></div>`).join('');
}
function listClick(ev) {
  const b = ev.target.closest('[data-list]'), r = ev.target.closest('tr[data-ids]');
  if (b) { const how = b.dataset.list; if (how === 'del') change(m => { m.lists = (m.lists || []).filter(x => x.id !== b.dataset.i); if (!m.lists.length) delete m.lists; }); else listAsk(how === 'edit' ? (S.model.lists || []).find(x => x.id === b.dataset.i) : null); return true; }
  if (r) { const ids = r.dataset.ids.split(' ').filter(i => E[i]); if (!ids.length) return true; S.sel = new Set(ids); const l = S.sol.els[ids[0]]?.level; if (l) S.level = l; tab('model'); refresh(); return true; }
  return false;
}
function listAsk(old) {
  const K = S.sol?.schedules || []; if (!K.length) return toast('Draw something first: a schedule needs objects.', true);
  if (!old && (S.model.lists || []).length >= 20) return toast('A model holds up to 20 schedules of your own.', true);
  const L = old ? clone(old) : { id: 'ls' + Date.now().toString(36), name: '', kind: K[0].kind, by: ['type'] };
  const show = () => {
    const k = K.find(x => x.kind === L.kind) || K[0]; L.kind = k.kind;
    dialog(`<form id="lsf"><h2>${old ? 'Change the schedule' : 'A schedule of your own'}</h2>
      ${row('Name', `<input type="text" id="lsn" value="${esc(L.name || `${k.title} by type`)}" maxlength="60" required>`)}
      ${row('Objects', `<select id="lsk">${K.map(x => `<option value="${x.kind}"${x.kind === L.kind ? ' selected' : ''}>${esc(x.title)}</option>`).join('')}</select>`)}
      ${row('Rows', `<select id="lsb">${LIST_BY.map(([v, n]) => `<option value="${v}"${v === (L.by || []).join(',') ? ' selected' : ''}>${n}</option>`).join('')}</select>`)}
      ${row('Level', `<select id="lsl"><option value="">All levels</option>${S.model.levels.map(l => `<option value="${esc(l.id)}"${l.id === L.level ? ' selected' : ''}>${esc(l.name)} only</option>`).join('')}</select>`)}
      ${row('Only types with', `<input type="text" id="lsw" value="${esc(L.find || '')}" maxlength="40" placeholder="such as brick, or 3-5/8">`)}
      <fieldset style="border:0;padding:0;margin:10px 0"><legend style="font-weight:600;margin-bottom:4px">Columns</legend>${k.cols.map(c => `<label style="display:inline-flex;gap:6px;align-items:center;margin:2px 14px 2px 0"><input type="checkbox" data-lc="${esc(c)}"${!L.cols || L.cols.includes(c) ? ' checked' : ''}> ${esc(c)}</label>`).join('')}</fieldset>
      <p class="note">Lengths, areas and volumes are added up. A height or a width shows only where all the objects in a row share it.</p>
      <div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Save</button></div></form>`);
    const keep = () => { L.name = $('#lsn').value; L.by = $('#lsb').value ? $('#lsb').value.split(',') : []; L.level = $('#lsl').value || undefined; L.find = $('#lsw').value.trim() || undefined; };
    $('#lsk').onchange = () => { keep(); const was = K.find(x => x.kind === L.kind); if (L.name === `${was.title} by type`) L.name = ''; L.kind = $('#lsk').value; delete L.cols; show(); };
    $('#lsf').onsubmit = ev => {
      ev.preventDefault(); keep(); const on = $$('[data-lc]').filter(x => x.checked).map(x => x.dataset.lc); if (on.length < k.cols.length) L.cols = on.length ? on : [k.cols[0]]; else delete L.cols;
      L.name = L.name.trim() || 'Schedule'; change(m => { const A = m.lists ||= [], i = A.findIndex(x => x.id === L.id); if (i < 0) A.push(L); else A[i] = L; }); $('#dlg').close(); toast(`${L.name} is saved. It prints with the sheets and can go on a sheet of your own.`);
    };
  };
  show();
}

// The same for an opened Revit or IFC file (bimlists.ref_tables): its objects by kind, one level, some types, a row each or counted together.
// These are kept beside the file in the project (PUT .../model/ref/<id>/lists), not in the model, and go into the file's Excel sheet.
function refListCards(r) {
  const L = r.lists || [];
  return `<div class="card" style="display:flex;gap:12px;align-items:center;justify-content:space-between"><p style="margin:0">A schedule of your own lists this file's objects your way: one kind, one level, some types, every object or counts by type and level. It goes into the Excel file.</p><button class="sh-btn" data-rlist="new" data-r="${esc(r.id)}">Add a schedule of your own</button></div>` +
    L.map(t => `<div class="card flush"><div class="card-h"><div><h2>${esc(t.title)}</h2><p>${t.rows.length} row${t.rows.length === 1 ? '' : 's'}${t.note ? `, ${esc(t.note)}` : ''}</p></div><span><button class="sh-btn sm" data-rlist="edit" data-r="${esc(r.id)}" data-i="${esc(t.id)}">Change</button> <button class="sh-btn sm" data-rlist="del" data-r="${esc(r.id)}" data-i="${esc(t.id)}">Delete</button></span></div><div class="dt-wrap" style="max-height:420px;overflow:auto"><table class="dt"><thead><tr>${t.head.map((c, i) => `<th${typeof (t.rows[0]?.cells[i] ?? t.total[i]) === 'number' ? ' class="n"' : ''}>${esc(c)}</th>`).join('')}</tr></thead><tbody>${t.rows.slice(0, 400).map(x => `<tr>${x.cells.map(v => `<td${typeof v === 'number' ? ' class="n"' : ' class="wrap"'}>${listCell(v)}</td>`).join('')}</tr>`).join('') || `<tr><td colspan="${t.head.length}">Nothing in this file fits this schedule.</td></tr>`}${t.rows.length > 400 ? `<tr><td colspan="${t.head.length}">${num(t.rows.length - 400)} more rows are in the Excel file.</td></tr>` : ''}<tr class="tot">${t.total.map(v => `<td${typeof v === 'number' ? ' class="n"' : ''}>${listCell(v)}</td>`).join('')}</tr></tbody></table></div></div>`).join('');
}
async function refListSave(r, asks, said) {
  try { const j = await api(`/api/projects/${pid}/model/ref/${r.id}/lists`, { method: 'PUT', body: JSON.stringify({ lists: asks }) }); r.asks = j.asks; r.lists = j.lists; if (said) toast(said); } catch (e) { toast(e.message || 'That could not be saved.', true); }
  if (S.tab === 'schedules') schedules();
}
function refListClick(ev) {
  const b = ev.target.closest('[data-rlist]'); if (!b) return false; const r = S.ref[b.dataset.r]; if (!r) return true; const how = b.dataset.rlist;
  if (how === 'del') refListSave(r, (r.asks || []).filter(x => x.id !== b.dataset.i)); else refListAsk(r, how === 'edit' ? (r.asks || []).find(x => x.id === b.dataset.i) : null); return true;
}
function refListAsk(r, old) {
  const n = {}; for (const g of r.groups) n[g.kind] = (n[g.kind] || 0) + g.count; const K = Object.keys(n).sort((a, b) => n[b] - n[a]); if (!K.length) return toast('This file has no objects left to list.', true);
  if (!old && (r.asks || []).length >= 20) return toast('A file holds up to 20 schedules of your own.', true);
  const L = old ? clone(old) : { id: 'ls' + Date.now().toString(36), name: '', kind: K.includes('Door') ? 'Door' : K[0], by: ['type', 'level'] }, auto = k => `${k}s by type and level`;
  dialog(`<form id="lsf"><h2>${old ? 'Change the schedule' : 'A schedule of your own'}</h2>
    ${row('Name', `<input type="text" id="lsn" value="${esc(L.name || auto(L.kind))}" maxlength="60" required>`)}
    ${row('Objects', `<select id="lsk">${K.map(k => `<option value="${esc(k)}"${k === L.kind ? ' selected' : ''}>${esc(k)}, ${num(n[k])}</option>`).join('')}</select>`)}
    ${row('Rows', `<select id="lsb">${LIST_BY.map(([v, t]) => `<option value="${v}"${v === (L.by || []).join(',') ? ' selected' : ''}>${t}</option>`).join('')}</select>`)}
    ${row('Level', `<select id="lsl"><option value="">All levels</option>${r.levels.map(l => `<option value="${esc(l.id)}"${l.id === L.level ? ' selected' : ''}>${esc(l.name)} only</option>`).join('')}</select>`)}
    ${row('Only types with', `<input type="text" id="lsw" value="${esc(L.find || '')}" maxlength="40" placeholder="such as brick, or 36 x 84">`)}
    <p class="note">Lengths, areas and volumes are added up as the file gives them. Objects you made editable are left out, because they are in your own model now.</p>
    <div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Save</button></div></form>`);
  $('#lsk').onchange = () => { if (K.some(k => $('#lsn').value === auto(k))) $('#lsn').value = auto($('#lsk').value); };
  $('#lsf').onsubmit = ev => {
    ev.preventDefault(); L.name = $('#lsn').value.trim() || 'Schedule'; L.kind = $('#lsk').value; L.by = $('#lsb').value ? $('#lsb').value.split(',') : []; L.level = $('#lsl').value || undefined; L.find = $('#lsw').value.trim() || undefined;
    const A = [...(r.asks || [])], i = A.findIndex(x => x.id === L.id); if (i < 0) A.push(L); else A[i] = L; $('#dlg').close(); refListSave(r, A, `${L.name} is saved. It is in this file's Excel sheet too.`);
  };
}
