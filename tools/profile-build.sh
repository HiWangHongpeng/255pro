#!/usr/bin/env bash
# 先生成地图，仅在临时项目中切换诊断入口。无 -t，不扩大设备预算。
set -euo pipefail
case "${1:-}" in
    "") variant=Probe; program=probe ;;
    --offsets) variant=Offsets; program=offsets ;;
    --fault) variant=Fault; program=fault ;;
    --sensors) variant=Sensors; program=sensors ;;
    *) echo "只支持无参数、--offsets、--sensors 或 --fault" >&2; exit 2 ;;
esac
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
cp -r source field resources "$temp/"
mkdir "$temp/profile"
cp "profile/${variant}.mc" "$temp/profile/"
mkdir "$temp/build"
cp -r build/generated build/tiles "$temp/build/"
sed "s/entry=\"FieldApp\"/entry=\"${variant}App\"/" field.xml >"$temp/field.xml"
# 坐标、故障和传感器夹具与普通字段用不同 ID，避免误覆盖正常安装包。
if [[ "$variant" == Offsets ]]; then
    cp profile/Probe.mc "$temp/profile/"
    sed -i 's/5c710bf341284c6c9843319bcdea2aae/ffaa349cf80c472ea9802a18267be3cb/' "$temp/field.xml"
elif [[ "$variant" == Fault ]]; then
    sed -i 's/5c710bf341284c6c9843319bcdea2aae/2e5cb956749a46e9a9d2991089db941e/' "$temp/field.xml"
elif [[ "$variant" == Sensors ]]; then
    sed -i 's/5c710bf341284c6c9843319bcdea2aae/58a6d08ddf4c434fb47fe5213d8e2ea4/' "$temp/field.xml"
fi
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
(cd "$temp"; monkeyc -w -f field.jungle -d fr255 -y "$key" -o build/diagnostic.prg)
cp "$temp/build/diagnostic.prg" "build/$program.prg"
