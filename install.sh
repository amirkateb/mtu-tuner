#!/usr/bin/env bash
set -euo pipefail
SRC="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
[[ $EUID -eq 0 ]] || { echo 'Run with sudo bash install.sh' >&2; exit 1; }
for dep in python3 ip ping flock; do command -v "$dep" >/dev/null || { echo "Missing $dep; see README.md for distro dependencies." >&2; exit 1; }; done
python3 -c 'import sys; assert sys.version_info >= (3,9), "Python 3.9+ required"'
BASE=/usr/local/lib/mtu-tuner
LINK=/usr/local/bin/mtu-tuner
STATE=/var/lib/mtu-tuner
install -d -m 0700 "$STATE"
[[ ! -L "$STATE" && $(stat -c %u "$STATE") == 0 ]] || { echo 'Unsafe state path' >&2; exit 1; }
exec 9>"$STATE/lock"; flock -x 9
python3 - "$STATE" <<'PY'
import json,sys,pathlib
for p in (pathlib.Path(sys.argv[1])/'transactions').glob('*.json'):
    if json.loads(p.read_text())['status'] not in ('committed','rolled_back'):
        sys.exit('Unresolved transaction; restore before upgrading: '+p.stem)
PY
if [[ -e "$LINK" || -L "$LINK" ]]; then
  [[ -L "$LINK" && $(readlink "$LINK") == "$BASE/mtu-tuner" ]] || { echo "Existing unrelated $LINK; refusing overwrite." >&2; exit 1; }
fi
if [[ -e "$BASE" ]]; then [[ -f "$BASE/.managed-by-mtu-tuner" && ! -L "$BASE" ]] || { echo 'Existing unmanaged install directory' >&2; exit 1; }; fi
install -d -m 0755 /usr/local/lib /usr/local/bin
STAGE=$(mktemp -d /usr/local/lib/.mtu-tuner.XXXXXX); OLD=""
cleanup(){ rm -rf -- "$STAGE"; if [[ -n "$OLD" && -d "$OLD" && ! -e "$BASE" ]]; then mv -- "$OLD" "$BASE"; fi; }
trap cleanup EXIT
install -m 0755 "$SRC/mtu-tuner" "$SRC/launch.py" "$SRC/uninstall.sh" "$STAGE/"
install -d -m 0755 "$STAGE/mtutuner" "$STAGE/docs" "$STAGE/examples"
install -m 0644 "$SRC"/mtutuner/*.py "$STAGE/mtutuner/"
install -m 0644 "$SRC"/docs/* "$STAGE/docs/"
install -m 0644 "$SRC"/examples/* "$STAGE/examples/"
install -m 0644 "$SRC/README.md" "$STAGE/README.md"
touch "$STAGE/.managed-by-mtu-tuner"; chmod 0755 "$STAGE"
"$STAGE/mtu-tuner" --version
if [[ -d "$BASE" ]]; then OLD=$(mktemp -d /usr/local/lib/.mtu-tuner-old.XXXXXX); rmdir "$OLD"; mv -- "$BASE" "$OLD"; fi
mv -- "$STAGE" "$BASE"; ln -sfn "$BASE/mtu-tuner" "$LINK"
if [[ -n "$OLD" ]]; then rm -rf -- "$OLD"; fi
printf '\nInstalled successfully: %s\nRun: mtu-tuner doctor\n     sudo mtu-tuner\n' "$LINK"
