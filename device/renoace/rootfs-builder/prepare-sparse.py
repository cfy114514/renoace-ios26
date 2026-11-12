"""Prepare bounded Android sparse pieces; verify their complete raw round trip."""
import hashlib
import json
from pathlib import Path
import os
import shutil
import struct
import subprocess
import tempfile


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(8 * 1024**2), b""):
            result.update(chunk)
    return result.hexdigest()


def split(source, prefix, limit):
    subprocess.run(["simg2simg", str(source), str(prefix), str(limit)], check=True)
    parts = sorted(prefix.parent.glob(prefix.name + ".*"), key=lambda p: int(p.suffix[1:]))
    assert len(parts) > 1 and all(0 < p.stat().st_size <= limit for p in parts)
    return parts


with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    raw, sparse, restored = (work / name for name in ("raw", "sparse", "restored"))
    raw.write_bytes(os.urandom(2 * 1024**2) + bytes(1024**2) + os.urandom(2 * 1024**2))
    subprocess.run(["img2simg", str(raw), str(sparse)], check=True)
    pieces = split(sparse, work / "piece", 1024**2)
    subprocess.run(["simg2img", *map(str, pieces), str(restored)], check=True)
    assert digest(raw) == digest(restored)
print("SPARSE_TOOLS_ROUNDTRIP_OK", flush=True)

base = Path("out/community-pclm10/ios16-inputs")
record = json.loads((base / "root-image-manifest.json").read_text())
assert record["contents_and_fsck_validated"] and record["size"] == 16 * 1024**3
assert "ROOTFS_VALIDATION_OK" in (base / "rootfs-validation.log").read_text()
raw = base / "ios16-root-20H392.img"
assert raw.stat().st_size == record["size"]
output = base / "sparse"
output.mkdir()
with tempfile.TemporaryDirectory(prefix="renoace-root-sparse-") as temp:
    work = Path(temp)
    native_raw = work / "raw.img"
    print("COPYING_ROOT_TO_NATIVE_STORAGE", flush=True)
    copied = hashlib.sha256()
    with raw.open("rb") as src, native_raw.open("xb") as dst:
        for chunk in iter(lambda: src.read(8 * 1024**2), b""):
            dst.write(chunk)
            copied.update(chunk)
    assert native_raw.stat().st_size == record["size"] and copied.hexdigest() == record["sha256"]
    sparse = work / "root.sparse.img"
    print("CONVERTING_VALIDATED_ROOT", flush=True)
    subprocess.run(["img2simg", str(native_raw), str(sparse)], check=True)
    print("SPLITTING_256M_PIECES", flush=True)
    pieces = split(sparse, work / "userdata", 256 * 1024**2)
    for part in pieces:
        with part.open("rb") as stream:
            magic, major, minor, header_size, chunk_size, block_size, blocks, chunks, crc = struct.unpack("<I4H4I", stream.read(28))
        assert magic == 0xED26FF3A and major == 1 and block_size * blocks == record["size"]
    print("VERIFYING_COMPLETE_SPARSE_ROUNDTRIP", len(pieces), flush=True)
    restored = work / "roundtrip.img"
    subprocess.run(["simg2img", *map(str, pieces), str(restored)], check=True)
    assert restored.stat().st_size == record["size"] and digest(restored) == record["sha256"]
    manifest = {"raw_sha256": record["sha256"], "raw_size": record["size"],
                "roundtrip_verified": True,
                "parts": [{"name": p.name, "size": p.stat().st_size, "sha256": digest(p)} for p in pieces]}
    print("EXPORTING_VERIFIED_PIECES", len(pieces), flush=True)
    for part in pieces:
        with part.open("rb") as src, (output / part.name).open("xb") as dst:
            shutil.copyfileobj(src, dst, length=8 * 1024**2)
        print("EXPORTED", part.name, flush=True)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
print("SPLIT_ROOT_VALIDATION_OK", flush=True)
