#!/usr/bin/env python3
"""Embed verified radio/GPU files in an ADT for the opt-in, fixed-path installer."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import struct
import sys
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "references/ios-sweet/tools"))
import adt

RADIO = (
    ("bootfile,cache-original", "launchd.original.plist", "/System/Library/xpc/launchd.plist.renoace-original"),
    ("bootfile,btctl", "btctl", "/private/var/local/bin/btctl"),
    ("bootfile,wland", "wland", "/private/var/local/bin/wland"),
    ("bootfile,btprobe", "org.renoace.btprobe.plist", "/System/Library/LaunchDaemons/org.renoace.btprobe.plist"),
    ("bootfile,launchd-cache", "launchd.plist", "/System/Library/xpc/launchd.plist"),
)
WIFI_CONFIG = ("bootfile,wlan-conf", "wlan.conf", "/private/var/local/wlan.conf")
GPU = (
    ("bootfile,metal", "SweetMetal2.bundle/SweetMetal2", "/System/Library/Extensions/SweetMetal2.bundle/SweetMetal2"),
    ("bootfile,turnip", "SweetMetal2.bundle/libvulkan_freedreno.dylib", "/System/Library/Extensions/SweetMetal2.bundle/libvulkan_freedreno.dylib"),
    ("bootfile,metal-info", "SweetMetal2.bundle/Info.plist", "/System/Library/Extensions/SweetMetal2.bundle/Info.plist"),
    ("bootfile,metal-seal", "SweetMetal2.bundle/_CodeSignature/CodeResources", "/System/Library/Extensions/SweetMetal2.bundle/_CodeSignature/CodeResources"),
    ("bootfile,m2vtest", "m2vtest", "/private/var/local/bin/m2vtest"),
)
PROBE_PATH = "/System/Library/LaunchDaemons/org.renoace.m2vprobe.plist"
PROBE = {"Label": "org.renoace.m2vprobe", "UserName": "root", "RunAtLoad": True,
         "LaunchOnlyOnce": True, "EnableTransactions": False,
         "JetsamMemoryLimit": 2048, "JetsamProperties": {"JetsamMemoryLimit": 2048},
         "ProgramArguments": ["/private/var/local/bin/m2vtest", GPU[1][2], "/var/local/m2v-cache"],
         "StandardOutPath": "/dev/console", "StandardErrorPath": "/dev/console"}


def validate_bootargs(arguments):
    if "\0" in arguments or len(arguments.encode("utf-8")) >= 608:
        raise ValueError("iOS16 boot arguments must fit 607 bytes without NUL")


def enable_native_wifi(tree_data):
    tree, consumed = adt.parse(tree_data)
    if consumed != len(tree_data):
        raise ValueError("trailing bytes after ADT")
    arm_io, = [node for node in tree.children if node.name == "arm-io"]
    existing = [node for node in arm_io.children if node.name == "wlan"]
    if existing:
        if (len(existing) != 1 or existing[0].prop("device_type") != b"wlan\0" or
                existing[0].prop("compatible") != b"flame,wcn3990\0"):
            raise ValueError("conflicting native WLAN node")
        return tree_data
    nodes, handles = [tree], [0]
    while nodes:
        node = nodes.pop()
        nodes.extend(node.children)
        handle = node.prop("AAPL,phandle")
        if handle is not None:
            handles.append(struct.unpack("<I", handle)[0])
    wlan = adt.Node()
    wlan.props = [("name", 0, b"wlan\0"),
                  ("AAPL,phandle", 0, struct.pack("<I", max(handles) + 1)),
                  ("device_type", 0, b"wlan\0"), ("compatible", 0, b"flame,wcn3990\0")]
    arm_io.children.append(wlan)
    return adt.serialize(tree)


def add_gpu(properties, entries, directory, probe=False):
    manifest = json.loads((directory / "build.json").read_text(encoding="utf-8"))
    if manifest["sdk_pin"] != "0222fd5413cf4b9af096f37b4621afa2688572f7":
        raise ValueError("unexpected GPU SDK")
    for prop, name, destination in (GPU[-1:] if probe else GPU[:-1]):
        data = (directory / name).read_bytes()
        digest = hashlib.sha256(data).digest()
        if manifest["artifacts"][name] != {"bytes": len(data), "sha256": digest.hex()}:
            raise ValueError("GPU artifact differs from build manifest: " + name)
        compressed = zlib.compress(data, 9)
        body = b"PCLMZ001" + struct.pack("<I", len(data)) + compressed if len(compressed) + 12 < len(data) else data
        properties[prop] = bytes(32) + digest + body
        entries[prop] = {"destination": destination, "bytes": len(data), "sha256": digest.hex(),
                         "previous_sha256": bytes(32).hex()}
    if probe:
        cache = plistlib.loads(properties["bootfile,launchd-cache"][64:])
        jobs = cache["LaunchDaemons"]
        for path, job in jobs.items():
            if (path == PROBE_PATH or job.get("Label") == PROBE["Label"]) and (path != PROBE_PATH or job != PROBE):
                raise ValueError("conflicting GPU probe job")
        jobs[PROBE_PATH] = dict(PROBE)
        for prop, destination, data in (
            ("bootfile,m2vprobe", PROBE_PATH, plistlib.dumps(PROBE, fmt=plistlib.FMT_BINARY)),
            ("bootfile,launchd-cache", "/System/Library/xpc/launchd.plist",
             plistlib.dumps(cache, fmt=plistlib.FMT_BINARY, sort_keys=False)),
        ):
            old = properties[prop][:32] if prop in properties else bytes(32)
            digest = hashlib.sha256(data).digest()
            properties[prop] = old + digest + data
            entries[prop] = {"destination": destination, "bytes": len(data), "sha256": digest.hex(),
                             "previous_sha256": old.hex()}
    if (any(len(blob) <= 64 for blob in properties.values()) or
            sum(entry["bytes"] + 64 for entry in entries.values()) > 48 * 1024 * 1024 or
            sum(map(len, properties.values())) > 48 * 1024 * 1024):
        raise ValueError("boot files exceed installer memory bound; install bundle and probe separately")


def radio_properties(directory, previous=None):
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    original = (directory / "launchd.original.plist").read_bytes()
    original_hash = hashlib.sha256(original).hexdigest()
    if original_hash != manifest["launchd_original_sha256"]:
        raise ValueError("original launchd cache changed")
    prior_entries = radio_properties(previous)[1] if previous is not None else {}
    if prior_entries and prior_entries["bootfile,cache-original"]["sha256"] != original_hash:
        raise ValueError("an update must preserve the original launchd cache")
    properties, entries = {}, {}
    for prop, name, destination in RADIO:
        data = (directory / name).read_bytes()
        digest = hashlib.sha256(data).digest()
        if name != "launchd.original.plist":
            expected = manifest["files"][name]
            if (expected["sha256"] != digest.hex() or expected["bytes"] != len(data) or
                    expected["destination"] != destination):
                raise ValueError("radio boot file differs from verified manifest: " + name)
        if not data or len(data) > 48 * 1024 * 1024:
            raise ValueError("invalid boot file length")
        previous_hash = bytes.fromhex(original_hash) if name == "launchd.plist" else bytes(32)
        if prop in prior_entries:
            previous_hash = bytes.fromhex(prior_entries[prop]["sha256"])
        properties[prop] = previous_hash + digest + data
        entries[prop] = {"destination": destination, "bytes": len(data), "sha256": digest.hex(),
                         "previous_sha256": previous_hash.hex()}
    if sum(map(len, properties.values())) > 48 * 1024 * 1024:
        raise ValueError("boot files exceed installer memory bound")
    return properties, entries


def embed(tree_data, properties):
    tree, consumed = adt.parse(tree_data)
    if consumed != len(tree_data):
        raise ValueError("trailing bytes after ADT")
    chosen, = [node for node in tree.children if node.name == "chosen"]
    prams = [node for node in tree.children if node.name == "pram"]
    if prams:
        pram, = prams
        value = pram.prop("reg")
        if value is None or len(value) != 16 or struct.unpack("<QQ", value) not in (
                (0x17e000000, 0x100000), (0x27ff00000, 0x100000), (0xb7e00000, 0x100000)):
            raise ValueError("unexpected Reno Ace panic buffer; refusing to relocate it")
        # The first MiB of the phone's own 4MiB ramoops stays outside XNU's RAM window.
        pram.props = [(name, flag, struct.pack("<QQ", 0xb7e00000, 0x100000) if name == "reg" else data)
                      for name, flag, data in pram.props]
    defaults = [node for node in tree.children if node.name == "defaults"]
    if not defaults:
        node = adt.Node()
        node.props = [("name", 0, b"defaults\0")]
        tree.children.append(node)
        defaults.append(node)
    default, = defaults
    for name, minimum in (("kern.maxvnodes", 16384), ("kern.max_task_pmem", 2048)):
        value = default.prop(name)
        if value is not None and (len(value) != 4 or struct.unpack("<I", value)[0] > 0x7fffffff):
            raise ValueError(name + " must be a nonnegative int32")
        current = struct.unpack("<I", value)[0] if value is not None else 0
        target = max(current, minimum) if name == "kern.maxvnodes" or current else 0
        if value is None or current != target:
            default.props = [entry for entry in default.props if entry[0] != name]
            default.props.append((name, 0, struct.pack("<I", target)))
    original = {name: value for name, _, value in chosen.props}
    for name, value in properties.items():
        if name in original and original[name] != value:
            raise ValueError("conflicting embedded boot file: " + name)
        if name not in original:
            chosen.props.append((name, 0, value))
    result = adt.serialize(tree)
    if len(result) > 16 * 1024 * 1024:
        raise ValueError("ADT exceeds DarwinBoot's 16 MiB limit")
    parsed, consumed = adt.parse(result)
    chosen, = [node for node in parsed.children if node.name == "chosen"]
    actual = {name: value for name, _, value in chosen.props}
    assert consumed == len(result)
    assert all(actual[name] == value for name, value in properties.items())
    assert all(actual[name] == value for name, value in original.items())
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("adt", "radio", "out"):
        parser.add_argument("--" + name, required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--previous", type=lambda p: Path(p).resolve(),
                        help="verified files from the version already installed")
    parser.add_argument("--gpu", type=lambda p: Path(p).resolve(), help="sealed GPU build directory")
    parser.add_argument("--gpu-probe", action="store_true", help="install selftest after the bundle is installed")
    args = parser.parse_args()
    if not args.out.is_relative_to(ROOT / "out/community-pclm10"):
        parser.error("boot files must stay in private output")
    properties, entries = radio_properties(args.radio, args.previous)
    if args.gpu_probe and not args.gpu:
        parser.error("--gpu-probe requires --gpu")
    if args.gpu:
        add_gpu(properties, entries, args.gpu, args.gpu_probe)
    args.out.mkdir(parents=True, exist_ok=True)
    data = embed(args.adt.read_bytes(), properties)
    (args.out / "pclm10-sweet.adt").write_bytes(data)
    (args.out / "bootfiles.json").write_text(json.dumps({"files": entries,
        "adt_sha256": hashlib.sha256(data).hexdigest(), "installed": False}, indent=2) + "\n")
    print("BOOTFILES_EMBEDDED", len(entries), "files", len(data), "ADT bytes; not installed")
