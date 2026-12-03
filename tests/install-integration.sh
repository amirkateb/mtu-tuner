#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."
if [[ ${1:-} != --inside ]]; then exec unshare -Urnm --propagation private bash "$PWD/tests/install-integration.sh" --inside; fi
mount -t tmpfs -o mode=0755 tmpfs /var/lib
mount -t tmpfs -o mode=0755 tmpfs /usr/local/lib
mount -t tmpfs -o mode=0755 tmpfs /usr/local/bin
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
bash install.sh
[[ $(mtu-tuner --version) == 2.0.0 ]]
bash install.sh
[[ $(mtu-tuner --version) == 2.0.0 ]]
bash uninstall.sh
[[ ! -e /usr/local/bin/mtu-tuner ]]
echo 'PASS: isolated install, upgrade, uninstall'
