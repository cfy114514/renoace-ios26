#!/usr/bin/env python3
"""Cross-compile the prepared PCLM10 radio tools on Linux; never installs or runs them."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess

ROOT = Path(__file__).resolve().parents[3]
SDK_PIN = "0222fd5413cf4b9af096f37b4621afa2688572f7"
WLAN = "wland smem pmem glink link qmi rmtfs pdmapper tftp scm wlfw radio ipnet bridge".split()


def check_executable(path):
    data = path.read_bytes()
    if len(data) < 32:
        raise ValueError("truncated Mach-O")
    magic, cpu, subtype, kind, commands, size, _, _ = struct.unpack_from("<8I", data)
    if (magic, cpu, subtype, kind) != (0xfeedfacf, 0x100000c, 0, 2):
        raise ValueError("expected plain arm64 Mach-O executable")
    end = 32 + size
    if end > len(data):
        raise ValueError("load commands exceed file")
    pos, signature, ios16 = 32, False, False
    for _ in range(commands):
        if pos + 8 > end:
            raise ValueError("truncated load command")
        cmd, length = struct.unpack_from("<2I", data, pos)
        if length < 8 or length % 8 or pos + length > end:
            raise ValueError("invalid load command length")
        if cmd == 0x32 and length >= 24:  # LC_BUILD_VERSION
            platform, minimum = struct.unpack_from("<2I", data, pos + 8)
            ios16 = platform == 2 and minimum == 0x100000
        if cmd == 0x1d and length == 16:  # LC_CODE_SIGNATURE
            offset, count = struct.unpack_from("<2I", data, pos + 8)
            signature = (offset >= end and count >= 12 and offset + count <= len(data)
                         and data[offset:offset + 4] == bytes.fromhex("fade0cc0"))
        pos += length
    if pos != end or not signature or not ios16:
        raise ValueError("missing iOS16 target or embedded code signature")
    return hashlib.sha256(data).hexdigest()


def build(sdk, wifi, output):
    actual = subprocess.check_output(["git", "-C", str(sdk.parent), "rev-parse", "HEAD"], text=True).strip()
    if actual != SDK_PIN or sdk.name != "iPhoneOS16.5.sdk":
        raise ValueError("SDK source pin mismatch")
    if not (sdk / "usr/lib/libSystem.tbd").is_file():
        raise ValueError("SDK libSystem stub missing")
    if '{ "ldoc11", 3312 }' not in (wifi / "wland.c").read_text():
        raise ValueError("prepared WLAN source lacks PCLM10 shared-rail policy")
    output.mkdir(parents=True, exist_ok=True)
    common = ["clang-18", "-target", "arm64-apple-ios16.0", "-mcpu=cortex-a55+crypto",
              "-isysroot", str(sdk), "-fuse-ld=lld", "--ld-path=/usr/bin/ld64.lld-18",
              "-mlinker-version=609", "-O2",
              "-Wall", "-Wextra", "-Wl,-adhoc_codesign", "-I" + str(wifi)]
    bt = ROOT / "device/renoace/bluetooth"
    inputs = {"wland": [wifi / (name + ".c") for name in WLAN],
              "btctl": [bt / "btctl.c", bt / "btuart.c", wifi / "pmem.c"]}
    manifest = {"sdk_repo": "theos/sdks", "sdk_commit": actual, "installed": False, "artifacts": {}}
    for name, sources in inputs.items():
        result = output / name
        # LLD can read SDK .tbd files and emits the ad-hoc signature; the XNU codesign shim cannot.
        subprocess.run([*common, *(["-Werror"] if name == "btctl" else ["-Wno-unused-parameter"]),
                        *map(str, sources), "-o", str(result)], check=True)
        manifest["artifacts"][name] = {"sha256": check_executable(result), "bytes": result.stat().st_size}
        print(name, manifest["artifacts"][name], flush=True)
    (output / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sdk", "wifi", "out"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    build(args.sdk, args.wifi, args.out)
