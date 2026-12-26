/* Bidline workspace shell: the program frame's behaviour (navigation, screens, project pages, menus, dialogs) and the
   building blocks every model's screens are made of (KPI tiles, cards, data tables, bars, schedule bars, line charts).
   Each model page (data center, contractor, retaining walls) supplies its own screens; this file knows nothing about
   any workbook. Browser global: window.Shell. */
(function () {
  'use strict';
  const $ = id => document.getElementById(id);
  const esc = s => String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));

  /* ------------------------------------------------------------ icons (24 px line icons) */
  const P = {
    setup: '<path d="M4 6h9M17 6h3M4 12h3M11 12h9M4 18h11M19 18h1"/><circle cx="15" cy="6" r="2"/><circle cx="9" cy="12" r="2"/><circle cx="17" cy="18" r="2"/>',
    dashboard: '<rect x="3" y="3" width="7.5" height="9" rx="1.5"/><rect x="13.5" y="3" width="7.5" height="5.5" rx="1.5"/><rect x="13.5" y="11.5" width="7.5" height="9.5" rx="1.5"/><rect x="3" y="15" width="7.5" height="6" rx="1.5"/>',
    estimate: '<path d="M9 6h11M9 12h11M9 18h11"/><path d="M4.5 6h.01M4.5 12h.01M4.5 18h.01" stroke-width="3"/>',
    money: '<rect x="3" y="6" width="18" height="12" rx="2"/><circle cx="12" cy="12" r="2.6"/><path d="M6.5 9.5v.01M17.5 14.5v.01" stroke-width="2.6"/>',
    allow: '<path d="M12 3v18M17 7.5c0-1.9-2.2-3-5-3s-5 1.1-5 3 2 2.7 5 3.4 5 1.6 5 3.6-2.2 3-5 3-5-1.1-5-3"/>',
    bids: '<path d="M12 3v18M7 21h10M5 7h14"/><path d="M5 7l-3 6.5a3.6 3.6 0 0 0 6 0zM19 7l-3 6.5a3.6 3.6 0 0 0 6 0z"/>',
    cos: '<path d="M4 7h13l-3-3M20 17H7l3 3"/>',
    schedule: '<rect x="3" y="4.5" width="18" height="16.5" rx="2"/><path d="M3 9.5h18M8 2.5v4M16 2.5v4M7 13.5h6M10 17h7"/>',
    cost: '<path d="M4 20V11M10 20V4M16 20v-8M2 20h20"/>',
    cash: '<path d="M3 17l6-6 4 4 8-8M15 7h6v6"/>',
    risk: '<path d="M12 3.5l9.5 16.5h-19z"/><path d="M12 10v4.5M12 17.6v.01" stroke-width="2"/>',
    reports: '<path d="M6 3h9l5 5v13H6z"/><path d="M15 3v5h5M9 13h7M9 17h7"/>',
    docs: '<path d="M3 6.5a2 2 0 0 1 2-2h4l2 2.2h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    review: '<path d="M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z"/><path d="M8.5 12l2.5 2.5 4.5-5"/>',
    scope: '<rect x="5" y="4" width="14" height="17" rx="2"/><path d="M9 4V2.8h6V4M9 10h6M9 14h6M9 18h3"/>',
    takeoff: '<path d="M3 17L17 3l4 4L7 21z"/><path d="M7.5 12.5l2 2M10.5 9.5l2 2M13.5 6.5l2 2"/>',
    rfis: '<path d="M4 5h16v11H9l-5 4z"/><path d="M10 9a2 2 0 1 1 2.6 1.9c-.4.2-.6.5-.6 1M12 14v.01" stroke-width="1.8"/>',
    forecast: '<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
    bill: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2z"/><path d="M9 8h6M9 12h6M9 16h4"/>',
    home: '<path d="M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>',
    company: '<path d="M4 21V5l8-2v18M12 21h8V9l-8-2M8 8v.01M8 12v.01M8 16v.01M16 12v.01M16 16v.01" stroke-width="1.9"/>',
    settings: '<circle cx="12" cy="12" r="3"/><path d="M12 2.5v3M12 18.5v3M2.5 12h3M18.5 12h3M5.3 5.3l2.1 2.1M16.6 16.6l2.1 2.1M5.3 18.7l2.1-2.1M16.6 7.4l2.1-2.1"/>',
    ml: '<path d="M4 18l5-6 4 3 7-9"/><circle cx="4" cy="18" r="1.6"/><circle cx="9" cy="12" r="1.6"/><circle cx="13" cy="15" r="1.6"/><circle cx="20" cy="6" r="1.6"/>',
    walls: '<path d="M3 5h18v4.5H3zM3 9.5h18V15H3zM3 15h18v4.5H3zM9 5v4.5M15 9.5V15M9 15v4.5"/>',
    geo: '<path d="M2.5 20l6.5-11 4 6.5 3-4.5 5.5 9z"/>',
    pile: '<path d="M6 3v18M12 3v18M18 3v18M3 8h18"/>',
    plan: '<path d="M3 5l6-2 6 2 6-2v16l-6 2-6-2-6 2z"/><path d="M9 3v16M15 5v16"/>',
    profit: '<path d="M4 19h16M6 15l4-4 3 3 5-6"/><path d="M15 8h3v3"/>',
    procure: '<path d="M3 7l9-4 9 4-9 4z"/><path d="M3 7v10l9 4 9-4V7M12 11v10"/>',
    check: '<path d="M5 12.5l4.5 4.5L19 7.5"/>',
    xls: '<path d="M6 3h9l5 5v13H6z"/><path d="M15 3v5h5M9 11l5 6M14 11l-5 6"/>',
    pdf: '<path d="M6 3h9l5 5v13H6z"/><path d="M15 3v5h5M9 13h7M9 17h5"/>',
    ppt: '<rect x="3" y="4" width="18" height="12" rx="1.5"/><path d="M12 16v4M8 20h8M7 12.5l3-3 2.5 2 4-4"/>',
    qb: '<circle cx="12" cy="12" r="9"/><path d="M9.5 8v8M9.5 8h2.5a2.5 2.5 0 0 1 0 5H9.5M14.5 11.5V16"/>',
    upload: '<path d="M12 16V4M7 9l5-5 5 5M4 20h16"/>',
    download: '<path d="M12 4v12M7 11l5 5 5-5M4 20h16"/>',
    reset: '<path d="M4 12a8 8 0 1 0 2.6-5.9M4 4v4.5h4.5"/>',
    undo: '<path d="M9 14 4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
    trash: '<path d="M4 7h16M10 11v6M14 11v6M6 7l1 13h10l1-13M9 7V4h6v3"/>',
    more: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3"/>',
    chev: '<path d="M6 9l6 6 6-6"/>',
    back: '<path d="M15 18l-6-6 6-6"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    dc: '<rect x="4" y="3" width="16" height="7" rx="1.5"/><rect x="4" y="14" width="16" height="7" rx="1.5"/><path d="M8 6.5h.01M8 17.5h.01M12 6.5h4M12 17.5h4" stroke-width="2"/>',
    house: '<path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10M10 20v-6h4v6"/>',
    frame: '<path d="M3 5h18M3 19h18M6 5v14M10.5 5v14M15 5v14M19.5 5v14M6 9h4.5"/>',
    markup: '<path d="M4 20h4L19.5 8.5l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/><path d="M14 20h6"/>',
    store: '<path d="M4 9l1.5-5h13L20 9"/><path d="M4 9h16v1.5a2.7 2.7 0 0 1-5.3 0 2.7 2.7 0 0 1-5.4 0A2.7 2.7 0 0 1 4 10.5z"/><path d="M5.5 13v7h13v-7M10 20v-4h4v4"/>',
    tower: '<path d="M5 21V4h9v17M14 9h5v12M8 8h3M8 12h3M8 16h3M17 13h0M17 17h0" stroke-width="1.8"/>',
    book: '<path d="M4 5.5A2.5 2.5 0 0 1 6.5 3H20v15H6.5A2.5 2.5 0 0 0 4 20.5z"/><path d="M4 20.5A2.5 2.5 0 0 0 6.5 23H20v-5M8 7h8M8 11h6"/>',
    cube: '<path d="M12 2.5 21 7v10l-9 4.5L3 17V7z"/><path d="M3 7l9 4.5L21 7M12 11.5v10"/>',
    legend: '<circle cx="6" cy="6" r="2.5"/><path d="M3.5 12h5M3.5 18l2.5-2.5L8.5 18M12 6h9M12 12h9M12 18h9"/>',
    dot: '<circle cx="12" cy="12" r="3"/>'
  };
  const icon = (name, cls) => `<svg class="${cls || ''}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${P[name] || P.dot}</svg>`;
  const LOGO = '<svg width="26" height="26" viewBox="0 0 30 30" aria-hidden="true"><rect x="1.5" y="1.5" width="27" height="27" rx="6" fill="#2563EB"/><path d="M8 20.5h14M8 15h9M8 9.5h14" stroke="#fff" stroke-width="2.2" stroke-linecap="round"/><path d="M7 24c5-2.4 11-2.4 16.5-.6" stroke="#EB6834" stroke-width="2.4" fill="none" stroke-linecap="round"/></svg>';

  /* ------------------------------------------------------------ formats */
  const isNum = v => typeof v === 'number' && isFinite(v);
  const money = v => (isNum(v) ? (v < 0 ? '(' : '') + '$' + Math.round(Math.abs(v)).toLocaleString('en-US') + (v < 0 ? ')' : '') : '—');
  const money2 = v => (isNum(v) ? (v < 0 ? '(' : '') + '$' + Math.abs(v).toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 }) + (v < 0 ? ')' : '') : '—');
  const mmoney = v => {
    if (!isNum(v)) return '—';
    const a = Math.abs(v), s = v < 0 ? '−' : '';
    if (a >= 1e9) return s + '$' + (a / 1e9).toFixed(2) + 'B';
    if (a >= 1e6) return s + '$' + (a / 1e6).toFixed(a >= 1e8 ? 0 : 1) + 'M';
    if (a >= 1e4) return s + '$' + (a / 1e3).toFixed(0) + 'K';
    return s + '$' + Math.round(a).toLocaleString('en-US');
  };
  const pct = (v, d = 1) => (isNum(v) ? (v * 100).toFixed(d) + '%' : '—');
  const num = (v, d = 0) => (isNum(v) ? v.toLocaleString('en-US', { maximumFractionDigits: d, minimumFractionDigits: d }) : '—');
  const XL0 = Date.UTC(1899, 11, 30);
  const xlDate = v => (isNum(v) ? new Date(XL0 + Math.round(v) * 864e5) : v instanceof Date ? v : null);
  const dateStr = (v, opt) => { const d = xlDate(v); return d ? d.toLocaleDateString('en-US', Object.assign({ timeZone: 'UTC', month: 'short', day: 'numeric', year: 'numeric' }, opt || {})) : (v ? String(v) : '—'); };

  /* ------------------------------------------------------------ the standard modules (groups A to H)
     Every window lists its screens under the same 47 modules, in the same order and with the same names; a module a model has
     no screen for is left out. SCREEN_MODULES says which module each screen belongs to (common: the project pages and project
     controls every model shows). The knowledge library is built from this same map, so a screen's Methods button opens the
     records of its module. Edit klw/kl_screens.py and paste its output here: the library's builder reads it back. */
  const MOD_GROUPS = { A: "Project Setup and Business Development", B: "Plans, Documents and Technical Interpretation", C: "Quantity Takeoff and Estimating", D: "Bidding and Procurement", E: "Construction Planning and Project Controls", F: "Contract Administration and Financial Closeout", G: "Developer and Portfolio-Level Financial Analysis", H: "Reporting and Administration" };
  const MODULES = ["", "Project Setup", "Business Dashboard", "Pipeline and Opportunities", "Bid Register", "Project Program and Scope", "Plans and Uploads", "Document Management", "Drawing Review and Interpretation", "Scope Sheets", "Technical Review", "Specialized Engineering Analysis", "Automated Quantity Takeoff", "Conceptual Estimating", "Detailed Estimating", "Estimate Review and Validation", "Estimate Summary", "Allowances and Alternates", "Value Engineering", "Bid Packages", "Bid Leveling", "Buyout and Procurement", "Long-Lead Procurement", "Crews and Sourcing", "Rates and Cost Settings", "Construction Planning", "Schedule Management", "Resource Planning", "Risk and Contingency", "Change Order Management", "Construction Progress", "Cost Reporting and Job Cost", "Cash Flow and Earned Value", "Schedule and Cost Forecasting", "RFIs and Issue Management", "Proposals and Billing", "Schedule of Values and Pay Applications", "Contract and Commitment Management", "Job Cost and WIP", "Project Financial Model", "Project Closeout", "Pro Forma and Returns", "Project Finance", "Opportunities and Investment Analysis", "Energy and Operations", "Reports and Analytics", "Business Administration", "Data and System Settings"];
  const MOD_LETTER = '_AAAAABBBBBBCCCCCCCDDDDDDEEEEEEEEEEFFFFFFGGGGHHH';   // the group of module n is MOD_LETTER[n]
  const SCREEN_MODULES = {
    "common": {"page/parties": [1, "Contractor names"], "page/overview": [6, "Plans & uploads"], "page/docs": [7, "Documents"], "ctl/subs": [7, "Submittals"], "page/legend": [8, "Legend & abbreviations"], "page/walls": [8, "Walls read from the plans"], "page/scope": [9, "Scope sheets"], "page/review": [10, "Review"], "page/takeoff": [12, "Takeoff"], "page/structural": [12, "Structural quantities"], "page/client": [35, "Client package"], "page/trades": [14, "Trade estimates"], "page/tradebid": [20, "Trade windows"], "page/level": [20, "Trade bid leveling"], "ctl/bids": [20, "Bids & procurement"], "ctl/risk": [28, "Insurance & risk"], "ctl/cos": [29, "Change orders"], "ctl/evm": [32, "Earned value & WBS"], "page/forecast": [33, "Forecast"], "ctl/rfis": [34, "RFIs"], "page/rfis": [34, "RFI drafts"], "page/bill": [35, "Proposals & billing"], "ctl/pay": [36, "Pay applications"], "ctl/closeout": [40, "Closeout & lessons"], "ctl/status": [45, "Status report"]},
    "walls": {"setup": [1, "Setup"], "dashboard": [2, "Bid dashboard"], "report/bid-register": [4, "Bid register"], "report/wall-schedule": [5, "Wall schedule"], "report/scope-checklist": [9, "Scope checklist"], "report/geotechnical-check": [11, "Geotechnical check"], "report/geo-earth-pressure": [11, "Earth pressure"], "report/geo-bearing-capacity": [11, "Bearing capacity"], "report/geo-slope-stability": [11, "Slope stability"], "report/geo-earthwork-and-water": [11, "Earthwork & water"], "report/geo-stress-and-settlement": [11, "Stress & settlement"], "report/geo-soil-and-exploration": [11, "Soil & exploration"], "report/geo-formula-index": [11, "Geo formula index"], "report/takeoff": [12, "Quantity takeoff"], "report/estimate": [14, "Estimate"], "report/pavers": [14, "Pavers"], "report/model-checks": [15, "Model checks"], "report/basis-of-estimate": [15, "Basis of estimate"], "report/market-compare": [15, "Market compare"], "report/bid-summary": [16, "Bid summary"], "report/general-conditions": [16, "General conditions"], "report/alternates-and-ve": [17, "Alternates & VE"], "report/crews": [23, "Crews"], "report/productivity": [23, "Productivity"], "report/labor-rates": [24, "Labor rates"], "report/labor-burden": [24, "Labor burden"], "report/locations": [24, "Locations"], "report/equipment": [24, "Equipment"], "report/materials": [24, "Materials"], "report/pw-compliance": [24, "Prevailing wage compliance"], "report/build-plan-and-procurement": [25, "Build plan & procurement"], "report/schedule-and-cash": [26, "Schedule & cash"], "report/risk-and-contingency": [28, "Risk & contingency"], "report/change-orders": [29, "Change orders"], "report/sov-and-pay-app": [36, "SOV & pay app"], "report/job-cost-and-wip": [38, "Job cost & WIP"], "report/profitability": [39, "Profitability"], "reports": [45, "Reports (all tabs)"], "report/company-profile": [46, "Company profile"]},
    "datacenter": {"setup": [1, "Setup"], "dashboard": [2, "Dashboard"], "report/power-and-space-capacity": [5, "Power & space capacity"], "report/benchmark-library": [13, "Benchmark library"], "report/elemental-summary-uniformat": [13, "Elemental summary (Uniformat)"], "estimate": [14, "Estimate"], "report/basis-of-estimate": [15, "Basis of estimate"], "report/estimate-reconciliation": [15, "Estimate reconciliation"], "allowances": [17, "Allowances & alternates"], "report/value-engineering": [18, "Value engineering"], "report/gc-bid-form": [19, "GC bid form"], "bids": [20, "Bid leveling"], "report/bid-evaluation": [20, "Bid evaluation"], "report/procurement-and-long-lead": [22, "Procurement & long-lead"], "report/location-factors": [24, "Location factors"], "report/commissioning-and-turnover": [25, "Commissioning & turnover"], "schedule": [26, "Schedule"], "risk": [28, "Risk & contingency"], "cos": [29, "Change orders"], "cost": [31, "Cost report"], "evm": [32, "Cash flow & earned value"], "report/forecast-and-trend-analysis": [33, "Forecast & trend analysis"], "report/client-proposal": [35, "Client proposal"], "report/pay-app-review": [36, "Pay app review"], "report/project-close-out": [40, "Project close-out"], "report/investment-pro-forma": [41, "Investment pro forma"], "report/total-development-cost": [41, "Total development cost"], "report/capital-stack-and-returns": [42, "Capital stack & returns"], "report/draw-schedule": [42, "Draw schedule"], "site": [43, "Site selection"], "ops": [44, "Energy & operations"], "report/tco-8-year": [44, "TCO 8-year"], "reports": [45, "Reports (all tabs)"], "report/unit-cost-database": [47, "Unit cost database"]},
    "gc": {"setup": [1, "Setup"], "dashboard": [2, "Dashboard"], "pipeline": [3, "Pipeline"], "program": [5, "Program & takeoff"], "concept": [13, "Conceptual estimate"], "report/historical-cost-database": [13, "Historical cost database"], "report/cost-regression": [13, "Cost regression"], "estimate": [14, "Detailed estimate"], "report/sound-shore-reconciliation": [15, "Estimate reconciliation"], "gmp": [16, "GMP"], "report/sound-shore-general-conditions": [16, "General conditions"], "packages": [19, "Bid packages"], "leveling": [20, "Bid leveling"], "buyout": [21, "Buyout & long-lead"], "report/crew-build-ups-and-production": [23, "Crew build-ups & production"], "report/labor-escalation-and-premium-time": [24, "Labor escalation & premium time"], "report/location-factors": [24, "Location factors"], "sequence": [25, "Sequence & schedule"], "risk": [28, "Risk & key issues"], "cos": [29, "Change orders"], "cash": [32, "Cash flow"], "report/contractor-cash-flow": [39, "Contractor cash flow"], "proforma": [41, "Pro forma & returns"], "report/roic-and-irr-forecast": [41, "ROIC & IRR forecast"], "finance": [42, "Project finance"], "opps": [43, "Opportunities"], "reports": [45, "Reports (all tabs)"], "report/estimating-team-and-actions": [46, "Estimating team & actions"], "report/estimating-standards": [47, "Estimating standards"]},
    "controls": {"setup": [1, "Setup & lists"], "g/subs": [7, "Submittals"], "g/bids": [20, "Bids & procurement"], "g/risk": [28, "Insurance & risk"], "g/cos": [29, "Change orders"], "g/evm": [32, "Earned value & WBS"], "g/rfis": [34, "RFIs"], "g/pay": [36, "Pay applications"], "g/closeout": [40, "Closeout & lessons"], "status": [45, "Status report"], "reports": [45, "All tabs"]},
    "store": {"setup": [1, "Setup"], "dashboard": [2, "Dashboard"], "g/timeline": [25, "Timeline & budget"], "schedule": [26, "Opening schedule"], "g/staffing": [27, "Staffing & training"], "g/opening": [40, "Opening day"], "g/proforma": [41, "Pro forma"], "g/site": [43, "Site selection"], "g/post": [45, "After opening"], "reports": [45, "All tabs"]},
    "framing": {"setup": [1, "Project & scope"], "dashboard": [2, "Business dashboard"], "register": [4, "Bid register"], "estimate": [14, "Estimate"], "crews": [23, "Crews & sourcing"], "settings": [24, "Rates & settings"], "proposal": [35, "Proposal"], "finance": [39, "Financial model"]},
    "main": {"projects": [2, "Start"], "project": [1, "Project"], "parties": [1, "Contractor names"], "overview": [6, "Plans & uploads"], "docs": [7, "Documents"], "subs": [7, "Submittals"], "sheets": [8, "Drawing sheets"], "legend": [8, "Legend & abbreviations"], "walls": [8, "Walls read from the plans"], "wallquote": [14, "Wall quote with my rates"], "scope": [9, "Scope sheets"], "review": [10, "Review"], "takeoff": [12, "Takeoff"], "schedules": [8, "Schedules"], "finish": [14, "Finish the estimate"], "workbench": [12, "Takeoff Workbench"], "structural": [12, "Structural quantities"], "client": [35, "Client package"], "trades": [14, "Trade estimates"], "tradebid": [20, "Trade windows"], "bom": [14, "Bill of materials"], "ve": [18, "Value engineering"], "level": [20, "Bid leveling"], "cos": [29, "Change orders"], "forecast": [33, "Forecast"], "rfis": [34, "RFIs"], "bill": [35, "Proposals & billing"], "company": [46, "Company profile"], "labor": [24, "Labor rates"], "names": [46, "Contractor names"], "knowledge": [47, "Knowledge library"], "models": [47, "ML models"], "learning": [47, "AI learning"], "settings": [47, "Local AI setup"], "about": [47, "About & licenses"]}
  };   // @@end
  let APP = '', lastScreen = '';
  const mapOf = (app, id) => (SCREEN_MODULES[app] || {})[id] || SCREEN_MODULES.common[id] || null;
  // the module of a screen, or of the page a place inside it belongs to (g/rfis/rfi-log, page/docs/divs/32)
  function moduleOf(app, id) {
    const parts = String(id || '').split('/');
    for (let n = parts.length; n > 0; n--) { const m = mapOf(app, parts.slice(0, n).join('/')); if (m) return m[0]; }
    return 0;
  }
  const order = (app, id) => { const a = Object.keys(SCREEN_MODULES[app] || {}).indexOf(id); if (a >= 0) return a; const c = Object.keys(SCREEN_MODULES.common).indexOf(id); return c >= 0 ? 500 + c : 999; };
  /* groups -> the same screens arranged by module: lettered groups (A to H) of modules, each with its screens in order.
     Groups marked keep:'top' or keep:'bottom' stay as they are (a link back to the model, All projects); a screen the map does
     not know goes to a last group, Other. */
  function byModule(groups, app) {
    const top = [], bottom = [], mods = new Map(), other = [];
    for (const g of groups) {
      if (!g) continue;
      if (g.keep) { (g.keep === 'bottom' ? bottom : top).push(g); continue; }
      for (const it of g.items) {
        const m = it.module || moduleOf(app, it.id);
        if (!m) { other.push(it); continue; }
        if (!mods.has(m)) mods.set(m, []);
        mods.get(m).push(it);
      }
    }
    const out = top.slice();
    for (const L of 'ABCDEFGH') {
      const ms = [...mods.keys()].filter(m => MOD_LETTER[m] === L).sort((a, b) => a - b);
      if (ms.length) out.push({ title: L + ' · ' + MOD_GROUPS[L], letter: L, modules: ms.map(m => ({ mod: m, screens: mods.get(m).map((it, i) => [it, i])
        .sort((a, b) => (order(app, a[0].id) - order(app, b[0].id)) || (a[1] - b[1])).map(x => x[0]) })) });
    }
    if (other.length) out.push({ title: 'Other', items: other });
    return out.concat(bottom);
  }
  // a screen named like its module ("Bid leveling" in Bid Leveling, "Setup" in Project Setup) needs no line of its own
  const words = s => String(s).toLowerCase().replace(/&/g, ' and ').split(/[^a-z0-9]+/).filter(Boolean).map(w => w.replace(/s$/, ''));
  const sameName = (label, mod) => { const m = new Set(words(mod)); return words(label).every(w => m.has(w)); };
  /* the rows of one module: its name (linking to its first screen); for the module that is open, its screens below it, the
     open screen marked. Every window shows the same module names in the same order. */
  function moduleRows(md, active) {
    const s = md.screens, first = s[0], name = MODULES[md.mod], counted = s.filter(x => x.count);
    const head = { id: first.id, href: first.href, icon: first.icon, label: name, mod: md.mod, hint: s.map(x => x.label).join(' · '),
      count: counted.length === 1 ? counted[0].count : counted.length ? counted.length : 0, warn: counted.some(x => x.warn) };
    if (s.length === 1 && sameName(first.label, name)) return [Object.assign(head, { cur: first.cur, nav: first.id })];
    if (md.mod !== active) return [Object.assign(head, { nav: '' })];
    const seen = new Set();
    return [Object.assign(head, { nav: '', open: true, count: 0 })].concat(s.map(it => {
      let label = it.label;
      if (seen.has(String(label).toLowerCase())) label += String(it.id).startsWith('ctl/') ? ' (project controls)' : ' (2)';
      seen.add(String(label).toLowerCase());
      return Object.assign({}, it, { label, sub: true, mod: md.mod, nav: it.id });
    }));
  }
  // the module that is open: the Methods panel's, the open screen's, or (Bidline's main window) the screen marked current
  function activeModule() {
    if (String(current).startsWith('kl/')) return +String(current).slice(3) || 0;
    if (handler) return moduleOf(APP, current);
    for (const g of NAV_ALL || []) for (const md of g.modules || []) if (md.screens.some(x => x.cur)) return md.mod;
    return 0;
  }
  // the Methods button: the knowledge library's records for the module of the screen that is open, in the window's frame
  function addMethods() {
    const acts = document.querySelector('.sh-acts');
    if (!APP || APP === 'main' || $('klBtn') || !acts || !/^https?:$/.test(location.protocol)) return;   // Bidline's own window lists the library
    const b = document.createElement('button');
    b.type = 'button'; b.className = 'sh-btn'; b.id = 'klBtn'; b.textContent = 'Methods';
    b.title = 'The knowledge library: the methods, formulas and sources behind this screen';
    b.onclick = () => { if (String(current).startsWith('kl/')) go(lastScreen || defaultId); else go('kl/' + moduleOf(APP, current)); };
    acts.insertBefore(b, acts.firstChild);
  }
  function openMethods(m) {
    const n = +m || 0;
    setTitle(n ? 'Methods · ' + MODULES[n] : 'Methods');
    showFrame(`/?embed=1#knowledge/for/${encodeURIComponent(APP || 'all')}/${n}/${encodeURIComponent(lastScreen || '')}`);   // the screen's own methods first
  }

  /* ------------------------------------------------------------ navigation and screens */
  let NAV = [], current = '', handler = null, defaultId = '';
  // groups: [{title, items: [{id, label, icon, href, count, warn, cur, module}]}]; with app, arranged by the standard modules
  let NAV_ALL = null;
  function setNav(groups, app) {
    if (app) { APP = app; NAV_ALL = byModule(groups, app); addMethods(); } else { NAV_ALL = null; NAV = groups.filter(Boolean); }
    renderNav();
  }
  function renderNav() {
    const n = $('nav'); if (!n) return;
    if (NAV_ALL) { const act = activeModule(); NAV = NAV_ALL.map(g => (g.modules ? { title: g.title, items: g.modules.flatMap(md => moduleRows(md, act)) } : g)); }
    n.innerHTML = NAV.map(g => (g.title ? `<h4>${esc(g.title)}</h4>` : '') + g.items.map(it => {
      const nav = it.nav === undefined ? it.id : it.nav, cls = [it.sub ? 'sub' : '', it.open ? 'open' : ''].filter(Boolean).join(' ');
      return `<a href="${esc(it.href || '#' + it.id)}"${nav ? ` data-nav="${esc(nav)}"` : ''}${it.mod ? ` data-mod="${it.mod}"` : ''}${cls ? ` class="${cls}"` : ''}${it.cur ? ' aria-current="page"' : ''}` +
        `${it.hint && it.hint !== it.label ? ` title="${esc(it.hint)}"` : ''}${it.target ? ` target="${it.target}"` : ''}>${it.sub ? '' : icon(it.icon)}<span>${esc(it.label)}</span>` +
        `${it.count ? `<span class="cnt${it.warn ? ' warn' : ''}">${esc(it.count)}</span>` : ''}${it.mod && !it.sub ? `<span class="mn" aria-hidden="true">${it.mod}</span>` : ''}</a>`;
    }).join('')).join('');
    mark();
  }
  // every screen the sidebar holds, the open module's and the others' alike: [{id, label, module}]
  const navScreens = () => (NAV_ALL || NAV).flatMap(g => (g.modules ? g.modules.flatMap(md => md.screens.map(s => ({ id: s.id, label: s.label, module: md.mod })))
    : (g.items || []).map(s => ({ id: s.id, label: s.label, module: s.module || 0 }))));
  function mark() {
    if (!handler) return;   // a page that marks its own links (Bidline's main window)
    const k = $('klBtn'); if (k) k.setAttribute('aria-pressed', String(String(current).startsWith('kl/')));
    document.querySelectorAll('#nav a[data-nav]').forEach(a => {
      const id = a.dataset.nav, on = current === id || current.startsWith(id + '/');
      if (on) a.setAttribute('aria-current', 'page'); else a.removeAttribute('aria-current');
    });
    const cur = document.querySelector('#nav a[aria-current=page]') || document.querySelector('#nav a.open');
    if (cur && cur.scrollIntoView) cur.scrollIntoView({ block: 'nearest' });   // the open screen stays in sight in a long list
  }
  const hashNow = () => decodeURIComponent((location.hash || '').slice(1)) || defaultId;
  function start(fn, def) { handler = fn; defaultId = def; window.addEventListener('hashchange', () => run(hashNow())); run(hashNow()); }
  function run(id) {
    const was = NAV_ALL && activeModule();
    current = id; closeMenus();
    if (NAV_ALL && activeModule() !== was) renderNav(); else mark();   // another module opens: show its screens
    if (String(id).startsWith('kl/')) { openMethods(String(id).slice(3)); return; }   // the knowledge library, in this window
    lastScreen = id;
    handler && handler(id);
  }
  function go(id) { if (hashNow() === id) run(id); else location.hash = id; }
  function setTitle(t, sub) { if ($('screenTitle')) $('screenTitle').textContent = t; if (sub !== undefined && $('projline')) $('projline').textContent = sub; document.title = t + ' · Bidline'; }

  /* the content area shows either the model's own screens or a project page (Bidline's documents, billing...) in a frame */
  function showFrame(url) {
    const c = $('content'), f = $('frame');
    c.hidden = true; f.hidden = false;
    f.src = url;   // always reloaded, so the page shows the numbers this estimate has just saved
    document.querySelector('.sh-main').classList.add('framed');
    window.scrollTo(0, 0);
  }
  function showContent() {
    const c = $('content'), f = $('frame');
    if (f && !f.hidden) { f.hidden = true; f.removeAttribute('src'); }
    c.hidden = false;
    document.querySelector('.sh-main') && document.querySelector('.sh-main').classList.remove('framed');
  }
  function screen(id) {   // the section element for a screen, created on first use; the others hide
    showContent();
    const c = $('content');
    let el = document.getElementById('scr-' + id);
    if (!el) { el = document.createElement('section'); el.id = 'scr-' + id; el.className = 'sh-screen'; c.appendChild(el); }
    for (const s of c.children) if (s.classList.contains('sh-screen') || s.dataset.screen) s.hidden = s !== el;
    return el;
  }

  /* ------------------------------------------------------------ menus, dialogs, toasts */
  function closeMenus() { document.querySelectorAll('.sh-pop.on').forEach(p => { p.classList.remove('on'); const b = p.previousElementSibling; if (b) b.setAttribute('aria-expanded', 'false'); }); }
  document.addEventListener('click', e => { if (!e.target.closest('.sh-pop')) closeMenus(); });
  document.addEventListener('keydown', e => { if (e.key === 'Escape') { closeMenus(); closeModal(false); } });
  // items: {h: 'heading'} | {sep: true} | {icon, label, sub, action(), href, disabled, title}
  function menu(btn, pop, items) {
    btn.setAttribute('aria-haspopup', 'true'); btn.setAttribute('aria-expanded', 'false');
    const draw = () => {
      const list = typeof items === 'function' ? items() : items;
      pop.innerHTML = list.map((it, i) => it.h ? `<h5>${esc(it.h)}</h5>` : it.sep ? '<hr>' :
        `<${it.href ? `a href="${esc(it.href)}"${it.download ? ` download="${esc(it.download)}"` : ''}` : 'button type="button"'} class="sh-mi" data-i="${i}"${it.disabled ? ' aria-disabled="true"' : ''}${it.title ? ` title="${esc(it.title)}"` : ''}>${icon(it.icon || 'dot')}<span><b>${esc(it.label)}</b>${it.sub ? `<span>${esc(it.sub)}</span>` : ''}</span></${it.href ? 'a' : 'button'}>`).join('');
      pop.querySelectorAll('[data-i]').forEach(el => el.addEventListener('click', ev => {
        const it = list[+el.dataset.i];
        if (it.disabled) { ev.preventDefault(); if (it.why) toast(it.why); return; }
        if (it.action) { ev.preventDefault(); closeMenus(); it.action(); } else closeMenus();
      }));
    };
    btn.addEventListener('click', e => {
      e.stopPropagation();
      const on = !pop.classList.contains('on');
      closeMenus();
      if (on) { draw(); pop.classList.add('on'); btn.setAttribute('aria-expanded', 'true'); const f = pop.querySelector('.sh-mi'); if (f) f.focus(); }
    });
  }
  let toastT = null;
  function toast(msg, ms = 4200, act) {
    let t = $('shToast');
    if (!t) { t = document.createElement('div'); t.id = 'shToast'; t.className = 'sh-toast'; t.setAttribute('role', 'status'); document.body.appendChild(t); }
    t.innerHTML = `<span>${esc(msg)}</span>${act ? `<button type="button">${esc(act.label)}</button>` : ''}`;
    if (act) t.querySelector('button').onclick = () => { t.classList.remove('on'); act.run(); };
    t.classList.add('on'); clearTimeout(toastT); toastT = setTimeout(() => t.classList.remove('on'), ms);
  }
  let modalDone = null;
  function closeModal(v) { const m = $('shModal'); if (m && m.classList.contains('on')) { m.classList.remove('on'); if (modalDone) { const f = modalDone; modalDone = null; f(v); } } }
  // a dialog: resolves true (OK) or false (Cancel / Escape). body is HTML; onOpen(box) can wire fields.
  function modal({ title, body, ok = 'OK', cancel = 'Cancel', danger = false, onOpen }) {
    let m = $('shModal');
    if (!m) { m = document.createElement('div'); m.id = 'shModal'; m.className = 'sh-modal'; m.setAttribute('role', 'dialog'); m.setAttribute('aria-modal', 'true'); document.body.appendChild(m); m.addEventListener('click', e => { if (e.target === m) closeModal(false); }); }
    m.innerHTML = `<div class="box"><h2>${esc(title)}</h2><div class="mb">${body || ''}</div><div class="row">${cancel ? `<button type="button" class="sh-btn ghost" data-r="0">${esc(cancel)}</button>` : ''}<button type="button" class="sh-btn ${danger ? 'danger' : 'primary'}" data-r="1">${esc(ok)}</button></div></div>`;
    m.classList.add('on');
    return new Promise(res => {
      modalDone = res;
      m.querySelectorAll('[data-r]').forEach(b => b.onclick = () => closeModal(b.dataset.r === '1'));
      if (onOpen) onOpen(m.querySelector('.box'));
      const f = m.querySelector('input,select,textarea,[data-r="1"]'); if (f) f.focus();
    });
  }
  function saving(on) { const s = $('savedState'); if (!s) return; s.classList.toggle('busy', !!on); s.textContent = on ? 'Saving…' : 'Saved'; }

  /* ------------------------------------------------------------ files */
  function saveBlob(name, blob) {
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a'); a.href = url; a.download = name; document.body.appendChild(a); a.click();
    setTimeout(() => { URL.revokeObjectURL(url); a.remove(); }, 4000);
  }
  async function download(url, fallbackName) {   // a server file (PDF, CSV, IIF): fetched, so an error shows as a message, not a blank page
    const r = await fetch(url);
    if (!r.ok) { let m = 'The file could not be made.'; try { m = (await r.json()).error || m; } catch (e) { /* not JSON */ } throw new Error(m); }
    const cd = r.headers.get('Content-Disposition') || '';
    const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
    saveBlob(m ? decodeURIComponent(m[1]) : fallbackName, await r.blob());
  }
  const loaded = {};
  function loadScript(src) {
    if (!loaded[src]) loaded[src] = new Promise((res, rej) => { const s = document.createElement('script'); s.src = src; s.onload = res; s.onerror = () => rej(new Error('Could not load ' + src)); document.head.appendChild(s); });
    return loaded[src];
  }

  /* ------------------------------------------------------------ building blocks (HTML strings) */
  const kpis = items => `<div class="kpis">${items.filter(Boolean).map(k => `<div class="kpi ${k.cls || ''}"><span>${esc(k.label)}</span><b title="${esc(k.title || k.value)}">${esc(k.value)}</b>${k.sub ? `<small>${esc(k.sub)}</small>` : ''}</div>`).join('')}</div>`;
  const card = (title, body, o = {}) => `<div class="card ${o.cls || ''}"${o.id ? ` id="${o.id}"` : ''}>${title || o.actions ? `<div class="card-h"><div><h2>${esc(title || '')}</h2>${o.sub ? `<p>${esc(o.sub)}</p>` : ''}</div>${o.actions || ''}</div>` : ''}${body}</div>`;
  const head = (title, sub, actions) => `<div class="sh-screen-head"><div><h2>${esc(title)}</h2>${sub ? `<p>${sub}</p>` : ''}</div>${actions || ''}</div>`;
  function bars(rows, o = {}) {
    const max = o.max || Math.max(1e-9, ...rows.map(r => Math.abs(r.value) || 0));
    return `<div class="bars">${rows.map(r => `<div class="bar"><span class="lb" title="${esc(r.label)}">${esc(r.label)}</span><span class="tr"><span class="fl" style="width:${Math.max(0, Math.min(100, (Math.abs(r.value) || 0) / max * 100)).toFixed(2)}%${r.color ? ';background:' + r.color : ''}"></span></span><span class="v">${esc(r.text !== undefined ? r.text : mmoney(r.value))}</span></div>`).join('')}</div>`;
  }
  // cols: [{label, cls}], rows: [{cells: [html...], cls, attrs}]
  function table(cols, rows, o = {}) {
    return `<div class="dt-wrap"${o.maxh ? ` style="max-height:${o.maxh}"` : ''}><table class="dt ${o.cls || ''}"><thead><tr>${cols.map(c => `<th class="${c.cls || ''}"${c.w ? ` style="width:${c.w}"` : ''}>${esc(c.label)}</th>`).join('')}</tr></thead><tbody>${rows.length ? rows.map(r => `<tr class="${r.cls || ''}" ${r.attrs || ''}>${r.cells.map((h, i) => `<td class="${(r.tdcls && r.tdcls[i]) || cols[i] && cols[i].cls || ''}">${h}</td>`).join('')}</tr>`).join('') : `<tr><td colspan="${cols.length}" class="sh-empty">${esc(o.empty || 'Nothing here yet.')}</td></tr>`}</tbody></table></div>`;
  }
  // tasks: [{label, sub, start, finish (Excel serials or Dates), phase, milestone, crit}]
  function gantt(tasks, o = {}) {
    const t0 = d => (xlDate(d) || new Date(NaN)).getTime();
    const ok = tasks.filter(t => isFinite(t0(t.start)) && isFinite(t0(t.finish)));
    if (!ok.length) return '<p class="sh-empty">No dated activities.</p>';
    const lo = Math.min(...ok.map(t => t0(t.start))), hi = Math.max(...ok.map(t => t0(t.finish)));
    const span = Math.max(864e5, hi - lo), pos = d => ((t0(d) - lo) / span * 100);
    const ticks = []; const d = new Date(lo); d.setUTCDate(1);
    const months = span / (30.4 * 864e5), stepM = months > 48 ? 6 : months > 24 ? 3 : months > 10 ? 2 : 1;
    while (d.getTime() <= hi) { if (d.getTime() >= lo) ticks.push(new Date(d)); d.setUTCMonth(d.getUTCMonth() + stepM); }
    const today = o.today ? t0(o.today) : null;
    const tick = ticks.map(x => `<span class="gtick" style="left:${pos(x).toFixed(2)}%">${x.toLocaleDateString('en-US', { timeZone: 'UTC', month: 'short', year: '2-digit' })}</span>`).join('');
    const mk = t => t.milestone ? `<span class="gm" style="left:${pos(t.finish).toFixed(2)}%" title="${esc(t.label)}: ${esc(dateStr(t.finish))}"></span>` :
      `<span class="gb${t.crit ? ' crit' : ''}" style="left:${pos(t.start).toFixed(2)}%;width:${Math.max(0.4, pos(t.finish) - pos(t.start)).toFixed(2)}%" title="${esc(t.label)}: ${esc(dateStr(t.start))} – ${esc(dateStr(t.finish))}"></span>`;
    const line = today !== null && today >= lo && today <= hi ? `<span class="gtoday" style="left:${pos(o.today).toFixed(2)}%" title="Data date"></span>` : '';
    return `<div class="gantt"><div class="gaxis"><div class="gl muted">${esc(o.title || 'Activity')}</div><div class="gt">${tick}</div></div>${ok.map(t => `<div class="gr${t.phase ? ' ph' : ''}"><div class="gl" title="${esc(t.label)}">${esc(t.label)}${t.sub ? `<small>${esc(t.sub)}</small>` : ''}</div><div class="gt">${line}${mk(t)}</div></div>`).join('')}</div>`;
  }
  // series: [{name, values (null = gap), color, dash}]
  function lineChart(labels, series, o = {}) {
    const W = o.w || 760, H = o.h || 280, L = 64, R = 14, T = 12, B = 34;
    const all = series.flatMap(s => s.values.filter(isNum));
    if (!all.length) return '<p class="sh-empty">No data yet.</p>';
    let lo = Math.min(0, ...all), hi = Math.max(...all); if (hi === lo) hi = lo + 1;
    const step = niceStep(hi - lo); hi = Math.ceil(hi / step) * step; lo = Math.floor(lo / step) * step;
    const x = i => L + (labels.length < 2 ? 0 : i / (labels.length - 1)) * (W - L - R), y = v => T + (1 - (v - lo) / (hi - lo)) * (H - T - B);
    const yf = o.yfmt || mmoney;
    let g = '';
    for (let v = lo; v <= hi + step / 2; v += step) g += `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="currentColor" stroke-opacity=".12"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="currentColor" fill-opacity=".6">${esc(yf(v))}</text>`;
    const every = Math.max(1, Math.ceil(labels.length / 12));
    labels.forEach((lb, i) => { if (i % every === 0 || i === labels.length - 1) g += `<text x="${x(i).toFixed(1)}" y="${H - 12}" text-anchor="middle" font-size="11" fill="currentColor" fill-opacity=".6">${esc(lb)}</text>`; });
    const paths = series.map(s => { let d = '', pen = false; s.values.forEach((v, i) => { if (!isNum(v)) { pen = false; return; } d += (pen ? 'L' : 'M') + x(i).toFixed(1) + ' ' + y(v).toFixed(1); pen = true; }); return `<path d="${d}" fill="none" stroke="${s.color}" stroke-width="2.4"${s.dash ? ' stroke-dasharray="6 5"' : ''} stroke-linejoin="round"/>`; }).join('');
    return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label || 'Chart')}">${g}${paths}</svg><div class="lg">${series.map(s => `<span><i style="background:${s.color}"></i>${esc(s.name)}</span>`).join('')}</div></div>`;
  }
  function niceStep(span) { if (!(span > 0)) return 1; const raw = span / 5, p = Math.pow(10, Math.floor(Math.log10(raw))); for (const m of [1, 2, 2.5, 5, 10]) if (m * p >= raw - 1e-12) return m * p; return 10 * p; }
  // a vertical bar chart: [{label, value}] -> SVG
  function columnChart(rows, o = {}) {
    const W = o.w || 760, H = o.h || 260, L = 64, R = 10, T = 12, B = 46;
    const vals = rows.map(r => r.value).filter(isNum); if (!vals.length) return '<p class="sh-empty">No data yet.</p>';
    let hi = Math.max(0, ...vals), lo = Math.min(0, ...vals); if (hi === lo) hi = lo + 1;
    const step = niceStep(hi - lo); hi = Math.ceil(hi / step) * step; lo = Math.floor(lo / step) * step;
    const y = v => T + (1 - (v - lo) / (hi - lo)) * (H - T - B), bw = (W - L - R) / rows.length;
    let g = '';
    for (let v = lo; v <= hi + step / 2; v += step) g += `<line x1="${L}" x2="${W - R}" y1="${y(v).toFixed(1)}" y2="${y(v).toFixed(1)}" stroke="currentColor" stroke-opacity=".12"/><text x="${L - 8}" y="${(y(v) + 4).toFixed(1)}" text-anchor="end" font-size="11" fill="currentColor" fill-opacity=".6">${esc((o.yfmt || mmoney)(v))}</text>`;
    rows.forEach((r, i) => {
      const v = isNum(r.value) ? r.value : 0, x0 = L + i * bw + bw * 0.18, w = bw * 0.64, y0 = y(Math.max(0, v)), h = Math.abs(y(v) - y(0));
      g += `<rect x="${x0.toFixed(1)}" y="${y0.toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(1, h).toFixed(1)}" rx="3" fill="${r.color || o.color || '#2563EB'}"><title>${esc(r.label)}: ${esc((o.vfmt || mmoney)(v))}</title></rect>`;
      g += `<text x="${(x0 + w / 2).toFixed(1)}" y="${H - 28}" text-anchor="middle" font-size="10.5" fill="currentColor" fill-opacity=".7">${esc(String(r.short || r.label).slice(0, 10))}</text>`;
    });
    return `<div class="chart"><svg viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(o.label || 'Chart')}">${g}</svg></div>`;
  }

  /* project controls: the logs and reports every project type shares (/controls/). Every model lists them the same way in its
     sidebar and opens them inside its own window, like the project pages. */
  const CONTROLS = [['status', 'Status report', 'reports'], ['rfis', 'RFIs', 'rfis'], ['subs', 'Submittals', 'procure'], ['cos', 'Change orders', 'cos'],
    ['pay', 'Pay applications', 'bill'], ['evm', 'Earned value & WBS', 'cash'], ['bids', 'Bids & procurement', 'bids'], ['risk', 'Insurance & risk', 'risk'],
    ['closeout', 'Closeout & lessons', 'check']];
  function controlsNav(pid) { return pid ? { title: 'Project controls', items: CONTROLS.map(([id, label, ic]) => ({ id: 'ctl/' + id, label, icon: ic })) } : null; }
  function controlsRoute(id, pid, before) {
    if (!pid || !String(id).startsWith('ctl/')) return false;
    const g = String(id).slice(4), it = CONTROLS.find(c => c[0] === g);
    if (!it) return false;
    setTitle(it[1]);
    Promise.resolve(before ? before() : null).then(() => showFrame(`/controls/?pid=${encodeURIComponent(pid)}&embed=1#g/${g}`));
    return true;
  }
  window.Shell = { CONTROLS, controlsNav, controlsRoute, MODULES, MOD_GROUPS, SCREEN_MODULES, moduleOf, byModule, navScreens, $, esc, icon, LOGO, isNum, money, money2, mmoney, pct, num, xlDate, dateStr, setNav, renderNav, start, go, setTitle, showFrame, showContent,
    screen, menu, closeMenus, toast, modal, closeModal, saving, saveBlob, download, loadScript, kpis, card, head, bars, table, gantt, lineChart, columnChart, niceStep };
})();
