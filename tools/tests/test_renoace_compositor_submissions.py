import json
from pathlib import Path
import tempfile
import unittest

from tools.renoace_compositor_submissions import compare


class SubmissionEvidence(unittest.TestCase):
    def test_split_completion_and_missing_width_line(self):
        with tempfile.TemporaryDirectory() as tmp:
            first, second = (Path(tmp) / name for name in ("A", "B"))
            for folder in (first, second):
                folder.mkdir()
                (folder / "result.json").write_text(json.dumps({"hello": {"session": 1}}))
            summary = (b"|backboardd| GPU318: fence=7 ibs=1 words=8 parsed=8 mapped=1 full=1 "
                       b"blits=1 row-u/b/up/down=0/0/1/0 draw=0\n")
            width = b"|backboardd| GPU318W: fence=7 width=1125 ib-mask=1 u/b/up/down=0/0/1/0\n"
            done = b"GPU258: fence=7 kind=2 ahead=0 ibs=1 dwords=8 queue-valid=1 queue-us=0 gpu-us=9 host=21 epoch=0 enq=2\n"
            (first / "console.bin").write_bytes(summary)
            (second / "console.bin").write_bytes(done)
            self.assertIsNone(compare([first, second])["matched_full_top_level"][0]["upload_rows_1125"])
            (first / "console.bin").write_bytes(summary + width)
            unpaired, = compare([first])["full_top_level_without_unique_timing"]
            self.assertEqual(unpaired["upload_rows_1125"], 1)
            self.assertNotIn("gpu_us", unpaired)
            row, = compare([first, second])["matched_full_top_level"]
            self.assertEqual((row["gpu_us"], row["upload_rows_1125"], row["buffer_rows_16384"]), (9, 1, 0))
            (second / "console.bin").write_bytes(done + done)
            self.assertFalse(compare([first, second])["matched_full_top_level"])
            (second / "result.json").write_text(json.dumps({"hello": {"session": 2}}))
            with self.assertRaises(ValueError):
                compare([first, second])
