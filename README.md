# MarshViewer

Source of https://marshviewer.com/ (GitHub Pages, see CNAME): an interactive remote sensing portal observing salt marshes in the
northeastern United States, funded by the Northeast Climate Adaptation Science Center (NECASC).

The code was copied on 2026-12-08 from the MassMarsh Remote Sensing Portal (massmarshviewer.com, repo MassMarsh-Portal-Test, commit
d3f5c56) and stripped down. The two sites are separate repos; changes are not shared automatically.

## State (2026-12-15): landing page, map, the Hydrology Viewer (pools, channels, ditches) and the UVVR Viewer

- index.html: header (banner assets/MarshViewerBanner.png with the UMass Amherst, Massachusetts Geological Survey, MassMarsh
  and NE CASC logos; place search), welcome pop-up, side panel, Leaflet map centred over New England.
- theme.css: the theme colours, sampled from the NECASC logo. Every themed rule in index.html, pool-viewer.css and
  massmarsh/portal.css reads these variables; change the colours here only.
- massmarsh/core.js: the shared core of the MassMarsh portal (map, panel UI helpers, selection step, charts, uploads). MarshViewer
  changes are listed in its header comment. No satellite data server is configured (HOSTS is empty). The site data (marsh units,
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
  - Channels (yellow): total area, percent of the assessment area covered, and a Ranking List of the marsh units with the most
    channel area (click to centre the map, x to remove, labels on the map, as the Priority List).
  - Ditches (pink; orange is taken by shrinking pools): total length and area, percent covered, and a Ranking List by total
    ditch length or by percent of the unit occupied by ditches.
  - Selected Hydrology Features: appears while two or more of the Pools, Channels and Ditches boxes are ticked. Total area and
    percent of the assessment area covered by the ticked layers together, and a Ranking List by total area or by percent; the
    numbers and the list follow the boxes (and the Connected pools box) as they change.
  - Channels and ditches have no MNDWI trajectory yet. Their statistics count what lies inside the selected marsh units; a
    drawn area uses the whole units it touches. Percent rankings list units larger than 1 ha.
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
- data/pools/<ST>.geojson + index.json: the pools of those states from ne_flagship_2of3_8state_bldgfiltered.gpkg with the
  MassMarsh Pool Viewer's stored Landsat slopes and, per pool, the ids of the marsh units it touches (computed on the
  full-resolution shapes).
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
