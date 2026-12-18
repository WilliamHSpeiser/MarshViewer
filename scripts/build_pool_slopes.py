#!/usr/bin/env python3
"""Landsat MNDWI trend fields of the MarshViewer pools (v2: data/pools, v4: data/pools_v4) from the MarshViewer Landsat pixel cube,
with the method of the MassMarsh Pool Viewer (enviroviewer-site/scripts/fill_pool_series_from_cube.py, function series_for, and
recompute_pool_slopes.py), generalised from UTM zone 19 to every zone of the cube (18, 19, 20). Writes, per pool, px (the cube pixels
of its series) and the ten trend fields into the pool files, so the pop-up chart the browser rebuilds from px, the plotted trend
and the map colour all agree (William, 2026-12-17: v2 is recomputed from the new cube like v4).

Pixels of a pool (px), for each zone z of the cube in ascending order:
  - the FULL-RESOLUTION pool polygon (v2: ne_flagship_2of3_8state_bldgfiltered.gpkg, the source of data/pools, pid from
    pool_state_geo_2026-10-20.csv; v4: the v4 GeoPackage, pid = fid; never the simplified display polygons) is projected to
    EPSG:326z (an invalid polygon is repaired with buffer(0) there, as build_hydrology_data.py does in EPSG:5070);
  - candidates: the 30 m pixel centres of zone z's tile grid (E = 30 i + 15, N = 30 j + 15) strictly inside the polygon (shapely
    contains: a centre on the boundary or in a hole does not count), visited with E ascending, then N ascending (series_for's loops);
  - if there are candidates, the zone contributes those stored in the cube (block listed in cube_index.json and the pixel in that
    block's pixel list), in that order; none, if none is stored (as series_for, which has no fallback in that case);
  - if there is none (a pool smaller than a pixel), the zone contributes the stored pixel nearest the polygon's area centroid in the
    5 x 5 window around the centroid's pixel: smallest |drow| + |dcol|, ties to the first found scanning drow -2..2 (outer loop) and
    dcol -2..2 (inner), in the centroid's own tile only; nothing if no pixel of the window is stored;
  - px = the zones' pixels one after the other, zone 18 first. Entry [zone, xi, yi, row, col]: tile z<zone>_x<xi>_y<yi> (lower-left
    corner xi*30000, yi*30000 in EPSG:326<zone>, 1000 x 1000 pixels, row 0 at the north edge), block file pixel_cube/<tile>/
    <row//8>_<col//8>.bin. [] = no stored pixel in any zone (no series); null = not computed (a tile it needs is not built yet).
  Each Landsat path_row lives in one zone only, so the zones of one place hold different scenes (Connecticut: paths 13/14 in zone 18,
  paths 11/12 in zone 19; eastern Maine: path 9 in zone 20), and the union over zones reproduces the v2 use of every path_row.

Series (what the pop-up must rebuild from px): for each px entry in order, and each scene k of its block in header order, skip the
value if it is nodata (-32768) or days[k] < 366 (before 1985-01-01); otherwise accumulate by day: sum += value / 10000 (float64,
added in exactly this order), count += 1, and the platform of the day is plat[k] of the first value accumulated for it. Row =
[day, round(sum / count, 4), platform] (Python round: the float rounded to 4 decimals as written in decimal, ties to even), rows in
ascending day order. A pool with no row has no series.

Trend fields (recompute_pool_slopes.py; its ols() is copied verbatim below): x = 1984 + day / 365.25, y = the 4-decimal value,
summer = June-August by the UTC month of 1984-01-01 + day. Ordinary least squares slope (MNDWI per year), t = slope / standard error,
n = number of rows; sl and t are null below 14 rows. sl = round(slope, 6), t = round(t, 3), sig = 1 if |t| >= 2 (on the rounded t)
else 0, tr = 'wetter' if sl > 0, 'drier' otherwise, 'no data' when sl is null. sl, t, sig, n, tr from the summer rows; sly, ty, sigy,
ny, try from all rows. No row in a season: null, null, 0, 0, 'no data'.

Incremental and resumable: the results are kept per pool in WORK/<version>.pkl with a hash of the pool polygon and the build stamp of
every cube tile the pool can draw pixels from (the tiles of its candidate pixels, or its centroid's tile, in every zone). A rerun
recomputes only pools whose polygon or tiles changed, the cache is saved every few minutes, and a file WORK/STOP ends the run after the
current batch. A tile of the cube builder's tile list (tiles.csv) that is not in cube_index.json is pending: not built yet, or failed
(the builder leaves a failed tile out of the index, writes cube_meta.json anyway and retries it when rerun). A pool that needs a
pending tile is pending; the run refuses to write unless --allow-incomplete is given, and then writes px null and empty trend fields
for pending pools (the index.json "slopes" block says how many). The final pass needs the complete cube: cube_meta.json present, no
pending tile and at least --expect-tiles (default 88, the marshviewer profile) built tiles.

Outputs: the pool files in place (data/pools/<ST>.geojson.gz, data/pools_v4/<ST>.geojson.gz; other properties and geometry untouched),
a "slopes" block in their index.json, and the slope source text in data/meta.json.

Env Chapter3:  python scripts/build_pool_slopes.py --version v2|v4 [--cube DIR] [--zones 18,19,20] [--allow-incomplete]
               [--expect-tiles 88] [--work DIR] [--tiles-csv PATH] [--dry-run]
Memory and time: single process; the cube blocks are read from the local disk through a byte-limited cache (--cache-gb, default 2).
Measured 2026-12-17 on the complete local cube: from scratch v2 13 s (1.1 GB peak), v4 43 s (3.1 GB peak); a rerun with nothing
changed 6 s and 23 s.
Checks (scratch scripts of 2026-12-17): on the published Massachusetts cube restricted to zone 19, the series of 200 random cube-only
v2 pools equal series_for exactly and the fields equal recompute_pool_slopes; on the complete cube, px of 1,875 v2 and 2,347 v4 pools
equal an independent zone-wise copy of series_for, and the series rebuilt from the stored px give the stored fields and, fitted as
core.js does, the stored sl.
"""
import os, sys, json, gzip, time, struct, pickle, hashlib, argparse, datetime
from collections import OrderedDict
import numpy as np, pandas as pd, pyogrio, shapely, psutil

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_hydrology_data import FLAGSHIP, STATE_GEO, OUT                       # noqa: E402

CUBE = os.environ.get('MM_MV_CUBE', '/mnt/fastdata/pixel_cube_marshviewer')
TILES_CSV = '/mnt/marshdata/projects/massmarsh_rs/data/satellite/landsat/tiles/tiles.csv'   # the tiles the cube builder chooses from
WORK = os.path.expanduser('~/.cache/marshviewer/pool_slopes')
RES, TILE, BLOCK = 30, 30000, 8                # cube grid (build_pixel_cube.py): 30 m pixels, 30 km tiles, 8 x 8 pixel blocks
FIRST_DAY = 366                                # 1985-01-01 (series_for drops day < 366)
EPOCH = datetime.date(1984, 1, 1); MIN_N = 14  # recompute_pool_slopes.py
VERSIONS = {'v2': dict(dir='pools', ext='.geojson.gz'), 'v4': dict(dir='pools_v4', ext='.geojson.gz')}
FIELDS = {'summer': ('sl', 't', 'sig', 'n', 'tr'), 'all': ('sly', 'ty', 'sigy', 'ny', 'try')}
EMPTY = {'sl': None, 't': None, 'sig': 0, 'n': 0, 'tr': 'no data', 'sly': None, 'ty': None, 'sigy': 0, 'ny': 0, 'try': 'no data'}
ORDER = ['pid', 'st', 'a', 'sl', 't', 'sig', 'n', 'tr', 'sly', 'ty', 'sigy', 'ny', 'try', 'u', 'c', 'px']
METHOD = ('Landsat 5-9 MNDWI per day, mean over the pool\'s cube pixels (pixel centres inside the full-resolution polygon, else the stored '
          'pixel nearest its centroid within 2 pixels; every UTM zone of the cube), from 1985; least-squares slope per year of the summer '
          '(June-August) values, at least 14 scenes (sl, t, sig, n, tr), and of all values (sly, ty, sigy, ny, try): the MassMarsh Pool '
          'Viewer method (fill_pool_series_from_cube.py, recompute_pool_slopes.py)')
T0 = time.time()


def log(msg):
    print(f'[{time.time() - T0:6.0f} s] {msg}', flush=True)


# ----------------------------------------------------------------------------------------------------------------------------------
# recompute_pool_slopes.py, copied verbatim (lines 29-35, 38-44): the stored fields must equal what that script writes
def ols(df, ycol):
    d = df[np.isfinite(df[ycol])]; g = d.groupby('pid'); y = d[ycol]
    n = g.size(); sx = g.year.sum(); sy = y.groupby(d.pid).sum(); sxx = (d.year ** 2).groupby(d.pid).sum(); sxy = (d.year * y).groupby(d.pid).sum(); syy = (y ** 2).groupby(d.pid).sum()
    den = n * sxx - sx ** 2; slope = (n * sxy - sx * sy) / den; intercept = (sy - slope * sx) / n; ssres = syy - intercept * sy - slope * sxy
    se = np.sqrt(np.maximum(ssres, 0) / (n - 2).clip(lower=1) / (den / n)); t = slope / se
    out = pd.DataFrame({'sl': slope, 't': t, 'n': n}); out.loc[(n < MIN_N) | ~np.isfinite(out.sl), ['sl', 't']] = np.nan
    return out


def stats(d, ycol, summer):
    s = ols(d[(d.month >= 6) & (d.month <= 8)] if summer else d, ycol)
    return s
# ----------------------------------------------------------------------------------------------------------------------------------


def trend_fields(series):
    """{key: {sl, t, sig, n, tr, sly, ty, sigy, ny, try}} for {key: (days int64 array, values float64 array)}, exactly as
    recompute_pool_slopes.py: the rows go into one DataFrame like its load_shards() (pid, day, v, rel; a pool's rows in day order)."""
    keys = list(series)
    out = {k: dict(EMPTY) for k in keys}
    have = [k for k in keys if series[k] is not None and len(series[k][0])]
    if not have:
        return out
    ids = np.arange(len(have), dtype=np.int64)
    lens = np.array([len(series[k][0]) for k in have])
    d = pd.DataFrame({'pid': np.repeat(ids, lens), 'day': np.concatenate([np.asarray(series[k][0], dtype=np.int64) for k in have]),
                      'v': np.concatenate([np.asarray(series[k][1], dtype=np.float64) for k in have]), 'rel': np.nan})
    dt = pd.to_datetime(EPOCH) + pd.to_timedelta(d.day, unit='D'); d['year'] = 1984 + d.day / 365.25; d['month'] = dt.dt.month   # load_shards
    ls = d
    tabs = {'summer': stats(ls[ls.year >= 1985], 'v', True), 'all': stats(ls[ls.year >= 1985], 'v', False)}
    for key, (fsl, ft_, fsig, fn, ftr) in FIELDS.items():
        tab = tabs[key]
        for i, r in zip(tab.index.values, tab.itertuples(index=False)):
            sl = None if not np.isfinite(r.sl) else round(float(r.sl), 6); t = None if not np.isfinite(r.t) else round(float(r.t), 3)
            out[have[int(i)]].update({fsl: sl, ft_: t, fsig: (1 if t is not None and abs(t) >= 2 else 0), fn: int(r.n),
                                      ftr: ('no data' if sl is None else ('wetter' if sl > 0 else 'drier'))})
    return out


class Block:
    __slots__ = ('lookup', 'days', 'plat', 'mndwi', 'nodata', 'scale', 'nbytes')

    def __init__(self, buf):
        hl = struct.unpack('<I', buf[:4])[0]; hdr = json.loads(buf[4:4 + hl].decode())
        arr = np.frombuffer(buf[4 + hl:], dtype='<i2').reshape(len(hdr['bands']), len(hdr['pixels']), len(hdr['days']))
        self.lookup = {(r, c): i for i, (r, c) in enumerate(hdr['pixels'])}
        self.days = np.asarray(hdr['days'], dtype=np.int64); self.plat = np.asarray(hdr['plat'], dtype=np.int64)
        self.mndwi = arr[hdr['bands'].index('mndwi')]; self.nodata = hdr['nodata']; self.scale = hdr['scale']; self.nbytes = len(buf)


class Cube:
    """Read access to a pixel cube (build_pixel_cube.py layout) with a byte-limited block cache."""

    def __init__(self, root, zones=None, cache_gb=2.0):
        self.root = root
        self.index = json.load(open(os.path.join(root, 'cube_index.json')))
        mp = os.path.join(root, 'cube_meta.json')
        self.meta = json.load(open(mp)) if os.path.exists(mp) else None
        self.blocks = {t: set(map(tuple, v.get('blocks', []))) for t, v in self.index.items()}
        have = sorted({zone_of(t) for t in self.index})
        self.zones = [z for z in have if not zones or z in zones]
        self.cache = OrderedDict(); self.bytes = 0; self.limit = cache_gb * 1e9; self.reads = 0

    def block(self, tile, by, bx):
        """(tile, by, bx) -> Block, or None when the block is not listed or its file is missing (series_for's read_block)."""
        key = (tile, by, bx)
        b = self.cache.get(key, False)
        if b is not False:
            self.cache.move_to_end(key); return b
        b = None
        if (by, bx) in self.blocks.get(tile, ()):
            p = os.path.join(self.root, tile, f'{by}_{bx}.bin')
            if os.path.exists(p):
                with open(p, 'rb') as f: b = Block(f.read())
                self.reads += 1; self.bytes += b.nbytes
        self.cache[key] = b
        while self.bytes > self.limit and len(self.cache) > 1:
            _, old = self.cache.popitem(last=False)
            if old is not None: self.bytes -= old.nbytes
        return b


def zone_of(tile):
    return int(tile[1:tile.index('_')])


def tile_id(z, xi, yi):
    return f'z{z}_x{xi}_y{yi}'


def locate(E, N):
    """fill_pool_series_from_cube.locate without the zone: (xi, yi, row, col) of a UTM point."""
    xi, yi = int(E // TILE), int(N // TILE); col = int((E - xi * TILE) // RES); row = int(((yi + 1) * TILE - N) // RES)
    return xi, yi, row, col


def zone_candidates(geoms):
    """Pixel centres strictly inside each geometry (all in one zone's UTM CRS), in series_for's order (E ascending, then N
    ascending): (E float64, N float64, offsets) with the candidates of geometry i at offsets[i]:offsets[i + 1]."""
    geoms = np.asarray(geoms, dtype=object)
    shapely.prepare(geoms)
    xs, ys, own = [], [], []
    for i, (minx, miny, maxx, maxy) in enumerate(shapely.bounds(geoms).tolist()):
        if not np.isfinite(minx):
            continue                                                     # empty geometry: no candidate
        c0 = int(minx // RES) * RES; c1 = int(maxx // RES) * RES + RES; r0 = int(miny // RES) * RES; r1 = int(maxy // RES) * RES + RES
        Es = np.arange(c0 + RES / 2, c1, RES); Ns = np.arange(r0 + RES / 2, r1, RES)
        xs.append(np.repeat(Es, len(Ns))); ys.append(np.tile(Ns, len(Es))); own.append(np.full(len(Es) * len(Ns), i, dtype=np.int64))
    if not xs:
        return np.zeros(0), np.zeros(0), np.zeros(len(geoms) + 1, dtype=np.int64)
    xs, ys, own = np.concatenate(xs), np.concatenate(ys), np.concatenate(own)
    inside = shapely.contains_xy(geoms[own], xs, ys)
    xs, ys, own = xs[inside], ys[inside], own[inside]
    offsets = np.searchsorted(own, np.arange(len(geoms) + 1))
    return xs, ys, offsets


def stored(cands, z, cube):
    """series_for's main loop, pixel choice only: the candidates (E, N) stored in the cube, as px entries."""
    out = []
    for E, N in cands:
        xi, yi, row, col = locate(E, N); t = tile_id(z, xi, yi); by, bx = row // BLOCK, col // BLOCK
        if (by, bx) not in cube.blocks.get(t, ()): continue
        blk = cube.block(t, by, bx)
        if not blk: continue
        if (row, col) not in blk.lookup: continue
        out.append((z, xi, yi, row, col))
    return out


def fallback(cx, cy, z, cube):
    """series_for's small-pool rule: the centre (E, N) of the stored pixel nearest the centroid in the 5 x 5 window, or None."""
    xi, yi, r, c = locate(cx, cy); t = tile_id(z, xi, yi); best = None
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            rr, cc = r + dr, c + dc; by, bx = rr // BLOCK, cc // BLOCK
            if (by, bx) not in cube.blocks.get(t, ()): continue
            blk = cube.block(t, by, bx)
            if blk and (rr, cc) in blk.lookup:
                d = abs(dr) + abs(dc)
                if best is None or d < best[0]: best = (d, rr, cc)
    if best is None:
        return None
    return (xi * TILE + best[2] * RES + RES / 2, (yi + 1) * TILE - best[1] * RES - RES / 2)


def zone_px(cands, cx, cy, z, cube):
    """px entries one zone contributes: the stored candidates, or (no candidate at all) the fallback pixel."""
    if len(cands):
        return stored(cands, z, cube)
    if not (np.isfinite(cx) and np.isfinite(cy)):
        return []
    p = fallback(cx, cy, z, cube)
    return stored([p], z, cube) if p is not None else []


def series_from_px(px, cube):
    """(days int64, values float64 rounded to 4 decimals, platforms int64) of the pool series, or None (no row). The per-day sums are
    sequential float64 additions in px order, then scene order (series_for's accumulation), done for all days at once."""
    D, V, PL = [], [], []
    for z, xi, yi, row, col in px:
        b = cube.block(tile_id(z, xi, yi), row // BLOCK, col // BLOCK)
        vals = b.mndwi[b.lookup[(row, col)]]
        ok = (vals != b.nodata) & (b.days >= FIRST_DAY)
        D.append(b.days[ok]); V.append(vals[ok].astype(np.float64) / b.scale); PL.append(b.plat[ok])
    if not D:
        return None
    d = np.concatenate(D)
    if not len(d):
        return None
    v = np.concatenate(V); pl = np.concatenate(PL)
    order = np.argsort(d, kind='stable')                        # same day: original (pixel, scene) order kept
    d, v, pl = d[order], v[order], pl[order]
    new = np.r_[True, d[1:] != d[:-1]]; starts = np.flatnonzero(new); gid = np.cumsum(new) - 1
    rank = np.arange(len(d)) - starts[gid]
    sums = np.zeros(len(starts))
    for k in range(int(rank.max()) + 1):                         # k-th value of every day: one addition per day per pass
        m = rank == k
        sums[gid[m]] += v[m]
    counts = np.diff(np.r_[starts, len(d)])
    means = (sums / counts).tolist()
    vals = np.array([round(x, 4) for x in means], dtype=np.float64)
    return d[starts], vals, pl[starts]


def series_rows(s):
    """The series as [[day, value, platform], ...] (the shard format of the Pool Viewer)."""
    if s is None:
        return None
    return [[int(a), float(b), int(c)] for a, b, c in zip(s[0].tolist(), s[1].tolist(), s[2].tolist())]


# ----------------------------------------------------------------------------------------------------------------------------------
def read_pool_file(path):
    if path.endswith('.gz'):
        with gzip.open(path, 'rt') as f: return json.load(f)
    return json.load(open(path))


def write_pool_file(fc, path):
    raw = json.dumps(fc, separators=(',', ':')).encode()
    tmp = path + '.tmp'
    if path.endswith('.gz'):
        with open(tmp, 'wb') as fo:
            with gzip.GzipFile(filename='', mode='wb', fileobj=fo, mtime=0, compresslevel=9) as gz: gz.write(raw)
    else:
        with open(tmp, 'wb') as fo: fo.write(raw)
    os.replace(tmp, path)
    return len(raw)


def source_pools(version, pids_wanted):
    """Full-resolution polygons of the pools: GeoSeries indexed by pid in the source CRS."""
    if version == 'v2':
        fl = pyogrio.read_dataframe(FLAGSHIP, columns=['state'])
        geo = pd.read_csv(STATE_GEO, usecols=['pool_idx'])
        assert len(fl) == len(geo), 'flagship file and state table differ in length'
        fl.index = geo.pool_idx.astype(int).values
        g = fl.geometry[fl.index.isin(pids_wanted)]
    else:
        from build_pools_v4 import V4, file_id
        idx = json.load(open(os.path.join(OUT, 'pools_v4', 'index.json')))
        src = file_id(V4)
        assert src['sha256'] == idx['source']['sha256'], ('the v4 GeoPackage changed since data/pools_v4 was built (the pids are its fids): '
                                                         'rerun build_pools_v4.py first')
        v = pyogrio.read_dataframe(V4, columns=[], fid_as_index=True)
        g = v.geometry[v.index.isin(pids_wanted)]
    missing = set(pids_wanted) - set(g.index.tolist())
    assert not missing, f'{len(missing)} pools of the pool files are missing from the source (e.g. {sorted(missing)[:5]})'
    return g


def zone_geoms(g, z):
    """The polygons in EPSG:326z, invalid ones repaired with buffer(0) (build_hydrology_data.py's repair)."""
    p = g.to_crs(32600 + z)
    bad = ~p.is_valid
    if bad.any():
        p = p.copy(); p[bad] = p[bad].buffer(0)
    return np.asarray(p.values, dtype=object), int(bad.sum())


def geom_hash(g):
    return [hashlib.blake2b(w, digest_size=8).hexdigest() for w in shapely.to_wkb(np.asarray(g.values, dtype=object))]


def cube_status(cube, tiles_csv, zones):
    """(tile -> 'built stamp' | 'empty' | 'pending' | 'absent' function, summary). The cube builder chooses its tiles from tiles.csv
    (marshviewer profile: every tile of zones 18-20; massmarsh: zone-19 tiles fed by Massachusetts path_rows) and enters each in
    cube_index.json when it is built (tiles without mask pixels at the start, with blocks []). A tile of that list missing from the
    index is pending: still to be built, or FAILED (the builder leaves a failed tile out of the index and still writes cube_meta.json
    at the end; rerunning the build retries it). A tile outside the list is absent: it never holds data."""
    built = sorted(t for t, v in cube.index.items() if 'built' in v)
    masks = {v.get('mask') for v in cube.index.values() if v.get('mask')}
    profile = (cube.meta or {}).get('profile') or ('massmarsh' if masks == {'complexes+pools'} else 'marshviewer')
    try:
        tl = pd.read_csv(tiles_csv, usecols=['tile_id', 'zone', 'sources'])
        sel = ((tl.zone == 19) & tl.sources.str.contains('MA/')) if profile == 'massmarsh' else tl.zone.isin(zones)
        pending = set(tl.tile_id[sel & tl.zone.isin(zones)]) - set(cube.index)
    except OSError as e:
        if cube.meta is None:
            raise SystemExit(f'cannot read the tile list {tiles_csv} ({e}) while the cube is still being built: mount the NAS or pass --tiles-csv')
        log(f'WARNING: tile list {tiles_csv} not readable ({e}); taking the finished cube as it is')
        pending = set()
    def status(t):
        e = cube.index.get(t)
        if e is not None: return e.get('built', 'empty')
        return 'pending' if t in pending else 'absent'
    return status, {'profile': profile, 'tiles_built': len(built), 'tiles_pending': sorted(pending), 'cube_meta': cube.meta is not None}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--version', choices=sorted(VERSIONS), required=True)
    ap.add_argument('--cube', default=CUBE); ap.add_argument('--zones', default='', help='limit to these zones, e.g. 19 (default: every zone of the cube)')
    ap.add_argument('--allow-incomplete', action='store_true', help='write a partial pass while the cube is still being built (pending pools get px null)')
    ap.add_argument('--expect-tiles', type=int, default=88, help='built tiles a complete cube must have (marshviewer profile: 88)')
    ap.add_argument('--tiles-csv', default=TILES_CSV); ap.add_argument('--work', default=WORK)
    ap.add_argument('--cache-gb', type=float, default=2.0); ap.add_argument('--dry-run', action='store_true', help='compute and report, write nothing in data/')
    A = ap.parse_args()
    V = VERSIONS[A.version]; vdir = os.path.join(OUT, V['dir'])
    zones_arg = [int(z) for z in A.zones.split(',')] if A.zones else None
    cube = Cube(A.cube, zones_arg, A.cache_gb)
    status, cst = cube_status(cube, A.tiles_csv, cube.zones)
    complete = cst['cube_meta'] and not cst['tiles_pending'] and cst['tiles_built'] >= A.expect_tiles
    log(f'cube {A.cube} ({cst["profile"]} profile): zones {cube.zones}, {cst["tiles_built"]} tiles built, {len(cst["tiles_pending"])} pending, '
        f'cube_meta.json {"present" if cst["cube_meta"] else "missing"} -> {"complete" if complete else "INCOMPLETE"}')
    if cst['cube_meta'] and cst['tiles_pending']:
        log(f'  the build has ended but these tiles are not in cube_index.json (failed; rerun the cube build to retry them): {cst["tiles_pending"]}')
    if not complete and not A.allow_incomplete:
        log(f'the cube is not complete (need cube_meta.json, no pending tile and at least {A.expect_tiles} built tiles): nothing written. '
            'Rerun when the build has finished, or pass --allow-incomplete for a partial pass.')
        sys.exit(2)

    # ---- pools: pid, state and order from the pool files, polygons from the source ----
    pidx = json.load(open(os.path.join(vdir, 'index.json')))
    files = {s: os.path.join(vdir, e['file']) for s, e in pidx['states'].items()}
    fcs = {s: read_pool_file(p) for s, p in files.items()}
    pids = np.array([int(f['properties']['pid']) for s in fcs for f in fcs[s]['features']], dtype=np.int64)
    assert len(np.unique(pids)) == len(pids), 'duplicate pids in the pool files'
    log(f'{A.version}: {len(pids):,} pools in {len(fcs)} files; reading the full-resolution polygons ...')
    g = source_pools(A.version, set(pids.tolist())).loc[pids]
    gh = geom_hash(g)
    n = len(pids)

    # ---- per zone: candidates, centroids, the tiles each pool depends on ----
    Z = {}
    deps = [set() for _ in range(n)]
    for z in cube.zones:
        G, nbad = zone_geoms(g, z)
        xs, ys, off = zone_candidates(G)
        cen = shapely.centroid(G); cx = shapely.get_x(cen).tolist(); cy = shapely.get_y(cen).tolist()
        Z[z] = (xs, ys, off, cx, cy)
        for i in range(n):
            a, b = off[i], off[i + 1]
            if b > a:
                for E, N in zip(xs[a:b].tolist(), ys[a:b].tolist()):
                    xi, yi, _, _ = locate(E, N); deps[i].add(tile_id(z, xi, yi))
            elif np.isfinite(cx[i]):
                xi, yi, _, _ = locate(cx[i], cy[i]); deps[i].add(tile_id(z, xi, yi))
        log(f'  zone {z}: {int((np.diff(off) > 0).sum()):,} pools hold pixel centres ({len(xs):,} centres), the others use the nearest pixel'
            + (f'; {nbad} invalid polygons repaired' if nbad else ''))
    sig = [tuple(sorted((t, status(t)) for t in dp)) for dp in deps]
    pending = np.array([any(s == 'pending' for _, s in sg) for sg in sig])

    # ---- incremental cache ----
    os.makedirs(A.work, exist_ok=True)
    cpath = os.path.join(A.work, f'{A.version}.pkl'); stop = os.path.join(A.work, 'STOP')
    key = {'cube': os.path.realpath(A.cube), 'zones': cube.zones}
    cache = {}
    if os.path.exists(cpath):
        c = pickle.load(open(cpath, 'rb'))
        if c.get('key') == key: cache = c['pools']
        else: log(f'  cache {cpath} is for another cube or zone list: not used')
    res = {}
    todo = []
    for i, p in enumerate(pids.tolist()):
        if pending[i]: continue
        hit = cache.get(p)
        if hit is not None and hit[0] == gh[i] and hit[1] == sig[i]: res[p] = (hit[2], hit[3])
        else: todo.append(i)
    log(f'{n:,} pools: {int(pending.sum()):,} pending (a tile not built yet), {len(res):,} unchanged since the last run, {len(todo):,} to compute')

    def save_cache():
        for i in range(n):
            p = int(pids[i])
            if p in res: cache[p] = (gh[i], sig[i], res[p][0], res[p][1])
        tmp = cpath + '.tmp'; pickle.dump({'key': key, 'pools': cache}, open(tmp, 'wb'), protocol=pickle.HIGHEST_PROTOCOL); os.replace(tmp, cpath)

    # ---- compute, tile by tile (pools sorted by the first tile they depend on) ----
    todo.sort(key=lambda i: (sig[i][0][0] if sig[i] else '', i))
    t_save = time.time(); done = 0; stopped = False; unstored = {}
    B = 2000
    for s0 in range(0, len(todo), B):
        if os.path.exists(stop):
            log('STOP file found: saving and ending'); stopped = True; break
        while psutil.virtual_memory().percent > 85:
            log(f'RAM at {psutil.virtual_memory().percent}%: waiting'); time.sleep(30)
        batch = todo[s0:s0 + B]
        pxs = {}
        for i in batch:
            px = []
            for z in cube.zones:
                xs, ys, off, cx, cy = Z[z]; a, b = off[i], off[i + 1]
                zp = zone_px(list(zip(xs[a:b].tolist(), ys[a:b].tolist())), cx[i], cy[i], z, cube)
                if (b > a) and not zp and any(s not in ('absent', 'empty') for t, s in sig[i] if zone_of(t) == z):
                    unstored[z] = unstored.get(z, 0) + 1
                px += zp
            pxs[i] = tuple(px)
        uniq = {}
        for i in batch:
            uniq.setdefault(pxs[i], None)
        ser = {k: (series_from_px(k, cube) if k else None) for k in uniq}
        flds = trend_fields({k: (None if s is None else (s[0], s[1])) for k, s in ser.items()})
        for i in batch:
            res[int(pids[i])] = ([list(q) for q in pxs[i]], flds[pxs[i]])
        done += len(batch)
        if time.time() - t_save > 180:
            save_cache(); t_save = time.time()
        log(f'  {done:,} of {len(todo):,} computed ({len(uniq):,} distinct pixel sets in the last batch; {cube.reads:,} blocks read)')
    save_cache()
    if stopped:
        log('stopped before the end: nothing written in data/ (rerun to continue)'); return

    # ---- report ----
    with_px = sum(1 for p in res if res[p][0]); no_px = sum(1 for p in res if not res[p][0])
    with_series = sum(1 for p in res if res[p][1]['ny'] > 0); with_sl = sum(1 for p in res if res[p][1]['sl'] is not None)
    nz = {}
    for p, (px, _) in res.items():
        k = len({q[0] for q in px}); nz[k] = nz.get(k, 0) + 1
    st_of = {int(f['properties']['pid']): s for s in fcs for f in fcs[s]['features']}
    by_state = {}
    for p, (px, f) in res.items():
        d = by_state.setdefault(st_of[p], {'pools': 0, 'no_pixels': 0, 'with_slope': 0, 'zones_1': 0, 'zones_2': 0, 'zones_3': 0})
        d['pools'] += 1; d['no_pixels'] += (not px); d['with_slope'] += f['sl'] is not None
        k = len({q[0] for q in px})
        if k: d[f'zones_{k}'] += 1
    for i in np.flatnonzero(pending):
        by_state.setdefault(st_of[int(pids[i])], {'pools': 0, 'no_pixels': 0, 'with_slope': 0, 'zones_1': 0, 'zones_2': 0, 'zones_3': 0})
        by_state[st_of[int(pids[i])]]['pending'] = by_state[st_of[int(pids[i])]].get('pending', 0) + 1
    log(f'computed {len(res):,} pools: {with_px:,} with pixels ({no_px:,} without any stored pixel), {with_series:,} with a series, '
        f'{with_sl:,} with a summer slope; pixels from 1/2/3 zones: {nz.get(1, 0):,}/{nz.get(2, 0):,}/{nz.get(3, 0):,}; pending {int(pending.sum()):,}; '
        f'pools holding pixel centres in a zone of built tiles but none stored there (that zone adds nothing, as in series_for), by zone: {unstored}')
    for s in sorted(by_state): log(f'  {s}: {by_state[s]}')
    if A.dry_run:
        log('dry run: nothing written in data/'); return

    # ---- write ----
    now = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    for s, fc in fcs.items():
        for f in fc['features']:
            q = f['properties']; p = int(q['pid'])
            px, fl = res.get(p, (None, EMPTY))
            new = dict(q); new.update(fl); new['px'] = px
            f['properties'] = {k: new[k] for k in ORDER if k in new}
            f['properties'].update({k: v for k, v in new.items() if k not in f['properties']})
        nb = write_pool_file(fc, files[s])
        log(f'  wrote {files[s]} ({len(fc["features"]):,} pools, {nb / 1e6:.1f} MB of GeoJSON, {os.path.getsize(files[s]) / 1e6:.1f} MB on disk)')
    pidx['slopes'] = {'generated': now, 'method': METHOD, 'cube': os.path.basename(os.path.realpath(A.cube)),   # folder name only: index.json is published
                      'cube_generated': (cube.meta or {}).get('generated'),
                      'cube_complete': bool(complete), 'zones': cube.zones, 'tiles_built': cst['tiles_built'], 'tiles_pending': cst['tiles_pending'],
                      'pools': n, 'pools_pending': int(pending.sum()), 'pools_with_pixels': with_px, 'pools_without_pixels': no_px,
                      'pools_with_series': with_series, 'pools_with_slope': with_sl, 'by_state': by_state,
                      'px': '[zone, xi, yi, row, col] per pixel in series order: tile z<zone>_x<xi>_y<yi>, block <row//8>_<col//8>; [] no pixel; null not computed'}
    json.dump(pidx, open(os.path.join(vdir, 'index.json.tmp'), 'w'), indent=1); os.replace(os.path.join(vdir, 'index.json.tmp'), os.path.join(vdir, 'index.json'))
    mp = os.path.join(OUT, 'meta.json'); meta = json.load(open(mp))
    text = METHOD + f'; cube {os.path.basename(os.path.realpath(A.cube))}' + ('' if complete else f' (INCOMPLETE: {int(pending.sum()):,} pools pending)') + f', {now}'
    block = meta if A.version == 'v2' else meta.setdefault('pools_v4', {})
    block['slopes_source'] = text
    for s, d in by_state.items():                                    # pools with a summer slope per state, as build_hydrology_data.py counts them
        block.setdefault('counts', {}).setdefault(s, {})['pools_with_slope'] = d['with_slope']
    json.dump(meta, open(mp + '.tmp', 'w'), indent=1); os.replace(mp + '.tmp', mp)
    log('done')


if __name__ == '__main__':
    main()
