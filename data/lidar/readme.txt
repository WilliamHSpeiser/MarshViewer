William Speiser, wspeiser@umass.edu
massmarsh_rs
18 Dec 2026

LiDAR elevation of the NECASC MarshViewer (marshviewer.com) LiDAR Viewer: bare-earth lidar DEMs of Maine, New Hampshire, Massachusetts
and Connecticut, cut to the USGS conceptual marsh units, as Cloud-Optimized GeoTIFFs read by browsers with HTTP range requests.
Built by scripts/build_lidar_cogs.py, scripts/build_lidar_index.py and scripts/build_lidar_tidal.py of the MarshViewer repo; published by
scripts/publish_lidar.sh (index.json last); the build records (manifests) stay with the build and are not published.

<survey key>/<ST>_<cell>.tif     elevation, metres NAVD88, Float32, nodata -9999, EPSG:3857, DEFLATE + predictor 3, 512 px blocks, averaged
                                 overviews, sparse; one file per survey, state and 0.5 degree cell (cell = south-west corner,
                                 MA_n425w0710 = 42.5 N 71.0 W); 0.675 m pixels (0.5 m on the ground) for 0.5 m surveys, 1.35 m (1 m) for 1 m
                                 surveys, all on one grid; bilinear from the original tiles, each survey alone, feet converted to metres.
zstar/<survey key>/<file>.tif    z* of the same pixels, Int16 = z* x 1000, nodata -32768: z* = (E - MSL) / MHW (MHW above MSL), 0 at mean sea
                                 level, 1 at mean high water, tide levels (1983-2001) of the marsh unit under each pixel (tidal/<ST>.json).
                                 Also for the older Massachusetts surveys, which stay in ..\..\lidar\ (massmarshviewer.com files, not copied).
index.json                       surveys, files, extents, flight dates, roles and coverage per state; paths relative to this folder
citations.json                   the verified citation of every survey (word for word, access date filled), credits, processing notes
units/<ST>.json                  per marsh unit (FID_CMU): [survey index, percent of the unit with data]
cov/<key>.json                   0.01 degree cells with data, per file
tidal/<ST>.json                  MSL and MHW of every marsh unit (cm), NOAA VDatum, 1983-2001 epoch (Massachusetts MHW scaled to the USGS
                                 mean tidal range of the unit)

Surveys:
  gbnerr_odiorne_2024              2024 Great Bay NERR drone lidar, Odiorne Point (2024-05-21 to 2024-05-22), 1 file(s)
  ngs_coastal_maine_2022           2022-23 NOAA NGS topobathy lidar, coastal Maine (2022-10-06 to 2023-12-16), 19 file(s)
  ngs_lis_2023                     2023 NOAA NGS topobathy lidar, Long Island Sound (2023-03-05 to 2023-10-28), 7 file(s)
  ct_2023                          2023 Connecticut statewide lidar (CT State GIS Office) (2023-03-22 to 2023-05-07), 7 file(s)
  usgs_me_midcoast_2021_b21        2021-22 USGS 3DEP Maine Midcoast (2021-05-09 to 2022-05-11), 11 file(s)
  usgs_me_southcentral_b22         2022 USGS 3DEP Maine South Central (2022-04-07 to 2022-04-21), 2 file(s)
  usgs_ma_centraleastern_2021_b21  2021 USGS 3DEP Massachusetts Central/Eastern (QL1) (2021-03-20 to 2021-04-24), 10 file(s)
  usgs_me_southcoastal_2020_a20    2020 USGS 3DEP Maine South Coastal (2020-05-17 to 2020-06-10), 7 file(s)
  usgs_nh_coastal_2019_b19         2019-20 USGS 3DEP New Hampshire Coastal (QL1) (2019-11-23 to 2020-04-23), 3 file(s)
  nantucket_2018                   2018 Town of Nantucket lidar (MassGIS) (Flown early to mid 2018 (record time frame 2018-05-01 to 2018-10-15)), 1 file(s) [reused from ..\..\lidar\]
  usace_ncmp_2018                  2018 USACE NCMP topobathy lidar (2018-05-09 to 2018-08-27), 1 file(s) [reused from ..\..\lidar\]
  usgs_me_eastern_b2_2017          2017 USGS 3DEP Eastern Maine (B2) (2017-04-30 to 2017-12-04), 1 file(s)
  ngs_mv_nantucket_2016            2016 NOAA NGS topobathy lidar, Martha's Vineyard and Nantucket (2016-10-04 to 2016-11-01), 1 file(s) [reused from ..\..\lidar\]
  usgs_ct_statewide_c16            2016 Connecticut statewide lidar (USGS 3DEP CT_Statewide_C16) (2016-03-11 to 2016-04-16), 6 file(s)
  usace_nae_2015_ma                2015 USACE NAE topobathy lidar, Massachusetts (2015-05-26 to 2015-05-30), 1 file(s) [reused from ..\..\lidar\]
  usgs_cmgp_sandy_2013             2013-14 USGS post-Hurricane Sandy lidar (2013-11-16 to 2014-12-31), 1 file(s) [reused from ..\..\lidar\]
  usace_nae_2014_newbury           2014 USACE NAE topobathy lidar, Newbury MA (2014-11-18 to 2014-11-20), 1 file(s) [reused from ..\..\lidar\]
  usace_nae_2013_ma_autumn         2013 USACE NAE topobathy lidar, Cuttyhunk/Marshfield/Menemsha/Nantucket (2013-09-28 to 2013-10-01), 1 file(s) [reused from ..\..\lidar\]
  usace_nae_2013_ma_june           2013 USACE NAE topobathy lidar, Massachusetts (June) (2013-06-13 to 2013-06-21), 1 file(s) [reused from ..\..\lidar\]
  usace_ncmp_2011_ma_nh            2011 USACE NCMP topobathy lidar, MA and NH (2011-09-25 to 2011-09-30), 1 file(s) [reused from ..\..\lidar\]
  usace_ncmp_2010                  2010 USACE NCMP topobathy lidar (2010-05-24 to 2010-07-10), 1 file(s) [reused from ..\..\lidar\]
