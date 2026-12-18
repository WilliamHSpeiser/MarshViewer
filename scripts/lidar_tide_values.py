"""Checksums of the LiDAR Viewer tide tables (data/lidar/tidal/<ST>.json, written by scripts/build_lidar_tidal.py). Standard
library only, so scripts/publish_lidar.sh can run it with any python3.

values_sha256: what the Z* files depend on, and nothing else: the state, the tidal epoch, the layout of the unit rows and, per unit
(FID_CMU), MSL (cm NAVD88) and MHW (cm above MSL). The header (build time, input file names, wording of the sources) and the source
codes are left out, so re-running build_lidar_tidal.py with unchanged values, or rewording its header, keeps every Z* file up to date.
build_lidar_cogs.py signs each Z* file with it (manifest/zstar/<key>/<name>.json: zstar.tidal.values_sha256), build_lidar_index.py
records it per state (index.json tidal.states[ST].values_sha256) and per Z* file (files[].zstar_tide_values), and publish_lidar.sh
refuses a tide table whose values differ from those its Z* files were computed from.

file_sha256: the plain checksum of the file (index.json tidal.states[ST].sha256): the published table must be the very file the index
was built with.
"""
import hashlib, json

LAYOUT = 'units: {FID_CMU: [MSL cm NAVD88, MHW cm above local MSL, ...]}'   # the rows' first two fields, as build_lidar_tidal.py writes them


def values_sha256(table):
    """table: the parsed tidal/<ST>.json, or its path."""
    if isinstance(table, str):
        with open(table) as fh: table = json.load(fh)
    h = table.get('header') or {}
    units = table.get('units') or {}
    rows = {str(k): [v[0], v[1]] for k, v in units.items()}
    payload = {'state': h.get('state'), 'epoch': h.get('epoch'), 'layout': LAYOUT, 'units': rows}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def file_sha256(path, chunk=1 << 20):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for b in iter(lambda: fh.read(chunk), b''): h.update(b)
    return h.hexdigest()
