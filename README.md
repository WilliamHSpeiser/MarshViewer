# MarshViewer

Source of https://marshviewer.com/ (GitHub Pages, see CNAME): an interactive remote sensing portal observing salt marshes in the
northeastern United States, funded by the Northeast Climate Adaptation Science Center (NECASC).

The code was copied on 2026-12-08 from the MassMarsh Remote Sensing Portal (massmarshviewer.com, repo MassMarsh-Portal-Test, commit
d3f5c56) and stripped down. The two sites are separate repos; changes are not shared automatically.

## State (2026-12-18): landing page, map, the Hydrology Viewer (pools v2 / v4, channels, ditches, time-series pop-ups), the UVVR Viewer and the LiDAR Viewer (its data built and checked, not yet published)

- index.html: header (banner assets/MarshViewerBanner.png with the UMass Amherst, Massachusetts Geological Survey, MassMarsh
  and NE CASC logos; place search), welcome pop-up, side panel, Leaflet map centred over New England.
- theme.css: the theme colours, sampled from the NECASC logo. Every themed rule in index.html, pool-viewer.css and
  massmarsh/portal.css reads these variables; change the colours here only.
- massmarsh/core.js: the shared core of the MassMarsh portal (map, panel UI helpers, selection step, charts, uploads). MarshViewer
  changes are listed in its header comment. Landsat pixel cube (since 2026-12-17): window.MM_HOSTS in index.html points the core at
  https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/ (cube in pixel_cube/, marsh02 :8443 as fallback with the 8 s probe and
  15 s request timeout of massmarshviewer.com); every cube function is zone-aware, because a tile's UTM zone is that of the Landsat
  path_row it holds: Connecticut and western Rhode Island have blocks in zones 18 and 19, eastern Maine in 19 and 20, and a
  series merges the scenes of every zone. MM.pixelListSeries(px) rebuilds a pool series from its stored pixel list exactly as
  scripts/build_pool_slopes.py does. The site data (marsh units,
  pools, hydro, vegfrac_units, wayback) is served like massmarshviewer.com's data (since 2026-12-17): marsh01 serves the NAS copy
  U:\web\massmarsh_rs\marshviewer at https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/, and marsh02's nightly mirror of the
  marsh01 SSD copy is the fallback. data/ in this repo is the build output, published with scripts/publish_data.sh; ?local=1 reads it directly.
- Header: the place search box is centred over the map and falls back to the right of the banner on narrow windows (CSS in
  index.html). Basemap menu (layers button, inside a tool): a time slider over Esri World Imagery Wayback, right end = current
  imagery; it lists the versions whose imagery differs at the map centre (same method as enviroviewer.com tools/wayback.js),
  works from zoom 12, and shows the capture date at the map centre. data/wayback/waybackconfig.json is the saved fallback of
  Esri's live catalogue.
- massmarsh/tool-hydrology.js: the Hydrology Viewer. Step 1 is the core's assessment-area selection (marsh units of ME, NH, MA
  and CT, or a drawn shape). Step 2 has a drop-down per layer, each with a check box that shows or hides the layer on the map
  without opening its statistics, a shared legend and one transparency slider per layer on the map.
  - Pools: the pools of the area coloured by their Landsat MNDWI slope, a cumulative distribution of pool sizes and a histogram
    of growth rates, both limited by the Min Pool / Max Pool size range (as is the polygon download: GeoJSON, KML, shapefile),
    and the Priority List (the n largest, or the n fastest-growing pools over 900 m2, labelled on the map). The map and the
    Priority List always show every pool of the area. Under the pool total, the number of pools connected to the tidal network
    (within 1 m of a mapped channel or ditch); the Connected pools box above it, on by default, takes them out of the map,
    the statistics and the Priority List when unticked.
    Version (top of the drop-down): v2 (default; the flagship pools, data/pools) or v4 (the 2026-12-17 consensus pools, data/pools_v4);
    every pool feature follows the choice (map, plots, Min/Max, downloads, Priority List, Connected pools, per-unit pool areas).
    Clicking a pool opens a pop-up with its time series (Mean MNDWI, Landsat 5-9) built live from the cube, with the Pool Viewer's
    controls: season (Summer default, All scenes), Specific Date Range Trend breakpoints, change-point detection, y axis,
    zoom, expand, CSV / PNG (no tide option). The summer trend equals the pool's growth rate (same pixels, same 14-scene rule).
  - Channels (yellow): total area, percent of the selected region covered, and a Ranking List of the marsh units with the most
    channel area (click to centre the map, x to remove, labels on the map, as the Priority List).
  - Ditches (pink; orange is taken by shrinking pools): total length and area, percent covered, and a Ranking List by total
    ditch length or by percent of the unit occupied by ditches.
  - Selected Hydrology Features: appears while two or more of the Pools, Channels and Ditches boxes are ticked. Total area and
    percent of the selected region covered by the ticked layers together, and a Ranking List by total area or by percent; the
    numbers and the list follow the boxes (and the Connected pools box) as they change.
  - Clicking a channel or ditch opens a pop-up with the unit's numbers ("In this unit: area, % of the unit (% of the selected
    region)") and the time series of the piece clicked (the Channel Viewer rule of massmarshviewer.com: the cube cells of the
    clicked piece inside its marsh unit, or those within 250 m of the click for a piece needing more than 300 blocks; all
    scenes by default). Their statistics count what lies inside the selected marsh units; a drawn area uses the whole units it
    touches. Percent rankings list units larger than 1 ha.
  - Layer Transparency box (bottom of the map): one slider for all layers, with an arrow that opens a slider per layer.
- massmarsh/tool-uvvr.js: the UVVR / Vegetated Fraction Viewer, the massmarshviewer.com module with a regional selection (marsh
  units or a drawn shape). Inspect shows yearly layers, Analyze a statistic over a year range with pixel, drawn-area and
  marsh-unit time series. The yearly rasters (Virginia to Maine, 1985-2022) are read from massmarsh_rs/vegfrac_coast/ on the
  MassMarsh servers (the NAS copy through marsh01 /web/, marsh02 as failover); the per-unit yearly means are in data/vegfrac_units/.
  Local testing against staged rasters: set window.MM_UVVR_BASE = 'http://127.0.0.1:8798/' in the console before opening
  the tool (launch entry "marshviewer-uvvr-local").
- massmarsh/tool-lidar.js (2026-12-17; checked end to end against the full data build on 2026-12-18, see "LiDAR Viewer data" below):
  the LiDAR Viewer, massmarshviewer.com's module (MassMarsh-Portal-Test commit 4ed5f3c) with a
  regional selection (marsh units of ME, NH, MA, CT or a drawn shape; no Rhode Island) and its layers read from the lidar/ folder of
  the site data host (U:\web\massmarsh_rs\marshviewer\lidar\ through marsh01 /web/, marsh02's mirror as failover; the folder's
  readme.txt and the data build describe the files). The file header lists every difference from the MassMarsh module. In short:
  - Layers: lidar/index.json, one layer per survey (survey key), only the surveys covering the selection (units/<ST>.json: percent
    of each marsh unit, by FID_CMU, with data per survey; cov/<key>.json: the 0.01 degree cells with data, for drawn areas and the
    in-view test), grouped "Most recent" (the newest data of each selected unit, with a box that turns the group on) and "Older",
    newest first, each with flight dates, resolution and "covers N % of the selected marsh". Only the files of a checked survey
    that touch the selection are opened. The older Massachusetts surveys stay in U:\web\massmarsh_rs\lidar\ (index paths
    ../../lidar/<file>); the Buzzards Bay 2015 layer is not listed. A drawn area keeps only the parts of the units inside the
    shape (2026-12-18): only the surveys with data inside it are listed (read inside the shape), "covers" is the share of the marsh
    inside the shape with data and "Most recent" the same rule over the drawn area as one unit.
  - Display: p10/p90 stretch per layer (or "Same colour stretch for all layers"), one legend bar per layer, a transparency slider
    per layer on the map; pixels outside the selection are left out while drawing (customDrawFunction, not GeoRasterLayer's mask,
    which left empty rows across the layers). A drawn area's stretch uses only pixels inside the shape (none: "no pixels in the
    selected region"); a stretch read that ends after a new selection is never kept; quick on / off / on ticks draw once.
  - Z* switch: the precomputed Z* file of each survey file (Int16 = z* x 1000, nodata -32768; files[].zstar in the index),
    z* = (E - MSL) / (MHW - MSL) with the 1983-2001 tide levels of each pixel's marsh unit (NOAA VDatum values per unit,
    Massachusetts with the USGS tidal range; data/lidar/tidal/<ST>.json), fixed ramp -0.25 to 2.25 symmetric about 1 (MHW, white;
    pale only within 0.1 of it), 0 (MSL) marked; the legend gives the range of MSL and MHW over the selected units and the sources of
    those levels (the tables' public header texts: NOAA VDatum and the USGS tidal range; since 2026-12-18 the page and the published
    files name no internal file).
  - Transects: one sample per pixel of the finest layer on (at most 3,000), read from the full-resolution blocks the line crosses,
    every layer on, elevation or Z*; colour = layer, dash = transect; re-drawn when layers or Z* change; Download CSV (also from the
    expanded chart, core drawChart option csv) with each sample's marsh unit (uid, state, FID_CMU) and its MSL and MHW. The CSV is
    made from a snapshot of the chart on screen (mode, samples, values), so a download while the profiles are re-read after a switch
    gives the chart shown with its own column names. The unit columns come from the unit outlines on the map (5 m display shapes);
    each Z* value uses the unit under its own pixel centre in the full-resolution shapes (the CSV note says so; within a few metres of
    a unit boundary the two can differ). A cancelled transect drawing (Escape, a one-point double-click) restores the panel.
  - Data sources (left bar, under the legend): the citations of the layers on that drew data in the map view (2026-12-18: the
    samples each layer painted are recorded per map tile and tested against the view; while a layer is still drawing, a coverage
    cell in the view stands in) or in the transect chart, word for word from lidar/citations.json (entries, credits, zstar_sources,
    unit_sources; links clickable), record links, named credit, licence, processing / modified-copy note, shared credit lines once,
    the marsh unit citations of the selected states (unit_sources: the USGS release records word for word; units/index.json as the
    fallback) and the tide-level sources while Z* is on (a citation already shown is not repeated). It follows pan / zoom, layer
    and Z* changes and re-renders when a layer has drawn.
  - Fields read (normIndex / normCov / normTidal in the module; the files are written by scripts/build_lidar_index.py and
    build_lidar_tidal.py): index surveys[] {key, label, short, collected [start, end], native_res, vertical {geoid}, roles, files[]
    {path, state, data_bbox or bbox [w, s, e, n], px, built, cite [keys], zstar, zstar_built}}; units/<ST>.json {surveys [keys],
    units: {FID_CMU: [[survey index, percent], ...]}}; cov/<key>.json {files: {path: [[floor(lon x 100), floor(lat x 100)], ...]}};
    tidal/<ST>.json {header {epoch, mhw_sources, msl_sources}, units: {FID_CMU: [MSL cm NAVD88, MHW cm above MSL, code]}};
    citations.json {credits {key: {text, shared}}, entries {key: {text, form, record_links, credits, license, processing}},
    zstar_sources {key: {item, text, record_links, note, states}}}. COG URLs carry ?v=<built> (Z* files ?v=<zstar_built>).
  - ?local=1 reads the small files from data/lidar/ and the COGs through two git-ignored links: data/server/lidar -> the build output
    (MarshViewer_LiDAR/cog) and data/server/massmarsh_lidar -> /mnt/marshdata/web/massmarsh_rs/lidar (the reused Massachusetts files).
- massmarsh/tools-pending.js: landing entries that are not built yet (none now; the Raster Viewer entry was removed). Selecting one shows its
  description and an under-construction note. When a tool is built, load its module from index.html and delete its entry here.
- massmarsh/tool-*.js (other than tool-hydrology.js, tool-uvvr.js and tool-lidar.js): the MassMarsh tool modules, unchanged and not loaded, kept as
  the starting point for the port. They expect Massachusetts data on the MassMarsh servers.

## Data (data/, built by scripts/build_hydrology_data.py, env Chapter3)
After any build: scripts/publish_data.sh copies data/ to the NAS and the marsh01 SSD copy; then bump DATA_VERSION in massmarsh/core.js.

- data/units/<ST>.geojson + index.json: USGS conceptual marsh units of ME, NH, MA and CT (from the pool analysis file
  all_marsh_units.gpkg), one feature per unit id (the vegetated and unvegetated polygons of a unit are merged: 23,147
  polygons, 15,110 units), simplified for display. Rhode Island has no units yet and is left out.
- data/pools/<ST>.geojson + index.json (v2): the pools of those states from ne_flagship_2of3_8state_bldgfiltered.gpkg with, per
  pool, the ids of the marsh units it touches (computed on the full-resolution shapes). Since 2026-12-17 the Landsat fields (sl, t,
  sig, n summer; sly, ty, sigy, ny all scenes; tr, try) are recomputed from the MarshViewer cube by scripts/build_pool_slopes.py
  --version v2 with massmarshviewer's method (fill_pool_series_from_cube series_for per UTM zone + recompute_pool_slopes OLS,
  June-August, >= 14 scenes), and px holds each pool's cube pixels [zone, xi, yi, row, col] for the pop-up series.
- data/pools_v4/<ST>.geojson.gz + index.json (v4): the 2026-12-17 consensus pools (pools_v4_consensus_ME+NH+MA+RI+CT.gpkg),
  cleaned by scripts/build_pools_v4.py (22 building pools, 1,849 CT/RI cross-run duplicates and 43 nested pools dropped:
  145,611 pools; ME 51,050, NH 15,670, MA 66,400, RI 3,508, CT 8,983), pid = the GeoPackage fid (own namespace), st by centroid,
  a (EPSG:5070 m2), u, c (the hydrology-layer connection rule re-run with the v4 pools: 7,291 connected), 0.5 m simplified, gzip
  (the core unpacks it); slopes and px from build_pool_slopes.py --version v4. RI pools have no units (u = []).
- data/hydro/unit_stats_v4.json: per unit the v4 pool and connected-pool area (minus the overlap with the published channels and
  ditches, so Selected Hydrology Features does not count it twice).
- Landsat pixel cube (not in the repo, 2.6 GB): /home/williamcoast/.cache/massmarsh_rs/build_pixel_cube.py --profile marshviewer
  (marsh units of ME NH MA CT + v2 and v4 pools, UTM zones 18-20, pool-work screening: QA bits 0/1/3/4/5 (+2 for Landsat 8/9),
  0 < reflectance <= 1) -> /mnt/fastdata/pixel_cube_marshviewer, published to U:\web\massmarsh_rs\marshviewer\pixel_cube.
  Build order after a data change: build_hydrology_data.py, build_hydrology_features.py, build_pools_v4.py, build_pool_slopes.py
  --version v2 and --version v4 (incremental cache in ~/.cache/marshviewer/pool_slopes), publish_data.sh.
- data/pools/<ST>.geojson also carry c (1 = connected to the tidal network), joined from the five-state hydrology layer
  (Channel_Work/output_polygons/November2026/Hydrology/hydrology_ME_NH_MA_RI_CT.gpkg, built 2026-12-15; its README gives the
  rules): 1,340 of the 28,123 pools.
- data/hydro/ (49 MB, built by scripts/build_hydrology_features.py after build_hydrology_data.py, about 8 minutes): the
  channels and ditches of the same hydrology layer cut to the marsh units. unit_stats.json holds, per unit, the area of
  pools, connected pools, channels and ditches inside it and the ditch centre-line length; chunks/<cell>.json hold the
  channel and ditch shapes of the units of one 0.05 degree cell in a compact integer form (574 files, the largest 1.8 MB;
  the script header gives the format, decodeChunk in tool-hydrology.js reads it). Inside the marsh units: channels 3,765 ha
  of the layer's 28,212 ha (the open estuaries lie outside the units), ditches 602 ha and 3,130 km. A few marsh units of
  neighbouring states overlap at the borders, so features there are counted in both units (about 2 % of the New Hampshire
  ditch length).
- data/meta.json: sources and counts. The script header documents every field.
- data/vegfrac_units/<ST>.json + index.json: yearly mean vegetated fraction per marsh unit, built by
  scripts/build_uvvr_unit_means.py from the exported rasters (run it after build_hydrology_data.py: the unit ids must match).
- UVVR rasters (not in the repo, 1.6 GB): scripts/export_uvvr_rasters.py exports one 8-bit COG per year from the Earth Engine
  assets projects/massmarsh/assets/LS_<year>_VegetatedFraction; they are copied to massmarsh_rs/vegfrac_coast/ on the
  MassMarsh share (value / 250 = vegetated fraction, 255 = no data; see the readme.txt in that folder).
- After rebuilding the data, bump DATA_VERSION in massmarsh/core.js so browsers fetch the new files.

Not carried over from MassMarsh: Google Analytics, the listserv sign-up, the demo video and update log, the MassMarsh project
links, beta/, legacy/, experimental/, data/, pool-viewer.html and the report tools.

## LiDAR Viewer data (data/lidar/ and the COGs; scripts/build_lidar_*.py, env Chapter3)

William's decisions (2026-12-18), applied by the build:
- Served from U:\web\massmarsh_rs\marshviewer\lidar\ (/mnt/marshdata/web/massmarsh_rs/marshviewer/lidar/, read at
  https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/lidar/), fallback copy /mnt/marsh01web/massmarsh_rs/marshviewer/lidar/
  (marsh02 mirror): one folder per survey key, zstar/, index.json, citations.json, readme.txt, units/, cov/, tidal/. The older
  Massachusetts surveys massmarshviewer.com already serves stay in U:\web\massmarsh_rs\lidar\ (index paths ../../lidar/<file>) and
  are reused, not copied.
- Every survey at its native resolution up to 0.5 m on the ground (EPSG:3857 pixels of 0.675 m; 1 m surveys 1.35 m), cut exactly to
  the marsh units of the file's state (full-resolution shapes, pixel centre inside a unit; no 100 m strip).
- Z* with NOAA's 1983-2001 tide levels of each marsh unit (VDatum): z* = (E - MSL) / (MHW - MSL), 0 at MSL, 1 at MHW;
  Massachusetts MHW above MSL = USGS mean tidal range (mu_MN_MA) x the unit's VDatum MHW / mean tidal range (USGS MN / 2 where the
  ratio is missing: no unit needed it). Each pixel uses its own unit; precomputed, the page only displays it.
- No Rhode Island. Newer surveys: NOAA NGS coastal Maine topobathy 2022-23 (DAV 10422), Great Bay NERR Odiorne 2024 (DAV 10176), NOAA
  NGS Long Island Sound topobathy 2023 (DAV 10274). CT 2023 shows the CT GIS Office form and NOAA's record of the copy used. No
  funding line, no disclaimer. Buzzards Bay 2015 is never listed or cited; the MA 2021 layer is USGS 3DEP MA_CentralEastern_2021_B21
  (never "CoNED"); USGS credit line "Data available from U.S. Geological Survey, National Geospatial Program."; eastern Maine cites
  the legacy 1 m ME_Eastern_B2_2017 release (2020-03-30); CT 2016 and CT 2023 also carry the state's form and the USGS
  acknowledgement; NOAA-distributed layers say they are a modified copy. Citation texts come word for word from the verified lists
  (build_lidar_index.py VERIFIED, VERIFIED_A); the page never composes one.

Build (in this order; build outputs outside the repo in /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR: cog/, manifest/,
work/, logs/, qa/, tests/). Times measured on 2026-12-18 with other jobs running on the workstation:
1. `python scripts/build_lidar_tidal.py [--coops-offline]` -> data/lidar/tidal/<ST>.json (ME, NH, MA, CT: {"header", "units": {FID_CMU:
   [MSL cm NAVD88, MHW cm above MSL, source code]}}) and the QA tables tidal/qa_*.csv (never published); 211-409 s, 3.7 GB, reads NOAA
   CO-OPS for the gauge check (--coops-offline: the saved copies only). The four tables are checked as .tmp files and replace the old
   ones only when all pass. The header is public: plain source texts, input file names, DOIs and record links, no workstation path
   and no internal analysis name (the run's manifest in MarshViewer_LiDAR/tidal/ keeps the full paths). The Z* files depend only on
   the tables' VALUES (scripts/lidar_tide_values.py values_sha256: state, epoch, MSL and MHW per unit), so a run that changes only the
   header (build time, wording) leaves every Z* file up to date; the log says whether the values changed.
2. `python scripts/build_lidar_cogs.py --workers 6` -> cog/<key>/<ST>_<cell>.tif (one per survey, state and 0.5 degree cell; Float32
   metres NAVD88, nodata -9999, DEFLATE, 512 px blocks, sparse) and manifest/<key>/<cell>.json; 78 jobs (74 files, 4 cells without
   unit pixels): the 63 jobs not yet built took 489 s with 6 workers (the 15 test jobs built before were skipped; the largest,
   MA_n425w0710, took 300 s), at most 1.93 GB per worker (measured peak per job, in its manifest). Resumable: an unchanged job is
   skipped. `--plan` lists the jobs. At most --workers jobs in flight; no new job above 85 % RAM, the running ones killed above 90 %
   (CLAUDE.md 5E); `touch /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/STOP` stops a run gracefully (exit code 2; remove the
   file and re-run to resume).
3. `python scripts/build_lidar_cogs.py --reused` -> manifest/reused/ (coverage of the 10 reused Massachusetts files, read from the NAS
   mount; skipped when the files are unchanged).
4. `python scripts/build_lidar_cogs.py --zstar --workers 6` -> cog/zstar/<key>/<file>.tif (Int16 = round(z* x 1000), nodata -32768,
   clipped at +-32.767; on exactly the grid of its elevation file, also for the reused files); 84 files: the 60 not yet built took
   356 s with 6 workers (24 were up to date: 14 test cells and the 10 reused files, which take 81-388 s each), at most 1.72 GB per
   worker; a file is skipped when its elevation file, the unit source and the VALUES of its tide table are unchanged (checked in the
   main process; only files to rebuild go to the workers). The 84 manifests signed before 2026-12-18 with the whole-file checksum of
   the table were re-signed with the values without a rebuild (signature_migrated; the Odiorne Z* file was then rebuilt once through
   the new worker pool as a test and came out byte-identical).
5. `python scripts/build_lidar_index.py` -> data/lidar/index.json ("complete": true only when every planned job, every reused scan
   and every Z* file is up to date; otherwise it stops, --allow-partial writes a test index), citations.json, units/<ST>.json,
   cov/<key>.json, readme.txt; 5-11 s. index.json lists files[].zstar (with zstar_bytes and zstar_tide_values, the values checksum of
   its tide table) and, since 2026-12-18, tidal.states (path, built, units, bytes, sha256, values_sha256, source counts of each tide
   table). citations.json also carries unit_sources (the USGS marsh unit release of each state, its ScienceBase citation word for
   word). Record links name only records of the product and copy used. It refuses to write anything that holds a workstation path.
6. Checks: MarshViewer_LiDAR/qa/check_zstar.py (z* recomputed by hand at 200 random pixels of every Z* file from the elevation file,
   the full-resolution unit shapes and the tide table, and every pixel of the sampled blocks outside the units must be nodata;
   2026-12-18: 16,794 pixels of 84 files all exact; 0 Z* values among 311 M pixels outside the units, 294,608 of them with an
   elevation (the reused Massachusetts files keep pixels outside the units); under a minute), qa/check_lidar_cogs.py
   (values against the original tiles), tests/lidar_viewer_test.py (browser, see Local testing).
The result of 2026-12-18: 21 surveys, 84 elevation files (74 new, 5.71 GB; 10 reused) and 84 Z* files (3.23 GB), 23 citations.

Publish (after review; needs the VPN and both shares mounted; not done yet on 2026-12-18):
1. `scripts/publish_lidar.sh --dry-run`, then `scripts/publish_lidar.sh`. Gate first (2026-12-18; nothing is copied unless all pass):
   the index is complete; every listed COG has the size the index records (reused files on the NAS mount too); every Z* file has its
   zstar_bytes and a build record computed from the VALUES of the tide table of its state; each tidal/<ST>.json is the very file the
   index was built with (sha256 and values_sha256); no small file holds a workstation path. A COG that a server's LIVE index lists under
   the same path with another size or build stamp stops the run unless REPLACE_LIVE=1. Then it copies the COGs (8.9 GB) to both
   servers, then the small files of data/lidar/ (not tidal/qa_*.csv) to both, each checked by size and sha256, and index.json last on
   both; never deletes. scripts/publish_data.sh leaves data/lidar/ out. LIDAR_PUBLISH_TEST_DESTS="<dir1>:<dir2>" publishes to two
   local folders instead (tests only).
2. Bump DATA_VERSION in massmarsh/core.js (the lidar JSON is fetched with ?v=DATA_VERSION; publish_lidar.sh ends with this
   reminder), then push the code. Publish the data before the code: until lidar/index.json is on the servers the tool shows "The
   LiDAR layers could not be loaded: 404 ...".
3. Since 2026-12-18 data/units/index.json (site data, shared with the other viewers) carries the four marsh unit citations word for
   word from their ScienceBase records (CT "(ver. 2.0, April 2024)"), as does massmarsh/core.js CITATIONS.units (the Step 1 credit of
   every tool): publish data/ with scripts/publish_data.sh too. The LiDAR page reads lidar/citations.json unit_sources first, so it
   shows the record texts even before units/index.json is republished.

Surveys (key; role per state in the index; share of the state's marsh unit area with data, from the built pixels):
gbnerr_odiorne_2024 (NH newer 3.3 %), ngs_coastal_maine_2022 (ME newer 89.1 %, NH newer 85.4 %, MA newer 2.2 %: 74 units at
42.84-42.87 N, Salisbury), ngs_lis_2023 (CT newer 95.1 %), ct_2023 (CT primary 99.97 %), usgs_me_midcoast_2021_b21 (ME primary
30.7 %), usgs_me_southcentral_b22 (ME 0.2 %), usgs_ma_centraleastern_2021_b21 (MA primary 98.0 %), usgs_me_southcoastal_2020_a20 (ME
primary 68.6 %), usgs_nh_coastal_2019_b19 (NH primary 99.95 %, ME 0.4 %; work unit NH_Coastal_1_2019 only), usgs_me_eastern_b2_2017
(ME 0.02 %), usgs_ct_statewide_c16 (CT older 99.98 %), and the reused Massachusetts files nantucket_2018 (1.96 %), usace_ncmp_2018
(49.2 %), ngs_mv_nantucket_2016 (3.6 %), usace_nae_2015_ma (1.6 %), usgs_cmgp_sandy_2013 (90.2 %), usace_nae_2014_newbury (18.3 %),
usace_nae_2013_ma_autumn (0.2 %), usace_nae_2013_ma_june (27.3 %), usace_ncmp_2011_ma_nh (7.5 %), usace_ncmp_2010 (31.8 %).
The viewer's "Most recent" group is computed per selected unit (tool-lidar.js header), not from these roles.

## Local testing

`python scripts/local_server.py . 8797`, then open http://localhost:8797/ (entry "marshviewer-local" in
/home/williamcoast/Desktop/Projects/.claude/launch.json).

LiDAR Viewer with ?local=1: data/lidar/ (index, citations, units, cov, tidal) plus the git-ignored links data/server/lidar ->
/home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/cog (the built COGs and zstar/) and data/server/massmarsh_lidar ->
/mnt/marshdata/web/massmarsh_rs/lidar (the reused Massachusetts files; NAS mounted). Create them, if missing, with
`ln -s /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/cog data/server/lidar` and
`ln -s /mnt/marshdata/web/massmarsh_rs/lidar data/server/massmarsh_lidar`. Example: http://localhost:8797/?local=1, LiDAR Viewer,
Box Select over Plum Island Sound (MA), Odiorne Point (NH), Barn Island (CT) or the marsh at 43.40 N 70.42 W near Kennebunkport (ME).

Headless Firefox test (Playwright, env Chapter3), against the real data with no request routing and no fixture:
`python scripts/local_server.py /home/williamcoast/GEE_Scripts/MarshViewer 8814` (any port but the preview's 8797), then
`python /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/tests/lidar_viewer_test.py --port 8814` (parts: landing, ma, states,
drawn, phone, others, big, links, csv; about 4 minutes for all on 2026-12-18; report tests/report_integration.json, transect CSVs in
tests/integration_csv/, screenshots MarshViewer_LiDAR/screens/int_*.png). The csv part checks every transect CSV value against the
COG pixel (GDAL) and recomputes Z* by hand from the elevation, the unit under the pixel and the tide table.
