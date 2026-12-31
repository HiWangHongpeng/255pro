#!/usr/bin/env bash
# 在仓库根目录执行。输入普通字段、对应的 build 目录、香港 GPX 和新的输出目录。
set -euo pipefail
program=$1
build=$2
source=$3
root=$4
mkdir "$root"
cp "$program" "$root/map.prg"
seconds=$(python -c 'from tools.crossing_trial import *; import sys; print(prepare(*map(Path,sys.argv[1:])))' "$build" "$source" "$root")
image=$(sed -n 's/^image=//p' tests/simulator.sh)
c=$(docker run -d --rm --network none -e DISPLAY=:1 --entrypoint bash "$image" \
    -c 'Xvfb :1 -screen 0 1280x1024x24 & wait')
trap 'docker rm -f "$c" >/dev/null 2>&1 || true' EXIT
docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
sleep 10
docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
docker cp tests/stationary_display.py "$c:/tmp/test.py"
docker cp "$root/map.prg" "$c:/tmp/f.prg"
docker cp "$root/cross.gpx" "$c:/tmp/a.gpx"
docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$root/map.sha256"
cmp <(awk '{print $1}' "$root/map.sha256") <(sha256sum "$root/map.prg" "$root/cross.gpx" | awk '{print $1}')
docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
sleep 28
docker exec "$c" python3 /tmp/stop_display.py prepare --checked
start=$(python -c 'import time;print(time.monotonic()+6)')
echo "开始回放 $seconds 秒 $(date -u)"
docker exec "$c" python3 /tmp/test.py "$start" field "$seconds" --memory --frames >"$root/map.ui"
sleep 3
docker cp "$c:/tmp/ready.z" "$root/map.ready.z"
docker cp "$c:/tmp/samples" "$root/map"
docker cp "$c:/tmp/program.log" "$root/map.log"
file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1; test -s "$1"; echo "$1"')
docker cp "$c:$file" "$root/map.fit"
