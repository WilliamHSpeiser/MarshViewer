/* MarshViewer: landing-page entries for the tools that are not built yet. Each one is listed on the landing page, shows its
 * description when selected and says it is under construction (pending: true); MM.startTool ignores a pending tool.
 * When a tool is built, load its module (which registers the same id with start / clear) and delete its entry here. */
(function () {
  'use strict';
  [
    { id: 'hydrology_viewer', label: 'Hydrology Viewer', description: 'Baseline statistics on the marsh hydrology features mapped across the northeastern United States: pools, ditches and tidal channels.' },
    { id: 'raster_viewer', label: 'Raster Viewer', description: 'Examine rasters and analyze time series trends for individual pixels and groups of pixels.' },
    { id: 'uvvr_viewer', label: 'UVVR Viewer', description: 'Vegetated fraction and the unvegetated-vegetated marsh ratio (UVVR) of the marsh surface, from Ganju et al., 2022.' }
  ].forEach(function (t) { t.group = 'analysis'; t.pending = true; MM.registerTool(t); });
})();
