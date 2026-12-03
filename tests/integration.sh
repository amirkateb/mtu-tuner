#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
if [[ ${1:-} != --inside ]]; then exec unshare -Urnm --propagation private bash "$PWD/tests/integration.sh" --inside; fi
mount -t tmpfs -o mode=0755 tmpfs /var/lib
ip netns add mtu-d
TMP=$(mktemp -d); trap 'rm -rf "$TMP"; ip netns del mtu-d 2>/dev/null || true' EXIT
ip link set lo up
ip link add mtu-a type veth peer name mtu-d; ip link set mtu-d netns mtu-d
ip addr add 198.51.100.1/24 dev mtu-a; ip addr add 2001:db8:2::1/64 dev mtu-a nodad; ip link set mtu-a mtu 1500 up
ip -n mtu-d addr add 198.51.100.2/24 dev mtu-d; ip -n mtu-d addr add 2001:db8:2::2/64 dev mtu-d nodad; ip -n mtu-d link set mtu-d mtu 1500 up; ip -n mtu-d link set lo up
for t in 198.51.100.2 2001:db8:2::2; do
  ./mtu-tuner discover --target "$t" --mode quick --format json > "$TMP/discovery.json" || { cat "$TMP/discovery.json"; exit 1; }
  python3 - "$TMP/discovery.json" <<'PYTEST'
import sys,json
r=json.load(open(sys.argv[1]))['results'][0]; assert r['recommended_mtu']==1500,r; assert r['status']=='VERIFIED_AT_CEILING',r; print('PASS: real link discovery',r['target'],r['verified_mtu'])
PYTEST
done
ip -n mtu-d link set mtu-d mtu 1420
./mtu-tuner apply --target 198.51.100.2 --interface mtu-a --mtu 1420 --allow-virtual --temporary --dry-run --format json > "$TMP/dry.json"
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1500 ]]; echo 'PASS: dry-run changes nothing'
./mtu-tuner apply --target 198.51.100.2 --interface mtu-a --mtu 1420 --allow-virtual --temporary --yes --format json > "$TMP/apply.json"
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1420 ]]
ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$TMP/apply.json")
./mtu-tuner rollback "$ID" --format json > "$TMP/undo.json"; [[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1500 ]]; echo 'PASS: apply and explicit rollback'
if ./mtu-tuner apply --target 198.51.100.2 --interface mtu-a --mtu 1450 --allow-virtual --temporary --yes > "$TMP/bad" 2>&1; then echo 'FAIL: unsafe result committed'; exit 1; fi
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1500 ]]; echo 'PASS: post-verification failure auto-rollback'
python3 - <<'PY' &
import time
from mtutuner.safety import transact,link_plan
transact([link_plan('mtu-a',1400,True)],15,True,lambda:time.sleep(60))
PY
PID=$!
for i in {1..50}; do [[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1400 ]] && break; sleep .2; done
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1400 ]]; kill -KILL "$PID"; wait "$PID" 2>/dev/null || true
for i in {1..85}; do [[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1500 ]] && break; sleep .2; done
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1500 ]]; echo 'PASS: independent watchdog after SIGKILL'
./mtu-tuner route --target 198.51.100.2 --mtu 1420 --mss 1380 --yes --format json > "$TMP/route.json"
ID=$(python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))["id"])' "$TMP/route.json")
ip route show exact 198.51.100.2/32 | grep -q 'mtu 1420'; ./mtu-tuner rollback "$ID" --format json >/dev/null
[[ -z $(ip route show exact 198.51.100.2/32) ]]; echo 'PASS: scoped route + MSS + rollback'
./mtu-tuner monitor --target 198.51.100.2 --mtu 1420 --samples 1 --format json | python3 -c 'import json,sys; assert json.load(sys.stdin)["probe"]["status"]=="PASS"'
echo 'PASS: monitor JSONL'
ip link set mtu-a mtu 1400
./mtu-tuner probe-higher --target 198.51.100.2 --mtu 1420 --allow-virtual --mode quick --format json > "$TMP/higher.json"
python3 - "$TMP/higher.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1])); assert r['transaction']['status']=='rolled_back'; assert r['discovery']['verified_mtu']==1420,r
PY
[[ $(ip -j link show dev mtu-a | python3 -c 'import sys,json; print(json.load(sys.stdin)[0]["mtu"])') == 1400 ]]
ip link set mtu-a mtu 1500
echo 'PASS: probe above current link MTU and restore'
ip netns exec mtu-d "$PWD/mtu-tuner" udp-echo --bind 198.51.100.2 --allow 198.51.100.1 --duration 15 > "$TMP/echo.log" 2>&1 &
EPID=$!
sleep 1
./mtu-tuner udp-probe --target 198.51.100.2 --mtu 1420 --count 3 --format json > "$TMP/udp.json"
python3 - "$TMP/udp.json" <<'PY'
import json,sys
r=json.load(open(sys.argv[1])); assert r['status']=='PASS' and r['received']==3,r
PY
kill "$EPID" 2>/dev/null || true; wait "$EPID" 2>/dev/null || true
echo 'PASS: cooperating UDP echo (1420 bytes)'
