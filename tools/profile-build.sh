#!/usr/bin/env bash
# 先生成地图，仅在临时项目中切换诊断入口。无 -t，不扩大设备预算。
set -euo pipefail
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp -r source field resources "$temp/"
mkdir "$temp/profile"
cp profile/Probe.mc "$temp/profile/"
mkdir "$temp/build"
cp -r build/generated build/tiles "$temp/build/"
sed 's/entry="FieldApp"/entry="ProbeApp"/' field.xml >"$temp/field.xml"
sed '/^base.sourcePath/s/$/;profile/' field.jungle >"$temp/field.jungle"
if ! command -v monkeyc >/dev/null; then
    export PATH="/workspace/ciq/bin:$PATH"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home"
fi
if [[ -z ${CIQ_KEY:-} ]]; then
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
        openssl pkcs8 -topk8 -outform DER -nocrypt -out "$temp/key.der"
    CIQ_KEY="$temp/key.der"
fi
key=$(realpath "$CIQ_KEY")
(cd "$temp"; monkeyc -w -f field.jungle -d fr255 -y "$key" -o build/probe.prg)
cp "$temp/build/probe.prg" build/probe.prg
