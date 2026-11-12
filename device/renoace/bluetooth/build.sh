#!/bin/sh
set -eu
if [ "$#" -ne 2 ]; then
    echo 'usage: build.sh PREPARED_PCLM10_WIFI_DIR OUTPUT_DIR' >&2
    exit 2
fi
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
mkdir -p "$2"
xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=16.0 -O2 -Wall -Wextra -Werror \
    -I"$1" "$src/btctl.c" "$src/btuart.c" "$1/pmem.c" -o "$2/btctl"
codesign -f -s - "$2/btctl"
