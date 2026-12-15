#!/usr/bin/env python3
"""Build the channel and ditch data of the MarshViewer Hydrology Viewer, and the per-unit hydrology statistics.

Source: the five-state hydrology layer (pool, connected pool, channel, ditch) built on 2026-12-15 by
Channel_Work/code/build_hydrology_layer.py from the `median` multi-year NAIP channel consensus, the ditch model refitted on
the digitized ditch lines and the pool inventory of the pool paper. Its README (README_hydrology_layer.md, beside the file)
gives the rules; the two that matter here: a pool within 1 m of a channel or ditch is a "connected pool", and stand-alone
channel or ditch pieces under 5 m2 are left out.

Everything is cut to the marsh units (the full-resolution merged units of build_hydrology_data.load_units, so the unit ids
match the unit, pool and vegetated-fraction files). Channels and ditches outside every marsh unit are not in the viewer.

Outputs (data/hydro/, served with the site):
  unit_stats.json      {fields, units: {uid: [pool_m2, connected_pool_m2, channel_m2, ditch_m2, ditch_m, chunk]}}: area of
                       each feature type inside the unit (m2, EPSG:5070), length of ditch centre line inside it (m, UTM),
                       and the chunk file that holds its channel and ditch shapes (null when it has none). Units with no
                       hydrology feature at all are left out (all zeros).
  chunks/<id>.json     channel and ditch shapes of the units whose centre falls in one 0.05 degree cell, one shape per unit
                       and type, simplified (CHANNEL_TOL_M, DITCH_TOL_M). Compact form, a fifth the size of GeoJSON:
                       {o: [lon0, lat0], f: [[k, u, a, l, polygons], ...]} with k 'c' channel or 'd' ditch, u the unit id,
                       a the area (m2), l the ditch centre-line length (m, null for channels) and polygons a list of
                       polygons, each a list of rings, each ring a flat list of integer steps dx, dy, dx, dy, ... in
                       millionths of a degree: the first step is from the origin o, the others from the point before; the
                       closing point is left out. tool-hydrology.js (decodeChunk) turns a chunk back into GeoJSON.
  index.json           provenance, counts, chunk list

Ditch length: the centre lines of the ditch-class stretches in each state's
<ST>_consensus_median_one_class_ditch_vs_channel_lines_model.gpkg (layer centerlines), cut to the state's own TIGER boundary as
the polygons were, then to the marsh units.

Env Chapter3:  python scripts/build_hydrology_features.py
Memory: single process; the hydrology layer is about 0.8 GB on disk and is read once.
"""
import os, sys, json, time, datetime
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, shapely

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_hydrology_data import load_units, STATES, EQ_AREA, OUT   # noqa: E402

CW = '/home/williamcoast/Desktop/Projects/Channel_Work'
HYDRO = f'{CW}/output_polygons/November2026/Hydrology/hydrology_ME_NH_MA_RI_CT.gpkg'
LINES = CW + '/output_polygons/November2026/{st}/Channel_and_Ditches/{st}_consensus_median_one_class_ditch_vs_channel_lines_model.gpkg'
TIGER = '/home/williamcoast/Desktop/Projects/PoolPaper_Analyses_June2026/Results/tiger_state/tl_2023_us_state.shp'
DEST = os.path.join(OUT, 'hydro')
MAX_VERTICES = 4000                 # larger polygons are cut in halves until every piece is below this (fast overlays)
CHANNEL_TOL_M, DITCH_TOL_M = 1.0, 0.5   # display simplification; the areas are measured before it
CELL = 0.05                         # chunk grid, degrees
T0 = time.time()


def log(msg):
    print(f'[{time.time() - T0:5.0f} s] {msg}', flush=True)


def polygons_only(g):
    if g is None or g.is_empty: return None
    if g.geom_type in ('Polygon', 'MultiPolygon'): return g
    parts = [p for p in shapely.get_parts(g) if p.geom_type in ('Polygon', 'MultiPolygon')]
    return shapely.union_all(parts) if parts else None


def subdivide(geoms, max_vertices=MAX_VERTICES):
    """Polygons cut along the middle of their longer side until none has more than max_vertices. Returns (pieces, source index)."""
    out, src = [], []
    stack = [(g, i) for i, g in enumerate(geoms)]
    while stack:
        g, i = stack.pop()
        if g is None or g.is_empty: continue
        if g.geom_type != 'Polygon':
            stack.extend((p, i) for p in shapely.get_parts(g) if p.geom_type in ('Polygon', 'MultiPolygon')); continue
        if shapely.get_num_coordinates(g) <= max_vertices:
            out.append(g); src.append(i); continue
        x0, y0, x1, y1 = g.bounds
        if x1 - x0 >= y1 - y0: a, b = shapely.box(x0, y0, (x0 + x1) / 2, y1), shapely.box((x0 + x1) / 2, y0, x1, y1)
        else: a, b = shapely.box(x0, y0, x1, (y0 + y1) / 2), shapely.box(x0, (y0 + y1) / 2, x1, y1)
        for h in (a, b):
            stack.append((shapely.intersection(g, h), i))
    return np.array(out, dtype=object), np.array(src)


def overlay(pieces, units, tree):
    """Pieces cut to the marsh units: (piece index, unit index, geometry) for every non-empty polygonal overlap."""
    pi, ui = tree.query(pieces, predicate='intersects')
    inter = shapely.intersection(pieces[pi], units[ui])
    keep = np.array([g is not None and not g.is_empty and g.geom_type in ('Polygon', 'MultiPolygon', 'GeometryCollection') for g in inter], dtype=bool)
    inter = np.array([polygons_only(g) for g in inter[keep]], dtype=object)
    ok = np.array([g is not None for g in inter], dtype=bool)
    return pi[keep][ok], ui[keep][ok], inter[ok]


def encode(geom, ox, oy):
    """A polygon or multipolygon as lists of integer steps in millionths of a degree (see the header). None when nothing is left."""
    polys = []
    for poly in (geom.geoms if geom.geom_type == 'MultiPolygon' else [geom]):
        rings = []
        for ring in [poly.exterior] + list(poly.interiors):
            xy = np.round(np.asarray(ring.coords)[:, :2] * 1e6).astype(np.int64)
            if len(xy) > 1 and (xy[0] == xy[-1]).all(): xy = xy[:-1]
            keep = np.r_[True, (np.diff(xy, axis=0) != 0).any(axis=1)]
            xy = xy[keep]
            if len(xy) < 3:
                if not rings: break                         # the outer ring collapsed: the polygon is gone
                continue                                    # a hole collapsed
            d = np.diff(np.vstack([[ox, oy], xy]), axis=0)
            rings.append(d.ravel().tolist())
        if rings: polys.append(rings)
    return polys or None


def main():
    os.makedirs(os.path.join(DEST, 'chunks'), exist_ok=True)
    for old in os.listdir(os.path.join(DEST, 'chunks')): os.remove(os.path.join(DEST, 'chunks', old))
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    log('reading marsh units ...')
    um, _ = load_units()
    U = np.asarray(shapely.make_valid(um.geometry.values), dtype=object)
    uid = um.uid.values.astype(int)
    utree = shapely.STRtree(U)
    cen = gpd.GeoSeries(shapely.point_on_surface(U), crs=EQ_AREA).to_crs(4326)
    chunk_of = np.array([f'{int(np.floor((p.x + 74.0) / CELL))}_{int(np.floor((p.y - 40.9) / CELL))}' for p in cen.values])

    log('reading the hydrology layer ...')
    h = pyogrio.read_dataframe(HYDRO, columns=['class']).to_crs(EQ_AREA)
    G = np.asarray(shapely.make_valid(h.geometry.values), dtype=object); cls = h['class'].values
    del h
    stats = np.zeros((len(U), 5))                           # pool, connected pool, channel, ditch (m2), ditch length (m)
    col = {'pool': 0, 'connected pool': 1, 'channel': 2, 'ditch': 3}
    shapes = {}                                             # (unit index, 'c' | 'd') -> geometry in the unit
    for c in ('pool', 'connected pool', 'channel', 'ditch'):
        pieces, _ = subdivide(G[cls == c])
        pi, ui, inter = overlay(pieces, U, utree)
        area = shapely.area(inter)
        np.add.at(stats[:, col[c]], ui, area)
        log(f'{c}: {int((cls == c).sum()):,} features, {len(pieces):,} pieces, {len(inter):,} overlaps with marsh units, '
            f'{area.sum() / 1e4:,.1f} ha inside units of {shapely.area(G[cls == c]).sum() / 1e4:,.1f} ha')
        if c in ('channel', 'ditch'):
            order = np.argsort(ui, kind='stable'); ui_s, inter_s = ui[order], inter[order]
            starts = np.r_[0, np.flatnonzero(np.diff(ui_s)) + 1, len(ui_s)]
            for k in range(len(starts) - 1):
                g = polygons_only(shapely.union_all(inter_s[starts[k]:starts[k + 1]]))
                if g is not None: shapes[(int(ui_s[starts[k]]), c[0])] = g
    del G

    log('ditch centre lines ...')
    tiger = pyogrio.read_dataframe(TIGER, columns=['STUSPS'])
    for st in STATES:
        ln = pyogrio.read_dataframe(LINES.format(st=st), layer='centerlines', columns=['class'], where="class = 'ditch'")
        sp = tiger[tiger.STUSPS == st].to_crs(ln.crs).geometry.values[0]; shapely.prepare(sp)
        L = np.asarray(ln.geometry.values, dtype=object)
        inside = shapely.contains(sp, L); rest = np.flatnonzero(~inside)
        L[rest] = shapely.intersection(L[rest], sp)
        L = L[~shapely.is_empty(L)]
        Ust = gpd.GeoSeries(U, crs=EQ_AREA).to_crs(ln.crs).values           # lengths are measured in the file's UTM zone
        Ust = np.asarray(shapely.make_valid(Ust), dtype=object)
        li, ui = shapely.STRtree(Ust).query(L, predicate='intersects')
        length = shapely.length(shapely.intersection(L[li], Ust[ui]))
        np.add.at(stats[:, 4], ui, length)
        log(f'  {st}: ditch centre line {shapely.length(L).sum() / 1e3:,.0f} km in the state, {length.sum() / 1e3:,.0f} km inside marsh units')

    log('writing ...')
    rows = []
    for (u, k), g in shapes.items():
        rows.append((u, k, g))
    sh = gpd.GeoDataFrame({'ui': [r[0] for r in rows], 'k': [r[1] for r in rows]}, geometry=[r[2] for r in rows], crs=EQ_AREA)
    sh['a'] = sh.geometry.area.round(1)
    tol = np.where(sh.k.values == 'c', CHANNEL_TOL_M, DITCH_TOL_M)
    simple = shapely.simplify(sh.geometry.values, tol, preserve_topology=True)
    simple = shapely.make_valid(simple)
    lost = shapely.is_empty(simple)
    simple[lost] = sh.geometry.values[lost]
    sh = sh.set_geometry(gpd.GeoSeries(simple, crs=EQ_AREA).to_crs(4326).values)
    sh['u'] = uid[sh.ui.values]; sh['chunk'] = chunk_of[sh.ui.values]
    sh['l'] = np.where(sh.k.values == 'd', np.round(stats[sh.ui.values, 4], 1), np.nan)
    chunks, has_shape, total_bytes = {}, {}, 0
    for cid, g in sh.groupby('chunk'):
        path = os.path.join(DEST, 'chunks', f'{cid}.json')
        x0, y0, x1, y1 = g.total_bounds
        ox, oy = int(round(x0 * 1e6)), int(round(y0 * 1e6)); feats = []
        for k, u, a_, l_, geom in zip(g.k.values, g.u.values, g.a.values, g.l.values, g.geometry.values):
            polys = encode(geom, ox, oy)
            if polys is None: continue
            feats.append([k, int(u), float(a_), float(l_) if np.isfinite(l_) else None, polys]); has_shape[int(u)] = cid
        json.dump({'o': [ox, oy], 'f': feats}, open(path, 'w'), separators=(',', ':'))
        size = os.path.getsize(path); total_bytes += size
        chunks[cid] = {'n': len(feats), 'bytes': size, 'bbox': [round(float(v), 5) for v in (x0, y0, x1, y1)]}
    units = {}
    for i in np.flatnonzero(stats.sum(axis=1) > 0):
        units[int(uid[i])] = [round(float(stats[i, 0]), 1), round(float(stats[i, 1]), 1), round(float(stats[i, 2]), 1), round(float(stats[i, 3]), 1), round(float(stats[i, 4]), 1), has_shape.get(int(uid[i]))]
    json.dump({'generated': now, 'fields': ['pool_m2', 'connected_pool_m2', 'channel_m2', 'ditch_m2', 'ditch_m', 'chunk'], 'units': units},
              open(os.path.join(DEST, 'unit_stats.json'), 'w'), separators=(',', ':'))
    by_state = {}
    for st in STATES:
        m = um.state.values == st
        by_state[st] = {'units': int(m.sum()), 'unit_ha': round(float(um.a.values[m].sum() / 1e4), 1), 'pool_ha': round(float(stats[m, 0].sum() / 1e4), 1), 'connected_pool_ha': round(float(stats[m, 1].sum() / 1e4), 1),
                        'channel_ha': round(float(stats[m, 2].sum() / 1e4), 1), 'ditch_ha': round(float(stats[m, 3].sum() / 1e4), 1), 'ditch_km': round(float(stats[m, 4].sum() / 1e3), 1)}
        log(f'  {st}: {by_state[st]}')
    json.dump({'generated': now, 'source': os.path.basename(HYDRO), 'rules': 'connected pool = pool within 1 m of a channel or ditch; stand-alone channel or ditch pieces under 5 m2 left out; everything cut to the marsh units',
               'channel_simplify_m': CHANNEL_TOL_M, 'ditch_simplify_m': DITCH_TOL_M, 'coordinate_unit': 'millionths of a degree, integer steps', 'cell_degrees': CELL, 'states': by_state, 'chunks': chunks},
              open(os.path.join(DEST, 'index.json'), 'w'), indent=1)
    log(f'{len(sh):,} unit shapes in {len(chunks)} chunk files, {total_bytes / 1e6:.1f} MB; largest {max(c["bytes"] for c in chunks.values()) / 1e6:.1f} MB; unit_stats.json {os.path.getsize(os.path.join(DEST, "unit_stats.json")) / 1e6:.2f} MB')


if __name__ == '__main__':
    main()
