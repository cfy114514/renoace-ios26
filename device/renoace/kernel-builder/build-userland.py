#!/usr/bin/env python3
"""Cross-compile the prepared PCLM10 radio tools on Linux; never installs or runs them."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_bluetooth import QBT_SHA
from prepare_renoace_gpu import FLAME_SHA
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


def build(sdk, wifi, bluetooth, output):
    actual = subprocess.check_output(["git", "-C", str(sdk.parent), "rev-parse", "HEAD"], text=True).strip()
    if actual != SDK_PIN or sdk.name != "iPhoneOS16.5.sdk":
        raise ValueError("SDK source pin mismatch")
    if not (sdk / "usr/lib/libSystem.tbd").is_file():
        raise ValueError("SDK libSystem stub missing")
    if '{ "ldoc11", 3312 }' not in (wifi / "wland.c").read_text():
        raise ValueError("prepared WLAN source lacks PCLM10 shared-rail policy")
    protocol = json.loads((bluetooth / "pclm10.json").read_text())
    if protocol["component_commit"] != QBT_SHA or protocol["controller"] != "QCA_WCN3990":
        raise ValueError("expected prepared WCN3990 protocol")
    adapter = bluetooth / "src/qbt_linux.c"
    if hashlib.sha256(adapter.read_bytes()).hexdigest() != protocol["adapter_sha256"]:
        raise ValueError("Bluetooth adapter differs from its prepared manifest")
    for name, digest in protocol["linux_files"].items():
        if hashlib.sha256((bluetooth / "linux" / Path(name).name).read_bytes()).hexdigest() != digest:
            raise ValueError("locked Bluetooth Linux input changed")
    flame = ROOT / "references/ios-flame"
    if subprocess.check_output(["git", "-C", str(flame), "rev-parse", "HEAD"], text=True).strip() != FLAME_SHA:
        raise ValueError("network test source pin mismatch")
    for prepared, source in (
        ("nettest-upstream.m", flame / "phone/tools/nettest.m"),
        ("pclm10-nettest.m", ROOT / "device/renoace/wifi/nettest.m"),
        ("pclm10-browser-probe.c", ROOT / "device/renoace/wifi/browser-probe.c"),
        ("pclm10-bootstrap-clock.c", ROOT / "device/renoace/wifi/bootstrap-clock.c"),
        ("pclm10-safari-preferences.m", ROOT / "device/renoace/wifi/safari-preferences.m"),
        ("openapp-upstream.m", flame / "phone/tools/openapp.m"),
        ("psx-upstream.c", flame / "phone/tools/psx.c"),
        ("pclm10-angle-probe.c", ROOT / "device/renoace/wifi/angle-probe.c"),
        ("pclm10-nettest-ents.plist", flame / "phone/tools/openapp-ents.plist"),
    ):
        if (wifi / prepared).read_bytes() != source.read_bytes():
            raise ValueError("network test differs from its prepared source: " + prepared)
    output.mkdir(parents=True, exist_ok=True)
    common = ["clang-18", "-target", "arm64-apple-ios16.0", "-mcpu=cortex-a55+crypto",
              "-isysroot", str(sdk), "-fuse-ld=lld", "--ld-path=/usr/bin/ld64.lld-18",
              "-mlinker-version=609", "-O2",
              "-Wall", "-Wextra", "-Wl,-adhoc_codesign", "-I" + str(wifi)]
    bt = ROOT / "device/renoace/bluetooth"
    inputs = {"wland": [*[wifi / (name + ".c") for name in WLAN], wifi / "pclm10-nettest.m",
                       wifi / "pclm10-browser-probe.c", wifi / "pclm10-bootstrap-clock.c",
                       wifi / "pclm10-safari-preferences.m", wifi / "pclm10-angle-probe.c"],
              "btctl": [bt / "btctl.c", bt / "btuart.c", bt / "btinit.c", wifi / "pmem.c",
                        bluetooth / "src/qbt_core.c", adapter, bluetooth / "linux/btqca.c"]}
    manifest = {"sdk_repo": "theos/sdks", "sdk_commit": actual, "installed": False,
                "bluetooth_protocol": protocol, "artifacts": {},
                "wifi_nettest": {"upstream_commit": FLAME_SHA,
                    "upstream_sha256": hashlib.sha256((flame / "phone/tools/nettest.m").read_bytes()).hexdigest(),
                    "openapp_sha256": hashlib.sha256((flame / "phone/tools/openapp.m").read_bytes()).hexdigest(),
                    "psx_sha256": hashlib.sha256((flame / "phone/tools/psx.c").read_bytes()).hexdigest(),
                    "angle_probe_sha256": hashlib.sha256((ROOT / "device/renoace/wifi/angle-probe.c").read_bytes()).hexdigest(),
                    "entitlements_sha256": hashlib.sha256((flame / "phone/tools/openapp-ents.plist").read_bytes()).hexdigest(),
                    "wrapper_sha256": hashlib.sha256((ROOT / "device/renoace/wifi/nettest.m").read_bytes()).hexdigest(),
                    "browser_probe_sha256": hashlib.sha256((ROOT / "device/renoace/wifi/browser-probe.c").read_bytes()).hexdigest(),
                    "bootstrap_clock_sha256": hashlib.sha256((ROOT / "device/renoace/wifi/bootstrap-clock.c").read_bytes()).hexdigest(),
                    "safari_preferences_sha256": hashlib.sha256((ROOT / "device/renoace/wifi/safari-preferences.m").read_bytes()).hexdigest()}}
    for name, sources in inputs.items():
        result = output / name
        # LLD can read SDK .tbd files and emits the ad-hoc signature; the XNU codesign shim cannot.
        extra = (["-Werror", "-Wno-unused-parameter", "-Wno-sign-compare",
                  *["-I" + str(bluetooth / p) for p in ("include", "src", "shim", "linux")],
                  "-framework", "CoreFoundation", "-framework", "IOKit"]
                 if name == "btctl" else ["-Wno-unused-parameter", "-fobjc-arc", "-fblocks",
                     "-framework", "CoreFoundation", "-framework", "Foundation",
                     "-framework", "SystemConfiguration", "-framework", "CoreGraphics",
                     "-framework", "IOSurface"])
        subprocess.run([*common, *extra,
                        *map(str, sources), "-o", str(result)], check=True)
        manifest["artifacts"][name] = {"sha256": check_executable(result), "bytes": result.stat().st_size}
        print(name, manifest["artifacts"][name], flush=True)
    (output / "build.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("sdk", "wifi", "bluetooth", "out"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    args = parser.parse_args()
    build(args.sdk, args.wifi, args.bluetooth, args.out)
