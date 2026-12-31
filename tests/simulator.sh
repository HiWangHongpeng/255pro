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
    --hk-navigation|--west-navigation)
        mkdir "$temp/source"
        if [[ "$1" == --hk-navigation ]]; then
            trials=8
            "${PYTHON:-python}" -m tools.nav_trials "$temp/source/TrialSites.mc"
            cp tests/NavTrials.mc "$temp/source/"
        else
            trials=3
            "${PYTHON:-python}" -m tools.nav_trials "$temp/source/TrialSites.mc" --west
        fi
        cp tests/CourseTrials.mc "$temp/source/"
        tar rf "$snapshot" -C "$temp" source
        ;;
    *) echo "只支持无参数、--hk-navigation 或 --west-navigation" >&2; exit 2 ;;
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
        echo "$target"
        monkeyc -w -t -f "$target.jungle" -d fr255 -y /tmp/test.der -o "$target.prg"
        simulator >/tmp/sim.log 2>&1 &
        pid=$!
        sleep 5
        status=0
        timeout 600 monkeydo "$target.prg" fr255 -t >/tmp/result 2>&1 || status=$?
        cat /tmp/result
        expected=12
        if [[ "$target" == field ]]; then expected=17; fi
        expected=$((expected+TRIALS))
        if ((status>1)) || ! grep -Eq "^PASSED \(passed=$expected, failed=0, errors=0\)" /tmp/result; then
            tail -20 /tmp/sim.log
            exit 1
        fi
        kill "$pid" || true
        wait "$pid" || true
    done
' < "$snapshot"
