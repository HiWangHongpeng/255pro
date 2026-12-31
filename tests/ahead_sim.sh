#!/usr/bin/env bash
# 两个独立、断网的普通预算模拟器。仅在容器内操作 SDK 窗口。
set -euo pipefail
root=${1:?请指定新的试验目录}
archive=${2:?请指定含两个程序的香港地图安装包}
mkdir -- "$root"
python -m tools.ahead_trial "$root" --generate
python - "$root" "$archive" <<'PY'
from pathlib import Path
from zipfile import ZipFile
from bundle import verify_archive
import sys
root,archive = map(Path,sys.argv[1:])
verify_archive(archive,Path('build/hk/route.gpx'))
with ZipFile(archive) as z:
    for name in ('field.prg','app.prg','report.json'):
        (root/('build.json' if name=='report.json' else name)).write_bytes(z.read(name))
PY
prefix=fr255-ahead-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
image=$(sed -n 's/^image=//p' tests/simulator.sh)
cleanup() {
  for t in app field;do docker rm -f "$prefix$t" >/dev/null 2>&1 || true;done
}
trap cleanup EXIT
for t in app field; do
 docker run --network none --rm -d --name "$prefix$t" -e DISPLAY=:1 --entrypoint bash "$image" \
  -c 'Xvfb :1 -screen 0 1280x1024x24 & wait' &
 ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
ids=()
for t in app field;do
 docker exec -d "$prefix$t" bash -c 'simulator >/tmp/sim 2>&1'
done
sleep 10
for t in field app; do
 c=$prefix$t
 file="$root/$t.prg"
 test -s "$file"
 docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
 docker cp tests/stationary_display.py "$c:/tmp/test.py"
 docker cp "$root/a.gpx" "$c:/tmp/a.gpx"
 docker cp "$file" "$c:/tmp/f.prg"
 docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$root/$t.sha256"
 cmp <(awk '{print $1}' "$root/$t.sha256") <(sha256sum "$file" "$root/a.gpx"|awk '{print $1}')
 docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
done
sleep 18
for tag in app field;do docker exec "$prefix$tag" python3 /tmp/stop_display.py prepare & ids+=($!);done
for pid in "${ids[@]}";do wait "$pid";done
ids=()
start=$(python -c 'import time;print(time.monotonic()+5)')
echo "start $start $(date -u)"
for tag in app field;do
 docker exec "$prefix$tag" python3 /tmp/test.py "$start" "$tag" 84 --ahead --memory > "$root/$tag.ui" &
 ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
sleep 3
for tag in app field;do
 c=$prefix$tag
 docker cp "$c:/tmp/samples" "$root/$tag"
 docker cp "$c:/tmp/program.log" "$root/$tag.log"
done
file=$(docker exec "${prefix}field" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1; test -s "$1"; echo "$1"')
docker cp "${prefix}field:$file" "$root/field.fit"
python -m tools.ahead_trial "$root" --screens "$root/screens" >"$root/report.json"
