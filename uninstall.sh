#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo 'Run sudo bash uninstall.sh' >&2; exit 1; }
BASE=/usr/local/lib/mtu-tuner; LINK=/usr/local/bin/mtu-tuner; STATE=/var/lib/mtu-tuner
[[ -f "$BASE/.managed-by-mtu-tuner" && ! -L "$BASE" ]] || { echo 'No managed installation' >&2; exit 1; }
[[ -L "$LINK" && $(readlink "$LINK") == "$BASE/mtu-tuner" ]] || { echo 'Unexpected launcher; refusing removal' >&2; exit 1; }
install -d -m 0700 "$STATE"; exec 9>"$STATE/lock"; flock -x 9
python3 - "$STATE" "${1:-}" <<'PY'
import json,sys,pathlib
for p in (pathlib.Path(sys.argv[1])/'transactions').glob('*.json'):
    t=json.loads(p.read_text())
    if t['status'] not in ('rolled_back','committed'): sys.exit('Resolve transaction first: '+p.stem)
    if t['status']=='committed' and sys.argv[2]!='--keep-changes': sys.exit('Committed changes exist. Roll back transactions in reverse chronological order or explicitly pass --keep-changes.')
PY
rm -- "$LINK"; rm -rf -- "$BASE"
echo "Removed binaries. Preserved state, backups and any committed changes at $STATE. Stop any monitor service you installed separately."
