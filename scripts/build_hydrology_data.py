#!/usr/bin/env python3
"""Build the data behind the MarshViewer Hydrology Viewer: marsh units and pools of the New England states.

States: ME, NH, MA, CT. Rhode Island is left out because no conceptual marsh units exist for it yet (2026-12-08);
Vermont has no salt marsh.

Outputs (data/, served with the site):
  units/<ST>.geojson   USGS conceptual marsh units of state ST for display and selection: 5 m simplified, 5 decimals, holes under
                       500 m2 filled and detached parts under 250 m2 dropped (never a unit's largest part). The Maine, New
                       Hampshire and Connecticut units come as tens of thousands of lidar-pixel fragments (155,200 parts for
                       8,959 Maine polygons), which no browser needs to draw. A unit is ONE feature: the vegetated and the
                       unvegetated polygon that share a FID_CMU in the Maine, New Hampshire and Connecticut files are merged
                       (Massachusetts already has one polygon per unit). Properties: uid (unit id, unique across the states),
                       st, fid (FID_CMU of the USGS file), a (area of the full merged shape, m2).
                       Pool membership (u in the pool files) is computed on the full-resolution merged units, not on these.
  units/index.json     {states: {ST: {file, n, bbox}}, citations: {ST: text}, generated}
  pools/<ST>.geojson.gz  pools whose geographic state is ST (gzip), 1 m simplified, 6 decimals. Properties: pid (pool_idx of
                       pool_state_geo_2026-10-20.csv, the id of the unfiltered pool inventory; not a row number), st, a (area_m2),
                       sl (Landsat MNDWI slope, MNDWI/yr, summer Jun-Aug scenes 1985-2026, the Pool Viewer's default colouring), t,
                       sig (0/1, |t| >= 2), n (summer scenes), u ([uid, ...]: the marsh units the pool polygon intersects, any state;
                       empty when it touches none), c (1 = connected to the tidal network: within 1 m of a mapped channel or ditch in
                       the hydrology layer of 2026-12-15, else 0).
                       sl, t, sig and n written here are the Pool Viewer's values; scripts/build_pool_slopes.py --version v2 then
                       recomputes them from the MarshViewer pixel cube (William, 2026-12-17) and adds tr, sly, ty, sigy, ny, try and
                       px (the cube pixels of each pool's series), so run it after every run of this script.
  pools/index.json     {states: {ST: {file, n, bbox}}, generated} (build_pool_slopes.py adds a "slopes" block)
  meta.json            provenance and counts (build_pools_v4.py adds a "pools_v4" block, build_pool_slopes.py the slope sources)

Sources:
  units   PoolPaper_Analyses_June2026/Results/all_marsh_units.gpkg (the conceptual marsh units assembled for the pool analysis)
  pools   PoolPaper_Analyses_June2026/FinalPoolShapes/ne_flagship_2of3_8state_bldgfiltered.gpkg (geometry, area_m2, state)
          PoolPaper_Analyses_June2026/Results/pool_state_geo_2026-10-20.csv (pool_idx per row)
  connected  Channel_Work/output_polygons/November2026/Hydrology/hydrology_ME_NH_MA_RI_CT.gpkg (class 'connected pool'), joined on
          location_id; the channel and ditch shapes and the per-unit statistics come from scripts/build_hydrology_features.py
  slopes  first the per-state pool files of the MassMarsh Pool Viewer (enviroviewer-site/data/pool-viewer/pools/<ST>.geojson, built
          by build_pool_viewer_data.py from the same inventory, fields last written by recompute_pool_slopes.py), joined on pid;
          replaced by build_pool_slopes.py --version v2 (same method, on the MarshViewer cube of every UTM zone)

Order of the builds: this script, build_hydrology_features.py, build_pools_v4.py, build_pool_slopes.py --version v2 and --version v4,
build_uvvr_unit_means.py; then scripts/publish_data.sh and a DATA_VERSION bump in massmarsh/core.js.
  citations  the "citation" field of each state's USGS release record on ScienceBase, word for word (2026-12-18; until then they were
             composed from the FGDC metadata next to each state's unit shapefile and lacked CT's "(ver. 2.0, April 2024)")

Env Chapter3:  python scripts/build_hydrology_data.py
Memory: the pool inventory is read once (about 300 MB on disk, 205,760 polygons); single process, no workers.
"""
import os, json, datetime
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, shapely

SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(SITE, 'data')
PP = '/home/williamcoast/Desktop/Projects/PoolPaper_Analyses_June2026'
UNITS = f'{PP}/Results/all_marsh_units.gpkg'
FLAGSHIP = f'{PP}/FinalPoolShapes/ne_flagship_2of3_8state_bldgfiltered.gpkg'
STATE_GEO = f'{PP}/Results/pool_state_geo_2026-10-20.csv'
HYDRO = '/home/williamcoast/Desktop/Projects/Channel_Work/output_polygons/November2026/Hydrology/hydrology_ME_NH_MA_RI_CT.gpkg'
VIEWER_POOLS = '/home/williamcoast/GEE_Scripts/WebApps/enviroviewer-site/data/pool-viewer/pools/{st}.geojson'
STATES = ['ME', 'NH', 'MA', 'CT']
SKIPPED = {'RI': 'no conceptual marsh units available', 'VT': 'no salt marsh'}
CITATIONS = {   # the "citation" field of each state's USGS release record on ScienceBase, word for word (2026-12-18; items 657b3ac7d34e952b2274ba98,
                # 6a1f36bbb66b018da518f5bb, 60f79c4dd34e9143a4ba4e04, 64c406bdd34e70357a33d413; CT is version 2.0 of April 2024)
    'ME': 'Ackerman, K.V., Defne, Z., and Ganju, N.K., 2024, Geospatial characterization of salt marshes in Maine: U.S. Geological Survey data release, https://doi.org/10.5066/P9FRGLB0.',
    'NH': 'Ackerman, K.V., Defne, Z., and Ganju, N.K., 2026, Geospatial characterization of New Hampshire salt marshes: U.S. Geological Survey data release, https://doi.org/10.5066/P1ZPM9EQ.',
    'MA': 'Ackerman, K.V., Defne, Z., and Ganju, N.K., 2021, Geospatial Characterization of Salt Marshes for Massachusetts: U.S. Geological Survey data release, https://doi.org/10.5066/P97E086F.',
    'CT': 'Ackerman, K.V., Defne, Z., and Ganju, N.K., 2023, Geospatial characterization of salt marshes in Connecticut (ver. 2.0, April 2024): U.S. Geological Survey data release, https://doi.org/10.5066/P96QND48.',
}
EQ_AREA = 5070                      # CONUS Albers, metres: areas, simplification tolerances and the pool / unit overlay
UNIT_TOL_M, UNIT_MIN_HOLE_M2, UNIT_MIN_PART_M2 = 5, 500, 250   # display units only; tested 2026-12-08: 2.5 M vertices -> 0.77 M, area -0.4 %


def clean(v):
    """JSON value of a property: numpy scalars to Python, NaN to null."""
    if isinstance(v, (list, tuple)): return [clean(x) for x in v]
    if v is None: return None
    if isinstance(v, (np.integer,)): return int(v)
    if isinstance(v, (float, np.floating)): return None if not np.isfinite(v) else float(v)
    return v


def dump_geojson_gz(gdf, path, ndigits):
    """dump_geojson to a temporary file, then gzip it (mtime 0, level 9: identical content gives identical bytes); the browser core unpacks it."""
    import gzip
    tmp = path + '.plain.tmp'; n, dropped = dump_geojson(gdf, tmp, ndigits); raw = open(tmp, 'rb').read(); os.remove(tmp)
    with open(path + '.tmp', 'wb') as fo:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fo, mtime=0, compresslevel=9) as gz: gz.write(raw)
    os.replace(path + '.tmp', path); return n, dropped


def dump_geojson(gdf, path, ndigits):
    """Compact GeoJSON with rounded coordinates; rings that collapse below 4 points after rounding are dropped."""
    def rnd_ring(ring):
        out = []
        for x, y in ring:
            p = [round(x, ndigits), round(y, ndigits)]
            if not out or out[-1] != p: out.append(p)
        if len(out) >= 2 and out[0] != out[-1]: out.append(out[0])
        return out if len(out) >= 4 else None
    def rnd_poly(rings):
        ext = rnd_ring(rings[0])
        if ext is None: return None
        return [ext] + [r for r in (rnd_ring(h) for h in rings[1:]) if r is not None]
    feats = []; dropped = 0
    props = [c for c in gdf.columns if c != 'geometry']
    for row, geom in zip(gdf[props].itertuples(index=False, name=None), gdf.geometry.values):
        gi = geom.__geo_interface__
        polys = [gi['coordinates']] if gi['type'] == 'Polygon' else list(gi['coordinates']) if gi['type'] == 'MultiPolygon' else []
        polys = [p for p in (rnd_poly(p) for p in polys) if p is not None]
        if not polys: dropped += 1; continue
        g = {'type': 'Polygon', 'coordinates': polys[0]} if len(polys) == 1 else {'type': 'MultiPolygon', 'coordinates': polys}
        feats.append({'type': 'Feature', 'properties': {k: clean(v) for k, v in zip(props, row)}, 'geometry': g})
    with open(path, 'w') as f:
        json.dump({'type': 'FeatureCollection', 'features': feats}, f, separators=(',', ':'))
    return len(feats), dropped


def slim(g, min_hole, min_part):
    """A unit without its holes under min_hole m2 and its detached parts under min_part m2 (the largest part always stays)."""
    polys = list(g.geoms) if g.geom_type == 'MultiPolygon' else [g]
    big = max(polys, key=lambda q: q.area); out = []
    for q in polys:
        if q is not big and q.area < min_part: continue
        out.append(shapely.Polygon(q.exterior, [r for r in q.interiors if shapely.Polygon(r).area >= min_hole]))
    return shapely.MultiPolygon(out) if len(out) > 1 else out[0]


def simplified(gdf_eq, tol_m):
    """Geometries simplified by tol_m in the equal-area CRS, repaired where simplification broke them, back in longitude / latitude."""
    g = gdf_eq.geometry.simplify(tol_m, preserve_topology=True)
    bad = ~g.is_valid
    if bad.any(): g[bad] = g[bad].buffer(0)
    empty = g.is_empty | g.isna()
    if empty.any(): g[empty] = gdf_eq.geometry[empty]           # keep the original shape rather than lose the feature
    return g.to_crs(4326)


def load_units():
    """The marsh units of the build's states, one row per unit id, full resolution, EPSG:5070: columns state, source_file, FID_CMU,
    uid (0..n-1, ordered by state as in STATES, then FID_CMU), a (area, m2), geometry. Also returns the number of source polygons.
    Shared with scripts/build_uvvr_unit_means.py so both builds number the units identically."""
    u = pyogrio.read_dataframe(UNITS, where="state IN ('%s')" % "','".join(STATES))
    assert set(u.state.unique()) == set(STATES), f'states in the unit file: {sorted(u.state.unique())}'
    ue = u.to_crs(EQ_AREA)
    bad = ~ue.geometry.is_valid
    if bad.any():
        print(f'  repairing {int(bad.sum())} invalid unit polygons (buffer 0)', flush=True); ue.loc[bad, 'geometry'] = ue.geometry[bad].buffer(0)
    # One unit per id (William, 2026-12-08): the unit file holds the vegetated and the unvegetated part of a Maine, New Hampshire
    # or Connecticut unit as two polygons with the same FID_CMU (Massachusetts has one polygon per unit). The parts are merged, so a
    # unit is one shape with its full area and the splits between the two parts are gone.
    key = ['state', 'source_file', 'FID_CMU']
    per_id = ue.groupby(key).size()
    assert per_id.max() <= 2, f'a unit id has {int(per_id.max())} polygons, expected a vegetated and an unvegetated part at most'
    um = ue[key + ['geometry']].dissolve(by=key, as_index=False)
    assert um.geometry.geom_type.isin(['Polygon', 'MultiPolygon']).all(), 'merging the unit parts produced a non-polygon geometry'
    um['order'] = um.state.map({s: i for i, s in enumerate(STATES)})
    um = um.sort_values(['order', 'FID_CMU'], kind='stable').reset_index(drop=True)
    um['uid'] = np.arange(len(um)); um['a'] = um.geometry.area.round(0)
    print(f'  {len(ue):,} unit polygons merged into {len(um):,} units by id: ' + ', '.join(f'{s} {int((ue.state == s).sum()):,} -> {int((um.state == s).sum()):,}' for s in STATES), flush=True)
    return um, int(len(ue))


def main():
    for sub in ('units', 'pools'): os.makedirs(os.path.join(OUT, sub), exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')

    # ---------- marsh units ----------
    print('reading marsh units ...', flush=True)
    um, n_source = load_units()
    ud = gpd.GeoDataFrame(geometry=[slim(g, UNIT_MIN_HOLE_M2, UNIT_MIN_PART_M2) for g in um.geometry.values], crs=EQ_AREA)   # display shapes
    uw = gpd.GeoDataFrame({'uid': um.uid.values, 'st': um.state.values, 'fid': um.FID_CMU.astype(int).values, 'a': um.a.values},
                          geometry=simplified(ud, UNIT_TOL_M).values, crs=4326)
    uindex = {'generated': now, 'source': os.path.basename(UNITS), 'merged': 'vegetated and unvegetated parts of a unit merged by FID_CMU', 'source_polygons': n_source, 'simplify_m': UNIT_TOL_M, 'min_hole_m2': UNIT_MIN_HOLE_M2, 'min_part_m2': UNIT_MIN_PART_M2,
              'coordinate_decimals': 5, 'skipped': SKIPPED, 'citations': CITATIONS, 'states': {}}
    written = set()
    for s in STATES:
        g = uw[uw.st == s]; path = os.path.join(OUT, 'units', f'{s}.geojson'); n, dropped = dump_geojson(g, path, 5)
        written.update(f['properties']['uid'] for f in json.load(open(path))['features'])
        b = g.total_bounds; uindex['states'][s] = {'file': f'{s}.geojson', 'n': n, 'not_drawn': dropped, 'bbox': [round(float(v), 5) for v in b]}
        print(f'  units {s}: {n:,} written' + (f', {dropped} too small to draw at 5 decimals (left out)' if dropped else ''), flush=True)
    json.dump(uindex, open(os.path.join(OUT, 'units', 'index.json'), 'w'), indent=1)

    # ---------- pools ----------
    print('reading the pool inventory ...', flush=True)
    fl = pyogrio.read_dataframe(FLAGSHIP, columns=['state', 'area_m2', 'location_id'])
    geo = pd.read_csv(STATE_GEO)
    assert len(fl) == len(geo), 'flagship file and state table differ in length'
    assert (fl.state.values == geo.state_geo.values).all(), 'the flagship file is not the relabelled (geographic state) version'
    fl['pid'] = geo.pool_idx.astype(int).values
    p = fl[fl.state.isin(STATES)].copy()
    del fl
    # slopes: the Pool Viewer's stored summer Landsat slopes, joined on pid
    rows = []
    for s in STATES:
        fc = json.load(open(VIEWER_POOLS.format(st=s)))
        for f in fc['features']:
            q = f['properties']; rows.append((q['pid'], q['st'], q['a'], q.get('sl'), q.get('t'), q.get('sig'), q.get('n')))
    sl = pd.DataFrame(rows, columns=['pid', 'st_v', 'a_v', 'sl', 't', 'sig', 'n'])
    assert not sl.pid.duplicated().any()
    p = p.merge(sl, on='pid', how='left', validate='1:1')
    assert p.st_v.notna().all(), f'{int(p.st_v.isna().sum())} inventory pools are missing from the Pool Viewer files'
    assert len(p) == len(sl), f'pool counts differ: inventory {len(p)}, Pool Viewer files {len(sl)}'
    assert (p.state.values == p.st_v.values).all(), 'state mismatch between the inventory and the Pool Viewer files'
    assert np.allclose(p.area_m2.round(1).values, p.a_v.values, atol=0.051), 'area mismatch between the inventory and the Pool Viewer files'
    # connected pools: the class of the same pool (location_id) in the five-state hydrology layer
    hy = pyogrio.read_dataframe(HYDRO, columns=['class', 'pool_id'], read_geometry=False, where="class IN ('pool', 'connected pool')")
    assert hy.pool_id.is_unique and p.location_id.is_unique
    cls = p.location_id.map(hy.set_index('pool_id')['class'])
    assert cls.notna().all(), f'{int(cls.isna().sum())} pools are missing from the hydrology layer'
    p['c'] = (cls.values == 'connected pool').astype(int)
    print(f'  connected pools: {int(p.c.sum()):,} of {len(p):,}', flush=True)
    pe = p.to_crs(EQ_AREA)
    bad = ~pe.geometry.is_valid
    if bad.any():
        print(f'  repairing {int(bad.sum())} invalid pool polygons (buffer 0)', flush=True); pe.loc[bad, 'geometry'] = pe.geometry[bad].buffer(0)
    # pool x unit overlay on the full-resolution shapes (any contact, any state)
    print('intersecting pools with marsh units ...', flush=True)
    j = gpd.sjoin(pe[['pid', 'geometry']], um[['uid', 'geometry']], how='inner', predicate='intersects')
    ulist = j.groupby('pid').uid.apply(lambda x: sorted(int(v) for v in x)).to_dict()
    p['u'] = [ulist.get(int(pid), []) for pid in p.pid.values]
    orphan = int(sum(1 for us in p.u.values if us and not any(x in written for x in us)))
    print(f'  pools whose only marsh units were too small to draw (not selectable by unit): {orphan}', flush=True)
    pw = gpd.GeoDataFrame({'pid': p.pid.astype(int).values, 'st': p.state.values, 'a': p.area_m2.round(1).values,
                           'sl': p.sl.values, 't': p.t.values, 'sig': p.sig.values, 'n': p.n.values, 'u': p.u.values, 'c': p.c.values},
                          geometry=simplified(pe, 1).values, crs=4326)
    for c in ('sig', 'n'): pw[c] = pw[c].astype('Int64').astype(object).where(pw[c].notna(), None)
    pindex = {'generated': now, 'pool_id': 'pid = pool_idx of pool_state_geo_2026-10-20.csv (id of the unfiltered pool inventory ne_pools_detailed.csv, not a row number)',
              'simplify_m': 1, 'coordinate_decimals': 6, 'states': {}}
    counts = {}
    for s in STATES:
        g = pw[pw.st == s]; n, dropped = dump_geojson_gz(g, os.path.join(OUT, 'pools', f'{s}.geojson.gz'), 6)   # gzip: marsh01 serves no compression (2026-12-17)
        b = g.total_bounds; pindex['states'][s] = {'file': f'{s}.geojson.gz', 'n': n, 'bbox': [round(float(v), 5) for v in b]}
        counts[s] = {'pools': n, 'pools_with_slope': int(g.sl.notna().sum()), 'pools_in_a_unit': int((g.u.str.len() > 0).sum()), 'connected_pools': int(g.c.sum()), 'units': uindex['states'][s]['n']}
        print(f'  pools {s}: {n:,} written, {counts[s]["pools_with_slope"]:,} with a slope, {counts[s]["pools_in_a_unit"]:,} touching a marsh unit' + (f', {dropped} dropped after rounding' if dropped else ''), flush=True)
    json.dump(pindex, open(os.path.join(OUT, 'pools', 'index.json'), 'w'), indent=1)

    meta = {'generated': now, 'states': STATES, 'skipped': SKIPPED, 'counts': counts, 'pools_only_in_undrawn_units': orphan,
            'units_source': os.path.basename(UNITS), 'pools_source': os.path.basename(FLAGSHIP), 'pool_id_source': os.path.basename(STATE_GEO),
            'slopes_source': 'MassMarsh Pool Viewer per-state pool files (build_pool_viewer_data.py, recompute_pool_slopes.py), property sl: least-squares slope of pool-mean Landsat MNDWI on June-August scenes, 1985-2026 (at least 14 scenes), MNDWI per year; interim until build_pool_slopes.py --version v2 recomputes them from the MarshViewer cube',
            'connected_source': os.path.basename(HYDRO) + ": c = 1 where the pool is within 1 m of a mapped channel or ditch (class 'connected pool')",
            'pool_unit_link': 'u = ids of the marsh units (vegetated and unvegetated parts merged by FID_CMU) a pool polygon intersects (full-resolution shapes, EPSG:5070)'}
    json.dump(meta, open(os.path.join(OUT, 'meta.json'), 'w'), indent=1)
    print('done. Next: build_hydrology_features.py, build_pools_v4.py, then build_pool_slopes.py --version v2 and --version v4 '
          '(the v2 pool files now carry the Pool Viewer slopes and no px)', flush=True)


if __name__ == '__main__':
    main()
