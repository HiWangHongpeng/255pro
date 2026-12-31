#!/usr/bin/env bash
# 只供模拟器。临时项目、单独标识、临时签名。正式地图索引和测试版 IQ 保持不变。
set -euo pipefail
folder=${1:?请提供北京增强版构建目录}
test -s "$folder/generated/Beijing.mc"
test -s "$folder/tiles/bitmaps.xml"
test ! -e "$folder/fault.prg"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cp -r city resources "$folder/tiles" "$tmp/"
python - "$folder" "$tmp" <<'PY'
import sys
from pathlib import Path
from tools.beijing_fault import inject
from xml.etree import ElementTree as ET
root,temp=map(Path,sys.argv[1:])
src=(root/'generated/Beijing.mc').read_text()
(temp/'city/Beijing.mc').write_text(inject(src))
ET.register_namespace('iq','http://www.garmin.com/xml/connectiq')
m=ET.parse('field.xml')
m.find('{*}application').set('id','af2b17efb4ef4f06afcb519345cca20b')
m.write(temp/'city.xml')
p=temp/'resources/resources.xml'
labels=ET.parse(p)
labels.find("string[@id='AppName']").text='BJ FAULT SIM'
labels.write(p)
PY
printf '%s\n' 'project.manifest = city.xml' 'base.sourcePath = city' 'base.resourcePath = resources;tiles' >"$tmp/city.jungle"
if ! command -v monkeyc >/dev/null; then
    export PATH="/workspace/ciq/bin:$PATH"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home -Xmx6g"
fi
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
    openssl pkcs8 -topk8 -outform DER -nocrypt -out "$tmp/key.der"
(cd "$tmp"; monkeyc -w -r -f city.jungle -d fr255 -y key.der -o fault.prg)
cp "$tmp/fault.prg" "$folder/fault.prg"
