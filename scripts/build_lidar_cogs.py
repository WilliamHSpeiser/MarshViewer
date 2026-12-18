#!/usr/bin/env python3
"""Build the LiDAR elevation COGs of the MarshViewer LiDAR Viewer and their Z* companions (William's decisions of 2026-12-18).

WHAT IT WRITES (outside the repo; scripts/publish_lidar.sh copies cog/ to the servers, nothing here publishes)
  ROOT = /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR
  cog/<survey key>/<ST>_<cell>.tif           elevation, metres NAVD88, Float32, nodata -9999: one file per survey, state and 0.5 degree
                                             cell. The cell is named by its south-west corner: MA_n425w0710 = 42.5 N, 71.0 W, i.e. the
                                             cell 42.5-43.0 N, 71.0-70.5 W. A pixel belongs to the cell that holds its centre.
  cog/zstar/<survey key>/<ST>_<cell>.tif     Z* of the same pixels (second pass, --zstar): Int16 = round(z* x 1000), nodata -32768,
                                             z* = (E - MSL) / MHW with MSL (NAVD88) and MHW (above MSL) of the marsh unit under the pixel
                                             (data/lidar/tidal/<ST>.json, 1983-2001 epoch, built by another script): 0 at mean sea level,
                                             1 at mean high water, as in the pool paper. Pixels in no unit, or in a unit without tide
                                             levels, are nodata. |z*| > 32.767 is clipped to +-32.767 (counted in the manifest).
  cog/zstar/<survey key>/<file>.tif          Z* of the older Massachusetts surveys that massmarshviewer.com already serves and that are
                                             reused in place (U:\\web\\massmarsh_rs\\lidar\\<file>, read here from the NAS mount, read only):
                                             same grid and extent as the served file, so pixel (row, col) of both files match.
  manifest/<survey key>/<ST>_<cell>.json     build record of each elevation file: data bbox, valid pixels, p2/p98, bytes, source tiles
                                             (path, size, mtime, creation time, download date), per-unit pixel counts and data area
                                             (for data/lidar/units/<ST>.json), 0.01 degree cells with data (for data/lidar/cov/), build
                                             time, peak memory, signature. A cell with no data inside the units gets a manifest with
                                             "empty": true and no tif.
  manifest/reused/<survey key>/<file>.json   the same record for a reused served file (scan of its own pixels; no rebuild)
  manifest/zstar/<survey key>/<name>.json    record of each Z* file (tide table checksums, counts, p2/p98)
  work/units_3857.parquet                    the site's marsh units (scripts/build_hydrology_data.py load_units(): ME, NH, MA, CT, the
                                             vegetated and unvegetated parts merged by FID_CMU, full resolution), in EPSG:3857
  work/tiles/<survey key>.json               header index of the source tiles (re-read when a tile's size or mtime changes)
  tmp/                                       temporary GeoTIFFs (removed after each file)

GRID AND FORMAT
  EPSG:3857, pixel edges at whole multiples of the pixel size from the EPSG:3857 origin (the gdalwarp -tap rule): 0.675 m for the
  surveys with 0.5 m or finer source pixels (= 0.5 m on the ground at 42.2 N) and 1.35 m (= 2 x 0.675 m) for 1 m surveys, so every
  1.35 m pixel edge is also a 0.675 m edge and pixels of all new files line up. Bilinear resampling (GDAL warper; source nodata is
  left out of the kernel). Float32 COG: DEFLATE, floating-point predictor (TIFF predictor 3), 512 px blocks, AVERAGE overviews,
  sparse (blocks without data are not stored). Z*: Int16 COG, DEFLATE, horizontal predictor (2), same blocks and overviews.

  The data are cut EXACTLY to the marsh units of the file's state (decision 2: no 100 m strip): a pixel keeps its elevation only
  when its centre lies inside a unit of that state (GDAL rasterize rule, the same rule as gdalwarp -cutline). The unit raster is
  burnt in FID_CMU order (the 3 Maine unit pairs that overlap, 0.15 ha in all, take the larger FID). Each survey is built alone
  (never two surveys in one file). Within a survey the source tiles are warped per horizontal CRS group (UTM 18 / UTM 19 / state
  plane), never through one shared VRT; where two groups overlap, the group listed first in the survey configuration wins and the
  manifest records the overlap. Elevations in feet are converted to metres; the unit of every tile is read from its own header
  (vertical CRS) or, for tiles without a vertical CRS, from the survey's metadata, quoted in SURVEYS below and checked against the
  metadata file at run time. A tile whose header unit disagrees with its metadata stops the build. The warper runs with -novshift
  (GDAL >= 3.5 otherwise converts header feet to metres itself), so each elevation is multiplied by its tile's factor exactly once.
  Horizontal datum: PROJ's "NAD83(2011) to WGS 84 (1)" / "NAD83 to WGS 84 (1)" (null shifts), as for the marsh units.

  Work is done per 1024 x 1024 px chunk (aligned with the 512 px blocks): the units are rasterised first, chunks without unit
  pixels are skipped, and only the part of a chunk that holds unit pixels is warped, so the cost follows the marsh area.

SOURCES (original tiles on local disks; see SURVEYS): the 2026-12-17 downloads in ROOT/src plus the older local copies.
  The older Massachusetts surveys are not rebuilt (decision 1): see REUSED.
  Download dates (citation access dates): the creation time (statx birth) of each tile file on its disk, which for these files
  equals the end of the download within seconds (mtime - birth is recorded; a tile whose mtime is more than 2 days from its
  creation time is flagged, because it may have been copied or carry a server timestamp). Reused files: the date part of
  processing_date in their source folder's <name>_metadata.json (U:\\projects\\massmarsh_rs\\data\\external_data\\lidar\\ma): the
  script that made them (download_single_dataset.py) downloads the tiles into a temporary folder, builds the DEM and deletes the
  tiles in the same run.

USAGE (env Chapter3; it sets PROJ_DATA itself: the env's GDAL cannot find proj.db without it)
  python scripts/build_lidar_cogs.py --plan                         list every job (survey, state, cell, tiles, size estimate)
  python scripts/build_lidar_cogs.py --workers 6                    build every elevation file (resumable: up-to-date files are kept)
  python scripts/build_lidar_cogs.py --surveys ct_2023 --cells CT_n410w0730 --workers 1      one cell (tests)
  python scripts/build_lidar_cogs.py --reused                       scan the reused Massachusetts files (coverage for the index)
  python scripts/build_lidar_cogs.py --zstar --workers 4            Z* of every built file and every reused file (needs the tide
                                                                    tables data/lidar/tidal/<ST>.json; --tidal-dir to read others)
  Options: --force (rebuild even if up to date), --dry-run (with --plan: no tile index refresh), --root DIR, --chunk N.
  Up to date = the manifest's signature (builder version, survey settings, source tile list with sizes and mtimes, unit source) is
  unchanged and the tif has the recorded size; a cell whose tiles changed or gained a tile is rebuilt.
  A Z* file is up to date when its elevation file (size, mtime), the unit source and the VALUES of its tide table are unchanged
  (2026-12-18: scripts/lidar_tide_values.py values_sha256 = state, epoch, MSL and MHW of every unit; the header of the table, with
  its build time and wording, is not part of it, so re-running build_lidar_tidal.py with the same values rebuilds nothing). A Z*
  manifest signed before that with the whole-file checksum of the very table on disk is re-signed without a rebuild ("migrated").
  The up-to-date checks of --zstar run in this process; only the files to (re)build go to the workers.

RESOURCES: each worker process keeps GDAL_CACHEMAX 512 MB and a 256 MB warp buffer; measured peak memory per job is written to
its manifest. Workers are capped at 8 (CLAUDE.md; other jobs run on this machine); each job runs in its own process. run_pool keeps
at most --workers jobs in flight and checks RAM before every new job and every 5 s (CLAUDE.md 5E): above RAM_PAUSE_PCT (85 %) no new
job starts until RAM drops; above RAM_STOP_PCT (90 %) the running jobs are killed and the run stops; the file ROOT/STOP stops the run
gracefully (no new job; the running ones finish). A job running longer than JOB_WARN_S is reported. Finished jobs keep their
manifests and every output is written to a temporary name first, so a re-run resumes where the run stopped.
"""
import os, sys

# ---- environment (before osgeo is imported) ----
_PROJ = os.path.join(sys.prefix, 'share', 'proj')
if os.path.exists(os.path.join(_PROJ, 'proj.db')):
    os.environ['PROJ_DATA'] = _PROJ; os.environ['PROJ_LIB'] = _PROJ
if os.path.isdir(os.path.join(sys.prefix, 'share', 'gdal')):
    os.environ['GDAL_DATA'] = os.path.join(sys.prefix, 'share', 'gdal')
os.environ['GDAL_PAM_ENABLED'] = 'NO'          # never write .aux.xml next to a source or a served file
os.environ.setdefault('GDAL_CACHEMAX', '512')  # MB per process
os.environ.setdefault('GDAL_DISABLE_READDIR_ON_OPEN', 'EMPTY_DIR')

import argparse, collections, glob, hashlib, json, math, re, resource, subprocess, time, datetime, traceback
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
import numpy as np
import shapely
from osgeo import gdal, ogr, osr
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import lidar_tide_values as TV                  # tide-table checksums (values only / whole file), shared with publish_lidar.sh

gdal.UseExceptions(); ogr.UseExceptions(); osr.UseExceptions()

BUILDER_VERSION = '2026-12-18.2'   # .2: -novshift (feet were converted twice in .1)
SITE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ROOT = '/home/williamcoast/Desktop/Projects/MarshViewer_LiDAR'
SRC = f'{ROOT}/src'
UM = '/home/williamcoast/Desktop/Projects/UMass_SaltMarsh/Data'
EXTRA = '/media/williamcoast/ExtraSpace/SaltMarshDownloads'
UNITMED = '/mnt/fastdata/unitmed_tiles'
SERVED_MA = '/mnt/marshdata/web/massmarsh_rs/lidar'                       # U:\web\massmarsh_rs\lidar (read only)
SERVED_MA_META = '/mnt/marshdata/projects/massmarsh_rs/data/external_data/lidar/ma'   # their source folder (read only)
TIDAL_DIR = os.path.join(SITE, 'data', 'lidar', 'tidal')
EVID = '/home/williamcoast/.cache/marshviewer/lidar_groundwork/verify_citations/run2/fetched/usgs'   # official metadata saved 2026-12-17

R_MERC = 6378137.0
PX_FINE, PX_COARSE = 0.675, 1.35
NODATA = -9999.0
Z_NODATA = -32768
FT_US = 1200.0 / 3937.0                     # US survey foot in metres (0.30480060960121924)
CELL_DEG = 0.5
COV_DEG = 0.01
MAX_WORKERS = 8                             # CLAUDE.md cap for this machine while other jobs run
RAM_PAUSE_PCT, RAM_STOP_PCT = 85.0, 90.0    # CLAUDE.md 5E: no new job above 85 % RAM; above 90 % the running jobs are killed
STOP_FILE = os.path.join(ROOT, 'STOP')      # touch it to stop a run gracefully (no new job; the running ones finish)
JOB_WARN_S = 1800                           # a job running longer is reported (the longest measured on 2026-12-18: 388 s)
ZSIG_TIDE = 'tide-values:'                  # Z* signature element: the values checksum of the tide table (lidar_tide_values.py)
HIST_LO, HIST_HI, HIST_STEP = -100.0, 300.0, 0.001   # metres, for p2/p98 (1 mm bins)

USGS_1M_PHRASE = 'All bare earth elevation values are in meters and are referenced to the North American Vertical Datum of 1988 (NAVD88)'
NOAA_M_PHRASE = 'Vertical Datum-NAVD88 (Geoid18) Vertical Units-meters'

# ---------------------------------------------------------------------------------------------------------------------------
# Surveys built here. key = folder name (decision 1: "usgs_ma_centraleastern_2021_b21-style": USGS 3DEP surveys use their USGS
# project name). groups are warped separately and merged in the order listed. vertical = unit of tiles WITHOUT a vertical CRS in
# their header, with the metadata that says so (file, phrase); tiles WITH one must agree with it when it is given.
# tile_id: regex picking the tile identity out of a file name, so that copies of one tile under two names count once.
# ---------------------------------------------------------------------------------------------------------------------------
SURVEYS = [
    dict(key='ct_2023', states=['CT'], px=PX_FINE,
         note='2023 Connecticut statewide DEM (CT State GIS Office), NOAA Digital Coast copy DAV 10316, 0.5 m, NAVD88 height (m) in the headers',
         groups=[dict(product='CT_Statewide_DEM_2023_10316', expect_res=0.5,
                      paths=[f'{EXTRA}/LiDAR/CT/raw_tiles/*.tif', f'{SRC}/CT_Statewide_DEM_2023_10316/BLOCK_*/*.tif'])]),
    dict(key='usgs_ma_centraleastern_2021_b21', states=['MA'], px=PX_FINE,
         note='USGS 3DEP MA_CentralEastern_2021_B21 original product resolution tiles, 0.5 m, NAVD88 height (m) in the headers',
         groups=[dict(product='MA_CentralEastern_2021_B21 OPR', expect_res=0.5,
                      paths=[f'{UM}/2021_LidarData_RawTiles/*.tif', f'{SRC}/MA_CentralEastern_2021_B21/MA_CentralEastern_*_2021/*.tif'])]),
    dict(key='usgs_nh_coastal_2019_b19', states=['NH', 'ME'], px=PX_FINE,
         note='USGS 3DEP NH_Coastal_2019_B19 original product resolution tiles of work unit NH_Coastal_1_2019 (QL1, 1.25 ftUS), NAVD88 height (ftUS) in the headers',
         groups=[dict(product='NH_Coastal_2019_B19 OPR work unit NH_Coastal_1_2019', expect_res=1.25,
                      paths=[f'{UM}/2019_LidarData_NH_OPR/*.tif', f'{SRC}/NH_Coastal_2019_B19/NH_Coastal_1_2019/*.tif']),
                 # Work unit 2 (QL2, 2.5 ftUS, 14 tiles downloaded for the Maine edge on 2026-12-17) is NOT used: the verified OPR citation
                 # names work unit NH_Coastal_1_2019 only (published 20220603); work unit 2 was published 20210703 (its product metadata),
                 # and no verified citation covers it. Set enabled=True once one is verified; its unit is already checked:
                 dict(product='NH_Coastal_2019_B19 OPR work unit NH_Coastal_2_2019', expect_res=2.5, enabled=False,
                      paths=[f'{SRC}/NH_Coastal_2019_B19/NH_Coastal_2_2019/*.tif'],
                      vertical=('ftUS', f'{EVID}/prodmeta/OPR_NH_Coastal_2019_B19__NH_Coastal_2_2019__USGS_OPR_NH_Coastal_2019_B19_00000975.xml', '<altunits>US survey foot</altunits>'))]),
    dict(key='usgs_me_southcoastal_2020_a20', states=['ME'], px=PX_COARSE,
         note='USGS 3DEP 1 m DEM ME_SouthCoastal_2020_A20',
         groups=[dict(product='ME_SouthCoastal_2020_A20 1 m', expect_res=1.0, tile_id=r'(x\d+y\d+)_ME_SouthCoastal_2020_A20',
                      paths=[f'{UNITMED}/USGS_1M_*_ME_SouthCoastal_2020_A20.tif', f'{EXTRA}/LiDAR/NH/usgs_1m_dems/USGS_1_Meter_*_ME_SouthCoastal_2020_A20.tif'],
                      vertical=('m', f'{EVID}/prodmeta/1m_ME_SouthCoastal_2020_A20__USGS_1M_19_x35y478_ME_SouthCoastal_2020_A20.xml', USGS_1M_PHRASE))]),
    dict(key='usgs_me_midcoast_2021_b21', states=['ME'], px=PX_COARSE,
         note='USGS 3DEP 1 m DEM ME_MidCoast_2021_B21 (2025-12-16 release)',
         groups=[dict(product='ME_MidCoast_2021_B21 1 m', expect_res=1.0, tile_id=r'(x\d+y\d+)_ME_MidCoast_2021_B21',
                      paths=[f'{UNITMED}/USGS_1M_*_ME_MidCoast_2021_B21.tif'],
                      vertical=('m', f'{EVID}/prodmeta/1m_ME_MidCoast_2021_B21__USGS_1M_19_x45y492_ME_MidCoast_2021_B21.xml', USGS_1M_PHRASE))]),
    dict(key='usgs_me_southcentral_b22', states=['ME'], px=PX_COARSE,
         note='USGS 3DEP 1 m DEM ME_SouthCentral_B22',
         groups=[dict(product='ME_SouthCentral_B22 1 m', expect_res=1.0, tile_id=r'(x\d+y\d+)_ME_SouthCentral_B22',
                      paths=[f'{UNITMED}/USGS_1M_*_ME_SouthCentral_B22.tif', f'{EXTRA}/LiDAR/NH/usgs_1m_dems/USGS_1_Meter_*_ME_SouthCentral_B22.tif'],
                      vertical=('m', f'{EVID}/prodmeta/1m_ME_SouthCentral_B22__USGS_1M_19_x33y480_ME_SouthCentral_B22.xml', USGS_1M_PHRASE))]),
    # Only the three tiles named in the verified citation (#8, corrected): x64y499, x64y500, x65y499 (the Eastport-area units).
    dict(key='usgs_me_eastern_b2_2017', states=['ME'], px=PX_COARSE,
         note='USGS legacy 1 m DEM ME_Eastern_B2_2017 (published 2020-03-30), tiles x64y499, x64y500, x65y499',
         groups=[dict(product='ME_Eastern_B2_2017 1 m (legacy)', expect_res=1.0, tile_id=r'(x\d+y\d+)_ME_Eastern_B2_2017',
                      paths=[f'{UNITMED}/USGS_one_meter_x64y499_ME_Eastern_B2_2017.tif', f'{UNITMED}/USGS_one_meter_x64y500_ME_Eastern_B2_2017.tif',
                             f'{UNITMED}/USGS_one_meter_x65y499_ME_Eastern_B2_2017.tif'],
                      vertical=('m', f'{EVID}/legacy/USGS_one_meter_x64y499_ME_Eastern_B2_2017_meta.xml', USGS_1M_PHRASE))]),
    dict(key='usgs_ct_statewide_c16', states=['CT'], px=PX_COARSE,
         note='USGS 3DEP 1 m DEM CT_Statewide_C16 (tiles in UTM 18 and UTM 19, warped separately)',
         groups=[dict(product='CT_Statewide_C16 1 m', expect_res=1.0, tile_id=r'(\d\d_x\d+y\d+)_CT_Statewide_C16',
                      paths=[f'{EXTRA}/LiDAR/NY/raw_tiles/USGS_1M_*_CT_Statewide_C16.tif', f'{UNITMED}/USGS_1M_*_CT_Statewide_C16.tif'],
                      vertical=('m', f'{EVID}/prodmeta/1m_CT_Statewide_C16__USGS_1M_18_x60y455_CT_Statewide_C16.xml', USGS_1M_PHRASE))]),
    dict(key='ngs_coastal_maine_2022', states=['ME', 'NH', 'MA'], px=PX_COARSE,
         note='NOAA NGS Coastal Maine topobathy lidar DEM 2022-23 (DAV 10422), 1 m',
         groups=[dict(product='NGS_CoastalMaine_Topobathy_2022_10422', expect_res=1.0,
                      paths=[f'{SRC}/NGS_CoastalMaine_Topobathy_2022_10422/block*/*.tif'],
                      vertical=('m', f'{SRC}/NGS_CoastalMaine_Topobathy_2022_10422/ngs_coastalMaine_dem_m10422_met.xml', NOAA_M_PHRASE))]),
    dict(key='gbnerr_odiorne_2024', states=['NH'], px=PX_FINE,
         note='Great Bay NERR UAS lidar DEM 2024, Odiorne (DAV 10176), 1 ftUS grid, NAVD88 (Geoid18) ftUS in the header',
         groups=[dict(product='NH_Grt_Bay_NERR_DEM_2024_10176', expect_res=1.0,
                      paths=[f'{SRC}/NH_Grt_Bay_NERR_DEM_2024_10176/odiorne/*.tif'],
                      vertical=('ftUS', f'{SRC}/NH_Grt_Bay_NERR_DEM_2024_10176/nh2023_marshes_dem_m10176_met.xml', 'NAVD88 (Geoid18) elevations in US survey feet'))]),
    dict(key='ngs_lis_2023', states=['CT'], px=PX_COARSE,
         note='NOAA NGS Long Island Sound topobathy lidar DEM 2023 (DAV 10274), 1 m',
         groups=[dict(product='NGS_LongIslandSound_NY_Topobathy_2023_10274', expect_res=1.0,
                      paths=[f'{SRC}/NGS_LongIslandSound_NY_Topobathy_2023_10274/block*/*.tif'],
                      vertical=('m', f'{SRC}/NGS_LongIslandSound_NY_Topobathy_2023_10274/2023_ngs_topobathy_DEM_longIslandSound_m10274_met.xml', NOAA_M_PHRASE))]),
]
SURVEY = {s['key']: s for s in SURVEYS}

# Older Massachusetts surveys served by massmarshviewer.com, reused in place (decision 1). LiDAR_DEM_20140901 (Buzzards Bay 2015,
# record withdrawn by NOAA) is gone from the server and must never be referenced.
REUSED = [
    dict(key='nantucket_2018', file='LiDAR_DEM_20180101.tif', state='MA'),
    dict(key='usace_ncmp_2018', file='LiDAR_DEM_20180601.tif', state='MA'),
    dict(key='ngs_mv_nantucket_2016', file='LiDAR_DEM_20161004.tif', state='MA'),
    dict(key='usace_nae_2015_ma', file='LiDAR_DEM_20150101.tif', state='MA'),
    dict(key='usace_nae_2014_newbury', file='LiDAR_DEM_20140601.tif', state='MA'),
    dict(key='usgs_cmgp_sandy_2013', file='LiDAR_DEM_20131115.tif', state='MA'),
    dict(key='usace_nae_2013_ma_autumn', file='LiDAR_DEM_20130901.tif', state='MA'),
    dict(key='usace_nae_2013_ma_june', file='LiDAR_DEM_20130601.tif', state='MA'),
    dict(key='usace_ncmp_2011_ma_nh', file='LiDAR_DEM_20110601.tif', state='MA'),
    dict(key='usace_ncmp_2010', file='LiDAR_DEM_20100601.tif', state='MA'),
]
assert not any('20140901' in r['file'] for r in REUSED)
REUSED_BY_KEY = {r['key']: r for r in REUSED}


# ================================================================ small helpers
def log(msg):
    print(f'[{time.strftime("%H:%M:%S")}] {msg}', flush=True)


def atomic_json(obj, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    with open(tmp, 'w') as f: json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def lon2x(lon): return R_MERC * math.radians(lon)
def lat2y(lat): return R_MERC * math.log(math.tan(math.pi / 4 + math.radians(lat) / 2))
def x2lon(x): return np.degrees(np.asarray(x, dtype=np.float64) / R_MERC)
def y2lat(y): return np.degrees(2 * np.arctan(np.exp(np.asarray(y, dtype=np.float64) / R_MERC)) - np.pi / 2)


def cell_name(st, lat0, lon0):
    return f'{st}_n{int(round(lat0 * 10)):03d}w{int(round(-lon0 * 10)):04d}'


def parse_cell(name):
    m = re.fullmatch(r'([A-Z]{2})_n(\d{3})w(\d{4})', name)
    if not m: raise ValueError(f'bad cell name {name!r} (expected e.g. MA_n425w0710)')
    return m.group(1), int(m.group(2)) / 10.0, -int(m.group(3)) / 10.0


def cell_pixel_range(lat0, lon0, px):
    """Global pixel index ranges [i0, i1) x [j0, j1) of the pixels whose centres lie in the cell (x = (i + 0.5) px, y = (j + 0.5) px)."""
    xa, xb = lon2x(lon0), lon2x(lon0 + CELL_DEG); ya, yb = lat2y(lat0), lat2y(lat0 + CELL_DEG)
    i0, i1 = math.ceil(xa / px - 0.5), math.ceil(xb / px - 0.5)
    j0, j1 = math.ceil(ya / px - 0.5), math.ceil(yb / px - 0.5)
    return i0, i1, j0, j1


def birth_times(paths):
    """statx creation time (s) of each path, via coreutils stat (Python 3.11 has no st_birthtime on Linux); None if unknown."""
    out = {}
    paths = list(paths)
    for k in range(0, len(paths), 500):
        part = paths[k:k + 500]
        r = subprocess.run(['stat', '--printf', '%W\\t%n\\n', '--'] + part, capture_output=True, text=True)
        for line in r.stdout.splitlines():
            w, n = line.split('\t', 1)
            out[n] = int(w) if w not in ('0', '-') else None
    return out


def day(ts):
    return datetime.datetime.fromtimestamp(ts).strftime('%Y-%m-%d') if ts else None


def file_sig(path):
    st = os.stat(path); return [st.st_size, int(st.st_mtime)]


def sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for b in iter(lambda: f.read(chunk), b''): h.update(b)
    return h.hexdigest()


def peak_rss_mb():
    """Peak resident memory of this process (VmHWM; ru_maxrss would include the parent's peak, which Linux carries into children)."""
    try:
        for line in open('/proc/self/status'):
            if line.startswith('VmHWM:'): return round(int(line.split()[1]) / 1024.0, 1)
    except OSError: pass
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 1)


# ================================================================ units
UNITS_CACHE = os.path.join(ROOT, 'work', 'units_3857.parquet')


def prepare_units():
    """work/units_3857.parquet from scripts/build_hydrology_data.load_units(), run in a child process (it uses pyogrio/geopandas)."""
    meta = UNITS_CACHE.replace('.parquet', '.json')
    src = '/home/williamcoast/Desktop/Projects/PoolPaper_Analyses_June2026/Results/all_marsh_units.gpkg'
    st = os.stat(src)
    if os.path.exists(UNITS_CACHE) and os.path.exists(meta):
        m = json.load(open(meta))
        if m.get('size') == st.st_size and abs(m.get('mtime', 0) - st.st_mtime) < 1: return m
    log('building the unit cache (load_units of build_hydrology_data.py, about 2.5 min, 3.7 GB) ...')
    code = f'''
import sys, os, json, time
sys.dont_write_bytecode = True
sys.path.insert(0, {os.path.join(SITE, 'scripts')!r})
from build_hydrology_data import load_units, UNITS
um, n = load_units()
um = um[['state', 'FID_CMU', 'uid', 'a', 'geometry']].copy(); um['FID_CMU'] = um.FID_CMU.astype('int64')
u3 = um.to_crs(3857); bad = ~u3.geometry.is_valid
if bad.any(): u3.loc[bad, 'geometry'] = u3.geometry[bad].buffer(0)
u3.to_parquet({UNITS_CACHE + '.tmp'!r}); os.replace({UNITS_CACHE + '.tmp'!r}, {UNITS_CACHE!r})
st = os.stat(UNITS)
json.dump(dict(source=UNITS, size=st.st_size, mtime=st.st_mtime, n_units=len(u3), n_source_polygons=n, by_state=u3.groupby('state').size().to_dict(),
               invalid_repaired_3857=int(bad.sum()), built=time.strftime('%Y-%m-%dT%H:%M:%S')), open({meta!r}, 'w'), indent=1)
'''
    os.makedirs(os.path.dirname(UNITS_CACHE), exist_ok=True)
    subprocess.run([sys.executable, '-c', code], check=True)
    return json.load(open(meta))


_UNITS = {}
def units_of(st):
    """(FID_CMU array, geometry array in EPSG:3857, area array in EPSG:5070 m2) of one state, read with pyarrow + shapely only."""
    if st not in _UNITS:
        import pyarrow.parquet as pq
        t = pq.read_table(UNITS_CACHE, columns=['state', 'FID_CMU', 'a', 'geometry'], filters=[('state', '=', st)]).to_pydict()
        _UNITS[st] = (np.array(t['FID_CMU'], dtype=np.int64), shapely.from_wkb(t['geometry']), np.array(t['a'], dtype=np.float64))
    return _UNITS[st]


UNIT_STATES = ('ME', 'NH', 'MA', 'CT')
COV_PER_DEG = 100                            # 0.01 degree coverage cells: [floor(lon x 100), floor(lat x 100)]


def cov_ids(lon, lat):
    """Unique [ix, iy] pairs of the 0.01 degree cells holding the given points."""
    ixy = np.stack([np.floor(lon * COV_PER_DEG).astype(np.int64), np.floor(lat * COV_PER_DEG).astype(np.int64)], 1)
    return [tuple(x) for x in np.unique(ixy, axis=0).tolist()]


def units_signature():
    m = json.load(open(UNITS_CACHE.replace('.parquet', '.json')))
    return [m['source'], m['size'], int(m['mtime'])]


# ================================================================ source tiles
def srs_of(ds):
    s = ds.GetSpatialRef()
    if s is None: raise RuntimeError(f'{ds.GetDescription()}: no CRS in the header')
    return s


def vertical_factor_from_header(s):
    """(metres per unit, vertical CRS name) when the header carries a vertical CRS, else (None, None)."""
    if not s.IsCompound(): return None, None
    try: f = s.GetTargetLinearUnits('VERT_CS')
    except Exception: f = None
    return (float(f) if f else None), s.GetAttrValue('VERT_CS')


def horizontal_srs(s):
    h = s.Clone()
    if h.IsCompound(): h.StripVertical()
    h.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return h


_EVIDENCE_OK = {}
def check_evidence(vert):
    """The metadata file quoted for a vertical unit must contain the quoted phrase (checked once per run)."""
    unit, path, phrase = vert
    k = (path, phrase)
    if k not in _EVIDENCE_OK:
        if not os.path.exists(path):
            _EVIDENCE_OK[k] = f'metadata file not found any more ({path}); unit {unit} as recorded on 2026-12-17'
            log('WARNING ' + _EVIDENCE_OK[k])
        else:
            txt = re.sub(r'\s+', ' ', open(path, errors='replace').read())
            if re.sub(r'\s+', ' ', phrase) not in txt: raise RuntimeError(f'vertical-unit evidence not found: {phrase!r} in {path}')
            _EVIDENCE_OK[k] = 'ok'
    return _EVIDENCE_OK[k]


def footprint_3857(ds, hsrs):
    gt = ds.GetGeoTransform(); w, h = ds.RasterXSize, ds.RasterYSize
    xs = np.linspace(0, w, 21); ys = np.linspace(0, h, 21)
    ring = [(x, 0) for x in xs] + [(w, y) for y in ys[1:]] + [(x, h) for x in xs[::-1][1:]] + [(0, y) for y in ys[::-1][1:]]
    pts = [(gt[0] + c * gt[1] + r * gt[2], gt[3] + c * gt[4] + r * gt[5]) for c, r in ring]
    dst = osr.SpatialReference(); dst.ImportFromEPSG(3857); dst.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    ct = osr.CoordinateTransformation(hsrs, dst)
    tp = ct.TransformPoints(pts)
    return [(round(p[0], 3), round(p[1], 3)) for p in tp]


def tile_index(survey, refresh=True):
    """Header index of the survey's source tiles (cached in work/tiles/<key>.json; a tile is re-read when its size or mtime changes)."""
    key = survey['key']; path = os.path.join(ROOT, 'work', 'tiles', f'{key}.json')
    old = json.load(open(path))['tiles'] if os.path.exists(path) else {}
    tiles = {}; seen = {}
    found = []
    for gi, g in enumerate(survey['groups']):
        if not g.get('enabled', True): continue
        files = []
        for p in g['paths']: files += sorted(glob.glob(p))
        for f in files: found.append((gi, g, f))
    if not refresh and old:
        return old
    births = birth_times([f for _, _, f in found])
    for gi, g, f in found:
        st = os.stat(f)
        tid = os.path.basename(f)
        if g.get('tile_id'):
            m = re.search(g['tile_id'], tid)
            if not m: raise RuntimeError(f'{f}: tile id pattern {g["tile_id"]} does not match')
            tid = m.group(0)
        dk = (g['product'], tid)
        if dk in seen:                                   # the same tile under a second name or folder
            o = tiles[seen[dk]]
            if o['size'] != st.st_size: raise RuntimeError(f'two different files for tile {dk}: {seen[dk]} ({o["size"]} B) and {f} ({st.st_size} B)')
            cp = o.setdefault('copies', [])
            if f not in cp: cp.append(f)
            continue
        rec = old.get(f)
        if rec and rec.get('size') == st.st_size and rec.get('mtime') == int(st.st_mtime) and rec.get('group') == gi:
            rec = {k: v for k, v in rec.items() if k != 'copies'}   # copies are collected again below on every refresh (a reused list grew by one entry per run)
        else:
            ds = gdal.Open(f); s = srs_of(ds); b = ds.GetRasterBand(1)
            gt = ds.GetGeoTransform()
            if abs(gt[2]) > 0 or abs(gt[4]) > 0: raise RuntimeError(f'{f}: rotated geotransform')
            vf, vname = vertical_factor_from_header(s)
            hs = horizontal_srs(s)
            auth = hs.GetAuthorityName(None), hs.GetAuthorityCode(None)
            rec = dict(group=gi, product=g['product'], size=st.st_size, mtime=int(st.st_mtime), res=[gt[1], -gt[5]],
                       width=ds.RasterXSize, height=ds.RasterYSize, nodata=b.GetNoDataValue(), dtype=gdal.GetDataTypeName(b.DataType),
                       hcrs=f'{auth[0]}:{auth[1]}' if auth[0] else hs.GetName(), hcrs_wkt=hs.ExportToWkt(), hunits=hs.GetLinearUnitsName(),
                       vfactor_header=vf, vcrs_header=vname, footprint=footprint_3857(ds, hs))
            ds = None
        rec['birth'] = births.get(f)
        rec['tile_id'] = tid
        seen[dk] = f; tiles[f] = rec
    # vertical unit of every tile
    for f, rec in tiles.items():
        g = survey['groups'][rec['group']]
        vf = rec['vfactor_header']; vert = g.get('vertical')
        cfg = None
        if vert:
            check_evidence(vert)
            cfg = {'m': 1.0, 'ftUS': FT_US, 'ft': 0.3048}[vert[0]]
        if vf is not None and cfg is not None and abs(vf - cfg) > 1e-9:
            raise RuntimeError(f'{f}: header vertical unit ({vf} m) disagrees with the metadata ({vert[0]})')
        if vf is None and cfg is None:
            raise RuntimeError(f'{f}: no vertical CRS in the header and no metadata evidence configured: unit unknown, refusing to guess')
        rec['vfactor'] = vf if vf is not None else cfg
        rec['vsource'] = f'header ({rec["vcrs_header"]})' if vf is not None else f'metadata: {vert[1]} says "{vert[2]}"'
        if g.get('expect_res') and (abs(rec['res'][0] - g['expect_res']) > 1e-6 or abs(rec['res'][1] - g['expect_res']) > 1e-6):
            raise RuntimeError(f'{f}: pixel size {rec["res"]} differs from the expected {g["expect_res"]} of {g["product"]}')
        if rec['nodata'] is None: raise RuntimeError(f'{f}: no nodata value in the header')
    atomic_json({'survey': key, 'built': time.strftime('%Y-%m-%dT%H:%M:%S'), 'tiles': tiles}, path)
    return tiles


# ================================================================ planning
def plan_jobs(surveys, cells=None, refresh=True):
    """Jobs (survey, state, cell): units of the state in the cell, tiles touching them, pixel window."""
    jobs = []
    usig = units_signature()
    for sv in surveys:
        tiles = tile_index(sv, refresh=refresh)
        if not tiles: log(f'{sv["key"]}: no source tiles found'); continue
        paths = list(tiles.keys())
        fps = [shapely.Polygon(tiles[p]['footprint']) for p in paths]
        ttree = shapely.STRtree(fps)
        for st in sv['states']:
            if st not in UNIT_STATES: continue
            fid, geoms, area = units_of(st)
            # units touched by any tile of the survey
            ui, ti = ttree.query(geoms, predicate='intersects')
            if len(ui) == 0: continue
            uset = np.unique(ui)
            # cells of those units (by bbox, then exact clip)
            b = shapely.bounds(geoms[uset])
            lon0 = np.floor(x2lon(b[:, 0]) / CELL_DEG) * CELL_DEG; lon1 = np.floor(x2lon(b[:, 2]) / CELL_DEG) * CELL_DEG
            lat0 = np.floor(y2lat(b[:, 1]) / CELL_DEG) * CELL_DEG; lat1 = np.floor(y2lat(b[:, 3]) / CELL_DEG) * CELL_DEG
            per_cell = {}
            for k, u in enumerate(uset):
                for la in np.arange(lat0[k], lat1[k] + 1e-9, CELL_DEG):
                    for lo in np.arange(lon0[k], lon1[k] + 1e-9, CELL_DEG):
                        per_cell.setdefault((round(float(la), 1), round(float(lo), 1)), []).append(int(u))
            for (la, lo), us in sorted(per_cell.items()):
                name = cell_name(st, la, lo)
                if cells and name not in cells and f'{sv["key"]}:{name}' not in cells: continue
                px = sv['px']
                i0, i1, j0, j1 = cell_pixel_range(la, lo, px)
                clipped = shapely.clip_by_rect(geoms[us], i0 * px, j0 * px, i1 * px, j1 * px)
                keep = ~shapely.is_empty(clipped)
                us = [u for u, k in zip(us, keep) if k]
                clipped = clipped[keep]
                if not us: continue
                # tiles touching the clipped units
                tq = np.unique(ttree.query(clipped, predicate='intersects')[1])
                if len(tq) == 0: continue
                bb = shapely.bounds(clipped)
                wi0 = max(i0, int(math.floor(bb[:, 0].min() / px))); wi1 = min(i1, int(math.ceil(bb[:, 2].max() / px)))
                wj0 = max(j0, int(math.floor(bb[:, 1].min() / px))); wj1 = min(j1, int(math.ceil(bb[:, 3].max() / px)))
                if wi1 <= wi0 or wj1 <= wj0: continue
                tl = sorted(paths[t] for t in tq)
                sig_src = dict(v=BUILDER_VERSION, key=sv['key'], st=st, cell=name, px=px, units=usig,
                               groups=[{k: v for k, v in g.items() if k in ('product', 'enabled', 'vertical', 'expect_res')} for g in sv['groups']],
                               tiles=[[p, tiles[p]['size'], tiles[p]['mtime'], tiles[p]['vfactor']] for p in tl])
                sig = hashlib.sha1(json.dumps(sig_src, sort_keys=True).encode()).hexdigest()
                unit_area = float(area[us].sum())
                jobs.append(dict(key=sv['key'], state=st, cell=name, lat0=la, lon0=lo, px=px, window=[wi0, wi1, wj0, wj1],
                                 units=[int(u) for u in us], tiles=tl, sig=sig, unit_area_m2=unit_area,
                                 est_unit_px=unit_area / (px * math.cos(math.radians(la + 0.25))) ** 2))
    return jobs


# ================================================================ building one elevation file
class Raster:
    """Rasterise unit polygons (pixel-centre rule) to FID_CMU on a chunk grid, with GDAL in memory."""
    drv_v = ogr.GetDriverByName('Memory') if ogr.GetDriverByName('Memory') else ogr.GetDriverByName('MEM')
    srs = osr.SpatialReference(); srs.ImportFromEPSG(3857); srs.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)

    @staticmethod
    def fids(geoms, fids, x0, y1, w, h, px):
        ds = gdal.GetDriverByName('MEM').Create('', w, h, 1, gdal.GDT_Int32)
        ds.SetGeoTransform((x0, px, 0, y1, 0, -px)); ds.SetSpatialRef(Raster.srs)
        b = ds.GetRasterBand(1); b.Fill(-1)
        vds = Raster.drv_v.CreateDataSource('u'); lyr = vds.CreateLayer('u', srs=Raster.srs, geom_type=ogr.wkbMultiPolygon)
        lyr.CreateField(ogr.FieldDefn('fid', ogr.OFTInteger))
        order = np.argsort(fids, kind='stable')
        dfn = lyr.GetLayerDefn()
        for k in order:
            g = geoms[k]
            if g is None or g.is_empty: continue
            f = ogr.Feature(dfn); f.SetField('fid', int(fids[k])); f.SetGeometry(ogr.CreateGeometryFromWkb(shapely.to_wkb(g))); lyr.CreateFeature(f)
        gdal.RasterizeLayer(ds, [1], lyr, options=['ATTRIBUTE=fid'])
        a = b.ReadAsArray()
        ds = None; vds = None
        return a


def pixel_area_m2(x, y, px, tr):
    """Ground area (EPSG:5070 m2) of one px x px EPSG:3857 pixel at (x, y)."""
    pts = tr.TransformPoints([(x, y), (x + px, y), (x + px, y + px), (x, y + px)])
    xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
    return 0.5 * abs(sum(xs[i] * ys[(i + 1) % 4] - xs[(i + 1) % 4] * ys[i] for i in range(4)))


def hist_percentiles(hist, qs):
    c = np.cumsum(hist); n = c[-1]
    if n == 0: return [None for _ in qs]
    out = []
    for q in qs:
        k = int(np.searchsorted(c, q / 100.0 * n)); out.append(round(HIST_LO + (k + 0.5) * HIST_STEP, 3))
    return out


def build_one(job, chunk=1024, force=False):
    """Warp, cut and write one elevation COG; returns its manifest (also written to manifest/<key>/<ST>_<cell>.json)."""
    t0 = time.time()
    px = job['px']; st = job['state']; name = job['cell']
    out = os.path.join(ROOT, 'cog', job['key'], f'{name}.tif')
    man_path = os.path.join(ROOT, 'manifest', job['key'], f'{name}.json')
    if not force and os.path.exists(man_path):
        m = json.load(open(man_path))
        if m.get('signature') == job['sig'] and (m.get('empty') or (os.path.exists(out) and os.path.getsize(out) == m.get('bytes'))):
            m['_skipped'] = True; return m
    tiles = json.load(open(os.path.join(ROOT, 'work', 'tiles', f'{job["key"]}.json')))['tiles']
    fid_all, geom_all, area_all = units_of(st)
    ug = geom_all[job['units']]; uf = fid_all[job['units']]
    wi0, wi1, wj0, wj1 = job['window']
    W, H = wi1 - wi0, wj1 - wj0
    x0, y1 = wi0 * px, wj1 * px
    utree = shapely.STRtree(ug)
    tl = job['tiles']
    tfp = [shapely.Polygon(tiles[p]['footprint']) for p in tl]
    ttree = shapely.STRtree(tfp)
    # CRS groups: (group order, horizontal CRS) -> tile indices
    groups = {}
    for k, p in enumerate(tl):
        groups.setdefault((tiles[p]['group'], tiles[p]['hcrs']), []).append(k)
    gkeys = sorted(groups)
    os.makedirs(os.path.join(ROOT, 'tmp'), exist_ok=True)
    tmp = os.path.join(ROOT, 'tmp', f'{job["key"]}__{name}.{os.getpid()}.tif')
    tds = gdal.GetDriverByName('GTiff').Create(tmp, W, H, 1, gdal.GDT_Float32,
                                               ['TILED=YES', 'BLOCKXSIZE=512', 'BLOCKYSIZE=512', 'COMPRESS=ZSTD', 'ZSTD_LEVEL=1', 'SPARSE_OK=TRUE', 'BIGTIFF=YES'])
    tds.SetGeoTransform((x0, px, 0, y1, 0, -px))
    srs3857 = osr.SpatialReference(); srs3857.ImportFromEPSG(3857); tds.SetSpatialRef(srs3857)
    tb = tds.GetRasterBand(1); tb.SetNoDataValue(NODATA)
    s5070 = osr.SpatialReference(); s5070.ImportFromEPSG(5070); s5070.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    s3857 = srs3857.Clone(); s3857.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr5070 = osr.CoordinateTransformation(s3857, s5070)
    nfid = int(fid_all.max()) + 2
    unit_px = np.zeros(nfid, np.int64); valid_px = np.zeros(nfid, np.int64); valid_area = np.zeros(nfid, np.float64)
    hist = np.zeros(int(round((HIST_HI - HIST_LO) / HIST_STEP)) + 1, np.int64)
    nvalid = 0; vsum = 0.0; vmin = np.inf; vmax = -np.inf
    dbb = [None, None, None, None]                     # global i0, i1, j0, j1 of valid pixels
    covcells = set(); overlap_px = 0; overlap_maxdiff = 0.0
    chunks_total = chunks_units = chunks_warped = chunks_data = 0
    tiles_used = set(); open_ds = {}
    SB = 4 * chunk                                     # super-block order keeps the source blocks in GDAL's cache
    for sr in range(0, H, SB):
        for sc in range(0, W, SB):
            for r0 in range(sr, min(sr + SB, H), chunk):
                for c0 in range(sc, min(sc + SB, W), chunk):
                    chunks_total += 1
                    cw, chh = min(chunk, W - c0), min(chunk, H - r0)
                    cx0, cy1 = x0 + c0 * px, y1 - r0 * px
                    cbox = shapely.box(cx0, cy1 - chh * px, cx0 + cw * px, cy1)
                    ui = utree.query(cbox, predicate='intersects')
                    if len(ui) == 0: continue
                    cg = shapely.clip_by_rect(ug[ui], cx0 - px, cy1 - (chh + 1) * px, cx0 + (cw + 1) * px, cy1 + px)
                    fidc = Raster.fids(cg, uf[ui], cx0, cy1, cw, chh, px)
                    um = fidc >= 0
                    if not um.any(): continue
                    chunks_units += 1
                    pa = pixel_area_m2(cx0 + cw * px / 2, cy1 - chh * px / 2, px, tr5070)
                    unit_px += np.bincount(fidc[um], minlength=nfid)[:nfid]
                    rows = np.where(um.any(axis=1))[0]; cols = np.where(um.any(axis=0))[0]
                    rr0, rr1, cc0, cc1 = int(rows[0]), int(rows[-1]) + 1, int(cols[0]), int(cols[-1]) + 1
                    sx0, sy1 = cx0 + cc0 * px, cy1 - rr0 * px
                    sx1, sy0 = cx0 + cc1 * px, cy1 - rr1 * px
                    ti = ttree.query(shapely.box(sx0 - 2 * px, sy0 - 2 * px, sx1 + 2 * px, sy1 + 2 * px), predicate='intersects')
                    if len(ti) == 0: continue
                    sub = np.full((rr1 - rr0, cc1 - cc0), NODATA, np.float32); have = np.zeros(sub.shape, bool)
                    tiset = set(ti.tolist())
                    for gk in gkeys:
                        gt_idx = [k for k in groups[gk] if k in tiset]
                        if not gt_idx: continue
                        srcs = []
                        for k in gt_idx:
                            p = tl[k]
                            if p not in open_ds:
                                if len(open_ds) > 48: open_ds.clear()
                                open_ds[p] = gdal.Open(p)
                            srcs.append(open_ds[p])
                        # -novshift: GDAL >= 3.5 would itself convert the elevations of a tile whose header has a vertical CRS
                        # (e.g. NAVD88 height (ftUS) -> m); the conversion is done once, explicitly, with the tile's vfactor below
                        # (tested 2026-12-18: without it the feet surveys came out x 0.3048 twice)
                        wo = gdal.WarpOptions(options=['-novshift'], format='MEM', outputBounds=(sx0, sy0, sx1, sy1), xRes=px, yRes=px, dstSRS='EPSG:3857',
                                              resampleAlg='bilinear', dstNodata=NODATA, outputType=gdal.GDT_Float32, multithread=False,
                                              warpMemoryLimit=256 * 1024 * 1024, warpOptions=['INIT_DEST=NO_DATA'])
                        wds = gdal.Warp('', srcs, options=wo)
                        a = wds.GetRasterBand(1).ReadAsArray(); wds = None
                        ok = (a != NODATA) & np.isfinite(a)
                        if not ok.any(): continue
                        vf = tiles[tl[gt_idx[0]]]['vfactor']
                        if any(abs(tiles[tl[k]]['vfactor'] - vf) > 1e-12 for k in gt_idx): raise RuntimeError('mixed vertical units in one CRS group')
                        if vf != 1.0: a = np.where(ok, a * np.float32(vf), a).astype(np.float32)
                        both = ok & have
                        if both.any():
                            overlap_px += int(both.sum()); overlap_maxdiff = max(overlap_maxdiff, float(np.abs(a[both] - sub[both]).max()))
                        fill = ok & ~have
                        sub[fill] = a[fill]; have |= fill
                        for k in gt_idx: tiles_used.add(tl[k])
                    chunks_warped += 1
                    full = np.full((chh, cw), NODATA, np.float32)
                    full[rr0:rr1, cc0:cc1] = sub
                    full[~um] = NODATA
                    v = full != NODATA
                    if not v.any(): continue
                    chunks_data += 1
                    vals = full[v]
                    nvalid += vals.size; vsum += float(vals.sum(dtype=np.float64)); vmin = min(vmin, float(vals.min())); vmax = max(vmax, float(vals.max()))
                    hi = np.clip(((vals - HIST_LO) / HIST_STEP).astype(np.int64), 0, len(hist) - 1); hist += np.bincount(hi, minlength=len(hist))
                    vc = np.bincount(fidc[v], minlength=nfid)[:nfid]; valid_px += vc; valid_area += vc * pa
                    rr, cc = np.nonzero(v)
                    gi0, gi1 = wi0 + c0 + int(cc.min()), wi0 + c0 + int(cc.max()) + 1
                    gj1, gj0 = wj1 - r0 - int(rr.min()), wj1 - r0 - int(rr.max()) - 1
                    dbb = [gi0 if dbb[0] is None else min(dbb[0], gi0), gi1 if dbb[1] is None else max(dbb[1], gi1),
                           gj0 if dbb[2] is None else min(dbb[2], gj0), gj1 if dbb[3] is None else max(dbb[3], gj1)]
                    covcells.update(cov_ids(x2lon(cx0 + (cc + 0.5) * px), y2lat(cy1 - (rr + 0.5) * px)))
                    tb.WriteArray(full, c0, r0)
    tb.FlushCache(); tds = None; tb = None
    open_ds.clear()
    rec = dict(survey=job['key'], state=st, cell=name, px=px, crs='EPSG:3857', builder=BUILDER_VERSION, signature=job['sig'],
               gdal=gdal.__version__, window=job['window'], chunk=chunk,
               chunks=dict(total=chunks_total, with_units=chunks_units, warped=chunks_warped, with_data=chunks_data),
               group_overlap=dict(pixels=overlap_px, max_abs_diff_m=round(overlap_maxdiff, 4)),
               units_in_cell=len(job['units']), unit_area_m2=round(job['unit_area_m2'], 1))
    tile_recs = []
    for p in tl:
        t = tiles[p]
        tile_recs.append(dict(path=p, copies=t.get('copies', []), product=t['product'], tile_id=t['tile_id'], size=t['size'], mtime=t['mtime'],
                              birth=t.get('birth'), downloaded=day(t.get('birth') or t['mtime']),
                              birth_mtime_gap_days=round(abs(t['mtime'] - t['birth']) / 86400, 3) if t.get('birth') else None,
                              hcrs=t['hcrs'], vfactor=t['vfactor'], vsource=t['vsource'], nodata=t['nodata'], res=t['res'],
                              used=p in tiles_used))
    rec['source_tiles'] = tile_recs
    dl = sorted(t['downloaded'] for t in tile_recs if t['used'] and t['downloaded'])
    rec['downloaded'] = dict(first=dl[0] if dl else None, last=dl[-1] if dl else None,
                             flagged=[t['path'] for t in tile_recs if t['used'] and t['birth_mtime_gap_days'] and t['birth_mtime_gap_days'] > 2])
    rec['feet_to_metre'] = sorted({t['vfactor'] for t in tile_recs if t['used']})
    if nvalid == 0:
        os.remove(tmp)
        rec.update(empty=True, valid_pixels=0, seconds=round(time.time() - t0, 1), peak_rss_mb=peak_rss_mb(), built=time.strftime('%Y-%m-%dT%H:%M:%S'))
        if os.path.exists(out): log(f'WARNING {out} exists but the cell is now empty: left in place, not listed by the index')
        atomic_json(rec, man_path); return rec
    # crop to the data and write the COG
    ci0, ci1, cj0, cj1 = dbb
    src_win = [ci0 - wi0, wj1 - cj1, ci1 - ci0, cj1 - cj0]
    os.makedirs(os.path.dirname(out), exist_ok=True)
    tmp_cog = out + f'.{os.getpid()}.tmp'
    gdal.Translate(tmp_cog, tmp, options=gdal.TranslateOptions(format='COG', srcWin=src_win, creationOptions=[
        'COMPRESS=DEFLATE', 'PREDICTOR=FLOATING_POINT', 'BLOCKSIZE=512', 'OVERVIEW_RESAMPLING=AVERAGE', 'SPARSE_OK=TRUE',
        'BIGTIFF=IF_SAFER', 'NUM_THREADS=1']))
    os.replace(tmp_cog, out); os.remove(tmp)
    ds = gdal.Open(out); gt = ds.GetGeoTransform(); ovr = ds.GetRasterBand(1).GetOverviewCount(); w, h = ds.RasterXSize, ds.RasterYSize; ds = None
    p2, p50, p98 = hist_percentiles(hist, [2, 50, 98])
    fx0, fy1 = gt[0], gt[3]; fx1, fy0 = fx0 + w * px, fy1 - h * px
    present = np.nonzero(unit_px)[0]
    rec.update(empty=False, path=os.path.relpath(out, os.path.join(ROOT, 'cog')), bytes=os.path.getsize(out), width=w, height=h, overviews=ovr,
               geotransform=list(gt), bbox3857=[fx0, fy0, fx1, fy1],
               bbox=[round(float(x2lon(fx0)), 6), round(float(y2lat(fy0)), 6), round(float(x2lon(fx1)), 6), round(float(y2lat(fy1)), 6)],
               valid_pixels=int(nvalid), mean=round(vsum / nvalid, 4), min=round(vmin, 3), max=round(vmax, 3), p2=p2, p50=p50, p98=p98,
               units={str(int(f)): [int(unit_px[f]), int(valid_px[f]), round(float(valid_area[f]), 2)] for f in present},
               units_fields=['unit_px', 'valid_px', 'valid_area_m2'], cov_cells=sorted([list(c) for c in covcells]),
               seconds=round(time.time() - t0, 1), peak_rss_mb=peak_rss_mb(), built=time.strftime('%Y-%m-%dT%H:%M:%S'))
    atomic_json(rec, man_path)
    return rec


def _run_job(args):
    job, chunk, force = args
    try:
        return build_one(job, chunk=chunk, force=force)
    except Exception as e:
        return dict(survey=job['key'], cell=job['cell'], error=f'{type(e).__name__}: {e}', trace=traceback.format_exc())


# ================================================================ reused files: scan (coverage) and Z*
TIDAL_VALUES_V1 = '[MSL in cm NAVD88, MHW in cm above local MSL, source code]'   # header 'values' of scripts/build_lidar_tidal.py


def load_tidal(st, tidal_dir):
    """Per-unit MSL (m NAVD88) and MHW (m above MSL) arrays indexed by FID_CMU from tidal/<ST>.json.
    Layout of scripts/build_lidar_tidal.py (2026-12-18): {"header": {"state", "epoch": "1983-2001", "values": "[MSL in cm NAVD88, MHW in
    cm above local MSL, source code]; ..."}, "units": {"<FID_CMU>": [msl_cm, mhw_cm, code]}}. Also accepted: {"fields": [...],
    "units": {fid: [...]}} with field names msl_navd88_[cm|m] and mhw_above_msl_[cm|m] or mhw_navd88_[cm|m] (MHW above MSL = MHW
    NAVD88 - MSL NAVD88), or {"units": {fid: {name: value}}}. Anything else stops the run."""
    path = os.path.join(tidal_dir, f'{st}.json')
    if not os.path.exists(path): return None
    d = json.load(open(path)); units = d.get('units', d)
    fields = d.get('fields')
    hdr = d.get('header') or {}
    if hdr:
        if hdr.get('state') not in (None, st): raise RuntimeError(f'{path}: header state {hdr.get("state")} is not {st}')
        if hdr.get('epoch') not in (None, '1983-2001'): raise RuntimeError(f'{path}: tidal epoch {hdr.get("epoch")}, expected 1983-2001')
        if fields is None and str(hdr.get('values', '')).startswith(TIDAL_VALUES_V1):
            fields = ['msl_navd88_cm', 'mhw_above_msl_cm', 'source_code']
    def pick(names, rowd):
        for n in names:
            for suf, sc in (('_cm', 0.01), ('_m', 1.0), ('', 1.0)):
                if n + suf in rowd: return rowd[n + suf], sc, n + suf
        return None, None, None
    maxf = max(int(k) for k in units) if units else -1
    msl = np.full(maxf + 2, np.nan); mhw = np.full(maxf + 2, np.nan)
    used = set()
    for k, row in units.items():
        if fields is None and not isinstance(row, dict):
            raise RuntimeError(f'{path}: unit rows are lists but the file names no field order (no "fields", unknown header "values")')
        rowd = dict(zip(fields, row)) if fields is not None else row
        m, ms, mn = pick(['msl_navd88', 'msl'], rowd)
        h, hs, hn = pick(['mhw_above_msl', 'mhw_msl', 'mhw'], rowd)
        hn2 = None
        if h is None:
            h2, hs2, hn2 = pick(['mhw_navd88'], rowd)
            if h2 is not None and m is not None: h = h2 * hs2 - m * ms; hs = 1.0; hn = hn2 + ' - ' + mn
        if m is None or h is None: continue
        if mn: used.add(mn)
        if hn: used.add(hn)
        msl[int(k)] = float(m) * ms; mhw[int(k)] = float(h) * hs
    if not used: raise RuntimeError(f'{path}: no MSL / MHW fields recognised (fields {fields}); extend load_tidal')
    # sha256: the whole file (a record); values_sha256: state, epoch and the MSL / MHW of every unit, the only things Z* depends on
    # (lidar_tide_values.py; used in the Z* signature since 2026-12-18, so a new header alone does not make the Z* files out of date)
    return dict(path=path, sha256=sha256(path), values_sha256=TV.values_sha256(d), msl=msl, mhw=mhw, fields=sorted(used), n=int(np.isfinite(msl).sum()))


def scan_file(path, st, zstar_out=None, tidal=None, chunk=1024):
    """Read a finished elevation file chunk by chunk (empty chunks skipped through the COG block index), rasterise the state's units
    on its grid, and return coverage, statistics and checks; with zstar_out, also write the Z* COG on the same grid."""
    t0 = time.time()
    ds = gdal.Open(path); b = ds.GetRasterBand(1); gt = ds.GetGeoTransform(); W, H = ds.RasterXSize, ds.RasterYSize
    px = gt[1]; nd = b.GetNoDataValue()
    assert abs(gt[1] + gt[5]) < 1e-9 and gt[2] == 0 and gt[4] == 0, 'square north-up pixels expected'
    fid_all, geom_all, _ = units_of(st)
    utree = shapely.STRtree(geom_all)
    nfid = int(fid_all.max()) + 2
    s3857 = osr.SpatialReference(); s3857.ImportFromEPSG(3857); s3857.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    s5070 = osr.SpatialReference(); s5070.ImportFromEPSG(5070); s5070.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    tr5070 = osr.CoordinateTransformation(s3857, s5070)
    unit_px = np.zeros(nfid, np.int64); valid_px = np.zeros(nfid, np.int64); valid_area = np.zeros(nfid, np.float64)
    hist = np.zeros(int(round((HIST_HI - HIST_LO) / HIST_STEP)) + 1, np.int64)
    zhist = np.zeros(65536, np.int64)
    n_valid = n_outside = n_z = n_notide = n_clip = 0
    dbb = [None, None, None, None]; covcells = set(); chunks_data = 0; bad_values = 0
    zb = None
    if zstar_out:
        os.makedirs(os.path.dirname(zstar_out), exist_ok=True)
        ztmp = zstar_out + f'.{os.getpid()}.gtiff.tmp'
        zds = gdal.GetDriverByName('GTiff').Create(ztmp, W, H, 1, gdal.GDT_Int16,
                                                   ['TILED=YES', 'BLOCKXSIZE=512', 'BLOCKYSIZE=512', 'COMPRESS=ZSTD', 'ZSTD_LEVEL=1', 'SPARSE_OK=TRUE', 'BIGTIFF=YES'])
        zds.SetGeoTransform(gt); zds.SetProjection(ds.GetProjection()); zb = zds.GetRasterBand(1); zb.SetNoDataValue(Z_NODATA)
    for r0 in range(0, H, chunk):
        for c0 in range(0, W, chunk):
            cw, chh = min(chunk, W - c0), min(chunk, H - r0)
            flags, pct = b.GetDataCoverageStatus(c0, r0, cw, chh)
            if flags == gdal.GDAL_DATA_COVERAGE_STATUS_EMPTY: continue
            a = b.ReadAsArray(c0, r0, cw, chh)
            v = (a != nd) & np.isfinite(a)
            if not v.any(): continue
            chunks_data += 1
            cx0, cy1 = gt[0] + c0 * px, gt[3] - r0 * px
            ui = utree.query(shapely.box(cx0, cy1 - chh * px, cx0 + cw * px, cy1), predicate='intersects')
            if len(ui):
                cg = shapely.clip_by_rect(geom_all[ui], cx0 - px, cy1 - (chh + 1) * px, cx0 + (cw + 1) * px, cy1 + px)
                fidc = Raster.fids(cg, fid_all[ui], cx0, cy1, cw, chh, px)
            else:
                fidc = np.full(a.shape, -1, np.int32)
            um = fidc >= 0
            pa = pixel_area_m2(cx0 + cw * px / 2, cy1 - chh * px / 2, px, tr5070)
            unit_px += np.bincount(fidc[um], minlength=nfid)[:nfid]
            vin = v & um
            n_valid += int(v.sum()); n_outside += int((v & ~um).sum())
            vals = a[v]
            bad_values += int(((vals < -50) | (vals > 250)).sum())
            hi = np.clip(((vals - HIST_LO) / HIST_STEP).astype(np.int64), 0, len(hist) - 1); hist += np.bincount(hi, minlength=len(hist))
            vc = np.bincount(fidc[vin], minlength=nfid)[:nfid]; valid_px += vc; valid_area += vc * pa
            rr, cc = np.nonzero(v)
            gi0, gi1 = c0 + int(cc.min()), c0 + int(cc.max()) + 1; gr0, gr1 = r0 + int(rr.min()), r0 + int(rr.max()) + 1
            dbb = [gi0 if dbb[0] is None else min(dbb[0], gi0), gi1 if dbb[1] is None else max(dbb[1], gi1),
                   gr0 if dbb[2] is None else min(dbb[2], gr0), gr1 if dbb[3] is None else max(dbb[3], gr1)]
            if vin.any():
                rr2, cc2 = np.nonzero(vin)
                covcells.update(cov_ids(x2lon(cx0 + (cc2 + 0.5) * px), y2lat(cy1 - (rr2 + 0.5) * px)))
            if zb is not None:
                z = np.full(a.shape, Z_NODATA, np.int16)
                if vin.any():
                    f = fidc[vin]
                    ms = np.where(f < len(tidal['msl']), tidal['msl'][np.minimum(f, len(tidal['msl']) - 1)], np.nan)
                    mh = np.where(f < len(tidal['mhw']), tidal['mhw'][np.minimum(f, len(tidal['mhw']) - 1)], np.nan)
                    ok = np.isfinite(ms) & np.isfinite(mh) & (mh > 0)
                    n_notide += int((~ok).sum())
                    zz = (a[vin][ok].astype(np.float64) - ms[ok]) / mh[ok] * 1000.0
                    zr = np.rint(zz)
                    n_clip += int(((zr > 32767) | (zr < -32767)).sum())
                    zr = np.clip(zr, -32767, 32767).astype(np.int16)
                    tmpz = np.full(int(vin.sum()), Z_NODATA, np.int16); tmpz[ok] = zr
                    z[vin] = tmpz
                    n_z += int(ok.sum())
                    zhist += np.bincount(zr.astype(np.int64) + 32768, minlength=65536)
                    zb.WriteArray(z, c0, r0)
    res = dict(path=path, state=st, px=px, width=W, height=H, geotransform=list(gt), valid_pixels=n_valid, valid_outside_units=n_outside,
               values_outside_minus50_250=bad_values, chunks_with_data=chunks_data, seconds=round(time.time() - t0, 1))
    if n_valid:
        p2, p50, p98 = hist_percentiles(hist, [2, 50, 98])
        x0 = gt[0] + dbb[0] * px; x1 = gt[0] + dbb[1] * px; y1 = gt[3] - dbb[2] * px; y0 = gt[3] - dbb[3] * px
        res.update(p2=p2, p50=p50, p98=p98, data_bbox3857=[x0, y0, x1, y1],
                   data_bbox=[round(float(x2lon(x0)), 6), round(float(y2lat(y0)), 6), round(float(x2lon(x1)), 6), round(float(y2lat(y1)), 6)])
    present = np.nonzero(unit_px)[0]
    res['units'] = {str(int(f)): [int(unit_px[f]), int(valid_px[f]), round(float(valid_area[f]), 2)] for f in present if valid_px[f] > 0}
    res['units_fields'] = ['unit_px', 'valid_px', 'valid_area_m2']
    res['cov_cells'] = sorted([list(c) for c in covcells])
    if zb is not None:
        zb.FlushCache(); zds = None; zb = None
        tmp_cog = zstar_out + f'.{os.getpid()}.tmp'
        gdal.Translate(tmp_cog, ztmp, options=gdal.TranslateOptions(format='COG', creationOptions=[
            'COMPRESS=DEFLATE', 'PREDICTOR=STANDARD', 'BLOCKSIZE=512', 'OVERVIEW_RESAMPLING=AVERAGE', 'SPARSE_OK=TRUE', 'BIGTIFF=IF_SAFER', 'NUM_THREADS=1']))
        os.replace(tmp_cog, zstar_out); os.remove(ztmp)
        c = np.cumsum(zhist)
        zp = [None, None, None]
        if c[-1]:
            zp = [round((int(np.searchsorted(c, q * c[-1])) - 32768) / 1000.0, 3) for q in (0.02, 0.5, 0.98)]
        res['zstar'] = dict(path=zstar_out, bytes=os.path.getsize(zstar_out), pixels=n_z, no_tide_levels=n_notide, clipped=n_clip,
                            outside_units=n_outside, p2=zp[0], p50=zp[1], p98=zp[2],
                            tidal=dict(path=tidal['path'], sha256=tidal['sha256'], values_sha256=tidal['values_sha256'], fields=tidal['fields']))
    ds = None
    res['seconds'] = round(time.time() - t0, 1); res['peak_rss_mb'] = peak_rss_mb()
    return res


def reused_access_date(r):
    mp = os.path.join(SERVED_MA_META, r['file'].replace('.tif', '_metadata.json'))
    m = json.load(open(mp))
    return m['processing_date'][:10], mp, m


def scan_reused(r, force=False):
    src = os.path.join(SERVED_MA, r['file'])
    man = os.path.join(ROOT, 'manifest', 'reused', r['key'], r['file'].replace('.tif', '.json'))
    sig = [BUILDER_VERSION, file_sig(src), units_signature()]
    if not force and os.path.exists(man):
        m = json.load(open(man))
        if m.get('signature') == sig: m['_skipped'] = True; return m
    res = scan_file(src, r['state'])
    acc, mp, meta = reused_access_date(r)
    res.update(survey=r['key'], file=r['file'], served_path=f'../../lidar/{r["file"]}', bytes=os.path.getsize(src), signature=sig,
               downloaded=dict(first=acc, last=acc, rule=f'processing_date of {mp}'), source_metadata=meta, builder=BUILDER_VERSION,
               built=time.strftime('%Y-%m-%dT%H:%M:%S'))
    atomic_json(res, man)
    return res


def _run_scan(args):
    kind, item, force, tidal_dir = args
    try:
        if kind == 'reused': return scan_reused(item, force=force)
        return zstar_one(item, tidal_dir, force=force)
    except Exception as e:
        return dict(item=str(item), error=f'{type(e).__name__}: {e}', trace=traceback.format_exc())


def zstar_targets():
    """(survey key, state, elevation path, Z* path, manifest path) for every built file and every reused file."""
    out = []
    for m in sorted(glob.glob(os.path.join(ROOT, 'manifest', '*', '*.json'))):
        if '/manifest/reused/' in m or '/manifest/zstar/' in m: continue
        r = json.load(open(m))
        if r.get('empty') or r.get('error'): continue
        ep = os.path.join(ROOT, 'cog', r['path'])
        out.append((r['survey'], r['state'], ep, os.path.join(ROOT, 'cog', 'zstar', r['survey'], os.path.basename(ep)),
                    os.path.join(ROOT, 'manifest', 'zstar', r['survey'], os.path.basename(ep).replace('.tif', '.json'))))
    for r in REUSED:
        out.append((r['key'], r['state'], os.path.join(SERVED_MA, r['file']), os.path.join(ROOT, 'cog', 'zstar', r['key'], r['file']),
                    os.path.join(ROOT, 'manifest', 'zstar', r['key'], r['file'].replace('.tif', '.json'))))
    return out


def zstar_sig(ep, tid):
    """Signature of a Z* file: builder version, its elevation file (size, mtime), the VALUES of its tide table, the unit source."""
    return [BUILDER_VERSION, file_sig(ep), ZSIG_TIDE + tid['values_sha256'], units_signature()]


def zstar_status(target, tid, force=False):
    """('current' | 'migrate' | 'build', manifest or None). 'migrate': the manifest was signed before 2026-12-18 with the whole-file
    checksum of this very table (the table it was computed from is still the one on disk): re-signed with the values, no rebuild."""
    key, st, ep, zp, mp = target
    if force or not (os.path.exists(mp) and os.path.exists(zp)): return 'build', None
    m = json.load(open(mp))
    if os.path.getsize(zp) != (m.get('zstar') or {}).get('bytes'): return 'build', m
    if m.get('signature') == zstar_sig(ep, tid): return 'current', m
    if m.get('signature') == [BUILDER_VERSION, file_sig(ep), tid['sha256'], units_signature()]: return 'migrate', m
    return 'build', m


def zstar_migrate(target, tid, m):
    """Re-sign a Z* manifest whose file was computed from the current table (same whole-file checksum) with the table's values."""
    key, st, ep, zp, mp = target
    old = m['signature']
    m['signature'] = zstar_sig(ep, tid)
    m['zstar']['tidal']['values_sha256'] = tid['values_sha256']
    m['signature_migrated'] = dict(on=time.strftime('%Y-%m-%dT%H:%M:%S'), old_signature=old,
                                   why='Z* signature changed from the whole-file sha256 of the tide table to the checksum of its values '
                                       '(lidar_tide_values.py); the file was computed from this very table (same file sha256), so it was not rebuilt')
    atomic_json(m, mp)
    return m


def zstar_one(target, tidal_dir, force=False):
    key, st, ep, zp, mp = target
    tid = load_tidal(st, tidal_dir)
    if tid is None: return dict(survey=key, path=ep, skipped=f'no tide table {os.path.join(tidal_dir, st + ".json")}')
    sig = zstar_sig(ep, tid)
    status, m = zstar_status(target, tid, force=force)
    if status == 'current': m['_skipped'] = True; return m
    if status == 'migrate': m = zstar_migrate(target, tid, m); m['_skipped'] = True; m['_migrated'] = True; return m
    res = scan_file(ep, st, zstar_out=zp, tidal=tid)
    res.update(survey=key, signature=sig, built=time.strftime('%Y-%m-%dT%H:%M:%S'), builder=BUILDER_VERSION,
               zstar_rel=os.path.relpath(zp, os.path.join(ROOT, 'cog')))
    res.pop('units', None)
    atomic_json(res, mp)
    return res


# ================================================================ main
def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--root', default=ROOT)
    ap.add_argument('--surveys', default='', help='comma-separated survey keys (default: all)')
    ap.add_argument('--cells', default='', help='comma-separated cells (ST_nNNNwNNNN or key:ST_nNNNwNNNN)')
    ap.add_argument('--plan', action='store_true', help='list the jobs and stop')
    ap.add_argument('--dry-run', action='store_true', help='with --plan: use the cached tile index as it is')
    ap.add_argument('--workers', type=int, default=4)
    ap.add_argument('--chunk', type=int, default=1024)
    ap.add_argument('--force', action='store_true')
    ap.add_argument('--reused', action='store_true', help='scan the reused Massachusetts files (coverage, statistics)')
    ap.add_argument('--zstar', action='store_true', help='write the Z* files of every built and reused elevation file')
    ap.add_argument('--tidal-dir', default=TIDAL_DIR)
    a = ap.parse_args()
    if a.chunk % 512: sys.exit('--chunk must be a multiple of 512 (the COG block size)')
    workers = max(1, min(a.workers, MAX_WORKERS))
    if a.root != ROOT: sys.exit('--root is fixed to ' + ROOT + ' in this version')
    prepare_units()
    if not a.plan: clean_stale_temps()
    if a.zstar:
        targets = zstar_targets()
        if a.surveys: targets = [t for t in targets if t[0] in a.surveys.split(',')]
        if a.cells: targets = [t for t in targets if os.path.basename(t[2]).replace('.tif', '') in a.cells.split(',')]
        log(f'Z*: {len(targets)} files, tide tables in {a.tidal_dir}, {workers} workers')
        # up-to-date checks here (cheap: a stat per file and the tables' checksums); only the files to (re)build go to the workers
        tides = {st: load_tidal(st, a.tidal_dir) for st in sorted({t[1] for t in targets})}
        todo = []; counts = collections.Counter()
        for t in targets:
            tid = tides.get(t[1])
            if tid is None: counts['no tide table'] += 1; log(f'skipped {t[0]} {os.path.basename(t[2])}: no tide table {t[1]}.json'); continue
            status, m = zstar_status(t, tid, force=a.force)
            if status == 'migrate': zstar_migrate(t, tid, m)
            if status == 'build': todo.append(t)
            counts[status] += 1
        log(f'Z*: {counts["current"]} up to date, {counts["migrate"]} re-signed with the tide-table values (no rebuild), '
            f'{counts["build"]} to build' + (f', {counts["no tide table"]} without a tide table' if counts['no tide table'] else ''))
        if todo:
            run_pool(_run_scan, [('zstar', t, a.force, a.tidal_dir) for t in todo], workers, lambda r: f'{r.get("survey")} {os.path.basename(r.get("path", "?"))}')
        return
    if a.reused:
        items = [r for r in REUSED if not a.surveys or r['key'] in a.surveys.split(',')]
        log(f'scanning {len(items)} reused files from {SERVED_MA}, {workers} workers')
        run_pool(_run_scan, [('reused', r, a.force, a.tidal_dir) for r in items], workers, lambda r: f'{r.get("survey")} {r.get("file")}')
        return
    keys = a.surveys.split(',') if a.surveys else [s['key'] for s in SURVEYS]
    bad = [k for k in keys if k not in SURVEY]
    if bad: sys.exit(f'unknown survey keys: {bad}')
    cells = set(c for c in a.cells.split(',') if c) or None
    jobs = plan_jobs([SURVEY[k] for k in keys], cells=cells, refresh=not (a.plan and a.dry_run))
    jobs.sort(key=lambda j: -j['est_unit_px'])
    if a.plan:
        tot = {}
        for j in jobs:
            t = tot.setdefault(j['key'], [0, 0, 0.0, set()])
            t[0] += 1; t[1] += len(j['tiles']); t[2] += j['est_unit_px']; t[3].update(j['tiles'])
            print(f'{j["key"]:34s} {j["cell"]:14s} units {len(j["units"]):5d} tiles {len(j["tiles"]):4d} window {j["window"][1]-j["window"][0]:6d} x {j["window"][3]-j["window"][2]:6d}  unit px {j["est_unit_px"]/1e6:8.2f} M')
        print('--- totals')
        for k, t in tot.items(): print(f'{k:34s} files {t[0]:4d}  tiles {len(t[3]):5d}  unit pixels {t[2]/1e6:9.1f} M')
        atomic_json(dict(built=time.strftime('%Y-%m-%dT%H:%M:%S'), jobs=[{k: v for k, v in j.items() if k != 'units'} | {'n_units': len(j['units'])} for j in jobs]),
                    os.path.join(ROOT, 'work', 'plan.json'))
        return
    log(f'{len(jobs)} jobs, {workers} workers')
    run_pool(_run_job, [(j, a.chunk, a.force) for j in jobs], workers, lambda r: f'{r.get("survey")} {r.get("cell")}')


def clean_stale_temps():
    """Remove temporary files left by an interrupted run: their names carry the writing process id; files of live processes stay."""
    pats = [os.path.join(ROOT, 'tmp', '*.tif'), os.path.join(ROOT, 'cog', '**', '*.tmp')]
    for p in [f for pat in pats for f in glob.glob(pat, recursive=True)]:
        m = re.search(r'\.(\d+)\.(?:tif|tmp|gtiff\.tmp)$', p)
        if not m: continue
        try: os.kill(int(m.group(1)), 0); continue          # still running
        except ProcessLookupError: pass
        except PermissionError: continue
        os.remove(p); log(f'removed stale temporary file {p}')


def run_pool(fn, items, workers, label, poll_s=5.0):
    """Every item runs in a fresh worker process (also with --workers 1), so its peak memory is its own and a crash stays local.
    Items are submitted one at a time, at most `workers` in flight (CLAUDE.md 5E): before each new item and every poll_s seconds RAM
    is checked; above RAM_PAUSE_PCT no new item starts until RAM drops again; above RAM_STOP_PCT the running items are killed and the
    run stops; the file STOP_FILE stops the run gracefully (no new item, the running ones finish). A stopped run exits with code 2
    (errors: 1); everything finished keeps its manifest and nothing is half-written under a final name, so a re-run resumes."""
    import psutil
    t0 = time.time(); errors = 0; n = 0; total = len(items)
    pending = collections.deque(items); running = {}; stop = None; paused = False
    ex = ProcessPoolExecutor(max_workers=workers, max_tasks_per_child=1)
    try:
        while True:
            if stop is None and os.path.exists(STOP_FILE):
                stop = f'stop file {STOP_FILE} found'; log(f'{stop}: no new job, waiting for the {len(running)} running')
            while stop is None and pending and len(running) < workers:
                mem = psutil.virtual_memory().percent
                if mem > RAM_PAUSE_PCT:
                    if not paused: log(f'RAM {mem:.0f} % > {RAM_PAUSE_PCT:.0f} %: no new job until it drops ({len(running)} running, {len(pending)} waiting)')
                    paused = True; break
                if paused: log(f'RAM {mem:.0f} %: going on'); paused = False
                it = pending.popleft()
                try: running[ex.submit(fn, it)] = [it, time.time(), False]
                except Exception as e:                           # BrokenProcessPool: a worker died (killed from outside, out of memory)
                    pending.appendleft(it); stop = f'the worker pool broke ({type(e).__name__}: {e})'; log(stop); break
            if not running:
                if stop is not None or not pending: break
                time.sleep(poll_s); continue                     # paused with nothing running: wait for RAM to drop (or STOP)
            done, _ = wait(list(running), timeout=poll_s, return_when=FIRST_COMPLETED)
            for f in done:
                running.pop(f); n += 1
                try: r = f.result()
                except Exception as e: r = dict(error=f'{type(e).__name__}: {e}', trace=traceback.format_exc())
                errors += report(r, label, n, total, t0)
            mem = psutil.virtual_memory().percent
            if mem > RAM_STOP_PCT and running:
                stop = f'RAM {mem:.0f} % > {RAM_STOP_PCT:.0f} %'
                log(f'{stop}: killing the {len(running)} running job(s) and stopping (finished jobs are kept; re-run to resume)')
                for p in list((getattr(ex, '_processes', None) or {}).values()):   # the pool's worker processes (not the resource tracker)
                    try: p.kill()
                    except Exception: pass
                running.clear(); break
            for f, v in running.items():
                if not v[2] and time.time() - v[1] > JOB_WARN_S:
                    v[2] = True; log(f'WARNING a job has run {time.time() - v[1]:.0f} s (> {JOB_WARN_S} s): {str(v[0])[:200]}')
    finally:
        ex.shutdown(wait=True, cancel_futures=True)
    left = len(pending)
    log(f'done: {n} of {total} items, {errors} errors, {time.time() - t0:.0f} s' + (f'; STOPPED ({stop}), {left} not started' if stop else ''))
    if stop: sys.exit(2)
    if errors: sys.exit(1)


def report(r, label, n, total, t0):
    import psutil
    mem = psutil.virtual_memory().percent
    if r.get('error'):
        log(f'[{n}/{total}] ERROR {label(r)}: {r["error"]}\n{r.get("trace", "")}'); return 1
    if r.get('_skipped'): log(f'[{n}/{total}] ' + ('re-signed (tide-table values unchanged): ' if r.get('_migrated') else 'up to date: ') + label(r)); return 0
    if r.get('skipped'): log(f'[{n}/{total}] skipped {label(r)}: {r["skipped"]}'); return 0
    extra = 'EMPTY' if r.get('empty') else f'{r.get("valid_pixels", 0) / 1e6:.2f} M px, {r.get("bytes", (r.get("zstar") or {}).get("bytes", 0)) / 1e6:.1f} MB'
    log(f'[{n}/{total}] {label(r)}: {extra}, {r.get("seconds")} s, peak {r.get("peak_rss_mb")} MB (RAM {mem:.0f} %)')
    return 0


if __name__ == '__main__':
    main()
