#!/usr/bin/env bash
# 两个目标使用同一个只读输入快照，断网运行。
set -euo pipefail
image=ghcr.io/matco/connectiq-tester@sha256:802009faf9d65f4c321c059038272e027a79b120cf932abbb00856ae7cc4204f
snapshot=$(mktemp)
trap 'rm -f "$snapshot"' EXIT
tar cf "$snapshot" field.jungle app.jungle field.xml app.xml field app source resources build/generated/Offline.mc build/tiles
docker run --rm -i --network none --entrypoint bash "$image" -ec '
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
        expected=5
        if [[ "$target" == field ]]; then expected=6; fi
        if ((status>1)) || ! grep -Eq "^PASSED \(passed=$expected, failed=0, errors=0\)" /tmp/result; then
            tail -20 /tmp/sim.log
            exit 1
        fi
        kill "$pid" || true
        wait "$pid" || true
    done
' < "$snapshot"
