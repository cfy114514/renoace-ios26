import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("radio_build", ROOT / "device/renoace/kernel-builder/build-userland.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class UserlandBuildTests(unittest.TestCase):
    def test_reject_wrong_abi_unsigned_or_malformed_output(self):
        header = struct.pack("<8I", 0xfeedfacf, 0x100000c, 0, 2, 2, 40, 0, 0)
        commands = struct.pack("<6I", 0x32, 24, 2, 0x100000, 0x100500, 0)
        commands += struct.pack("<4I", 0x1d, 16, 72, 12)
        data = header + commands + bytes.fromhex("fade0cc00000000c00000000")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "fixture"
            path.write_bytes(data)
            self.assertEqual(len(builder.check_executable(path)), 64)
            for bad in (b"ELF", data[:24], data[:72],
                        data[:8] + struct.pack("<I", 2) + data[12:],
                        data[:32] + struct.pack("<2I", 0x32, 0xfffffff8) + data[40:]):
                path.write_bytes(bad)
                with self.assertRaises(ValueError):
                    builder.check_executable(path)
