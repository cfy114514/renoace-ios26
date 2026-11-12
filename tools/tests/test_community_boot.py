import hashlib
import importlib.util
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[2]
PACKER = ROOT / "references/community-pclm10/scripts/build-sweet-boot.py"


@unittest.skipUnless(PACKER.is_file(), "community PCLM10 source is not installed")
class CommunityBootTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        spec = importlib.util.spec_from_file_location("community_boot", PACKER)
        cls.packer = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cls.packer)

    def test_network_identities_survive_adt_serialization(self):
        sys.path.insert(0, str(ROOT / "references/ios-sweet/tools"))
        spec = importlib.util.spec_from_file_location(
            "community_adt", PACKER.with_name("mkadt-sweet-pclm10.py"))
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        identities = []
        for seed in ("fixture-one", "fixture-one", "fixture-two"):
            tree = builder.build(d22ap_adt=None, identity_seed=seed)
            raw = builder.adt.serialize(tree)
            parsed, used = builder.adt.parse(raw)
            self.assertEqual(used, len(raw))
            chosen = next(node for node in parsed.children if node.name == "chosen")
            addresses = [chosen.prop("mac-address-" + kind)
                         for kind in ("wifi0", "bluetooth0")]
            for address in addresses:
                self.assertEqual(len(address), 6)
                self.assertEqual(address[0] & 3, 2)
            self.assertNotEqual(*addresses)
            identities.append(addresses)
        self.assertEqual(identities[0], identities[1])
        self.assertNotEqual(identities[0], identities[2])
        with self.assertRaises(ValueError):
            builder.build(d22ap_adt=None, identity_seed="")

    def test_gpu_firmware_round_trip_and_invalid_inputs(self):
        sys.path.insert(0, str(ROOT / "references/ios-sweet/tools"))
        spec = importlib.util.spec_from_file_location(
            "community_adt_fw", PACKER.with_name("mkadt-sweet-pclm10.py"))
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        output = ROOT / "out/community-pclm10"
        output.mkdir(parents=True, exist_ok=True)
        names = ("a640_gmu.bin", "a630_sqe.fw", "a640_zap.mdt", "a640_zap.b02")
        with tempfile.TemporaryDirectory(dir=output) as directory:
            firmware = Path(directory)
            with self.assertRaises(FileNotFoundError):
                builder.build(d22ap_adt=None, identity_seed="fixture", gpu_firmware=firmware)
            for name in names:
                (firmware / name).write_bytes(name.encode() + b"\x00fixture\xff")
            tree = builder.build(d22ap_adt=None, identity_seed="fixture", gpu_firmware=firmware)
            parsed, _ = builder.adt.parse(builder.adt.serialize(tree))
            chosen = next(node for node in parsed.children if node.name == "chosen")
            for name in names:
                self.assertEqual(chosen.prop("gpufw," + name), (firmware / name).read_bytes())
            (firmware / names[-1]).write_bytes(bytes(0x2001))
            with self.assertRaises(ValueError):
                builder.build(d22ap_adt=None, identity_seed="fixture", gpu_firmware=firmware)
            (firmware / names[-1]).write_bytes(b"")
            with self.assertRaises(ValueError):
                builder.build(d22ap_adt=None, identity_seed="fixture", gpu_firmware=firmware)

    def test_empty_recovery_dtbo_still_contributes_its_size_to_image_id(self):
        for version in (1, 2):
            with self.subTest(version=version):
                image = bytearray(4096 * 4)
                image[:8] = b"ANDROID!"
                struct.pack_into("<6I", image, 8, 3, 0x8000, 2, 0, 0, 0)
                struct.pack_into("<II", image, 36, 4096, version)
                struct.pack_into("<IQIIQ", image, 1632, 0, 0, 1660, 1, 0)
                image[4096:4099] = b"XNU"
                image[8192:8194] = b"FS"
                image[12288] = 0xD0
                expected = hashlib.sha1()
                for data in (b"XNU", b"FS", b"", b""):
                    expected.update(data)
                    expected.update(struct.pack("<I", len(data)))
                if version == 2:
                    expected.update(b"\xd0")
                    expected.update(struct.pack("<I", 1))
                self.packer.recompute_bootimg_id(image)
                self.assertEqual(image[576:608], expected.digest() + bytes(12))

    def test_portable_fat32_round_trip_with_optional_ramdisk(self):
        try:
            from pyfatfs.PyFatFS import PyFatFS
        except ImportError:
            self.skipTest("portable FAT32 test requires pyfatfs==1.1.0")
        output = ROOT / "out/community-pclm10"
        output.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=output) as directory:
            work = Path(directory)
            kernel = work / "kernel.macho"
            header = struct.pack("<8I", 0xFEEDFACF, 0x100000C, 0, 2, 1, 72, 0, 0)
            segment = struct.pack("<II16sQQQQIIII", 0x19, 72, b"__TEXT",
                                  0xFFFFFFF007004000, 0x4000, 0, 104, 7, 5, 0, 0)
            kernel.write_bytes(header + segment)
            adt = work / "tree.adt"
            adt.write_bytes(b"ADT fixture\x00")
            ramdisk = work / "ramdisk.macho"
            ramdisk.write_bytes(b"ramdisk fixture\x00")
            image = work / "payload.img"
            for optional_ramdisk in (None, ramdisk):
                with self.subTest(ramdisk=optional_ramdisk is not None):
                    with patch.object(self.packer.shutil, "which", return_value=None):
                        self.packer.build_fat32_payload(
                            kernel=kernel, adt=adt, ramdisk=optional_ramdisk,
                            bootargs="rd=md0 cpus=1", size_bytes=64 * 1024 * 1024,
                            out_img=image)
                    self.assertEqual(image.stat().st_size, 64 * 1024 * 1024)
                    with PyFatFS(str(image), read_only=True) as filesystem:
                        self.assertEqual(filesystem.readbytes("EFI/UniXNU/Payloads/kernel.macho"),
                                         kernel.read_bytes())
                        self.assertEqual(filesystem.readbytes("EFI/UniXNU/Payloads/kernel.macho.adt"),
                                         adt.read_bytes())
                        config = filesystem.readtext("EFI/UniXNU/unixnu.toml")
                        self.assertIn('args = "rd=md0 cpus=1"', config)
                        self.assertEqual('initrd = "Payloads/ramdisk.macho"' in config,
                                         optional_ramdisk is not None)
                        self.assertEqual(filesystem.exists("EFI/UniXNU/Payloads/ramdisk.macho"),
                                         optional_ramdisk is not None)
                        if optional_ramdisk:
                            self.assertEqual(filesystem.readbytes("EFI/UniXNU/Payloads/ramdisk.macho"),
                                             ramdisk.read_bytes())


if __name__ == "__main__":
    unittest.main()
