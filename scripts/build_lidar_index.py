#!/usr/bin/env python3
"""Build the small files of the MarshViewer LiDAR Viewer (data/lidar/) from the build manifests of scripts/build_lidar_cogs.py.

Run after build_lidar_cogs.py (elevation pass, --reused scan, --zstar pass); scripts/publish_lidar.sh then publishes everything.

Writes (data/lidar/, served from U:\\web\\massmarsh_rs\\marshviewer\\lidar\\):
  index.json        version, grid and format, coverage / unit-coverage / tide / Z* conventions, and surveys[] (newest last flight
                    first): key, label, short, agency, collected [first, last flight day], native_res, served_px, source_units,
                    vertical {datum, geoid, units_served}, topobathy, roles {ST: {role, cover_pct, units_with_data}}, cite [keys],
                    files[]: path (relative to lidar/: <key>/<ST>_<cell>.tif, or ../../lidar/<file> for a Massachusetts survey that
                    massmarshviewer.com already serves from U:\\web\\massmarsh_rs\\lidar\\), state, cell, bbox (file extent, lon/lat),
                    data_bbox, px, width, height, bytes, built (stamp, used as ?v=), valid_px, p2, p98, cite, and zstar
                    (zstar/<key>/<name>.tif, Int16 = z* x 1000), zstar_bytes, zstar_built and zstar_tide_values (the values
                    checksum of the tide table it was computed from, scripts/lidar_tide_values.py) when its Z* file is up to date.
                    dates_text (a survey whose collected dates are not flight days, e.g. Nantucket 2018: the record's time
                    frame) is shown by the page instead of "Flown <first> to <last>".
                    cover_pct = percent of the state's marsh unit area with data in the survey (from the built pixels: valid
                    pixels x their ground area, EPSG:5070, over the unit areas of data/units).
  citations.json    credits (shared credit lines), entries (one per cite key: text = the verified citation WORD FOR WORD with the
                    access date filled in, record_links, credits, license, processing = the modified-copy note, accessed,
                    verified = where the text comes from), zstar_sources (tide-level sources shown while Z* is on), unit_sources
                    (per state: the USGS conceptual marsh unit release, text = the ScienceBase record's citation word for word).
                    Record links name only records of the product and copy used (2026-12-18, see CITES).
  units/<ST>.json   {"surveys": [keys in index order], "units": {"<FID_CMU>": [[survey index, percent of the unit with data], ...]}}
  cov/<key>.json    {"cell_deg": 0.01, "files": {path: [[ix, iy], ...]}}: 0.01 degree cells holding data (ix = floor(lon x 100),
                    iy = floor(lat x 100)), from the built pixels
  readme.txt        the server folder's readme
  (tidal/<ST>.json are written by scripts/build_lidar_tidal.py; index.json lists them in tidal.states: path, built, units, bytes,
   sha256, values_sha256, source_counts per state, 2026-12-18.) Nothing written here may hold a workstation path (checked before
   anything is written).

Where the paths resolve (relative to the lidar/ folder of the site data host):
  server   https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/lidar/<key>/<ST>_<cell>.tif and .../lidar/zstar/...; a reused
           file ../../lidar/<file> resolves to https://marsh01.ecs.umass.edu/web/massmarsh_rs/lidar/<file> (and to marsh02's
           .../share/massmarsh_rs/lidar/<file> on the fallback host): both web copies hold that folder.
  ?local=1 (massmarsh/tool-lidar.js cogUrl) the small files from data/lidar/ (this repo); the COGs and zstar/ from data/server/lidar/,
           a git-ignored link to /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/cog; the reused files from
           data/server/massmarsh_lidar/, a git-ignored link to /mnt/marshdata/web/massmarsh_rs/lidar (read only). Checked 2026-12-18
           with scripts/local_server.py: every path of the test index answered a range request with a TIFF header.

Citations: the texts are read at run time from the verified list of 2026-12-17 (run 2, which re-fetched every record:
  VERIFIED below) and copied word for word; only the access-date placeholders are filled. Trailing notes in square brackets that
  the list appends after the citation ("   [native 1.25 ft QL1 layer]") are not part of the citation and are dropped; for entry 12
  the list's citation_alt holds two forms ("State form: ...   NOAA copy form: ..."), of which the State form is taken. Every text
  is compared with the first verified list (VERIFIED_A); where they differ the official record decided (entry 8: the three tile
  metadata titles 'USGS one meter x64y499 / x64y500 / x65y499 ME Eastern B2 2017', pubdate 20200330, which the run 2 form names)
  and the entry records it. Access date = the latest download date of the source files the survey's files use (manifests:
  creation time of each tile on its disk; reused Massachusetts files: processing_date of their source metadata). USGS form
  "accessed [Month DD, YYYY]" -> "accessed December 17, 2026"; NOAA form "[year accessed]" -> "2026".
  William's decisions applied: CT 2023 shows the CT GIS Office form and NOAA's record of the copy used; CT 2016 also the state's
  form; the USGS credit line is "Data available from U.S. Geological Survey, National Geospatial Program."; CT 2023 carries the
  USGS acknowledgement its metadata requests; every NOAA-distributed layer says it is a modified copy (NOAA open-data terms);
  no funding line, no disclaimer; Buzzards Bay 2015 never appears.

Usage (env Chapter3): python scripts/build_lidar_index.py [--allow-partial]
  The script re-plans every job of build_lidar_cogs.py (about 15 s) and writes "complete": true in index.json only when every
  planned job has an up-to-date manifest, every reused file is scanned and every file has its Z* file; otherwise it stops, unless
  --allow-partial is given (a test index, "complete": false, build_status lists what is missing). scripts/publish_lidar.sh refuses
  an index that is not complete. The test run of 2026-12-18 used --allow-partial (test cells only).
"""
import os, sys, json, glob, re, time, datetime, argparse
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_lidar_cogs as B                     # survey table, paths, unit cache (sets PROJ_DATA for GDAL)

SITE = B.SITE
OUT = os.path.join(SITE, 'data', 'lidar')
ROOT = B.ROOT
VERIFIED = '/home/williamcoast/.cache/marshviewer/lidar_groundwork/verify_citations/run2/out/verified_citations.json'
VERIFIED_A = '/home/williamcoast/.cache/massmarsh_rs/lidar_groundwork_20261217/verify_citations/verified_citations.json'
VDATUM_ZIP = '/media/williamcoast/ExtraSpace/SaltMarshDownloads/VDatum/vdatum_regional.zip'   # NOAA VDatum regional grids on disk

# ------------------------------------------------------------------------------------------------ survey descriptions
# role per state: primary (the survey the plan chose for the state), newer (approved 2026-12-18), older (reused Massachusetts
# epochs, CT 2016). collected: first and last flight day (verified list 2026-12-17). Labels and agencies from the port plan's draft.
INFO = {
    'ct_2023': dict(label='2023 Connecticut statewide lidar (CT State GIS Office)', short='2023 CT statewide',
                    agency='CT State GIS Office / Dewberry; NOAA Office for Coastal Management copy (DAV 10316)', collected=['2023-03-22', '2023-05-07'],
                    native_res='0.5 m (NOAA copy)', source_units='m', geoid='GEOID18 (InPort and WESM; the tile headers say GEOID12B)', topobathy=False,
                    roles={'CT': 'primary'}, cite=['ct2023_state', 'ct2023_noaa'], noaa=True,
                    src='the NOAA Digital Coast 0.5 m tiles (NAD83(2011) / Connecticut, metres)'),
    'ngs_lis_2023': dict(label='2023 NOAA NGS topobathy lidar, Long Island Sound', short='2023 NOAA NGS LIS', agency='NOAA National Geodetic Survey',
                         collected=['2023-03-05', '2023-10-28'], native_res='1 m', source_units='m', geoid='GEOID18 (metadata)', topobathy=True,
                         roles={'CT': 'newer'}, cite=['ngs_lis2023'], noaa=True, src='the NOAA 1 m tiles (NAD83(2011) / UTM 18N, metres)'),
    'usgs_ct_statewide_c16': dict(label='2016 Connecticut statewide lidar (USGS 3DEP CT_Statewide_C16)', short='2016 CT statewide',
                                  agency='USGS 3DEP; State of Connecticut / Capitol Region Council of Governments', collected=['2016-03-11', '2016-04-16'],
                                  native_res='1 m product (native 2 ftUS)', source_units='m', geoid='GEOID12B (WESM)', topobathy=False,
                                  roles={'CT': 'older'}, cite=['usgs_ct2016_1m', 'ct2016_state'], noaa=False,
                                  src='the USGS 1 m tiles (NAD83 / UTM 18N and 19N, metres; each zone warped on its own)'),
    'usgs_ma_centraleastern_2021_b21': dict(label='2021 USGS 3DEP Massachusetts Central/Eastern (QL1)', short='2021 USGS 3DEP MA',
                                            agency='USGS 3DEP (NV5 Geospatial)', collected=['2021-03-20', '2021-04-24'], native_res='0.5 m OPR',
                                            source_units='m', geoid='GEOID18', topobathy=False, roles={'MA': 'primary'}, cite=['usgs_ma2021_opr'], noaa=False,
                                            src='the USGS original product resolution 0.5 m tiles (NAD83(2011) / UTM 19N, metres)'),
    'ngs_coastal_maine_2022': dict(label='2022-23 NOAA NGS topobathy lidar, coastal Maine', short='2022-23 NOAA NGS ME',
                                   agency='NOAA National Geodetic Survey (NV5 Geospatial)', collected=['2022-10-06', '2023-12-16'], native_res='1 m',
                                   source_units='m', geoid='GEOID18 (metadata)', topobathy=True, roles={'ME': 'newer', 'NH': 'newer', 'MA': 'newer'},
                                   cite=['ngs_me2022'], noaa=True, src='the NOAA 1 m tiles (NAD83(2011) / UTM 19N, metres)'),
    'gbnerr_odiorne_2024': dict(label='2024 Great Bay NERR drone lidar, Odiorne Point', short='2024 GBNERR Odiorne', agency='Great Bay NERR; NOAA Office for Coastal Management',
                                collected=['2024-05-21', '2024-05-22'], native_res='1 ftUS DTM', source_units='ftUS', geoid='GEOID18 (metadata)', topobathy=False,
                                roles={'NH': 'newer'}, cite=['gbnerr2024'], noaa=True, src='the NOAA 1 ft tile (NAD83(2011) / New Hampshire, US survey feet)'),
    'usgs_nh_coastal_2019_b19': dict(label='2019-20 USGS 3DEP New Hampshire Coastal (QL1)', short='2019-20 USGS 3DEP NH',
                                     agency='USGS 3DEP (NV5 Geospatial / Quantum Spatial)', collected=['2019-11-23', '2020-04-23'],
                                     native_res='1.25 ftUS OPR (QL1, work unit NH_Coastal_1_2019)', source_units='ftUS', geoid='GEOID12B (WESM)', topobathy=False,
                                     roles={'NH': 'primary', 'ME': 'primary'}, cite=['usgs_nh2019_opr'], noaa=False,
                                     src='the USGS original product resolution 1.25 ft tiles of work unit NH_Coastal_1_2019 (NAD83(2011) / New Hampshire, US survey feet)'),
    'usgs_me_midcoast_2021_b21': dict(label='2021-22 USGS 3DEP Maine Midcoast', short='2021-22 USGS 3DEP ME mid', agency='USGS 3DEP (NV5 Geospatial)',
                                      collected=['2021-05-09', '2022-05-11'], native_res='1 m product', source_units='m', geoid='GEOID18', topobathy=False,
                                      roles={'ME': 'primary'}, cite=['usgs_me2021_1m'], noaa=False, src='the USGS 1 m tiles (NAD83 / UTM 19N, metres)'),
    'usgs_me_southcentral_b22': dict(label='2022 USGS 3DEP Maine South Central', short='2022 USGS 3DEP ME', agency='USGS 3DEP (NV5 Geospatial)',
                                     collected=['2022-04-07', '2022-04-21'], native_res='1 m product', source_units='m', geoid='GEOID18', topobathy=False,
                                     roles={'ME': 'primary'}, cite=['usgs_me2022sc_1m'], noaa=False, src='the USGS 1 m tiles (NAD83 / UTM 19N, metres)'),
    'usgs_me_southcoastal_2020_a20': dict(label='2020 USGS 3DEP Maine South Coastal', short='2020 USGS 3DEP ME south', agency='USGS 3DEP (NV5 Geospatial / Quantum Spatial)',
                                          collected=['2020-05-17', '2020-06-10'], native_res='1 m product', source_units='m', geoid='GEOID18', topobathy=False,
                                          roles={'ME': 'primary'}, cite=['usgs_me2020_1m'], noaa=False, src='the USGS 1 m tiles (NAD83 / UTM 19N, metres)'),
    'usgs_me_eastern_b2_2017': dict(label='2017 USGS 3DEP Eastern Maine (B2)', short='2017 USGS 3DEP ME east', agency='USGS 3DEP (Quantum Spatial)',
                                    collected=['2017-04-30', '2017-12-04'], native_res='1 m (legacy product)', source_units='m', geoid='not checked', topobathy=False,
                                    roles={'ME': 'primary'}, cite=['usgs_me2017_1m'], noaa=False,
                                    src='the USGS legacy 1 m tiles x64y499, x64y500 and x65y499 (NAD83 / UTM 19N, metres)'),
    # reused Massachusetts surveys (massmarshviewer.com files, read in place)
    # Nantucket 2018 (InPort 67488, checked 2026-12-18): time frame 2018-05-01 to 2018-10-15, whose end is the record's publication date,
    # not a flight day ("Lidar was collected in early to mid 2018"); DEM cell size 2 ft per the record ("Raster Cell Size = 2 Foot",
    # "2 feet grid spacing"), although the sizes of the bulk tiles suggest 1 ft (not checked: no tile header read); NAVD88 (GEOID12B).
    'nantucket_2018': dict(label='2018 Town of Nantucket lidar (MassGIS)', short='2018 Nantucket', agency='Town of Nantucket / Sanborn; NOAA Office for Coastal Management copy',
                           collected=['2018-05-01', '2018-10-15'], dates_text='Flown early to mid 2018 (record time frame 2018-05-01 to 2018-10-15)',
                           native_res='1 m DEM (source DEM: 2 ftUS cells per its record)', source_units='ftUS', geoid='GEOID12B (InPort 67488)', topobathy=False,
                           roles={'MA': 'primary'}, cite=['nantucket2018'], noaa=True),
    'usace_ncmp_2018': dict(label='2018 USACE NCMP topobathy lidar', short='2018 USACE NCMP', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                            collected=['2018-05-09', '2018-08-27'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                            roles={'MA': 'older'}, cite=['usace_ncmp2018'], noaa=True, note='Massachusetts flights 2018-05-09 to 08-27 (whole survey to 2018-09-05)'),
    'ngs_mv_nantucket_2016': dict(label="2016 NOAA NGS topobathy lidar, Martha's Vineyard and Nantucket", short='2016 NOAA NGS MV/Nantucket', agency='NOAA National Geodetic Survey',
                                  collected=['2016-10-04', '2016-11-01'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                                  roles={'MA': 'older'}, cite=['ngs_mvn2016'], noaa=True),
    'usace_nae_2015_ma': dict(label='2015 USACE NAE topobathy lidar, Massachusetts', short='2015 USACE NAE', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                              collected=['2015-05-26', '2015-05-30'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                              roles={'MA': 'older'}, cite=['usace_ma2015'], noaa=True),
    'usace_nae_2014_newbury': dict(label='2014 USACE NAE topobathy lidar, Newbury MA', short='2014 USACE Newbury', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                                   collected=['2014-11-18', '2014-11-20'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                                   roles={'MA': 'older'}, cite=['usace_newbury2014'], noaa=True),
    'usgs_cmgp_sandy_2013': dict(label='2013-14 USGS post-Hurricane Sandy lidar', short='2013-14 USGS post-Sandy', agency='USGS Coastal and Marine Geology Program (Woolpert)',
                                 collected=['2013-11-16', '2014-12-31'], native_res='1 m', source_units='m', geoid='GEOID12A', topobathy=False,
                                 roles={'MA': 'older'}, cite=['usgs_cmgp_sandy'], noaa=False),
    'usace_nae_2013_ma_autumn': dict(label='2013 USACE NAE topobathy lidar, Cuttyhunk/Marshfield/Menemsha/Nantucket', short='2013 USACE NAE autumn',
                                     agency='USACE JALBTCX; NOAA Office for Coastal Management', collected=['2013-09-28', '2013-10-01'], native_res='1 m', source_units='m',
                                     geoid='not checked', topobathy=True, roles={'MA': 'older'}, cite=['usace_ma2013oct'], noaa=True),
    'usace_nae_2013_ma_june': dict(label='2013 USACE NAE topobathy lidar, Massachusetts (June)', short='2013 USACE NAE June', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                                   collected=['2013-06-13', '2013-06-21'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                                   roles={'MA': 'older'}, cite=['usace_ma2013jun'], noaa=True),
    'usace_ncmp_2011_ma_nh': dict(label='2011 USACE NCMP topobathy lidar, MA and NH', short='2011 USACE NCMP', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                                  collected=['2011-09-25', '2011-09-30'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                                  roles={'MA': 'older'}, cite=['usace_ncmp2011'], noaa=True),
    'usace_ncmp_2010': dict(label='2010 USACE NCMP topobathy lidar', short='2010 USACE NCMP', agency='USACE JALBTCX; NOAA Office for Coastal Management',
                            collected=['2010-05-24', '2010-07-10'], native_res='1 m', source_units='m', geoid='not checked', topobathy=True,
                            roles={'MA': 'older'}, cite=['usace_ncmp2010'], noaa=True),
}

# ------------------------------------------------------------------------------------------------ citations
# cite key -> verified list entry n and field (part: one form out of a field that holds two), credits, licence, record links
PD = 'Public domain: "Map services and data downloaded from The National Map are free and in the public domain." (USGS FAQ)'
CC0 = 'CC0 1.0 (https://creativecommons.org/publicdomain/zero/1.0/) per InPort 75495'
SB = 'https://www.sciencebase.gov/catalog/item/'
SB_3DEP = [SB + '543e6b86e4b0fd76af69cf4c']      # the 3DEP 1 m DEM collection: the parent of every 1 m tile record (1 m products only)
SB_OPR = [SB + '530f4226e4b0e7e46bd2c315']       # the 3DEP original product resolution (OPR) DEM collection (OPR products only)
# Record links (2026-12-18): only records of the product and copy actually used (the build manifests' source tiles): the collection
# of that product plus a tile record of it. Not linked: the 1 m collection and 1 m tile records for the OPR layers (MA 2021, NH
# 2019), NOAA's copy of CT 2016 (InPort 49408; the USGS 1 m tiles were used), NOAA's point-cloud record of the 2013-14 post-Sandy
# survey (InPort 49846; the DEM was built from the USGS OPR tiles), and the republished ME_EasternME_2017_A17 tile 65c711a2 (the
# Eastport units use the legacy ME_Eastern_B2_2017 tiles x64y499, x64y500, x65y499, whose records are linked).
CITES = {
    'ct2023_state': dict(n=1, field='citation', credits=['ct_named', 'usgs_ack_ct'], license=CC0, form='CT GIS Office (the state\'s requested form)',
                         record_links=['https://maps.cteco.uconn.edu/data/flight2023/', 'https://www.fisheries.noaa.gov/inport/item/75495', 'https://www.fisheries.noaa.gov/inport/item/75570']),
    'ct2023_noaa': dict(n=1, field='citation_alt', credits=['ct_named', 'usgs_ack_ct'], license=CC0, form='NOAA record of the copy used (DAV 10316)',
                        record_links=['https://www.fisheries.noaa.gov/inport/item/75495', 'https://www.fisheries.noaa.gov/inport/item/75570', 'https://maps.cteco.uconn.edu/data/flight2023/']),
    'usgs_ma2021_opr': dict(n=2, field='citation_alt', credits=['usgs_tnm'], license=PD,
                            record_links=SB_OPR + [SB + '634a5bddd34e47431c14952b']),          # OPR tile record MA_CentralEastern_2021_B21 be_19TBG250656
    'usgs_nh2019_opr': dict(n=4, field='citation', credits=['usgs_tnm'], license=PD,
                            record_links=SB_OPR + [SB + '629eed8fd34ec53d276f9a36']),          # OPR tile record NH_Coastal_2019_B19 00000650
    'usgs_me2020_1m': dict(n=5, field='citation', credits=['usgs_tnm'], license=PD, record_links=SB_3DEP + [SB + '61a9b2f0d34eb622f699ad1e']),
    'usgs_me2021_1m': dict(n=6, field='citation', credits=['usgs_tnm'], license=PD, record_links=SB_3DEP + [SB + '6402dfb6d34e69298812c4a0']),
    'usgs_me2022sc_1m': dict(n=7, field='citation', credits=['usgs_tnm'], license=PD, record_links=SB_3DEP + [SB + '66716b36d34e84915adb4089']),
    'usgs_me2017_1m': dict(n=8, field='citation', credits=['usgs_tnm'], license=PD,
                           record_links=SB_3DEP + [SB + '5ead027c82cefae35a252bdd', SB + '5ead027c82cefae35a252be3', SB + '5ead035382cefae35a253015'],   # x64y499, x64y500, x65y499 (published 2020-03-30)
                           official='the three tiles\' metadata titles "USGS one meter x64y499 ME Eastern B2 2017", "USGS one meter x64y500 ME Eastern B2 2017", "USGS one meter x65y499 ME Eastern B2 2017", pubdate 20200330 (USGS metadata saved by the run 2 verification, fetched/usgs/legacy/*_meta.xml); the run 2 form names the three tiles, the first list dropped the tile numbers'),
    'usgs_ct2016_1m': dict(n=12, field='citation', credits=['usgs_tnm'], license=PD,
                           record_links=SB_3DEP + [SB + '619c37d9d34eb622f6931faf']),
    'ct2016_state': dict(n=12, field='citation_alt', part='State form', credits=[], form='State of Connecticut (the state\'s requested form)',
                         record_links=['http://cteco.uconn.edu/data/flight2016/index.htm']),
    'ngs_me2022': dict(n=9, field='citation', credits=['noaa'], record_links=['https://www.fisheries.noaa.gov/inport/item/77200', 'https://www.fisheries.noaa.gov/inport/item/77189']),
    'gbnerr2024': dict(n=11, field='citation', credits=['gbnerr_named'], record_links=['https://www.fisheries.noaa.gov/inport/item/73527']),
    'ngs_lis2023': dict(n=28, field='citation', credits=['noaa'], record_links=['https://www.fisheries.noaa.gov/inport/item/74870']),
    'nantucket2018': dict(n=3, field='citation', credits=['nantucket_named'], record_links=['https://www.fisheries.noaa.gov/inport/item/67488', 'https://www.fisheries.noaa.gov/inport/item/67485']),
    'usace_ncmp2018': dict(n=13, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/55882']),
    'usace_ncmp2010': dict(n=14, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/66503']),
    'usgs_cmgp_sandy': dict(n=15, field='citation', credits=['usgs_tnm'], license=PD,
                            record_links=SB_OPR + [SB + '624e9d28d34e21f827686d01']),          # OPR tile record New_England_CMGP_SANDY_LiDAR 19TBF580765 (2013-11-16 to 2014-12-31)
    'usace_ma2013jun': dict(n=16, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/65415']),
    'usace_ma2013oct': dict(n=17, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/65424']),
    'usace_newbury2014': dict(n=18, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/64731']),
    'usace_ncmp2011': dict(n=19, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/65839']),
    'ngs_mvn2016': dict(n=20, field='citation', credits=['noaa'], record_links=['https://www.fisheries.noaa.gov/inport/item/51268']),
    'usace_ma2015': dict(n=21, field='citation', credits=['jalbtcx'], record_links=['https://www.fisheries.noaa.gov/inport/item/49433']),
}
assert not any(c['n'] == 22 for c in CITES.values()), 'Buzzards Bay 2015 (entry 22) is never cited'

CREDITS = {   # short credit lines from the records' requests (port plan draft, plan_cda61ff5); the USGS line is William's wording
    'usgs_tnm': dict(text='Data available from U.S. Geological Survey, National Geospatial Program.', shared=True,
                     source='USGS FAQ "Are there any costs or restrictions to usage of data downloaded from The National Map?"; wording fixed by William 2026-12-18',
                     url='https://www.usgs.gov/faqs/are-there-any-costs-or-restrictions-usage-data-downloaded-national-map'),
    'noaa': dict(text='Credit: National Oceanic and Atmospheric Administration (NOAA).', shared=True,
                 source='NGS records: "We request that you credit the National Oceanic and Atmospheric Administration (NOAA) when you use these data in a report, publication, or presentation." (InPort 77200, 51268, 74870)'),
    'jalbtcx': dict(text='Acknowledgement: Joint Airborne Lidar Bathymetry Technical Center of eXpertise (JALBTCX), U.S. Army Corps of Engineers.', shared=True,
                    source='USACE records: "Acknowledgement of the Joint Airborne Lidar Bathymetry Technical Center of eXpertise (JALBTCX) would be appreciated in any publications or derived products." (InPort 49433, 55882; "U.S. Army Corps of Engineers (USACE), JALBTCX" in 64731, 65415, 65424, 65839; "JALBTCX" in 66503)'),
    'ct_named': dict(text='Credit: State of Connecticut; Dewberry.', shared=False, source='InPort 75495 Data Set Credit'),
    'usgs_ack_ct': dict(text='Acknowledgement: U.S. Geological Survey.', shared=False,
                        source='CT ECO 2023 DEM metadata (use constraints): "Acknowledgement of the U.S. Geological Survey would be appreciated for products derived from these data."'),
    'nantucket_named': dict(text='Credit: Sanborn Map Company, Inc., Town of Nantucket.', shared=False, source='InPort 67488 Data Set Credit'),
    'gbnerr_named': dict(text='Credit: Great Bay NERR (National Estuarine Research Reserve).', shared=False, source='InPort 73527 Data Set Credit'),
}
for _c in CITES.values():
    for _k in _c['credits']: assert _k in CREDITS, _k

# Marsh unit citations (2026-12-18): the "citation" field of each state's USGS release record on ScienceBase, word for word, read from
# the copies saved on 2026-12-17 (the same texts in the review's fetch of 2026-12-18; CT carries "(ver. 2.0, April 2024)"). The page
# shows these under "Marsh units"; data/units/index.json carries the same texts for the site's other uses.
UNIT_RECORD_FILE = '/home/williamcoast/.cache/marshviewer/lidar_groundwork/port_plan/fetched/sb_{st}_item.json'
UNIT_ITEMS = {'ME': '657b3ac7d34e952b2274ba98', 'NH': '6a1f36bbb66b018da518f5bb', 'MA': '60f79c4dd34e9143a4ba4e04', 'CT': '64c406bdd34e70357a33d413'}
WORKSTATION_PATHS = ('/home/', '/media/', '/mnt/', '/vsizip/', '/tmp/')   # never in a published file (2026-12-18)


def unit_sources():
    out = {}
    for st, item in UNIT_ITEMS.items():
        p = UNIT_RECORD_FILE.format(st=st); r = json.load(open(p))
        if r.get('id') != item or not r.get('citation'): raise RuntimeError(f'{p}: not the ScienceBase record {item} or no citation in it')
        out[st] = dict(text=r['citation'], record_links=[SB + item], title=r.get('title'),
                       verified=f'ScienceBase release record {item}, "citation" field, word for word (copy saved 2026-12-17, sb_{st}_item.json)')
    return out


def strip_note(t):
    """Drop the verification note the list appends after a citation ('   [native 1.25 ft QL1 layer]')."""
    return re.sub(r'\s{3}\[[^\]]*\]\s*$', '', t).strip() if t else t


def verified_text(lists, c):
    """(text, provenance) of one citation, word for word from the run 2 list, compared with the first list."""
    vb, va = lists
    eb = next(e for e in vb['layers'] if e['n'] == c['n'])
    tb = eb[c['field']]
    if c.get('part'):
        m = re.match(r'State form:\s*(.*?)\s{3}NOAA copy form:\s*(.*)$', tb)
        if not m: raise RuntimeError(f'entry {c["n"]} {c["field"]}: two forms expected, got {tb!r}')
        tb = m.group(1) if c['part'] == 'State form' else m.group(2)
    else:
        tb = strip_note(tb)
    prov = f'verified_citations.json run 2 (2026-12-17) entry {c["n"]} ({eb["key"]}), field {c["field"]}' + (f', {c["part"]}' if c.get('part') else '') + f'; status {eb["status"]}'
    ea = next((e for e in va['layers'] if e.get('n') == c['n']), None)
    ta = strip_note(ea.get(c['field'])) if ea else None
    if c.get('part'):
        prov += '; the first list (verify_citations/verified_citations.json) does not carry this form'
    elif ta == tb:
        prov += '; identical in the first list'
    else:
        if not c.get('official'): raise RuntimeError(f'entry {c["n"]} {c["field"]} differs between the two verified lists and no official-record note is configured')
        prov += f'; differs from the first list ({ta!r}): the official record decided: {c["official"]}'
    return tb, prov


def fill_access(text, day):
    d = datetime.date.fromisoformat(day)
    out = text.replace('[Month DD, YYYY]', f'{d.strftime("%B")} {d.day}, {d.year}').replace('[year accessed]', str(d.year))
    if '[' in out and re.search(r'\[(Month|year)', out): raise RuntimeError(f'unfilled placeholder in {out!r}')
    return out


def processing_note(key, info, files):
    """The modified-copy note (USGS: describe modifications; NOAA open-data terms: never present modified data as unaltered)."""
    noaa = ' This is a modified copy, not the original, unaltered NOAA data.' if info.get('noaa') else ''
    reused = files and files[0]['path'].startswith('../../')
    if reused:
        meta = files[0].get('_meta') or {}
        crs = meta.get('output_crs', 'a projected CRS')
        ft = ', elevations converted from US survey feet to metres' if key == 'nantucket_2018' else ''
        return (f'Processing (massmarshviewer.com copy, reused here): source tiles mosaicked and cut to the dissolved Massachusetts marsh-unit boundary '
                f'(holes filled) with nearest-neighbour resampling to {crs} at about 1 m{ft}, then reprojected to Web Mercator (EPSG:3857) at 1.35 m '
                f'(about 1 m on the ground) with bilinear resampling and stored as a Cloud-Optimized GeoTIFF; metres NAVD88.' + noaa)
    pxs = sorted({f['px'] for f in files}); sts = sorted({f['state'] for f in files})
    px = pxs[0]; ground = 0.5 if px == B.PX_FINE else 1.0
    ft = '; elevations converted from US survey feet to metres (x 1200/3937)' if info.get('source_units') == 'ftUS' else ''
    names = [{'ME': 'Maine', 'NH': 'New Hampshire', 'MA': 'Massachusetts', 'CT': 'Connecticut'}[s] for s in sts]
    states = names[0] if len(names) == 1 else ', '.join(names[:-1]) + ' and ' + names[-1]          # "Massachusetts, Maine and New Hampshire"
    return (f'Processing for MarshViewer: {info["src"]} reprojected to Web Mercator (EPSG:3857) with bilinear resampling to {px} m pixels '
            f'(about {ground} m on the ground){ft}, cut to the USGS conceptual marsh units of {states} (pixels whose centre '
            f'lies in a unit) and stored as Cloud-Optimized GeoTIFFs in metres NAVD88; no other change to the elevations.' + noaa)


def stamp(iso):
    return iso.replace('-', '').replace(':', '')[:15] if iso else ''


def file_extent(gt, w, h):
    x0, y1 = gt[0], gt[3]; x1, y0 = x0 + w * gt[1], y1 + h * gt[5]
    return [round(float(B.x2lon(x0)), 6), round(float(B.y2lat(y0)), 6), round(float(B.x2lon(x1)), 6), round(float(B.y2lat(y1)), 6)]


def zstar_record(key, name, elev_path, tide_values):
    """Z* path relative to lidar/ when the Z* file exists and its manifest's signature is that of the current elevation file, the
    current VALUES of its state's tide table (tide_values: state -> values_sha256) and the current unit source; else None."""
    mp = os.path.join(ROOT, 'manifest', 'zstar', key, name.replace('.tif', '.json'))
    zp = os.path.join(ROOT, 'cog', 'zstar', key, name)
    if not (os.path.exists(mp) and os.path.exists(zp)): return None
    m = json.load(open(mp))
    st = m.get('state'); tv = tide_values.get(st)
    if tv is None: return None                                                              # no tide table for its state
    if m.get('signature') != [B.BUILDER_VERSION, B.file_sig(elev_path), B.ZSIG_TIDE + tv, B.units_signature()]: return None   # elevation file, tide values or units changed since
    if os.path.getsize(zp) != m['zstar']['bytes'] or m['zstar']['tidal'].get('values_sha256') != tv: return None
    return dict(zstar=f'zstar/{key}/{name}', zstar_bytes=m['zstar']['bytes'], zstar_built=stamp(m['built']),
                zstar_p2=m['zstar']['p2'], zstar_p98=m['zstar']['p98'], zstar_tide_values=tv)


def tidal_files():
    """The tide tables the page reads (tidal/<ST>.json, written by scripts/build_lidar_tidal.py): per state its path (relative to lidar/),
    build time, number of units, bytes, sha256 of the file (publish_lidar.sh publishes only this very file), values_sha256 (state,
    epoch, MSL and MHW of every unit: what the Z* files were computed from; every Z* manifest records it, zstar_record and
    publish_lidar.sh drop or refuse a Z* file whose table values differ) and the number of units per source code (header counts)."""
    out = {}
    for st in B.UNIT_STATES:
        p = os.path.join(OUT, 'tidal', f'{st}.json')
        if not os.path.exists(p): continue
        d = json.load(open(p)); h = d.get('header') or {}
        out[st] = dict(path=f'tidal/{st}.json', built=h.get('built'), units=len(d.get('units') or {}), bytes=os.path.getsize(p), sha256=B.sha256(p),
                       values_sha256=B.TV.values_sha256(d), source_counts=h.get('counts'))
    return out


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--allow-partial', action='store_true'); a = ap.parse_args()
    t0 = time.time()
    lists = (json.load(open(VERIFIED)), json.load(open(VERIFIED_A)))
    # unit areas (EPSG:5070 m2) per state and FID_CMU
    areas = {}
    for st in B.UNIT_STATES:
        fid, _, ar = B.units_of(st); areas[st] = dict(zip(fid.tolist(), ar.tolist()))
    tides = tidal_files(); tide_values = {st: t['values_sha256'] for st, t in tides.items()}
    surveys = {}
    # built files
    for m in sorted(glob.glob(os.path.join(ROOT, 'manifest', '*', '*.json'))):
        if '/manifest/reused/' in m or '/manifest/zstar/' in m: continue
        r = json.load(open(m))
        if r.get('error') or r.get('empty'): continue
        if r['survey'] not in B.SURVEY: continue
        ep = os.path.join(ROOT, 'cog', r['path'])
        if not os.path.exists(ep) or os.path.getsize(ep) != r['bytes']:
            raise RuntimeError(f'{ep} missing or not the size its manifest records')
        f = dict(path=r['path'], state=r['state'], cell=r['cell'], bbox=r['bbox'], data_bbox=r['bbox'], px=r['px'], width=r['width'], height=r['height'],
                 bytes=r['bytes'], built=stamp(r['built']), valid_px=r['valid_pixels'], p2=r['p2'], p98=r['p98'])
        f.update(zstar_record(r['survey'], os.path.basename(ep), ep, tide_values) or {})
        f['_units'] = r['units']; f['_cov'] = r['cov_cells']; f['_downloaded'] = r['downloaded']['last']
        surveys.setdefault(r['survey'], []).append(f)
    # reused files
    for rr in B.REUSED:
        m = os.path.join(ROOT, 'manifest', 'reused', rr['key'], rr['file'].replace('.tif', '.json'))
        if not os.path.exists(m):
            if a.allow_partial: continue
            raise RuntimeError(f'no scan of the reused file {rr["file"]}: run build_lidar_cogs.py --reused')
        r = json.load(open(m))
        src = os.path.join(B.SERVED_MA, rr['file'])
        if r['signature'][1] != B.file_sig(src): raise RuntimeError(f'{src} changed since its scan: run build_lidar_cogs.py --reused')
        f = dict(path=r['served_path'], state=rr['state'], bbox=file_extent(r['geotransform'], r['width'], r['height']), data_bbox=r['data_bbox'],
                 px=round(r['px'], 6), width=r['width'], height=r['height'], bytes=r['bytes'],
                 built=datetime.datetime.fromtimestamp(os.path.getmtime(src)).strftime('%Y%m%dT%H%M%S'), valid_px=r['valid_pixels'], p2=r['p2'], p98=r['p98'],
                 valid_outside_units=r['valid_outside_units'])
        f.update(zstar_record(rr['key'], rr['file'], src, tide_values) or {})
        f['_units'] = r['units']; f['_cov'] = r['cov_cells']; f['_downloaded'] = r['downloaded']['last']; f['_meta'] = r.get('source_metadata')
        surveys.setdefault(rr['key'], []).append(f)
    missing = [s['key'] for s in B.SURVEYS if s['key'] not in surveys]
    # completeness: every job of the full plan (re-planned now, tile index refreshed) has an up-to-date manifest (a file or "empty"),
    # every reused file is scanned, and every elevation file has its Z* file; scripts/publish_lidar.sh refuses an incomplete index
    jobs = B.plan_jobs(B.SURVEYS, refresh=True)
    stale = []
    for j in jobs:
        mp = os.path.join(ROOT, 'manifest', j['key'], f'{j["cell"]}.json')
        if not os.path.exists(mp) or json.load(open(mp)).get('signature') != j['sig']: stale.append(f'{j["key"]}:{j["cell"]}')
    unscanned = [rr['key'] for rr in B.REUSED if rr['key'] not in surveys]
    no_z = [f['path'] for fs in surveys.values() for f in fs if not f.get('zstar')]
    complete = not (missing or stale or unscanned or no_z)
    if not complete and not a.allow_partial:
        raise RuntimeError(f'incomplete build: {len(stale)} of {len(jobs)} planned jobs not built or out of date (e.g. {stale[:5]}), surveys without files {missing}, '
                           f'reused files not scanned {unscanned}, files without Z* {no_z[:5]}; finish the build or use --allow-partial for a test index')
    # coverage per survey and state
    order = sorted(surveys, key=lambda k: (INFO[k]['collected'][1], k), reverse=True)
    unit_cov = {st: {} for st in B.UNIT_STATES}
    index_surveys = []; cov_out = {}; accessed = {}
    for si, key in enumerate(order):
        info = INFO[key]; files = sorted(surveys[key], key=lambda f: f['path'])
        per_state = {}
        for f in files:
            st = f['state']; ps = per_state.setdefault(st, {})
            for fid, (upx, vpx, varea) in f['_units'].items():
                if vpx > 0: ps[int(fid)] = ps.get(int(fid), 0.0) + varea
        roles = {}
        for st, ps in per_state.items():
            tot = sum(areas[st].values())
            got = sum(min(v, areas[st][fid]) for fid, v in ps.items())
            roles[st] = dict(role=info['roles'].get(st, 'other'), cover_pct=round(100.0 * got / tot, 2), units_with_data=len(ps))
            for fid, v in ps.items():
                pct = 100.0 * v / areas[st][fid]
                unit_cov[st].setdefault(str(fid), []).append([si, max(0.1, min(100.0, round(pct, 1)))])
        accessed[key] = max(f['_downloaded'] for f in files)
        cov_out[key] = {'cell_deg': B.COV_DEG, 'cell_id': '[floor(lon x 100), floor(lat x 100)]', 'files': {f['path']: f['_cov'] for f in files}}
        clean = [{k: v for k, v in f.items() if not k.startswith('_')} | {'cite': info['cite']} for f in files]
        sv = dict(key=key, label=info['label'], short=info['short'], agency=info['agency'], collected=info['collected'], native_res=info['native_res'],
                  served_px=sorted({f['px'] for f in files}), source_units=info['source_units'],
                  vertical=dict(datum='NAVD88', geoid=info['geoid'], units_served='m'), topobathy=info['topobathy'], roles=roles, cite=info['cite'],
                  reused=files[0]['path'].startswith('../../'), files=clean)
        if info.get('note'): sv['note'] = info['note']
        if info.get('dates_text'): sv['dates_text'] = info['dates_text']      # shown instead of "Flown <first> to <last>" (collected = the record's time frame)
        sv['_proc'] = processing_note(key, info, files)
        index_surveys.append(sv)
    built = time.strftime('%Y-%m-%dT%H:%M:%S'); version = time.strftime('%Y%m%dT%H%M')
    # citations
    entries = {}
    for sv in index_surveys:
        for ck in sv['cite']:
            c = CITES[ck]
            text, prov = verified_text(lists, c)
            day = accessed[sv['key']]
            e = dict(text=fill_access(text, day), survey=sv['key'], record_links=c['record_links'], credits=c['credits'], processing=sv['_proc'],
                     accessed=day, accessed_rule=('latest creation date (download) of the source tiles used, on their disks' if not sv['reused'] else
                                                 'processing_date of the source DEM (download_single_dataset.py downloads the tiles, builds the DEM and deletes the tiles in one run)'),
                     verified=prov)
            if c.get('form'): e['form'] = c['form']
            if c.get('license'): e['license'] = c['license']
            entries[ck] = e
    for sv in index_surveys: sv.pop('_proc')
    vd_day = datetime.date.fromtimestamp(float(os.popen(f"stat -c %W '{VDATUM_ZIP}'").read().strip() or 0)).isoformat() if os.path.exists(VDATUM_ZIP) else None
    # the VDatum regional grids that gave values (the tide tables' headers: build_lidar_tidal.py lists the regions whose grids converted a point)
    def regions_of(t):                                  # header inputs.vdatum.regions (since 2026-12-18) or inputs.vdatum_regions (before)
        inp = (json.load(open(os.path.join(OUT, t['path']))).get('header') or {}).get('inputs') or {}
        return list(((inp.get('vdatum') or {}).get('regions') or {}).keys()) + [r for r in (inp.get('vdatum_regions') or {}) if r != 'folder']
    vd_regions = sorted({r for t in tides.values() for r in regions_of(t)})
    vd_list = ', '.join(vd_regions[:-1]) + ' and ' + vd_regions[-1] if len(vd_regions) > 1 else ''.join(vd_regions)
    # public texts (2026-12-18): they describe the method; no internal file or unpublished work is named
    zstar_sources = {
        'noaa_vdatum': dict(item=f'NOAA VDatum tidal datums, epoch 1983-2001 (regional grids {vd_list}): mean sea level and mean high water of every marsh unit',
                            text=fill_access('Office of Coast Survey, [year accessed]: Vertical Datum Transformation [InPort metadata record], https://www.fisheries.noaa.gov/inport/item/39987.', vd_day) if vd_day else None,
                            record_links=['https://www.fisheries.noaa.gov/inport/item/39987', 'https://vdatum.noaa.gov/welcome.html'],
                            note='Tide levels of each marsh unit from NOAA VDatum (epoch 1983-2001): MSL from VDatum at a point inside the unit, or, where VDatum has no value there, '
                                 'the median of the VDatum values of its pools or an inverse-distance mean of nearby VDatum values; MHW from VDatum at nearby pools, carried to the unit '
                                 'by inverse distance (in Massachusetts scaled to the USGS mean tidal range of the unit). z* = (E - MSL) / (MHW - MSL): 0 at mean sea level, '
                                 '1 at mean high water. Each pixel uses its own unit.',
                            verified='port plan 2026-12-17 (session cda61ff5, InPort 39987 "Short Metadata Record Citation" form); year accessed = download of the VDatum regional grids (vdatum_regional.zip, created on its disk ' + str(vd_day) + ')',
                            states=['ME', 'NH', 'MA', 'CT']),
        'usgs_mn_ma': dict(item='Mean tidal range of marsh units in Massachusetts salt marshes (Massachusetts MHW = USGS mean tidal range x the unit\'s VDatum ratio of mean high water to mean tidal range)',
                           text='Ackerman, K.V., Defne, Z., and Ganju, N.K., 2021, Geospatial Characterization of Salt Marshes for Massachusetts: U.S. Geological Survey data release, https://doi.org/10.5066/P97E086F.',
                           record_links=['https://www.sciencebase.gov/catalog/item/60f99371d34e3ccd82fe3fd7', 'https://doi.org/10.5066/P97E086F'],
                           verified='port plan 2026-12-17 (session cda61ff5, ScienceBase record opened)', states=['MA']),
    }
    units_cites = unit_sources()
    try:                                                # data/units/index.json (the site's unit files) should carry the same texts
        ui = json.load(open(os.path.join(SITE, 'data', 'units', 'index.json'))).get('citations') or {}
        for st, u in units_cites.items():
            if ui.get(st) != u['text']: print(f'WARNING data/units/index.json citation of {st} differs from the ScienceBase record: {ui.get(st)!r}')
    except OSError: pass
    cites = dict(version=version, built=built, credits=CREDITS, entries=entries, zstar_sources=zstar_sources, unit_sources=units_cites,
                 method='Citation texts copied word for word from the verified list of 2026-12-17 (run 2) with the access date filled in; see each entry\'s "verified". '
                        'Marsh unit citations: the "citation" field of each state\'s USGS release record (unit_sources). '
                        'Credit lines from the records\' requests. Processing notes describe the changes made to the data (USGS use constraint; NOAA open-data terms).')
    index = dict(version=version, built=built, crs='EPSG:3857', px=[B.PX_FINE, B.PX_COARSE],
                 grid='pixel edges at whole multiples of the pixel size from the EPSG:3857 origin (gdalwarp -tap); 0.675 m (0.5 m on the ground) for 0.5 m and finer surveys, 1.35 m (1 m) for 1 m surveys; 1.35 = 2 x 0.675, so all new files line up. The reused Massachusetts files keep their own 1.35 m grids.',
                 dtype='Float32', nodata=B.NODATA, scale=1, units='m', vertical='NAVD88 (geoid model per survey in surveys[].vertical; no geoid correction between surveys)',
                 clip='exactly the USGS conceptual marsh units of the file\'s state (pixel centre inside a unit); the reused Massachusetts files were cut by massmarshviewer.com to the dissolved Massachusetts unit boundary (holes filled), so a few percent of their pixels lie outside the units (files[].valid_outside_units)',
                 tiling=dict(cell_deg=B.CELL_DEG, name='<survey key>/<ST>_<cell>.tif, cell = south-west corner: MA_n425w0710 = 42.5 N, 71.0 W (the cell 42.5-43.0 N, 71.0-70.5 W); a pixel belongs to the cell holding its centre'),
                 coverage=dict(cell_deg=B.COV_DEG, file='cov/<key>.json', what='0.01 degree cells [floor(lon x 100), floor(lat x 100)] holding data, per file, from the built pixels'),
                 unit_coverage=dict(file='units/<ST>.json', key='FID_CMU', what='[survey index in surveys[], percent of the unit area with data] (valid pixels x their EPSG:5070 ground area over the unit area; 0.1 = any data)'),
                 tidal=dict(file='tidal/<ST>.json', epoch='1983-2001', key='FID_CMU', script='scripts/build_lidar_tidal.py', states=tides),
                 zstar=dict(dtype='Int16', scale=1000, nodata=B.Z_NODATA, clip=32.767, folder='zstar/<survey key>/<file name of the elevation file>',
                            definition='z* = (E - MSL) / (MHW - MSL), MHW measured above local MSL: 0 at mean sea level, 1 at mean high water, with the 1983-2001 tide levels of the marsh unit under each pixel (tidal/<ST>.json); pixels outside the units are nodata'),
                 citations='citations.json',
                 complete=complete, build_status=dict(planned_jobs=len(jobs), jobs_not_built=len(stale), not_built_examples=stale[:20],
                                                      surveys_without_files=missing, reused_not_scanned=unscanned, files_without_zstar=len(no_z)),
                 surveys=index_surveys)
    # nothing published may carry a workstation path (2026-12-18): the index, the citations, the coverage files and the tide tables
    pub = json.dumps([index, cites, cov_out]) + ''.join(open(os.path.join(OUT, t['path'])).read() for t in tides.values())
    bad = sorted({w for w in WORKSTATION_PATHS if w in pub})
    if bad: raise RuntimeError(f'workstation paths {bad} in the files to publish (index, citations, cov or tide tables): fix their source first')
    os.makedirs(os.path.join(OUT, 'units'), exist_ok=True); os.makedirs(os.path.join(OUT, 'cov'), exist_ok=True)
    keys_order = [s['key'] for s in index_surveys]
    for st in B.UNIT_STATES:
        B.atomic_json({'built': built, 'version': version, 'surveys': keys_order, 'what': index['unit_coverage']['what'], 'units': unit_cov[st]},
                      os.path.join(OUT, 'units', f'{st}.json'))
    for key, cv in cov_out.items():
        B.atomic_json(cv, os.path.join(OUT, 'cov', f'{key}.json'))
    B.atomic_json(cites, os.path.join(OUT, 'citations.json'))
    write_readme(index)
    B.atomic_json(index, os.path.join(OUT, 'index.json'))           # last: the index points at everything else
    for p in [os.path.join(OUT, 'units', f'{st}.json') for st in B.UNIT_STATES] + [os.path.join(OUT, 'cov', f'{k}.json') for k in cov_out]:
        with open(p) as fh: d = json.load(fh)
        with open(p + '.tmp', 'w') as fh: json.dump(d, fh, separators=(',', ':'))
        os.replace(p + '.tmp', p)
    nfiles = sum(len(s['files']) for s in index_surveys); nz = sum(1 for s in index_surveys for f in s['files'] if f.get('zstar'))
    print(f'index: {len(index_surveys)} surveys, {nfiles} files ({nz} with Z*), {len(entries)} citations; {time.time() - t0:.0f} s; '
          + ('COMPLETE' if complete else f'INCOMPLETE (test index): {len(stale)} of {len(jobs)} planned jobs not built; publish_lidar.sh will refuse it'))
    for s in index_surveys:
        print(f'  {s["key"]:32s} files {len(s["files"]):3d}  ' + '  '.join(f'{st} {r["role"]} {r["cover_pct"]:.2f} % ({r["units_with_data"]} units)' for st, r in s['roles'].items()))


def write_readme(index):
    lines = ['William Speiser, wspeiser@umass.edu', 'massmarsh_rs', datetime.date.today().strftime('%-d %b %Y'), '',
             'LiDAR elevation of the NECASC MarshViewer (marshviewer.com) LiDAR Viewer: bare-earth lidar DEMs of Maine, New Hampshire, Massachusetts',
             'and Connecticut, cut to the USGS conceptual marsh units, as Cloud-Optimized GeoTIFFs read by browsers with HTTP range requests.',
             'Built by scripts/build_lidar_cogs.py, scripts/build_lidar_index.py and scripts/build_lidar_tidal.py of the MarshViewer repo; published by',
             'scripts/publish_lidar.sh (index.json last); the build records (manifests) stay with the build and are not published.',
             '',
             '<survey key>/<ST>_<cell>.tif     elevation, metres NAVD88, Float32, nodata -9999, EPSG:3857, DEFLATE + predictor 3, 512 px blocks, averaged',
             '                                 overviews, sparse; one file per survey, state and 0.5 degree cell (cell = south-west corner,',
             '                                 MA_n425w0710 = 42.5 N 71.0 W); 0.675 m pixels (0.5 m on the ground) for 0.5 m surveys, 1.35 m (1 m) for 1 m',
             '                                 surveys, all on one grid; bilinear from the original tiles, each survey alone, feet converted to metres.',
             'zstar/<survey key>/<file>.tif    z* of the same pixels, Int16 = z* x 1000, nodata -32768: z* = (E - MSL) / MHW (MHW above MSL), 0 at mean sea',
             '                                 level, 1 at mean high water, tide levels (1983-2001) of the marsh unit under each pixel (tidal/<ST>.json).',
             '                                 Also for the older Massachusetts surveys, which stay in ..\\..\\lidar\\ (massmarshviewer.com files, not copied).',
             'index.json                       surveys, files, extents, flight dates, roles and coverage per state; paths relative to this folder',
             'citations.json                   the verified citation of every survey (word for word, access date filled), credits, processing notes',
             'units/<ST>.json                  per marsh unit (FID_CMU): [survey index, percent of the unit with data]',
             'cov/<key>.json                   0.01 degree cells with data, per file',
             'tidal/<ST>.json                  MSL and MHW of every marsh unit (cm), NOAA VDatum, 1983-2001 epoch (Massachusetts MHW scaled to the USGS',
             '                                 mean tidal range of the unit)',
             '', 'Surveys:']
    for s in index['surveys']:
        when = s.get('dates_text') or f'{s["collected"][0]} to {s["collected"][1]}'
        lines.append(f'  {s["key"]:32s} {s["label"]} ({when}), {len(s["files"])} file(s)' + (' [reused from ..\\..\\lidar\\]' if s['reused'] else ''))
    assert not any(w in '\n'.join(lines) for w in WORKSTATION_PATHS), 'a workstation path in readme.txt'
    with open(os.path.join(OUT, 'readme.txt.tmp'), 'w') as fh: fh.write('\r\n'.join(lines) + '\r\n')
    os.replace(os.path.join(OUT, 'readme.txt.tmp'), os.path.join(OUT, 'readme.txt'))


if __name__ == '__main__':
    main()
