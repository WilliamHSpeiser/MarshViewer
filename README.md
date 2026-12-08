# MarshViewer

Source of https://marshviewer.com/ (GitHub Pages, see CNAME): an interactive remote sensing portal observing salt marshes in the
northeastern United States, funded by the Northeast Climate Adaptation Science Center (NECASC).

The code was copied on 2026-12-08 from the MassMarsh Remote Sensing Portal (massmarshviewer.com, repo MassMarsh-Portal-Test, commit
d3f5c56) and stripped down. The two sites are separate repos; changes are not shared automatically.

## State (2026-12-08): landing page, map, the Hydrology Viewer (pools) and the UVVR Viewer

- index.html: header (banner assets/MarshViewerBanner.png with the UMass Amherst, Massachusetts Geological Survey, MassMarsh
  and NE CASC logos; place search), welcome pop-up, side panel, Leaflet map centred over New England.
- theme.css: the theme colours, sampled from the NECASC logo. Every themed rule in index.html, pool-viewer.css and
  massmarsh/portal.css reads these variables; change the colours here only.
- massmarsh/core.js: the shared core of the MassMarsh portal (map, panel UI helpers, selection step, charts, uploads). MarshViewer
  changes are listed in its header comment. No data server is configured (HOSTS is empty); marsh units and pools are read from
  data/ in this repo.
- Header: the place search box is centred over the map and falls back to the right of the banner on narrow windows (CSS in
  index.html). Basemap menu (layers button, inside a tool): a time slider over Esri World Imagery Wayback, right end = current
  imagery; it lists the versions whose imagery differs at the map centre (same method as enviroviewer.com tools/wayback.js),
  works from zoom 12, and shows the capture date at the map centre. data/wayback/waybackconfig.json is the saved fallback of
  Esri's live catalogue.
- massmarsh/tool-hydrology.js: the Hydrology Viewer. Step 1 is the core's assessment-area selection (marsh units of ME, NH, MA
  and CT, or a drawn shape). Step 2 has three drop-downs: Pools (built), Channels and Ditches (placeholders). Pools draws the
  pools of the area coloured by their Landsat MNDWI slope, a cumulative distribution of pool sizes and a histogram of growth
  rates, both limited by the Min Pool / Max Pool size range (as is the polygon download: GeoJSON, KML, shapefile), and the
  Priority List (the n largest, or the n fastest-growing pools over 900 m2, labelled on the map). The map and the Priority
  List always show every pool of the area. A check box beside each layer name shows or hides the layer on the map without
  opening its statistics. While the pools are on the map, a Layer Transparency slider sits at the bottom of the map, as in
  the MassMarsh Pool Viewer.
- massmarsh/tool-uvvr.js: the UVVR / Vegetated Fraction Viewer, the massmarshviewer.com module with a regional selection (marsh
  units or a drawn shape). Inspect shows yearly layers, Analyze a statistic over a year range with pixel, drawn-area and
  marsh-unit time series. The yearly rasters (Virginia to Maine, 1985-2022) are read from the MassMarsh web share,
  massmarsh_rs/vegfrac_coast/ on marsh01 (marsh02 as failover); the per-unit yearly means are in data/vegfrac_units/.
  Local testing against staged rasters: set window.MM_UVVR_BASE = 'http://127.0.0.1:8798/' in the console before opening
  the tool (launch entry "marshviewer-uvvr-local").
- massmarsh/tools-pending.js: landing entries that are not built yet (none now; the Raster Viewer entry was removed). Selecting one shows its
  description and an under-construction note. When a tool is built, load its module from index.html and delete its entry here.
- massmarsh/tool-*.js (other than tool-hydrology.js and tool-uvvr.js): the MassMarsh tool modules, unchanged and not loaded, kept as the starting
  point for the port. They expect Massachusetts data on the MassMarsh servers.

## Data (data/, built by scripts/build_hydrology_data.py, env Chapter3)

- data/units/<ST>.geojson + index.json: USGS conceptual marsh units of ME, NH, MA and CT (from the pool analysis file
  all_marsh_units.gpkg), one feature per unit id (the vegetated and unvegetated polygons of a unit are merged: 23,147
  polygons, 15,110 units), simplified for display. Rhode Island has no units yet and is left out.
- data/pools/<ST>.geojson + index.json: the pools of those states from ne_flagship_2of3_8state_bldgfiltered.gpkg with the
  MassMarsh Pool Viewer's stored Landsat slopes and, per pool, the ids of the marsh units it touches (computed on the
  full-resolution shapes).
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
