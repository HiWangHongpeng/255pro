#!/usr/bin/env bash
# 分别在全市版、纯计时、路线包中回放。常规字段，不使用测试堆。
set -euo pipefail
city=${1:?全市合并包或标注版目录}
small=${2:?路线小包或原底图目录}
gpx=${3:?西山 51 公里 GPX 或中心城试验 OSM PBF}
control=${4:?纯计时程序}
out="$city/west"
other=small
seconds=200
events=(--split middle)
if [[ ${5:-} == --summary ]];then
    out="$city/summary-run"
    seconds=78
elif [[ ${5:-} == --center ]];then
    out="$city/center-run"
    other=plain
    events=(--ahead)
elif [[ ${5:-} == --labels || ${5:-} == --route-labels ]];then
    # 两种标注版本与纯计时共用同一条 GPX，增加暂停与恢复。
    out="$city/label-run"
    other=plain
    seconds=132
    events=(--ahead)
fi
mkdir "$out"
cp "$control" "$out/control.prg"
if [[ ${5:-} == --summary ]];then
    cp "$gpx" "$out/map.gpx"
elif [[ ${5:-} == --center ]];then
    python -m tools.center_trial "$city" "$gpx"
elif [[ ${5:-} == --route-labels ]];then
    python -m tools.route_label_trial "$city" "$small" "$gpx"
elif [[ $other == plain ]];then
    python -m tools.label_trial "$city" "$small" "$gpx"
else
    python -m tools.west_trial "$city" "$small" "$gpx"
fi
image=$(sed -n 's/^image=//p' tests/simulator.sh)
prefix=fr255-west-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
slots=(map control "$other")
if [[ ${5:-} == --summary ]];then slots=({control,map}-{none,near,far,both});fi
cleanup() {
    for name in "${slots[@]}"; do docker rm -f "$prefix$name" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT
prepare() {
    local key=$1 c=$prefix$1 input="$out/map.gpx" prg="$city/field.prg"
    local opts=(--checked)
    if [[ $key == control || $key == control-* ]];then prg="$out/control.prg"; opts+=(--control); fi
    if [[ $key == "$other" ]];then prg="$small/field.prg"; fi
    if [[ $key == small ]];then input="$out/small.gpx"; fi
    docker run -d --rm --name "$c" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
        -c 'Xvfb :1 -screen 0 1280x1024x24 & wait'
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    docker cp tests/stationary_display.py "$c:/tmp/test.py"
    docker cp "$prg" "$c:/tmp/f.prg"
    docker cp "$input" "$c:/tmp/a.gpx"
    docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$out/$key.sha256"
    docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
    sleep 10
    docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
    if [[ $key == control || $key == control-* ]];then sleep 16;else docker exec -i "$c" python3 - <tests/ready_field.py;fi
    docker exec "$c" python3 /tmp/stop_display.py prepare "${opts[@]}"
    docker cp "$c:/tmp/ready.z" "$out/$key.ready.z"
    echo "$key 准备完成 $(date -u)"
}
collect() {
    local key=$1 c=$prefix$1 file
    if [[ $key == *-* ]];then
        local events=()
        if [[ ${key#*-} != none ]];then events=(--split "${key#*-}");fi
    fi
    docker exec "$c" python3 /tmp/test.py "$start" field "$seconds" --memory --frames --defer-frames "${events[@]}" > "$out/$key.ui"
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
