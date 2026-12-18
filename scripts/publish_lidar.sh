#!/usr/bin/env bash
# Publish the MarshViewer LiDAR Viewer data to the MassMarsh servers (folder approved by William, 2026-12-18):
#   NAS  U:\web\massmarsh_rs\marshviewer\lidar         (/mnt/marshdata/web/massmarsh_rs/marshviewer/lidar)
#        read by the site at https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/lidar/
#   SSD  D:\share\web\massmarsh_rs\marshviewer\lidar   (/mnt/marsh01web/massmarsh_rs/marshviewer/lidar)
#        mirrored nightly to marsh02, the site's fallback at https://marsh02.ecs.umass.edu:8443/share/massmarsh_rs/marshviewer/lidar/
#
# Gate (nothing is copied unless every check passes; 2026-12-18):
#   - data/lidar/index.json says "complete": true (ALLOW_PARTIAL=1 publishes a test index anyway)
#   - every elevation COG the index lists in the build folder exists with the size the index records; a reused Massachusetts file
#     (../../lidar/<file>, served from U:\web\massmarsh_rs\lidar\) has the size the index records on the NAS mount
#   - every file has its Z* file, which exists with files[].zstar_bytes; its manifest (MarshViewer_LiDAR/manifest/zstar/) records the
#     same size and the VALUES checksum of the tide table of its state (scripts/lidar_tide_values.py), equal to files[].zstar_tide_values
#   - each tide table data/lidar/tidal/<ST>.json is the very file the index was built with (sha256 = index tidal.states[ST].sha256), its
#     values give index tidal.states[ST].values_sha256, which every Z* file of that state was computed from; no tide table that the
#     index does not list is published
#   - no small file to publish holds a workstation path (/home/, /media/, /mnt/, /vsizip/, /tmp/)
#   - re-publish: a COG that the LIVE index.json of a server lists under the same path with another size or build stamp would change
#     under that index while the copy runs (open pages read byte ranges of the new file with the old header). The script stops and
#     lists those files unless REPLACE_LIVE=1 is set (then the window is accepted: the COGs, then the small files, then the index).
#
# What is copied, in this order (2026-12-18: COGs first on BOTH servers, then the small files on both, then the index on both, so the
# small files change only seconds before the index that goes with them):
#   1. every COG that data/lidar/index.json lists in this folder: <survey key>/<ST>_<cell>.tif and zstar/<survey key>/<file>.tif,
#      from /home/williamcoast/Desktop/Projects/MarshViewer_LiDAR/cog (built by scripts/build_lidar_cogs.py), to both servers, each
#      checked by size and sha256 (QUICK=1: sizes only). The reused Massachusetts files (paths ../../lidar/<file>) already sit in
#      U:\web\massmarsh_rs\lidar\ and are NOT copied.
#   2. the small files of data/lidar/ except index.json and the QA tables tidal/qa_*.csv: citations.json, readme.txt, units/, cov/,
#      tidal/<ST>.json (scripts/publish_data.sh leaves data/lidar/ to this script), to both servers, checked by size and sha256
#   3. index.json LAST, on both servers (copied to index.json.part, checked, renamed)
# Nothing is ever deleted on the servers: files there that the index does not list are left alone (rsync without --delete).
# Needs the VPN and both shares mounted (mount recipes in the MassMarsh server notes). Run after build_lidar_cogs.py (elevation, then
# --zstar) and build_lidar_index.py; then bump DATA_VERSION in massmarsh/core.js so browsers fetch the new index.
# Usage: scripts/publish_lidar.sh [--dry-run]      (--dry-run: the gate, the re-publish check and the list of what would be copied;
#                                                   writes nothing)
# Testing only: LIDAR_PUBLISH_TEST_DESTS="<dir1>:<dir2>" publishes to two local folders instead of the servers (no mount check; the
# reused files are still checked on the NAS mount when it is there).
set -euo pipefail
REPO="$(cd "$(dirname "$0")/.." && pwd)"
DATA="$REPO/data/lidar"
BUILD=/home/williamcoast/Desktop/Projects/MarshViewer_LiDAR
COG="$BUILD/cog"
SERVED_MA=/mnt/marshdata/web/massmarsh_rs/lidar                 # U:\web\massmarsh_rs\lidar: the reused Massachusetts files (read only)
DESTS=(/mnt/marshdata/web/massmarsh_rs/marshviewer/lidar /mnt/marsh01web/massmarsh_rs/marshviewer/lidar)
TEST=0
if [ -n "${LIDAR_PUBLISH_TEST_DESTS:-}" ]; then IFS=: read -r -a DESTS <<< "$LIDAR_PUBLISH_TEST_DESTS"; TEST=1; echo "TEST RUN: publishing to ${DESTS[*]}"; fi
DRY=0; [ "${1:-}" = "--dry-run" ] && DRY=1
QUICK="${QUICK:-0}"

[ -f "$DATA/index.json" ] || { echo "no $DATA/index.json: run scripts/build_lidar_index.py first"; exit 1; }
# a test index (build_lidar_index.py --allow-partial, "complete": false) is never published unless ALLOW_PARTIAL=1 is set
if [ "$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1])).get("complete") is True)' "$DATA/index.json")" != "True" ] && [ "${ALLOW_PARTIAL:-0}" != 1 ]; then
  echo "data/lidar/index.json is not a complete build (\"complete\" is not true): finish build_lidar_cogs.py and build_lidar_index.py first"; exit 1
fi
for DST in "${DESTS[@]}"; do
  if [ "$TEST" = 0 ]; then
    MNT="$(echo "$DST" | cut -d/ -f1-3)"
    mountpoint -q "$MNT" || { echo "not mounted: $MNT"; exit 1; }
  fi
  [ -d "$(dirname "$DST")" ] || { echo "missing: $(dirname "$DST")"; exit 1; }
done

WORK="$(mktemp -d)"; trap 'rm -rf "$WORK"' EXIT
# the small files (relative to data/lidar/): everything but index.json, the QA tables and temporary files
(cd "$DATA" && find . -type f ! -path ./index.json ! -path './tidal/qa_*' ! -name '*.tmp' ! -name '*.part' | sed 's|^\./||' | sort) > "$WORK/small.txt"

# ---- the gate: COG list, sizes, Z* files, their manifests and the tide tables; exits non-zero with every problem listed
python3 - "$DATA" "$COG" "$BUILD/manifest" "$SERVED_MA" "$REPO/scripts" "$WORK/cogs.txt" "$WORK/small.txt" "${ALLOW_PARTIAL:-0}" <<'EOF'
import json, os, sys
data, cog, manifests, served, scripts, out, small, partial = sys.argv[1:9]
sys.path.insert(0, scripts)
from lidar_tide_values import values_sha256, file_sha256
idx = json.load(open(os.path.join(data, 'index.json')))
bad = []
# tide tables: the files about to be published must be the ones the index was built with, values included
tid = (idx.get('tidal') or {}).get('states') or {}
values = {}
for st, t in sorted(tid.items()):
    p = os.path.join(data, t['path'])
    if not os.path.isfile(p): bad.append(f'tide table {t["path"]} listed by the index is missing'); continue
    if file_sha256(p) != t.get('sha256'): bad.append(f'{t["path"]} is not the file the index was built with (sha256 differs): re-run build_lidar_cogs.py --zstar and build_lidar_index.py'); continue
    v = values_sha256(p)
    if v != t.get('values_sha256'): bad.append(f'{t["path"]}: its values checksum differs from index tidal.states.{st}.values_sha256'); continue
    values[st] = v
listed = {t['path'] for t in tid.values()}
for f in sorted(os.listdir(os.path.join(data, 'tidal'))) if os.path.isdir(os.path.join(data, 'tidal')) else []:
    if f.endswith('.json') and f'tidal/{f}' not in listed: bad.append(f'tidal/{f} is not listed in the index (tidal.states): it would be published without its Z* files matching it')
paths = []; nz = 0
for s in idx['surveys']:
    for f in s['files']:
        p = f['path']
        if p.startswith('../'):                                        # a reused file: stays in U:\web\massmarsh_rs\lidar\, not copied
            sp = os.path.join(served, p.split('lidar/', 1)[1])
            if os.path.isdir(served):
                if not os.path.isfile(sp): bad.append(f'reused file {sp} is missing')
                elif os.path.getsize(sp) != f['bytes']: bad.append(f'reused file {sp} is not the size the index records ({f["bytes"]} B): run build_lidar_cogs.py --reused, --zstar and build_lidar_index.py')
            else: print(f'note: {served} not mounted, reused file {p} not checked')
        else:
            if os.path.isabs(p) or '..' in p.split('/'): bad.append(f'unexpected path in the index: {p}'); continue
            fp = os.path.join(cog, p)
            if not os.path.isfile(fp): bad.append(f'listed in the index but not built: {fp}'); continue
            if os.path.getsize(fp) != f['bytes']: bad.append(f'size differs from the index: {p}'); continue
            paths.append(p)
        z = f.get('zstar')
        if not z:
            if partial != '1': bad.append(f'no Z* file for {p}')
            continue
        if os.path.isabs(z) or '..' in z.split('/'): bad.append(f'unexpected Z* path in the index: {z}'); continue
        zp = os.path.join(cog, z)
        if not os.path.isfile(zp): bad.append(f'Z* file listed in the index but not built: {zp}'); continue
        if os.path.getsize(zp) != f.get('zstar_bytes'): bad.append(f'Z* size differs from the index: {z}'); continue
        mp = os.path.join(manifests, 'zstar', s['key'], os.path.basename(z).replace('.tif', '.json'))
        if not os.path.isfile(mp): bad.append(f'no build record for {z} ({mp})'); continue
        m = json.load(open(mp)); mt = (m.get('zstar') or {}).get('tidal') or {}
        st = f.get('state')
        if (m.get('zstar') or {}).get('bytes') != f.get('zstar_bytes'): bad.append(f'{z}: its build record gives another size'); continue
        if st not in values: bad.append(f'{z}: no checked tide table for {st}'); continue
        if mt.get('values_sha256') != values[st] or f.get('zstar_tide_values') != values[st]:
            bad.append(f'{z} was computed from other tide levels than tidal/{st}.json holds now: run build_lidar_cogs.py --zstar and build_lidar_index.py'); continue
        paths.append(z); nz += 1
# no workstation path in a small file
for rel in open(small).read().split():
    txt = open(os.path.join(data, rel), errors='replace').read()
    for w in ('/home/', '/media/', '/mnt/', '/vsizip/', '/tmp/'):
        if w in txt: bad.append(f'{rel} holds a workstation path ({w}...)'); break
if bad:
    print(f'REFUSED: {len(bad)} problem(s):'); [print('  ' + b) for b in bad[:60]]; sys.exit(1)
open(out, 'w').write('\n'.join(sorted(set(paths))) + '\n')
print(f'gate passed: {len(set(paths))} COG files listed by the index ({sum(os.path.getsize(os.path.join(cog, p)) for p in set(paths)) / 1e9:.2f} GB), '
      f'{nz} Z* files matching the tide tables of {", ".join(sorted(values))}')
EOF
echo "$(wc -l < "$WORK/small.txt") small files in $DATA (index.json last; tidal/qa_*.csv not published)"

# ---- re-publish: COGs that the live index of a server lists under the same path but with another size or build stamp
python3 - "$DATA/index.json" "$WORK/replace.txt" "${DESTS[@]}" <<'EOF'
import json, os, sys
new, out, dests = sys.argv[1], sys.argv[2], sys.argv[3:]
def files(idx):
    r = {}
    for s in idx.get('surveys', []):
        for f in s.get('files', []):
            if not f['path'].startswith('../'): r[f['path']] = (f.get('bytes'), f.get('built'))
            if f.get('zstar'): r[f['zstar']] = (f.get('zstar_bytes'), f.get('zstar_built'))
    return r
n = files(json.load(open(new))); lines = []
for d in dests:
    live = os.path.join(d, 'index.json')
    if not os.path.isfile(live): continue
    o = files(json.load(open(live)))
    lines += [f'{d}/{p}: live {o[p]}, new {v}' for p, v in sorted(n.items()) if p in o and o[p] != v]
open(out, 'w').write('\n'.join(lines) + ('\n' if lines else ''))
EOF
if [ -s "$WORK/replace.txt" ]; then
  echo "$(wc -l < "$WORK/replace.txt") COG(s) would be replaced under the live index (pages open meanwhile may read the new file with the old header):"
  head -20 "$WORK/replace.txt"
  if [ "${REPLACE_LIVE:-0}" != 1 ] && [ "$DRY" = 0 ]; then echo "not published: set REPLACE_LIVE=1 to replace them (COGs first, then the small files, then index.json)"; exit 1; fi
fi

if [ "$DRY" = 1 ]; then
  for DST in "${DESTS[@]}"; do
    echo "== dry run: $DST"
    rsync -r --checksum -n --stats --files-from="$WORK/cogs.txt" "$COG/" "$DST/" | grep -E 'Number of regular files transferred|Total transferred file size' || true
    rsync -r --checksum -n --stats --files-from="$WORK/small.txt" "$DATA/" "$DST/" | grep -E 'Number of regular files transferred|Total transferred file size' || true
  done
  echo "dry run: nothing written"; exit 0
fi

verify() {   # verify LIST SRCDIR DSTDIR CHECKSUMS(0/1): sizes always, sha256 when asked
  local list="$1" src="$2" dst="$3" sums="$4" bad=0 p
  while IFS= read -r p; do
    [ -z "$p" ] && continue
    if [ ! -f "$dst/$p" ] || [ "$(stat -c %s "$src/$p")" != "$(stat -c %s "$dst/$p")" ]; then echo "SIZE MISMATCH: $dst/$p"; bad=1; continue; fi
    if [ "$sums" = 1 ] && [ "$(sha256sum < "$src/$p" | cut -d' ' -f1)" != "$(sha256sum < "$dst/$p" | cut -d' ' -f1)" ]; then echo "CHECKSUM MISMATCH: $dst/$p"; bad=1; fi
  done < "$list"
  return $bad
}

# 1. the COGs, on both servers
for DST in "${DESTS[@]}"; do
  echo "== COGs to $DST"
  mkdir -p "$DST"
  rsync -r --checksum --stats --files-from="$WORK/cogs.txt" "$COG/" "$DST/" | grep -E 'Number of regular files transferred|Total transferred file size'
  if [ "$QUICK" = 1 ]; then verify "$WORK/cogs.txt" "$COG" "$DST" 0; else verify "$WORK/cogs.txt" "$COG" "$DST" 1; fi || { echo "verification failed on $DST: small files and index.json NOT published"; exit 1; }
  echo "   $(wc -l < "$WORK/cogs.txt") COGs verified"
done
# 2. the small files, on both servers (seconds before the index)
for DST in "${DESTS[@]}"; do
  echo "== small files to $DST"
  rsync -r --checksum --stats --files-from="$WORK/small.txt" "$DATA/" "$DST/" | grep -E 'Number of regular files transferred|Total transferred file size'
  verify "$WORK/small.txt" "$DATA" "$DST" 1 || { echo "verification failed on $DST: index.json NOT published"; exit 1; }
  echo "   $(wc -l < "$WORK/small.txt") small files verified"
done
# 3. index.json last, on both servers, once both hold everything it lists
for DST in "${DESTS[@]}"; do
  cp "$DATA/index.json" "$DST/index.json.part"
  [ "$(sha256sum < "$DATA/index.json" | cut -d' ' -f1)" = "$(sha256sum < "$DST/index.json.part" | cut -d' ' -f1)" ] || { echo "index.json copy differs on $DST"; exit 1; }
  mv -f "$DST/index.json.part" "$DST/index.json"
  echo "== index.json published to $DST"
done
echo "done. Next: bump DATA_VERSION in massmarsh/core.js so browsers fetch the new index."
