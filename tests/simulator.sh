#!/usr/bin/env bash
# 从项目根目录调用。容器只接收编译所需的源码和资源。
set -euo pipefail
image=ghcr.io/matco/connectiq-tester@sha256:802009faf9d65f4c321c059038272e027a79b120cf932abbb00856ae7cc4204f
for target in field app; do
    tar cf - "$target.jungle" "$target.xml" "$target" source resources build/generated/Offline.mc |
        docker run --rm -i --network none --entrypoint bash "$image" -ec '
            mkdir /tmp/project
            cd /tmp/project
            tar xf -
            monkeyc -v
            openssl genrsa -out /tmp/test.pem 4096 2>/dev/null
            openssl pkcs8 -topk8 -in /tmp/test.pem -outform DER -out /tmp/test.der -nocrypt
            monkeyc -w -t -f "$1.jungle" -d fr255 -y /tmp/test.der -o test.prg
            export DISPLAY=:1
            Xvfb :1 -screen 0 1280x1024x24 &
            sleep 1
            simulator >/tmp/sim.log 2>&1 &
            sleep 5
            status=0
            timeout 90 monkeydo test.prg fr255 -t > /tmp/result 2>&1 || status=$?
            cat /tmp/result
            if ((status>1)) || ! grep -Eq "^PASSED \(passed=[1-9][0-9]*, failed=0, errors=0\)" /tmp/result; then
                tail -20 /tmp/sim.log
                exit 1
            fi
        ' bash "$target"
done
