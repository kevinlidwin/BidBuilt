/* Staff sized to the job: how much of the supervision the wall estimate starts from (a large job's) a job needs.
   A superintendent who does not work with tools is kept full time by a crew of about FULL_CREW people. A smaller crew shares the
   staff with other jobs, in proportion, but never less than a fifth. FULL_CREW and LEAST are BidLine's assumptions.
   Works in the browser (window.WallStaff) and in Node. */
(function (root) {
  'use strict';
  const FULL_CREW = 7, LEAST = 0.2;
  const LINES = [['GCL_pm', 0], ['GCL_super', 0], ['GCL_pe', 0], ['GCL_safety', 0], ['GCL_trucks', 1]];   // [cost line, share of it that stays whatever the size]
  const n = v => (typeof v === 'number' && isFinite(v) ? v : 0);

  /* average people on the job, from the estimate's own field hours and schedule */
  function crew(E) {
    const hours = n(E.name('ProjDurWeeks')) * n(E.name('HrsPerDay')) * n(E.name('DaysPerWeek'));
    return hours > 0 ? n(E.name('TotalMH')) / hours : 0;
  }
  function share(E) {
    const c = crew(E);
    return c > 0 ? Math.min(1, Math.max(LEAST, Math.round(c / FULL_CREW * 20) / 20)) : 1;
  }
  const cells = E => LINES.map(([name, keep]) => [E.nameKey(name) - 2, keep]).filter(x => x[0] === x[0]);   // the allocation stands two columns before the cost

  /* Put the job's share on the staff lines, or take it off again. st = {on, set: {cell: value given here}, hand: {cell: true}}.
     A figure the person typed is never touched. True when something changed, so the estimate has to be worked out again. */
  function apply(E, st, ready) {
    const on = st.on && ready, s = on ? share(E) : 1;
    let changed = false;
    for (const [k, keep] of cells(E)) {
      const base = n(E.base.get(k)), now = E.overrides.get(k);
      if (st.hand[k] || (E.overrides.has(k) && now !== st.set[k])) continue;
      const v = Math.round((s >= 1 ? base : keep + (base - keep) * s) * 1000) / 1000;
      if (v !== base) st.set[k] = v; else delete st.set[k];
      if (n(E.vals.get(k)) !== v) { E.setInput(k, v); changed = true; }
    }
    return changed;
  }
  const fresh = on => ({ on, set: {}, hand: {} });
  const read = x => (x && typeof x === 'object' ? { on: x.on, set: { ...x.set }, hand: { ...x.hand } } : fresh(undefined));
  const api = { crew, share, cells, apply, fresh, read, FULL_CREW, LEAST };
  if (typeof module !== 'undefined' && module.exports) module.exports = api; else root.WallStaff = api;
})(typeof window !== 'undefined' ? window : globalThis);
