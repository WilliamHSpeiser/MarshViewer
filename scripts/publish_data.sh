#!/usr/bin/env bash
# Publish marshviewer.com's site data (the build output in data/) to the MassMarsh servers, set up the same way as
# massmarshviewer.com's data (since 2026-12-17):
#   NAS  U:\web\massmarsh_rs\marshviewer        (/mnt/marshdata/web/massmarsh_rs/marshviewer)
#        read by the site at https://marsh01.ecs.umass.edu/web/massmarsh_rs/marshviewer/
#   SSD  D:\share\web\massmarsh_rs\marshviewer  (/mnt/marsh01web/massmarsh_rs/marshviewer)
#        mirrored nightly to marsh02, the site's fallback at https://marsh02.ecs.umass.edu:8443/share/massmarsh_rs/marshviewer/
# Needs the VPN and both shares mounted (mount recipes in the MassMarsh server notes).
# Run after any build script that writes data/, then bump DATA_VERSION in massmarsh/core.js so browsers fetch the new files.
# --checksum because the NAS does not keep the copied modification times; files removed from data/ are NOT removed on the servers.
# data/lidar/ is left out (2026-12-18): scripts/publish_lidar.sh publishes it together with the LiDAR COGs, index.json last, so the
# index never lists a file the servers do not have yet.
set -euo pipefail
SRC="$(cd "$(dirname "$0")/.." && pwd)/data/"
for DST in /mnt/marshdata/web/massmarsh_rs/marshviewer/ /mnt/marsh01web/massmarsh_rs/marshviewer/; do
  MNT="$(echo "$DST" | cut -d/ -f1-3)"
  mountpoint -q "$MNT" || { echo "not mounted: $MNT"; exit 1; }
  [ -d "$(dirname "$DST")" ] || { echo "missing: $(dirname "$DST")"; exit 1; }
  echo "== $DST"
  rsync -r --checksum --exclude server --exclude /lidar --stats "$SRC" "$DST" | grep -E 'Number of regular files transferred|Total transferred file size'
done
