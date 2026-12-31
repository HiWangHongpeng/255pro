#!/usr/bin/env bash
# 使用已经生成的地图资源，仅在临时项目中启用定位诊断。
set -euo pipefail
map=$(realpath "${1:-build}")
out=${2:-build/fix-trace}
mkdir -p "$out"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp -r source field app resources *.jungle "$temp/"
mkdir "$temp/build"
cp -r "$map/generated" "$map/tiles" "$temp/build/"
cp profile/FixTrace.mc "$temp/source/"
sed -i 's/new TrailMap()/new FixTrace()/' "$temp/field/Field.mc"
sed -i 's/extends TrailMap/extends FixTrace/;s/TrailMap.initialize()/FixTrace.initialize()/' "$temp/app/App.mc"
sed 's/5c710bf341284c6c9843319bcdea2aae/c3fd7ec22f1a424c9da95dbdce70841a/' field.xml >"$temp/field.xml"
sed 's/32ec294545b34111a8c0452d713f8c64/99514fc56f6747eaaa8de6bdb17da47f/' app.xml >"$temp/app.xml"
if ! command -v monkeyc >/dev/null; then
    export PATH="/workspace/ciq/bin:$PATH"
    export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home"
fi
openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
    openssl pkcs8 -topk8 -outform DER -nocrypt -out "$temp/key.der"
if [[ ${3:-} == --peek ]]; then
    cp profile/Peek.mc "$temp/app/"
    sed -i 's/entry="Explorer"/entry="PeekApp"/;s/99514fc56f6747eaaa8de6bdb17da47f/103eab22dc154b6dac25594f28cda03d/' "$temp/app.xml"
fi
for target in field app; do
    (cd "$temp"; monkeyc -w -f "$target.jungle" -d fr255 -y key.der -o "$target.prg")
    cp "$temp/$target.prg" "$out/"
done
