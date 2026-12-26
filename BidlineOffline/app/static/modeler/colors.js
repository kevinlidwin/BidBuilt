/* Colors by what an estimator asks: what has a price, whose work it is, where the money goes, what it is, what a remodel does to
   it (app/bimcolor.py sorts the objects). Loaded before app.js, which owns the model and every helper used here. */
'use strict';
const CO = { got: null, ask: 0, wait: false };      // got: {by, groups, own: {id: group}, refs: {id: [group]}}
const BYS = { '': 'As built', price: 'What is priced', trade: 'Trade', cost: 'Cost', type: 'Type', phase: 'Remodel phase' };
const tintOf = id => CO.got?.groups[CO.got.own[id]]?.color, tintRef = (rid, n) => CO.got?.groups[CO.got.refs[rid]?.[n]]?.color;
async function colorLoad() {      // asks again after every change, so a new wall shows its color
  const n = ++CO.ask; if (!S.by) { CO.got = null; CO.wait = false; return refresh(); } CO.wait = true; colorSide();
  try { const r = await api('/api/modeler/colors', { json: { pid, model: S.model, by: S.by, refs: [...S.shown] } }); if (n === CO.ask) { CO.got = r; CO.wait = false; refresh(); } } catch (x) { if (n === CO.ask) { CO.wait = false; toast(x.message, true); colorSide(); } }
}
function colorBy(by) { S.by = by || ''; CO.got = null; if (S.sec) VIEW.ask = null; colorLoad(); if (S.sec) secLoad(); }
function colorStates() {      // paints the 3D view, once for each answer
  v3.recolor?.('model', CO.got, p => tintOf(p.key)); for (const id of S.shown) v3.recolor?.(id, CO.got, p => tintRef(id, p.key));
}
const colorHtml = () => {
  const g = CO.got?.groups || []; return `<h3>Colors${g.length ? ' <button data-a="colorprint">Print 3D view</button>' : ''}</h3>${row('Color by', `<select data-by>${Object.entries(BYS).map(([k, n]) => `<option value="${k}"${(S.by || '') === k ? ' selected' : ''}>${n}</option>`).join('')}</select>`)}`
    + (CO.wait && !g.length ? `<p>${S.by === 'cost' ? 'Pricing. The first time takes up to half a minute.' : 'Sorting the objects'}</p>` : '') + (g.length ? `<div class="lg">${g.map((x, i) => `<button data-cg="${i}" title="Select these objects"><i style="background:${esc(x.color)}"></i><span>${esc(x.name)}</span><b>${num(x.n)}</b>${CO.got.by === 'cost' ? `<em>${x.cost ? usd(x.cost) : ''}</em>` : ''}</button>`).join('')}</div>` : S.by && !CO.wait ? '<p>Nothing drawn yet.</p>' : '');
};
function colorSide() { const e = document.querySelector('#clr'); if (e && !e.contains(document.activeElement)) e.innerHTML = colorHtml(); }
function colorPick(i) {      // selects what has this color; an opened model's objects can only be counted
  const ids = Object.keys(CO.got.own).filter(k => CO.got.own[k] === i && E[k]), rest = CO.got.groups[i].n - ids.length; S.rsel = null; S.sel = new Set(ids); refresh();
  if (!ids.length) toast(`${num(rest)} object${rest === 1 ? '' : 's'} of an opened model. Set their prices on the Estimate page, or make them editable.`); else if (rest) toast(`${num(ids.length)} selected. ${num(rest)} more belong to an opened model.`);
}
async function colorPrint() {
  if (v3.err || !v3.cv.clientWidth) return toast('Show the 3D view first.', true); const by = S.by, shown = v3.batches.filter(b => b.name === 'model' || S.shown.has(b.name)).flatMap(b => [...new Set(b.parts.filter(p => !p.hidden).map(p => p.key))].map(k => b.name === 'model' ? k : [b.name, k]));
  toast('Making the PDF'); try { const r = await fetch('/api/modeler/colors', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ pid, model: S.model, by, refs: [...S.shown], png: v3.shot(), shown, title: `3D view${by ? ', ' + BYS[by].toLowerCase() : ''}` }) }); if (!r.ok) throw new Error((await r.json()).error); const a = document.createElement('a'); a.href = URL.createObjectURL(await r.blob()); a.download = `${BYS[by]}.pdf`; a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 20000); } catch (x) { toast(x.message || 'The PDF could not be made.', true); }
}
