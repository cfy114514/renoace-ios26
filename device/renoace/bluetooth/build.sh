#!/bin/sh
set -eu
if [ "$#" -ne 3 ]; then
    echo 'usage: build.sh PREPARED_PCLM10_WIFI_DIR PREPARED_WCN3990_DIR OUTPUT_DIR' >&2
    exit 2
fi
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$3"
xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=16.0 -O2 -Wall -Wextra -Werror \
    -Wno-unused-parameter -Wno-sign-compare -mcpu=cortex-a55+crypto \
    -I"$1" -I"$2/include" -I"$2/src" -I"$2/shim" -I"$2/linux" \
    "$src/btctl.c" "$src/btuart.c" "$src/btinit.c" "$1/pmem.c" \
    "$2/src/qbt_core.c" "$2/src/qbt_linux.c" "$2/linux/btqca.c" \
    -framework CoreFoundation -framework IOKit -o "$3/btctl"
codesign -f -s - "$3/btctl"
