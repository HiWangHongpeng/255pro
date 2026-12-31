#!/usr/bin/env bash
# 相同输入的北京增强版与纯计时字段。第二轮去掉手动分圈，保留相同暂停和恢复。
set -euo pipefail
folder=${1:?请提供北京增强版构建目录}
control=${2:?请提供纯计时字段}
out="$folder/paired"
test -s "$folder/field.prg"
test -s "$control"
if cmp -s "$control" "$folder/field.prg"; then exit 2; fi
mkdir "$out"
cp "$control" "$out/control.prg"
python -m tools.beijing_trial "$out/bj.gpx" --scenario seam
image=$(sed -n 's/^image=//p' tests/simulator.sh)
prefix=fr255-bj-pair-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
slots=(map control)
cleanup() {
    for slot in "${slots[@]}"; do docker rm -f "$prefix$slot" >/dev/null 2>&1 || true; done
}
trap cleanup EXIT
wait_all() {
    local pid
    for pid in "${pids[@]}"; do wait "$pid"; done
    pids=()
}
pids=()
for slot in "${slots[@]}"; do
    docker run -d --rm --name "$prefix$slot" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
        -c 'Xvfb :1 -screen 0 1280x1024x24 & wait' &
    pids+=($!)
done
wait_all
for slot in "${slots[@]}"; do
    c=$prefix$slot
    program=$folder/field.prg
    if [[ $slot == control ]]; then program=$out/control.prg; fi
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    docker cp tests/stationary_display.py "$c:/tmp/test.py"
    docker cp "$program" "$c:/tmp/f.prg"
    docker cp "$out/bj.gpx" "$c:/tmp/a.gpx"
done
for mode in lap no-lap; do
    d="$out/$mode"
    mkdir "$d"
    extra=()
    if [[ $mode == no-lap ]]; then extra=(--omit-lap); fi
    for slot in "${slots[@]}"; do
        c=$prefix$slot
        docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$d/$slot.sha256"
        docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
    done
    sleep 10
    for slot in "${slots[@]}"; do
        docker exec -d "$prefix$slot" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
    done
    sleep 32
    for slot in "${slots[@]}"; do
        opts=(--checked)
        if [[ $slot == control ]]; then opts+=(--control); fi
        docker exec "$prefix$slot" python3 /tmp/stop_display.py prepare "${opts[@]}" &
        pids+=($!)
    done
    wait_all
    start=$(python -c 'import time;print(time.monotonic()+5)')
    echo "$mode 开始 $(date -u)"
    for slot in "${slots[@]}"; do
        docker cp "$prefix$slot:/tmp/ready.z" "$d/$slot.ready.z"
        docker exec "$prefix$slot" python3 /tmp/test.py "$start" field 96 --memory --frames --ahead "${extra[@]}" > "$d/$slot.ui" &
        pids+=($!)
    done
    wait_all
    sleep 3
    for slot in "${slots[@]}"; do
        c=$prefix$slot
        docker cp "$c:/tmp/samples" "$d/$slot"
        docker cp "$c:/tmp/program.log" "$d/$slot.log"
        file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1;test -s "$1";echo "$1"')
        docker cp "$c:$file" "$d/$slot.fit"
        if [[ $mode == lap ]]; then
            docker exec "$c" bash -ec '
                kill -TERM "$(pgrep -x simulator)"
                sleep 4
                mv /tmp/samples /tmp/first-samples
                dir=/tmp/com.garmin.connectiq/GARMIN/Activities
                mv "$dir" /tmp/first-activities
                mkdir "$dir"'
        fi
    done
    echo "$mode 结束 $(date -u)"
done
