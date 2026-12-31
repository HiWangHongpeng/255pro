#!/usr/bin/env bash
# 四个独立的模拟器。只复制输入和输出，不挂载主机桌面或工作目录。
set -euo pipefail
root=${1:?请指定新的回放目录}
early=${4:-59}
[[ $early == 55 || $early == 59 ]] || exit 2
test -s "${2:?请指定普通地图字段 prg}"
test -s "${3:?请指定纯计时字段 prg}"
mkdir -- "$root"
echo "$early" >"$root/early.txt"
cp -- "$2" "$root/map.prg"
cp -- "$3" "$root/control.prg"
if cmp -s "$root/map.prg" "$root/control.prg"; then
  echo "两个程序必须不同" >&2
  exit 1
fi
python -m tools.stop_trial "$root" --generate build/hk/route.gpx
prefix=fr255-stop-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
tags=(early-map early-control late-map late-control)
image=$(sed -n 's/^image=//p' tests/simulator.sh)
cleanup() {
  for tag in "${tags[@]}"; do
    docker rm -f "$prefix$tag" >/dev/null 2>&1 || true
  done
}
trap cleanup EXIT
for tag in "${tags[@]}"; do
  docker run -d --rm --name "$prefix$tag" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
    -c 'Xvfb :1 -screen 0 1280x1024x24 & wait' &
  ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
ids=()
for tag in "${tags[@]}"; do
  c=${prefix}$tag
  docker cp tests/stop_display.py "$c:/tmp/drive.py"
  docker cp "$root/${tag#*-}.prg" "$c:/tmp/f.prg"
  docker cp "$root/extended.gpx" "$c:/tmp/a.gpx"
  docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$root/$tag.sha256"
  cmp <(awk '{print $1}' "$root/$tag.sha256") \
      <(sha256sum "$root/${tag#*-}.prg" "$root/extended.gpx" | awk '{print $1}')
  docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
done
sleep 10
for tag in "${tags[@]}"; do
  docker exec -d "${prefix}$tag" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
done
sleep 18
for tag in "${tags[@]}"; do
  docker exec "${prefix}$tag" python3 /tmp/drive.py prepare &
  ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
for tag in "${tags[@]}"; do
  docker cp "${prefix}$tag:/tmp/ready.z" "$root/$tag-ready.z"
done
ids=()
start=$(python -c 'import time;print(time.monotonic()+5)')
echo "start $start $(date -u)"
for tag in "${tags[@]}"; do
  stop=$early
  if [[ $tag == late-* ]];then stop=75;fi
  docker exec "${prefix}$tag" python3 /tmp/drive.py "$start" "$stop" > "$root/$tag.json" &
  ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
sleep 3
for tag in "${tags[@]}"; do
  c=${prefix}$tag
  file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1; test -s "$1"; echo "$1"')
  docker cp "$c:$file" "$root/$tag.fit"
  docker cp "$c:/tmp/samples" "$root/$tag"
  docker cp "$c:/tmp/program.log" "$root/$tag.log"
done
