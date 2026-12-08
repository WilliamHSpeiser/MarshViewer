#!/usr/bin/env python3
"""Export the yearly Landsat vegetated-fraction rasters (Ganju et al. 2022 UVVR method) from Earth Engine for the MarshViewer
UVVR Viewer: the whole coast from Virginia to Maine, one Cloud-Optimized GeoTIFF per year, not clipped to marsh units (the
viewer crops them to the selected units).

Source: Earth Engine assets projects/massmarsh/assets/LS_<year>_VegetatedFraction, 1985-2022: Float32 vegetated fraction 0-1
on a whole-Atlantic EPSG:4326 grid (0.000269 deg, about 30 m; upland masked, open water 0). The Massachusetts-only float copies
behind massmarshviewer.com (massmarsh_rs/vegfrac/) came from the same assets (enviroviewer-site scripts/export_vegfrac_rasters.py).

Output (<OUT>/, then copied to the MassMarsh web share as massmarsh_rs/vegfrac_coast/):
  VegetatedFraction_<year>.tif   8-bit COG on the asset grid, EPSG:4326, 256 px tiles, deflate, averaged overviews.
                                 value = round(fraction * 250): 0-250 is fraction 0-1 in steps of 0.004 (largest rounding error
                                 0.002), 255 = no data (upland / outside the asset mask). Fraction = value / 250.
                                 UVVR = (1 - fraction) / fraction.
  index.json                     grid, bounds, scale, no-data value, years, per-year pixel counts and file sizes, provenance
  windows.json                   the 1000 x 1000 px download windows that hold data (found from the years exported with --full)

8-bit because the float files measured 6-8 GB for the 38 years against about 1.7 GB as 8-bit (pilot of 2026-12-08: Delaware 2020,
8.96 MB float32 vs 2.31 MB 8-bit; New Hampshire 1.40 vs 0.34 MB).

The extent is the bounding box of the marsh units and pools from Virginia to Maine, padded 0.02 deg. A year is downloaded in
1000 x 1000 px windows through getDownloadURL. With --full every window is requested; otherwise only the windows listed in
windows.json (the asset mask is the same every year: checked by exporting several years with --full and comparing).

Resources: one year is a 38,740 x 32,540 uint8 array (1.3 GB) plus the COG copy; 8 download threads (network bound, well under
the 20-thread cap); years run one after another. A file named STOP in <OUT> ends the run after the current year.

Env Chapter3:  python scripts/export_uvvr_rasters.py --out DIR [--years 2020,1985] [--full] [--workers 8]
"""
import os, sys, io, json, time, argparse, datetime, zipfile, urllib.request
import numpy as np, ee, rasterio, psutil
from rasterio.transform import Affine
from rasterio.shutil import copy as rio_copy
from concurrent.futures import ThreadPoolExecutor

ASSET = 'projects/massmarsh/assets/LS_{year}_VegetatedFraction'
YEARS = list(range(1985, 2023))
BOUNDS = (-77.3747, 36.3744, -66.9848, 45.0961)     # marsh units and pools, Virginia to Maine (all_marsh_units.gpkg total bounds; the pool inventory lies inside)
PAD = 0.02                                          # degrees
WIN = 1000
SCALE, NODATA = 250, 255


def log(msg): print(time.strftime('%H:%M:%S'), msg, flush=True)


def fetch(img, T, c, r, w, h, tries=5):
    """One window as float32 (masked pixels = -1). T = (res, x0, y0) of the asset grid; c, r = column / row on that grid."""
    res, x0, y0 = T
    params = {'bands': ['b1'], 'crs': 'EPSG:4326', 'crs_transform': [res, 0, x0 + c * res, 0, -res, y0 - r * res], 'dimensions': [w, h], 'format': 'GEO_TIFF'}
    for k in range(tries):
        try:
            data = urllib.request.urlopen(img.getDownloadURL(params), timeout=300).read()
            if data[:2] == b'PK':
                with zipfile.ZipFile(io.BytesIO(data)) as z: data = z.read([n for n in z.namelist() if n.endswith('.tif')][0])
            with rasterio.open(io.BytesIO(data)) as src:
                a = src.read(1)
            assert a.shape == (h, w), f'window {c},{r}: got {a.shape}, expected {(h, w)}'
            return a.astype(np.float32)
        except Exception as e:
            if k == tries - 1: raise RuntimeError(f'window {c},{r} failed after {tries} tries: {e}')
            time.sleep(4 * (k + 1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', required=True); ap.add_argument('--years', default=''); ap.add_argument('--full', action='store_true')
    ap.add_argument('--workers', type=int, default=8); ap.add_argument('--redo', action='store_true')
    a = ap.parse_args()
    years = [int(y) for y in a.years.split(',') if y] or YEARS
    os.makedirs(a.out, exist_ok=True)
    ee.Initialize(project='massmarsh')

    b0 = ee.Image(ASSET.format(year=years[0])).getInfo()['bands'][0]
    t = b0['crs_transform']; res, x0, y0 = t[0], t[2], t[5]; T = (res, x0, y0)
    assert b0['crs'] == 'EPSG:4326' and abs(t[4] + res) < 1e-15, f'unexpected asset grid: {b0["crs"]} {t}'
    c0 = int(np.floor((BOUNDS[0] - PAD - x0) / res)); c1 = int(np.ceil((BOUNDS[2] + PAD - x0) / res))
    r0 = max(0, int(np.floor((y0 - (BOUNDS[3] + PAD)) / res))); r1 = int(np.ceil((y0 - (BOUNDS[1] - PAD)) / res))
    c0 = max(0, c0); c1 = min(b0['dimensions'][0], c1); r1 = min(b0['dimensions'][1], r1)
    W, H = c1 - c0, r1 - r0
    transform = Affine(res, 0, x0 + c0 * res, 0, -res, y0 - r0 * res)
    bounds = [x0 + c0 * res, y0 - r1 * res, x0 + c1 * res, y0 - r0 * res]
    all_windows = [(c, r, min(WIN, c1 - c), min(WIN, r1 - r)) for r in range(r0, r1, WIN) for c in range(c0, c1, WIN)]
    log(f'grid {W} x {H} px, bounds {[round(v, 4) for v in bounds]}, {len(all_windows)} windows of {WIN} px')

    win_path = os.path.join(a.out, 'windows.json'); idx_path = os.path.join(a.out, 'index.json')
    known = json.load(open(win_path)) if os.path.exists(win_path) else {'full_years': [], 'windows': []}
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {'years': {}}
    if not a.full and not known['full_years']:
        sys.exit('no windows.json yet: export at least one year with --full first')

    for y in years:
        if os.path.exists(os.path.join(a.out, 'STOP')): log('STOP file found, ending'); break
        mem = psutil.virtual_memory()
        if mem.percent > 85: log(f'RAM at {mem.percent} %: stopping before year {y}'); break
        dst = os.path.join(a.out, f'VegetatedFraction_{y}.tif')
        if os.path.exists(dst) and not a.redo and str(y) in index['years'] and (not a.full or y in known['full_years']):
            log(f'{y}: already exported, skipped'); continue
        bi = ee.Image(ASSET.format(year=y)).getInfo()['bands'][0]
        assert bi['crs_transform'] == t and bi['dimensions'] == b0['dimensions'], f'{y}: asset grid differs from {years[0]}'
        img = ee.Image(ASSET.format(year=y)).select('b1').unmask(-1)
        wins = all_windows if a.full else [tuple(w) for w in known['windows']]
        t0 = time.time(); out = np.full((H, W), NODATA, np.uint8); nonempty = []; n_valid = n_veg = 0; s_veg = 0.0; vmax = 0.0
        with ThreadPoolExecutor(max_workers=a.workers) as ex:      # network-bound Earth Engine downloads
            for k, ((c, r, w, h), arr) in enumerate(zip(wins, ex.map(lambda j: fetch(img, T, *j), wins))):
                valid = arr >= 0
                if valid.any():
                    nonempty.append([c, r, w, h]); v = np.clip(arr[valid], 0, 1); vmax = max(vmax, float(arr[valid].max()))
                    block = out[r - r0:r - r0 + h, c - c0:c - c0 + w]; block[valid] = np.round(v * SCALE).astype(np.uint8)
                    n_valid += int(valid.sum()); pos = v > 0; n_veg += int(pos.sum()); s_veg += float(v[pos].sum())
                if (k + 1) % 200 == 0: log(f'{y}: {k + 1} / {len(wins)} windows, {time.time() - t0:.0f} s')
        if a.full:
            if known['full_years'] and sorted(map(tuple, nonempty)) != sorted(map(tuple, known['windows'])):
                both = sorted(set(map(tuple, nonempty)) | set(map(tuple, known['windows'])))
                log(f'{y}: NOTE the windows holding data differ from the earlier full years ({len(nonempty)} vs {len(known["windows"])}); keeping the union ({len(both)})')
                known['windows'] = [list(w) for w in both]
            elif not known['full_years']:
                known['windows'] = nonempty
            if y not in known['full_years']: known['full_years'].append(y)
            json.dump(known, open(win_path, 'w'))
        tmp = dst + '.tmp.tif'
        prof = dict(driver='GTiff', height=H, width=W, count=1, dtype='uint8', crs='EPSG:4326', transform=transform, nodata=NODATA, tiled=True, blockxsize=256, blockysize=256, compress='deflate', BIGTIFF='IF_SAFER')
        with rasterio.open(tmp, 'w', **prof) as d:
            d.write(out, 1)
            d.update_tags(asset=ASSET.format(year=y), value='round(vegetated fraction * 250); 255 = no data', scale=str(1 / SCALE), exported=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds'))
        del out
        rio_copy(tmp, dst, driver='COG', COMPRESS='DEFLATE', LEVEL='9', BLOCKSIZE='256', OVERVIEW_RESAMPLING='AVERAGE', NUM_THREADS='8', BIGTIFF='IF_SAFER')   # 8 threads: compression only
        os.remove(tmp)
        size = os.path.getsize(dst)
        index['years'][str(y)] = {'file': os.path.basename(dst), 'bytes': size, 'valid_px': n_valid, 'px_above_0': n_veg, 'mean_fraction_above_0': round(s_veg / n_veg, 4) if n_veg else None, 'max_fraction': round(vmax, 4), 'windows': len(wins), 'windows_with_data': len(nonempty)}
        index.update({'generated': datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%d %H:%M UTC'), 'source': 'Earth Engine ' + ASSET.format(year='<year>') + ' (band b1, vegetated fraction 0-1, Ganju et al. 2022 method)',
                      'crs': 'EPSG:4326', 'resolution_deg': res, 'width': W, 'height': H, 'bounds': [round(v, 8) for v in bounds], 'value': 'round(fraction * 250)', 'scale': 1 / SCALE, 'nodata': NODATA,
                      'extent': 'Virginia to Maine, not clipped to marsh units'})
        index['years'] = dict(sorted(index['years'].items()))
        json.dump(index, open(idx_path, 'w'), indent=1)
        log(f'{y}: {len(wins)} windows ({len(nonempty)} with data) in {time.time() - t0:.0f} s; valid {n_valid:,} px, above 0 {n_veg:,} px, max {vmax:.3f}; {size / 1e6:.1f} MB')
    log('done')


if __name__ == '__main__':
    main()
