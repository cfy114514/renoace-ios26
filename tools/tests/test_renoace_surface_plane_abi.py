"""Exercise the actual kernel result encoder against the iOS16 plane getter ABI."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
from prepare_renoace_gpu import apply_surface_plane_abi

SOURCE = Path("iokit/Kernel/arm/SweetSurface.cpp")
CXX = os.environ.get("CXX", "c++")


class SurfacePlanePreparationTests(unittest.TestCase):
    def test_exact_replay_and_unknown_input_rejection(self):
        current = (ROOT / "out/community-pclm10/xnu-gpu" / SOURCE).read_text()
        before = current.replace("put32(p, 0x10, pl->bytesPerRow);",
                                 "put32(p, 0x08, pl->bytesPerRow);")
        self.assertNotEqual(before, current)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            target = path / SOURCE
            target.parent.mkdir(parents=True)
            target.write_text(before)
            apply_surface_plane_abi(path)
            self.assertEqual(target.read_text(), current)
            with self.assertRaisesRegex(ValueError, "expected one exact anchor"):
                apply_surface_plane_abi(path)


@unittest.skipUnless(shutil.which(CXX), "requires a native C++ compiler")
class SurfacePlaneAbiTests(unittest.TestCase):
    def test_real_encoder_and_old_stride_negative_control(self):
        source = (ROOT / "out/community-pclm10/xnu-gpu" / SOURCE).read_text()
        encoder = source[source.index("static void\nput32("):
                         source.index("\nstatic IOReturn\nsweet_struct_out(")]
        fixture = (ROOT / "tools/tests/fixtures/renoace_surface_plane_abi.cpp").read_text()
        self.assertEqual(fixture.count("/* ACTUAL_ENCODER */"), 1)
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)
            command = [CXX, "-std=c++17", "-O1", "-g", "-Wall", "-Wextra", "-Werror",
                       "-fno-pie", "-no-pie", "-fsanitize=address,undefined",
                       str(path / "test.cpp"), "-o", str(path / "test")]
            for old in (False, True):
                body = encoder.replace("put32(p, 0x10, pl->bytesPerRow);",
                                       "put32(p, 0x08, pl->bytesPerRow);") if old else encoder
                (path / "test.cpp").write_text(fixture.replace("/* ACTUAL_ENCODER */", body))
                subprocess.run(command, check=True, capture_output=True, text=True, timeout=30)
                result = subprocess.run([str(path / "test")], capture_output=True,
                                        text=True, timeout=10)
                if old:
                    self.assertNotEqual(result.returncode, 0)
                    self.assertIn("iOS16 plane pitch", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
