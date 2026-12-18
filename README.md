# MarshViewer

Source of https://marshviewer.com/ (GitHub Pages, see CNAME): an interactive remote sensing portal observing salt marshes in the
northeastern United States, funded by the Northeast Climate Adaptation Science Center (NECASC).

The code was copied on 2026-12-08 from the MassMarsh Remote Sensing Portal (massmarshviewer.com, repo MassMarsh-Portal-Test, commit
d3f5c56) and stripped down. The two sites are separate repos; changes are not shared automatically.

## State (2026-12-17): landing page, map, the Hydrology Viewer (pools v2 / v4, channels, ditches, time-series pop-ups) and the UVVR Viewer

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
- massmarsh/tools-pending.js: landing entries that are not built yet (none now; the Raster Viewer entry was removed). Selecting one shows its
  description and an under-construction note. When a tool is built, load its module from index.html and delete its entry here.
- massmarsh/tool-*.js (other than tool-hydrology.js and tool-uvvr.js): the MassMarsh tool modules, unchanged and not loaded, kept as the starting
  point for the port. They expect Massachusetts data on the MassMarsh servers.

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

## Local testing

`python scripts/local_server.py . 8797`, then open http://localhost:8797/ (entry "marshviewer-local" in
/home/williamcoast/Desktop/Projects/.claude/launch.json).
