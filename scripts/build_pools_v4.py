#!/usr/bin/env python3
"""Build the v4 pools of the MarshViewer Hydrology Viewer (the cleaned consensus pool layer of 2026-12-17) and their areas per
marsh unit.

Source: HistoricalImagesVSSatelliteSlopes/data/water_model/pool_layers_v4_r50_w1024/consensus_anchor_ge1000m2/
        pools_v4_consensus_ME+NH+MA+RI+CT.gpkg (layer pools, EPSG:32619, 147,525 polygons; fields state, area_m2, n_years_max,
        is_building_fp; no id field). Rows 1-137,777 are the ME+NH+MA+RI consensus run (pools_v4_consensus_ME+NH+MA+RI.gpkg, same
        fid order), rows 137,778-147,525 the Connecticut run (pools_v4_consensus_CT.gpkg fid + 137,777, reprojected from EPSG:32618).

Cleaning (William, 2026-12-17), in this order:
  1. the pools touching a building footprint (is_building_fp = 1, 22 pools) are dropped: the v4 product is is_building_fp = 0;
  2. st = geographic state: the TIGER 2023 state polygon that holds the pool centroid (EPSG:5070), the nearest state for a centroid
     outside every state polygon (the v2 rule: PoolPaper_Analyses_June2026/processing/analysis_code/state_fix_2026-10-20/
     s0_build_state_geo.py). The file's own state field is the state of the marsh location group, not the geographic state;
  3. both runs mapped the marshes around Little Narragansett Bay (Stonington CT to Westerly RI): Connecticut-run pools are kept only
     inside Connecticut and the other run's pools only outside it (1,849 dropped, no overlap between the runs is left);
  4. pools lying inside another pool are dropped (43 pools of 2-7 m2 in the filled holes of larger pools, separate polygons
     because they touch the larger pool only diagonally); afterwards no two pools overlap.
  Expected: 145,611 pools (ME 51,050, NH 15,670, MA 66,400, RI 3,508, CT 8,983); the build stops if the count differs.

Outputs (data/, served with the site; publish with scripts/publish_data.sh):
  pools_v4/<ST>.geojson.gz  the pools of geographic state ST (ME, NH, MA, RI, CT): a GeoJSON FeatureCollection compressed with gzip
                         (Massachusetts with the trend fields and px: 6.3 MB instead of 43 MB). The servers send the raw gzip bytes (marsh01: application/
                         x-gzip, no Content-Encoding), so the browser unpacks them (DecompressionStream('gzip')); a reader should
                         check for the gzip magic bytes 1f 8b and parse the bytes as plain JSON otherwise, in case a server adds
                         Content-Encoding itself. Geometry: 0.5 m simplified in EPSG:5070 (topology kept; v4 pools are drawn from
                         0.6 m NAIP pixels, so v2's 1 m would turn thousands of them into triangles), 6 decimals.
                         Properties, in this order:
                           pid  v4 pool id = the fid of the merged GeoPackage. Its own namespace: a v4 pid and a v2 pid with the same
                                number are different pools. pid <= 137,777 is the fid in pools_v4_consensus_ME+NH+MA+RI.gpkg, a larger
                                pid minus 137,777 the fid in pools_v4_consensus_CT.gpkg. A re-run of the consensus reorders the fids,
                                so index.json records the source's size and sha256 and build_pool_slopes.py refuses a changed source.
                           st   geographic state (rule 2)
                           a    area, m2: EPSG:5070 area of the full-resolution polygon rounded to 0.1 (as v2; the file's area_m2 is
                                the area in each run's own UTM zone)
                           sl, t, sig, n, tr, sly, ty, sigy, ny, try  Landsat MNDWI trend fields, written by build_pool_slopes.py
                                (null, 0 and 'no data' until it has run; see its header)
                           u    sorted ids of the marsh units the full-resolution pool polygon intersects (the units of
                                build_hydrology_data.load_units, any state), [] when it touches none (every Rhode Island pool)
                           c    1 = connected pool: Channel_Work/code/build_hydrology_layer.py rules 1-5 re-run in memory with the v4
                                pools in place of RegionalPools.gpkg (channel or ditch parts more than half inside pools are merged into
                                the pool they overlap most, other overlapping parts lose the overlap, the rest is dissolved, stand-alone
                                pieces under 5 m2 are dropped, and a pool within 1 m of a remaining channel or ditch is connected).
                                The published channels and ditches (data/hydro) are not changed.
                           px   the Landsat pixel-cube pixels behind the pool's series, written by build_pool_slopes.py (null until then)
  pools_v4/index.json    as pools/index.json: {generated, version, pool_id, source, cleaning, simplify_m, coordinate_decimals,
                         compression, states: {ST: {file, n, bbox}}}; source = {file, bytes, mtime, sha256} of the GeoPackage (file
                         name only, no workstation path: the index is published); build_pool_slopes.py adds a "slopes" block
  hydro/unit_stats_v4.json  {generated, version, fields: ["pool_m2", "connected_pool_m2"], units: {uid: [pool_m2, connected_pool_m2]}}:
                         the v4 counterpart of the pool columns of hydro/unit_stats.json (m2, EPSG:5070, 0.1): area of the v4 pools
                         (c = 0, c = 1) inside each unit, less their overlap with the published channels and ditches (the channel and
                         ditch features of hydrology_ME_NH_MA_RI_CT.gpkg that data/hydro is cut from), so pools + channels + ditches
                         (Selected Hydrology Features) never count an area twice. Units with no v4 pool area are left out.
  meta.json              gains a "pools_v4" block (counts per state)

Order of the builds: build_hydrology_data.py, build_hydrology_features.py, this script, then build_pool_slopes.py --version v2 and
--version v4 (this script writes the trend fields empty). It only reads build_hydrology_data.py and build_hydrology_features.py
(load_units, simplified, dump_geojson, subdivide, overlay) and Channel_Work/code/build_hydrology_layer.py (rules and constants).

Env Chapter3:  python scripts/build_pools_v4.py [--reuse-connected FILE.parquet]
Memory and time: single process; measured 2026-12-17: 14 minutes and 6.9 GB at the peak (units 1.5 min, connected pools 10 min: the
rules hold every channel and ditch part of the five states, as build_hydrology_layer.py does; areas per unit 2 min). Two runs gave
identical files (geometry, pid, st, a, u, c, unit areas).
--reuse-connected: read c from FILE (columns pid, c, sha256, summary) when it exists and was made from the same source and pool set,
otherwise compute it and save it there (for development; the default always computes).
"""
import os, sys, json, gzip, time, hashlib, datetime, argparse
sys.dont_write_bytecode = True        # no .pyc beside Channel_Work/code/build_hydrology_layer.py
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, shapely

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_hydrology_data import load_units, simplified, dump_geojson, EQ_AREA, OUT                     # noqa: E402
from build_hydrology_features import subdivide, overlay, HYDRO, TIGER                                  # noqa: E402

V4 = ('/home/williamcoast/Desktop/Projects/HistoricalImagesVSSatelliteSlopes/data/water_model/pool_layers_v4_r50_w1024/'
      'consensus_anchor_ge1000m2/pools_v4_consensus_ME+NH+MA+RI+CT.gpkg')
CHANNEL_CODE = '/home/williamcoast/Desktop/Projects/Channel_Work/code'          # build_hydrology_layer.py
V4_STATES = ['ME', 'NH', 'MA', 'RI', 'CT']
STATE_RULE_STATES = ['ME', 'NH', 'MA', 'RI', 'CT', 'NY', 'NJ', 'DE', 'MD', 'VA']   # s0_build_state_geo.py NS
NE_LAST_FID = 137777                  # last fid of the ME+NH+MA+RI run in the merged file
N_SOURCE = 147525
EXPECTED = {'ME': 51050, 'NH': 15670, 'MA': 66400, 'RI': 3508, 'CT': 8983}
NESTED_SHARE = 0.95                   # a pool is nested when at least this share of it lies inside another pool (all 43 are 1.000)
SIMPLIFY_M = 0.5
DEST = os.path.join(OUT, 'pools_v4')
SLOPE_FIELDS = {'sl': None, 't': None, 'sig': 0, 'n': 0, 'tr': 'no data', 'sly': None, 'ty': None, 'sigy': 0, 'ny': 0, 'try': 'no data'}
T0 = time.time()


def log(msg):
    print(f'[{time.time() - T0:5.0f} s] {msg}', flush=True)


def file_id(path):
    """File name, size, modification time and sha256 of the source (the fids are only stable while the file is unchanged). The name
    only, not the path: this goes into pools_v4/index.json, which is published with the site (as the other build scripts' *_source)."""
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for chunk in iter(lambda: f.read(1 << 22), b''): h.update(chunk)
    st = os.stat(path)
    return {'file': os.path.basename(path), 'bytes': st.st_size, 'mtime': datetime.datetime.fromtimestamp(st.st_mtime).isoformat(timespec='seconds'), 'sha256': h.hexdigest()}


def load_clean_v4():
    """The cleaned v4 pools: GeoDataFrame (EPSG:32619, index = fid) with columns st and geometry, plus the cleaning counts."""
    v = pyogrio.read_dataframe(V4, columns=['state', 'is_building_fp'], fid_as_index=True)
    assert len(v) == N_SOURCE and v.crs.to_epsg() == 32619, f'unexpected source: {len(v)} rows, {v.crs}'
    assert (v.index.values == np.arange(1, N_SOURCE + 1)).all(), 'source fids are not 1..147,525'
    counts = {'source': len(v)}
    v = v[v.is_building_fp.values == 0]
    counts['building_fp'] = N_SOURCE - len(v)
    # 2. geographic state of the centroid (EPSG:5070), as s0_build_state_geo.py: within a TIGER 2023 state, else the nearest
    tiger = pyogrio.read_dataframe(TIGER, columns=['STUSPS'])
    tiger = tiger[tiger.STUSPS.isin(STATE_RULE_STATES)].to_crs(EQ_AREA)[['STUSPS', 'geometry']].reset_index(drop=True)
    pts = gpd.GeoDataFrame(geometry=v.to_crs(EQ_AREA).geometry.centroid.values, crs=EQ_AREA)
    j = gpd.sjoin(pts, tiger, how='left', predicate='within'); j = j[~j.index.duplicated()]
    geo = j.STUSPS.values.astype(object); miss = pd.isna(geo)
    if miss.any():
        jn = gpd.sjoin_nearest(pts[miss], tiger, how='left'); jn = jn[~jn.index.duplicated()]; geo[miss] = jn.STUSPS.values
    counts['state_by_nearest'] = int(miss.sum())
    v['st'] = geo
    bad = ~np.isin(v.st.values, V4_STATES)
    assert not bad.any(), f'{int(bad.sum())} pools have a geographic state outside {V4_STATES}: {pd.Series(v.st.values[bad]).value_counts().to_dict()}'
    # 3. run ownership: the CT run owns Connecticut, the ME+NH+MA+RI run everything else
    ct_run = v.index.values > NE_LAST_FID
    own_drop = (ct_run & (v.st.values != 'CT')) | (~ct_run & (v.st.values == 'CT'))
    counts['ri_ct_duplicates'] = int(own_drop.sum())
    counts['ri_ct_duplicates_detail'] = {'ct_run_outside_ct': int((ct_run & own_drop).sum()), 'other_run_inside_ct': int((~ct_run & own_drop).sum())}
    v = v[~own_drop]
    # 4. pools inside another pool
    g = np.asarray(v.to_crs(EQ_AREA).geometry.values, dtype=object)
    a, b = shapely.STRtree(g).query(g, predicate='intersects'); m = a < b; a, b = a[m], b[m]
    ov = shapely.area(shapely.intersection(g[a], g[b])); k = ov > 0; a, b, ov = a[k], b[k], ov[k]
    ar = shapely.area(g); small = np.where(ar[a] <= ar[b], a, b); share = ov / np.minimum(ar[a], ar[b])
    nested = np.unique(small[share >= NESTED_SHARE])
    log(f'  pools overlapping another pool: {len(a)} pairs, share of the smaller pool inside the other {share.min():.3f}-{share.max():.3f}' if len(a) else '  no overlapping pools')
    counts['nested'] = int(len(nested))
    v = v.drop(index=v.index.values[nested])
    g = np.asarray(v.to_crs(EQ_AREA).geometry.values, dtype=object)
    a, b = shapely.STRtree(g).query(g, predicate='intersects'); m = a < b
    left = int((shapely.area(shapely.intersection(g[a[m]], g[b[m]])) > 0).sum())
    assert left == 0, f'{left} pool pairs still overlap after the clean-up'
    counts['pools'] = len(v)
    return v[['st', 'geometry']], counts


def connected_flags(geoms_5070):
    """c for each pool: build_hydrology_layer.main() rules 1-5 with these pools in place of RegionalPools.gpkg, in memory.
    Same code path as main(): the module's load_parts, polygons_only, dissolve and touch_groups and its constants; only the pool
    source differs (load_pools reads RegionalPools.gpkg from disk). Returns (bool array aligned with the input, summary dict)."""
    sys.path.insert(0, CHANNEL_CODE)
    import build_hydrology_layer as bhl                                    # module level: constants and functions only
    tiger = pyogrio.read_dataframe(bhl.TIGER, columns=['STUSPS'])
    tiger = tiger[tiger.STUSPS.isin(bhl.STATES)].reset_index(drop=True)
    states_work = tiger.to_crs(bhl.WORK_CRS)
    parts = pd.concat([bhl.load_parts(st, tiger.geometry.values[list(tiger.STUSPS).index(st)]) for st in bhl.STATES], ignore_index=True)
    parts = gpd.GeoDataFrame(parts, geometry='geometry', crs=bhl.WORK_CRS)
    G = np.asarray(shapely.make_valid(parts.geometry.values), dtype=object)
    cls, gstate = parts['class'].values, parts['state'].values
    del parts
    # rule 1 for the pools, as load_pools(): polygonal content, state of the inside point, pools outside the states dropped
    allp = bhl.polygons_only(shapely.make_valid(np.asarray(geoms_5070, dtype=object)))
    pts = shapely.point_on_surface(allp)
    state = np.full(len(allp), None, dtype=object)
    for st, sp in zip(states_work.STUSPS, states_work.geometry.values):
        shapely.prepare(sp); state[shapely.contains(sp, pts)] = st
    inside_states = np.array([s is not None for s in state])
    log(f'  pools {len(allp):,}, inside the states {int(inside_states.sum()):,}')
    P = np.asarray(allp[inside_states], dtype=object)

    # rule 2: which parts overlap which pools (main() lines 172-203, verbatim logic)
    gi, pi = shapely.STRtree(P).query(G, predicate='intersects')
    inter = shapely.area(shapely.intersection(G[gi], P[pi]))
    g_area = shapely.area(G)
    inside = np.bincount(gi, inter, minlength=len(G))
    share = np.divide(inside, g_area, out=np.zeros(len(G)), where=g_area > 0)
    absorbed = share > bhl.ABSORB_SHARE
    log(f'  parts that intersect a pool {len(np.unique(gi)):,}; merged whole into a pool {int(absorbed.sum()):,} ({g_area[absorbed].sum() / 1e4:.2f} ha)')
    order = np.lexsort((inter, gi))
    last = np.r_[gi[order][1:] != gi[order][:-1], True]
    best_pool = np.full(len(G), -1)
    best_pool[gi[order][last]] = pi[order][last]
    grown = {}
    for g in np.flatnonzero(absorbed):
        grown.setdefault(int(best_pool[g]), []).append(G[g])
    for p, pieces in grown.items():
        P[p] = bhl.polygons_only([shapely.union_all([P[p]] + pieces)])[0]
    pair_keep = ~absorbed[gi]
    cut = np.unique(gi[pair_keep & (inter > 0)])
    pools_of = {}
    for g, p in zip(gi[pair_keep], pi[pair_keep]):
        pools_of.setdefault(int(g), []).append(int(p))
    before = shapely.area(G[cut]).sum()
    G[cut] = bhl.polygons_only(shapely.difference(G[cut], [shapely.union_all(P[pools_of[int(g)]]) for g in cut]))
    log(f'  parts trimmed where they overlap a pool {len(cut):,} ({(before - shapely.area(G[cut]).sum()) / 1e4:.2f} ha given to pools)')
    # rule 3: dissolve what is left, by state and class
    remaining = ~absorbed & ~shapely.is_empty(G)
    W, wcls = [], []
    for st in bhl.STATES:
        for c in ('channel', 'ditch'):
            m = remaining & (gstate == st) & (cls == c)
            feats = bhl.dissolve(G[m])
            W.append(feats); wcls += [c] * len(feats)
    W, wcls = np.concatenate(W), np.array(wcls)
    del G
    # rule 4: stand-alone specks
    w_area = shapely.area(W)
    _, group = bhl.touch_groups(W)
    keep = np.bincount(group, w_area)[group] >= bhl.MIN_PIECE_M2
    W, wcls = W[keep], wcls[keep]
    # rule 5: connected pools
    wi, pj = shapely.STRtree(P).query(W, predicate='dwithin', distance=bhl.CONNECT_M)
    connected = np.zeros(len(P), bool); connected[pj] = True
    touching = np.zeros(len(P), bool); touching[pj[shapely.intersects(W[wi], P[pj])]] = True
    summary = {'pools_in_states': int(inside_states.sum()), 'parts_absorbed': int(absorbed.sum()), 'parts_trimmed': int(len(cut)),
               'channel_features': int((wcls == 'channel').sum()), 'ditch_features': int((wcls == 'ditch').sum()),
               'connected': int(connected.sum()), 'touching': int(touching.sum()), 'within_1m_not_touching': int((connected & ~touching).sum())}
    log(f'  connected pools {summary["connected"]:,} (touching {summary["touching"]:,}, within {bhl.CONNECT_M:g} m only {summary["within_1m_not_touching"]:,})')
    out = np.zeros(len(allp), bool); out[np.flatnonzero(inside_states)] = connected
    return out, summary


def unit_pool_areas(geoms_5070, c, um):
    """(units x 2) m2 of v4 pool (c = 0, c = 1) inside each marsh unit, less the overlap with the published channels and ditches."""
    U = np.asarray(shapely.make_valid(um.geometry.values), dtype=object); utree = shapely.STRtree(U)
    h = pyogrio.read_dataframe(HYDRO, columns=['class'], where="class IN ('channel', 'ditch')").to_crs(EQ_AREA)
    W = np.asarray(shapely.make_valid(h.geometry.values), dtype=object)
    del h
    P = np.asarray(shapely.make_valid(np.asarray(geoms_5070, dtype=object)), dtype=object)
    wi, pj = shapely.STRtree(P).query(W, predicate='intersects')       # tree on the small pools: each large channel is prepared once
    inter = shapely.intersection(W[wi], P[pj])
    P2 = P.copy()
    order = np.argsort(pj, kind='stable'); pj_s, inter_s = pj[order], inter[order]
    starts = np.r_[0, np.flatnonzero(np.diff(pj_s)) + 1, len(pj_s)] if len(pj_s) else np.array([0])
    for k in range(len(starts) - 1):
        j = int(pj_s[starts[k]])
        cut = shapely.union_all(inter_s[starts[k]:starts[k + 1]])
        if cut is None or cut.is_empty: continue
        d = shapely.difference(P[j], cut)
        polys = [q for q in shapely.get_parts(d) if q.geom_type in ('Polygon', 'MultiPolygon')]
        P2[j] = shapely.union_all(polys) if polys else shapely.Polygon()
    taken = shapely.area(P).sum() - shapely.area(P2).sum()
    log(f'  v4 pool area overlapping the published channels and ditches: {taken / 1e4:.2f} ha in {len(np.unique(pj)):,} pools (left out of the unit areas)')
    stats = np.zeros((len(U), 2))
    for col in (0, 1):
        pieces, _ = subdivide(P2[c == col])
        _, ui, ov = overlay(pieces, U, utree)
        np.add.at(stats[:, col], ui, shapely.area(ov))
    return stats, taken


def write_gz_geojson(gdf, path):
    """dump_geojson (the v2 writer, 6 decimals) to a temporary file, then gzip it (mtime 0: identical content, identical bytes)."""
    tmp = path + '.plain.tmp'
    n, dropped = dump_geojson(gdf, tmp, 6)
    raw = open(tmp, 'rb').read(); os.remove(tmp)
    with open(path + '.tmp', 'wb') as fo:
        with gzip.GzipFile(filename='', mode='wb', fileobj=fo, mtime=0, compresslevel=9) as gz:
            gz.write(raw)
    os.replace(path + '.tmp', path)
    return n, dropped, len(raw)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--reuse-connected', default=None, help='parquet with columns pid, c from an earlier run of the same source (development)')
    A = ap.parse_args()
    os.makedirs(DEST, exist_ok=True)
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    log('source ...')
    src = file_id(V4)
    log(f'  {src["path"]}: {src["bytes"]:,} bytes, modified {src["mtime"]}, sha256 {src["sha256"][:16]}...')
    v, counts = load_clean_v4()
    by_state = v.st.value_counts().to_dict()
    log(f'  cleaned: {counts}; by state {by_state}')
    assert by_state == EXPECTED, f'pool counts differ from the clean-up William approved (2026-12-17): {by_state} != {EXPECTED}'
    pid = v.index.values.astype(int)
    pe = v.to_crs(EQ_AREA)
    bad = ~pe.geometry.is_valid
    if bad.any():
        log(f'  repairing {int(bad.sum())} invalid pool polygons (buffer 0)'); pe.loc[bad, 'geometry'] = pe.geometry[bad].buffer(0)
    a = np.round(pe.geometry.area.values, 1)

    log('marsh units ...')
    um, _ = load_units()
    j = gpd.sjoin(gpd.GeoDataFrame({'pid': pid}, geometry=pe.geometry.values, crs=EQ_AREA), um[['uid', 'geometry']], how='inner', predicate='intersects')
    ulist = j.groupby('pid').uid.apply(lambda x: sorted(int(q) for q in x)).to_dict()
    u = [ulist.get(int(p), []) for p in pid]
    in_unit = np.array([len(q) > 0 for q in u])
    written = set()
    for s in ('ME', 'NH', 'MA', 'CT'):
        written.update(f['properties']['uid'] for f in json.load(open(os.path.join(OUT, 'units', f'{s}.geojson')))['features'])
    orphan = int(sum(1 for q in u if q and not any(x in written for x in q)))
    log(f'  pools touching a marsh unit: {int(in_unit.sum()):,} of {len(pid):,}; pools whose only units are too small to draw: {orphan}')

    c = None
    if A.reuse_connected and os.path.exists(A.reuse_connected):
        r = pd.read_parquet(A.reuse_connected)
        if len(r) and 'summary' in r.columns and (r['sha256'] == src['sha256']).all() and set(r.pid.tolist()) == set(pid.tolist()):
            c = r.set_index('pid').c.loc[pid].values.astype(int); csum = json.loads(r['summary'].iloc[0])
            log(f'connected pools read from {A.reuse_connected}: {int(c.sum()):,}')
        else:
            log(f'{A.reuse_connected} is from another source or pool set: computing')
    if c is None:
        log('connected pools (build_hydrology_layer.py rules with the v4 pools, about 10 minutes) ...')
        conn, csum = connected_flags(pe.geometry.values)
        c = conn.astype(int)
        if A.reuse_connected:
            pd.DataFrame({'pid': pid, 'c': c, 'sha256': src['sha256'], 'summary': json.dumps(csum)}).to_parquet(A.reuse_connected)

    log('v4 pool area per marsh unit ...')
    stats, taken = unit_pool_areas(pe.geometry.values, c, um)
    units = {}
    for i in np.flatnonzero(stats.sum(axis=1) > 0):
        units[int(um.uid.values[i])] = [round(float(stats[i, 0]), 1), round(float(stats[i, 1]), 1)]
    tot = {s: {'pool_ha': round(float(stats[um.state.values == s, 0].sum() / 1e4), 1), 'connected_pool_ha': round(float(stats[um.state.values == s, 1].sum() / 1e4), 1)}
           for s in ('ME', 'NH', 'MA', 'CT')}
    us_path = os.path.join(OUT, 'hydro', 'unit_stats_v4.json')
    json.dump({'generated': now, 'version': 'v4', 'fields': ['pool_m2', 'connected_pool_m2'], 'units': units,
               'rule': 'v4 pool area (c = 0, c = 1) inside each marsh unit, less its overlap with the published channels and ditches '
                       f'({os.path.basename(HYDRO)}, the features data/hydro is cut from: {taken / 1e4:.2f} ha left out), m2 in EPSG:5070',
               'states': tot}, open(us_path + '.tmp', 'w'), separators=(',', ':'))
    os.replace(us_path + '.tmp', us_path)
    log(f'  {len(units):,} units with v4 pool area; {tot}')

    log('writing pools_v4 ...')
    props = {'pid': pid, 'st': v.st.values, 'a': a}
    for k, val in SLOPE_FIELDS.items():
        props[k] = [val] * len(pid)
    props['u'] = u; props['c'] = c; props['px'] = [None] * len(pid)
    pw = gpd.GeoDataFrame(props, geometry=simplified(pe, SIMPLIFY_M).values, crs=4326)
    index = {'generated': now, 'version': 'v4',
             'pool_id': 'pid = fid of pools_v4_consensus_ME+NH+MA+RI+CT.gpkg (v4 namespace, not the v2 pid): pid <= 137777 is the fid in '
                        'pools_v4_consensus_ME+NH+MA+RI.gpkg, a larger pid minus 137777 the fid in pools_v4_consensus_CT.gpkg',
             'source': src, 'state': 'geographic state: TIGER 2023 polygon holding the pool centroid (EPSG:5070), nearest state otherwise',
             'cleaning': {'building_fp': counts['building_fp'], 'ri_ct_duplicates': counts['ri_ct_duplicates'], 'nested': counts['nested'],
                          'rule': 'drop is_building_fp = 1; Connecticut-run pools kept only in CT, the other run only outside CT; drop pools inside another pool'},
             'simplify_m': SIMPLIFY_M, 'coordinate_decimals': 6, 'compression': 'gzip', 'states': {}}
    meta_counts = {}
    for s in V4_STATES:
        g = pw[pw.st == s]
        n, dropped, raw = write_gz_geojson(g, os.path.join(DEST, f'{s}.geojson.gz'))
        assert dropped == 0, f'{dropped} {s} pools vanished after rounding'
        index['states'][s] = {'file': f'{s}.geojson.gz', 'n': n, 'bbox': [round(float(q), 5) for q in g.total_bounds]}
        ms = pw.st.values == s
        meta_counts[s] = {'pools': n, 'pools_in_a_unit': int(in_unit[ms].sum()), 'connected_pools': int(c[ms].sum())}
        log(f'  {s}: {n:,} pools, {meta_counts[s]["pools_in_a_unit"]:,} touching a unit, {meta_counts[s]["connected_pools"]:,} connected; '
            f'{raw / 1e6:.1f} MB of GeoJSON, {os.path.getsize(os.path.join(DEST, f"{s}.geojson.gz")) / 1e6:.1f} MB gzipped')
    json.dump(index, open(os.path.join(DEST, 'index.json.tmp'), 'w'), indent=1)
    os.replace(os.path.join(DEST, 'index.json.tmp'), os.path.join(DEST, 'index.json'))

    mp = os.path.join(OUT, 'meta.json'); meta = json.load(open(mp))
    meta['pools_v4'] = {'generated': now, 'source': os.path.basename(V4), 'counts': meta_counts, 'cleaning': index['cleaning'],
                        'pools_only_in_undrawn_units': orphan, 'connected': csum,
                        'connected_source': 'build_hydrology_layer.py rules 1-5 re-run with the v4 pools (in memory): c = 1 where the pool is within 1 m of a '
                                            'channel or ditch after the pools absorbed or trimmed the overlapping parts; the published channels and ditches are unchanged',
                        'unit_stats': 'hydro/unit_stats_v4.json: v4 pool areas per unit less the overlap with the published channels and ditches'}
    json.dump(meta, open(mp + '.tmp', 'w'), indent=1); os.replace(mp + '.tmp', mp)
    log(f'done: {len(pid):,} pools, {int(c.sum()):,} connected, {int(in_unit.sum()):,} touching a unit. Next: build_pool_slopes.py --version v4')


if __name__ == '__main__':
    main()
