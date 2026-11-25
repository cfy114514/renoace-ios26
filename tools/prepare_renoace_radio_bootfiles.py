#!/usr/bin/env python3
"""Prepare private radio boot files; does not install, start or flash anything."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import plistlib
import shutil

ROOT = Path(__file__).resolve().parents[1]
LABEL = "org.renoace.btprobe"
JOB_PATH = "/System/Library/LaunchDaemons/" + LABEL + ".plist"
JOB = {
    "Label": LABEL,
    "ProgramArguments": ["/private/var/local/bin/btctl", "probe"],
    "UserName": "root",
    # An MMIO fault can reset the phone; installing tools must not run them on every boot.
    "Disabled": True,
    "RunAtLoad": False,
    "LaunchOnlyOnce": True,
    "EnableTransactions": False,
    "StandardOutPath": "/dev/console",
    "StandardErrorPath": "/dev/console",
}


def merge_launchd(original):
    cache = plistlib.loads(original)
    if not isinstance(cache, dict) or not isinstance(cache.get("LaunchDaemons"), dict):
        raise ValueError("expected the actual iOS launchd job cache")
    jobs = cache["LaunchDaemons"]
    for path, job in jobs.items():
        if not isinstance(job, dict):
            raise ValueError("invalid launchd job")
        if path == JOB_PATH or job.get("Label") == LABEL:
            if path != JOB_PATH or job != JOB:
                raise ValueError("conflicting Bluetooth probe job")
    jobs[JOB_PATH] = dict(JOB)
    return plistlib.dumps(cache, fmt=plistlib.FMT_BINARY, sort_keys=False)


def prepare(cache_path, programs, output):
    if not output.is_relative_to(ROOT / "out/community-pclm10"):
        raise ValueError("radio boot files must stay in private output")
    spec = importlib.util.spec_from_file_location(
        "radio_build", ROOT / "device/renoace/kernel-builder/build-userland.py")
    builder = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(builder)
    built = json.loads((programs / "build.json").read_text())
    if built["sdk_commit"] != builder.SDK_PIN:
        raise ValueError("radio programs were built with an unexpected SDK")
    for name in ("btctl", "wland"):
        path = programs / name
        if (builder.check_executable(path) != built["artifacts"][name]["sha256"] or
                path.stat().st_size != built["artifacts"][name]["bytes"]):
            raise ValueError("radio executable differs from its build manifest: " + name)
    original = cache_path.read_bytes()
    merged = merge_launchd(original)
    output.mkdir(parents=True, exist_ok=True)
    (output / "launchd.original.plist").write_bytes(original)
    (output / "launchd.plist").write_bytes(merged)
    (output / (LABEL + ".plist")).write_bytes(plistlib.dumps(JOB, fmt=plistlib.FMT_BINARY))
    files = {}
    for name in ("btctl", "wland"):
        shutil.copyfile(programs / name, output / name)
        files[name] = {"destination": "/private/var/local/bin/" + name, "mode": 0o755}
    files[LABEL + ".plist"] = {"destination": JOB_PATH, "mode": 0o644}
    files["launchd.plist"] = {"destination": "/System/Library/xpc/launchd.plist", "mode": 0o644}
    for name, entry in files.items():
        data = (output / name).read_bytes()
        entry.update(bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
    manifest = {"installed": False, "bluetooth_probe_run": False, "bluetooth_autostart": False,
                "wifi_autostart": False,
                "launchd_original_sha256": hashlib.sha256(original).hexdigest(), "files": files}
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print("RADIO_BOOTFILES_READY", len(files), "files; not installed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "programs", "out"):
        parser.add_argument("--" + name, type=lambda p: Path(p).resolve(), required=True)
    args = parser.parse_args()
    prepare(args.cache, args.programs, args.out)
