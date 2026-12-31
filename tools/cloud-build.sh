#!/usr/bin/env bash
# 仅供本地开发。没有提供 CIQ_KEY 时生成一次性签名，不适用于发布。
set -euo pipefail
export PATH="/workspace/ciq/bin:$PATH"
export JAVA_TOOL_OPTIONS="${JAVA_TOOL_OPTIONS:-} -Duser.home=/workspace/ciq-home"
if [[ -z ${CIQ_KEY:-} ]]; then
    temp=$(mktemp -d)
    export CIQ_KEY="$temp/test.der"
    trap 'rm -f "$temp/test.der"; rmdir "$temp"' EXIT
    openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:4096 2>/dev/null |
        openssl pkcs8 -topk8 -outform DER -nocrypt -out "$CIQ_KEY"
fi
make field app "$@"
