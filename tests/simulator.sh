#!/usr/bin/env bash
# 两个目标使用同一个只读输入快照，断网运行。
set -euo pipefail
image=ghcr.io/matco/connectiq-tester@sha256:802009faf9d65f4c321c059038272e027a79b120cf932abbb00856ae7cc4204f
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
snapshot="$temp/project.tar"
tar cf "$snapshot" field.jungle app.jungle field.xml app.xml field app source resources build/generated/Offline.mc build/tiles
case "${1:-}" in
    "") trials=0 ;;
    --hk-navigation)
        trials=1
        mkdir "$temp/source"
        "${PYTHON:-python}" -m tools.nav_trials "$temp/source/TrialSites.mc"
        cp tests/NavTrials.mc "$temp/source/"
        tar rf "$snapshot" -C "$temp" source/TrialSites.mc source/NavTrials.mc
        ;;
    *) echo "只支持无参数或 --hk-navigation" >&2; exit 2 ;;
esac
docker run --rm -i --network none -e TRIALS="$trials" --entrypoint bash "$image" -ec '
    mkdir /tmp/project
    cd /tmp/project
    tar xf -
    monkeyc -v
    openssl genrsa -out /tmp/test.pem 4096 2>/dev/null
    openssl pkcs8 -topk8 -in /tmp/test.pem -outform DER -out /tmp/test.der -nocrypt
    export DISPLAY=:1
    Xvfb :1 -screen 0 1280x1024x24 &
    for target in field app; do
        if [[ "$TRIALS" == 1 && "$target" == app ]]; then continue; fi
        echo "$target"
        monkeyc -w -t -f "$target.jungle" -d fr255 -y /tmp/test.der -o "$target.prg"
        simulator >/tmp/sim.log 2>&1 &
        pid=$!
        sleep 5
        status=0
        timeout 600 monkeydo "$target.prg" fr255 -t >/tmp/result 2>&1 || status=$?
        cat /tmp/result
        expected=11
        if [[ "$target" == field ]]; then expected=14; fi
        if [[ "$TRIALS" == 1 ]]; then expected=19; fi
        if ((status>1)) || ! grep -Eq "^PASSED \(passed=$expected, failed=0, errors=0\)" /tmp/result; then
            tail -20 /tmp/sim.log
            exit 1
        fi
        kill "$pid" || true
        wait "$pid" || true
    done
' < "$snapshot"
