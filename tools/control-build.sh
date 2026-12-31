#!/usr/bin/env bash
# 仅供模拟器做空白计时字段对照，禁止与正式安装包混用。
set -euo pipefail
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir -p build
cp -r resources profile/control "$tmp/"
sed 's/entry="FieldApp"/entry="ControlApp"/;s/id="5c710bf341284c6c9843319bcdea2aae"/id="af4650caefd8422da001a41910707b61"/' field.xml >"$tmp/control.xml"
printf '%s\n' 'project.manifest = control.xml' 'base.sourcePath = control' 'base.resourcePath = resources' >"$tmp/control.jungle"
if ! command -v monkeyc >/dev/null; then
    export PATH="/workspace/ciq/bin:$PATH"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home"
fi
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
    openssl pkcs8 -topk8 -outform DER -nocrypt -out "$tmp/key.der"
(cd "$tmp"; monkeyc -w -f control.jungle -d fr255 -y key.der -o control.prg)
cp "$tmp/control.prg" build/control.prg
