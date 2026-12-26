/* Enlarged details: a box on a plan or a section that prints larger on the detail sheets, with what is in it named and priced
   (app/bimdetail.py). Loaded before app.js, which owns the model and every helper used here. */
'use strict';
const DSC = [[3, '3"'], [1.5, '1 1/2"'], [1, '1"'], [.75, '3/4"'], [.5, '1/2"'], [.375, '3/8"'], [.25, '1/4"'], [.1875, '3/16"'], [.125, '1/8"']];
const detOne = i => i?.startsWith('dt:') ? S.model.details?.find(d => 'dt:' + d.id === i) : null, detName = d => `${d.no}  ${d.title || (d.cut ? `Part of ${(c => c ? secTitle(c) : 'a section')(S.model.cuts?.find(c => c.id === d.cut))}` : `Part of ${lev(d.level).name}`)}`;
const detHere = () => (S.model.details || []).filter(d => S.sec ? d.cut === S.sec : d.level === S.level && !d.cut), detPts = d => [['d0', [d.box[0], d.box[1]]], ['d1', [d.box[2], d.box[1]]], ['d2', [d.box[2], d.box[3]]], ['d3', [d.box[0], d.box[3]]]];
function detDraw(box, no, on) {      // with g and X, so it draws on a plan and on a section
  const a = X([box[0], box[3]]), b = X([box[2], box[1]]), w = b[0] - a[0], h = b[1] - a[1], col = on ? P.sel : P.ink, r = Math.min(10, Math.abs(w) / 4, Math.abs(h) / 4); g.strokeStyle = col; g.lineWidth = 1.6; g.setLineDash([8, 4]); g.beginPath(); g.roundRect(a[0], a[1], w, h, r); g.stroke(); g.setLineDash([]);
  if (!no) return; const q = [b[0] + 15, a[1] - 6]; g.beginPath(); g.moveTo(b[0] - 2, a[1] + 2); g.lineTo(...q); g.stroke(); g.beginPath(); g.arc(...q, 11, 0, 7); g.fillStyle = P.paper; g.fill(); g.stroke(); text(no, q, 11, col, { b: 1, halo: false });
}
function detPaint() {
  for (const d of detHere()) { const on = S.sel.has('dt:' + d.id); detDraw(d.box, d.no, on); if (on && S.sec && S.sel.size === 1) for (const [, p] of detPts(d)) { const q = X(p); g.beginPath(); g.rect(q[0] - 4, q[1] - 4, 8, 8); g.fillStyle = P.paper; g.fill(); g.strokeStyle = P.sel; g.stroke(); } }
  const a = S.tool === 'detail' && S.draft[0], m = S.sec ? VIEW.snap?.p : S.snap?.p; if (a && m) detDraw([Math.min(a[0], m[0]), Math.min(a[1], m[1]), Math.max(a[0], m[0]), Math.max(a[1], m[1])], '', true);
}
function detHit(p, s) {      // its edge or its number
  for (const d of detHere()) { const [x0, y0, x1, y1] = d.box, q = X(p), n = X([x1, y1]); if (Math.hypot(q[0] - n[0] - 15, q[1] - n[1] + 6) < 13) return 'dt:' + d.id; const c = [[x0, y0], [x1, y0], [x1, y1], [x0, y1]]; if (c.some((k, i) => nearest(p, k, c[(i + 1) % 4]).d * s < 5)) return 'dt:' + d.id; } return null;
}
function detClick(p) {
  const d = S.draft[0]; if (!d) { S.draft = [p]; return draw(); } const box = [Math.min(d[0], p[0]), Math.min(d[1], p[1]), Math.max(d[0], p[0]), Math.max(d[1], p[1])].map(r3); if (box[2] - box[0] < .25 || box[3] - box[1] < .25) return toast('Click a corner farther away.', true); S.draft = [];
  let n = 1; while (S.model.details?.some(x => x.no === String(n))) n++; const id = 'd' + Date.now().toString(36); change(m => { (m.details ||= []).push({ id, no: String(n), box, ...(S.sec ? { cut: S.sec } : { level: S.level }) }); }); setTool('select'); S.sel = new Set(['dt:' + id]); refresh();
}
function detDrag(d, k, p) { const i = +k[1], x = i === 1 || i === 2 ? 2 : 0, y = i > 1 ? 3 : 1, o = d.box; if (Math.abs(p[0] - o[2 - x]) >= .25) o[x] = r3(p[0]); if (Math.abs(p[1] - o[4 - y]) >= .25) o[y] = r3(p[1]); }
function detMove(d, v) { d.box = [d.box[0] + v[0], d.box[1] + v[1], d.box[2] + v[0], d.box[3] + v[1]].map(r3); }
function detTidy() { for (const d of S.model.details || []) { const [a, b, c, e] = d.box; d.box = [Math.min(a, c), Math.min(b, e), Math.max(a, c), Math.max(b, e)]; } }
const detProps = d => `<section><h3>Detail ${esc(d.no)}</h3>${row('Number', inp('dno', d.no))}${row('Title', inp('dtitle', d.title || '', detName({ ...d, title: '' }).replace(/^\S+\s+/, '')))}${row('Scale', `<select data-p="dscale"><option value="">Largest that fits</option>${DSC.map(([v, n]) => `<option value="${v}"${d.scale === v ? ' selected' : ''}>${esc(n)} to a foot</option>`).join('')}</select>`)}${row('Size', `<span>${ft(d.box[2] - d.box[0])} x ${ft(d.box[3] - d.box[1])}</span>`)}<div class="btns"><button class="sh-btn sm primary" data-a="detprint">Print to PDF</button><button class="sh-btn sm" data-a="detzoom">Zoom to it</button><button class="sh-btn sm danger" data-a="del">Delete</button></div></section>`;
const detList = () => { const a = S.model.details || []; return `<section><h3>Enlarged details <button data-a="detnew">Add</button></h3>${a.map(d => `<div class="rf" style="display:flex"><button class="lnk" style="flex:1;text-align:left" data-dt="${esc(d.id)}"${S.sel.has('dt:' + d.id) ? ' aria-current="true"' : ''}>${esc(detName(d))}</button><button class="x" data-dx="${esc(d.id)}" aria-label="Delete detail ${esc(d.no)}">×</button></div>`).join('') || '<p>Draw a box on a plan or a section to print that part larger, with everything in it named.</p>'}${a.length ? '<div class="btns"><button class="sh-btn sm" data-a="detall">Print all details</button></div>' : ''}</section>`; };
function detField(k, v) { const d = detOne([...S.sel][0]); if (!d) return; v = v.trim(); if (k === 'dno' && !v) return side(); change(() => { if (k === 'dno') d.no = v.slice(0, 6); else if (v) d[k.slice(1)] = k === 'dscale' ? Number(v) : v.slice(0, 60); else delete d[k.slice(1)]; }); }
function detGo(d) {      // shows the box, on its plan or its section
  const put = (w, h) => { const [a, b, c, e] = d.box, s = Math.min((w - 120) / (c - a), (h - 140) / (e - b)); return [s, w / 2 - (a + c) / 2 * s, h / 2 + 14 + (b + e) / 2 * s]; };
  if (d.cut) { const go = () => { [Q.s, Q.ox, Q.oy] = put(secCv.clientWidth || 600, secCv.clientHeight || 500); secDraw(); }; if (S.sec !== d.cut) { openCut(d.cut); const t = setInterval(() => { if (VIEW.id === d.cut && VIEW.v && !VIEW.wait) { clearInterval(t); go(); } }, 60); setTimeout(() => clearInterval(t), 20000); } else go(); }
  else { if (S.view === '3d') setView('split'); if (S.sec || S.level !== d.level) setLevel(d.level); [V.s, V.ox, V.oy] = put(cv.clientWidth || 600, cv.clientHeight || 500); }
  S.rsel = null; S.sel = new Set(['dt:' + d.id]); refresh();
}
async function detPrint(ids) {
  toast('Making the PDF'); try { const r = await fetch('/api/modeler/details', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pid, model: S.model, ids, refs: cutAsk('').refs }) }); if (!r.ok) throw new Error((await r.json()).error); const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = ids.length === 1 ? `Detail ${detOne('dt:' + ids[0]).no}.pdf` : 'Enlarged details.pdf'; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); } catch (x) { toast(x.message || 'The PDF could not be made.', true); }
}
const detActs = { detnew: () => setTool('detail'), detall: () => detPrint(S.model.details.map(d => d.id)), detprint: () => detPrint([detOne([...S.sel][0]).id]), detzoom: () => detGo(detOne([...S.sel][0])) };
