#!/usr/bin/env bash
# 只供隔离模拟器复现绘制超时。临时应用 ID 和临时签名，不生成 IQ 安装包。
set -euo pipefail
folder=${1:?请指定矢量实验目录}
test -s "$folder/generated/Beijing.mc"
test -s "$folder/tiles/lines.xml"
test ! -e "$folder/timeout-sim.prg"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r city resources "$folder/tiles" "$tmp/"
cp tests/VectorField.mc "$folder/generated/Beijing.mc" "$tmp/city/"
python - "$tmp" <<'PY'
from pathlib import Path
import sys,uuid
import xml.etree.ElementTree as ET
temp=Path(sys.argv[1])
ET.register_namespace('iq','http://www.garmin.com/xml/connectiq')
m=ET.parse('field.xml')
m.find('{*}application').attrib.update(id=uuid.uuid4().hex,entry='VectorFieldApp')
m.write(temp/'city.xml')
p=temp/'resources/resources.xml'
labels=ET.parse(p)
labels.find("string[@id='AppName']").text='BJ TIMEOUT SIM'
labels.write(p)
PY
printf '%s\n' 'project.manifest = city.xml' 'base.sourcePath = city' 'base.resourcePath = resources;tiles' >"$tmp/city.jungle"
if ! command -v monkeyc >/dev/null; then
    export PATH="/workspace/ciq/bin:$PATH"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home -Xmx6g"
fi
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
    openssl pkcs8 -topk8 -outform DER -nocrypt -out "$tmp/key.der"
(cd "$tmp"; monkeyc -w -r -f city.jungle -d fr255 -y key.der -o timeout-sim.prg)
cp "$tmp/timeout-sim.prg" "$folder/timeout-sim.prg"
