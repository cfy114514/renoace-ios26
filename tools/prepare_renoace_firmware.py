#!/usr/bin/env python3
"""Pack this phone's verified firmware into bounded, fixed-path boot stages."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import zlib

ROOT = Path(__file__).resolve().parents[1]
PART_BYTES = 12 * 1024 * 1024
MAX_PAYLOAD = 15 * 1024 * 1024
MAX_EXPANDED = 48 * 1024 * 1024
SEGMENT = "/private/var/local/fw/modem/modem.b24"


def firmware_paths():
    source = ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c"
    rows = re.findall(r'\{"(bootfile,fw-[^"]+)", "([^"]+)", (0[0-7]{3})\}', source.read_text())
    if len(rows) != 52 or len({r[0] for r in rows}) != len(rows) or len({r[1] for r in rows}) != len(rows):
        raise ValueError("unexpected or duplicate kernel firmware whitelist")
    return {path: (prop, int(mode, 8)) for prop, path, mode in rows}


def prepare(source, output):
    if not output.resolve().is_relative_to(ROOT / "out/community-pclm10"):
        raise ValueError("firmware stages must stay in private output")
    whitelist = firmware_paths()
    manifest_bytes = (source / "package-with-bt.json").read_bytes()
    original = json.loads(manifest_bytes)
    records = {}
    logical_segment = None
    for name, expected in original["files"].items():
        destination = "/" + name
        if destination != SEGMENT and destination not in whitelist:
            raise ValueError("unrecognized firmware destination: " + destination)
        path = source / name.removeprefix("private/")
        if not path.resolve().is_relative_to(source.resolve()):
            raise ValueError("firmware input escapes the private source")
        data = path.read_bytes()
        if expected != {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}:
            raise ValueError("firmware differs from this phone's manifest: " + name)
        if not data:
            raise ValueError("empty firmware: " + name)
        pieces = [(destination, data)]
        if destination == SEGMENT:
            if not 2 * PART_BYTES < len(data) <= 3 * PART_BYTES:
                raise ValueError("modem.b24 does not match the three-part loader")
            logical_segment = dict(expected)
            pieces = [(destination + ".part" + str(i), data[i * PART_BYTES:(i + 1) * PART_BYTES])
                      for i in range(3)]
        for target, raw in pieces:
            prop, mode = whitelist[target]
            digest = hashlib.sha256(raw).digest()
            compressed = zlib.compress(raw, 9)
            body = (b"PCLMZ001" + struct.pack("<I", len(raw)) + compressed
                    if len(compressed) + 12 < len(raw) else raw)
            blob = bytes(32) + digest + body
            if len(blob) > MAX_PAYLOAD or len(raw) + 64 > MAX_EXPANDED:
                raise ValueError("firmware file exceeds a boot-stage bound: " + target)
            if target in records:
                raise ValueError("duplicate firmware target")
            records[target] = (prop, blob, {"destination": target, "bytes": len(raw),
                "sha256": digest.hex(), "mode": mode, "encoded_bytes": len(blob),
                "encoded_sha256": hashlib.sha256(blob).hexdigest()})
    if logical_segment is None or set(records) != set(whitelist):
        raise ValueError("incomplete own-device firmware set")

    batches = []
    for prop, blob, entry in sorted(records.values(), key=lambda item: len(item[1]), reverse=True):
        for batch in batches:
            if (batch["encoded_bytes"] + len(blob) <= MAX_PAYLOAD and
                    batch["expanded_bytes"] + entry["bytes"] + 64 <= MAX_EXPANDED):
                break
        else:
            batch = {"encoded_bytes": 0, "expanded_bytes": 0, "files": {}, "blobs": {}}
            batches.append(batch)
        batch["encoded_bytes"] += len(blob)
        batch["expanded_bytes"] += entry["bytes"] + 64
        batch["files"][prop] = dict(entry, filename=prop + ".bin")
        batch["blobs"][prop] = blob

    output.mkdir(parents=True, exist_ok=False)
    for i, batch in enumerate(batches):
        directory = output / ("stage-%02u" % i)
        directory.mkdir()
        for prop, blob in batch.pop("blobs").items():
            (directory / (prop + ".bin")).write_bytes(blob)
        batch["directory"] = directory.name
    report = {"source_manifest_sha256": hashlib.sha256(manifest_bytes).hexdigest(),
              "kernel_installer_sha256": hashlib.sha256(
                  (ROOT / "device/renoace/kernel-builder/pclm10_bootfiles.c").read_bytes()).hexdigest(),
              "modem_b24_logical": logical_segment, "part_bytes": PART_BYTES, "stages": batches,
              "installed": False, "radio_autostart": False, "calibration_partitions_modified": False}
    (output / "manifest.json").write_text(json.dumps(report, indent=2) + "\n")
    print("FIRMWARE_STAGES_READY", len(batches), "stages", len(records), "files; not installed")
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=lambda p: Path(p).resolve())
    parser.add_argument("--out", required=True, type=lambda p: Path(p).resolve())
    arguments = parser.parse_args()
    prepare(arguments.source, arguments.out)
