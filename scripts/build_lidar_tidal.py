#!/usr/bin/env python3
"""Tide levels of every marsh unit for the Z* layer of the MarshViewer LiDAR Viewer: mean sea level (MSL) and mean high water (MHW),
tidal epoch 1983-2001, the values of the pool paper (PoolPaper_Analyses_June2026).

Z* (William, 2026-12-18: "1983-2001 levels, like the pool paper") is the pool paper's z* since its sea-level switch of 2026-10-22
(processing/analysis_code/msl_switch/02_apply_msl.py, zstar_msl):
    z* = (E - MSL) / MHW
with E the ground elevation (m NAVD88), MSL mean sea level (m NAVD88) and MHW mean high water measured above local MSL (m), i.e.
z* = (E - MSL) / (MHW_NAVD88 - MSL): 0 at mean sea level, 1 at mean high water. NOAA tidal datums of the National Tidal Datum
Epoch 1983-2001 (VDatum). Every pixel takes the values of its own marsh unit (not one value per selection, not the 0-at-MLW frame
of massmarshviewer.com).

Units: the marsh units of ME, NH, MA and CT exactly as the site uses them, build_hydrology_data.load_units() (the vegetated and the
unvegetated polygon of a USGS conceptual marsh unit merged into one unit per state and FID_CMU), keyed by FID_CMU per state. The
pool paper's parent units (state_source_FID_CMU) are the same units: both come from Results/all_marsh_units.gpkg.

Values per unit
  MSL  the paper's MSL_navd as stored in Results/ne_parent_cmu_analysis.csv (identical to msl_switch/parent_msl_navd.csv). The
       paper converted 0 m NAVD88 to local MSL with NOAA VDatum at the representative point of the unit (01_make_vdatum_inputs.py,
       02_apply_msl.py; MSL_navd = minus the result); where VDatum had no data there, the median of the VDatum values of the
       unit's pools; else the inverse-distance mean (k = 8, weights 1/d^2) of every VDatum-converted pool and unit point.
  MHW  the paper's MHW (height above local MSL) as stored in the same table: VDatum mhw grids sampled at the pools
       (state_fix_2026-10-20/s2_assign_tidal_by_unit_geo.py), carried to the representative point of each unit polygon by
       inverse distance (k = 8, 1/d^2) and the median over the unit's polygons (unit_tidal_idw.py).
  Massachusetts MHW (William, 2026-12-18): the USGS mean tidal range of the unit (mu_MN_MA, Ackerman et al. 2021,
       https://doi.org/10.5066/P97E086F) replaces the paper's, keeping the paper's local tide asymmetry:
           MHW = MN_USGS x MHW_paper / MN_paper        (MN_paper = the paper's mean_tidal_range = MHW - MLW above MSL)
       MN_USGS / 2 where the paper ratio is missing; the paper's MHW, flagged by the source code, where USGS has no value
       (-9999 or no polygon). MN_USGS is the area-weighted mean over the layer's polygons that lie in the unit with their
       FID_CMU (at least half of the polygon's area inside the unit). The local mu_MN_MA.shp holds 8,333 polygons: the 6,580 of
       the USGS release (its metadata: 6,580 features, FID_CMU 0-6579) lie in their units; the other 1,753 (two appended blocks
       numbered from 0 again, rows 6,580-8,332) lie elsewhere (Plum Island, Cape Cod) and are skipped. MSL stays the paper's.
  Units missing from the paper's table, or without a value in it (none on 2026-12-18), get the same quantities computed with the
       paper's method from the same VDatum grids and pool tables:
         MSL  VDatum NAVD88 -> LMSL reproduced from the tss grids (the region whose .bnd polygon holds the point, bilinear over the
              grid nodes that have data, MSL = -tss), at the representative point of the unit dissolved in EPSG:4326 as in
              01_make_vdatum_inputs.py; else the median of the paper's VDatum values of the unit's pools
              (msl_switch/pool_msl_navd.csv); else the inverse-distance mean of the paper's VDatum-converted pool and unit points.
         MHW  inverse distance (k = 8, 1/d^2) from the paper's per-pool MHW and MLW (Results/ne_pools_detailed.csv) at the
              representative point of each unit polygon, median over the polygons (unit_tidal_idw.py).
       The same recomputation runs for every unit as a check against the stored values (qa_paper_method*.csv). On 2026-12-17 it
       gave: representative points identical for every unit; VDatum coverage identical; MSL within 0.61 mm and the same MSL source
       for every unit; MHW identical in NH, within 0.75 mm in CT and 1.1 cm in MA, but more than 1 cm off for 796 Maine units
       (max 35 cm). The stored ME, MA and CT values are reproduced exactly (every unit within 1e-6 m) by the same method from the
       paper's per-pool table of June 2026 (207,249 pools; .backups/cascade_lidar_20260618_175650 to building_filter_recascade_
       20260629_174404) and the NH values from its table of 2026-10-16: the paper's unit values were computed before the pool table
       was cut to 205,760 pools. The stored values are what the paper uses, so they are what this script writes.

Output (data/lidar/tidal/; scripts/publish_lidar.sh copies <ST>.json to the servers, never the qa_*.csv)
  <ST>.json  {"header": {...}, "units": {"<FID_CMU>": [MSL cm NAVD88, MHW cm above MSL, source code]}}, cm with 3 decimals (the
             paper's values to 0.01 mm). Source code = 10 x MHW source + MSL source; the header lists the meanings, the epoch, the
             z* definition, the inputs and the build time. The header is public (the LiDAR Viewer prints its source texts in the Z*
             legend; anyone can read the file): plain descriptions of the sources, input file NAMES, DOIs and record links only, no
             workstation paths and no internal analysis names (2026-12-18). The full input paths and the internal source notes are in
             the manifest of the run (WORK, not published). The Z* files depend only on the values (scripts/lidar_tide_values.py),
             so a run that changes the header alone leaves them up to date.
             The four files are written to <ST>.json.tmp, checked against the source values, and only then moved over the old
             files (all four or none): a failed check leaves the published tables as they were.
  QA tables next to them (not published):
  qa_gauges.csv            NOAA CO-OPS datums (epoch 1983-2001, metric: MSL and MHW in NAVD88, MHW above MSL) at Eastport, Portland,
                           Seavey Island, Fort Point, Boston, Woods Hole, New London and Bridgeport against the nearest unit, the
                           medians of the units within 2 and 5 km (any water body) and VDatum at the gauge
  qa_usgs_mn.csv           per unit: the paper's mean tidal range against the USGS mean tidal range (MA: the values used; NH, ME,
                           CT: report only, values unchanged)
  qa_usgs_mn_where.csv     the same by state and 0.05 degree cell: units compared, differences over 0.10 and 0.25 m, medians
  qa_sources.csv           units and area per state and source code; for inverse-distance MSL the distance from the unit's point to
                           the nearest VDatum-converted point
  qa_paper_method.csv      per unit: the paper's method recomputed against the stored values
  qa_paper_method_summary.csv   the same summarised per state
  Log and manifest: /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/tidal/ (build_lidar_tidal.log, build_lidar_tidal_manifest.json)

Inputs are read only. The CO-OPS datums are read from the public API (api.tidesandcurrents.noaa.gov/mdapi); if it cannot be
reached, from the copies another session saved (--coops-cache); with neither, qa_gauges.csv records the failure. --coops-offline
reads the saved copies only (no network).

Env Chapter3:  python scripts/build_lidar_tidal.py [--coops-offline]
Time and memory (2026-12-17): 229 s, most of it load_units (about 3 minutes); peak 3.7 GB; one process, no workers.
"""
import os, sys, json, time, argparse, datetime, urllib.request
import numpy as np, pandas as pd, geopandas as gpd, pyogrio, shapely, rasterio
from scipy.spatial import cKDTree

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_hydrology_data import load_units, STATES, EQ_AREA, OUT, UNITS     # the site's units, numbered as in data/units/
import lidar_tide_values as TV                                               # values checksum (the Z* signature)

PP = '/home/williamcoast/Desktop/Projects/PoolPaper_Analyses_June2026/Results'
PARENT = f'{PP}/ne_parent_cmu_analysis.csv'                  # per parent unit: MHW, MLW, mean_tidal_range (above local MSL), MSL_navd, msl_source
PARENT_MSL = f'{PP}/msl_switch/parent_msl_navd.csv'          # per parent unit: VDatum point (lon, lat), msl_direct (VDatum output), MSL_navd, msl_source
POOL_MSL = f'{PP}/msl_switch/pool_msl_navd.csv'              # per pool: parent_cmu, MSL_navd, msl_source ('vdatum' = VDatum output)
POOLS = f'{PP}/ne_pools_detailed.csv'                        # per pool: longitude, latitude, MHW, MLW (above local MSL)
VDATUM = '/media/williamcoast/ExtraSpace/SaltMarshDownloads/VDatum/grids/vdatum'
VD_REGIONS = ['NJVAmab33_8301', 'MENHMAgome23_8301', 'MDnwchb11_8301', 'VAswchb11_8301', 'MDVAechb11_8301', 'DEVAemb23_8301',
              'DEdelbay33_8301', 'RICTbis44_8301', 'NYNJhbr34_8301', 'NYgr8bay34_8301', 'NJncstemb12_8301', 'NJscstemb32_8301']   # the paper's list and order (compute_tidal_datums_local.py)
GTX_NODATA = -88.8888
TIDAL = '/home/williamcoast/Desktop/Projects/UMass_SaltMarsh/Data/Tidal_Range'
USGS_MN = {   # USGS "Mean tidal range of marsh units in <State> salt marshes"; MA is used for the values, the others for the report only
    'MA': f'{TIDAL}/mu_MN_MA/mu_MN_MA.shp',
    'NH': '/vsizip//home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/src/USGS_mean_tidal_range_NH/mu_MN_NH.zip/mu_MN_NH.shp',
    'ME': f'{TIDAL}/mu_MN_ME/mu_MN_ME.shp',
    'CT': f'{TIDAL}/mu_MN_CT/mu_MN_CT.shp',
}
USGS_DOI = {'MA': '10.5066/P97E086F', 'NH': '10.5066/P1ZPM9EQ', 'ME': '10.5066/P9FRGLB0', 'CT': '10.5066/P96QND48'}
GAUGES = [('8410140', 'Eastport'), ('8418150', 'Portland'), ('8419870', 'Seavey Island'), ('8423898', 'Fort Point'),
          ('8443970', 'Boston'), ('8447930', 'Woods Hole'), ('8461490', 'New London'), ('8467150', 'Bridgeport')]
COOPS = 'https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/'
COOPS_CACHE = '/home/williamcoast/.cache/marshviewer/lidar_groundwork/port_plan/plan_0a9e9664/fetched/coops'
WORK = '/home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/tidal'
EPOCH = '1983-2001'
K_IDW = 8

# Source codes: public texts (the tide tables' header; the LiDAR Viewer prints them in the Z* legend) and the internal notes (the run's
# manifest only). The public texts describe the sources; they name no internal file or unpublished work (2026-12-18).
MHW_SRC = {
    1: "NOAA VDatum mean high water (epoch 1983-2001) sampled at nearby pools and carried to the unit by inverse distance (k = 8)",
    2: "Massachusetts: USGS mean tidal range of the unit (mu_MN_MA, https://doi.org/10.5066/P97E086F) x the unit's VDatum ratio of mean high water to mean tidal range",
    3: "Massachusetts: USGS mean tidal range of the unit / 2 (no VDatum ratio for the unit)",
    4: "Massachusetts: NOAA VDatum mean high water as in 1, because the USGS layer has no tidal range for the unit",
    5: "NOAA VDatum mean high water of nearby pools by inverse distance (k = 8), computed for this unit with the same method",
}
MSL_SRC = {
    1: "NOAA VDatum mean sea level (NAVD88 to local MSL, epoch 1983-2001) at a point inside the unit",
    2: "median of the NOAA VDatum mean sea level at the unit's pools (no VDatum value at the unit's point)",
    3: "inverse distance (k = 8) from nearby NOAA VDatum mean sea level points (no VDatum value in the unit)",
    4: "as 1, computed for this unit with the same method",
    5: "as 2, computed for this unit with the same method",
    6: "as 3, computed for this unit with the same method",
}
MHW_SRC_INTERNAL = {
    1: "pool paper: the unit's MHW in Results/ne_parent_cmu_analysis.csv (NOAA VDatum mhw, epoch 1983-2001, sampled at the pools and carried to the unit by inverse distance)",
    2: "Massachusetts: USGS mean tidal range of the unit (mu_MN_MA) x the pool paper's MHW / mean tidal range",
    3: "Massachusetts: USGS mean tidal range of the unit / 2 (no pool paper ratio)",
    4: "Massachusetts: pool paper MHW kept because the USGS layer has no tidal range for the unit (flag)",
    5: "unit not in the pool paper table: the paper's method recomputed (inverse distance, k = 8, from the paper's per-pool VDatum MHW)",
}
MSL_SRC_INTERNAL = {
    1: "pool paper: NOAA VDatum (NAVD88 to local MSL) at the unit's representative point",
    2: "pool paper: median of the VDatum values of the unit's pools",
    3: "pool paper: inverse distance (k = 8) from the VDatum-converted pool and unit points",
    4: "as 1, recomputed with the paper's method (unit not in the pool paper table)",
    5: "as 2, recomputed with the paper's method (unit not in the pool paper table)",
    6: "as 3, recomputed with the paper's method (unit not in the pool paper table)",
}
VDATUM_RECORD = 'https://www.fisheries.noaa.gov/inport/item/39987'
MSL_CODE = {'vdatum': 1, 'pool_median': 2, 'idw': 3}

LOG = []


def log(*a):
    s = ' '.join(str(x) for x in a); print(s, flush=True); LOG.append(s)


def real_path(path):
    """The file on disk behind a GDAL path (/vsizip/<zip>/<member> -> <zip>)."""
    return path.replace('/vsizip/', '', 1).split('.zip/')[0] + '.zip' if path.startswith('/vsizip/') else path


def file_info(path):
    st = os.stat(real_path(path))
    return {'path': path, 'bytes': st.st_size, 'modified': datetime.datetime.fromtimestamp(st.st_mtime).strftime('%Y-%m-%d %H:%M')}


# ------------------------------------------------------------------------------------------------------------------- VDatum
class VDatumRegion:
    """One VDatum region: its .bnd polygon and its .gtx grids (read on first use). sample() reproduces VDatum's point conversion:
    a point is converted when it lies in the region's .bnd polygon and at least one of the four surrounding grid nodes has data;
    the value is the bilinear interpolation over the nodes that have data (weights renormalised). Checked on the paper's VDatum
    output for the parent points of ME, NH, MA and CT (tss): coverage identical, values within 0.005 mm with four nodes, within
    0.6 mm with fewer."""

    def __init__(self, name):
        self.name = name; self.dir = f'{VDATUM}/{name}'; self.grids = {}
        rings, cur = [], []
        for line in open(f'{self.dir}/{name}.bnd'):
            p = line.split()
            if len(p) < 2: continue
            if len(p) > 2 and p[2] == '1' and cur: rings.append(cur); cur = []    # flag 1 starts a polygon
            cur.append((float(p[0]), float(p[1])))
        if cur: rings.append(cur)
        polys = [shapely.make_valid(shapely.Polygon(r)) for r in rings if len(r) >= 3]
        self.bnd = shapely.union_all(polys); shapely.prepare(self.bnd)
        with rasterio.open(f'{self.dir}/{name}_tss.gtx') as src: self.bounds = src.bounds

    def grid(self, kind):
        if kind not in self.grids:
            with rasterio.open(f'{self.dir}/{self.name}_{kind}.gtx') as src:
                self.grids[kind] = (src.read(1).astype('float64'), src.transform, src.bounds.left > 180)
        return self.grids[kind]

    def covers_bbox(self, lon, lat):
        off = 360 if self.bounds.left > 180 else 0
        return not (np.nanmax(lon) + off < self.bounds.left or np.nanmin(lon) + off > self.bounds.right or
                    np.nanmax(lat) < self.bounds.bottom or np.nanmin(lat) > self.bounds.top)

    def sample(self, kind, lon, lat):
        a, t, west360 = self.grid(kind); H, W = a.shape
        x = lon + 360 if west360 else lon
        fc = (x - t.c) / t.a - 0.5; fr = (lat - t.f) / t.e - 0.5                 # node (pixel centre) coordinates
        c0 = np.floor(fc).astype(np.int64); r0 = np.floor(fr).astype(np.int64); dc = fc - c0; dr = fr - r0
        num = np.zeros(len(lon)); den = np.zeros(len(lon))
        for di, dj, w in ((0, 0, (1 - dr) * (1 - dc)), (0, 1, (1 - dr) * dc), (1, 0, dr * (1 - dc)), (1, 1, dr * dc)):
            r = r0 + di; c = c0 + dj; inside = (r >= 0) & (r < H) & (c >= 0) & (c < W)
            v = np.full(len(lon), np.nan); v[inside] = a[r[inside], c[inside]]
            ok = inside & np.isfinite(v) & (np.abs(v - GTX_NODATA) > 0.001)
            num[ok] += w[ok] * v[ok]; den[ok] += w[ok]
        inb = shapely.contains_xy(self.bnd, lon, lat)
        out = np.full(len(lon), np.nan); m = inb & (den > 0); out[m] = num[m] / den[m]
        return out


class VDatum:
    def __init__(self):
        self.regions = [VDatumRegion(r) for r in VD_REGIONS if os.path.exists(f'{VDATUM}/{r}/{r}.bnd')]
        self.used = set()

    def sample(self, kind, lon, lat):
        """Value of grid kind (tss, mhw, mlw) at the points and the region used (later regions in the paper's list win)."""
        lon = np.asarray(lon, 'float64'); lat = np.asarray(lat, 'float64')
        val = np.full(len(lon), np.nan); reg = np.full(len(lon), '', dtype=object)
        for R in self.regions:
            if not R.covers_bbox(lon, lat): continue
            v = R.sample(kind, lon, lat); ok = np.isfinite(v); val[ok] = v[ok]; reg[ok] = R.name
            if ok.any(): self.used.add(R.name)
        return val, reg

    def met(self):
        """Epoch and release dates of the regions that gave a value (their .met files)."""
        out = {}
        for R in self.regions:
            if R.name not in self.used: continue
            m = {}
            for line in open(f'{R.dir}/{R.name}.met'):
                if '=' in line: k, v = line.strip().split('=', 1); m[k] = v
            out[R.name] = {'tidal_epoch': m.get('tidal_epoch'), 'tidal_released': m.get('tidal.released_date'), 'tss_released': m.get('tss.released_date')}
        return out


def idw(anc_lon, anc_lat, anc_vals, lon, lat, k=K_IDW):
    """The paper's inverse distance (02_apply_msl.py, unit_tidal_idw.py): equirectangular metres at the anchors' mean latitude,
    k nearest anchors, weights 1 / max(d, 1 m)^2. anc_vals: (n,) or (n, m). Returns values and the distance to the nearest anchor."""
    lat0 = float(np.nanmean(anc_lat)); KX = 111320 * np.cos(np.radians(lat0)); KY = 111320
    tree = cKDTree(np.c_[anc_lon * KX, anc_lat * KY])
    d, i = tree.query(np.c_[np.asarray(lon) * KX, np.asarray(lat) * KY], k=k)
    w = 1.0 / np.maximum(d, 1.0) ** 2
    v = np.asarray(anc_vals)
    if v.ndim == 1: return (w * v[i]).sum(1) / w.sum(1), d[:, 0]
    return np.stack([(w * v[:, j][i]).sum(1) / w.sum(1) for j in range(v.shape[1])], 1), d[:, 0]


# ------------------------------------------------------------------------------------------------------------------- paper
def read_paper():
    """The paper's stored per-unit values for the build's states, indexed by parent_cmu, with its VDatum point and output."""
    cols = ['parent_cmu', 'state', 'source_file', 'FID_CMU', 'mean_tidal_range', 'MHW', 'MLW', 'MSL_navd', 'msl_source']
    p = pd.read_csv(PARENT, usecols=cols, low_memory=False)
    p = p[p.state.isin(STATES)].copy()
    assert not p.parent_cmu.duplicated().any(), 'duplicate parent_cmu in the paper table'
    for c in ['mean_tidal_range', 'MHW', 'MLW', 'MSL_navd']: p[c] = pd.to_numeric(p[c], errors='coerce')
    q = pd.read_csv(PARENT_MSL)
    q = q[q.state.isin(STATES)][['parent_cmu', 'lon', 'lat', 'msl_direct', 'msl_anchor_m', 'MSL_navd', 'msl_source']]
    p = p.merge(q, on='parent_cmu', how='left', suffixes=('', '_pm'))
    same = ((p.MSL_navd == p.MSL_navd_pm) | (p.MSL_navd.isna() & p.MSL_navd_pm.isna())) & (p.msl_source.fillna('') == p.msl_source_pm.fillna(''))
    log(f'  paper table: {len(p):,} units of {", ".join(STATES)}; MSL_navd and msl_source equal to parent_msl_navd.csv for {int(same.sum()):,}')
    assert same.all(), 'ne_parent_cmu_analysis.csv and parent_msl_navd.csv disagree'
    return p.drop(columns=['MSL_navd_pm', 'msl_source_pm']).set_index('parent_cmu')


def paper_method(vd):
    """The paper's own method recomputed for every unit of the build's states (fallback and check). Returns a frame indexed by
    parent_cmu: rp_lon, rp_lat (representative point of the unit dissolved in EPSG:4326), vd_tss_direct (VDatum reproduced at that
    point), msl_re, msl_src_re, msl_anchor_m_re, mhw_re, mlw_re, mn_re."""
    t0 = time.time()
    g = pyogrio.read_dataframe(UNITS, where="state IN (%s)" % ','.join(f"'{s}'" for s in STATES))
    g['parent_cmu'] = g.state + '_' + g.source_file + '_' + g.FID_CMU.astype(int).astype(str)
    # MSL points: representative point of the parent dissolved in EPSG:4326 (01_make_vdatum_inputs.py; load_all_cmus works in EPSG:4326)
    dis = g[['parent_cmu', 'geometry']].dissolve(by='parent_cmu')
    rp = dis.geometry.representative_point()
    out = pd.DataFrame({'rp_lon': rp.x.values, 'rp_lat': rp.y.values}, index=dis.index)
    log(f'  paper method: {len(g):,} unit polygons, {len(dis):,} dissolved units, {time.time() - t0:.0f} s')
    tss, reg = vd.sample('tss', out.rp_lon.values, out.rp_lat.values)
    out['vd_tss_direct'] = -tss; out['vd_region'] = reg
    # pools: the paper's VDatum MSL values (direct) and per-pool MHW / MLW
    pools = pd.read_csv(POOLS, usecols=['pool_idx', 'longitude', 'latitude', 'MHW', 'MLW'], low_memory=False)
    assert pools.pool_idx.is_unique
    pm = pd.read_csv(POOL_MSL, usecols=['pool_idx', 'parent_cmu', 'MSL_navd', 'msl_source'])
    pmd = pm[pm.msl_source == 'vdatum'].merge(pools[['pool_idx', 'longitude', 'latitude']], on='pool_idx', how='left')
    pool_med = pmd.groupby('parent_cmu').MSL_navd.median()
    par = pd.read_csv(PARENT_MSL, usecols=['parent_cmu', 'lon', 'lat', 'msl_direct'])     # every state: IDW anchors as in the paper
    pard = par[par.msl_direct.notna()]
    anc_lon = np.r_[pmd.longitude.values, pard.lon.values]; anc_lat = np.r_[pmd.latitude.values, pard.lat.values]
    anc_val = np.r_[pmd.MSL_navd.values, pard.msl_direct.values]
    ok = np.isfinite(anc_lon) & np.isfinite(anc_lat) & np.isfinite(anc_val)
    msl = out.vd_tss_direct.copy(); src = pd.Series(np.where(msl.notna(), 'vdatum', ''), index=out.index, dtype=object)
    v = out.index.to_series().map(pool_med); m = msl.isna() & v.notna(); msl[m] = v[m]; src[m] = 'pool_median'
    anchor = pd.Series(0.0, index=out.index)
    m = msl.isna()
    if m.any():
        val, d0 = idw(anc_lon[ok], anc_lat[ok], anc_val[ok], out.rp_lon.values[m], out.rp_lat.values[m])
        msl[m] = val; src[m] = 'idw'; anchor[m] = d0
    out['msl_re'] = msl; out['msl_src_re'] = src; out['msl_anchor_m_re'] = anchor
    # MHW / MLW: inverse distance from the per-pool values at each unit polygon's representative point, median per unit (unit_tidal_idw.py)
    pa = pools.dropna(subset=['MHW', 'MLW'])
    rpp = g.geometry.representative_point()
    vals, _ = idw(pa.longitude.values, pa.latitude.values, pa[['MHW', 'MLW']].values, rpp.x.values, rpp.y.values)
    cm = pd.DataFrame({'parent_cmu': g.parent_cmu.values, 'MHW': vals[:, 0], 'MLW': vals[:, 1]}); cm['MN'] = cm.MHW - cm.MLW
    agg = cm.groupby('parent_cmu').median()
    out['mhw_re'] = agg.MHW.reindex(out.index); out['mlw_re'] = agg.MLW.reindex(out.index); out['mn_re'] = agg.MN.reindex(out.index)
    log(f'  paper method done in {time.time() - t0:.0f} s: MSL sources {src.value_counts().to_dict()}; '
        f'{len(pmd):,} pool and {len(pard):,} unit VDatum points as anchors; per-pool MHW from {len(pa):,} pools')
    return out


# ------------------------------------------------------------------------------------------------------------------- USGS
def usgs_mn(st, units_st):
    """Area-weighted USGS mean tidal range per FID_CMU from the polygons lying in the unit with their FID_CMU (at least half of
    the polygon's area inside). units_st: the state's units (EPSG:5070) indexed by FID_CMU. Returns (per-unit frame, row counts)."""
    t = pyogrio.read_dataframe(USGS_MN[st]).to_crs(EQ_AREA)
    t['FID_CMU'] = t.FID_CMU.astype(int)
    tg = t.geometry.values.copy(); bad = ~shapely.is_valid(tg)
    if bad.any(): tg[bad] = shapely.make_valid(tg[bad])
    ug = units_st.geometry.reindex(t.FID_CMU.values).values
    has = ~pd.isna(ug); inter = np.zeros(len(t))
    inter[has] = shapely.area(shapely.intersection(tg[has], ug[has]))
    t['area'] = shapely.area(tg); t['frac_in_unit'] = np.where(t.area > 0, inter / t.area, 0)
    t['in_unit'] = t.frac_in_unit >= 0.5
    t['valid'] = t.in_unit & np.isfinite(t.MN) & (t.MN > 0)          # -9999: "greater than 25 m from a VDatum data point"
    flg = t.FLG.fillna(0).astype(int)
    t['extrap'] = (flg < 0) & ((-flg) // 10000 % 10 == 1)             # FLG -10000: tidal range extrapolated
    k = t[t.in_unit]
    kv = k[k.valid].assign(w=lambda d: d.MN * d.area)
    g = kv.groupby('FID_CMU')
    res = pd.DataFrame({'MN_usgs': g.w.sum() / g.area.sum(), 'n_valid_rows': g.size()})
    res = res.reindex(sorted(set(k.FID_CMU))).rename_axis('FID_CMU')
    res['n_rows'] = k.groupby('FID_CMU').size().reindex(res.index)
    res['FLG'] = k.groupby('FID_CMU').FLG.min().reindex(res.index)
    res['extrapolated'] = k.groupby('FID_CMU').extrap.any().reindex(res.index)
    counts = {'rows': int(len(t)), 'rows_in_their_unit': int(t.in_unit.sum()), 'rows_elsewhere_skipped': int((~t.in_unit).sum()),
              'units_with_rows': int(len(res)), 'units_with_value': int(res.MN_usgs.notna().sum()),
              'units_minus9999': int((res.MN_usgs.isna()).sum()), 'units_without_rows': int(len(units_st) - len(res)),
              'units_several_rows': int((res.n_rows > 1).sum()), 'units_extrapolated': int(res.extrapolated.fillna(False).sum()),
              'invalid_polygons_repaired': int(bad.sum())}
    restarts = (np.where(np.diff(t.FID_CMU.values) < 0)[0] + 1).tolist()
    counts['id_restarts_at_rows'] = restarts
    return res, counts


# ------------------------------------------------------------------------------------------------------------------- gauges
def fetch_json(url, cache_file, offline=False):
    if offline:                                          # --coops-offline: the saved copies only, no network
        if cache_file and os.path.exists(cache_file): return json.load(open(cache_file)), 'saved copy (offline run)'
        return None, 'failed: offline run and no saved copy'
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'marshviewer-tidal-qa/1.0'})
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r), 'api'
    except Exception as e:
        if cache_file and os.path.exists(cache_file): return json.load(open(cache_file)), f'cache ({type(e).__name__})'
        return None, f'failed: {type(e).__name__}: {e}'


def public_inputs(inputs):
    """The inputs block of the public header: file names, sizes, dates, DOIs and record links; no folder paths (the full paths stay in
    the run's manifest, which is not published)."""
    def name(fi):                                        # a member of a zip (/vsizip/<zip>/<member>) is named <zip name>/<member>; bytes = the zip's
        p = fi['path']; f = os.path.basename(real_path(p)) + '/' + os.path.basename(p) if p.startswith('/vsizip/') else os.path.basename(p)
        return {'file': f, 'bytes': fi['bytes'], 'modified': fi['modified']}
    vd = {k: v for k, v in inputs['vdatum_regions'].items() if k != 'folder'}
    return {'marsh_units': {'what': 'USGS conceptual marsh units of ME, NH, MA and CT (the units of data/units/<ST>.geojson)',
                            'dois': {st: 'https://doi.org/' + USGS_DOI[st] for st in STATES}},
            'vdatum': {'what': 'NOAA VDatum tidal datum grids (tss, mhw, mlw), tidal epoch 1983-2001', 'record': VDATUM_RECORD, 'regions': vd},
            'usgs_mean_tidal_range': {st: dict(name(fi), doi='https://doi.org/' + fi['doi'], used_for=fi['used_for'])
                                      for st, fi in inputs['usgs_mean_tidal_range'].items()}}


def gauge_table(units, vd, cache_dir, offline=False):
    """CO-OPS datums at each gauge against VDatum at the gauge and the units near it (levels in cm)."""
    tree = shapely.STRtree(units.geometry.values)
    rows = []
    for sid, name in GAUGES:
        dat, how_d = fetch_json(f'{COOPS}{sid}/datums.json?units=metric', cache_dir and f'{cache_dir}/datums_{sid}.json', offline)
        sta, how_s = fetch_json(f'{COOPS}{sid}.json', cache_dir and f'{cache_dir}/station_{sid}.json', offline)
        r = {'station': name, 'id': sid, 'datums_read_from': how_d}
        if sta and sta.get('stations'):
            s = sta['stations'][0]; r.update({'state': s.get('state'), 'lat': s.get('lat'), 'lon': s.get('lng')})
        if dat and dat.get('datums'):
            v = {x['name']: x['value'] for x in dat['datums']}
            r.update({'epoch': dat.get('epoch'), 'datum_units': dat.get('units')})
            if dat.get('units') == 'meters' and all(k in v for k in ('MSL', 'MHW', 'MLW', 'NAVD88')):
                r.update({'gauge_msl_cm_navd88': 100 * (v['MSL'] - v['NAVD88']), 'gauge_mhw_cm_navd88': 100 * (v['MHW'] - v['NAVD88']),
                          'gauge_mhw_cm_above_msl': 100 * (v['MHW'] - v['MSL']), 'gauge_mn_cm': 100 * v.get('MN', v['MHW'] - v['MLW'])})
        if r.get('lat') is None:
            rows.append(r); continue
        lon, lat = float(r['lon']), float(r['lat'])
        tss, reg = vd.sample('tss', [lon], [lat]); mhw, _ = vd.sample('mhw', [lon], [lat]); mlw, _ = vd.sample('mlw', [lon], [lat])
        r.update({'vdatum_region': reg[0], 'vdatum_msl_cm_navd88': -100 * tss[0], 'vdatum_mhw_cm_navd88': 100 * (mhw[0] - tss[0]),
                  'vdatum_mhw_cm_above_msl': 100 * mhw[0], 'vdatum_mn_cm': 100 * (mhw[0] - mlw[0])})
        pt = gpd.GeoSeries([shapely.Point(lon, lat)], crs=4326).to_crs(EQ_AREA).values[0]
        ni, nd = tree.query_nearest(pt, return_distance=True)
        u = units.iloc[ni[0]]
        r.update({'nearest_unit': f'{u.state}:{int(u.FID_CMU)}', 'nearest_km': nd[0] / 1000, 'nearest_code': int(u.code),
                  'nearest_msl_cm_navd88': u.msl_cm, 'nearest_mhw_cm_navd88': u.msl_cm + u.mhw_cm, 'nearest_mhw_cm_above_msl': u.mhw_cm,
                  'nearest_paper_mhw_cm_above_msl': u.paper_mhw_cm})
        for km in (2, 5):
            idx = tree.query(pt, predicate='dwithin', distance=km * 1000)
            s = units.iloc[idx]
            r[f'units_{km}km'] = len(s)
            if len(s):
                r.update({f'msl_cm_navd88_med_{km}km': s.msl_cm.median(), f'mhw_cm_navd88_med_{km}km': (s.msl_cm + s.mhw_cm).median(),
                          f'mhw_cm_above_msl_med_{km}km': s.mhw_cm.median(), f'mhw_cm_above_msl_min_{km}km': s.mhw_cm.min(),
                          f'mhw_cm_above_msl_max_{km}km': s.mhw_cm.max(), f'paper_mhw_cm_above_msl_med_{km}km': s.paper_mhw_cm.median()})
        for a, b, c in (('d_msl_nearest_cm', 'nearest_msl_cm_navd88', 'gauge_msl_cm_navd88'),
                        ('d_mhw_navd88_nearest_cm', 'nearest_mhw_cm_navd88', 'gauge_mhw_cm_navd88'),
                        ('d_mhw_above_msl_nearest_cm', 'nearest_mhw_cm_above_msl', 'gauge_mhw_cm_above_msl'),
                        ('d_msl_med5km_cm', 'msl_cm_navd88_med_5km', 'gauge_msl_cm_navd88'),
                        ('d_mhw_navd88_med5km_cm', 'mhw_cm_navd88_med_5km', 'gauge_mhw_cm_navd88'),
                        ('d_mhw_above_msl_med5km_cm', 'mhw_cm_above_msl_med_5km', 'gauge_mhw_cm_above_msl'),
                        ('d_vdatum_msl_cm', 'vdatum_msl_cm_navd88', 'gauge_msl_cm_navd88'),
                        ('d_vdatum_mhw_navd88_cm', 'vdatum_mhw_cm_navd88', 'gauge_mhw_cm_navd88')):
            if r.get(b) is not None and r.get(c) is not None and np.isfinite(r[b]) and np.isfinite(r[c]): r[a] = r[b] - r[c]
        rows.append(r)
    df = pd.DataFrame(rows)
    num = df.select_dtypes('number').columns.difference(['lat', 'lon', 'nearest_km'])
    df[num] = df[num].round(1); df['nearest_km'] = df.nearest_km.round(2)
    return df


# ------------------------------------------------------------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--out', default=os.path.join(OUT, 'lidar', 'tidal'))
    ap.add_argument('--work', default=WORK, help='log and manifest folder')
    ap.add_argument('--coops-cache', default=COOPS_CACHE, help='saved CO-OPS responses, used only when the API cannot be reached')
    ap.add_argument('--coops-offline', action='store_true', help='read the CO-OPS datums from --coops-cache only (no network)')
    a = ap.parse_args()
    t_start = time.time(); built = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
    os.makedirs(a.out, exist_ok=True); os.makedirs(a.work, exist_ok=True)

    log('reading marsh units (build_hydrology_data.load_units) ...')
    um, _ = load_units()
    um['FID_CMU'] = um.FID_CMU.astype(int)
    um['parent_cmu'] = um.state + '_' + um.source_file + '_' + um.FID_CMU.astype(str)
    assert not um.duplicated(['state', 'FID_CMU']).any(), 'a state has two units with one FID_CMU'
    for s in STATES:   # the ids must be those of the published unit files
        fc = json.load(open(os.path.join(OUT, 'units', f'{s}.geojson')))
        rows = um[um.state == s].set_index('uid')
        for f in fc['features']:
            p = f['properties']; assert p['uid'] in rows.index and int(rows.FID_CMU[p['uid']]) == p['fid'], f'unit {p["uid"]} of {s} does not match data/units'
    log(f'  {len(um):,} units: ' + ', '.join(f'{s} {int((um.state == s).sum()):,}' for s in STATES) + '; ids match data/units/<ST>.geojson')

    log('reading the pool paper tables ...')
    paper = read_paper()
    u = um.join(paper[['mean_tidal_range', 'MHW', 'MLW', 'MSL_navd', 'msl_source', 'lon', 'lat', 'msl_direct', 'msl_anchor_m']], on='parent_cmu')
    in_paper = u.parent_cmu.isin(paper.index)
    log(f'  units in the paper table: {int(in_paper.sum()):,} of {len(u):,}')

    log('VDatum grids and the paper method (fallback, and the check on every unit) ...')
    vd = VDatum(); log('  VDatum regions: ' + ', '.join(r.name for r in vd.regions))
    pmeth = paper_method(vd)
    u = u.join(pmeth, on='parent_cmu')

    # ---------------------------------------------------------------- values
    u['have_msl'] = have_msl = u.MSL_navd.notna() & u.msl_source.isin(MSL_CODE.keys())
    u['have_mhw'] = have_mhw = u.MHW.notna() & (u.MHW > 0) & u.mean_tidal_range.notna() & (u.mean_tidal_range > 0)
    u['msl_m'] = np.where(have_msl, u.MSL_navd, u.msl_re)
    u['msl_code'] = np.where(have_msl, u.msl_source.map(MSL_CODE), u.msl_src_re.map(MSL_CODE) + 3)
    u['mhw_paper_m'] = np.where(have_mhw, u.MHW, u.mhw_re)          # paper value (stored, or recomputed with its method)
    u['mn_paper_m'] = np.where(have_mhw, u.mean_tidal_range, u.mn_re)
    u['mhw_code'] = np.where(have_mhw, 1, 5)
    u['mhw_m'] = u.mhw_paper_m
    log('USGS mean tidal range layers ...')
    usgs, usgs_counts = {}, {}
    for st in USGS_MN:
        if not os.path.exists(real_path(USGS_MN[st])):
            log(f'  {st}: {USGS_MN[st]} not found, skipped'); continue
        res, cnt = usgs_mn(st, um[um.state == st].set_index('FID_CMU'))
        usgs[st] = res; usgs_counts[st] = cnt
        log(f'  {st}: {cnt}')
    ma = (u.state == 'MA').values
    mn_us = pd.Series(np.nan, index=u.index)
    if 'MA' in usgs:
        mn_us[ma] = u.FID_CMU[ma].map(usgs['MA'].MN_usgs).values
    else:
        log('  WARNING: no USGS MA layer; Massachusetts keeps the paper MHW (code 4)')
    ratio = u.mhw_paper_m / u.mn_paper_m
    has_us = ma & mn_us.notna().values & (mn_us > 0).values
    has_ratio = np.isfinite(ratio.values) & (ratio.values > 0)
    u.loc[has_us & has_ratio, 'mhw_m'] = (mn_us * ratio)[has_us & has_ratio]
    u.loc[has_us & ~has_ratio, 'mhw_m'] = (mn_us / 2)[has_us & ~has_ratio]
    u.loc[has_us & has_ratio, 'mhw_code'] = 2
    u.loc[has_us & ~has_ratio, 'mhw_code'] = 3
    u.loc[ma & ~has_us & (u.mhw_code == 1).values, 'mhw_code'] = 4
    u['code'] = (10 * u.mhw_code + u.msl_code).astype(int)
    assert u.msl_m.notna().all() and u.mhw_m.notna().all() and (u.mhw_m > 0).all(), 'a unit has no MSL or MHW'
    u['msl_cm'] = (100 * u.msl_m).round(3); u['mhw_cm'] = (100 * u.mhw_m).round(3); u['paper_mhw_cm'] = (100 * u.mhw_paper_m).round(3)

    # ---------------------------------------------------------------- write
    inputs = {'units': file_info(UNITS), 'paper_units_table': file_info(PARENT), 'paper_msl_table': file_info(PARENT_MSL),
              'paper_pool_msl_table': file_info(POOL_MSL), 'paper_pools_table': file_info(POOLS),
              'vdatum_regions': dict(folder=VDATUM, **vd.met()),
              'usgs_mean_tidal_range': {st: dict(file_info(USGS_MN[st]), doi=USGS_DOI[st], used_for=('MHW' if st == 'MA' else 'report only')) for st in usgs}}
    outputs = {}; staged = {}
    pub_inputs = public_inputs(inputs)
    regions = ', '.join(sorted(inputs['vdatum_regions'].keys() - {'folder'}))
    for st in STATES:
        s = u[u.state == st].sort_values('FID_CMU')
        codes = s.code.value_counts().sort_index()
        header = {   # public: no workstation paths, no internal analysis names (the manifest keeps those)
            'state': st, 'epoch': EPOCH,
            'zstar': 'z* = (E - MSL) / MHW: E ground elevation (m NAVD88), MSL mean sea level (m NAVD88), MHW mean high water measured '
                     'above local MSL (m); 0 at mean sea level, 1 at mean high water. Each pixel uses the levels of its own marsh unit.',
            'values': '[MSL in cm NAVD88, MHW in cm above local MSL, source code]; z* = (E_m * 100 - MSL) / MHW',
            'key': 'FID_CMU of the USGS conceptual marsh unit (data/units/<ST>.geojson property fid)',
            'source_code': 'tens digit = MHW source, ones digit = MSL source',
            'mhw_sources': {str(k): v for k, v in MHW_SRC.items()}, 'msl_sources': {str(k): v for k, v in MSL_SRC.items()},
            'counts': {str(k): int(v) for k, v in codes.items()}, 'units': int(len(s)),
            'method': f'Tidal datums of NOAA VDatum (regions {regions}; epoch 1983-2001; {VDATUM_RECORD}): MSL of each marsh unit from VDatum at a '
                      'point inside the unit (else the median of its pools, else inverse distance from nearby VDatum points); MHW from the VDatum '
                      'values at nearby pools, carried to the unit by inverse distance.' + (
                      ' Massachusetts MHW: the USGS mean tidal range of the unit (mu_MN_MA, https://doi.org/10.5066/P97E086F) times the '
                      "unit's VDatum ratio of mean high water to mean tidal range." if st == 'MA' else ''),
            'inputs': pub_inputs, 'built': built, 'script': 'scripts/build_lidar_tidal.py',
        }
        if st == 'MA' and 'MA' in usgs_counts: header['usgs_ma_rows'] = usgs_counts['MA']
        units_json = {str(int(f)): [float(m), float(h), int(c)] for f, m, h, c in zip(s.FID_CMU, s.msl_cm, s.mhw_cm, s.code)}
        path = os.path.join(a.out, f'{st}.json')
        with open(path + '.tmp', 'w') as fo: json.dump({'header': header, 'units': units_json}, fo, separators=(',', ':'))
        staged[st] = (path + '.tmp', path)

    # ---------------------------------------------------------------- verify the new files against the source values, then replace
    # (2026-12-18: the check runs on the .tmp files; the published tables are replaced only when all four pass)
    log('verifying the new files against the paper (before they replace the old ones) ...')
    try:
        for st in STATES:
            d = json.load(open(staged[st][0]))
            text = json.dumps(d)
            assert not any(x in text for x in ('/home/', '/media/', '/mnt/', '/vsizip/', 'PoolPaper_')), f'{st}: a workstation path or internal folder name in the public header'
            d = d['units']
            s = u[u.state == st].set_index('FID_CMU')
            got = pd.DataFrame.from_dict(d, orient='index', columns=['msl', 'mhw', 'code']); got.index = got.index.astype(int)
            assert set(got.index) == set(s.index), f'{st}: units differ'
            s = s.loc[got.index]
            tol = 5.01e-6                    # 3 decimals in cm = 1e-5 m steps: rounding moves a value by at most 5e-6 m
            dm = (got.msl / 100 - s.MSL_navd).abs()[s.have_msl.values]
            dh = (got.mhw / 100 - s.MHW).abs()[s.mhw_code.isin([1, 4]).values]
            dmh = (got.mhw - (s.mhw_m * 100).round(3)).abs()[s.mhw_code.isin([2, 3]).values]
            dc = (got.code != s.code).sum()
            log(f'  {st}: MSL = paper for {int((dm <= tol).sum()):,} of {len(dm):,} (max |d| {dm.max() * 1000 if len(dm) else 0:.4f} mm); '
                f'MHW = paper for {int((dh <= tol).sum()):,} of {len(dh):,} (max |d| {dh.max() * 1000 if len(dh) else 0:.4f} mm)'
                + (f'; MHW = USGS x ratio for {int((dmh < 1e-9).sum()):,} of {len(dmh):,}' if len(dmh) else '') + f'; codes differing: {int(dc)}')
            assert (dm <= tol).all() and (dh <= tol).all() and (dmh < 1e-9).all() and dc == 0, f'{st}: written values differ from the source values'
    except BaseException:
        for tmp, _ in staged.values():
            if os.path.exists(tmp): os.remove(tmp)
        log(f'verification FAILED: nothing replaced, the tide tables in {a.out} are unchanged'); raise
    for st in STATES:
        tmp, path = staged[st]
        old_values = TV.values_sha256(path) if os.path.exists(path) else None
        os.replace(tmp, path)
        new_values = TV.values_sha256(path)
        outputs[st] = {'path': path, 'bytes': os.path.getsize(path), 'units': len(json.load(open(path))['units']), 'sha256': TV.file_sha256(path),
                       'values_sha256': new_values, 'values_changed': old_values != new_values}
        log(f'  wrote {path}: {outputs[st]["units"]:,} units, {outputs[st]["bytes"] / 1e3:.0f} kB; values '
            + ('UNCHANGED (the Z* files stay up to date)' if old_values == new_values else 'CHANGED: run build_lidar_cogs.py --zstar, then build_lidar_index.py'))

    # ---------------------------------------------------------------- QA
    log('QA tables ...')
    rp = um.geometry.representative_point().to_crs(4326)
    u['rp_lon_u'] = rp.x.values; u['rp_lat_u'] = rp.y.values
    # (c) sources
    u['msl_anchor_km'] = np.where(u.have_msl, u.msl_anchor_m, u.msl_anchor_m_re) / 1000    # inverse distance: nearest VDatum-converted point
    src = u.groupby(['state', 'code']).agg(units=('uid', 'size'), area_ha=('a', 'sum'), msl_idw_nearest_point_km_median=('msl_anchor_km', 'median'),
                                           msl_idw_nearest_point_km_max=('msl_anchor_km', 'max'),
                                           msl_idw_nearest_point_over_5km=('msl_anchor_km', lambda x: int((x > 5).sum()))).reset_index()
    src['area_ha'] = (src.area_ha / 1e4).round(1)
    idw_code = (src.code % 10).isin([3, 6])
    for c in ['msl_idw_nearest_point_km_median', 'msl_idw_nearest_point_km_max']: src[c] = src[c].round(2).where(idw_code)
    src['msl_idw_nearest_point_over_5km'] = src.msl_idw_nearest_point_over_5km.where(idw_code)
    src['mhw_source'] = (src.code // 10).map(MHW_SRC); src['msl_source'] = (src.code % 10).map(MSL_SRC)
    src.to_csv(os.path.join(a.out, 'qa_sources.csv'), index=False)
    for st in STATES:
        x = src[src.state == st]; log(f'  sources {st}: ' + ', '.join(f'{c}: {n:,}' for c, n in zip(x.code, x.units)))
    # (b) USGS mean tidal range vs the paper's
    rows = []
    for st, res in usgs.items():
        s = u[u.state == st].set_index('FID_CMU')
        j = s.join(res, how='left')
        rows.append(pd.DataFrame({'state': st, 'fid': j.index.values, 'uid': j.uid.values, 'lon': j.rp_lon_u.round(5).values, 'lat': j.rp_lat_u.round(5).values,
                                  'area_m2': j.a.values, 'paper_mn_m': j.mn_paper_m.round(4).values, 'usgs_mn_m': j.MN_usgs.round(4).values,
                                  'usgs_rows': j.n_rows.values, 'usgs_flg': j.FLG.values, 'usgs_extrapolated': j.extrapolated.values,
                                  'diff_m': (j.mn_paper_m - j.MN_usgs).round(4).values, 'used': st == 'MA',
                                  'paper_mhw_cm': j.paper_mhw_cm.values, 'mhw_cm': j.mhw_cm.values, 'code': j.code.values}))
    q = pd.concat(rows, ignore_index=True)
    q.to_csv(os.path.join(a.out, 'qa_usgs_mn.csv'), index=False)
    q['cell_lon'] = (np.floor(q.lon / 0.05) * 0.05 + 0.025).round(3); q['cell_lat'] = (np.floor(q.lat / 0.05) * 0.05 + 0.025).round(3)
    q['ad'] = q.diff_m.abs()
    def summ(g):
        c = g[g.usgs_mn_m.notna()]
        return pd.Series({'units': len(g), 'compared': len(c), 'usgs_missing': int(g.usgs_mn_m.isna().sum()),
                          'diff_gt_0p10': int((c.ad > 0.10).sum()), 'diff_gt_0p25': int((c.ad > 0.25).sum()),
                          'paper_mn_med': round(c.paper_mn_m.median(), 3) if len(c) else np.nan,
                          'usgs_mn_med': round(c.usgs_mn_m.median(), 3) if len(c) else np.nan,
                          'diff_med': round(c.diff_m.median(), 3) if len(c) else np.nan,
                          'diff_p5': round(c.diff_m.quantile(.05), 3) if len(c) else np.nan,
                          'diff_p95': round(c.diff_m.quantile(.95), 3) if len(c) else np.nan,
                          'max_abs_diff': round(c.ad.max(), 3) if len(c) else np.nan})
    tot = q.groupby('state').apply(summ, include_groups=False).reset_index().assign(cell_lon='all', cell_lat='all')
    cells = q.groupby(['state', 'cell_lon', 'cell_lat']).apply(summ, include_groups=False).reset_index()
    cells = cells[cells.compared > 0].sort_values(['state', 'diff_gt_0p10', 'compared'], ascending=[True, False, False])
    where = pd.concat([tot, cells], ignore_index=True)
    where.to_csv(os.path.join(a.out, 'qa_usgs_mn_where.csv'), index=False)
    for _, r in tot.iterrows():
        log(f'  USGS vs paper tidal range {r.state}: {int(r.compared):,} of {int(r.units):,} units compared ({int(r.usgs_missing):,} without a USGS value); '
            f'|paper - USGS| > 0.10 m: {int(r.diff_gt_0p10):,}, > 0.25 m: {int(r.diff_gt_0p25):,}; median {r.diff_med:+.3f} m [p5 {r.diff_p5:+.3f}, p95 {r.diff_p95:+.3f}]')
        top = cells[(cells.state == r.state) & (cells.diff_gt_0p10 > 0)].head(6)
        for _, c in top.iterrows():
            log(f'      cell {c.cell_lon}, {c.cell_lat}: {int(c.diff_gt_0p10)} of {int(c.compared)} over 0.10 m (paper {c.paper_mn_med:.3f}, USGS {c.usgs_mn_med:.3f})')
    # paper method recomputed vs stored
    pmq = pd.DataFrame({'state': u.state.values, 'fid': u.FID_CMU.values, 'uid': u.uid.values,
                        'paper_point_lon': u.lon.values, 'paper_point_lat': u.lat.values,
                        'point_shift_m': (np.hypot((u.rp_lon - u.lon) * 111320 * np.cos(np.radians(u.lat)), (u.rp_lat - u.lat) * 111320)).round(3).values,
                        'paper_msl_m': u.MSL_navd.values, 'paper_msl_source': u.msl_source.values, 'paper_vdatum_direct_m': u.msl_direct.values,
                        'recomputed_vdatum_direct_m': u.vd_tss_direct.round(6).values, 'recomputed_msl_m': u.msl_re.round(6).values,
                        'recomputed_msl_source': u.msl_src_re.values, 'd_msl_mm': ((u.msl_re - u.MSL_navd) * 1000).round(3).values,
                        'paper_mhw_m': u.MHW.values, 'recomputed_mhw_m': u.mhw_re.round(6).values, 'd_mhw_mm': ((u.mhw_re - u.MHW) * 1000).round(3).values,
                        'paper_mn_m': u.mean_tidal_range.values, 'recomputed_mn_m': u.mn_re.round(6).values, 'd_mn_mm': ((u.mn_re - u.mean_tidal_range) * 1000).round(3).values})
    pmq.to_csv(os.path.join(a.out, 'qa_paper_method.csv'), index=False)
    srows = []
    for st in STATES:
        x = pmq[pmq.state == st]; dd = x.d_msl_mm.abs(); dh = x.d_mhw_mm.abs()
        both = x.paper_vdatum_direct_m.notna() | x.recomputed_vdatum_direct_m.notna()
        dv = (x.recomputed_vdatum_direct_m - x.paper_vdatum_direct_m).abs() * 1000
        srows.append({'state': st, 'units': len(x), 'point_identical': int((x.point_shift_m < 1e-6).sum()), 'point_shift_max_m': x.point_shift_m.max(),
                      'vdatum_direct_paper': int(x.paper_vdatum_direct_m.notna().sum()), 'vdatum_direct_recomputed': int(x.recomputed_vdatum_direct_m.notna().sum()),
                      'vdatum_coverage_agrees': int((x.paper_vdatum_direct_m.notna() == x.recomputed_vdatum_direct_m.notna())[both].sum()),
                      'vdatum_direct_maxdiff_mm': round(dv.max(), 4), 'msl_source_agrees': int((x.paper_msl_source == x.recomputed_msl_source).sum()),
                      'msl_le_0p01mm': int((dd <= 0.01).sum()), 'msl_le_1mm': int((dd <= 1).sum()), 'msl_gt_1cm': int((dd > 10).sum()), 'msl_maxdiff_mm': round(dd.max(), 3),
                      'mhw_le_0p01mm': int((dh <= 0.01).sum()), 'mhw_le_1mm': int((dh <= 1).sum()), 'mhw_gt_1cm': int((dh > 10).sum()),
                      'mhw_gt_5cm': int((dh > 50).sum()), 'mhw_maxdiff_mm': round(dh.max(), 3)})
    sm = pd.DataFrame(srows); sm.to_csv(os.path.join(a.out, 'qa_paper_method_summary.csv'), index=False)
    for r in srows: log(f'  paper method recomputed {r["state"]}: {r}')
    # (a) gauges
    log('CO-OPS gauges ...')
    gt = gauge_table(u[['state', 'FID_CMU', 'geometry', 'msl_cm', 'mhw_cm', 'paper_mhw_cm', 'code']].reset_index(drop=True), vd, a.coops_cache, a.coops_offline)
    gt.to_csv(os.path.join(a.out, 'qa_gauges.csv'), index=False)
    log('  cm; MSL NAVD88 / MHW NAVD88 / MHW above MSL:')
    for _, r in gt.iterrows():
        log(f'  {r.station} ({r.id}, epoch {r.get("epoch")}, from {r.datums_read_from}): gauge {r.get("gauge_msl_cm_navd88")} / {r.get("gauge_mhw_cm_navd88")} / '
            f'{r.get("gauge_mhw_cm_above_msl")} | VDatum at the gauge {r.get("vdatum_msl_cm_navd88")} / {r.get("vdatum_mhw_cm_navd88")} / {r.get("vdatum_mhw_cm_above_msl")} | '
            f'nearest unit {r.get("nearest_unit")} at {r.get("nearest_km")} km: {r.get("nearest_msl_cm_navd88")} / {r.get("nearest_mhw_cm_navd88")} / '
            f'{r.get("nearest_mhw_cm_above_msl")} (paper MHW {r.get("nearest_paper_mhw_cm_above_msl")}) | units within 5 km ({r.get("units_5km")}), medians: '
            f'{r.get("msl_cm_navd88_med_5km")} / {r.get("mhw_cm_navd88_med_5km")} / {r.get("mhw_cm_above_msl_med_5km")} (paper MHW {r.get("paper_mhw_cm_above_msl_med_5km")})')

    # ---------------------------------------------------------------- manifest
    manifest = {'built': built, 'seconds': round(time.time() - t_start), 'outputs': outputs, 'inputs': inputs, 'usgs_counts': usgs_counts,
                'source_codes_internal': {'mhw': {str(k): v for k, v in MHW_SRC_INTERNAL.items()}, 'msl': {str(k): v for k, v in MSL_SRC_INTERNAL.items()}},
                'coops_offline': bool(a.coops_offline),
                'qa': sorted(f for f in os.listdir(a.out) if f.startswith('qa_')), 'units_in_paper': int(in_paper.sum()), 'units': int(len(u))}
    json.dump(manifest, open(os.path.join(a.work, 'build_lidar_tidal_manifest.json'), 'w'), indent=1)
    log(f'done in {time.time() - t_start:.0f} s')
    open(os.path.join(a.work, 'build_lidar_tidal.log'), 'w').write('\n'.join(LOG) + '\n')


if __name__ == '__main__':
    main()
