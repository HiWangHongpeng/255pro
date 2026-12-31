#!/usr/bin/env bash
# 先生成地图，仅在临时项目中切换诊断入口。无 -t，不扩大设备预算。
set -euo pipefail
case "${1:-}" in
    "") variant=Probe; program=probe ;;
    --permission) variant=WriteMode; program=permission; mode=0 ;;
    --register) variant=WriteMode; program=register; mode=1 ;;
    --session) variant=WriteMode; program=session; mode=2 ;;
    --record) variant=WriteMode; program=record; mode=3 ;;
    --constant) variant=Counter; program=constant ;;
    --counter) variant=Counter; program=counter ;;
    --offsets) variant=Offsets; program=offsets ;;
    --fault) variant=Fault; program=fault ;;
    --sensors) variant=Sensors; program=sensors ;;
    *) echo "只支持无参数、--permission、--register、--session、--record、--constant、--counter、--offsets、--sensors 或 --fault" >&2; exit 2 ;;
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
if [[ "$variant" == Counter || "$variant" == WriteMode ]]; then
    cp profile/Probe.mc "$temp/profile/"
    if [[ "$variant" == WriteMode ]]; then
        grep -qF 'var mode = 0;' "$temp/profile/WriteMode.mc"
        sed -i "s/var mode = 0;/var mode = $mode;/" "$temp/profile/WriteMode.mc"
    elif [[ "$program" == constant ]]; then
        # 对照组保持同一调用频率和活动摘要，仅将 record 上的值固定为零。
        grep -qF 'snapshot.setData(fixes);' "$temp/profile/Counter.mc"
        sed -i 's/snapshot\.setData(fixes);/snapshot.setData(0);/' "$temp/profile/Counter.mc"
    fi
    sed -i 's/5c710bf341284c6c9843319bcdea2aae/b2ff2f8811a749238c74f095ac300e74/;s|</iq:permissions>|<iq:uses-permission id="FitContributor"/></iq:permissions>|' "$temp/field.xml"
elif [[ "$variant" == Offsets ]]; then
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
