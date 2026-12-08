#!/usr/bin/env python3
"""Yearly mean vegetated fraction per marsh unit, for the "Marsh Unit-wise" modes of the MarshViewer UVVR Viewer.

For every marsh unit of the build's states (the merged units of scripts/build_hydrology_data.py, same uid) and every year of the
exported coast rasters (scripts/export_uvvr_rasters.py), the mean of the vegetated fraction over the 30 m pixels whose centre lies
inside the full-resolution unit. A unit too small or thin to contain a pixel centre gets no value, as on massmarshviewer.com.

Output (data/vegfrac_units/):
  <ST>.json    {"units": {uid: [n, m_1985, m_1986, ...]}}  n = pixels of the unit, m = round(mean fraction * 10000) or null;
               only units with at least one pixel are listed
  index.json   {years: [...], scale: 10000, states: {ST: {file, units, units_with_values}}, generated, source}

Memory: the largest state window (Maine) is about 14,300 x 6,900 px: 400 MB of unit ids plus 100 MB per year read; one process.

Env Chapter3:  python scripts/build_uvvr_unit_means.py [--rasters /mnt/fastdata/marshviewer_uvvr]
"""
import os, sys, json, argparse, datetime
import numpy as np, rasterio
from rasterio import features
from rasterio.windows import Window

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_hydrology_data import load_units, STATES, OUT       # the units, numbered exactly as in data/units/

SCALE = 10000


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--rasters', default='/mnt/fastdata/marshviewer_uvvr'); a = ap.parse_args()
    idx = json.load(open(os.path.join(a.rasters, 'index.json')))
    years = sorted(int(y) for y in idx['years']); assert years, 'no exported years'
    print(f'{len(years)} years, {years[0]}-{years[-1]}', flush=True)
    print('reading marsh units ...', flush=True)
    um, _ = load_units(); um = um.to_crs(4326)
    # the unit ids must be those of the published unit files
    for s in STATES:
        fc = json.load(open(os.path.join(OUT, 'units', f'{s}.geojson')))
        rows = um[um.state == s].set_index('uid')
        for f in fc['features']:
            p = f['properties']; assert p['uid'] in rows.index and int(rows.FID_CMU[p['uid']]) == p['fid'], f'unit {p["uid"]} of {s} does not match data/units'
    out_dir = os.path.join(OUT, 'vegfrac_units'); os.makedirs(out_dir, exist_ok=True)
    index = {'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), 'years': years, 'scale': SCALE,
             'value': '[pixels, round(mean vegetated fraction * 10000) per year in the order of years, null where no valid pixel]',
             'source': 'mean of the exported coast rasters (VegetatedFraction_<year>.tif, value / 250) over the 30 m pixels whose centre lies inside the full-resolution merged marsh unit',
             'states': {}}
    first = os.path.join(a.rasters, idx['years'][str(years[0])]['file'])
    with rasterio.open(first) as r0: T0, W0, H0, nod = r0.transform, r0.width, r0.height, r0.nodata
    res = T0.a
    for s in STATES:
        u = um[um.state == s]; b = u.total_bounds
        c0 = max(0, int(np.floor((b[0] - T0.c) / res)) - 1); c1 = min(W0, int(np.ceil((b[2] - T0.c) / res)) + 1)
        r0_ = max(0, int(np.floor((T0.f - b[3]) / res)) - 1); r1 = min(H0, int(np.ceil((T0.f - b[1]) / res)) + 1)
        win = Window(c0, r0_, c1 - c0, r1 - r0_); wt = rasterio.windows.transform(win, T0)
        print(f'{s}: {len(u):,} units, window {win.width} x {win.height} px, rasterizing ...', flush=True)
        ids = features.rasterize(((g, int(uid) + 1) for g, uid in zip(u.geometry.values, u.uid.values)), out_shape=(win.height, win.width), transform=wt, fill=0, dtype='int32', all_touched=False)
        nmax = int(ids.max()) + 1; sums = {}; counts = {}
        for y in years:
            with rasterio.open(os.path.join(a.rasters, idx['years'][str(y)]['file'])) as r:
                assert r.transform == T0 and r.width == W0 and r.height == H0, f'{y}: grid differs'
                v = r.read(1, window=win)
            ok = (ids > 0) & (v != nod)
            counts[y] = np.bincount(ids[ok], minlength=nmax); sums[y] = np.bincount(ids[ok], weights=v[ok].astype(np.float64) / 250.0, minlength=nmax)
        units = {}
        for uid in u.uid.values:
            k = int(uid) + 1; n = max(int(counts[y][k]) for y in years)
            if not n: continue
            units[int(uid)] = [n] + [int(round(sums[y][k] / counts[y][k] * SCALE)) if counts[y][k] else None for y in years]
        json.dump({'units': units}, open(os.path.join(out_dir, f'{s}.json'), 'w'), separators=(',', ':'))
        index['states'][s] = {'file': f'{s}.json', 'units': int(len(u)), 'units_with_values': len(units)}
        print(f'  {s}: {len(units):,} of {len(u):,} units hold at least one pixel', flush=True)
        del ids
    json.dump(index, open(os.path.join(out_dir, 'index.json'), 'w'), indent=1)
    print('done', flush=True)


if __name__ == '__main__':
    main()
