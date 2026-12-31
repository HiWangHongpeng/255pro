#!/usr/bin/env bash
# 四台隔离模拟器同一秒起播。除一个手动分圈按钮外不插入其他运动操作。
set -euo pipefail
folder=${1:?全市四米版构建目录}
control=${2:?纯计时对照 PRG}
scenario=${3:-mile}
case "$scenario" in mile|axes) ;; *) echo '只支持 mile 或 axes' >&2; exit 2;; esac
out="$folder/$scenario"
mkdir "$out"
cp "$control" "$out/control.prg"
seconds=$(python - "$out/bj.gpx" "$folder" <<'PY'
import json,sys
from pathlib import Path
from tools.beijing_mile import SECONDS
if Path(sys.argv[1]).parent.name=='axes':
    from tools.beijing_axes import playback
else:
    from tools.beijing_mile import playback
from bundle import digest
p,folder=map(Path,sys.argv[1:])
info=json.loads((folder/'report.json').read_text())
if (info['mpp'],info['tile_size'])!=(4,768):
    raise ValueError('只用于全市四米版')
if digest(folder/'field.prg')==digest(p.parent/'control.prg'):
    raise ValueError('对照程序相同')
p.write_bytes(playback())
print(SECONDS)
PY
)
slots=(auto-map auto-control manual-map manual-control)
pids=()
wait_all() {
    local pid
    for pid in "${pids[@]}"; do wait "$pid"; done
    pids=()
}
image=$(sed -n 's/^image=//p' tests/simulator.sh)
prefix=fr255-mile-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
cleanup() {
    for slot in "${slots[@]}";do docker rm -f "$prefix$slot" >/dev/null 2>&1 || true;done
}
trap cleanup EXIT
for slot in "${slots[@]}"; do
    docker run -d --rm --name "$prefix$slot" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
        -c 'Xvfb :1 -screen 0 1280x1024x24 & wait' &
    pids+=($!)
done
wait_all
load() {
    local slot=$1 c=$prefix$1 program=$folder/field.prg
    if [[ $slot == *-control ]]; then program=$out/control.prg; fi
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    docker cp tests/stationary_display.py "$c:/tmp/test.py"
    docker cp "$program" "$c:/tmp/f.prg"
    docker cp "$out/bj.gpx" "$c:/tmp/a.gpx"
    docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$out/$slot.sha256"
    docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
    sleep 10
    docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
}
for slot in "${slots[@]}"; do load "$slot" & pids+=($!);done
wait_all
echo "字段开始加载 $(date -u)"
prepare_slot() {
    local slot=$1 c=$prefix$1
    local opts=(--checked)
    if [[ $slot == *-control ]];then opts+=(--control);fi
    docker exec -i "$c" python3 - "$slot" <<'PYREADY'
import sys,time
sys.path.insert(0,'/tmp')
import stop_display as ui
ui.display=ui.c.c_void_p(ui.x.XOpenDisplay(b':1'))
ui.root=ui.x.XDefaultRootWindow(ui.display)
stable=0
control=sys.argv[1].endswith('-control')
for _ in range(170):
    if control:
        title=ui.capture(140,314,140,27)
        ready=600<sum(title[i:i+3]==bytes((255,255,255)) for i in range(0,len(title),4))<1500
    else:
        title=ui.capture(180,212,57,21)
        ready=sum(title[i:i+3]==bytes((0,170,255)) for i in range(0,len(title),4))>=150
    stable=stable+1 if ready else 0
    if stable>=4:
        break
    time.sleep(1)
else:
    raise SystemExit('未等到字段待机 '+sys.argv[1])
PYREADY
    docker exec "$c" python3 /tmp/stop_display.py prepare "${opts[@]}"
    docker cp "$c:/tmp/ready.z" "$out/$slot.ready.z"
    echo "$slot 就绪 $(date -u)"
}
for slot in "${slots[@]}";do prepare_slot "$slot" & pids+=($!);done
wait_all
start=$(python -c 'import time;print(time.monotonic()+6)')
for slot in "${slots[@]}";do
    extra=()
    if [[ $slot == manual-* ]];then extra=(--split middle);fi
    docker exec "$prefix$slot" python3 /tmp/test.py "$start" field "$seconds" --memory --frames "${extra[@]}" >"$out/$slot.ui" &
    pids+=($!)
done
wait_all
sleep 3
save_slot() {
    local slot=$1 c=$prefix$1 file
    docker cp "$c:/tmp/samples" "$out/$slot"
    docker cp "$c:/tmp/program.log" "$out/$slot.log"
    file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1;test -s "$1";echo "$1"')
    docker cp "$c:$file" "$out/$slot.fit"
}
for slot in "${slots[@]}";do save_slot "$slot" & pids+=($!);done
wait_all
echo "四份活动已保存 $(date -u)"
