#!/usr/bin/env bash
# 每轮使用二至四个独立断网模拟器。--meter 的第三个参数传入旧版地图字段。
set -euo pipefail
root=${1:?请提供新的输出目录}
if [[ "${2:-}" == --tempo ]]; then
  # 第三个参数为上轮跨块证据目录，第四个参数为同一普通地图字段。
  mkdir -- "$root"
  cp "$3"/{cross.gpx,layers.z,positions.json} "$root/"
  cp "$4" "$root/map.prg"
  slots=(fast slow)
  scenario=--tempo
elif [[ "${2:-}" == --writes ]]; then
  profiles=${3:?请提供四组 FIT 写入诊断程序目录}
  slots=(permission register session record)
  for slot in "${slots[@]}"; do test -s "$profiles/$slot.prg"; done
  mkdir -- "$root"
  for slot in "${slots[@]}"; do cp "$profiles/$slot.prg" "$root/"; done
  scenario=--writes
else
  test -s "${2:?请提供普通地图字段}"
  test -s "${3:?请提供对照字段}"
  if cmp -s "$2" "$3"; then exit 2; fi
  mkdir -- "$root"
  scenario=${4:-}
  if [[ "$scenario" == --drift || "$scenario" == --return-guard || "$scenario" == --far-branch ]]; then
    slots=(old new)
    cp "$2" "$root/new.prg"
    cp "$3" "$root/old.prg"
  else
    slots=(still-map moving-map still-control moving-control)
    cp "$2" "$root/map.prg"
    cp "$3" "$root/control.prg"
  fi
fi
extra=()
prepare=()
ext=gpx
case "$scenario" in
  "") module=tools.dwell; seconds=84 ;;
  --tempo)
    module=tools.tempo_trial
    seconds=$(python -c 'from tools.tempo_trial import prepare,Path; import sys; print(prepare(Path(sys.argv[1])))' "$root")
    extra=(--memory --frames)
    prepare=(--checked) ;;
  --speed) module=tools.speed_trial; seconds=160; extra=(--memory) ;;
  --writes) module=tools.pulse_trial; seconds=163; extra=(--ahead --memory) ;;
  --pulse|--counter|--counter-check)
    module=tools.pulse_trial; seconds=163; extra=(--ahead --memory)
    cp "${5:?请提供对应的诊断字段}" "$root/probe.prg"
    ;;
  --endpoint)
    module=tools.endpoint_trial; seconds=88; extra=(--memory); prepare=(--checked)
    slots=(near-map far-map near-control far-control) ;;
  --transition) module=tools.transition_trial; seconds=119; extra=(--ahead --memory); prepare=(--checked) ;;
  --far-branch) module=tools.far_branch_trial; seconds=171; extra=(--ahead --memory --frames); prepare=(--checked) ;;
  --return-guard) module=tools.return_guard_trial; seconds=119; extra=(--ahead --memory); prepare=(--checked) ;;
  --drift) module=tools.drift_trial; seconds=119; extra=(--ahead --memory); prepare=(--checked) ;;
  --turn) module=tools.turn_trial; seconds=151; extra=(--ahead --memory) ;;
  --arrival) module=tools.arrival_trial; seconds=120; extra=(--ahead --memory) ;;
  --laps) module=tools.lap_clock_trial; seconds=140; extra=(--laps) ;;
  --meter) module=tools.meter_trial; seconds=144; extra=(--meter --memory) ;;
  --tail) module=tools.tail_trial; seconds=84; extra=(--ahead --memory) ;;
  --repeat) module=tools.repeat_trial; seconds=84; ext=fit; prepare=(--fit) ;;
  *) echo '写入试验请在第二个参数使用 --writes。其他试验的第四个参数只支持 --counter-check、--counter、--pulse、--turn、--arrival、--speed、--drift、--transition、--endpoint、--return-guard、--far-branch、--repeat、--tail、--laps 或 --meter' >&2; exit 2 ;;
esac
if [[ "$scenario" != --tempo ]]; then python -m "$module" "$root" --generate; fi
prefix=fr255-dwell-$(python -c 'import uuid;print(uuid.uuid4().hex)')-
if [[ "$module" == tools.meter_trial ]]; then slots=(new old); fi
if [[ "$module" == tools.lap_clock_trial ]]; then slots=(map control); fi
if [[ "$module" == tools.pulse_trial && "$scenario" != --writes ]]; then slots=(map probe control); fi
if [[ "$module" == tools.arrival_trial ]]; then slots=(out end control); fi
image=$(sed -n 's/^image=//p' tests/simulator.sh)
cleanup() {
  for slot in "${slots[@]}"; do
    docker rm -f "$prefix$slot" >/dev/null 2>&1 || true
  done
}
trap cleanup EXIT
for slot in "${slots[@]}"; do
  docker run -d --rm --name "$prefix$slot" --network none -e DISPLAY=:1 --entrypoint bash "$image" \
    -c 'Xvfb :1 -screen 0 1280x1024x24 & wait' &
  ids+=($!)
done
for pid in "${ids[@]}"; do wait "$pid"; done
for slot in "${slots[@]}"; do
  docker exec -d "$prefix$slot" bash -c 'simulator >/tmp/sim 2>&1'
done
sleep 10

run_trials() {
  local tags=("$@") workers=() i c tag input program pid start file
  for i in "${!slots[@]}"; do
    c=$prefix${slots[i]}
    tag=${tags[i]}
    input=$root/${tag%-*}.$ext
    program=$root/${tag#*-}.prg
    docker cp tests/stop_display.py "$c:/tmp/stop_display.py"
    if [[ "$module" == tools.lap_clock_trial ]]; then
      docker cp tools/lap_clock.py "$c:/tmp/lap_clock.py"
    fi
    docker cp tests/stationary_display.py "$c:/tmp/test.py"
    docker cp "$program" "$c:/tmp/f.prg"
    docker cp "$input" "$c:/tmp/a.$ext"
    docker exec "$c" sha256sum /tmp/f.prg /tmp/a.$ext > "$root/$tag.sha256"
    cmp <(awk '{print $1}' "$root/$tag.sha256") <(sha256sum "$program" "$input" | awk '{print $1}')
    docker exec -d "$c" bash -c 'monkeydo /tmp/f.prg fr255 >/tmp/program.log 2>&1'
  done
  case "$module" in
    tools.far_branch_trial|tools.tempo_trial|tools.endpoint_trial|tools.transition_trial|tools.return_guard_trial|tools.drift_trial|tools.arrival_trial|tools.turn_trial|tools.pulse_trial)
      sleep 28 ;;
    *) sleep 18 ;;
  esac
  local opts
  for slot in "${slots[@]}"; do
    opts=("${prepare[@]}")
    if [[ "${prepare[0]:-}" == --checked && "$slot" == *-control ]]; then opts+=(--control); fi
    docker exec "$prefix$slot" python3 /tmp/stop_display.py prepare "${opts[@]}" &
    workers+=($!)
  done
  for pid in "${workers[@]}"; do wait "$pid"; done
  workers=()
  start=$(python -c 'import time;print(time.monotonic()+6)')
  echo "开始 ${tags[*]} $(date -u)"
  for i in "${!slots[@]}"; do
    opts=("${extra[@]}")
    if [[ "$scenario" == --endpoint ]]; then opts+=(--split "${tags[i]%-*}"); fi
    docker exec "$prefix${slots[i]}" python3 /tmp/test.py "$start" field "$seconds" "${opts[@]}" >"$root/${tags[i]}.ui" &
    workers+=($!)
  done
  for pid in "${workers[@]}"; do wait "$pid"; done
  sleep 3
  for i in "${!slots[@]}"; do
    c=$prefix${slots[i]}
    tag=${tags[i]}
    if [[ "${prepare[0]:-}" == --checked ]]; then docker cp "$c:/tmp/ready.z" "$root/$tag.ready.z"; fi
    docker cp "$c:/tmp/samples" "$root/$tag"
    docker cp "$c:/tmp/program.log" "$root/$tag.log"
    file=$(docker exec "$c" bash -ec 'set -- /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit;test "$#" = 1; test -s "$1"; echo "$1"')
    docker cp "$c:$file" "$root/$tag.fit"
  done
}
if [[ "$scenario" == --tempo ]]; then
  run_trials fast-map slow-map
  python -m "$module" "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$scenario" == --endpoint || "$scenario" == --transition || "$scenario" == --drift || "$scenario" == --return-guard || "$scenario" == --far-branch ]]; then
  if [[ "$scenario" == --endpoint ]]; then
    run_trials "${slots[@]}"
  elif [[ "$scenario" == --transition ]]; then
    run_trials jump-map ramp-map jump-control ramp-control
  elif [[ "$scenario" == --drift ]]; then
    run_trials drift-old drift-new
  elif [[ "$scenario" == --far-branch ]]; then
    run_trials far-old far-new
  else
    run_trials return-old return-new
  fi
  python -m "$module" "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$scenario" == --writes ]]; then
  run_trials pulse-permission pulse-register pulse-session pulse-record
  python -m tools.write_trial "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.pulse_trial ]]; then
  run_trials pulse-map pulse-probe pulse-control
  if [[ "$4" == --counter* ]]; then module=tools.counter_trial; fi
  if [[ "$4" == --counter-check ]]; then extra=(--isolate); else extra=(); fi
  python -m "$module" "$root" "${extra[@]}" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.turn_trial ]]; then
  run_trials stay-map turn-map stay-control turn-control
  python -m "$module" "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.arrival_trial ]]; then
  run_trials out-map end-map end-control
  python -m "$module" "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.lap_clock_trial ]]; then
  run_trials laps-map laps-control
  python -m "$module" "$root" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.meter_trial ]]; then
  run_trials meter-map meter-control
  python -m "$module" "$root" --screens "$root/screens" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.tail_trial ]]; then
  run_trials ended-map continuous-map ended-control continuous-control
  python -m "$module" "$root" --screens "$root/screens" --html "$root/report.html" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.repeat_trial ]]; then
  run_trials fixed-map rising-map fixed-control rising-control
  python -m "$module" "$root" > "$root/report.json"
  exit 0
fi
if [[ "$module" == tools.speed_trial ]]; then
  run_trials accelerate-map decelerate-map accelerate-control decelerate-control
  python -m "$module" "$root" > "$root/report.json"
  exit 0
fi
run_trials "${slots[@]}"
for slot in "${slots[@]}"; do
  docker exec "$prefix$slot" bash -ec 'kill -TERM "$(pgrep -x simulator)"
    mv /tmp/samples /tmp/first
    mv /tmp/com.garmin.connectiq/GARMIN/Activities/*.fit /tmp/first.fit'
done
sleep 4
for slot in "${slots[@]}"; do
  docker exec -d "$prefix$slot" bash -c 'simulator >/tmp/sim 2>&1'
done
sleep 10
run_trials short-control long-control short-map long-map
python -m tools.dwell "$root" > "$root/report.json"
