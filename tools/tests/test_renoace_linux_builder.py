import importlib.util
from pathlib import Path
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "pclm10_linux_builder", ROOT / "device/renoace/kernel-builder/build.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class LinuxBuilderTests(unittest.TestCase):
    def test_source_rewrite_is_repeatable_and_rejects_ambiguous_input(self):
        parent = ROOT / "out/community-pclm10"
        parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=parent) as directory:
            path = Path(directory) / "source.sh"
            path.write_bytes(b"before\r\nold\r\nafter\r\n")
            builder.replace_once(path, "old", "fixed")
            first = path.read_bytes()
            self.assertEqual(first.count(b"fixed"), 1)
            builder.replace_once(path, "old", "fixed")
            self.assertEqual(path.read_bytes(), first)
            for text in ("unrelated", "old old", "old fixed", "fixed fixed"):
                path.write_text(text)
                with self.assertRaises(ValueError):
                    builder.replace_once(path, "old", "fixed")
                self.assertEqual(path.read_text(), text)


if __name__ == "__main__":
    unittest.main()
