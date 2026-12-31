#!/usr/bin/env bash
# SDK 固定镜像内打开四个隔离桌面。时间基准使用 X11 点击播放后的主机单调时钟。
set -euo pipefail
root=${1:?请指定新的输出目录}
mkdir -- "$root"
python -m tools.stationary "$root" --generate build/hk/route.gpx
tags=(app runapp field runfield)
options=()
case "${3:-}" in
  --ordinary)
    tags=(runapp runfield)
    options=(--ordinary)
    comparison=still
    cp "${2:?请指定普通安装包目录}"/{app,field}.prg "$root/"
    ;;
  "") comparison=moving ;;
  --peek)
    comparison=positions
    cp docs/measurements/junctions/positions.gpx "$root/positions.gpx"
    ;;
  *) echo '可选参数支持 --peek 或 --ordinary' >&2; exit 2 ;;
esac
if [[ ${3:-} != --ordinary ]]; then
  bash tools/fix-trace-build.sh "${2:-build}" "$root" "${3:-}"
fi
prefix=fr255-gps-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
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
for pid in "${ids[@]}"; do wait "$pid"; done
for tag in "${tags[@]}"; do
  c=$prefix$tag
  input=still
  if [[ $tag == run* ]]; then input=$comparison; fi
  docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
  docker cp tests/stationary_display.py "$c:/tmp/test.py"
  docker cp "$root/${tag#run}.prg" "$c:/tmp/f.prg"
  docker cp "$root/$input.gpx" "$c:/tmp/a.gpx"
  docker exec "$c" sha256sum /tmp/f.prg /tmp/a.gpx > "$root/$tag.sha256"
  cmp <(awk '{print $1}' "$root/$tag.sha256") \
      <(sha256sum "$root/${tag#run}.prg" "$root/$input.gpx" | awk '{print $1}')
  docker exec -d "$c" bash -c 'simulator >/tmp/sim 2>&1'
done
sleep 10
for tag in "${tags[@]}"; do
  docker exec -d "$prefix$tag" bash -c 'python3 /tmp/test.py log >/tmp/program.log 2>&1'
done
sleep 18
ids=()
for tag in "${tags[@]}"; do
  docker exec "$prefix$tag" python3 /tmp/stop_display.py prepare &
  ids+=($!)
done
for pid in "${ids[@]}"; do wait "$pid"; done
ids=()
duration=84
start=$(python -c 'import time;print(time.monotonic()+5)')
echo "start $start $(date -u)"
for tag in "${tags[@]}"; do
 docker exec "${prefix}$tag" python3 /tmp/test.py "$start" "${tag#run}" "$duration" > "$root/$tag.ui" &
 ids+=($!)
done
for pid in "${ids[@]}";do wait "$pid";done
sleep 3
for tag in "${tags[@]}"; do
  c=${prefix}$tag
  docker cp "$c:/tmp/samples" "$root/$tag"
  docker cp "$c:/tmp/program.log" "$root/$tag.log"
  if [[ $tag == *field ]];then
    file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1; test -s "$1"; echo "$1"')
    docker cp "$c:$file" "$root/$tag.fit"
  fi
done
python -m tools.stationary "$root" "${options[@]}" >"$root/report.json"
