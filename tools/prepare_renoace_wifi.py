#!/usr/bin/env python3
"""Prepare the pinned wland sources for PCLM10; never starts the radio."""
import argparse
import hashlib
from pathlib import Path
import shutil
import subprocess

from prepare_renoace_gpu import FLAME_SHA, replace


def prepare(flame, output, identity_seed):
    if not identity_seed:
        raise ValueError("identity-seed must not be empty")
    actual = subprocess.check_output(["git", "-C", str(flame), "rev-parse", "HEAD"], text=True).strip()
    if actual != FLAME_SHA:
        raise ValueError(f"source pin mismatch: {actual}")
    shutil.copytree(flame / "phone/wifi", output,
                    ignore=shutil.ignore_patterns("out", "*.o"))
    digest = hashlib.sha256(("renoace-ios16/wifi0/" + identity_seed).encode()).digest()
    address = bytes([(digest[0] & 0xfc) | 2]) + digest[1:6]
    initializer = ", ".join(f"0x{byte:02x}" for byte in address)
    radio = output / "radio.c"
    replace(radio, "0x02, 0x50, 0x49, 0x58, 0x45, 0x4c", initializer)
    replace(radio,
            "#define POOL_PA\t\t0xE0000000ull\n#define POOL_SIZE\t0x01000000ull\nstatic uint64_t pool_next = POOL_PA;",
            "#define POOL_SIZE\t0x01000000ull\nstatic uint64_t pool_pa, pool_next;")
    replace(radio, "\tsize = (size + 0xfff) & ~0xfffull;\n\tif (pool_next + size > POOL_PA + POOL_SIZE)",
            "\tif (!size || size > POOL_SIZE) return 0;\n"
            "\tif (!pool_pa) {\n"
            "\t\tpool_pa = pm_alloc(POOL_SIZE, 0x4000);\n"
            "\t\tif (!pool_pa) return 0;\n"
            "\t\tif (pool_pa + POOL_SIZE > 0x100000000ull) {\n"
            "\t\t\tpm_free(pool_pa);\n\t\t\tpool_pa = 0;\n\t\t\treturn 0;\n\t\t}\n"
            "\t\tpool_next = pool_pa;\n"
            "\t\tLOG(\"PCLM10 WLAN: allocated DMA pool at %llx\", (unsigned long long)pool_pa);\n"
            "\t}\n\tsize = (size + 0xfff) & ~0xfffull;\n"
            "\tif (size > pool_pa + POOL_SIZE - pool_next)")
    replace(radio, "(unsigned long long)POOL_PA", "(unsigned long long)pool_pa")
    replace(radio,
            " *  - copy engines at 0x18800000 + 0x240000, polled (no interrupts); rings and buffers in RAM below\n"
            " *    4 GB that XNU does not manage (0xE0000000: /dev/pmem maps it as device memory, so no cache\n"
            " *    maintenance is needed; WMI host memory chunks only take 32-bit addresses).",
            " *  - copy engines at 0x18800000 + 0x240000, polled; DMA buffers are allocated by XNU below\n"
            " *    4 GB and accessed through /dev/pmem with cache maintenance. The Pixel's fixed pool would\n"
            " *    overlap PCLM10's XNU memory. WMI host memory chunks only take 32-bit addresses.\n"
            " *    shortcut: a failed daemon restart can retain its pool until reboot; reclaim after verified modem shutdown.")
    wlfw = output / "wlfw.c"
    replace(wlfw, "0x8bc00000ull", "0x9b000000ull")
    replace(wlfw, "bdwlan-flame.bin", "bdwlan-pclm10.bin")
    replace(wlfw, "bdwlan-flame-PROTO1.1.bin", "bdwlan-pclm10.bin")
    replace(wlfw, '#include "wlfw.h"', '#include "wlfw.h"\n#include "radio.h"')
    replace(wlfw, "\t\tstatic const uint8_t mac[6] = { 0x02, 0x50, 0x49, 0x58, 0x45, 0x4c };\n"
            "\t\tqmi_tlv(&q, 0x10, mac, 6);", "\t\tqmi_tlv(&q, 0x10, radio_mac, 6);")
    wland = output / "wland.c"
    replace(wland, "#define MPSS_SIZE\t0x0b400000ull", "#define MPSS_SIZE\t0x0a000000ull")
    # shortcut: keep the shared rail at BT's DT voltage until a common vote owner exists.
    replace(wland, '{ "ldoc11", 3104 }', '{ "ldoc11", 3312 }')
    replace(output / "build.sh",
            "../../work/userland/bin/ios-cc -O2",
            "xcrun --sdk iphoneos clang -arch arm64 -miphoneos-version-min=16.0 -O2")
    print("PCLM10 wland source prepared; requires this device's firmware and calibration before execution")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--flame", required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--out", required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--identity-seed", required=True)
    args = parser.parse_args()
    prepare(args.flame, args.out, args.identity_seed)


if __name__ == "__main__":
    main()
