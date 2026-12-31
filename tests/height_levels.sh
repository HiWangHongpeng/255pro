#!/usr/bin/env bash
# 单独校验模拟器的 GPX 高程与 FIT 读数，禁止使用个人路线或作为活动导入。
set -euo pipefail
folder=${1:?请提供新建的输出目录}
program=${2:?请提供纯计时字段}
gpx=${3:?请提供西山 GPX}
test -s "$program"
slots=(base raised)
if [[ -n ${4:-} ]]; then slots=(terrain probe); fi
mkdir "$folder"
python - "$folder" "$gpx" "${4:-}" <<'PY'
from pathlib import Path
import sys
from tools.height_trial import steps,approach,terrain_probe
if sys.argv[3]:
    terrain=Path(sys.argv[3]).read_bytes()
    inputs=[(name,terrain_probe(terrain,flag)) for name,flag in [('terrain',False),('probe',True)]]
else:
    raw=approach(Path(sys.argv[2]),2800)[0]
    inputs=[(name,steps(raw,shift)) for name,shift in [('base',0),('raised',500)]]
for key,data in inputs:
    dest=Path(sys.argv[1])/key
    dest.mkdir()
    (dest/'bj.gpx').write_bytes(data)
PY
image=$(sed -n 's/^image=//p' tests/simulator.sh)
prefix=fr255-levels-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
cleanup() {
    for slot in "${slots[@]}"; do docker rm -f "$prefix$slot" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT
prepare() {
    local c="$prefix$1" d="$folder/$1"
    docker run -d --rm --name "$c" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
        -c 'Xvfb :1 -screen 0 1280x1024x24 & wait'
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    docker cp tests/stationary_display.py "$c:/tmp/test.py"
    docker cp "$program" "$c:/tmp/f.prg"
    docker cp "$d/bj.gpx" "$c:/tmp/a.gpx"
    docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$d/control.sha256"
    docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
    sleep 10
    docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
    sleep 16
    docker exec "$c" python3 /tmp/stop_display.py prepare --checked --control
    docker cp "$c:/tmp/ready.z" "$d/control.ready.z"
}
collect() {
    local c="$prefix$1" d="$folder/$1" file
    docker exec "$c" python3 /tmp/test.py "$start" field 96 --memory --frames --defer-frames > "$d/control.ui"
    sleep 3
    docker cp "$c:/tmp/samples" "$d/control"
    docker cp "$c:/tmp/program.log" "$d/control.log"
    file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1;test -s "$1";echo "$1"')
    docker cp "$c:$file" "$d/control.fit"
}
for phase in prepare collect; do
    if [[ "$phase" == collect ]]; then start=$(python -c 'import time;print(time.monotonic()+6)'); fi
    "$phase" "${slots[0]}" & first=$!
    "$phase" "${slots[1]}" & second=$!
    wait "$first"
    wait "$second"
done
