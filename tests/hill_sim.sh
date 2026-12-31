#!/usr/bin/env bash
# 仅运行 ClimbPlan，复用字段清单和设备配置。正式项目目录不做改动。
set -euo pipefail
image=ghcr.io/matco/connectiq-tester@sha256:802009faf9d65f4c321c059038272e027a79b120cf932abbb00856ae7cc4204f
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/source"
cp field.xml field.jungle "$temp/"
cp -r resources "$temp/"
cp source/Climbs.mc tests/HillTrials.mc "$temp/source/"
case "${1:-}" in
    "") root=build/holdout/results; samples=(fuji kaga cm6 mantra) ;;
    --hk-terrain)
        root=build/hk-terrain/results
        samples=(hk100-2027-{103,34,56}k translantau-2026-{100,25,50}k)
        ;;
    *) echo "只支持无参数或 --hk-terrain" >&2; exit 2 ;;
esac
for key in "${samples[@]}"; do
    mkdir "$temp/$key"
    cp "$root/$key"/{Offline.mc,tiles/slopes.xml} "$temp/$key/"
done
tar cf - -C "$temp" . | docker run --rm -i --network none -e SAMPLES="${samples[*]}" --entrypoint bash "$image" -ec '
    mkdir -p /tmp/project/build/{tiles,generated}
    cd /tmp/project
    tar xf -
    mkdir field
    monkeyc -v
    openssl genrsa -out /tmp/test.pem 4096 2>/dev/null
    openssl pkcs8 -topk8 -in /tmp/test.pem -outform DER -out /tmp/test.der -nocrypt
    export DISPLAY=:1
    Xvfb :1 -screen 0 1280x1024x24 &
    for key in $SAMPLES; do
        echo "SAMPLE $key"
        cp "$key"/Offline.mc build/generated/
        cp "$key"/slopes.xml build/tiles/
        monkeyc -w -t -f field.jungle -d fr255 -y /tmp/test.der -o "$key.prg"
        simulator >/tmp/sim.log 2>&1 &
        pid=$!
        sleep 5
        status=0
        timeout 150 monkeydo "$key.prg" fr255 -t >/tmp/result 2>&1 || status=$?
        cat /tmp/result
        if ((status>1)) || ! grep -Fq "PASSED (passed=1, failed=0, errors=0)" /tmp/result; then
            tail -15 /tmp/sim.log
            exit 1
        fi
        kill "$pid" || true
        wait "$pid" || true
    done
'
