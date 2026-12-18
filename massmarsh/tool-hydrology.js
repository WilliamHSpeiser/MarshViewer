/* Hydrology Viewer (MarshViewer): baseline statistics on the mapped marsh hydrology features of a selected assessment area.
 *
 * Step 1 is the shared assessment-area selection of the core (marsh units of the New England states, or a drawn shape).
 * Step 2 lists the feature types as drop-downs: Pools, Channels, Ditches. Each has a check box beside its name that puts the
 * layer on the map or takes it off, independently of the drop-down: the triangle only opens the statistics. Opening the
 * statistics for the first time also turns the layer on, unless the reader already set the box. A fourth drop-down, All
 * Hydrology Features, appears while all three boxes are ticked.
 *
 * Pools: every pool of the flagship inventory (data/pools/<ST>.geojson, scripts/build_hydrology_data.py) that intersects a
 * selected marsh unit (property u of a pool = the unit ids it touches), drawn and coloured by its stored Landsat MNDWI slope as
 * in the MassMarsh Pool Viewer (summer scenes 1985-2026, MNDWI per year; "growth rate" in this tool). The section shows the
 * cumulative distribution of pool sizes and a histogram of growth rates. Min Pool / Max Pool limit those two plots (and the
 * polygon download) to a size range; the map and the Priority List always show every pool of the area (William, 2026-12-08).
 * The Priority List is the n largest or the n fastest-growing pools over 900 m2, labelled on the map, removable one by one.
 * Connected pools (property c = 1: within 1 m of a mapped channel or ditch) are counted under the pool total and have their own
 * check box, on by default; unticked, they leave the map, the statistics and the Priority List (William, 2026-12-15).
 * Pool versions (William, 2026-12-17): the Version selection at the top of the Pools drop-down switches between v2 (data/pools, the
 * default) and v4 (data/pools_v4/<ST>.geojson.gz, scripts/build_pools_v4.py: the cleaned v4 layer, gzip unpacked by the core).
 * Every pool feature follows it: map colours, the two plots, Min/Max Pool, the polygon downloads, the Priority List, the Connected
 * pools box and count, the pool pop-ups, and the per-unit pool areas of Selected Hydrology Features (hydro/unit_stats.json for v2,
 * hydro/unit_stats_v4.json for v4, loaded on first use). Pool ids (pid) are numbered per version, so a switch clears the selected
 * pool; the pools removed from the Priority List are kept per version. The choice is kept for the session. Pools outside every
 * marsh unit (u = [], e.g. all Rhode Island v4 pools) are reached only by a drawn area that touches no marsh unit, as before.
 * A click on a pool opens a pop-up with its figures and its Landsat MNDWI time series ("pool time series in the pop-up" below).
 *
 * Channels and ditches (William, 2026-12-15): the five-state hydrology layer cut to the marsh units, one shape per unit and
 * type (data/hydro/chunks/<cell>.json, compact; data/hydro/unit_stats.json holds the areas and ditch lengths per unit;
 * scripts/build_hydrology_features.py). Flat colours. A click on a channel or ditch opens a pop-up with the unit's figures and
 * the Landsat MNDWI time series of the clicked place (2026-12-17, see "channel and ditch time series" below; pools are not
 * part of that section). Channels: total area, percent of the
 * assessment area (the selected marsh units) covered, and a Ranking List of the marsh units with the most channel area.
 * Ditches: total length and area, percent covered, and a Ranking List by total ditch length or by percent of the unit
 * occupied by ditches. Selected Hydrology Features (William, 2026-12-16): shown while two or more of the Pools, Channels
 * and Ditches boxes are ticked; the same statistics for the ticked layers together. Percent rankings list
 * marsh units larger than PCT_MIN_UNIT_M2 only, so a sliver of a unit that is all channel does not head the list.
 * A drawn assessment area uses the whole marsh units it touches for these statistics.
 */
(function (MM) {
  'use strict';
  var el = MM.el, add = MM.add, button = MM.button, setStatus = MM.setStatus, S = MM.S, map = MM.map;
  var PAL = MM.PALETTES.MNDWI, DEFAULT_RANGE = 0.03;
  var GROWTH_MIN_AREA = 900;                 // By Growth Rate lists pools larger than this (m2): one Landsat pixel is 900 m2
  var DEFAULT_N = 10;                        // pools in the Priority List; half the pools available (rounded down) when fewer than 10
  var CYAN = '#00e5ff';
  // Ditches are pink, not orange: orange is the shrinking end of the pool growth-rate colours
  var FEAT = { c: { name: 'channels', one: 'channel', Name: 'Channels', color: '#ffde00', layer: 'hvfc' }, d: { name: 'ditches', one: 'ditch', Name: 'Ditches', color: '#ff3d9a', layer: 'hvfd' } };
  var PCT_MIN_UNIT_M2 = 10000;               // percent rankings list marsh units larger than this (1 ha)
  var STATS = null, CHUNKS = {};             // unit_stats.json and the decoded chunk files, kept for the session
  var REQ = 0;                               // bumped whenever the tool is cleared: a pool load that answers later is dropped
  // pool layer versions: the MM.load name of the pools and the file of their per-unit areas (v2: the pool columns of unit_stats.json)
  var VERSIONS = { v2: { load: 'pools', stats: null }, v4: { load: 'pools_v4', stats: 'hydro/unit_stats_v4.json' } };
  var POOL_V = 'v2';                         // the version shown; kept for the session (a new assessment area keeps it)
  var STATS4 = null;                         // unit_stats_v4.json, loaded the first time v4 pool areas per unit are needed
  var H = fresh();
  function rankState(mode) { return { open: false, mode: mode, n: null, nUser: false, removed: {}, listed: [], ui: {} }; }
  function featState(mode) { return { on: false, touched: false, open: false, opacity: 1, rank: rankState(mode) }; }
  function fresh() { return { base: null, connOn: true, feat: { c: featState('area'), d: featState('len') }, comb: { open: false, rank: rankState('area') }, units: null, units4: false, unitArea: 0, unitsLoading: null, shapes: null, shapesLoading: null, unitSel: null, all: null, subset: [], min: null, max: null, colorMin: -DEFAULT_RANGE, colorMax: DEFAULT_RANGE, layerOn: false, layerTouched: false, opacity: 1, loading: null, statsOpen: false, prioOpen: false, mode: 'size', n: null, nUser: false, removed: {}, removedV: {}, listed: [], selected: null, ui: {} }; }
  function themeBlue() { try { return getComputedStyle(document.documentElement).getPropertyValue('--mv-blue').trim() || '#1270A6'; } catch (e) { return '#1270A6'; } }

  // ---------- formatting ----------
  function slopeOf(f) { var v = f.properties.sl; return (v === null || v === undefined) ? null : v; }
  function fmtSlope(v) { return v === null ? 'n/a' : (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(5); }
  function fmtArea(a) { return (a >= 100 ? Math.round(a) : +a.toFixed(1)).toLocaleString('en-US') + ' m²'; }
  function rgbToHex(c) { var m = /rgb\((\d+),\s*(\d+),\s*(\d+)\)/.exec(c); if (!m) return c; return '#' + [1, 2, 3].map(function (i) { return ('0' + (+m[i]).toString(16)).slice(-2); }).join(''); }
  function poolColor(f) { var v = slopeOf(f); return v === null ? '#888888' : rgbToHex(MM.rampColor(v, PAL, H.colorMin, H.colorMax)); }

  // ---------- drop-down section: grey triangle (cyan on hover) that turns down when open ----------
  // o.check: { label, disabled, title, onChange(checked) } adds a check box to the right of the name (the layer's map switch);
  // a click on it never opens or closes the drop-down. info is a short note after it (loading, nothing found).
  function disclosure(parent, label, o) {
    var wrap = el('div', 'hv-disc'), head = el('div', 'hv-disc-head'), body = el('div', 'hv-disc-body');
    head.tabIndex = 0; head.setAttribute('role', 'button'); head.setAttribute('aria-expanded', 'false');
    head.appendChild(el('span', 'hv-tri')); head.appendChild(el('span', 'hv-disc-label', label));
    var box = null, info = null;
    if (o.check) {
      box = el('input', 'hv-disc-check'); box.type = 'checkbox'; box.disabled = !!o.check.disabled; box.title = o.check.title || o.check.label; box.setAttribute('aria-label', o.check.label);
      ['click', 'keydown', 'keyup'].forEach(function (ev) { box.addEventListener(ev, function (e) { e.stopPropagation(); }); });
      box.addEventListener('change', function () { if (o.check.onChange) o.check.onChange(box.checked); });
      head.appendChild(box); info = el('span', 'hv-disc-info'); head.appendChild(info);
    }
    body.style.display = 'none'; wrap.appendChild(head); wrap.appendChild(body); parent.appendChild(wrap);
    var open = false, built = false;
    function toggle() {
      open = !open; wrap.classList.toggle('open', open); head.setAttribute('aria-expanded', String(open)); body.style.display = open ? '' : 'none';
      if (open && !built) { built = true; if (o.build) o.build(body); }
      if (open && o.open) o.open(body); if (!open && o.close) o.close(body);
    }
    head.addEventListener('click', toggle);
    head.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); toggle(); } });
    return { wrap: wrap, body: body, toggle: toggle, box: box, info: info };
  }

  // ---------- Step 2 ----------
  function clearTool() {
    REQ++; map.closePopup(); MM.clearToolLayers(); MM.mapLegend(null); MM.mapOpacity(null);   // STATS and CHUNKS stay: they do not depend on the selection
    ['cdf', 'hist'].forEach(function (k) { var c = H.ui[k]; if (c && c._chart) { c._chart.destroy(); c._chart = null; } });
    H = fresh();
  }
  function showMain() {
    clearTool(); MM.clearSide(); MM.titlePanel('Hydrology Viewer'); S.activeTool = 'hydrology_viewer'; S.step = 2;
    add(el('div', 'pv-step', 'Step 2: Explore Hydrology Features'));
    add(el('div', 'pv-small', 'Selected region: ' + (S.selection ? S.selection.label : '')));
    add(el('div', 'pv-h', 'Hydrology layers'));
    add(el('div', 'pv-small', 'Tick the box beside a layer to show it on the map. Click the triangle to open its statistics.')).style.marginBottom = '8px';
    H.ui.poolsDisc = disclosure(MM.side, 'Pools', { build: buildPools,
      check: { label: 'Show pools on the map', onChange: function (on) { H.layerTouched = true; setLayer(on); syncCombined(); } },
      open: function () { H.statsOpen = true; if (!H.layerTouched && !H.layerOn) { H.ui.poolsDisc.box.checked = true; setLayer(true); syncCombined(); } else drawLabels(); },   // first look at the statistics: the layer comes on with them
      close: function () { H.statsOpen = false; drawLabels(); } });                                 // the Priority List labels go with the list
    H.ui.disc = {};
    ['c', 'd'].forEach(function (k) {
      H.ui.disc[k] = disclosure(MM.side, FEAT[k].Name, { build: function (b) { buildFeat(k, b); },
        check: { label: 'Show ' + FEAT[k].name + ' on the map', onChange: function (on) { H.feat[k].touched = true; setFeat(k, on); } },
        open: function () { H.feat[k].open = true; if (!H.feat[k].touched && !H.feat[k].on) { H.ui.disc[k].box.checked = true; setFeat(k, true); } else drawUnitLabels(); },
        close: function () { H.feat[k].open = false; drawUnitLabels(); } });
    });
    H.ui.combDisc = disclosure(MM.side, 'Selected Hydrology Features', { build: buildCombined, open: function () { H.comb.open = true; drawUnitLabels(); }, close: function () { H.comb.open = false; drawUnitLabels(); } });
    H.ui.combDisc.wrap.style.display = 'none';              // shown while two or more layer boxes are ticked
    MM.backButton(function () { MM.startTool('hydrology_viewer'); });
  }

  // ---------- pools of the selection ----------
  function selectionPools(pools) {                            // pools touching a selected marsh unit (and the drawn shape, when one was drawn)
    var s = S.selection; if (!s) return [];
    var uset = {}; (s.unitIds || []).forEach(function (id) { uset[id] = true; }); var byUnit = (s.unitIds || []).length > 0;
    var clipB = s.clip ? MM.bboxOf(s.clip) : null;
    return pools.features.filter(function (f) {
      if (byUnit) { var u = f.properties.u || [], hit = false; for (var i = 0; i < u.length; i++) if (uset[u[i]]) { hit = true; break; } if (!hit) return false; }
      else if (!s.clip) return false;
      return !s.clip || MM.featureTouchesPolys(f, s.clip, clipB);
    });
  }
  function headInfo(text) { var d = H.ui.poolsDisc; if (d && d.info) d.info.textContent = text || ''; }
  function ensurePools() {                                    // the pools of the selection in the current version, loaded once for the map layer and the statistics
    if (H.loading) return H.loading;
    var req = REQ, ver = POOL_V; headInfo('loading...');
    var p = H.loading = MM.load(VERSIONS[ver].load).then(function (pools) {
      if (req !== REQ || ver !== POOL_V) return false;        // the tool was cleared or the version changed meanwhile
      H.base = selectionPools(pools); H.all = shownPools(); H.subset = H.all.slice();
      var slopes = H.base.map(slopeOf).filter(function (v) { return v !== null; });   // colour range: every pool of the selection
      var m = Math.max(Math.abs(MM.percentile(slopes, 0.02)), Math.abs(MM.percentile(slopes, 0.98))); if (!isFinite(m) || m === 0) m = DEFAULT_RANGE; H.colorMin = -m; H.colorMax = m;
      headInfo(H.base.length ? '' : 'no pools in this area'); return true;
    });
    p.catch(function () { if (req === REQ && ver === POOL_V && H.loading === p) { headInfo('could not load pools'); H.loading = null; } });
    return p;
  }
  // The Version selection: every pool feature is rebuilt from the other version's pools (map, statistics, Priority List, Selected
  // Hydrology Features). Pool ids are per version: the selected pool and a pool pop-up are dropped, the pools removed from the Priority
  // List are kept per version (H.removedV) and come back with their version. The reader's settings (layer box, Connected pools box,
  // Min/Max Pool, Priority List order and length) are kept.
  function setVersion(v) {
    if (!VERSIONS[v] || v === POOL_V) return;
    H.removedV[POOL_V] = H.removed; H.removed = H.removedV[v] || {};
    POOL_V = v; closePoolPopup();
    H.loading = null; H.base = null; H.all = null; H.subset = []; H.selected = null; H.listed = [];
    ['hvgrey', 'hvcol', 'hvsel', 'hvlabels'].forEach(MM.removeToolLayer); mapChrome(); headInfo('');
    if (H.ui.status) loadPoolSection();                       // the statistics, when the drop-down was opened
    if (H.layerOn) setLayer(true);                            // the map layer
    refreshCombined();                                        // the pool areas per marsh unit
  }
  function isConnected(f) { return f.properties.c === 1; }
  function shownPools() { return H.connOn ? H.base.slice() : H.base.filter(function (f) { return !isConnected(f); }); }
  function setConnected(on) {                                 // the Connected pools box: off takes them out of the map, the statistics and the Priority List
    H.connOn = on; if (!H.base) return;
    H.all = shownPools();
    if (H.selected !== null && !findPool(H.selected)) { H.selected = null; map.closePopup(); }
    if (H.layerOn) drawPools();
    if (H.ui.cdf) applySubset();
    refreshPriority(); refreshCombined();
  }
  function connLine() {
    var ui = H.ui; if (!ui.connLine || !H.base) return; var n = H.base.filter(isConnected).length;
    setStatus(ui.connLine, n.toLocaleString('en-US') + ' pool' + (n === 1 ? '' : 's') + ' connected to the tidal network' + (H.connOn ? '' : ' (left out)'), H.connOn ? 'green' : '#888');
  }
  function setLayer(on) {                                     // the Pools check box: the layer on the map, with or without the statistics open
    H.layerOn = on; if (!on) { hidePools(); return; }
    ensurePools().then(function (ok) { if (ok && H.layerOn) drawPools(); }).catch(function () {});
  }
  function buildPools(body) {
    var ui = H.ui;
    var vrow = el('div', 'hv-row'), vlab = el('label', 'hv-lab', 'Version'); vlab.htmlFor = 'hv-ver';
    ui.ver = MM.select([['v2', 'v2'], ['v4', 'v4']], POOL_V, '64px'); ui.ver.id = 'hv-ver';
    vrow.title = 'Pool layer version. v2: the pool layer shown so far. v4: the newer pool layer, with many more pools, down to a few square metres. Each version numbers its pools separately.';
    vrow.appendChild(vlab); vrow.appendChild(ui.ver); body.appendChild(vrow);
    ui.ver.addEventListener('change', function () { setVersion(ui.ver.value); });
    var crow = el('div', 'hv-row'); ui.conn = el('input', 'hv-disc-check'); ui.conn.type = 'checkbox'; ui.conn.id = 'hv-conn'; ui.conn.checked = H.connOn; ui.conn.disabled = true;
    var clab = el('label', 'hv-lab', 'Connected pools'); clab.htmlFor = 'hv-conn'; crow.title = 'Pools within 1 m of a mapped channel or ditch. Untick to leave them out of the map, the statistics and the Priority List.';
    crow.appendChild(ui.conn); crow.appendChild(clab); body.appendChild(crow);
    ui.conn.addEventListener('change', function () { setConnected(ui.conn.checked); });
    ui.status = el('div'); body.appendChild(ui.status);
    ui.connLine = el('div'); ui.connLine.title = crow.title; body.appendChild(ui.connLine);
    ui.content = el('div'); ui.content.style.display = 'none'; body.appendChild(ui.content);
    loadPoolSection();
  }
  function loadPoolSection() {                                // the section's figures for the pools of the current version (first opening, version switch)
    var ui = H.ui, req = REQ, ver = POOL_V;
    setStatus(ui.status, 'Loading pools...', '#888', true); ui.connLine.textContent = ''; ui.conn.disabled = true; ui.content.style.display = 'none';
    ensurePools().then(function (ok) {
      if (!ok || req !== REQ || ver !== POOL_V) return;
      if (!H.base.length) { setStatus(ui.status, 'No ' + ver + ' pools found in this area.', '#c00'); return; }
      ui.conn.disabled = false;
      if (!ui.cdf) buildPoolsContent(); else ui.content.style.display = '';
      applySubset(); refreshPriority();
    }).catch(function (e) { if (req === REQ && ver === POOL_V) setStatus(ui.status, 'Error loading pools: ' + (e && e.message || e), '#c00'); });
  }
  function buildPoolsContent() {
    var ui = H.ui, c = ui.content; c.innerHTML = ''; c.style.display = '';
    ui.cdf = el('div'); c.appendChild(ui.cdf);
    ui.hist = el('div'); c.appendChild(ui.hist);
    var row = el('div', 'hv-row');                            // Min Pool / Max Pool on one line: the size range of the two plots
    function bound(id, text) { var l = el('label', 'hv-lab', text); l.htmlFor = id; var i = el('input', 'hv-num'); i.type = 'text'; i.inputMode = 'decimal'; i.id = id; i.autocomplete = 'off'; row.appendChild(l); row.appendChild(i); return i; }
    ui.min = bound('hv-min', 'Min Pool (m²)'); ui.max = bound('hv-max', 'Max Pool (m²)');
    c.appendChild(row);
    ui.subsetNote = el('div', 'pv-note'); c.appendChild(ui.subsetNote);
    var timer = null;
    function read() { clearTimeout(timer); var lo = parseBound(ui.min.value), hi = parseBound(ui.max.value);
      if (lo === false || hi === false || (lo !== null && hi !== null && lo > hi)) { ui.subsetNote.textContent = lo === false || hi === false ? 'Enter pool sizes as numbers of square metres (or leave a box empty).' : 'Min Pool is larger than Max Pool.'; ui.subsetNote.style.color = '#c00'; return; }
      if (lo === H.min && hi === H.max) { subsetNote(); return; }
      H.min = lo; H.max = hi; applySubset(); }
    [ui.min, ui.max].forEach(function (i) { i.addEventListener('change', read); i.addEventListener('keydown', function (e) { if (e.key === 'Enter') read(); }); i.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(read, 700); }); });
    var dl = el('div', 'hv-row'); dl.appendChild(el('span', 'hv-lab', 'Download pool polygons:'));
    dl.appendChild(button('GeoJSON', function () { exportPools('geojson'); }, 'small')); dl.appendChild(button('KML', function () { exportPools('kml'); }, 'small')); dl.appendChild(button('Shapefile', function () { exportPools('shp'); }, 'small'));
    c.appendChild(dl);
    ui.dlNote = el('div', 'pv-note'); c.appendChild(ui.dlNote);
    disclosure(c, 'Priority List', { build: buildPriority, open: function () { H.prioOpen = true; refreshPriority(); }, close: function () { H.prioOpen = false; drawLabels(); } });
  }
  function parseBound(text) { var t = String(text || '').replace(/,/g, '').trim(); if (!t) return null; var v = Number(t); return (isFinite(v) && v >= 0) ? v : false; }
  function rangeWords() { return H.min === null && H.max === null ? '' : H.min !== null && H.max !== null ? fmtArea(H.min) + ' to ' + fmtArea(H.max) : H.min !== null ? 'at least ' + fmtArea(H.min) : 'at most ' + fmtArea(H.max); }
  function subsetNote() {
    var ui = H.ui, n = H.subset.length, N = H.all.length; ui.subsetNote.style.color = '#666';
    ui.subsetNote.textContent = rangeWords() ? n.toLocaleString('en-US') + ' of ' + N.toLocaleString('en-US') + ' pools are ' + rangeWords() + '. The two plots and the polygon download use this size range; the map and the Priority List show every pool.' : 'Type a size range to limit the two plots (and the polygon download) to pools of that size.';
  }
  function applySubset() {
    var ui = H.ui, lo = H.min, hi = H.max;
    H.subset = H.all.filter(function (f) { var a = f.properties.a; return (lo === null || a >= lo) && (hi === null || a <= hi); });
    var N = H.all.length, n = H.subset.length;
    setStatus(ui.status, N.toLocaleString('en-US') + ' ' + POOL_V + ' pool' + (N === 1 ? '' : 's') + ' in the selected region' + (rangeWords() ? ', ' + n.toLocaleString('en-US') + ' in the plotted size range' : ''), 'green');
    connLine(); subsetNote(); ui.dlNote.textContent = '';
    drawCharts();                                             // only the plots follow the size range
  }

  // ---------- map ----------
  function hidePools() { ['hvgrey', 'hvcol', 'hvsel', 'hvlabels'].forEach(MM.removeToolLayer); mapChrome(); map.closePopup(); }
  // Legend (lower left) and transparency sliders (bottom centre) for whichever of the three layers are on the map
  function mapChrome() {
    var box = el('div'), any = false, rows = [];
    var poolsOn = H.layerOn && H.all && H.all.length;
    if (poolsOn && H.all.some(function (f) { return slopeOf(f) !== null; })) {
      any = true; box.appendChild(el('div', 'pv-h', 'Pool growth rate (' + POOL_V + ' pools, Landsat MNDWI slope/year)'));
      var bar = el('div', 'pv-legend-bar'); bar.style.background = 'linear-gradient(to right, ' + PAL.join(', ') + ')'; box.appendChild(bar);
      var l = el('div', 'pv-legend-labels'); l.appendChild(el('span', '', H.colorMin.toFixed(4) + ' (Shrinking)')); l.appendChild(el('span', '', '0')); l.appendChild(el('span', '', H.colorMax.toFixed(4) + ' (Growing)')); box.appendChild(l);
    }
    if (poolsOn) rows.push({ label: 'Pools', value: H.opacity, onInput: setOpacity });
    ['c', 'd'].forEach(function (k) {
      if (!H.feat[k].on || !H.shapes || !H.shapes[k].length) return;
      any = true; var r = el('div', 'hv-leg-row'), sw = el('span', 'hv-swatch'); sw.style.background = FEAT[k].color; r.appendChild(sw); r.appendChild(el('span', '', FEAT[k].Name)); box.appendChild(r);
      rows.push({ label: FEAT[k].Name, value: H.feat[k].opacity, onInput: function (v) { setFeatOpacity(k, v); } });
    });
    MM.mapLegend(any ? box : null);
    MM.mapOpacity(rows.length ? rows : null, 'Layer Transparency');
  }
  // Layer transparency: the slider at the bottom of the map, as in the MassMarsh Pool Viewer (0 = invisible, 1 = opaque). The value is
  // kept while the layer is switched off and on; the selected pool's cyan outline and the list labels stay fully visible.
  function setOpacity(v) {
    H.opacity = v; var g = MM.layers.tool.hvgrey, c = MM.layers.tool.hvcol;
    if (g) g.setStyle({ opacity: v, fillOpacity: 0 }); if (c) c.setStyle({ opacity: v, fillOpacity: v });
  }
  function drawPools() {
    MM.removeToolLayer('hvgrey'); MM.removeToolLayer('hvcol');
    var grey = H.all.filter(function (f) { return slopeOf(f) === null; }), col = H.all.filter(function (f) { return slopeOf(f) !== null; });   // every pool of the area, whatever the plotted size range
    function each(f, lyr) { lyr.on('click', function (e) { L.DomEvent.stop(e); poolClicked(f, e.latlng); }); }
    if (grey.length) MM.addToolLayer('hvgrey', L.geoJSON({ type: 'FeatureCollection', features: grey }, { renderer: MM.canvas, style: { color: '#888888', weight: 1, opacity: H.opacity, fill: true, fillOpacity: 0 }, onEachFeature: each }));
    if (col.length) MM.addToolLayer('hvcol', L.geoJSON({ type: 'FeatureCollection', features: col }, { renderer: MM.canvas, style: function (f) { return { color: '#000000', weight: 1, opacity: H.opacity, fillColor: MM.rampColor(slopeOf(f), PAL, H.colorMin, H.colorMax), fillOpacity: H.opacity }; }, onEachFeature: each }));
    mapChrome(); drawSelected(); drawLabels();
  }
  function findPool(pid) { for (var i = 0; i < H.all.length; i++) if (H.all[i].properties.pid === pid) return H.all[i]; return null; }
  function drawSelected() {                                   // the selected pool: cyan outline
    MM.removeToolLayer('hvsel'); if (!H.layerOn || H.selected === null) return; var f = findPool(H.selected); if (!f) return;
    MM.addToolLayer('hvsel', L.geoJSON(f, { renderer: MM.canvas, interactive: false, style: { color: CYAN, weight: 3, opacity: 1, fill: false, lineJoin: 'round' } }));
  }
  function drawLabels() {                                     // the ids of the listed pools, above each pool
    MM.removeToolLayer('hvlabels'); if (!H.layerOn || !H.statsOpen || !H.prioOpen || !H.listed.length) return;
    var g = L.layerGroup();
    H.listed.forEach(function (f) {
      var b = MM.featureBbox(f); var m = L.marker([b[3], (b[0] + b[2]) / 2], { icon: L.divIcon({ className: 'hv-pool-label', html: '<span>' + f.properties.pid + '</span>', iconSize: [0, 0] }), keyboard: false, title: 'Pool ' + f.properties.pid });
      m.on('click', function () { selectPool(f, false); markRow(); }); g.addLayer(m);
    });
    MM.addToolLayer('hvlabels', g);
  }
  function popupNode(f) {
    var p = f.properties, d = el('div', 'hv-pop'); d.appendChild(el('div', 'hv-pop-h', 'Pool ' + p.pid + ' (' + p.st + ', ' + POOL_V + ')'));
    var sl = slopeOf(f);
    d.appendChild(el('div', '', 'MNDWI growth rate: ' + (sl === null ? 'not available (fewer than 14 summer Landsat scenes)' : fmtSlope(sl) + ' per year')));
    d.appendChild(el('div', '', 'Size: ' + fmtArea(p.a)));
    d.appendChild(el('div', '', 'Connected to the tidal network: ' + (isConnected(f) ? 'yes' : 'no')));
    return d;
  }
  function poolClicked(f, latlng) { selectPool(f, false); markRow(); poolPopup(f, latlng); }
  function selectPool(f, centre) {
    H.selected = f.properties.pid; drawSelected();
    if (!centre) return;
    // keep the reader's zoom; one level closer only while the pool is still small on screen (and never past zoom 17)
    var b = MM.featureBbox(f), z = map.getZoom(); var px = map.project([b[3], b[2]], z).distanceTo(map.project([b[1], b[0]], z));
    if (px < 40 && z < 17) z += 1;
    map.setView([(b[1] + b[3]) / 2, (b[0] + b[2]) / 2], z, { animate: true });
  }

  // ---------- pool time series in the pop-up (William, 2026-12-17) ----------
  // The pop-up keeps the pool's figures (popupNode) and adds its Landsat MNDWI time series, built live from the pixel cube by core
  // pixelListSeries over the pool's own Landsat pixels (property px = [[zone, xi, yi, row, col], ...], written with the pool's slopes by
  // scripts/build_pool_slopes.py, which pixelListSeries follows exactly: per-day mean over the pixels, scenes from 1985 on). It is shown
  // with the core's seriesPanel as in the massmarshviewer.com Pool Viewer: season (Summer, the season of the map colours, by default; or
  // All scenes), date-range trends, change point, y axis, zoom, expand, CSV and PNG; no tide subset (no lat is passed). The chart's trend
  // is the least-squares line of the plotted points, drawn and quoted only with at least POOL_MIN_SCENES points (the rule of the stored
  // slopes; seriesPanel option minTrendObs), so the summer trend equals the pool's growth rate on the map (sl) and the all-scenes trend
  // its all-year rate (sly). px null: not computed yet; []: no pixel. Size and re-fitting as featSeriesPopup (popupSize, TS_PAD_*);
  // the chart is destroyed when the pop-up closes.
  var POOL_MIN_SCENES = 14, POOL_FIRST_DAY = 366, PIXEL_M2 = 900;
  var poolPop = null;                                         // the open pool pop-up (closed when the version changes)
  function closePoolPopup() { if (poolPop && poolPop.isOpen()) map.closePopup(poolPop); poolPop = null; }
  function refitOnResize(pop, root, st) {                     // the ResizeObserver of featSeriesPopup: pop.update() one frame after the content height changes; returns the stop function
    var lastH = -1, raf = 0, ro = typeof ResizeObserver === 'function' ? new ResizeObserver(function () {
      if (raf) return; raf = requestAnimationFrame(function () {
        raf = 0; var h = root.offsetHeight; if (!st.alive || Math.abs(h - lastH) < 2 || !pop.isOpen()) return; lastH = h;
        var cn = root.parentNode, top = cn ? cn.scrollTop : 0; pop.update(); if (cn) cn.scrollTop = top;   // update() re-inserts the content: keep the reader's scroll position
      });
    }) : null;
    if (ro) ro.observe(root);
    return function () { if (ro) ro.disconnect(); if (raf) cancelAnimationFrame(raf); };
  }
  function tStat(pts, fit) {                                  // slope / its standard error, as the stored t: sqrt(residual sum of squares / (n - 2) / sum of squared year deviations)
    var n = pts.length, m = 0, sxx = 0; if (n < 3 || !fit || fit.slope === null || fit.slope === undefined) return null;
    pts.forEach(function (q) { m += q.years; }); m /= n; pts.forEach(function (q) { sxx += (q.years - m) * (q.years - m); });
    var se = Math.sqrt(Math.max(fit.rss, 0) / (n - 2) / sxx); return se > 0 && isFinite(se) ? fit.slope / se : null;
  }
  function seasonImages(px) {                                 // {summer, all}: Landsat images from 1985 on at the pool's pixels, counted as pixelListSeries counts nImages (per zone the largest block count, zones added)
    var keys = {}, per = {};
    px.forEach(function (q) { var k = MM.pxBlockKey(q); if (MM.blockListed({ tile: k.split('/')[0], row: q[3], col: q[4] }, 'Landsat')) keys[k] = q[0]; });
    return Promise.all(Object.keys(keys).map(function (k) {
      return MM.loadBlock(k, 'Landsat').then(function (h) {   // already in the block cache: pixelListSeries loaded it
        var c = { summer: 0, all: 0 }, z = per[keys[k]] = per[keys[k]] || { summer: 0, all: 0 };
        for (var s = 0; s < h.nsc; s++) { var d = h.days[s]; if (d < POOL_FIRST_DAY) continue; c.all++; if (MM.inSeasonKey(MM.EPOCH_MS + d * MM.DAY_MS, 'summer')) c.summer++; }
        z.summer = Math.max(z.summer, c.summer); z.all = Math.max(z.all, c.all);
      }, function () {});
    })).then(function () { var out = { summer: 0, all: 0 }; Object.keys(per).forEach(function (z) { out.summer += per[z].summer; out.all += per[z].all; }); return out; });
  }
  function poolPopup(f, latlng) {
    var p = f.properties, name = 'Pool ' + p.pid + ' (' + POOL_V + ', ' + p.st + ')', sl = slopeOf(f);
    var st = { alive: true, season: 'summer', res: null, note: null, panel: null };
    var sz = popupSize(), root = el('div', 'hv-pop hv-ts'); root.appendChild(popupNode(f));
    var holder = el('div', 'hv-ts-body'); root.appendChild(holder);
    var pop = poolPop = L.popup({ className: 'pv-site-popup hv-ts-popup', minWidth: sz.w, maxWidth: sz.w, maxHeight: sz.h, autoPanPaddingTopLeft: L.point(sz.padX, TS_PAD_TOP), autoPanPaddingBottomRight: L.point(sz.padX, TS_PAD_BOTTOM) }).setLatLng(latlng).setContent(root).openOn(map);
    var stopRefit = refitOnResize(pop, root, st);
    pop.on('remove', function () {
      st.alive = false; stopRefit(); if (poolPop === pop) poolPop = null;
      var c = st.panel && st.panel.chart; if (c && c._chart) { c._chart.destroy(); c._chart = null; }
    });
    st.panel = MM.seriesPanel(holder, { pointColor: '#9c27b0', seriesLabel: 'Pool mean', clickWord: 'a pool', chartOpt: { index: 'MNDWI' }, minTrendObs: POOL_MIN_SCENES,
      titleFn: function (kind) { return [name, (kind === 'main' ? 'Mean MNDWI' : kind === 'bp' ? 'MNDWI with Custom Breakpoints' : 'MNDWI with Change Point') + ' (Landsat 5-9' + (st.season === 'summer' ? ', summer' : '') + ')']; },   // two lines (the pop-up is narrow); the pool's name keeps the CSV / PNG file names apart
      captionFn: function (P) { return 'Landsat 5-9 (1985-present' + (st.season === 'summer' ? ', Jun-Aug' : '') + ') | ' + (P && P.nImages ? P.nImages : '?') + ' images'; } });
    function info(pts) {                                      // the lines above the chart
      var out = [el('div', 'pv-h', 'Time series of this pool')], r = st.res;
      if (pts) {
        var summer = st.season === 'summer', fit = pts.length >= POOL_MIN_SCENES ? MM.linearFit(MM.xy(pts)) : null, ok = !!fit && fit.slope !== null && fit.slope !== undefined;
        var same = ok && summer && sl !== null && (Number(fit.slope.toFixed(6)) === sl || Math.abs(fit.slope - sl) < 6e-7);   // equal to the map's growth rate at its 6 decimals
        out.push(el('div', 'hv-ts-trend', 'Mean MNDWI trend: ' + (ok ? fmtTrend(fit.slope) + ' per year' : 'n/a (fewer than ' + POOL_MIN_SCENES + ' scenes)')));
        var t = ok ? tStat(pts, fit) : null; if (t !== null) t = Math.round(t * 1000) / 1000;   // 3 decimals, as the stored t that decides significance
        if (ok) {
          var nt = el('div', 'pv-note', '(straight-line trend of the ' + (summer ? 'June to August' : 'year-round') + ' points in the chart' + (same ? ': the growth rate above' : '') + (t === null ? '' : Math.abs(t) >= 2 ? '; statistically significant' : '; not statistically significant') + ')');
          if (t !== null) nt.title = 't = ' + t.toFixed(2) + ' (the trend is called significant when t is 2 or more, or -2 or less)';
          out.push(nt);
        }
        if (ok && summer && !same && !r.failed && !r.missing) out.push(el('div', 'pv-warn', sl === null ? 'The map shows no growth rate for this pool: the Landsat record has changed since the growth rates were computed.' : 'This trend differs from the growth rate above: the Landsat record has changed since the growth rates were computed.'));
        out.push(el('div', 'pv-small', pts.length + ' scene' + (pts.length === 1 ? '' : 's') + ' | ' + r.pixels + ' Landsat pixel' + (r.pixels === 1 ? '' : 's') + ' (30 m)'));
      }
      if (st.note) out.push(el('div', 'pv-warn', st.note));
      if (p.a < PIXEL_M2) out.push(el('div', 'pv-small', 'This pool is smaller than one 30 m Landsat pixel: its series is that of the nearest Landsat pixel(s), so nearby small pools can share it.'));
      if (r && r.failed && pts) out.push(el('div', 'pv-warn', 'Part of the Landsat record could not be loaded: the series may be incomplete.'));   // nothing loaded: the error below says so
      else if (r && r.missing && !r.failed) out.push(el('div', 'pv-warn', 'Part of this pool\'s Landsat record is missing on the server, so the series may differ from the growth rate above.'));   // (pixels of blocks that failed to load also count as missing)
      return out;
    }
    function render() {
      var all = st.res.pts;
      if (!all.length) { st.panel.showError(info(null), st.res.failed ? 'The Landsat record could not be loaded from the server. Please try again later.' : 'No clear Landsat scenes for this pool.'); return; }
      var pts = MM.seasonFilterKey(all, st.season);
      if (!pts.length) { st.season = 'all'; pts = all; st.note = 'No June to August scenes for this pool: all scenes are shown.'; }
      st.panel.setSeries(pts, info(pts), st.res.images ? st.res.images[st.season] : st.res.nImages, { season: st.season, onSeason: function (k) { st.season = k; st.note = null; render(); } });   // no lat: no tide subset
    }
    st.panel.setLoading('Loading the pool time series...');
    var px = p.px;
    if (px === null || px === undefined) { st.panel.showError(info(null), 'The time series of this pool is not available yet.'); return; }
    if (!px.length) { st.panel.showError(info(null), 'No Landsat pixels were found for this pool.'); return; }
    MM.withTimeout(MM.cubeReady().then(function () {
      if (!MM.cubeAvailable('Landsat')) return null;
      return MM.pixelListSeries(px, { fromDay: POOL_FIRST_DAY }).then(function (res) { return seasonImages(px).then(function (im) { res.images = im; return res; }); });
    }), 60000).then(function (res) {
      if (!st.alive) return;
      if (!res) { st.panel.showError(info(null), 'The Landsat time series will appear here once it is published on the MarshViewer server.'); return; }
      st.res = res; render();
    }).catch(function (e) { if (st.alive) st.panel.showError(info(null), 'Could not load the time series: ' + (e && e.message || e)); });
  }

  // ---------- marsh units of the selection with their hydrology statistics ----------
  function fmtBig(a) { return a >= 1e4 ? (a / 1e4).toLocaleString('en-US', { maximumFractionDigits: 2 }) + ' ha (' + Math.round(a).toLocaleString('en-US') + ' m²)' : Math.round(a).toLocaleString('en-US') + ' m²'; }
  function fmtShort(a) { return a >= 1e4 ? (a / 1e4).toLocaleString('en-US', { maximumFractionDigits: 2 }) + ' ha' : Math.round(a).toLocaleString('en-US') + ' m²'; }
  function fmtLen(m) { return m >= 1000 ? (m / 1000).toLocaleString('en-US', { maximumFractionDigits: 2 }) + ' km' : Math.round(m).toLocaleString('en-US') + ' m'; }
  function fmtPct(x) { if (!isFinite(x)) return 'n/a'; var p = x * 100; return (p > 0 && p < 0.01 ? '< 0.01' : p.toFixed(p < 10 ? 2 : 1)) + ' %'; }
  function share(part, whole) { return whole > 0 ? part / whole : NaN; }
  function loadStats() { if (!STATS) STATS = MM.getJSON(MM.DATA.base + 'hydro/unit_stats.json').catch(function (e) { STATS = null; throw e; }); return STATS; }
  function decodeChunk(d) {                                   // compact chunk file to GeoJSON features (scripts/build_hydrology_features.py describes the form)
    return d.f.map(function (r) {
      var polys = r[4].map(function (rings) { return rings.map(function (flat) {
        var x = d.o[0], y = d.o[1], out = []; for (var i = 0; i < flat.length; i += 2) { x += flat[i]; y += flat[i + 1]; out.push([x / 1e6, y / 1e6]); }
        out.push(out[0]); return out; }); });
      return { type: 'Feature', properties: { k: r[0], u: r[1], a: r[2], l: r[3] }, geometry: { type: 'MultiPolygon', coordinates: polys } };
    });
  }
  function loadChunk(id) { if (!CHUNKS[id]) CHUNKS[id] = MM.getJSON(MM.DATA.base + 'hydro/chunks/' + id + '.json').then(decodeChunk).catch(function (e) { delete CHUNKS[id]; throw e; }); return CHUNKS[id]; }
  function ensureUnits() {                                    // H.units: one row per selected marsh unit
    if (H.unitsLoading) return H.unitsLoading;
    var req = REQ;
    H.unitsLoading = Promise.all([MM.load('units'), loadStats()]).then(function (r) {
      if (req !== REQ) return false;
      var ids = (S.selection && S.selection.unitIds) || [], st = r[1].units, total = 0;
      H.units = ids.map(function (id) {
        var f = r[0].byId[id]; if (!f) return null; var s = st[id] || [0, 0, 0, 0, 0, null], p = f.properties; total += p.a || 0;
        return { uid: id, name: p.st + ' ' + p.fid, area: p.a || 0, pool: s[0], cpool: s[1], ch: s[2], di: s[3], dl: s[4], chunk: s[5], f: f };
      }).filter(Boolean);
      H.unitArea = total; return true;
    });
    H.unitsLoading.catch(function () { if (req === REQ) H.unitsLoading = null; });
    return H.unitsLoading;
  }
  function ensureShapes() {                                   // H.shapes: the channel and ditch shapes of the selected units
    if (H.shapesLoading) return H.shapesLoading;
    var req = REQ;
    H.shapesLoading = ensureUnits().then(function (ok) {
      if (!ok) return false;
      var want = {}, ids = {}; H.units.forEach(function (u) { ids[u.uid] = true; if (u.chunk) want[u.chunk] = true; });
      return Promise.all(Object.keys(want).map(loadChunk)).then(function (lists) {
        if (req !== REQ) return false;
        var sh = { c: [], d: [] }; lists.forEach(function (fs) { fs.forEach(function (f) { if (ids[f.properties.u]) sh[f.properties.k].push(f); }); });
        H.shapes = sh; return true;
      });
    });
    H.shapesLoading.catch(function () { if (req === REQ) H.shapesLoading = null; });
    return H.shapesLoading;
  }
  function unitRow(uid) { if (!H.units) return null; for (var i = 0; i < H.units.length; i++) if (H.units[i].uid === uid) return H.units[i]; return null; }
  function sumOf(key) { var t = 0; (H.units || []).forEach(function (u) { t += u[key]; }); return t; }
  // Pool areas per marsh unit follow the pool version: v2 = the pool columns of unit_stats.json (u.pool, u.cpool), v4 = unit_stats_v4.json
  // (u.pool4, u.cpool4: v4 pool area inside the unit less its overlap with the published channels and ditches, so Selected Hydrology
  // Features does not count that area twice). A unit without a v4 row has no v4 pool; a unit without a unit_stats.json row has no
  // channel or ditch (its row defaults to zeros).
  function loadStats4() { if (!STATS4) STATS4 = MM.getJSON(MM.DATA.base + VERSIONS.v4.stats).catch(function (e) { STATS4 = null; throw e; }); return STATS4; }
  function unitPoolsReady() { return POOL_V !== 'v4' || H.units4; }
  function ensureUnitPools() {                                // H.units with the pool areas of the current version
    return ensureUnits().then(function (ok) {
      if (!ok || unitPoolsReady()) return ok;
      var req = REQ;
      return loadStats4().then(function (d) {
        if (req !== REQ) return false;
        H.units.forEach(function (u) { var s = d.units[u.uid] || [0, 0]; u.pool4 = s[0]; u.cpool4 = s[1]; }); H.units4 = true; return true;
      });
    });
  }
  function uPool(u) { return POOL_V === 'v4' ? (u.pool4 || 0) : u.pool; }       // pools not connected to the tidal network (c = 0)
  function uCpool(u) { return POOL_V === 'v4' ? (u.cpool4 || 0) : u.cpool; }    // connected pools (c = 1)
  function poolSum() { var t = 0; (H.units || []).forEach(function (u) { t += uPool(u) + (H.connOn ? uCpool(u) : 0); }); return t; }
  function hydroArea(u) {                                     // the ticked layers' features inside the unit
    return (H.layerOn ? uPool(u) + (H.connOn ? uCpool(u) : 0) : 0) + (H.feat.c.on ? u.ch : 0) + (H.feat.d.on ? u.di : 0);
  }

  // ---------- channel and ditch layers on the map ----------
  function featInfo(k, text) { var d = H.ui.disc && H.ui.disc[k]; if (d && d.info) d.info.textContent = text || ''; }
  function setFeat(k, on) {                                   // the Channels / Ditches check box
    var st = H.feat[k]; st.on = on; syncCombined();
    if (!on) { MM.removeToolLayer(FEAT[k].layer); mapChrome(); map.closePopup(); return; }
    var req = REQ; featInfo(k, 'loading...');
    ensureShapes().then(function (ok) {
      if (!ok || req !== REQ) return;
      featInfo(k, !H.units.length ? 'no marsh units in this area' : H.shapes[k].length ? '' : 'no ' + FEAT[k].name + ' in this area');
      if (H.feat[k].on) drawFeat(k);
    }).catch(function () { if (req === REQ) featInfo(k, 'could not load ' + FEAT[k].name); });
  }
  function featStyle(k) { var o = H.feat[k].opacity; return { color: FEAT[k].color, weight: 1, opacity: o, fillColor: FEAT[k].color, fillOpacity: o }; }
  function setFeatOpacity(k, v) { H.feat[k].opacity = v; var l = MM.layers.tool[FEAT[k].layer]; if (l) l.setStyle(featStyle(k)); }
  function drawFeat(k) {
    MM.removeToolLayer(FEAT[k].layer);
    if (H.shapes[k].length) {
      var lyr = L.geoJSON({ type: 'FeatureCollection', features: H.shapes[k] }, { renderer: MM.canvas, style: featStyle(k),
        onEachFeature: function (f, l) { l.on('click', function (e) { L.DomEvent.stop(e); featClicked(k, f, e.latlng); }); } });
      MM.addToolLayer(FEAT[k].layer, lyr);
      if (lyr.bringToBack) lyr.bringToBack();                 // pools stay on top of the channels and ditches
      if (k === 'd' && MM.layers.tool.hvfc && MM.layers.tool.hvfc.bringToBack) MM.layers.tool.hvfc.bringToBack();   // ditches above channels
    }
    mapChrome();
  }
  function featClicked(k, f, latlng) {                        // the unit's figures, then the time series of the clicked place (featSeriesPopup)
    var u = unitRow(f.properties.u), d = el('div', 'hv-pop'); if (!u) return;
    d.appendChild(el('div', 'hv-pop-h', FEAT[k].Name + ' in marsh unit ' + u.name));
    if (k === 'd') d.appendChild(el('div', '', 'Length: ' + fmtLen(u.dl)));
    var a = k === 'c' ? u.ch : u.di;
    d.appendChild(el('div', '', 'In this unit: ' + fmtBig(a) + ', ' + fmtPct(share(a, u.area)) + ' of the unit (' + fmtPct(share(a, H.unitArea)) + ' of the selected region)'));
    selectUnit(u, false);
    featSeriesPopup(k, f, u, latlng, d);
  }

  // ---------- channel and ditch time series in the pop-up (William, 2026-12-17; channels and ditches only, not pools) ----------
  // A port of the massmarshviewer.com Channel Viewer click (MassMarsh-Portal-Test massmarsh/tool-channel.js: hitTest, channelPixels,
  // aroundClick, channelSeries, monoClick) to this tool's unit-cut shapes (one MultiPolygon per marsh unit and type).
  //  - The place: the connected piece of the clicked unit shape that contains the click (the smallest when several do), else the
  //    piece whose outline is nearest on screen (Leaflet already found the shape within its click tolerance).
  //  - Its pixels: the 30 m cube cells whose centre the piece covers (core gridMask) plus the cells its outline passes through
  //    (sampled every TS_STEP_M), kept when they lie inside the piece's marsh unit (the unit's own 30 m grid mask: the counterpart of
  //    the Channel Viewer's selection mask for shapes already cut to one unit; a drawn area does not cut them further) and are stored
  //    in the cube. A piece that would need more than TS_MAX_BLOCKS cube blocks of TS_BLOCK_M is averaged over its cells within
  //    TS_CLICK_RADIUS_M of the click (no piece of the 2026-12-15 layer is that large: the largest channel piece spans 2.2 km).
  //    Every UTM zone whose cube tiles cover the piece adds its cells and scenes (Connecticut: zones 18 and 19; eastern Maine: 19, 20).
  //  - The series: the mean of those pixels per scene date (core meanSeries), scenes from 1985 on (TS_FIRST_DAY) as the pool growth
  //    rates and the chart captions; the trend is the least-squares line of the plotted points (core fitSeries, at least 10 scenes).
  //  - Shown with the core's seriesPanel (season, date-range trends, change point, y axis, zoom, expand, CSV and PNG) without the tide
  //    subset (no lat passed); the season starts on the whole year, as the Channel Viewer. The pop-up follows the panel's height
  //    (ResizeObserver -> popup.update) and the chart is destroyed when the pop-up closes. Not ported: the imagery swipe and the
  //    multi-analysis comparison (MassMarsh imagery catalogue, Massachusetts only).
  var TS_STEP_M = 10, TS_MAX_BLOCKS = 300, TS_CLICK_RADIUS_M = 250, TS_BLOCK_M = 240, TS_FIRST_DAY = 366, TS_POP_W = 440;
  var unitMasks = {}, unitMaskN = 0;                          // 30 m grid masks of marsh units per zone ('uid:zone'); the units do not change in a session
  function unitMask(u, z) {
    var key = u.uid + ':' + z;
    if (!(key in unitMasks)) {
      if (unitMaskN >= 400) { unitMasks = {}; unitMaskN = 0; }
      try { unitMasks[key] = MM.gridMask(MM.ringsOf(u.f.geometry), null, 30, z); } catch (e) { unitMasks[key] = null; }   // too large to rasterise: every cell counts
      unitMaskN++;
    }
    return unitMasks[key];
  }
  function utmRingArea(ring, z) { var w = ring.map(function (c) { return MM.toUtm(c[0], c[1], z); }), a = 0; for (var i = 0, j = w.length - 1; i < w.length; j = i++) a += w[j][0] * w[i][1] - w[i][0] * w[j][1]; return Math.abs(a) / 2; }
  function pieceArea(poly) { var z = MM.utmZoneOf(poly[0][0][0]), a = utmRingArea(poly[0], z); for (var h = 1; h < poly.length; h++) a -= utmRingArea(poly[h], z); return Math.max(0, a); }
  function pieceExtentM(poly) { var b = MM.bboxOf([poly]), z = MM.utmZoneOf((b[0] + b[2]) / 2), p = MM.toUtm(b[0], b[1], z), q = MM.toUtm(b[2], b[3], z); return [Math.abs(q[0] - p[0]), Math.abs(q[1] - p[1])]; }
  function tooBig(poly) { var e = pieceExtentM(poly); return (Math.ceil(e[0] / TS_BLOCK_M) + 1) * (Math.ceil(e[1] / TS_BLOCK_M) + 1) > TS_MAX_BLOCKS; }
  function segDist2(px, py, ax, ay, bx, by) { var dx = bx - ax, dy = by - ay, L2 = dx * dx + dy * dy, t = L2 ? Math.max(0, Math.min(1, ((px - ax) * dx + (py - ay) * dy) / L2)) : 0, ex = ax + t * dx - px, ey = ay + t * dy - py; return ex * ex + ey * ey; }
  function pickPiece(f, latlng) {                             // index of the clicked piece in f.geometry.coordinates (-1: none)
    var polys = f.geometry.coordinates, best = -1, bestA = Infinity;
    polys.forEach(function (poly, i) { if (MM.pointInPolys(latlng.lng, latlng.lat, [poly])) { var a = pieceArea(poly); if (a < bestA) { bestA = a; best = i; } } });
    if (best >= 0) return best;
    var z = map.getZoom(), p = map.project(latlng, z), bestD = Infinity;
    polys.forEach(function (poly, i) { poly.forEach(function (ring) { var prev = null; ring.forEach(function (c) { var q = map.project(L.latLng(c[1], c[0]), z); if (prev) { var d = segDist2(p.x, p.y, prev.x, prev.y, q.x, q.y); if (d < bestD) { bestD = d; best = i; } } prev = q; }); }); });
    return best;
  }
  function nearBox(c, r) { var dLat = r / 111320, dLon = dLat / Math.cos(c.lat * Math.PI / 180); return [c.lng - dLon, c.lat - dLat, c.lng + dLon, c.lat + dLat]; }
  function piecePixels(poly, u, latlng) {                     // {byBlock, around}: the Channel Viewer's cells of the piece in every zone of the cube, inside the marsh unit
    var around = tooBig(poly) ? latlng : null, nb = around ? nearBox(around, TS_CLICK_RADIUS_M + 60) : null, byBlock = {}, seen = {};
    MM.zonesFor(MM.bboxOf([poly]), 'Landsat').forEach(function (z) {
      var gm = unitMask(u, z), c0 = around ? MM.toUtm(around.lng, around.lat, z) : null;
      function addUtm(E, N) {
        if (c0 && Math.hypot(E - c0[0], N - c0[1]) > TS_CLICK_RADIUS_M) return;
        var loc = MM.cubeLocateUtm(E, N, 'Landsat', z), key = loc.tile + ':' + loc.row + ':' + loc.col; if (seen[key]) return; seen[key] = 1;
        if (gm && !gm.inside(E, N)) return;
        if (!MM.blockListed(loc, 'Landsat')) return;
        (byBlock[loc.block] = byBlock[loc.block] || []).push({ row: loc.row, col: loc.col });
      }
      try { var bb = MM.cubePixelsInMask(MM.gridMask([poly], null, 30, z), 'Landsat').byBlock; Object.keys(bb).forEach(function (k) { bb[k].forEach(function (q) { addUtm(q.E, q.N); }); }); } catch (e) {}
      poly.forEach(function (ring) {                          // far vertices of a huge piece are not even projected (as the Channel Viewer)
        var w = ring.map(function (c) { return nb && (c[0] < nb[0] || c[0] > nb[2] || c[1] < nb[1] || c[1] > nb[3]) ? null : MM.toUtm(c[0], c[1], z); });
        for (var i = 0; i < w.length - 1; i++) { if (!w[i] || !w[i + 1]) continue; var dx = w[i + 1][0] - w[i][0], dy = w[i + 1][1] - w[i][1], n = Math.max(1, Math.ceil(Math.hypot(dx, dy) / TS_STEP_M)); for (var j = 0; j <= n; j++) addUtm(w[i][0] + dx * j / n, w[i][1] + dy * j / n); }
      });
    });
    return { byBlock: byBlock, around: around };
  }
  function pieceSeries(px, one) {                             // {pts, nImages, pixels, failed, blocks} of the piece's cells (meanSeries, from TS_FIRST_DAY)
    var keys = Object.keys(px.byBlock);
    if (!keys.length) return Promise.resolve({ pts: [], nImages: 0, pixels: 0, failed: 0, blocks: 0 });
    if (keys.length > TS_MAX_BLOCKS) return Promise.reject(new Error('this ' + one + ' is too large to average here'));
    return MM.meanSeries(px.byBlock, 'MNDWI', null, 'Landsat', { fromDay: TS_FIRST_DAY });
  }
  function fmtTrend(v) { return (v >= 0 ? '+' : '−') + Math.abs(v).toFixed(6); }
  // pop-up width (the series panel was laid out for the 420 px side panel) and height limit: the map less the auto-pan margins, the
  // pop-up's tip and frame. The margins keep it clear of the corner buttons (56 px; 46 px on a phone-sized map, just wider than the
  // buttons, so a 240 px pop-up still fits between them) and of the legend and transparency boxes at the bottom (76 px).
  var TS_PAD_TOP = 16, TS_PAD_BOTTOM = 76;
  function popupSize() { var s = map.getSize(), padX = s.x >= 470 ? 56 : 46; return { w: Math.max(240, Math.min(TS_POP_W, s.x - 2 * padX - 30)), h: Math.max(180, s.y - TS_PAD_TOP - TS_PAD_BOTTOM - 60), padX: padX }; }
  function featSeriesPopup(k, f, u, latlng, head) {
    var one = FEAT[k].one, Word = one.charAt(0).toUpperCase() + one.slice(1);
    var i = pickPiece(f, latlng), poly = i >= 0 ? f.geometry.coordinates[i] : null;
    var st = { alive: true, season: 'all', res: null, around: null, area: poly ? pieceArea(poly) : null, panel: null };
    var sz = popupSize(), root = el('div', 'hv-pop hv-ts'); root.appendChild(head);
    var holder = el('div', 'hv-ts-body'); root.appendChild(holder);
    var pop = L.popup({ className: 'pv-site-popup hv-ts-popup', minWidth: sz.w, maxWidth: sz.w, maxHeight: sz.h, autoPanPaddingTopLeft: L.point(sz.padX, TS_PAD_TOP), autoPanPaddingBottomRight: L.point(sz.padX, TS_PAD_BOTTOM) }).setLatLng(latlng).setContent(root).openOn(map);
    var glow = poly ? MM.addToolLayer('hvpiece', MM.glowLayer({ type: 'Polygon', coordinates: poly })) : null;   // the clicked piece, as the Channel Viewer's pick
    // the panel grows and shrinks (loading, trends, change point): re-fit the pop-up (height limit, scrolling, panning) one frame later,
    // never inside the observer's callback (a layout change there is reported as a "ResizeObserver loop" error)
    var lastH = -1, raf = 0, ro = typeof ResizeObserver === 'function' ? new ResizeObserver(function () {
      if (raf) return; raf = requestAnimationFrame(function () {
        raf = 0; var h = root.offsetHeight; if (!st.alive || Math.abs(h - lastH) < 2 || !pop.isOpen()) return; lastH = h;
        var cn = root.parentNode, top = cn ? cn.scrollTop : 0; pop.update(); if (cn) cn.scrollTop = top;   // update() re-inserts the content: keep the reader's scroll position
      });
    }) : null;
    if (ro) ro.observe(root);
    pop.on('remove', function () {
      st.alive = false; if (ro) ro.disconnect(); if (raf) cancelAnimationFrame(raf);
      var c = st.panel && st.panel.chart; if (c && c._chart) { c._chart.destroy(); c._chart = null; }
      if (glow && MM.layers.tool.hvpiece === glow) MM.removeToolLayer('hvpiece');
    });
    st.panel = MM.seriesPanel(holder, { pointColor: '#2196F3', seriesLabel: Word + ' mean', clickWord: 'a channel or ditch', chartOpt: { index: 'MNDWI' },
      titleFn: function (kind) { var sw = st.season === 'summer' ? ', summer' : ''; return kind === 'main' ? Word + ' Mean MNDWI, unit ' + u.name + ' (Landsat 5-9' + sw + ')' : kind === 'bp' ? 'MNDWI with Custom Breakpoints (Landsat 5-9' + sw + ')' : 'MNDWI with Change Point (Landsat 5-9' + sw + ')'; },
      captionFn: function (P) { return 'Landsat 5-9 (1985-present' + (st.season === 'summer' ? ', Jun-Aug' : '') + ') | ' + (P && P.nImages ? P.nImages : '?') + ' images'; } });
    st.panel.setLoading('Loading the ' + one + ' time series...');
    function info(pts) {                                      // the lines above the chart
      var out = [el('div', 'pv-h', 'Time series of the ' + one + ' you clicked')];
      out.push(el('div', 'pv-small', 'Location: ' + latlng.lat.toFixed(5) + ', ' + latlng.lng.toFixed(5) + (st.area !== null ? ' | area of this ' + one + ': ' + fmtBig(st.area) : '')));
      if (!pts) return out;
      var fit = MM.fitSeries(pts);
      out.push(el('div', 'hv-ts-trend', 'Mean MNDWI trend: ' + (fit.slope !== null && fit.slope !== undefined ? fmtTrend(fit.slope) + ' per year' : 'n/a (fewer than ' + MM.MIN_FIT_OBS + ' scenes)')));
      out.push(el('div', 'pv-note', '(straight-line trend of the points in the chart' + (st.season === 'summer' ? ', June to August scenes' : ', all scenes') + ')'));
      var r = st.res; out.push(el('div', 'pv-small', pts.length + ' scene' + (pts.length === 1 ? '' : 's') + ' | ' + r.pixels + ' Landsat pixel' + (r.pixels === 1 ? '' : 's') + ' (30 m) under this ' + one + (st.around ? ' within ' + TS_CLICK_RADIUS_M + ' m of the click' : '') + ', inside its marsh unit'));
      if (st.around) { var ex = pieceExtentM(poly); out.push(el('div', 'pv-note', '(This ' + one + ' spans ' + (Math.max(ex[0], ex[1]) / 1000).toFixed(1) + ' km, too much to average whole: the series and trend are of its Landsat pixels within ' + TS_CLICK_RADIUS_M + ' m of the click. Click elsewhere on it for another stretch.)')); }
      if (r.failed) out.push(el('div', 'pv-warn', r.failed + ' of ' + r.blocks + ' parts of the Landsat record could not be loaded: the series may be incomplete.'));
      return out;
    }
    function render() {
      var pts = MM.seasonFilterKey(st.res.pts, st.season);
      if (!st.res.pts.length) { st.panel.showError(info(null), !MM.cubeAvailable('Landsat') ? 'The Landsat time series will appear here once it is published on the MarshViewer server.' : st.res.failed ? 'The Landsat record could not be loaded from the server. Please try again later.' : st.res.pixels ? 'No clear Landsat scenes for this ' + one + '.' : 'No Landsat pixels under this ' + one + ' inside its marsh unit.'); return; }
      st.panel.setSeries(pts, info(pts), st.res.nImages, { season: st.season, onSeason: function (key) { st.season = key; render(); } });   // no lat: no tide subset
    }
    MM.withTimeout(MM.cubeReady().then(function () {
      if (!poly) throw new Error('the clicked ' + one + ' was not found');
      if (!MM.cubeAvailable('Landsat')) return { pts: [], nImages: 0, pixels: 0, failed: 0, blocks: 0 };
      var px = piecePixels(poly, u, latlng); st.around = px.around; return pieceSeries(px, one);
    }), 60000).then(function (res) { if (!st.alive) return; st.res = res; render(); })
      .catch(function (e) { if (st.alive) st.panel.showError(info(null), 'Could not load the time series: ' + (e && e.message || e)); });
  }

  // ---------- selected marsh unit and the labels of the ranked units ----------
  function selectUnit(u, centre) {
    H.unitSel = u.uid; MM.removeToolLayer('hvunit');
    MM.addToolLayer('hvunit', L.geoJSON(u.f, { renderer: MM.canvas, interactive: false, style: { color: CYAN, weight: 3, opacity: 1, fill: false, lineJoin: 'round' } }));
    markUnitRows();
    if (centre) { var b = MM.featureBbox(u.f); map.fitBounds([[b[1], b[0]], [b[3], b[2]]], { maxZoom: 17, padding: [40, 40], animate: true }); }
  }
  function openRanks() {                                      // the ranking lists whose labels belong on the map now
    var out = [];
    ['c', 'd'].forEach(function (k) { var st = H.feat[k]; if (st.open && st.rank.open) out.push(st.rank); });
    if (H.comb.open && H.comb.rank.open && combinedShown()) out.push(H.comb.rank);
    return out;
  }
  function drawUnitLabels() {
    MM.removeToolLayer('hvulabels'); var seen = {}, g = L.layerGroup(), n = 0;
    openRanks().forEach(function (rk) { rk.listed.forEach(function (u) {
      if (seen[u.uid]) return; seen[u.uid] = true; n++;
      var b = MM.featureBbox(u.f); var m = L.marker([b[3], (b[0] + b[2]) / 2], { icon: L.divIcon({ className: 'hv-pool-label', html: '<span>' + u.name + '</span>', iconSize: [0, 0] }), keyboard: false, title: 'Marsh unit ' + u.name });
      m.on('click', function () { selectUnit(u, false); }); g.addLayer(m);
    }); });
    if (n) MM.addToolLayer('hvulabels', g);
    if (H.unitSel !== null && !n && !map._popup) { MM.removeToolLayer('hvunit'); H.unitSel = null; }   // nothing listed and no pop-up: the outline goes too
  }
  function markUnitRows() { var rows = document.querySelectorAll('.hv-item[data-uid]'); for (var i = 0; i < rows.length; i++) rows[i].classList.toggle('selected', H.unitSel !== null && rows[i].getAttribute('data-uid') === String(H.unitSel)); }

  // ---------- Ranking List of marsh units (channels, ditches, all features) ----------
  // cfg: { rank (state), modes [[label, key]], metric(u, mode), eligible(u, mode), heads [2 column titles], cells(u) -> [2 texts], what(mode) (words after "The n marsh units with ") }
  function rankingSection(parent, cfg) {
    var rk = cfg.rank, ui = rk.ui = {};
    disclosure(parent, 'Ranking List', { build: build, open: function () { rk.open = true; refresh(); }, close: function () { rk.open = false; drawUnitLabels(); } });
    function build(body) {
      var row = el('div', 'hv-row');
      if (cfg.modes.length > 1) { ui.mode = MM.select(cfg.modes, rk.mode, '150px'); ui.mode.setAttribute('aria-label', 'Ranking order'); row.appendChild(ui.mode); ui.mode.addEventListener('change', function () { rk.mode = ui.mode.value; rk.nUser = false; refresh(); }); }
      ui.n = el('input', 'hv-num'); ui.n.type = 'number'; ui.n.min = 1; ui.n.step = 1; ui.n.setAttribute('aria-label', 'Number of marsh units listed'); ui.n.title = 'Number of marsh units listed'; row.appendChild(ui.n);
      row.appendChild(el('span', 'hv-lab', 'marsh units')); body.appendChild(row);
      ui.note = el('div', 'pv-note'); body.appendChild(ui.note);
      ui.list = el('div', 'hv-list'); body.appendChild(ui.list);
      ui.restore = button('Restore removed units', function () { rk.removed = {}; refresh(); }, 'small'); ui.restore.style.display = 'none'; body.appendChild(ui.restore);
      function readN() { var v = parseInt(ui.n.value, 10); if (!isFinite(v) || v < 1) v = 1; rk.n = v; rk.nUser = true; refresh(); }
      ui.n.addEventListener('change', readN); ui.n.addEventListener('keydown', function (e) { if (e.key === 'Enter') readN(); });
    }
    function refresh() {
      if (!ui.list) return;
      var elig = (H.units || []).filter(function (u) { return !rk.removed[u.uid] && cfg.metric(u, rk.mode) > 0 && cfg.eligible(u, rk.mode); });
      elig.sort(function (a, b) { return cfg.metric(b, rk.mode) - cfg.metric(a, rk.mode) || b.area - a.area; });
      var avail = elig.length, n = rk.nUser ? rk.n : (avail >= DEFAULT_N ? DEFAULT_N : Math.floor(avail / 2));
      if (avail >= 1 && n < 1) n = 1; if (n > avail) n = avail;
      rk.n = n; ui.n.value = avail ? n : ''; ui.n.max = Math.max(1, avail); ui.n.disabled = !avail; rk.listed = elig.slice(0, n);
      var removed = Object.keys(rk.removed).length; ui.restore.style.display = removed ? '' : 'none'; ui.restore.textContent = 'Restore removed units (' + removed + ')';
      ui.note.style.color = '#666';
      ui.note.textContent = !avail ? 'No marsh units to rank.' : 'The ' + n + ' marsh unit' + (n === 1 ? '' : 's') + ' with ' + cfg.what(rk.mode) + ', of ' + avail.toLocaleString('en-US') + '. Click a unit to centre the map on it; × removes it and brings in the next one.';
      ui.list.innerHTML = '';
      if (rk.listed.length) { var hd = el('div', 'hv-item hv-item-head'); ['', 'Marsh unit', cfg.heads[0], cfg.heads[1], ''].forEach(function (t) { hd.appendChild(el('span', '', t)); }); ui.list.appendChild(hd); }
      rk.listed.forEach(function (u, i) {
        var r = el('div', 'hv-item'); r.tabIndex = 0; r.setAttribute('role', 'button'); r.setAttribute('data-uid', String(u.uid)); var c = cfg.cells(u);
        r.appendChild(el('span', 'hv-rank', (i + 1) + '.')); r.appendChild(el('span', 'hv-id', u.name)); r.appendChild(el('span', 'hv-gr', c[0])); r.appendChild(el('span', 'hv-size', c[1]));
        var x = el('button', 'x', '×'); x.type = 'button'; x.title = 'Remove marsh unit ' + u.name + ' from the list'; x.setAttribute('aria-label', x.title);
        x.addEventListener('click', function (e) { e.stopPropagation(); rk.removed[u.uid] = true; if (H.unitSel === u.uid) { H.unitSel = null; MM.removeToolLayer('hvunit'); map.closePopup(); } refresh(); });
        r.appendChild(x);
        function pick() { map.closePopup(); selectUnit(u, true); }
        r.addEventListener('click', pick); r.addEventListener('keydown', function (e) { if (e.key === 'Enter') pick(); });
        ui.list.appendChild(r);
      });
      markUnitRows(); drawUnitLabels();
    }
    rk.refresh = refresh;
  }
  function bigEnough(u, mode) { return mode !== 'pct' || u.area >= PCT_MIN_UNIT_M2; }
  function pctWords() { return ' (units larger than ' + (PCT_MIN_UNIT_M2 / 1e4) + ' ha)'; }
  function statLine(parent, label, value) { var d = el('div', 'hv-stat'); d.appendChild(el('span', 'hv-stat-l', label + ': ')); d.appendChild(el('b', '', value)); parent.appendChild(d); return d; }
  function areaNote(parent) {
    var n = H.units.length, s = S.selection;
    parent.appendChild(el('div', 'pv-note', 'Selected region: ' + n.toLocaleString('en-US') + ' marsh unit' + (n === 1 ? '' : 's') + ', ' + fmtShort(H.unitArea) + '. Only features inside marsh units are counted.' +
      (s && s.clip ? ' A drawn area uses the whole marsh units it touches.' : '')));
  }

  // ---------- Channels and Ditches sections ----------
  function buildFeat(k, body) {
    var status = el('div'); body.appendChild(status); setStatus(status, 'Loading ' + FEAT[k].name + '...', '#888', true);
    var req = REQ;
    ensureUnits().then(function (ok) {
      if (!ok || req !== REQ) return;
      if (!H.units.length) { setStatus(status, 'No marsh units in this area: ' + FEAT[k].name + ' are mapped inside marsh units only.', '#c00'); return; }
      var area = sumOf(k === 'c' ? 'ch' : 'di');
      if (!(area > 0)) { setStatus(status, 'No ' + FEAT[k].name + ' mapped in this area.', '#c00'); return; }
      status.style.display = 'none';
      if (k === 'd') statLine(body, 'Total ditch length', fmtLen(sumOf('dl')));
      statLine(body, 'Total ' + FEAT[k].one + ' area', fmtBig(area));
      statLine(body, 'Area covered by ' + FEAT[k].name, fmtPct(share(area, H.unitArea)) + ' of the selected region');
      areaNote(body);
      if (k === 'c') rankingSection(body, { rank: H.feat.c.rank, modes: [['By Channel Area', 'area']], metric: function (u) { return u.ch; }, eligible: function () { return true; },
        heads: ['Channel area', '% of unit'], cells: function (u) { return [fmtShort(u.ch), fmtPct(share(u.ch, u.area))]; }, what: function () { return 'the most channel area'; } });
      else rankingSection(body, { rank: H.feat.d.rank, modes: [['By Total Length', 'len'], ['By Percent Area', 'pct']], metric: function (u, m) { return m === 'pct' ? share(u.di, u.area) : u.dl; }, eligible: bigEnough,
        heads: ['Ditch length', '% of unit'], cells: function (u) { return [fmtLen(u.dl), fmtPct(share(u.di, u.area))]; },
        what: function (m) { return m === 'pct' ? 'the largest share of their area occupied by ditches' + pctWords() : 'the greatest total ditch length'; } });
    }).catch(function (e) { if (req === REQ) setStatus(status, 'Error loading ' + FEAT[k].name + ': ' + (e && e.message || e), '#c00'); });
  }

  // ---------- Selected Hydrology Features: shown while two or more layer boxes are ticked, sums those layers ----------
  function combinedShown() { return (H.layerOn ? 1 : 0) + (H.feat.c.on ? 1 : 0) + (H.feat.d.on ? 1 : 0) >= 2; }
  function syncCombined() { var d = H.ui.combDisc; if (!d) return; d.wrap.style.display = combinedShown() ? '' : 'none'; refreshCombined(); drawUnitLabels(); }
  function buildCombined(body) {
    var ui = H.ui; ui.combStatus = el('div'); body.appendChild(ui.combStatus); setStatus(ui.combStatus, 'Loading...', '#888', true);
    ui.combStats = el('div'); body.appendChild(ui.combStats);
    var req = REQ;
    ensureUnitPools().then(function (ok) {
      if (!ok || req !== REQ) return;
      if (!H.units.length) { setStatus(ui.combStatus, 'No marsh units in this area.', '#c00'); return; }
      ui.combStatus.style.display = 'none'; ui.combReady = true; refreshCombined();
      rankingSection(body, { rank: H.comb.rank, modes: [['By Total Area', 'area'], ['By Percent Area', 'pct']], metric: function (u, m) { return m === 'pct' ? share(hydroArea(u), u.area) : hydroArea(u); }, eligible: bigEnough,
        heads: ['Feature area', '% of unit'], cells: function (u) { return [fmtShort(hydroArea(u)), fmtPct(share(hydroArea(u), u.area))]; },
        what: function (m) { return m === 'pct' ? 'the largest share of their area covered by the selected features' + pctWords() : 'the most area of the selected features'; } });
    }).catch(function (e) { if (req === REQ) setStatus(ui.combStatus, 'Error loading the statistics: ' + (e && e.message || e), '#c00'); });
  }
  function refreshCombined() {                               // the totals follow the layer boxes, the Connected pools box and the pool version
    var ui = H.ui; if (!ui.combReady || !H.units || !combinedShown()) return;
    var c = ui.combStats; c.innerHTML = '';
    if (H.layerOn && !unitPoolsReady()) {                     // the v4 pool areas per unit are not loaded yet: load them, then show the totals
      var w = el('div'); c.appendChild(w); setStatus(w, 'Loading the ' + POOL_V + ' pool areas...', '#888', true);
      var rk = H.comb.rank; if (rk.ui && rk.ui.list) { rk.ui.list.innerHTML = ''; rk.ui.note.textContent = ''; rk.listed = []; drawUnitLabels(); }
      var req = REQ, ver = POOL_V;
      ensureUnitPools().then(function (ok) { if (ok && req === REQ && ver === POOL_V) refreshCombined(); })
        .catch(function (e) { if (req === REQ && ver === POOL_V) setStatus(w, 'Error loading the ' + ver + ' pool areas: ' + (e && e.message || e), '#c00'); });
      return;
    }
    var total = 0; H.units.forEach(function (u) { total += hydroArea(u); });
    statLine(c, 'Total area of selected features', fmtBig(total));
    statLine(c, 'Area covered by selected features', fmtPct(share(total, H.unitArea)) + ' of the selected region');
    var parts = [];
    if (H.layerOn) parts.push('pools (' + POOL_V + (H.connOn ? '' : ', connected pools left out') + ') ' + fmtShort(poolSum()));
    if (H.feat.c.on) parts.push('channels ' + fmtShort(sumOf('ch')));
    if (H.feat.d.on) parts.push('ditches ' + fmtShort(sumOf('di')));
    var txt = parts.join(', '); c.appendChild(el('div', 'pv-note', txt.charAt(0).toUpperCase() + txt.slice(1) + ', each counted inside the marsh units.'));
    areaNote(c);
    if (H.comb.rank.refresh) H.comb.rank.refresh();
  }

  // ---------- charts: drawn small in the panel, re-drawn near full-window size by the expand button (as the MassMarsh time series) ----------
  function chartBlock(container, title, makeConfig, csvRows) {   // title: one string or an array of lines
    if (container._chart) { container._chart.destroy(); container._chart = null; } container.innerHTML = '';
    var wrap = el('div', 'pv-chart-wrap'); wrap.style.height = '200px'; var cv = el('canvas'); wrap.appendChild(cv); container.appendChild(wrap);
    var ex = el('button', 'pv-chart-expand'); ex.type = 'button'; ex.title = 'Expand chart'; ex.innerHTML = MM.ICONS.expand; ex.addEventListener('click', expand); wrap.appendChild(ex);
    container._chart = new Chart(cv, makeConfig(1));
    var name = [].concat(title).join(' ');
    function csv() { MM.downloadText(MM.safeName(name, '.csv'), MM.csvText(csvRows())); }
    var links = el('div', 'pv-chart-links'); links.appendChild(button('Download CSV', csv, 'small')); links.appendChild(button('Download PNG', function () { MM.downloadChartPNG(wrap, null, name); }, 'small')); container.appendChild(links);
    function expand() {
      var ov = el('div', 'pv-chart-modal'), box = el('div', 'pv-chart-modal-box'); ov.appendChild(box);
      var x = el('button', 'pv-chart-modal-x'); x.type = 'button'; x.title = 'Close'; x.innerHTML = MM.ICONS.x; box.appendChild(x);
      var holder = el('div', 'pv-chart-modal-chart'); box.appendChild(holder);
      var foot = el('div', 'pv-chart-modal-foot'); foot.appendChild(button('Download PNG', function () { MM.downloadChartPNG(holder, null, name); })); foot.appendChild(button('Download CSV', csv)); box.appendChild(foot);
      document.body.appendChild(ov);
      var w2 = el('div', 'pv-chart-wrap'); w2.style.height = Math.max(160, box.clientHeight - foot.offsetHeight - 56) + 'px'; var cv2 = el('canvas'); w2.appendChild(cv2); holder.appendChild(w2);
      var big = new Chart(cv2, makeConfig(1.5));
      function onKey(e) { if (e.key === 'Escape') close(); }
      function close() { big.destroy(); if (ov.parentNode) ov.parentNode.removeChild(ov); document.removeEventListener('keydown', onKey); }
      x.addEventListener('click', close); ov.addEventListener('click', function (e) { if (e.target === ov) close(); }); document.addEventListener('keydown', onKey);
    }
  }
  function titled(head, n) { var c = n.toLocaleString('en-US') + ' ' + POOL_V + ' pool' + (n === 1 ? '' : 's'); return rangeWords() ? [head, c + ', ' + rangeWords()] : head + ' (' + c + ')'; }
  function drawCharts() {
    var ui = H.ui, pools = H.subset.slice().sort(function (a, b) { return a.properties.a - b.properties.a; }), n = pools.length;
    if (!n) {
      [ui.cdf, ui.hist].forEach(function (c) { if (c._chart) { c._chart.destroy(); c._chart = null; } c.innerHTML = ''; });
      ui.cdf.appendChild(el('div', 'pv-note', 'No pools in this size range.')); return;
    }
    // cumulative distribution of pool sizes: the fraction of pools at or below each area, log area axis
    var pts = pools.map(function (f, i) { return { x: f.properties.a, y: (i + 1) / n }; }); var blue = themeBlue();
    var cdfTitle = titled('Pool size cumulative distribution', n);
    chartBlock(ui.cdf, cdfTitle, function (fs) {
      return { type: 'line', data: { datasets: [{ label: 'Pools', data: pts, borderColor: blue, backgroundColor: blue, borderWidth: 1.5 * fs, pointRadius: 0, pointHitRadius: 6, stepped: 'before', fill: false }] },
        options: { responsive: true, maintainAspectRatio: false, animation: false, parsing: false, normalized: true,
          interaction: { mode: 'nearest', axis: 'x', intersect: false },
          plugins: { legend: { display: false }, title: { display: true, text: cdfTitle, font: { size: 11 * fs } },
            tooltip: { callbacks: { title: function () { return ''; }, label: function (c) { return (c.parsed.y * 100).toFixed(1) + '% of pools are ' + fmtArea(c.parsed.x) + ' or smaller'; } } } },
          scales: { x: { type: 'logarithmic', title: { display: true, text: 'Pool area (m², log scale)', font: { size: 11 * fs } }, grid: { color: '#eee' }, ticks: { font: { size: 10 * fs }, callback: function (v) { var l = Math.log10(v); return Math.abs(l - Math.round(l)) < 1e-9 ? Number(v).toLocaleString('en-US') : ''; } } },
            y: { min: 0, max: 1, title: { display: true, text: 'Cumulative fraction of pools', font: { size: 11 * fs } }, grid: { color: '#eee' }, ticks: { font: { size: 10 * fs } } } } } };
    }, function () {
      var rows = [['pool_id', 'version', 'state', 'area_m2', 'cumulative_fraction', 'landsat_mndwi_slope_per_year', 'connected_to_tidal_network']];
      pools.forEach(function (f, i) { var p = f.properties; rows.push([p.pid, POOL_V, p.st, p.a, +((i + 1) / n).toFixed(6), slopeOf(f) === null ? '' : p.sl, isConnected(f) ? 1 : 0]); }); return rows;
    });
    // histogram of growth rates (stored Landsat MNDWI slope), binned as the MassMarsh histograms: zero is a bin edge
    var slopes = pools.map(slopeOf).filter(function (v) { return v !== null; }); var b = MM.histBins(slopes);
    if (!b) { if (ui.hist._chart) { ui.hist._chart.destroy(); ui.hist._chart = null; } ui.hist.innerHTML = ''; ui.hist.appendChild(el('div', 'pv-note', 'No pool in this size range has a Landsat growth rate.')); return; }
    var missing = n - slopes.length;
    var histTitle = titled('Pool growth rates', slopes.length);
    var note = MM.histNote(b) + (missing ? ' ' + missing + ' pool' + (missing === 1 ? ' has' : 's have') + ' no growth rate.' : '');
    chartBlock(ui.hist, histTitle, function (fs) {
      var ds = [{ label: 'Shrinking', data: b.centres.map(function (c, i) { return { x: c, y: b.neg[i] }; }), backgroundColor: PAL[0] }, { label: 'Growing', data: b.centres.map(function (c, i) { return { x: c, y: b.pos[i] }; }), backgroundColor: PAL[2] }];
      return { type: 'bar', data: { datasets: ds }, options: { responsive: true, maintainAspectRatio: false, animation: false,
        plugins: { legend: { display: true, position: 'top', align: 'end', labels: { boxWidth: 10 * fs, font: { size: 10 * fs } } }, title: { display: true, text: histTitle, font: { size: 11 * fs } }, subtitle: { display: true, text: note, font: { size: 9 * fs, style: 'italic' }, color: '#666', position: 'bottom' },
          tooltip: { callbacks: { title: function (items) { var i = items[0].dataIndex; return MM.fmtTick(b.lo + i * b.width) + ' to ' + MM.fmtTick(b.lo + (i + 1) * b.width) + ' MNDWI/yr'; } } } },
        scales: { x: { type: 'linear', min: b.lo, max: b.hi, stacked: true, offset: false, title: { display: true, text: 'Growth rate (Landsat MNDWI slope per year)', font: { size: 11 * fs } }, ticks: { font: { size: 9 * fs }, callback: function (v) { return MM.fmtTick(v); } }, afterBuildTicks: function (axis) { axis.ticks = b.ticks.map(function (t) { return { value: t }; }); } },
          y: { stacked: true, beginAtZero: true, title: { display: true, text: 'Pools', font: { size: 11 * fs } }, ticks: { font: { size: 10 * fs }, precision: 0 } } },
        datasets: { bar: { barPercentage: 0.9, categoryPercentage: 1 } } } };
    }, function () {
      var rows = [['bin_low', 'bin_high', 'bin_centre', 'count_shrinking', 'count_growing', 'total_count']];
      b.centres.forEach(function (cc, i) { rows.push([+(b.lo + i * b.width).toFixed(6), +(b.lo + (i + 1) * b.width).toFixed(6), +cc.toFixed(6), b.neg[i], b.pos[i], b.neg[i] + b.pos[i]]); }); return rows;
    });
  }

  // ---------- downloads: the pool polygons of the plotted size range (every pool when no range is typed) ----------
  function exportPools(kind) {
    var ui = H.ui, n = H.subset.length; if (!n) { ui.dlNote.textContent = 'No pools to download.'; ui.dlNote.style.color = '#c00'; return; }
    var base = 'MarshViewer_pools_' + POOL_V + '_' + n + (H.min !== null ? '_min' + H.min : '') + (H.max !== null ? '_max' + H.max : '');
    var fields = ['pool_id', 'version', 'state', 'area_m2', 'slope_yr', 't_stat', 'signif', 'n_scenes', 'connected'];   // 10 characters at most: shapefile field names; pool_id is numbered per version
    var fc = { type: 'FeatureCollection', features: H.subset.map(function (f) { var p = f.properties; return { type: 'Feature', properties: { pool_id: p.pid, version: POOL_V, state: p.st, area_m2: p.a, slope_yr: slopeOf(f), t_stat: p.t === undefined ? null : p.t, signif: p.sig === undefined ? null : p.sig, n_scenes: p.n === undefined ? null : p.n, connected: isConnected(f) ? 1 : 0 }, geometry: f.geometry }; }) };
    try {
      if (kind === 'geojson') MM.downloadText(base + '.geojson', JSON.stringify(fc), 'application/geo+json');
      else if (kind === 'kml') MM.downloadText(base + '.kml', MM.toKML(fc.features, { name: 'MarshViewer pools (' + POOL_V + ')', nameOf: function (f) { return 'Pool ' + f.properties.pool_id + ' (' + POOL_V + ')'; },
        descOf: function (f) { var p = f.properties; return 'Size: ' + p.area_m2 + ' m2<br>MNDWI growth rate: ' + (p.slope_yr === null ? 'not available' : p.slope_yr + ' per year'); },
        colorOf: function (f, i) { return poolColor(H.subset[i]); } }), 'application/vnd.google-earth.kml+xml');
      else { var z = MM.shapefileZip(fc, base, fields); var a = document.createElement('a'); a.href = URL.createObjectURL(z.blob); a.download = base + '_shapefile.zip'; a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000); }
      ui.dlNote.style.color = '#555'; ui.dlNote.textContent = n.toLocaleString('en-US') + ' pool polygon' + (n === 1 ? '' : 's') + ' written (' + POOL_V + ' pools, ' + (kind === 'shp' ? 'zipped shapefile' : kind === 'kml' ? 'KML' : 'GeoJSON') + '). slope_yr is the Landsat MNDWI slope per year; connected = 1 for a pool within 1 m of a mapped channel or ditch.';
    } catch (e) { ui.dlNote.style.color = '#c00'; ui.dlNote.textContent = 'Download failed: ' + (e && e.message || e); }
  }

  // ---------- Priority List ----------
  function eligible() {                                       // pools that can be listed, best first
    var out = H.all.filter(function (f) { return !H.removed[f.properties.pid]; });   // every pool of the area: the size range of the plots does not apply
    if (H.mode === 'growth') { out = out.filter(function (f) { return slopeOf(f) !== null && f.properties.a > GROWTH_MIN_AREA; }); out.sort(function (a, b) { return slopeOf(b) - slopeOf(a) || b.properties.a - a.properties.a; }); }
    else out.sort(function (a, b) { return b.properties.a - a.properties.a; });
    return out;
  }
  function buildPriority(body) {
    var ui = H.ui; var row = el('div', 'hv-row');
    ui.mode = MM.select([['By Size', 'size'], ['By Growth Rate', 'growth']], H.mode, '150px'); ui.mode.setAttribute('aria-label', 'Priority order'); row.appendChild(ui.mode);
    ui.n = el('input', 'hv-num'); ui.n.type = 'number'; ui.n.min = 1; ui.n.step = 1; ui.n.setAttribute('aria-label', 'Number of pools listed'); ui.n.title = 'Number of pools listed'; row.appendChild(ui.n);
    row.appendChild(el('span', 'hv-lab', 'pools')); body.appendChild(row);
    ui.prioNote = el('div', 'pv-note'); body.appendChild(ui.prioNote);
    ui.list = el('div', 'hv-list'); body.appendChild(ui.list);
    ui.restore = button('Restore removed pools', function () { H.removed = {}; refreshPriority(); }, 'small'); ui.restore.style.display = 'none'; body.appendChild(ui.restore);
    ui.mode.addEventListener('change', function () { H.mode = ui.mode.value; H.nUser = false; refreshPriority(); });
    function readN() { var v = parseInt(ui.n.value, 10); if (!isFinite(v) || v < 1) v = 1; H.n = v; H.nUser = true; refreshPriority(); }
    ui.n.addEventListener('change', readN); ui.n.addEventListener('keydown', function (e) { if (e.key === 'Enter') readN(); });
  }
  function refreshPriority() {
    var ui = H.ui; if (!ui.list) return;
    var elig = eligible(), avail = elig.length;
    var n = H.nUser ? H.n : (avail >= DEFAULT_N ? DEFAULT_N : Math.floor(avail / 2));   // default 10; fewer than 10 pools: half of them, rounded down
    if (avail >= 1 && n < 1) n = 1; if (n > avail) n = avail;                         // never more than the pools available
    H.n = n; ui.n.value = avail ? n : ''; ui.n.max = Math.max(1, avail); ui.n.disabled = !avail;
    H.listed = elig.slice(0, n);
    var removed = Object.keys(H.removed).length; ui.restore.style.display = removed ? '' : 'none'; ui.restore.textContent = 'Restore removed pools (' + removed + ')';
    var what = H.mode === 'growth' ? 'pools larger than ' + GROWTH_MIN_AREA + ' m\u00b2 with a growth rate' : 'pools', where = '';
    ui.prioNote.style.color = '#666';
    ui.prioNote.textContent = !avail ? 'No ' + what + where + '.' : (H.mode === 'growth' ? 'The ' + n + ' fastest-growing of ' : 'The ' + n + ' largest of ') + avail.toLocaleString('en-US') + ' ' + what + where + '. Click a pool to centre the map on it; \u00d7 removes it and brings in the next one.';
    ui.list.innerHTML = '';
    if (H.listed.length) { var hd = el('div', 'hv-item hv-item-head'); ['', 'Pool ID', 'Growth (MNDWI/yr)', 'Size', ''].forEach(function (t) { hd.appendChild(el('span', '', t)); }); ui.list.appendChild(hd); }
    H.listed.forEach(function (f, i) {
      var p = f.properties, r = el('div', 'hv-item'); r.tabIndex = 0; r.setAttribute('role', 'button'); r._pid = p.pid;
      r.appendChild(el('span', 'hv-rank', (i + 1) + '.')); r.appendChild(el('span', 'hv-id', String(p.pid)));
      var g = el('span', 'hv-gr', fmtSlope(slopeOf(f))); var sl = slopeOf(f); if (sl !== null) g.style.color = sl >= 0 ? '#0000c8' : '#c05a00'; r.appendChild(g);
      r.appendChild(el('span', 'hv-size', fmtArea(p.a)));
      var x = el('button', 'x', '×'); x.type = 'button'; x.title = 'Remove pool ' + p.pid + ' from the list'; x.setAttribute('aria-label', x.title);
      x.addEventListener('click', function (e) { e.stopPropagation(); H.removed[p.pid] = true; if (H.selected === p.pid) { H.selected = null; drawSelected(); map.closePopup(); } refreshPriority(); });
      r.appendChild(x);
      function pick() { map.closePopup(); selectPool(f, true); markRow(); }
      r.addEventListener('click', pick); r.addEventListener('keydown', function (e) { if (e.key === 'Enter') pick(); });
      ui.list.appendChild(r);
    });
    markRow(); drawLabels();
  }
  function markRow() { var ui = H.ui; if (!ui.list) return; var rows = ui.list.querySelectorAll('.hv-item'); for (var i = 0; i < rows.length; i++) rows[i].classList.toggle('selected', rows[i]._pid === H.selected && H.selected !== null); }

  MM.registerTool({ id: 'hydrology_viewer', label: 'Hydrology Viewer', group: 'analysis', selection: { methods: ['Marsh Units', 'Draw'], defaultMethod: 'Marsh Units' }, start: showMain, clear: clearTool });
})(window.MM);
