/* Hydrology Viewer (MarshViewer): baseline statistics on the mapped marsh hydrology features of a selected assessment area.
 *
 * Step 1 is the shared assessment-area selection of the core (marsh units of the New England states, or a drawn shape).
 * Step 2 lists the feature types as drop-downs: Pools (built), Channels and Ditches (not built yet). Each has a check box
 * beside its name that puts the layer on the map or takes it off, independently of the drop-down: the triangle only opens
 * the statistics. Opening the statistics for the first time also turns the layer on, unless the reader already set the box.
 *
 * Pools: every pool of the flagship inventory (data/pools/<ST>.geojson, scripts/build_hydrology_data.py) that intersects a
 * selected marsh unit (property u of a pool = the unit ids it touches), drawn and coloured by its stored Landsat MNDWI slope as
 * in the MassMarsh Pool Viewer (summer scenes 1985-2026, MNDWI per year; "growth rate" in this tool). The section shows the
 * cumulative distribution of pool sizes and a histogram of growth rates. Min Pool / Max Pool limit those two plots (and the
 * polygon download) to a size range; the map and the Priority List always show every pool of the area (William, 2026-12-08).
 * The Priority List is the n largest or the n fastest-growing pools over 900 m2, labelled on the map, removable one by one.
 */
(function (MM) {
  'use strict';
  var el = MM.el, add = MM.add, button = MM.button, setStatus = MM.setStatus, S = MM.S, map = MM.map;
  var PAL = MM.PALETTES.MNDWI, DEFAULT_RANGE = 0.03;
  var GROWTH_MIN_AREA = 900;                 // By Growth Rate lists pools larger than this (m2): one Landsat pixel is 900 m2
  var DEFAULT_N = 10;                        // pools in the Priority List; half the pools available (rounded down) when fewer than 10
  var CYAN = '#00e5ff';
  var REQ = 0;                               // bumped whenever the tool is cleared: a pool load that answers later is dropped
  var H = fresh();
  function fresh() { return { all: null, subset: [], min: null, max: null, colorMin: -DEFAULT_RANGE, colorMax: DEFAULT_RANGE, layerOn: false, layerTouched: false, opacity: 1, loading: null, statsOpen: false, prioOpen: false, mode: 'size', n: null, nUser: false, removed: {}, listed: [], selected: null, ui: {} }; }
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
    REQ++; map.closePopup(); MM.clearToolLayers(); MM.mapLegend(null); MM.mapOpacity(null);
    ['cdf', 'hist'].forEach(function (k) { var c = H.ui[k]; if (c && c._chart) { c._chart.destroy(); c._chart = null; } });
    H = fresh();
  }
  function showMain() {
    clearTool(); MM.clearSide(); MM.titlePanel('Hydrology Viewer'); S.activeTool = 'hydrology_viewer'; S.step = 2;
    add(el('div', 'pv-step', 'Step 2: Explore Hydrology Features'));
    add(el('div', 'pv-small', 'Assessment area: ' + (S.selection ? S.selection.label : '')));
    add(el('div', 'pv-h', 'Hydrology layers'));
    add(el('div', 'pv-small', 'Tick the box beside a layer to show it on the map. Click the triangle to open its statistics.')).style.marginBottom = '8px';
    H.ui.poolsDisc = disclosure(MM.side, 'Pools', { build: buildPools,
      check: { label: 'Show pools on the map', onChange: function (on) { H.layerTouched = true; setLayer(on); } },
      open: function () { H.statsOpen = true; if (!H.layerTouched && !H.layerOn) { H.ui.poolsDisc.box.checked = true; setLayer(true); } else drawLabels(); },   // first look at the statistics: the layer comes on with them
      close: function () { H.statsOpen = false; drawLabels(); } });                                 // the Priority List labels go with the list
    disclosure(MM.side, 'Channels', { check: { label: 'Show channels on the map', disabled: true, title: 'Channels are not available yet' }, build: function (b) { b.appendChild(el('div', 'pv-tool-pending', 'Under construction: channels are not available yet.')); } });
    disclosure(MM.side, 'Ditches', { check: { label: 'Show ditches on the map', disabled: true, title: 'Ditches are not available yet' }, build: function (b) { b.appendChild(el('div', 'pv-tool-pending', 'Under construction: ditches are not available yet.')); } });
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
  function ensurePools() {                                    // the pools of the selection, loaded once for the map layer and the statistics
    if (H.loading) return H.loading;
    var req = REQ; headInfo('loading...');
    H.loading = MM.load('pools').then(function (pools) {
      if (req !== REQ) return false;
      H.all = selectionPools(pools); H.subset = H.all.slice();
      var slopes = H.all.map(slopeOf).filter(function (v) { return v !== null; });   // colour range: every pool of the selection
      var m = Math.max(Math.abs(MM.percentile(slopes, 0.02)), Math.abs(MM.percentile(slopes, 0.98))); if (!isFinite(m) || m === 0) m = DEFAULT_RANGE; H.colorMin = -m; H.colorMax = m;
      headInfo(H.all.length ? '' : 'no pools in this area'); return true;
    });
    H.loading.catch(function () { if (req === REQ) { headInfo('could not load pools'); H.loading = null; } });
    return H.loading;
  }
  function setLayer(on) {                                     // the Pools check box: the layer on the map, with or without the statistics open
    H.layerOn = on; if (!on) { hidePools(); return; }
    ensurePools().then(function (ok) { if (ok && H.layerOn) drawPools(); }).catch(function () {});
  }
  function buildPools(body) {
    var ui = H.ui; ui.status = el('div'); body.appendChild(ui.status); setStatus(ui.status, 'Loading pools...', '#888', true);
    ui.content = el('div'); ui.content.style.display = 'none'; body.appendChild(ui.content);
    var req = REQ;
    ensurePools().then(function (ok) {
      if (!ok || req !== REQ) return;
      if (!H.all.length) { setStatus(ui.status, 'No pools found in this area.', '#c00'); return; }
      buildPoolsContent(); applySubset();
    }).catch(function (e) { if (req === REQ) setStatus(ui.status, 'Error loading pools: ' + (e && e.message || e), '#c00'); });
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
    setStatus(ui.status, N.toLocaleString('en-US') + ' pool' + (N === 1 ? '' : 's') + ' in the assessment area' + (rangeWords() ? ', ' + n.toLocaleString('en-US') + ' in the plotted size range' : ''), 'green');
    subsetNote(); ui.dlNote.textContent = '';
    drawCharts();                                             // only the plots follow the size range
  }

  // ---------- map ----------
  function hidePools() { ['hvgrey', 'hvcol', 'hvsel', 'hvlabels'].forEach(MM.removeToolLayer); MM.mapLegend(null); MM.mapOpacity(null); map.closePopup(); }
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
    if (col.length) MM.legendBlock(null, PAL, H.colorMin, H.colorMax, ['Shrinking', 'Growing'], 'Pool growth rate (Landsat MNDWI slope/year)'); else MM.mapLegend(null);
    if (H.all.length) MM.mapOpacity([{ value: H.opacity, onInput: setOpacity }], 'Layer Transparency'); else MM.mapOpacity(null);
    drawSelected(); drawLabels();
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
    var p = f.properties, d = el('div', 'hv-pop'); d.appendChild(el('div', 'hv-pop-h', 'Pool ' + p.pid + ' (' + p.st + ')'));
    var sl = slopeOf(f);
    d.appendChild(el('div', '', 'MNDWI growth rate: ' + (sl === null ? 'not available (fewer than 14 summer Landsat scenes)' : fmtSlope(sl) + ' per year')));
    d.appendChild(el('div', '', 'Size: ' + fmtArea(p.a)));
    return d;
  }
  function poolClicked(f, latlng) { selectPool(f, false); markRow(); L.popup({ className: 'pv-site-popup', maxWidth: 280 }).setLatLng(latlng).setContent(popupNode(f)).openOn(map); }
  function selectPool(f, centre) {
    H.selected = f.properties.pid; drawSelected();
    if (!centre) return;
    // keep the reader's zoom; one level closer only while the pool is still small on screen (and never past zoom 17)
    var b = MM.featureBbox(f), z = map.getZoom(); var px = map.project([b[3], b[2]], z).distanceTo(map.project([b[1], b[0]], z));
    if (px < 40 && z < 17) z += 1;
    map.setView([(b[1] + b[3]) / 2, (b[0] + b[2]) / 2], z, { animate: true });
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
  function titled(head, n) { var c = n.toLocaleString('en-US') + ' pool' + (n === 1 ? '' : 's'); return rangeWords() ? [head, c + ', ' + rangeWords()] : head + ' (' + c + ')'; }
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
      var rows = [['pool_id', 'state', 'area_m2', 'cumulative_fraction', 'landsat_mndwi_slope_per_year']];
      pools.forEach(function (f, i) { var p = f.properties; rows.push([p.pid, p.st, p.a, +((i + 1) / n).toFixed(6), slopeOf(f) === null ? '' : p.sl]); }); return rows;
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
    var base = 'MarshViewer_pools_' + n + (H.min !== null ? '_min' + H.min : '') + (H.max !== null ? '_max' + H.max : '');
    var fields = ['pool_id', 'state', 'area_m2', 'slope_yr', 't_stat', 'signif', 'n_scenes'];   // 10 characters at most: shapefile field names
    var fc = { type: 'FeatureCollection', features: H.subset.map(function (f) { var p = f.properties; return { type: 'Feature', properties: { pool_id: p.pid, state: p.st, area_m2: p.a, slope_yr: slopeOf(f), t_stat: p.t === undefined ? null : p.t, signif: p.sig === undefined ? null : p.sig, n_scenes: p.n === undefined ? null : p.n }, geometry: f.geometry }; }) };
    try {
      if (kind === 'geojson') MM.downloadText(base + '.geojson', JSON.stringify(fc), 'application/geo+json');
      else if (kind === 'kml') MM.downloadText(base + '.kml', MM.toKML(fc.features, { name: 'MarshViewer pools', nameOf: function (f) { return 'Pool ' + f.properties.pool_id; },
        descOf: function (f) { var p = f.properties; return 'Size: ' + p.area_m2 + ' m2<br>MNDWI growth rate: ' + (p.slope_yr === null ? 'not available' : p.slope_yr + ' per year'); },
        colorOf: function (f, i) { return poolColor(H.subset[i]); } }), 'application/vnd.google-earth.kml+xml');
      else { var z = MM.shapefileZip(fc, base, fields); var a = document.createElement('a'); a.href = URL.createObjectURL(z.blob); a.download = base + '_shapefile.zip'; a.click(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000); }
      ui.dlNote.style.color = '#555'; ui.dlNote.textContent = n.toLocaleString('en-US') + ' pool polygon' + (n === 1 ? '' : 's') + ' written (' + (kind === 'shp' ? 'zipped shapefile' : kind === 'kml' ? 'KML' : 'GeoJSON') + '). slope_yr is the Landsat MNDWI slope per year.';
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
