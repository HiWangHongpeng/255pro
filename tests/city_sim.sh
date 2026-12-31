#!/usr/bin/env bash
# 仅限西山公开的固定回放。带日志的测试字段限于断网模拟器。
set -euo pipefail
city=${1:?北京全市加西山的原始包目录}
trace=${2:?局部诊断 PRG}
out=${3:?新建输出目录}
mkdir "$out"
cp "$city/west/map.gpx" "$out/map.gpx"
python - "$out" <<'CHECK'
import json,sys
from pathlib import Path
from bundle import digest
info=json.loads(Path('docs/measurements/beijing/west51/report.json').read_text())
if digest(Path(sys.argv[1])/'map.gpx')!=info['map']['playback']:
    raise ValueError('只允许使用固定的西山模拟器输入')
CHECK
image=$(sed -n 's/^image=//p' tests/simulator.sh)
prefix=fr255-city-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
slots=(map control trace)
cleanup() {
    for name in "${slots[@]}"; do docker rm -f "$prefix$name" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT
prepare() {
    local key=$1 c=$prefix$1 input="$out/map.gpx" prg="$city/field.prg"
    local opts=(--checked)
    if [[ $key == control ]];then prg="$city/west/control.prg"; opts+=(--control); fi
    if [[ $key == trace ]];then prg="$trace"; fi
    docker run -d --rm --name "$c" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
        -c 'Xvfb :1 -screen 0 1280x1024x24 & wait'
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    docker cp tests/city_display.py "$c:/tmp/test.py"
    docker cp "$prg" "$c:/tmp/f.prg"
    docker cp "$input" "$c:/tmp/a.gpx"
    docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$out/$key.sha256"
    docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
    sleep 10
    docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
    if [[ $key == control ]];then sleep 16;else docker exec -i "$c" python3 - <tests/ready_field.py;fi
    docker exec "$c" python3 /tmp/stop_display.py prepare "${opts[@]}"
    docker cp "$c:/tmp/ready.z" "$out/$key.ready.z"
    echo "$key 准备完成 $(date -u)"
}
collect() {
    local key=$1 c=$prefix$1 file
    docker exec "$c" python3 /tmp/test.py "$start" > "$out/$key.ui"
    sleep 3
    docker cp "$c:/tmp/samples" "$out/$key"
    docker cp "$c:/tmp/program.log" "$out/$key.log"
    file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1;test -s "$1";echo "$1"')
    docker cp "$c:$file" "$out/$key.fit"
    echo "$key 保存完成 $(date -u)"
}
for phase in prepare collect;do
    pids=()
    if [[ "$phase" == collect ]];then
        start=$(python -c 'import time;print(time.monotonic()+6)')
        echo "起播准备 $(date -u)"
    fi
    for key in "${slots[@]}";do
        "$phase" "$key" & pids+=($!)
    done
    for job in "${pids[@]}";do wait "$job";done
done
