/* LiDAR Viewer (MarshViewer): bare-earth lidar elevation of the selected marsh, as elevation or Z*, with transect profiles and the
 * sources of every layer on the map. Ported on 2026-12-17 from massmarshviewer.com's LiDAR Viewer (MassMarsh-Portal-Test
 * massmarsh/tool-lidar.js, commit 4ed5f3c); the panels and labels follow that module, which follows modules/lidarViewer of the GEE app.
 *
 * What differs from the MassMarsh module:
 *  - selection: the marsh units of ME, NH, MA and CT or a drawn shape (the core's Marsh Units / Draw step, as the UVVR Viewer); no
 *    tool switcher; no Rhode Island (no units there).
 *  - layers: read from lidar/index.json instead of a hard-coded Massachusetts list. One layer per survey (survey key), each stored
 *    as one or more Cloud-Optimized GeoTIFFs (EPSG:3857, Float32 metres NAVD88, nodata -9999) cut exactly to the marsh units, at
 *    the survey's native resolution up to 0.5 m on the ground (0.675 m EPSG:3857 pixels; 1.35 m for the 1 m surveys). Only the
 *    surveys that cover the selection are listed: units/<ST>.json gives, per marsh unit (FID_CMU), the percent of the unit with
 *    data in each survey; a drawn area uses cov/<key>.json (the 0.01 degree cells holding data). The list is grouped "Most recent"
 *    and "Older", newest first (by the last flight date), each row with its flight dates and "covers N % of the selected marsh"
 *    (unit areas weighted). Most recent = for some selected unit, walking its surveys newest first, the survey was flown in the
 *    same year as the unit's newest survey, or adds RECENT_GAIN points or more to the best coverage of the newer ones (so the
 *    newest surveys of every unit, and an older one where those leave a fifth of the unit without data); a drawn area without
 *    units uses the roles of the index. Checking a survey opens only its files that touch the selection.
 *    A drawn area keeps only the parts of the units inside the shape (2026-12-18): its candidate surveys (from the whole units it
 *    touches, or from cov/ without units) are read inside the shape (the stretch read below) and only those with data there are
 *    listed; "covers N %" is then the share of the marsh inside the shape with data (cells of a grid of at most 400 px over the
 *    selection's box: the selection mask, and the valid samples of every file painted as their footprints) and "Most recent" is the
 *    same rule applied to the drawn area as one unit.
 *  - display: p10/p90 stretch per layer from the COG overview that keeps the selection window at or below 400 px, pooled over the
 *    layer's files; pixels are tested against the selection drawn on a canvas (as tool-uvvr.js), not with a point-in-polygon test
 *    per pixel. "Same colour stretch for all layers" pools the samples of every layer on. One legend bar per layer; one
 *    transparency slider per layer through MM.mapOpacity. The map layers leave out the pixels outside the selection while they
 *    draw (GeoRasterLayer customDrawFunction with a point test on a 2 km grid of the selected polygons), instead of
 *    GeoRasterLayer's mask option, which clipped every tile with the whole selection and left empty rows across the layers.
 *    Marsh units smaller than a pixel of that overview fall back to every pixel of the window; a drawn area never does (no sample
 *    inside the shape = "no pixels in the selected region"). A stretch read is bound to its selection (REQ): one that ends after a
 *    new selection is never kept; a layer ticked on, off and on shares one read and only the latest tick draws (Lz.tok).
 *  - Z* (William, 2026-12-18): z* = (E - MSL) / (MHW - MSL), 0 at mean sea level and 1 at mean high water, with the 1983-2001 tide
 *    levels of the marsh unit under each pixel (NOAA VDatum; Massachusetts with the USGS mean tidal range; the lidar readme gives
 *    the method). The values are precomputed per file (Int16 = z* x 1000, nodata -32768; files[].zstar in the
 *    index), so the page only displays them; massmarshviewer.com's 0-at-MLW frame with one tidal range per selection is not used.
 *    Fixed diverging ramp centred on 1 (ZSTOPS, -0.25 to 2.25, pale only within 0.1 of MHW, 0 = MSL marked); the legend gives
 *    the range of MSL and MHW over the selected units (tidal/<ST>.json) and the sources of those levels (the tables' header texts).
 *  - transects: one sample per pixel of the finest layer on (geodesic distance along the drawn polyline, at most 3,000 samples),
 *    read from the full-resolution blocks the line crosses in every file of every layer on (nearest pixel); elevation or Z* to
 *    match the switch; colour by layer, dash by transect; re-drawn when layers or Z* change; CSV with each sample's marsh unit
 *    (uid, state, FID_CMU), its MSL and MHW, and the value of every layer plotted (also the CSV of the expanded chart). The CSV is
 *    made from a snapshot of the chart on screen (its mode, samples and values), so a download while the profiles are re-read after
 *    a switch gives the chart shown, with its own column names. The unit columns come from the unit outlines drawn on the map
 *    (simplified to 5 m); each Z* value uses the unit under its own pixel centre in the full-resolution shapes (the CSV note says so).
 *    A transect drawing cancelled (Escape, a double-click without a line, another drawing) restores the panel.
 *  - Data sources (left bar, under the legend): for every layer on that draws data in the map view (2026-12-18: the samples it
 *    painted are recorded per map tile, Lz paint masks, and tested against the view; while a layer is still drawing, a coverage cell
 *    in the view and the selection's box stands in) or in the transect chart: its citation(s) word for word from citations.json
 *    (links clickable), record links, named credit, licence and processing / modified-copy note; credit lines shared by several
 *    surveys once each; the marsh unit citations of the selected states (citations.json unit_sources: the USGS release records word
 *    for word; units/index.json when missing); the tide-level sources while Z* is on (a citation already shown is not repeated).
 *    The page never composes a citation. Re-built on pan / zoom, when a layer has drawn, on layer and Z* changes and with every new
 *    selection.
 *
 * Files: the site data host (MM.DATA.base: marsh01 /web/massmarsh_rs/marshviewer/, marsh02's mirror as the failover) serves lidar/ =
 * U:\web\massmarsh_rs\marshviewer\lidar\: index.json, citations.json, units/, cov/, tidal/, readme.txt and one folder per survey key
 * with its COGs. Paths in the index are relative to lidar/; the Massachusetts surveys already served by massmarshviewer.com stay in
 * U:\web\massmarsh_rs\lidar\ and are listed as ../../lidar/<file>. COG URLs take the host that serves the site data at the time,
 * with ?v=<built>. ?local=1: the small files from data/lidar/ (repo), the COGs from data/server/lidar/ and the reused MassMarsh
 * files from data/server/massmarsh_lidar/ (git-ignored links to the build output and to the massmarsh_rs/lidar folder).
 */
(function (MM) {
  'use strict';
  var el = MM.el, add = MM.add, thin = MM.thin, button = MM.button, S = MM.S, map = MM.map;
  var LOCAL = /[?&]local=1/.test(location.search);
  // colour ramps of massmarshviewer.com's LiDAR Viewer (elevation; Z* diverging, white in the middle)
  var ELEV_PALETTE = ['#0D47A1', '#1976D2', '#42A5F5', '#81D4FA', '#B3E5FC', '#E1F5FE', '#F1F8E9', '#DCEDC8', '#AED581', '#8BC34A', '#689F38', '#33691E'];
  var ZSTAR_PALETTE = ['#0D47A1', '#1976D2', '#64B5F6', '#E3F2FD', '#FFFFFF', '#FFF3E0', '#FFCC80', '#FF9800', '#E65100'];
  // fixed Z* ramp, symmetric about 1 (MHW, white), 0 (MSL) at the second stop: the z* of each palette colour. The pale colours sit
  // within 0.1 of MHW, so a marsh platform a little above or below MHW is coloured rather than white
  var ZSTOPS = [-0.25, 0, 0.5, 0.9, 1, 1.1, 1.5, 2, 2.25];
  var ZMIN = ZSTOPS[0], ZMAX = ZSTOPS[ZSTOPS.length - 1];
  function zColor(z) {
    if (z <= ZMIN) return ZSTAR_PALETTE[0]; if (z >= ZMAX) return ZSTAR_PALETTE[ZSTAR_PALETTE.length - 1];
    var i = 0; while (i < ZSTOPS.length - 2 && z > ZSTOPS[i + 1]) i++;
    var u = (z - ZSTOPS[i]) / (ZSTOPS[i + 1] - ZSTOPS[i]), a = MM.hexToRgb(ZSTAR_PALETTE[i]), b = MM.hexToRgb(ZSTAR_PALETTE[i + 1]);
    return 'rgb(' + Math.round(a[0] + (b[0] - a[0]) * u) + ',' + Math.round(a[1] + (b[1] - a[1]) * u) + ',' + Math.round(a[2] + (b[2] - a[2]) * u) + ')';
  }
  function zFrac(z) { return (z - ZMIN) / (ZMAX - ZMIN); }
  var LAYER_COLORS = MM.MULTI_COLORS;              // one colour per layer on (legend swatch, transect lines, Data sources bar)
  var DASHES = [[], [8, 4], [2, 3], [12, 4, 2, 4], [4, 4], [16, 4, 4, 4]];   // one dash pattern per transect (chart and map)
  var STRETCH_PX = 400, MAX_SAMPLES = 3000, RECENT_GAIN = 20;
  var PAINT_CELL = 4;                              // map tile canvases: painted samples recorded on a grid of 4 px cells (Data sources in view)
  var TRANSECT_COLOR = '#DAA520';                  // armDraw's drawing colour: the transects on the map
  var D = { index: null, cites: null, units: {}, tidal: {}, cov: {}, rasters: {} };   // promises, kept for the session
  var Lz = fresh(), ui = {}, REQ = 0, moveTimer = null, loadTimer = null;
  // statsP: stretch reads in flight per survey (shared by quick on / off / on); tok: per survey, the latest tick that may draw;
  // chart: the snapshot of the transect chart on screen (the CSV is made from it)
  function fresh() { return { idx: null, citesData: null, unitIndex: null, feats: [], units: null, rows: [], pct: null, recent: {}, rank: {}, cov: {}, active: [], colors: {}, stats: {}, statsP: {}, tok: {}, pendingDraw: {}, opacity: {}, gen: {}, zstar: false, same: false, transects: [], tidal: null, chartKeys: [], chartSeries: [], chart: null, profToken: 0, drawWatch: null }; }
  function msg(e) { return e && e.message ? e.message : String(e); }

  // ---------- where the files are ----------
  function lidarBase() { return MM.DATA.base + 'lidar/'; }                 // index.json, citations.json, units/, cov/, tidal/
  function cogUrl(path, stamp) {                           // absolute (georaster reads the file in a web worker, where a relative URL is invalid)
    var u;
    if (LOCAL && /^(\.\.\/)+lidar\//.test(path)) u = MM.DATA.base + 'server/massmarsh_lidar/' + path.replace(/^(\.\.\/)+lidar\//, '');   // the reused MassMarsh files
    else u = new URL(path, new URL(LOCAL ? MM.DATA.base + 'server/lidar/' : lidarBase(), location.href)).href;
    u = new URL(u, location.href).href;
    return stamp ? u + (u.indexOf('?') >= 0 ? '&' : '?') + 'v=' + encodeURIComponent(stamp) : u;
  }
  function openRaster(path, stamp) {
    var u = cogUrl(path, stamp);
    if (!D.rasters[u]) D.rasters[u] = MM.openCog(u).catch(function (e) { delete D.rasters[u]; throw e; });
    return D.rasters[u];
  }
  function getLidarJSON(name, missingOk) {                 // a small lidar/ file; missingOk: a 404 gives null (a state or survey without that file)
    return MM.getJSON(lidarBase() + name).catch(function (e) { if (missingOk && /^404 /.test(msg(e))) return null; throw e; });
  }
  function loadIndex() { if (!D.index) D.index = getLidarJSON('index.json').then(normIndex).catch(function (e) { D.index = null; throw e; }); return D.index; }
  function loadCites() { if (!D.cites) D.cites = getLidarJSON('citations.json', true).then(function (c) { return c || {}; }).catch(function (e) { D.cites = null; throw e; }); return D.cites; }
  function loadUnitCov(st) {                               // {units: {fid: [[survey index, percent], ...]}, surveys: the keys the indexes refer to (when the file lists them)}
    if (!D.units[st]) D.units[st] = getLidarJSON('units/' + st + '.json', true).then(function (d) { return d && d.units ? { units: d.units, surveys: d.surveys || null } : { units: d || {}, surveys: null }; }).catch(function (e) { delete D.units[st]; throw e; });
    return D.units[st];
  }
  function loadTidal(st) { if (!D.tidal[st]) D.tidal[st] = getLidarJSON('tidal/' + st + '.json', true).then(normTidal).catch(function (e) { delete D.tidal[st]; throw e; }); return D.tidal[st]; }
  function loadCov(key) {                                  // {deg, cells: Int32Array [ix, iy, ...]} of the 0.01 degree cells with data, or null
    if (!D.cov[key]) D.cov[key] = getLidarJSON('cov/' + key + '.json', true).then(normCov).catch(function () { delete D.cov[key]; return null; });
    return D.cov[key];
  }

  // ---------- file formats (see the header and the lidar readme) ----------
  function dateList(v) { if (!v) return null; if (Array.isArray(v)) return v.length ? [String(v[0]), String(v[v.length - 1])] : null; var m = String(v).match(/\d{4}-\d{2}-\d{2}/g); return m ? [m[0], m[m.length - 1]] : null; }
  function normIndex(raw) {
    var zs = raw.zstar || {};
    var idx = { raw: raw, version: String(raw.version || raw.built || ''), nodata: raw.nodata !== undefined ? +raw.nodata : -9999, zscale: +(zs.scale || 1000), znodata: zs.nodata !== undefined ? +zs.nodata : -32768, surveys: [], byKey: {} };
    (raw.surveys || raw.layers || []).forEach(function (s, i) {
      var dates = dateList(s.collected || s.flown || s.dates); var cite = [].concat(s.cite || []);
      var files = (s.files || []).map(function (f) {
        var st = f.state || f.st; if (Array.isArray(st)) st = st[0]; var stamp = String(f.built || s.built || raw.version || '');
        return { path: f.path || f.f, st: st || null, bbox: f.data_bbox || f.bbox || f.b || null, px: +(f.px || s.px || 0) || null, stamp: stamp,
          cite: [].concat(f.cite || cite), zstar: f.zstar || f.zstar_path || null, zstamp: String(f.zstar_built || stamp) };
      }).filter(function (f) { return f.path && f.bbox; });
      var v = s.vertical || {};
      var sv = { i: i, key: String(s.key), label: s.label || s.name || s.key, short: s.short || s.label || s.name || s.key, dates: dates, end: dates ? dates[1] : String((String(s.label || '').match(/\d{4}/) || [''])[0]),
        datesText: s.dates_text || '',             // a survey whose dates are not flight days (Nantucket 2018: the record's time frame)
        res: s.native_res || (s.serve_res_m ? s.serve_res_m + ' m' : ''), geoid: typeof v === 'string' ? v : (v.geoid || ''), roles: s.roles || null, role: s.role || '', files: files };
      idx.surveys.push(sv); idx.byKey[sv.key] = sv;
    });
    return idx;
  }
  function normCov(d) {
    if (!d) return null; var list = [];
    function addCell(c) { if (Array.isArray(c)) list.push(+c[0], +c[1]); else if (typeof c === 'string') { var m = c.match(/^(-?\d+)[_,: ](-?\d+)$/); if (m) list.push(+m[1], +m[2]); } }
    if (Array.isArray(d)) d.forEach(addCell); else if (Array.isArray(d.cells)) d.cells.forEach(addCell);
    else if (d.files) Object.keys(d.files).forEach(function (k) { var v = d.files[k]; (Array.isArray(v) ? v : (v && v.cells) || []).forEach(addCell); });
    return { deg: +(d.cell_deg || d.deg || 0.01), cells: Int32Array.from(list) };
  }
  // tide levels per unit (FID_CMU). scripts/build_lidar_tidal.py writes {header: {epoch, mhw_sources, msl_sources, ...}, units: {fid:
  // [MSL cm NAVD88, MHW cm above local MSL, code = 10 x MHW source + MSL source]}}; other layouts name their columns in d.fields.
  // -> {units: {fid: {msl, mhw (m NAVD88), src: ['MHW 2', 'MSL 1']}}, sources: {'MHW 2': text, ...}, epoch}
  function normTidal(d) {
    if (!d) return null;
    var h = d.header;
    if (h && (h.mhw_sources || h.msl_sources)) {
      var srcs = {}; Object.keys(h.mhw_sources || {}).forEach(function (k) { srcs['MHW ' + k] = 'MHW: ' + h.mhw_sources[k]; }); Object.keys(h.msl_sources || {}).forEach(function (k) { srcs['MSL ' + k] = 'MSL: ' + h.msl_sources[k]; });
      var u2 = {};
      Object.keys(d.units || {}).forEach(function (fid) {
        var r = d.units[fid]; if (!r || r[0] === null || !isFinite(r[0])) return; var msl = r[0] / 100, c = +r[2];
        u2[fid] = { msl: msl, mhw: r[1] === null || !isFinite(r[1]) ? null : msl + r[1] / 100, src: isFinite(c) ? ['MHW ' + Math.floor(c / 10), 'MSL ' + (c % 10)] : [] };
      });
      return { units: u2, sources: srcs, epoch: h.epoch || '' };
    }
    var units = d.units || d.levels || {}; var fields = d.fields || ['msl_navd88_cm', 'mhw_navd88_cm', 'source'];
    function scaleOf(n) { return /mm/i.test(n) ? 0.001 : /cm/i.test(n) ? 0.01 : 1; }
    var iMsl = -1, iMhwN = -1, iMhwA = -1, iMn = -1, iSrc = [];
    fields.forEach(function (n, i) { n = String(n);
      if (/src|source/i.test(n)) iSrc.push(i);
      else if (/mhw/i.test(n)) { if (/navd/i.test(n)) iMhwN = i; else iMhwA = i; }
      else if (/msl/i.test(n)) iMsl = i;
      else if (/^mn|range/i.test(n)) iMn = i; });
    var out = {};
    Object.keys(units).forEach(function (fid) {
      var r = units[fid]; if (!r) return; var get = Array.isArray(r) ? function (i) { return r[i]; } : function (i) { return r[fields[i]]; };
      var msl = iMsl >= 0 ? get(iMsl) : null; if (msl === null || msl === undefined || !isFinite(msl)) return; msl = msl * scaleOf(fields[iMsl]);
      var mhw = null;
      if (iMhwN >= 0 && get(iMhwN) !== null && isFinite(get(iMhwN))) mhw = get(iMhwN) * scaleOf(fields[iMhwN]);
      else if (iMhwA >= 0 && get(iMhwA) !== null && isFinite(get(iMhwA))) mhw = msl + get(iMhwA) * scaleOf(fields[iMhwA]);
      else if (iMn >= 0 && get(iMn) !== null && isFinite(get(iMn))) mhw = msl + get(iMn) * scaleOf(fields[iMn]) / 2;
      out[fid] = { msl: msl, mhw: mhw, src: iSrc.map(function (i) { var x = get(i); return x === null || x === undefined ? '' : String(x); }).filter(Boolean) };
    });
    return { units: out, sources: d.sources || {}, epoch: d.epoch || '' };
  }

  // ---------- geometry ----------
  var R_M = 20037508.342789244;
  function merc(lon, lat) { return [lon * R_M / 180, Math.log(Math.tan((90 + lat) * Math.PI / 360)) / (Math.PI / 180) * R_M / 180]; }
  function bboxAnd(a, b) { var r = [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])]; return r[0] < r[2] && r[1] < r[3] ? r : null; }
  function viewBbox() { var b = map.getBounds(); return [b.getWest(), b.getSouth(), b.getEast(), b.getNorth()]; }
  // the selection's polygons with their lon/lat box and EPSG:3857 rings (canvas masks of the stretch samples, per-file map masks);
  // sel: a selection captured by an asynchronous caller (default: the current one)
  function selPolys(sel) {
    var s = sel || S.selection; if (!s) return [];
    if (!s._lzPolys) s._lzPolys = s.polys.map(function (rings) { var m = rings.map(function (ring) { return ring.map(function (p) { return merc(p[0], p[1]); }); }); var bb = MM.bboxOf([rings]); var mb = merc(bb[0], bb[1]), mt = merc(bb[2], bb[3]); return { ll: rings, bb: bb, m: m, mbb: [mb[0], mb[1], mt[0], mt[1]] }; });
    return s._lzPolys;
  }
  function selClip(sel) { var s = sel || S.selection; if (!s || !s.clip) return null; if (!s._lzClip) s._lzClip = s.clip.map(function (rings) { return rings.map(function (ring) { return ring.map(function (p) { return merc(p[0], p[1]); }); }); }); return s._lzClip; }
  // which cells of a w x h grid (top-left x0, y0 in EPSG:3857, cells dx x dy) lie in the selection: polygons filled on a canvas, the drawn shape intersected
  function maskGrid(w, h, x0, y0, dx, dy, sel) {
    function draw(list) {
      var cv = document.createElement('canvas'); cv.width = w; cv.height = h; var c = cv.getContext('2d', { willReadFrequently: true }); c.fillStyle = '#000';
      list.forEach(function (rings) { c.beginPath(); rings.forEach(function (ring) { ring.forEach(function (p, i) { var x = (p[0] - x0) / dx, y = (y0 - p[1]) / dy; if (i) c.lineTo(x, y); else c.moveTo(x, y); }); c.closePath(); }); c.fill('evenodd'); });
      var d = c.getImageData(0, 0, w, h).data, m = new Uint8Array(w * h); for (var i = 0; i < w * h; i++) m[i] = d[i * 4 + 3] >= 128 ? 1 : 0; return m;
    }
    var x1 = x0 + w * dx, y1 = y0 - h * dy;
    var m = draw(selPolys(sel).filter(function (p) { var b = p.mbb; return !(b[2] < x0 || b[0] > x1 || b[3] < y1 || b[1] > y0); }).map(function (p) { return p.m; }));
    var clip = selClip(sel); if (clip) { var k = draw(clip); for (var i = 0; i < m.length; i++) m[i] = m[i] && k[i]; }
    return m;
  }
  // share of the selected marsh with data, for a drawn area: a grid of at most STRETCH_PX cells across the selection's box, the
  // selection mask on it, and the valid samples of every part (readWindow results of the survey's files) painted as their footprints,
  // whatever their spacing -> {cells (in the selection), data (of those with data), pct (null when the grid holds no selected cell)}
  function regionShare(parts, sel) {
    var a = merc(sel.bbox[0], sel.bbox[1]), b = merc(sel.bbox[2], sel.bbox[3]), X0 = a[0], Y1 = b[1];
    var d = Math.max(b[0] - a[0], b[1] - a[1]) / STRETCH_PX; if (!(d > 0)) return { cells: 0, data: 0, pct: null };
    var w = Math.max(1, Math.ceil((b[0] - a[0]) / d)), h = Math.max(1, Math.ceil((b[1] - a[1]) / d));
    var mask = maskGrid(w, h, X0, Y1, d, d, sel);
    var cv = document.createElement('canvas'); cv.width = w; cv.height = h; var c = cv.getContext('2d', { willReadFrequently: true }); c.fillStyle = '#000';
    parts.forEach(function (p) {
      if (!p || p.failed) return;
      for (var j = 0; j < p.h; j++) for (var i = 0; i < p.w; i++) { var v = p.values[j * p.w + i]; if (v !== v) continue; c.fillRect((p.x0 + i * p.dx - X0) / d, (Y1 - (p.y0 - j * p.dy)) / d, p.dx / d, p.dy / d); }
    });
    var px = c.getImageData(0, 0, w, h).data, cells = 0, hit = 0;
    for (var k = 0; k < w * h; k++) if (mask[k]) { cells++; if (px[k * 4 + 3] >= 128) hit++; }
    return { cells: cells, data: hit, pct: cells ? 100 * hit / cells : null };
  }
  function unitLookup() {                                    // the selected units with their boxes (transect samples: unit id, MSL, MHW)
    if (!Lz.units) Lz.units = Lz.feats.map(function (f) { var polys = MM.ringsOf(f.geometry); return { f: f, polys: polys, bb: MM.bboxOf(polys) }; });
    return Lz.units;
  }
  function sampleUnit(lon, lat) {                            // the selected unit under a point; false outside the selection; null inside a drawn area without units
    var s = S.selection; if (s.clip && !MM.pointInPolys(lon, lat, s.clip)) return false;
    var us = unitLookup(); if (!us.length) return s.clip ? null : false;
    for (var i = 0; i < us.length; i++) { var u = us[i], b = u.bb; if (lon < b[0] || lon > b[2] || lat < b[1] || lat > b[3]) continue; if (MM.pointInPolys(lon, lat, u.polys)) return u.f; }
    return false;
  }

  // ---------- surveys of the selection ----------
  function candidateFiles(sv, bbox) { bbox = bbox || S.selection.bbox; return sv.files.filter(function (f) { return MM.bboxIntersects(f.bbox, bbox); }); }
  function statesOf(feats) { var o = {}; feats.forEach(function (f) { if (f.properties.st) o[f.properties.st] = true; }); return Object.keys(o); }
  function surveyRef(idx, v, keys) { return typeof v === 'number' ? (keys ? idx.byKey[keys[v]] : idx.surveys[v]) : idx.byKey[v]; }   // keys: the units file's own survey list
  function unitCoverage(idx, feats) {                        // percent of the selected marsh with data per survey (unit areas weighted) and the most recent surveys
    var sts = statesOf(feats);
    return Promise.all(sts.map(loadUnitCov)).then(function (tabs) {
      var tab = {}; sts.forEach(function (st, i) { tab[st] = tabs[i] || { units: {}, surveys: null }; });
      var area = 0, cov = {}, recent = {};
      feats.forEach(function (f) {
        var p = f.properties, a = +p.a || 0; area += a; var t = tab[p.st], rows = t.units[String(p.fid)]; if (!rows || !rows.length) return;
        var list = []; rows.forEach(function (r) { var sv = surveyRef(idx, Array.isArray(r) ? r[0] : r.s, t.surveys); var pct = Array.isArray(r) ? +r[1] : +r.p; if (sv && pct > 0) list.push({ sv: sv, pct: Math.min(100, pct) }); });
        list.sort(function (x, y) { return x.sv.end < y.sv.end ? 1 : x.sv.end > y.sv.end ? -1 : 0; });
        var best = 0, topYear = null;                       // surveys flown in the same year as the unit's newest one count as newest too (CT 2023 and Long Island Sound 2023)
        list.forEach(function (it) {
          cov[it.sv.key] = (cov[it.sv.key] || 0) + a * it.pct / 100; var yr = String(it.sv.end).slice(0, 4);
          if (best === 0) topYear = yr;
          if (best === 0 || yr === topYear || it.pct - best >= RECENT_GAIN) recent[it.sv.key] = true;
          best = Math.max(best, it.pct);
        });
      });
      var pct = {}; Object.keys(cov).forEach(function (k) { pct[k] = area > 0 ? 100 * cov[k] / area : 0; });
      return { pct: pct, recent: recent };
    });
  }
  function cellsTouch(cov, bbox, polys) {                    // does a coverage cell meet the box (and, with polys, the drawn shape: cell centre inside or a vertex in the cell)
    var c = cov.cells, d = cov.deg;
    for (var i = 0; i < c.length; i += 2) {
      var b = [c[i] * d, c[i + 1] * d, (c[i] + 1) * d, (c[i + 1] + 1) * d]; if (!MM.bboxIntersects(b, bbox)) continue;
      if (!polys) return true;
      if (MM.pointInPolys((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, polys)) return true;
      for (var p = 0; p < polys.length; p++) for (var r = 0; r < polys[p].length; r++) for (var k = 0; k < polys[p][r].length; k++) { var q = polys[p][r][k]; if (q[0] >= b[0] && q[0] <= b[2] && q[1] >= b[1] && q[1] <= b[3]) return true; }
    }
    return false;
  }
  function drawnCoverage(idx) {                              // a drawn area without units: the surveys with a coverage cell in it (file boxes when cov/ is missing)
    var s = S.selection, shape = s.clip || s.polys;
    var cands = idx.surveys.filter(function (sv) { return candidateFiles(sv).length; });
    return Promise.all(cands.map(function (sv) { return loadCov(sv.key); })).then(function (covs) {
      var out = {}; cands.forEach(function (sv, i) { Lz.cov[sv.key] = covs[i]; if (!covs[i] || cellsTouch(covs[i], s.bbox, shape)) out[sv.key] = true; });
      return out;
    });
  }

  // ---------- main panel ----------
  function clearTool() {
    REQ++; clearTimeout(moveTimer); clearTimeout(loadTimer); clearInterval(Lz.drawWatch); map.off('moveend', onMove);
    if (ui.chart && ui.chart._chart) { ui.chart._chart.destroy(); ui.chart._chart = null; }
    MM.clearToolLayers(); MM.stopDraw(); MM.setClickHandler(null); MM.mapOpacity(null); Lz = fresh(); ui = {};
  }
  function showMain() {
    clearTool(); MM.clearSide(); MM.titlePanel('LiDAR Viewer'); S.activeTool = 'lidar_viewer'; S.step = 3;
    var req = REQ;
    add(el('div', 'pv-step', 'Step 2: Select LiDAR Layers'));
    add(el('div', 'pv-small', 'Selected region: ' + (S.selection ? S.selection.label : '')));
    add(el('div', 'pv-small', 'Check the LiDAR surveys to display on the map. Each survey is its own layer, cut to the marsh units; elevations in metres above NAVD88.')).style.marginBottom = '6px';
    ui.layers = add(el('div')); ui.layers.appendChild(el('div', 'pv-grey', 'Checking which LiDAR surveys cover the selected region...'));
    thin();
    add(el('div', 'pv-h', 'Display'));
    var sc = add(el('label', 'pv-check')); ui.same = el('input'); ui.same.type = 'checkbox'; sc.appendChild(ui.same); sc.appendChild(document.createTextNode('Same colour stretch for all layers'));
    var sn = add(el('div', 'pv-note', 'Each layer is stretched between its own 10th and 90th percentiles inside the selected region; tick to give all layers one stretch, so that surveys can be compared.')); sn.style.margin = '0 0 6px 18px';
    ui.same.addEventListener('change', function () { Lz.same = ui.same.checked; redrawAll(); });
    var zc = add(el('label', 'pv-check')); ui.zstar = el('input'); ui.zstar.type = 'checkbox'; zc.appendChild(ui.zstar); zc.appendChild(document.createTextNode('Z* (relative tidal elevation)'));
    var zn = add(el('div', 'pv-note', 'Elevation relative to the local tide: Z* = (elevation - MSL) / (MHW - MSL), 0 at mean sea level and 1 at mean high water (NOAA 1983-2001 tide levels of each pixel\'s marsh unit).')); zn.style.margin = '0 0 6px 18px';
    ui.zstar.addEventListener('change', function () { Lz.zstar = ui.zstar.checked; ui.same.disabled = Lz.zstar; redrawAll(); });
    thin();
    add(el('div', 'pv-h lg', 'Transect Tool')).style.color = '#333';
    add(el('div', 'pv-small', 'Draw a line on the map to plot every layer that is on along it, one sample per pixel. Double-click to finish.'));
    var row = add(el('div', 'pv-row')); ui.drawBtn = button('Draw Transect', function () { startTransect(); }); row.appendChild(ui.drawBtn); row.appendChild(button('Clear All', clearTransects));
    ui.tinfo = add(el('div')); ui.chart = add(el('div')); ui.tfoot = add(el('div'));
    ui.addMore = add(button('+ Add Another Transect', function () { startTransect(); })); ui.addMore.style.display = 'none';
    thin();
    ui.legend = add(el('div'));
    ui.sources = add(el('div'));
    thin('light');
    var back = add(button('\u2190 Back to Area Selection', function () { MM.startTool('lidar_viewer'); })); back.style.margin = '5px 0';
    MM.backButton(MM.showLanding);
    map.on('moveend', onMove);
    renderLegend(); renderSources();
    Promise.all([loadIndex(), loadCites(), MM.load('units')]).then(function (r) {
      if (req !== REQ) return;
      Lz.idx = r[0]; Lz.citesData = r[1]; Lz.unitIndex = r[2].index || null;
      Lz.feats = S.selection.unitIds.map(function (id) { return r[2].byId[id]; }).filter(Boolean);
      renderSources(); return buildLayerList(req);
    }).catch(function (e) { if (req !== REQ) return; ui.layers.innerHTML = ''; ui.layers.appendChild(el('div', 'pv-err', 'The LiDAR layers could not be loaded: ' + msg(e))); });
  }
  function fmtPct(p) { return p >= 99.5 ? '100' : p >= 10 ? String(Math.round(p)) : p >= 1 ? p.toFixed(1) : p > 0 ? 'under 1' : '0'; }
  function fmtDates(sv) { if (sv.datesText) return sv.datesText; if (!sv.dates) return ''; return sv.dates[0] === sv.dates[1] ? 'Flown ' + sv.dates[0] : 'Flown ' + sv.dates[0] + ' to ' + sv.dates[1]; }
  // a drawn area keeps only the parts of the units inside its shape: of the candidate surveys (whole units touched, or cov/ cells),
  // keep those with data inside the shape (their stretch read, which ensureStats keeps for the layers); with units, "covers" = the
  // share of the marsh inside the shape with data and Most recent = the per-unit rule applied to the drawn area as one unit
  function inShape(idx, c) {
    var keys = idx.surveys.filter(function (sv) { return c.keys[sv.key] && candidateFiles(sv).length; }).map(function (sv) { return sv.key; });
    return Promise.all(keys.map(function (k) { return ensureStats(k).catch(function (e) { return { error: e }; }); })).then(function (sts) {
      var keep = {}, pct = c.pct ? {} : null;
      keys.forEach(function (k, i) {
        var st = sts[i];
        if (st.error) { keep[k] = true; if (pct) pct[k] = c.pct[k]; return; }   // could not be read: listed (its row says why when ticked)
        if (st.n > 0) { keep[k] = true; if (pct) pct[k] = st.share || 0; }
      });
      var recent = null;
      if (pct) {
        recent = {}; var best = 0, topYear = null;
        idx.surveys.filter(function (sv) { return keep[sv.key] && pct[sv.key] > 0; }).sort(function (a, b) { return a.end < b.end ? 1 : a.end > b.end ? -1 : a.i - b.i; }).forEach(function (sv) {
          var s = pct[sv.key], yr = String(sv.end).slice(0, 4);
          if (best === 0) topYear = yr;
          if (best === 0 || yr === topYear || s - best >= RECENT_GAIN) recent[sv.key] = true;
          best = Math.max(best, s);
        });
      }
      return { pct: pct, recent: recent, keys: keep };
    });
  }
  function buildLayerList(req) {
    var idx = Lz.idx, drawn = !Lz.feats.length, clipped = !!(S.selection && S.selection.clip);
    var p = drawn ? drawnCoverage(idx).then(function (keys) { return { pct: null, recent: null, keys: keys }; })
                  : unitCoverage(idx, Lz.feats).then(function (c) { var keys = {}; Object.keys(c.pct).forEach(function (k) { if (c.pct[k] > 0) keys[k] = true; }); return { pct: c.pct, recent: c.recent, keys: keys }; });
    if (clipped) p = p.then(function (c) { return req === REQ ? inShape(idx, c) : c; });
    return p.then(function (c) {
      if (req !== REQ) return;
      var list = idx.surveys.filter(function (sv) { return c.keys[sv.key] && candidateFiles(sv).length; });
      list.sort(function (a, b) { return a.end < b.end ? 1 : a.end > b.end ? -1 : a.i - b.i; });
      var recent = {};
      list.forEach(function (sv) {
        if (c.recent) { if (c.recent[sv.key]) recent[sv.key] = true; return; }
        var roles = sv.roles || {}; var r = Object.keys(roles).map(function (k) { return String(roles[k] && roles[k].role || roles[k]); }).join(' ') + ' ' + sv.role;   // drawn area: the roles of the index
        if (/primary|newer|recent/i.test(r)) recent[sv.key] = true;
      });
      if (!Object.keys(recent).length && list.length) recent[list[0].key] = true;
      Lz.rows = list; Lz.recent = recent; Lz.pct = c.pct; Lz.rank = {}; list.slice().reverse().forEach(function (sv, i) { Lz.rank[sv.key] = i; });   // older layers under newer ones
      ui.layers.innerHTML = ''; ui.boxes = {}; ui.status = {};
      if (!list.length) { var n = el('div', 'pv-err', drawn ? 'No LiDAR survey has data in the drawn area (the layers are cut to the marsh units of Maine, New Hampshire, Massachusetts and Connecticut).' : 'No LiDAR data available for the selected marsh units.'); n.style.fontStyle = 'italic'; ui.layers.appendChild(n); return; }
      [['Most recent', list.filter(function (sv) { return recent[sv.key]; })], ['Older', list.filter(function (sv) { return !recent[sv.key]; })]].forEach(function (g, gi) {
        if (!g[1].length) return;
        var head = el('div', 'pv-row'); head.style.margin = gi ? '10px 0 2px 0' : '2px 0';
        if (gi === 0) {
          var gl = el('label', 'pv-check'); gl.style.cssText = 'font-weight:bold;font-size:12px;margin:0'; ui.groupBox = el('input'); ui.groupBox.type = 'checkbox'; ui.groupBox.title = 'Turn all the most recent surveys on or off'; gl.appendChild(ui.groupBox); gl.appendChild(document.createTextNode(g[0])); head.appendChild(gl);
          var gn = el('span', 'pv-note', clipped ? '(the newest data in the drawn area)' : '(the newest data of each selected unit)'); gn.style.margin = '0'; head.appendChild(gn);
          ui.groupBox.addEventListener('change', function () { var on = ui.groupBox.checked; g[1].forEach(function (sv) { var b = ui.boxes[sv.key]; if (b.checked !== on) { b.checked = on; setLayer(sv.key, on); } }); syncGroupBox(); });
        } else { var h = el('div', 'pv-h', g[0]); h.style.cssText = 'margin:0;font-size:12px'; head.appendChild(h); }
        ui.layers.appendChild(head);
        g[1].forEach(function (sv) {
          var lab = el('label', 'pv-check'); lab.style.marginLeft = gi === 0 ? '16px' : '0'; var cb = el('input'); cb.type = 'checkbox'; lab.appendChild(cb); lab.appendChild(document.createTextNode(sv.label)); ui.layers.appendChild(lab); ui.boxes[sv.key] = cb;
          var bits = [fmtDates(sv)]; if (sv.res) bits.push(sv.res); if (c.pct) bits.push('covers ' + fmtPct(c.pct[sv.key] || 0) + ' % of the selected marsh');
          var desc = el('div', 'pv-note', bits.filter(Boolean).join(' \u00b7 ')); desc.style.cssText = 'color:#888;margin:0 0 6px ' + (gi === 0 ? '34px' : '18px'); ui.layers.appendChild(desc);
          ui.status[sv.key] = desc.appendChild(el('span', '', ''));
          cb.addEventListener('change', function () { setLayer(sv.key, cb.checked); syncGroupBox(); });
        });
      });
      syncGroupBox();
      if (drawn) ui.layers.appendChild(el('div', 'pv-note', 'Drawn area without marsh units: the surveys listed have data in it; the share covered is given for marsh units only.'));
      else if (clipped) ui.layers.appendChild(el('div', 'pv-note', 'Drawn area: only the surveys with data inside the shape are listed; "covers" is the share of the marsh inside the shape with data (read at reduced resolution).'));
    });
  }
  function syncGroupBox() {
    if (!ui.groupBox) return; var keys = Lz.rows.filter(function (sv) { return Lz.recent[sv.key]; }).map(function (sv) { return sv.key; });
    var on = keys.filter(function (k) { return ui.boxes[k] && ui.boxes[k].checked; }).length;
    ui.groupBox.checked = on === keys.length && on > 0; ui.groupBox.indeterminate = on > 0 && on < keys.length;
  }
  function rowStatus(key, text, err) { var n = ui.status && ui.status[key]; if (!n) return; n.textContent = text ? ' \u00b7 ' + text : ''; n.style.color = err ? '#c00' : ''; }

  // ---------- layers on the map ----------
  function survey(key) { return Lz.idx && Lz.idx.byKey[key]; }
  function nextColor() { var used = {}; Object.keys(Lz.colors).forEach(function (k) { used[Lz.colors[k]] = true; }); for (var i = 0; i < LAYER_COLORS.length; i++) if (!used[LAYER_COLORS[i]]) return LAYER_COLORS[i]; return LAYER_COLORS[Object.keys(Lz.colors).length % LAYER_COLORS.length]; }
  function setLayer(key, on) {
    if (on && Lz.active.indexOf(key) >= 0) return;
    var tok = Lz.tok[key] = (Lz.tok[key] || 0) + 1;        // only the latest tick of this survey may draw (a box ticked on, off and on quickly)
    if (on) {
      Lz.active.push(key); if (!Lz.colors[key]) Lz.colors[key] = nextColor();
      rowStatus(key, 'loading...'); var req = REQ;
      ensureStats(key).then(function (st) {
        if (req !== REQ || Lz.active.indexOf(key) < 0 || Lz.tok[key] !== tok) return;
        rowStatus(key, st.n ? '' : 'no pixels in the selected region', !st.n);
        if (Lz.same && !Lz.zstar) redrawAll(); else { drawLayer(key); afterChange(); }
      }).catch(function (e) {                              // the survey could not be read: its box is cleared again and the row says why
        if (req !== REQ || Lz.tok[key] !== tok) return; console.warn('LiDAR ' + key + ': ' + msg(e));
        removeLayer(key); Lz.active = Lz.active.filter(function (k) { return k !== key; }); delete Lz.colors[key];
        if (ui.boxes && ui.boxes[key]) ui.boxes[key].checked = false; syncGroupBox(); afterChange(); rowStatus(key, 'could not be read (' + msg(e) + ')', true);
      });
      refreshOpacity(); renderLegend();
    } else {
      removeLayer(key); Lz.active = Lz.active.filter(function (k) { return k !== key; }); delete Lz.colors[key]; rowStatus(key, '');
      if (Lz.same && !Lz.zstar) redrawAll(); else afterChange();
    }
  }
  function afterChange() { refreshOpacity(); renderLegend(); renderSources(); if (Lz.transects.length) extractProfiles(); }
  function removeLayer(key) { Lz.gen[key] = (Lz.gen[key] || 0) + 1; Object.keys(MM.layers.tool).forEach(function (k) { if (k.indexOf('lidar:' + key + ':') === 0) MM.removeToolLayer(k); }); }
  function redrawAll() { Lz.active.forEach(function (k) { removeLayer(k); if (Lz.stats[k]) drawLayer(k); }); afterChange(); }
  // p10/p90 of a survey inside the selection: every file touching it, read through the overview that keeps the window at or below
  // STRETCH_PX; for a drawn area also the share of the selected marsh with data (regionShare). Bound to the selection of the call: the
  // window, the mask and the cache use that selection, and a read that ends after a new selection (REQ changed) is returned to its
  // caller (who drops it) but never cached. One read per survey at a time (Lz.statsP), shared by quick on / off / on ticks.
  function ensureStats(key) {
    if (Lz.stats[key]) return Promise.resolve(Lz.stats[key]);
    if (Lz.statsP[key]) return Lz.statsP[key];
    var req = REQ, L = Lz, sel = S.selection, clip = !!sel.clip;
    var files = candidateFiles(survey(key), sel.bbox);
    var p = Promise.all(files.map(function (f) {
      return openRaster(f.path, f.stamp).then(function (g) { var w = windowOf(g, sel.bbox); return w ? readWindow(g, w, STRETCH_PX) : null; }).catch(function (e) { console.warn('LiDAR ' + f.path + ': ' + msg(e)); return { failed: true }; });
    })).then(function (parts) {
      var vals = [], all = [], failed = parts.filter(function (q) { return q && q.failed; }).length;
      parts.forEach(function (w) { if (!w || w.failed) return; var m = maskGrid(w.w, w.h, w.x0, w.y0, w.dx, w.dy, sel); for (var i = 0; i < w.values.length; i++) { var v = w.values[i]; if (v !== v) continue; all.push(v); if (m[i]) vals.push(v); } });
      if (!vals.length && !clip) vals = all;                // marsh units smaller than a pixel of the overview: every pixel of the window (never for a drawn area: no sample inside its shape = no data in the selected region)
      if (!vals.length && failed && failed === parts.length) throw new Error('no file of this survey could be read');
      var st = { n: vals.length, vals: Float32Array.from(vals), p10: vals.length ? MM.percentile(vals, 0.10) : 0, p90: vals.length ? MM.percentile(vals, 0.90) : 1, failed: failed };
      if (!(st.p90 > st.p10)) { st.p10 -= 0.5; st.p90 += 0.5; }
      if (clip) {                                           // share of the marsh inside the drawn shape with data (samples inside it, but no grid cell half full: under 1 %)
        var sh = regionShare(parts, sel); st.shareCells = sh.cells;
        st.share = !vals.length ? 0 : (sh.pct === null || sh.data === 0) ? (sh.cells ? Math.min(0.9, 100 / sh.cells) : 0.5) : sh.pct;
      }
      if (req === REQ && L === Lz) L.stats[key] = st;       // the selection of the call is still the current one
      return st;
    });
    L.statsP[key] = p;
    var done = function () { if (L.statsP[key] === p) delete L.statsP[key]; };
    p.then(done, done);
    return p;
  }
  function windowOf(g, bbox) {                               // pixel window of a lon/lat box in the raster, clipped to the image
    var a = merc(bbox[0], bbox[1]), b = merc(bbox[2], bbox[3]);
    var left = Math.max(0, Math.floor((a[0] - g.xmin) / g.pixelWidth)), right = Math.min(g.width, Math.ceil((b[0] - g.xmin) / g.pixelWidth));
    var top = Math.max(0, Math.floor((g.ymax - b[1]) / g.pixelHeight)), bottom = Math.min(g.height, Math.ceil((g.ymax - a[1]) / g.pixelHeight));
    return right > left && bottom > top ? { left: left, top: top, right: right, bottom: bottom } : null;
  }
  // a window read at a reduced size through the overview whose scale fits maxPx: {values (Float32Array w*h, NaN = no data), w, h, x0, y0 (EPSG:3857), dx, dy}
  function readWindow(g, win, maxPx) {
    var W = win.right - win.left, H = win.bottom - win.top; var want = Math.max(1, Math.max(W, H) / maxPx); var tiff = g._geotiff; var nd = g.noDataValue;
    return tiff.getImageCount().then(function (n) { var imgs = []; for (var i = 0; i < n; i++) imgs.push(tiff.getImage(i)); return Promise.all(imgs); }).then(function (imgs) {
      var full = imgs[0], best = imgs[0], f = 1;
      imgs.forEach(function (im) { var fac = full.getWidth() / im.getWidth(); if (fac <= want && fac > f) { best = im; f = fac; } });
      var l = Math.floor(win.left / f), t = Math.floor(win.top / f), r = Math.min(best.getWidth(), Math.ceil(win.right / f)), b = Math.min(best.getHeight(), Math.ceil(win.bottom / f)); var w = r - l, h = b - t; if (w <= 0 || h <= 0) return null;
      var step = Math.max(1, Math.ceil(Math.max(w, h) / maxPx)); var ow = Math.ceil(w / step), oh = Math.ceil(h / step);
      return best.readRasters({ window: [l, t, r, b], width: ow, height: oh, resampleMethod: 'nearest', samples: [0] }).then(function (rs) {
        var src = rs[0], flat = new Float32Array(ow * oh);
        for (var i = 0; i < ow * oh; i++) { var v = src[i]; flat[i] = (v === nd || v === -9999 || v === undefined || !isFinite(v) || v < -1000) ? NaN : v; }
        return { values: flat, w: ow, h: oh, x0: g.xmin + l * f * g.pixelWidth, y0: g.ymax - t * f * g.pixelHeight, dx: w * f * g.pixelWidth / ow, dy: h * f * g.pixelHeight / oh };
      });
    });
  }
  function rangeOf(key) {                                    // the elevation stretch of a layer (its own p10/p90, or pooled over the layers on)
    if (!Lz.same) { var st = Lz.stats[key]; return st ? { min: st.p10, max: st.p90 } : null; }
    var all = []; Lz.active.forEach(function (k) { var s2 = Lz.stats[k]; if (s2 && s2.n) Array.prototype.push.apply(all, s2.vals); });
    if (!all.length) return null; var r = { min: MM.percentile(all, 0.10), max: MM.percentile(all, 0.90) }; if (!(r.max > r.min)) { r.min -= 0.5; r.max += 0.5; } return r;
  }
  // is an EPSG:3857 point inside the selection: the selected polygons on a 2 km grid, the drawn shape tested first. Used to mask the
  // map layers pixel by pixel (GeoRasterLayer's own mask option clips every tile with the whole selection by scan lines, which left
  // empty rows across the layers and slows down with thousands of units).
  function selIndex() {
    var s = S.selection; if (s._lzIdx) return s._lzIdx;
    var polys = selPolys(), clip = selClip(), CELL = 2000, grid = {};
    polys.forEach(function (p, i) { var b = p.mbb; for (var cx = Math.floor(b[0] / CELL); cx <= Math.floor(b[2] / CELL); cx++) for (var cy = Math.floor(b[1] / CELL); cy <= Math.floor(b[3] / CELL); cy++) { var k = cx + ':' + cy; (grid[k] = grid[k] || []).push(i); } });
    s._lzIdx = function (x, y) {
      if (clip && !MM.pointInPolys(x, y, clip)) return false;
      var list = grid[Math.floor(x / CELL) + ':' + Math.floor(y / CELL)]; if (!list) return false;
      for (var j = 0; j < list.length; j++) { var p = polys[list[j]], b = p.mbb; if (x < b[0] || x > b[2] || y < b[1] || y > b[3]) continue; if (MM.pointInPolys(x, y, [p.m])) return true; }
      return false;
    };
    return s._lzIdx;
  }
  function drawLayer(key) {
    var sv = survey(key); if (!sv) return; var z = Lz.zstar, idx = Lz.idx; var range = z ? null : rangeOf(key); if (!z && !range) return;
    var req = REQ, L = Lz, gen = Lz.gen[key] = (Lz.gen[key] || 0) + 1, inSel = selIndex();
    candidateFiles(sv).forEach(function (f, i) {
      if (z && !f.zstar) return;
      L.pendingDraw[key] = (L.pendingDraw[key] || 0) + 1;   // a map layer about to be added (Data sources: still drawing)
      var settled = false, settle = function () { if (settled) return; settled = true; L.pendingDraw[key] = Math.max(0, (L.pendingDraw[key] || 1) - 1); };
      openRaster(z ? f.zstar : f.path, z ? f.zstamp : f.stamp).then(function (g) {
        settle();
        if (req !== REQ || Lz.gen[key] !== gen || Lz.active.indexOf(key) < 0) return;   // removed, redrawn or the tool left meanwhile
        var nd = g.noDataValue, x0 = g.xmin, y0 = g.ymax, pw = g.pixelWidth, ph = g.pixelHeight;
        var color = z ? function (px) { var v = px[0]; if (v === null || v === undefined || v === nd || v === idx.znodata || !isFinite(v)) return null; return zColor(v / idx.zscale); }
                      : function (px) { var v = px[0]; if (v === null || v === undefined || v === nd || v === idx.nodata || !isFinite(v) || v < -1000) return null; return MM.rampColor(v, ELEV_PALETTE, range.min, range.max); };
        var draw = function (o) {                          // one sample of a map tile: drawn when it has data and its raster pixel lies in the selection
          var c = color(o.values || []); if (!c) return;
          if (o.rasterX !== undefined && o.rasterX !== null && !inSel(x0 + (o.rasterX + 0.5) * pw, y0 - (o.rasterY + 0.5) * ph)) return;
          o.context.fillStyle = c; o.context.fillRect(o.x, o.y, o.width, o.height);
          markPainted(o.context.canvas, o.x, o.y, o.width, o.height);
        };
        var lyr = new GeoRasterLayer({ georaster: g, opacity: Lz.opacity[key] === undefined ? 1 : Lz.opacity[key], resolution: 128, zIndex: 10 + (Lz.rank[key] || 0), pixelValuesToColorFn: color, customDrawFunction: draw });
        // georaster-layer-for-leaflet 3.10 reads a tile's values in a setTimeout after creating it; when the layer has left the map in
        // between (a box ticked off, a redraw), getMap() is null there and it logs "can't access property unproject" for every such
        // tile. Those reads are skipped (the tile is gone anyway).
        var getRasters = lyr.getRasters;
        if (typeof getRasters === 'function') lyr.getRasters = function () { if (!this._map) return Promise.resolve(null); return getRasters.apply(this, arguments); };
        lyr.on('load', onLayerDrawn);                    // the Data sources follow what the layers have drawn in the view
        MM.addToolLayer('lidar:' + key + ':' + i, lyr);
      }).catch(function (e) { settle(); console.warn('LiDAR ' + (z ? f.zstar : f.path) + ': ' + msg(e)); if (req === REQ) rowStatus(key, 'a file could not be read', true); });
    });
  }
  function refreshOpacity() {                               // transparency sliders on the map, one row per layer on
    MM.mapOpacity(Lz.active.map(function (key) { var sv = survey(key); return { label: sv ? sv.short : key, value: Lz.opacity[key] === undefined ? 1 : Lz.opacity[key], onInput: function (v) { Lz.opacity[key] = v; Object.keys(MM.layers.tool).forEach(function (k) { if (k.indexOf('lidar:' + key + ':') === 0 && MM.layers.tool[k].setOpacity) MM.layers.tool[k].setOpacity(v); }); } }; }), 'Layer Transparency Slider');
  }

  // ---------- legend ----------
  function orderedActive() { return Lz.rows.filter(function (sv) { return Lz.active.indexOf(sv.key) >= 0; }); }
  function swatch(color) { var s = el('span'); s.style.cssText = 'display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;vertical-align:middle;background:' + color; return s; }
  function bar(pal, ticks, stops) {                          // gradient bar (colours at the fractions stops, else evenly) with labels: ticks [[fraction, text, marked, above], ...]
    var top = ticks.some(function (t) { return t[3]; });
    var grad = pal.map(function (c, i) { return stops ? c + ' ' + (stops[i] * 100).toFixed(1) + '%' : c; }).join(',');
    var wrap = el('div'); wrap.style.cssText = 'position:relative;width:216px;max-width:100%;margin:' + (top ? '16px' : '2px') + ' 0 18px 0';
    var b = el('div', 'pv-legend-bar'); b.style.cssText = 'width:100%;height:15px;border:1px solid #999;box-sizing:border-box;background:linear-gradient(to right,' + grad + ')'; wrap.appendChild(b);
    ticks.forEach(function (t) {
      var s = el('span', '', t[1]); var al = t[0] <= 0.02 ? 'left:0' : t[0] >= 0.98 ? 'right:0' : 'left:' + (t[0] * 100).toFixed(1) + '%;transform:translateX(-50%)'; s.style.cssText = 'position:absolute;' + (t[3] ? 'top:-14px' : 'top:17px') + ';font-size:10px;white-space:nowrap;' + al; wrap.appendChild(s);
      if (t[2]) { var m = el('span'); m.style.cssText = 'position:absolute;top:-2px;height:19px;border-left:2px solid #333;margin-left:-1px;left:' + (t[0] * 100).toFixed(1) + '%'; wrap.appendChild(m); }
    });
    return wrap;
  }
  function renderLegend() {
    var box = ui.legend; if (!box) return; box.innerHTML = ''; ui.tideInfo = null;
    var act = orderedActive(); if (!act.length) return;
    if (Lz.zstar) {
      box.appendChild(el('div', 'pv-h', 'Z* Legend:'));
      box.appendChild(bar(ZSTAR_PALETTE, [[0, String(ZMIN), false, true], [zFrac(0), '0 (MSL)', true], [zFrac(1), '1 (MHW)', true], [1, String(ZMAX), false, true]], ZSTOPS.map(zFrac)));
      box.appendChild(el('div', 'pv-small', 'Z* = (elevation - MSL) / (MHW - MSL): 0 = mean sea level, 1 = mean high water, from the 1983-2001 tide levels of the marsh unit under each pixel. Blue below MHW, orange above, white at MHW; the colours change fastest near MHW (pale within 0.1 of it); values beyond the ends of the bar take the end colours.'));
      ui.tideInfo = box.appendChild(el('div', 'pv-small', 'Tide levels of the selected units: loading...'));
      act.forEach(function (sv) { var r = el('div', 'pv-small'); r.appendChild(swatch(Lz.colors[sv.key])); r.appendChild(document.createTextNode(sv.short + (candidateFiles(sv).some(function (f) { return f.zstar; }) ? '' : ': no Z* file for this survey, not shown'))); box.appendChild(r); });
      tideSummary(); return;
    }
    box.appendChild(el('div', 'pv-h', 'Elevation Legend (m NAVD88):'));
    if (Lz.same) {
      var r0 = rangeOf(act[0].key);
      if (r0) { box.appendChild(el('div', 'pv-small', 'All layers, one stretch (10th to 90th percentile of the layers on):')); box.appendChild(bar(ELEV_PALETTE, [[0, r0.min.toFixed(2) + ' m'], [1, r0.max.toFixed(2) + ' m']])); }
      act.forEach(function (sv) { var r = el('div', 'pv-small'); r.appendChild(swatch(Lz.colors[sv.key])); r.appendChild(document.createTextNode(sv.short)); box.appendChild(r); });
      return;
    }
    act.forEach(function (sv) {
      var h = el('div', 'pv-small'); h.style.margin = '4px 0 0 0'; h.appendChild(swatch(Lz.colors[sv.key])); h.appendChild(document.createTextNode(sv.short)); box.appendChild(h);
      var r = rangeOf(sv.key); if (r) box.appendChild(bar(ELEV_PALETTE, [[0, r.min.toFixed(2) + ' m'], [1, r.max.toFixed(2) + ' m']])); else box.appendChild(el('div', 'pv-grey', 'loading...'));
    });
    box.appendChild(el('div', 'pv-note', 'Each bar spans the layer\'s 10th to 90th percentile inside the selected region.'));
  }
  function selectedTidal() {                                 // the tide levels of the selected units' states (tidal/<ST>.json) -> {rows: [{f, t}], sources, epoch}
    var sts = statesOf(Lz.feats); if (!sts.length) return Promise.resolve({ rows: [], sources: {}, epoch: '' });
    return Promise.all(sts.map(loadTidal)).then(function (tabs) {
      var tab = {}, sources = {}, epoch = '';
      sts.forEach(function (st, i) { var t = tabs[i]; tab[st] = t; if (t) { Object.keys(t.sources || {}).forEach(function (k) { sources[k] = t.sources[k]; }); epoch = epoch || t.epoch; } });
      var rows = Lz.feats.map(function (f) { var t = tab[f.properties.st]; return { f: f, t: t ? t.units[String(f.properties.fid)] || null : null }; });
      Lz.tidal = { tab: tab, sources: sources, epoch: epoch }; return { rows: rows, sources: sources, epoch: epoch };
    });
  }
  function tideSummary() {
    var req = REQ;
    selectedTidal().then(function (d) {
      var n = ui.tideInfo; if (req !== REQ || !n) return; n.innerHTML = '';
      if (!Lz.feats.length) { n.textContent = 'A drawn area without marsh units has no tide levels: Z* exists inside marsh units only.'; return; }
      var ok = d.rows.filter(function (r) { return r.t && r.t.mhw !== null; });
      if (!ok.length) { n.textContent = 'No tide levels for the selected units.'; return; }
      function rng(a) { var lo = Math.min.apply(null, a).toFixed(2), hi = Math.max.apply(null, a).toFixed(2); return lo === hi ? lo + ' m' : lo + ' to ' + hi + ' m'; }
      n.appendChild(el('div', '', 'Selected units (' + ok.length + (ok.length < d.rows.length ? ' of ' + d.rows.length + ' have tide levels' : '') + '): MSL ' + rng(ok.map(function (r) { return r.t.msl; })) + ' NAVD88, MHW ' + rng(ok.map(function (r) { return r.t.mhw; })) + ' NAVD88' + (d.epoch ? ', tidal epoch ' + d.epoch : '') + '.'));
      var cnt = {}; ok.forEach(function (r) { r.t.src.forEach(function (c) { cnt[c] = (cnt[c] || 0) + 1; }); });
      var keys = Object.keys(cnt).sort();
      if (keys.length) {
        n.appendChild(el('div', '', 'Sources of these tide levels:')).style.marginTop = '2px';
        keys.forEach(function (k) { var s = el('div', '', '\u2022 ' + (d.sources[k] || k) + ' (' + cnt[k] + ' unit' + (cnt[k] > 1 ? 's' : '') + ')'); s.style.paddingLeft = '8px'; n.appendChild(s); });
      }
    }).catch(function (e) { if (req === REQ && ui.tideInfo) ui.tideInfo.textContent = 'Tide levels could not be loaded: ' + msg(e); });
  }

  // ---------- Data sources ----------
  function onMove() { clearTimeout(moveTimer); moveTimer = setTimeout(renderSources, 250); }
  function link(href, text) { var a = el('a', '', text); a.href = href; a.target = '_blank'; a.rel = 'noopener noreferrer'; a.style.cssText = 'color:var(--mv-blue);overflow-wrap:anywhere;word-break:break-all'; return a; }
  function linkified(text, cls) {                            // the text as given, its URLs as links
    var d = el('div', cls || 'pv-small'); d.style.cssText = 'color:#333;overflow-wrap:anywhere;word-break:break-word;margin:2px 0';
    var re = /https?:\/\/[^\s<>"]+/g, last = 0, m; text = String(text);
    while ((m = re.exec(text))) { var url = m[0].replace(/[.,;:)\]]+$/, ''); d.appendChild(document.createTextNode(text.slice(last, m.index))); d.appendChild(link(url, url)); last = m.index + url.length; re.lastIndex = last; }
    d.appendChild(document.createTextNode(text.slice(last))); return d;
  }
  function shortUrl(u) { return String(u).replace(/^https?:\/\/(www\.)?/, '').replace(/\/$/, ''); }
  function recordLine(urls, label) { var r = el('div', 'pv-note'); r.style.cssText = 'overflow-wrap:anywhere;margin:2px 0'; r.appendChild(document.createTextNode(label + ': ')); urls.forEach(function (u, i) { if (i) r.appendChild(document.createTextNode(' | ')); r.appendChild(link(u, shortUrl(u))); }); return r; }
  // What a layer drew: each map tile canvas keeps a grid of PAINT_CELL px cells holding the samples painted on it (drawLayer's
  // customDrawFunction paints only samples with data inside the selection), so "has data in the map view" = a painted cell of a tile
  // of the current tile zoom inside the view's pixel bounds.
  function markPainted(cv, x, y, w, h) {
    if (!cv) return; var gw = Math.max(1, Math.ceil(cv.width / PAINT_CELL)), gh = Math.max(1, Math.ceil(cv.height / PAINT_CELL)), m = cv._lzPaint;
    if (!m || m.gw !== gw || m.gh !== gh) { m = cv._lzPaint = new Uint8Array(gw * gh); m.gw = gw; m.gh = gh; }
    var i0 = Math.max(0, Math.floor(x / PAINT_CELL)), i1 = Math.min(gw - 1, Math.floor((x + w - 0.001) / PAINT_CELL));
    var j0 = Math.max(0, Math.floor(y / PAINT_CELL)), j1 = Math.min(gh - 1, Math.floor((y + h - 0.001) / PAINT_CELL));
    for (var j = j0; j <= j1; j++) for (var i = i0; i <= i1; i++) m[j * gw + i] = 1;
  }
  function paintedInView(key) {                              // -> {found: drew data in the view, loading: still drawing (or about to)}
    var found = false, loading = !!Lz.pendingDraw[key] || !Lz.stats[key], prefix = 'lidar:' + key + ':';
    Object.keys(MM.layers.tool).forEach(function (k) {
      if (found || k.indexOf(prefix) !== 0) return; var l = MM.layers.tool[k];
      if (l._loading) loading = true;
      var tz = l._tileZoom; if (tz === undefined || tz === null || !l._tiles) { loading = true; return; }
      var ts = l.getTileSize(), pb = map.getPixelBounds(map.getCenter(), tz);   // the view in the global pixels of the tile zoom
      Object.keys(l._tiles).forEach(function (tk) {
        var t = l._tiles[tk]; if (found || !t || !t.current || !t.coords || t.coords.z !== tz) return;
        var cv = t.el, m = cv && cv._lzPaint; if (!m) return;
        var ox = t.coords.x * ts.x + (parseFloat(cv.style.paddingLeft) || 0), oy = t.coords.y * ts.y + (parseFloat(cv.style.paddingTop) || 0);   // the canvas origin (GeoRasterLayer pads the tile to the raster's edge)
        var i0 = Math.max(0, Math.floor((pb.min.x - ox) / PAINT_CELL)), i1 = Math.min(m.gw - 1, Math.floor((pb.max.x - ox - 0.001) / PAINT_CELL));
        var j0 = Math.max(0, Math.floor((pb.min.y - oy) / PAINT_CELL)), j1 = Math.min(m.gh - 1, Math.floor((pb.max.y - oy - 0.001) / PAINT_CELL));
        for (var j = j0; j <= j1 && !found; j++) for (var i = i0; i <= i1; i++) if (m[j * m.gw + i]) { found = true; break; }
      });
    });
    return { found: found, loading: loading };
  }
  function onLayerDrawn() { clearTimeout(loadTimer); loadTimer = setTimeout(renderSources, 100); }   // a layer finished drawing its tiles
  function inViewSurveys() {                                 // the layers on that drew data in the map view, plus those in the transect chart
    var vb = S.selection ? bboxAnd(viewBbox(), S.selection.bbox) : null;
    return orderedActive().filter(function (sv) {
      if (Lz.chartKeys.indexOf(sv.key) >= 0) return true; if (!vb) return false;
      var p = paintedInView(sv.key); if (p.found) return true;
      if (!p.loading) return false;                          // drawn: nothing of it in the view
      var cv = Lz.cov[sv.key]; return cv ? cellsTouch(cv, vb, null) : candidateFiles(sv, vb).length > 0;   // still drawing: a coverage cell in the view stands in
    });
  }
  function sharedCredits(C) {                               // credit lines of more than one survey of the index (or marked shared): listed once under the surveys
    if (C._shared) return C._shared; var credits = C.credits || {}, entries = C.entries || C.citations || {}, use = {};
    (Lz.idx ? Lz.idx.surveys : []).forEach(function (sv) { var ks = {}; sv.files.forEach(function (f) { f.cite.forEach(function (c) { ((entries[c] || {}).credits || []).forEach(function (k) { ks[k] = true; }); }); }); Object.keys(ks).forEach(function (k) { use[k] = (use[k] || 0) + 1; }); });
    var out = {}; Object.keys(credits).forEach(function (k) { var c = credits[k]; out[k] = c.shared !== undefined ? !!c.shared : (use[k] || 0) > 1; });
    if (Lz.idx) C._shared = out; return out;
  }
  function renderSources() {
    var box = ui.sources; if (!box) return; var req = REQ;
    var need = Lz.active.filter(function (k) { return !(k in Lz.cov); });   // the coverage cells of the layers on, loaded once
    if (need.length) { need.forEach(function (k) { Lz.cov[k] = null; }); Promise.all(need.map(function (k) { return loadCov(k).then(function (c) { if (req === REQ) Lz.cov[k] = c; }); })).then(function () { if (req === REQ) renderSources(); }); }
    box.innerHTML = ''; box.appendChild(el('div', 'pv-thin')); box.appendChild(el('div', 'pv-h lg', 'Data sources'));
    var C = Lz.citesData || {}, entries = C.entries || C.citations || {}, credits = C.credits || {};
    if (!Lz.active.length) box.appendChild(el('div', 'pv-small', 'Turn on a layer to see its source.'));
    else {
      var list = inViewSurveys();
      if (!list.length) box.appendChild(el('div', 'pv-small', 'None of the layers that are on has data in the map view: pan or zoom to the selected marsh to see their sources.'));
      var shared = sharedCredits(C), sharedUsed = [];
      list.forEach(function (sv) {
        var blk = el('div'); blk.style.cssText = 'margin:8px 0 10px 0;padding-left:8px;border-left:3px solid ' + (Lz.colors[sv.key] || '#ccc');
        var t = el('div', 'pv-small', sv.label); t.style.cssText = 'color:#222;font-weight:bold'; blk.appendChild(t);
        var sub = [fmtDates(sv), sv.res].filter(Boolean).join(' \u00b7 '); if (sub) blk.appendChild(el('div', 'pv-note', sub));
        var keys = []; candidateFiles(sv).forEach(function (f) { f.cite.forEach(function (c) { if (keys.indexOf(c) < 0) keys.push(c); }); });
        var recs = [], named = [], lic = [], proc = [];
        keys.forEach(function (ck) {
          var e = entries[ck]; if (!e) { blk.appendChild(el('div', 'pv-err', 'Citation ' + ck + ' is missing from citations.json.')); return; }
          if (keys.length > 1 && e.form) { var fl = el('div', 'pv-note', e.form + ':'); fl.style.cssText = 'font-style:italic;margin:4px 0 0 0'; blk.appendChild(fl); }   // e.g. CT 2023: the state's form and NOAA's record of the copy used
          blk.appendChild(linkified(e.text || e.citation || ''));
          (e.record_links || e.links || []).forEach(function (u) { if (recs.indexOf(u) < 0) recs.push(u); });
          (e.credits || []).forEach(function (k) { if (!credits[k]) return; if (shared[k]) { if (sharedUsed.indexOf(k) < 0) sharedUsed.push(k); } else if (named.indexOf(k) < 0) named.push(k); });
          var lc = e.license || e.licence; if (lc && lic.indexOf(lc) < 0) lic.push(lc);
          [e.processing, e.modified, e.modified_copy].forEach(function (p) { if (p && proc.indexOf(p) < 0) proc.push(p); });
        });
        if (recs.length) blk.appendChild(recordLine(recs, 'Record' + (recs.length > 1 ? 's' : '')));
        named.forEach(function (k) { blk.appendChild(linkified(credits[k].text, 'pv-note')); });
        lic.forEach(function (lc) { blk.appendChild(linkified('Licence: ' + lc, 'pv-note')); });
        proc.forEach(function (p) { var pn = linkified(p, 'pv-note'); pn.style.color = '#666'; blk.appendChild(pn); });
        box.appendChild(blk);
      });
      sharedUsed.forEach(function (k) { box.appendChild(linkified(credits[k].text, 'pv-note')); });
    }
    // marsh unit citations of the selected states: the USGS release records word for word (citations.json unit_sources; the site's
    // units/index.json when the lidar citations do not carry them); then, with Z*, the tide-level sources (a text already shown is
    // not repeated: the Massachusetts tidal range is part of the Massachusetts unit release)
    var shown = {}, ucs = C.unit_sources || {}, uc = Lz.unitIndex && Lz.unitIndex.citations, sts2 = statesOf(Lz.feats);
    var unitText = function (st) { return (ucs[st] && ucs[st].text) || (uc && uc[st]) || ''; };
    if (sts2.some(unitText)) {
      var uh = el('div', 'pv-small', 'Marsh units'); uh.style.cssText = 'color:#222;font-weight:bold;margin-top:8px'; box.appendChild(uh);
      sts2.forEach(function (st) { var tx = unitText(st); if (tx && !shown[tx]) { shown[tx] = true; box.appendChild(linkified(tx, 'pv-note')); } });
    }
    if (Lz.active.length && Lz.zstar) {
      var zs = C.zstar_sources || C.tidal_sources || {}, sts = statesOf(Lz.feats);
      var zk = Object.keys(zs).filter(function (k) { var st = zs[k].states || zs[k].state; return !st || [].concat(st).some(function (x) { return sts.indexOf(x) >= 0; }); });
      if (zk.length) {
        var zh = el('div', 'pv-small', 'Tide levels for Z*'); zh.style.cssText = 'color:#222;font-weight:bold;margin-top:8px'; box.appendChild(zh);
        zk.forEach(function (k) {
          var e = zs[k], tx = e.text || e.citation || ''; if (e.item) box.appendChild(el('div', 'pv-note', e.item));
          if (tx && shown[tx]) box.appendChild(el('div', 'pv-note', 'Citation: the same release as under Marsh units above.'));
          else if (tx) { shown[tx] = true; box.appendChild(linkified(tx)); }
          var rl = (e.record_links || []).filter(function (u) { return String(tx).indexOf(u) < 0; }); if (rl.length) box.appendChild(recordLine(rl, 'Record'));
          if (e.note || e.method) box.appendChild(linkified(e.note || e.method, 'pv-note'));
        });
      }
    }
  }

  // ---------- transects ----------
  // Draw Transect / + Add Another Transect: the instruction replaces the panel line while drawing. Every way the drawing can end without
  // a line (Escape, a double-click with one point, a stale drawing stopped by the core, another drawing armed) puts the panel back:
  // onCancel covers the double-click; a watch on the Draw Transect button (armDraw marks it 'armed' until the drawing stops) the rest.
  function startTransect() {
    var btn = ui.drawBtn; endTransectWatch();
    if (!ui.tinfoSaved) ui.tinfoSaved = Array.prototype.slice.call(ui.tinfo.childNodes);   // the line to put back (kept over a re-arm)
    ui.addMore.style.display = 'none';
    ui.tinfo.innerHTML = ''; var m = el('div', 'pv-small', 'Draw a line on the map. Double-click to finish.'); m.style.cssText = 'color:#1E88E5;font-style:italic'; ui.tinfo.appendChild(m);
    MM.armDraw('line', btn, function (verts) { endTransectWatch(); ui.tinfoSaved = null; finishTransect(verts); }, { color: TRANSECT_COLOR, cancelSuffix: false, onCancel: restoreTransectPanel });
    var req = REQ;
    Lz.drawWatch = setInterval(function () { if (req !== REQ) { endTransectWatch(); return; } if (!btn.classList.contains('armed')) restoreTransectPanel(); }, 300);
  }
  function endTransectWatch() { if (Lz.drawWatch) { clearInterval(Lz.drawWatch); Lz.drawWatch = null; } }
  function restoreTransectPanel() {                          // the transect drawing ended without a line
    endTransectWatch(); if (!ui.tinfo) return;
    ui.tinfo.innerHTML = ''; (ui.tinfoSaved || []).forEach(function (n) { ui.tinfo.appendChild(n); }); ui.tinfoSaved = null;
    ui.addMore.style.display = Lz.transects.length && ui.chart && ui.chart._chart ? '' : 'none';
  }
  function finestPx() { var px = Infinity; Lz.active.forEach(function (k) { var sv = survey(k); if (sv) candidateFiles(sv).forEach(function (f) { if (f.px && f.px < px) px = f.px; }); }); return isFinite(px) ? px : 1.35; }
  function samplePolyline(verts, stepM) {                    // points every stepM metres (geodesic) along the polyline, at most MAX_SAMPLES
    var segs = [], total = 0; for (var i = 0; i < verts.length - 1; i++) { var d = MM.geodesicM(verts[i], verts[i + 1]); segs.push(d); total += d; }
    var n = Math.max(2, Math.min(MAX_SAMPLES, Math.floor(total / stepM) + 1)), out = [], j = 0, acc = 0;
    for (var k = 0; k < n; k++) {
      var target = total * k / (n - 1); while (j < segs.length - 1 && acc + segs[j] < target) { acc += segs[j]; j++; }
      var f = segs[j] ? Math.max(0, Math.min(1, (target - acc) / segs[j])) : 0;
      out.push({ lon: verts[j][0] + (verts[j + 1][0] - verts[j][0]) * f, lat: verts[j][1] + (verts[j + 1][1] - verts[j][1]) * f, dist: target });
    }
    out.total = total; out.step = total / (n - 1); return out;
  }
  function finishTransect(verts) {
    var ti = Lz.transects.length, dash = DASHES[ti % DASHES.length];
    var inside = samplePolyline(verts, Math.max(1, polyLen(verts) / 200)).some(function (p) { return sampleUnit(p.lon, p.lat) !== false; });
    if (!inside) { ui.tinfo.innerHTML = ''; ui.tinfo.appendChild(el('div', 'pv-err', 'Please draw a line within the selected marsh area.')); ui.addMore.style.display = Lz.transects.length && ui.chart._chart ? '' : 'none'; return; }
    var t = { verts: verts, label: 'Transect ' + (ti + 1), dash: dash }; Lz.transects.push(t);
    var grp = L.featureGroup([L.polyline(verts.map(function (v) { return [v[1], v[0]]; }), { color: TRANSECT_COLOR, weight: 3, dashArray: dash.length ? dash.join(' ') : null, interactive: false }),
      L.circleMarker([verts[0][1], verts[0][0]], { radius: 4, color: TRANSECT_COLOR, fillColor: '#fff', fillOpacity: 1, weight: 2, interactive: false }).bindTooltip('T' + (ti + 1), { permanent: true, direction: 'left' })]);
    MM.addToolLayer('transect:' + ti, grp);
    extractProfiles();
  }
  function polyLen(verts) { var s = 0; for (var i = 0; i < verts.length - 1; i++) s += MM.geodesicM(verts[i], verts[i + 1]); return s; }
  // the values of one file at the samples: only the full-resolution blocks the samples fall in are read (nearest pixel)
  function sampleFile(path, stamp, pts, vals, scale, nodata) {
    return openRaster(path, stamp).then(function (g) {
      return g._geotiff.getImage(0).then(function (img) {
        var tw = img.getTileWidth(), th = img.getTileHeight(), W = img.getWidth(), H = img.getHeight(), nd = g.noDataValue, blocks = {};
        pts.forEach(function (p, i) { if (vals[i] !== null || p.out) return; var col = Math.floor((p.mx - g.xmin) / g.pixelWidth), row = Math.floor((g.ymax - p.my) / g.pixelHeight); if (col < 0 || row < 0 || col >= W || row >= H) return; var key = Math.floor(col / tw) + '_' + Math.floor(row / th); (blocks[key] = blocks[key] || []).push([i, col, row]); });
        return MM.pool(Object.keys(blocks), function (key) {
          var bx = +key.split('_')[0], by = +key.split('_')[1], x0 = bx * tw, y0 = by * th, x1 = Math.min(W, x0 + tw), y1 = Math.min(H, y0 + th);
          return img.readRasters({ window: [x0, y0, x1, y1], samples: [0] }).then(function (rs) {
            var a = rs[0], ww = x1 - x0;
            blocks[key].forEach(function (q) { var v = a[(q[2] - y0) * ww + (q[1] - x0)]; if (v === undefined || v === nd || v === nodata || !isFinite(v) || (scale === 1 && v < -1000)) return; vals[q[0]] = v / scale; });
          });
        }, 4).then(function () { return Object.keys(blocks).length; });
      });
    });
  }
  function extractProfiles() {
    if (!Lz.transects.length) return;
    var req = REQ, token = ++Lz.profToken, z = Lz.zstar, idx = Lz.idx;
    var act = orderedActive().filter(function (sv) { return !z || candidateFiles(sv).some(function (f) { return f.zstar; }); });
    if (!act.length) { setInfo(el('div', 'pv-err', Lz.active.length ? 'No layer that is on has a Z* file here.' : 'Please select at least one LiDAR layer first.')); dropChart(); renderSources(); return; }
    setInfo(el('div', 'pv-grey', 'Extracting ' + (z ? 'Z*' : 'elevation') + ' along ' + Lz.transects.length + ' transect' + (Lz.transects.length > 1 ? 's' : '') + '...'));
    var step = finestPx() * Math.cos(((S.selection.bbox[1] + S.selection.bbox[3]) / 2) * Math.PI / 180);   // one pixel of the finest layer on, in metres on the ground
    var jobs = [], series = [];
    Lz.transects.forEach(function (t) {
      t.samples = samplePolyline(t.verts, step); var bb = MM.bboxOf([[t.verts]]);
      t.samples.forEach(function (p) { var m = merc(p.lon, p.lat); p.mx = m[0]; p.my = m[1]; var u = sampleUnit(p.lon, p.lat); p.out = u === false; p.unit = u || null; });
      act.forEach(function (sv) {
        var s = { t: t, sv: sv, vals: new Array(t.samples.length).fill(null) }; series.push(s);
        candidateFiles(sv, bb).forEach(function (f) { if (z && !f.zstar) return; jobs.push(function () { return sampleFile(z ? f.zstar : f.path, z ? f.zstamp : f.stamp, t.samples, s.vals, z ? idx.zscale : 1, z ? idx.znodata : idx.nodata).catch(function (e) { console.warn('LiDAR transect ' + f.path + ': ' + msg(e)); }); }); });
      });
    });
    var tid = selectedTidal().catch(function () { return null; });
    MM.pool(jobs, function (fn) { return fn(); }, 3).then(function () { return tid; }).then(function () { if (req !== REQ || token !== Lz.profToken) return; drawProfiles(series); });
  }
  function dropChart() { if (ui.chart._chart) { ui.chart._chart.destroy(); ui.chart._chart = null; } ui.chart.innerHTML = ''; ui.tfoot.innerHTML = ''; Lz.chartKeys = []; Lz.chartSeries = []; Lz.chart = null; ui.addMore.style.display = 'none'; }
  function setInfo(node) {                                   // the transect panel line; while a transect is being drawn, kept for after it
    if (Lz.drawWatch) { ui.tinfoSaved = node ? [node] : []; return; }
    ui.tinfo.innerHTML = ''; if (node) ui.tinfo.appendChild(node);
  }
  function drawProfiles(series) {
    var withData = series.filter(function (s) { return s.vals.some(function (v) { return v !== null; }); });
    ui.tfoot.innerHTML = '';
    if (!withData.length) { setInfo(el('div', 'pv-err', 'No ' + (Lz.zstar ? 'Z*' : 'elevation') + ' data along the transect' + (Lz.transects.length > 1 ? 's' : '') + ' in the selected marsh.')); dropChart(); renderSources(); return; }
    var nT = Lz.transects.length, maxD = 0; Lz.transects.forEach(function (t) { maxD = Math.max(maxD, t.samples.total); });
    var capped = Lz.transects.some(function (t) { return t.samples.length >= MAX_SAMPLES; });
    var inf = el('div', 'pv-small', nT + ' transect' + (nT > 1 ? 's' : '') + ' plotted, one sample every ' + Lz.transects[0].samples.step.toFixed(2) + ' m' + (nT > 1 ? ' (transect 1)' : '') + (capped ? '; a transect reached the 3,000-sample limit, so its spacing is wider than a pixel' : '') + '.'); inf.style.cssText = 'color:#333;font-weight:bold'; setInfo(inf);
    var ds = withData.map(function (s) {
      var c = Lz.colors[s.sv.key] || '#333';
      return { type: 'line', label: s.sv.short + (nT > 1 ? ' (T' + (Lz.transects.indexOf(s.t) + 1) + ')' : ''), data: s.t.samples.map(function (p, i) { return { x: Math.round(p.dist * 100) / 100, y: s.vals[i] }; }), borderColor: c, backgroundColor: c, borderWidth: 1.5, pointRadius: 0, spanGaps: false, tension: 0, borderDash: s.t.dash };
    });
    if (Lz.zstar) [[1, '_MHW (z* = 1)'], [0, '_MSL (z* = 0)']].forEach(function (r) { ds.push({ type: 'line', label: r[1], data: [{ x: 0, y: r[0] }, { x: Math.round(maxD * 100) / 100, y: r[0] }], borderColor: '#777', backgroundColor: '#777', borderWidth: 1, borderDash: [3, 3], pointRadius: 0 }); });
    Lz.chartSeries = withData; Lz.chartKeys = []; withData.forEach(function (s) { if (Lz.chartKeys.indexOf(s.sv.key) < 0) Lz.chartKeys.push(s.sv.key); });
    // the CSV of this chart, from a snapshot of what it plots: its mode (elevation or Z*), its transects with the samples of this
    // extraction, its series and the tide tables. A later re-extraction (layers or Z* switched) replaces the samples and the mode, but
    // a download of this chart in the meantime still gives the values it shows under its own column names (2026-12-18).
    var snap = { z: Lz.zstar, keys: Lz.chartKeys.slice(), series: withData, transects: Lz.transects.map(function (t) { return { t: t, samples: t.samples }; }), tab: Lz.tidal ? Lz.tidal.tab : {} };
    var csv = function () { return transectCSV(snap); };
    Lz.chart = snap;
    MM.drawChart(ui.chart, snap.z ? 'Z* Profile' : 'Elevation Profile', ds, 300, 'bottom', { xIsYear: true, xTitle: 'Distance along the transect (m)', yRange: null, yTitle: snap.z ? 'Z* (0 = MSL, 1 = MHW)' : 'Elevation (m NAVD88)', decimals: snap.z ? 3 : 2, csv: csv });
    var geoids = []; withData.forEach(function (s) { var g = s.sv.geoid || 'not stated'; if (geoids.indexOf(g) < 0) geoids.push(g); });
    var cap = (snap.z ? 'Z* from the 1983-2001 MSL and MHW of the marsh unit under each sample; the elevations behind it are metres NAVD88. ' : 'All values are metres above NAVD88. ') +
      'Geoid models: ' + geoids.join('; ') + '. The surveys also differ in season, sensor and vegetation, so differences between the lines are not only elevation change. Colour = layer, dash = transect.';
    MM.caption(ui.tfoot, cap);
    var row = el('div', 'pv-row'); row.appendChild(button('Download CSV', function () { MM.downloadText(MM.safeName((snap.z ? 'zstar' : 'elevation') + '_transects', '.csv'), csv()); }, 'small')); ui.tfoot.appendChild(row);
    ui.tfoot.appendChild(el('div', 'pv-note', 'CSV: one row per sample inside the selection, with its distance, position, marsh unit (uid, state, FID_CMU), the unit\'s MSL and MHW (m NAVD88, 1983-2001) and the value of every layer plotted. ' +
      'The unit is the one whose outline on the map holds the sample (outlines simplified to 5 m for display); each layer\'s Z* uses the tide levels of the unit under its own pixel centre in the full-resolution unit shapes, so within a few metres of a unit boundary the two can differ.'));
    ui.addMore.style.display = Lz.drawWatch ? 'none' : '';
    renderSources();
  }
  function transectCSV(snap) {                               // the CSV of a drawn chart, from its snapshot (drawProfiles)
    if (!snap) return MM.csvText([['transect', 'sample']]);
    var ss = snap.series || [], keys = snap.keys.slice(), tab = snap.tab || {};
    var rows = [['transect', 'sample', 'distance_m', 'lon', 'lat', 'unit_uid', 'state', 'unit_fid_cmu', 'msl_m_navd88', 'mhw_m_navd88'].concat(keys.map(function (k) { return k + (snap.z ? '_zstar' : '_elevation_m_navd88'); }))];
    snap.transects.forEach(function (tt, ti) {
      var mine = {}; ss.forEach(function (s) { if (s.t === tt.t) mine[s.sv.key] = s.vals; });
      (tt.samples || []).forEach(function (p, i) {
        if (p.out) return; var pr = p.unit ? p.unit.properties : null; var td = pr && tab[pr.st] ? tab[pr.st].units[String(pr.fid)] : null;
        rows.push([ti + 1, i, p.dist.toFixed(2), p.lon.toFixed(7), p.lat.toFixed(7), pr ? pr.uid : '', pr ? pr.st : '', pr ? pr.fid : '', td ? td.msl.toFixed(3) : '', td && td.mhw !== null ? td.mhw.toFixed(3) : '']
          .concat(keys.map(function (k) { var v = mine[k] ? mine[k][i] : null; return v === null || v === undefined ? '' : v.toFixed(3); })));
      });
    });
    return MM.csvText(rows);
  }
  function clearTransects() {
    endTransectWatch(); ui.tinfoSaved = null;
    MM.stopDraw(); Object.keys(MM.layers.tool).forEach(function (k) { if (k.indexOf('transect:') === 0) MM.removeToolLayer(k); });
    Lz.transects = []; Lz.profToken++; ui.tinfo.innerHTML = ''; dropChart(); ui.addMore.style.display = 'none'; renderSources();
  }

  MM.registerTool({ id: 'lidar_viewer', label: 'LiDAR Viewer', group: 'external', selection: { methods: ['Marsh Units', 'Draw'], defaultMethod: 'Marsh Units' }, start: showMain, clear: clearTool });
})(window.MM);
