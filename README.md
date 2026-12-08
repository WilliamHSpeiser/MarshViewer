# MarshViewer

Source of https://marshviewer.com/ (GitHub Pages, see CNAME): an interactive remote sensing portal observing salt marshes in the
northeastern United States, funded by the Northeast Climate Adaptation Science Center (NECASC).

The code was copied on 2026-12-08 from the MassMarsh Remote Sensing Portal (massmarshviewer.com, repo MassMarsh-Portal-Test, commit
d3f5c56) and stripped down. The two sites are separate repos; changes are not shared automatically.

## State (2026-12-08): landing page and map only

- index.html: header (NECASC logo, place search), welcome pop-up, side panel, Leaflet map centred over New England.
- theme.css: the theme colours, sampled from the NECASC logo. Every themed rule in index.html, pool-viewer.css and
  massmarsh/portal.css reads these variables; change the colours here only.
- massmarsh/core.js: the shared core of the MassMarsh portal (map, panel UI helpers, selection step, charts, uploads). MarshViewer
  changes are listed in its header comment. No data server is configured (HOSTS is empty), so the page requests no data.
- massmarsh/tools-pending.js: the three landing entries (Hydrology Viewer, Raster Viewer, UVVR Viewer). Selecting one shows its
  description and an under-construction note. When a tool is built, load its module from index.html and delete its entry here.
- massmarsh/tool-*.js: the MassMarsh tool modules, unchanged and not loaded, kept as the starting point for the port. They expect
  Massachusetts data on the MassMarsh servers.

Not carried over from MassMarsh: Google Analytics, the listserv sign-up, the demo video and update log, the MassMarsh project
links, beta/, legacy/, experimental/, data/, pool-viewer.html and the report tools.

## Local testing

`python scripts/local_server.py . 8797`, then open http://localhost:8797/ (entry "marshviewer-local" in
/home/williamcoast/Desktop/Projects/.claude/launch.json).
