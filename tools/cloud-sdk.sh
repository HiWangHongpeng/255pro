#!/usr/bin/env bash
# 从仓库根目录执行。在云环境工作区安装编译器与目标设备资料。
set -euo pipefail
dest=/workspace/ciq
devices=/workspace/ciq-home/.Garmin/ConnectIQ/Devices
if [[ ! -x $dest/bin/monkeyc ]]; then
    archive=$(mktemp)
    trap 'rm -f "$archive"' EXIT
    curl -fsSL https://developer.garmin.com/downloads/connect-iq/sdks/connectiq-sdk-lin-9.3.1-2026-12-07-7ab200325.zip -o "$archive"
    echo "3547bb543c276a1bdf9a5c28638ebec83cb473cd92174994c2e08297882488f4  $archive" | sha256sum -c -
    unzip -qn "$archive" -d "$dest"
    rm -f "$archive"
    trap - EXIT
fi
"$dest/bin/monkeyc" -v | grep -F 'version: 9.3.1'
if [[ ! -f $devices/fr255/compiler.json ]]; then
    mkdir -p "$devices"
    image=$(sed -n 's/^image=//p' tests/simulator.sh)
    cid=$(docker create --network none "$image")
    trap 'docker rm "$cid" >/dev/null' EXIT
    docker cp "$cid":/root/.Garmin/ConnectIQ/Devices/fr255 "$devices/"
fi
test -s "$devices/fr255/compiler.json"
