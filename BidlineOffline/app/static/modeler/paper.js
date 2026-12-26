/* Sheets laid out by hand: the user picks views (plans, sections, elevations, enlarged details, schedules), drags each to its place on the sheet and gives
   it a scale (app/bimpaper.py). They print after BidLine's own sheets. Loaded before app.js, which owns the model and helpers. */
'use strict';
let LAY = null;      // the sheet being laid out: { id, name, views, all: views to choose from, area, scales, px }
const layList = () => { const a = S.model.layouts || [], pics = S.model.pictures || []; return `<section><h3>Sheets of your own <button data-a="laynew">Add</button></h3>${a.map(s => `<div class="rf" style="display:flex"><button class="lnk" style="flex:1;text-align:left" data-a="layopen" data-i="${esc(s.id)}">${esc(s.name)}, ${s.views.length} view${s.views.length === 1 ? '' : 's'}</button><button class="x" data-a="laydel" data-i="${esc(s.id)}" aria-label="Delete sheet ${esc(s.name)}">×</button></div>`).join('') || '<p>BidLine makes a sheet for every plan and section by itself. Add a sheet here to put the views you choose side by side, each at its own scale.</p>'}${pics.map(x => `<div class="rf" style="display:flex"><span style="flex:1">3D picture: ${esc(x.name)}</span><button class="x" data-a="picdel" data-i="${esc(x.id)}" aria-label="Delete the picture ${esc(x.name)}">×</button></div>`).join('')}<div class="btns"><button class="sh-btn sm" data-a="picnew">Keep the 3D view as a picture</button></div></section>`; };
// A 3D picture for the sheets: what the 3D view shows now, on white, kept as a file beside the project. The model holds only its name and size.
function picKeep() {
  if (!pid) return toast('Open the modeler from a project to keep pictures.', true); if ((S.model.pictures || []).length >= 12) return toast('A model keeps up to 12 pictures. Delete one first.', true);
  if (S.view === 'plan') setView('split'); if (!v3.shot) return toast('The 3D view is not ready yet.', true);
  dialog(`<form id="pcf"><h2>Keep the 3D view as a picture</h2><p>The picture is the 3D view as it looks now: turn the building, hide levels or color it first. It can then go on a sheet of your own.</p>${row('Name', `<input type="text" id="pcn" value="3D view ${(S.model.pictures || []).length + 1}" maxlength="60" required>`)}<div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Keep it</button></div></form>`); $('#pcn').select();
  $('#pcf').onsubmit = async ev => {
    ev.preventDefault(); const name = $('#pcn').value.trim() || '3D view', id = 'pc' + Date.now().toString(36); $('#dlg').close();
    const im = new Image(); im.src = v3.shot(); try { await im.decode(); } catch { return toast('The picture could not be taken.', true); }
    const k = Math.min(1, 2000 / im.width), c = document.createElement('canvas'); c.width = Math.round(im.width * k); c.height = Math.round(im.height * k); const g2 = c.getContext('2d'); g2.fillStyle = '#fff'; g2.fillRect(0, 0, c.width, c.height); g2.drawImage(im, 0, 0, c.width, c.height);
    const px = g2.getImageData(0, 0, c.width, c.height).data; let x0 = c.width, y0 = c.height, x1 = -1, y1 = -1;      // trim the empty white round the building
    for (let y = 0; y < c.height; y += 2) for (let x = 0; x < c.width; x += 2) { const i = (y * c.width + x) * 4; if (px[i] < 246 || px[i + 1] < 246 || px[i + 2] < 246) { if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y; } }
    if (x1 < 0) return toast('The 3D view is empty: there is nothing to keep.', true);
    const pad = Math.round(Math.max(x1 - x0, y1 - y0) * .04) + 4; x0 = Math.max(0, x0 - pad); y0 = Math.max(0, y0 - pad); x1 = Math.min(c.width, x1 + pad); y1 = Math.min(c.height, y1 + pad);
    if (x1 - x0 >= 16 && y1 - y0 >= 16) { const t = document.createElement('canvas'); t.width = x1 - x0; t.height = y1 - y0; t.getContext('2d').drawImage(c, x0, y0, t.width, t.height, 0, 0, t.width, t.height); c.width = t.width; c.height = t.height; c.getContext('2d').drawImage(t, 0, 0); }
    try { await api(`/api/projects/${pid}/model/picture`, { json: { id, jpeg: c.toDataURL('image/jpeg', .9) } }); } catch (x) { return toast(x.message || 'The picture could not be kept.', true); }
    change(m => { (m.pictures ||= []).push({ id, name, w: c.width, h: c.height }); }); side(); toast(`${name} is kept. Put it on a sheet with Add, under Sheets of your own.`);
  };
}
async function layEdit(id) {
  let r; working('Measuring the views'); try { r = await api('/api/modeler/layouts', { json: { model: S.model } }); } catch (x) { return toast(x.message || 'The views could not be measured.', true); }
  if (!r.views.length) return toast('There is nothing to put on a sheet yet. Draw some walls first.', true);
  const s = (S.model.layouts || []).find(x => x.id === id);
  LAY = { id: s?.id || 'ly' + Date.now().toString(36), name: s?.name || `Sheet ${(S.model.layouts || []).length + 1}`, views: clone(s?.views || []).filter(v => r.views.some(a => a.kind === v.kind && a.ref === v.ref)), all: r.views, area: r.area, scales: r.scales, px: 660 / r.area[0], isNew: !s };
  layShow();
}
const layOf = v => LAY.all.find(a => a.kind === v.kind && a.ref === v.ref), layPart = v => { const a = layOf(v); return a.parts ? Math.min(v.part || 1, a.parts.length) : 1; }, layName = v => { const a = layOf(v); return a.parts ? `${a.name} schedule, part ${layPart(v)} of ${a.parts.length}` : a.kind === 'table' ? `${a.name} schedule` : a.name; }, laySize = v => { const a = layOf(v); return a.pw ? [a.pw * (v.size || 1) * LAY.px, (a.foot ? (a.ph - a.foot) * (v.size || 1) + a.foot : (a.parts ? a.parts[layPart(v) - 1].ph : a.ph) * (v.size || 1)) * LAY.px] : [a.w * v.scale * 72 * LAY.px, a.h * v.scale * 72 * LAY.px]; };
// The views to choose from, by kind: plans first, long lists of schedules last. What is on the sheet already is ticked, and the next one that is not is picked.
const layKinds = [['plan', 'Plans'], ['cut', 'Sections and elevations'], ['detail', 'Enlarged details'], ['picture', '3D pictures'], ['table', 'Schedules']];
function layPick() {
  const on = a => LAY.views.some(v => v.kind === a.kind && v.ref === a.ref), order = layKinds.flatMap(([k]) => LAY.all.filter(a => a.kind === k)).concat(LAY.all.filter(a => !layKinds.some(([k]) => k === a.kind)));
  const last = LAY.views.length ? order.findIndex(a => { const v = LAY.views[LAY.views.length - 1]; return a.kind === v.kind && a.ref === v.ref; }) : -1, next = order.slice(last + 1).concat(order).find(a => !on(a)) || order[0];
  const one = a => `<option value="${LAY.all.indexOf(a)}"${a === next ? ' selected' : ''}>${esc(a.name)}${a.kind === 'table' ? ' schedule' : ''}${on(a) ? ' ✓' : ''}</option>`, rest = order.filter(a => !layKinds.some(([k]) => k === a.kind));
  return layKinds.map(([k, n]) => { const L = order.filter(a => a.kind === k); return L.length ? `<optgroup label="${n}">${L.map(one).join('')}</optgroup>` : ''; }).join('') + rest.map(one).join('');
}
// A new view goes where the sheet is still empty, a plan or section up to three scales smaller, a schedule in smaller lettering, if that is what it takes
function layPlace(v) {
  const W = 660, H = LAY.area[1] * LAY.px, have = LAY.views.filter(o => o !== v).map(o => { const [w, h] = laySize(o); return [o.x * W, o.y * H, o.x * W + w, o.y * H + h]; }), g = 8;
  const at = () => { const [w, h] = laySize(v); for (let y = g; y + h <= H - 2; y += 6) for (let x = g; x + w <= W - 2; x += 6) if (!have.some(b => x < b[2] + g && x + w + g > b[0] && y < b[3] + g && y + h + g > b[1])) return [x / W, y / H]; return null; };
  const i = v.scale ? LAY.scales.findIndex(s => Math.abs(s[0] - v.scale) < 1e-6) : -1; let p = at();
  for (let k = 1; !p && i >= 0 && k <= 3 && LAY.scales[i + k]; k++) { v.scale = LAY.scales[i + k][0]; p = at(); }
  if (v.kind === 'table') { const was = v.size; for (const z of [.8, .65]) if (!p && z < was) { v.size = z; p = at(); } }
  if (!p) { const [w, h] = laySize(v); p = [Math.max(0, Math.min(v.x, 1 - w / W)), Math.max(0, Math.min(v.y, 1 - h / H))]; [v.x, v.y] = p; return false; }
  [v.x, v.y] = p; return true;
}
function layShow() {
  const W = 660, H = Math.round(LAY.area[1] * LAY.px), opt = (v, i) => v.kind === 'detail' ? '<span>Its own scale</span>' : v.kind === 'picture' ? `<select data-lz="${i}" aria-label="Size of ${esc(layOf(v).name)}">${[[.5, 'Small'], [.75, 'Medium'], [1, 'Large'], [1.5, 'Half the sheet'], [2, 'Most of the sheet'], [2.5, 'The whole width']].map(([x, n]) => `<option value="${x}"${Math.abs(x - (v.size || 1)) < 1e-6 ? ' selected' : ''}>${n}</option>`).join('')}</select>` : v.kind === 'table' ? `${layOf(v).parts ? `<select data-lq="${i}" aria-label="Rows of ${esc(layOf(v).name)}">${layOf(v).parts.map((q, n) => `<option value="${n + 1}"${n + 1 === layPart(v) ? ' selected' : ''}>Rows ${q.rows[0]} to ${q.rows[1]}</option>`).join('')}</select>` : ''}<select data-lz="${i}" aria-label="Lettering of ${esc(layOf(v).name)}">${[[1, 'Usual lettering'], [.8, 'Smaller'], [.65, 'Smallest']].map(([x, n]) => `<option value="${x}"${Math.abs(x - (v.size || 1)) < 1e-6 ? ' selected' : ''}>${n}</option>`).join('')}</select>` : `<select data-ls="${i}" aria-label="Scale of ${esc(layOf(v).name)}">${LAY.scales.map(([x, n]) => `<option value="${x}"${Math.abs(x - v.scale) < 1e-6 ? ' selected' : ''}>${esc(n)}</option>`).join('')}</select>`;
  const box = (v, i) => { const [w, h] = laySize(v), over = v.x * W + w > W + 1 || v.y * H + h > H + 1; return `<div data-lv="${i}" tabindex="0" role="button" aria-label="${esc(layOf(v).name)}. Drag it, or move it with the arrow keys." style="position:absolute;left:${v.x * W}px;top:${v.y * H}px;width:${w}px;height:${h}px;box-sizing:border-box;border:1.5px solid ${over ? '#B42318' : '#1F6FEB'};background:${over ? '#FDECEA' : '#E8F1FE'}cc;cursor:move;overflow:hidden;font-size:11px;padding:2px 4px;touch-action:none;user-select:none"><b>${i + 1}</b> ${esc(layName(v))}</div>`; };
  const any = LAY.views.some(v => { const [w, h] = laySize(v); return v.x * W + w > W + 1 || v.y * H + h > H + 1; });
  const boxes = LAY.views.map(v => { const [w, h] = laySize(v); return [v.x * W, v.y * H, v.x * W + w, v.y * H + h]; }), over = LAY.views.map((v, i) => i + 1).filter(i => boxes.some((b, j) => j !== i - 1 && Math.min(b[2], boxes[i - 1][2]) - Math.max(b[0], boxes[i - 1][0]) > 3 && Math.min(b[3], boxes[i - 1][3]) - Math.max(b[1], boxes[i - 1][1]) > 3));
  dialog(`<form id="lyf"><h2>Lay out a sheet</h2>${row('Sheet name', `<input type="text" id="lyn" value="${esc(LAY.name)}" maxlength="60" required>`)}
    <div id="lyp" style="position:relative;width:${W}px;height:${H}px;border:1px solid var(--line2);background:#fff;margin:10px 0;overflow:hidden">${LAY.views.map(box).join('')}</div>
    <p>${any ? '<b style="color:#B42318">A red view runs off the sheet: move it, or give it a smaller scale or smaller lettering.</b> ' : ''}${over.length ? `<b>Views ${over.slice(0, -1).join(', ')} and ${over[over.length - 1]} lie over each other.</b> ` : ''}The white box is an 11 x 17 in sheet. Drag a view to its place.</p>
    <div style="display:flex;gap:8px;align-items:center;margin-bottom:8px"><select id="lya" aria-label="View to add" style="flex:1">${layPick()}</select><button type="button" class="sh-btn sm" id="lyadd">Put it on the sheet</button></div>
    ${LAY.views.map((v, i) => `<div class="rf" style="display:flex;gap:8px;align-items:center"><span style="flex:1"><b>${i + 1}</b> ${esc(layName(v))}</span>${opt(v, i)}<button type="button" class="x" data-lx="${i}" aria-label="Take ${esc(layOf(v).name)} off the sheet">×</button></div>`).join('')}
    <div class="ft"><button type="button" class="sh-btn" data-x>Cancel</button><button class="sh-btn primary">Save the sheet</button></div></form>`);
  const keep = () => { LAY.name = $('#lyn').value; };
  $('#lyadd').onclick = () => { keep(); if (LAY.views.length >= 12) return toast('A sheet holds up to 12 views.', true); const a = LAY.all[+$('#lya').value], fit = LAY.scales.map(s => s[0]).find(s => a.w * s * 72 <= LAY.area[0] * .6 && a.h * s * 72 <= LAY.area[1] * .9) || LAY.scales[LAY.scales.length - 1][0], n = LAY.views.length; LAY.views.push({ kind: a.kind, ref: a.ref, x: Math.min(.6, .02 + .04 * n), y: Math.min(.6, .02 + .04 * n), ...(a.kind === 'picture' ? { size: 1 } : a.kind === 'table' ? { size: [1, .8, .65].find(z => a.pw * z <= LAY.area[0] && a.ph * z <= LAY.area[1]) || .65, ...(a.parts ? { part: Math.min(a.parts.length, 1 + (S.model.layouts || []).filter(l => l.id !== LAY.id).flatMap(l => l.views).concat(LAY.views).filter(x => x.kind === 'table' && x.ref === a.ref).reduce((t, x) => Math.max(t, x.part || 1), 0)) } : {}) } : a.kind === 'detail' ? {} : { scale: fit }) }); if (!layPlace(LAY.views[n])) toast('There is no empty place left for this view. Drag it, or give the views a smaller scale.'); layShow(); };
  $$('[data-lq]').forEach(x => x.onchange = () => { keep(); LAY.views[+x.dataset.lq].part = Number(x.value); layShow(); });
  $$('[data-lz]').forEach(x => x.onchange = () => { keep(); LAY.views[+x.dataset.lz].size = Number(x.value); layShow(); });
  $$('[data-ls]').forEach(x => x.onchange = () => { keep(); LAY.views[+x.dataset.ls].scale = Number(x.value); layShow(); });
  $$('[data-lx]').forEach(x => x.onclick = () => { keep(); LAY.views.splice(+x.dataset.lx, 1); layShow(); });
  $$('[data-lv]').forEach(x => {
    const v = LAY.views[+x.dataset.lv], put = (nx, ny) => { v.x = Math.max(0, Math.min(.98, nx)); v.y = Math.max(0, Math.min(.98, ny)); x.style.left = v.x * W + 'px'; x.style.top = v.y * H + 'px'; };
    x.onpointerdown = ev => { ev.preventDefault(); x.setPointerCapture(ev.pointerId); const o = [ev.clientX, ev.clientY, v.x, v.y]; x.onpointermove = m => put(o[2] + (m.clientX - o[0]) / W, o[3] + (m.clientY - o[1]) / H); x.onpointerup = () => { x.onpointermove = x.onpointerup = null; keep(); layShow(); }; };
    x.onkeydown = ev => { const d = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[ev.key]; if (!d) return; ev.preventDefault(); const s = ev.shiftKey ? .05 : .01; put(v.x + d[0] * s, v.y + d[1] * s); };
  });
  $('#lyf').onsubmit = ev => {
    ev.preventDefault(); keep(); const s = { id: LAY.id, name: LAY.name.trim() || 'Sheet', views: LAY.views.map(v => ({ kind: v.kind, ref: v.ref, x: r3(v.x), y: r3(v.y), ...(v.kind === 'picture' ? { size: v.size || 1 } : v.kind === 'table' ? { size: v.size || 1, ...(layPart(v) > 1 ? { part: layPart(v) } : {}) } : v.kind === 'detail' ? {} : { scale: v.scale }) })) };
    change(m => { const L = m.layouts ||= [], i = L.findIndex(x => x.id === s.id); if (i < 0) L.push(s); else L[i] = s; }); LAY = null; $('#dlg').close(); side(); toast('The sheet is saved. It prints with the others from Export, after the plans and sections and before the schedules.');
  };
}
const layActs = { picnew: picKeep, picdel: d => change(m => { m.pictures = (m.pictures || []).filter(x => x.id !== d.i); if (!m.pictures.length) delete m.pictures; for (const s of m.layouts || []) s.views = s.views.filter(v => !(v.kind === 'picture' && v.ref === d.i)); }), laynew: () => layEdit(), layopen: d => layEdit(d.i), laydel: d => change(m => { m.layouts = (m.layouts || []).filter(x => x.id !== d.i); if (!m.layouts.length) delete m.layouts; }) };
