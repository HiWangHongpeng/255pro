#!/usr/bin/env bash
# 从导出的单设备 IQ 包取出相同的程序，在独立断网模拟器回放。
set -euo pipefail
folder=${1:?请指定北京构建目录}
scenario=${2:-sites}
seconds=96
case "$scenario" in
  route) d="$folder/run"; seconds=140 ;;
  sites) d="$folder/run" ;;
  seam) d="$folder/seam" ;;
  full) d="$folder/full" ;;
  *) exit 2 ;;
esac
mkdir "$d"
if [[ $scenario == route ]];then
    python - "$folder" "${3:?需要原始 GPX}" "${4:?需要采样里程}" <<'ROUTE'
from pathlib import Path
import sys
from tools.beijing_route_trial import generate
generate(Path(sys.argv[1]),Path(sys.argv[2]),int(sys.argv[3]))
ROUTE
else
python - "$folder" <<'PY'
import sys, libarchive
from pathlib import Path
folder = Path(sys.argv[1])
with libarchive.file_reader(str(folder/'FR255-Pro-BJ-Beta.iq')) as archive:
    prg, = [b''.join(entry.get_blocks()) for entry in archive if entry.pathname.endswith('.prg')]
out = folder/'field.prg'
if out.exists() and out.read_bytes()!=prg:
    raise ValueError('当前目录已有其他程序')
out.write_bytes(prg)
PY
python -m tools.beijing_trial "$d/bj.gpx" --scenario "$scenario"
fi
image=$(sed -n 's/^image=//p' tests/simulator.sh)
c=fr255-bj-$(python -c 'import uuid;print(uuid.uuid4().hex)')
docker run -d --rm --name "$c" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
  -c 'Xvfb :1 -screen 0 1280x1024x24 & wait'
trap 'docker rm -f "$c" >/dev/null 2>&1 || true' EXIT
docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
docker cp tests/stationary_display.py "$c:/tmp/test.py"
docker cp "$folder/field.prg" "$c:/tmp/f.prg"
docker cp "$d/bj.gpx" "$c:/tmp/a.gpx"
docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$d/bj-map.sha256"
docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
sleep 10
docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
# 等待大包传输和屏幕初始化完成，再打开 Activity Data，避免对话框被重新定位。
docker exec -i "$c" python3 - <<'PYREADY'
import sys,time
sys.path.insert(0,'/tmp')
import stop_display as ui
ui.display=ui.c.c_void_p(ui.x.XOpenDisplay(b':1'))
ui.root=ui.x.XDefaultRootWindow(ui.display)
stable=0
for _ in range(150):
    title=ui.capture(180,212,57,21)
    yellow=sum(title[i:i+3]==bytes((0,170,255)) for i in range(0,len(title),4))
    stable=stable+1 if yellow>=150 else 0
    if stable>=3:
        break
    time.sleep(1)
else:
    raise SystemExit('未检测到稳定的 READY 标题')
PYREADY
docker exec "$c" python3 /tmp/stop_display.py prepare --checked
docker cp "$c:/tmp/ready.z" "$d/bj-map.ready.z"
start=$(python -c 'import time;print(time.monotonic()+4)')
date -u
docker exec "$c" python3 /tmp/test.py "$start" field "$seconds" --memory --frames --ahead > "$d/bj-map.ui"
sleep 3
docker cp "$c:/tmp/samples" "$d/bj-map"
docker cp "$c:/tmp/program.log" "$d/bj-map.log"
file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1;test -s "$1";echo "$1"')
docker cp "$c:$file" "$d/bj-map.fit"
date -u
