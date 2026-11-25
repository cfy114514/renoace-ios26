import importlib.util
from pathlib import Path
import plistlib
import unittest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location(
    "radio_bootfiles", ROOT / "tools/prepare_renoace_radio_bootfiles.py")
radio = importlib.util.module_from_spec(spec)
spec.loader.exec_module(radio)


class RadioBootfilesTests(unittest.TestCase):
    def test_merge_preserves_every_existing_job_and_cache_field(self):
        source = {"LaunchDaemons": {"/System/existing.plist": {
            "Label": "com.apple.existing", "ProgramArguments": ["/sbin/existing"],
            "Nested": {"Bytes": b"\x00\xff"}}}, "Version": 16, "Other": [1, False]}
        original = plistlib.dumps(source, fmt=plistlib.FMT_BINARY)
        merged = radio.merge_launchd(original)
        parsed = plistlib.loads(merged)
        probe = parsed["LaunchDaemons"].pop(radio.JOB_PATH)
        self.assertEqual(parsed, source)
        self.assertEqual(probe["ProgramArguments"], ["/private/var/local/bin/btctl", "probe"])
        self.assertTrue(probe["Disabled"])
        self.assertFalse(probe["RunAtLoad"])
        self.assertTrue(probe["LaunchOnlyOnce"])
        self.assertNotIn("KeepAlive", probe)
        self.assertEqual(radio.merge_launchd(merged), merged)

    def test_rejects_invalid_cache_and_conflicting_owner_job(self):
        for cache in ({}, {"LaunchDaemons": []}, {"LaunchDaemons": {"bad": "job"}},
                      {"LaunchDaemons": {radio.JOB_PATH: {"Label": "different"}}},
                      {"LaunchDaemons": {"other": dict(radio.JOB)}}):
            with self.subTest(cache=cache), self.assertRaises(ValueError):
                radio.merge_launchd(plistlib.dumps(cache))


if __name__ == "__main__":
    unittest.main()
