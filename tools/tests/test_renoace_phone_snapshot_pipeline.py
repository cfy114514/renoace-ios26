"""Exercise the real UI, wire codec and screenshot receiver with an offline CDC."""
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import renoace_phone_ui as ui


class SnapshotPort:
    """Only the physical port/clock are replaced; all host validation is production."""
    session = 0x123456789ABCDEF0
    last_seq = 100
    fault = None
    read_limit = 65536
    encoded = bytes(range(255)) * 23
    rgb = encoded
    width, height, encoding = 17, 115, "rgb"

    def __init__(self, *args, **kwargs):
        self.now = 0.0
        self.buffer = b""
        self.delivered = b""
        self.writes, self.batch_counts = [], []
        self.cursor = self.shot_requests = self.read_rounds = 0
        self.max_outstanding = self.outstanding = 0
        self.frame = 0
        self.fault_used = False

    def __enter__(self):
        return self

    def __exit__(self, *args):
        pass

    @property
    def in_waiting(self):
        return len(self.buffer)

    def reply(self, request, fields, *, session=None, seq=None, status="OK"):
        body = (f"SXNU1R {session if session is not None else self.session:016x} "
                f"{seq if seq is not None else request.seq:08x} {request.verb} {status} " +
                " ".join(f"{k}={v}" for k, v in fields.items())).encode()
        return body + f" {ui.control.crc32(body):08x}\n".encode()

    def write(self, wire):
        request = ui.control.parse_request(wire.lstrip(b"\n"))
        self.writes.append(request)
        if request.verb == "HELLO":
            fields = {"session": f"{self.session:016x}",
                      "last_seq": f"{self.last_seq:08x}", "control": 1}
        elif request.verb == "STATUS":
            fields = dict.fromkeys(("usb", "er", "rx", "rxo", "tx", "bp", "bo",
                                    "poll", "ev", "gen", "rej"), 0)
        elif request.verb == "SCREENSHOT":
            self.frame = request.seq
            fields = dict(state="ready", width=self.width, height=self.height,
                          bytes=len(self.rgb), encoded=len(self.encoded), frame=self.frame,
                          encoding=self.encoding, crc32=f"{ui.control.crc32(self.rgb):08x}")
            if self.fault == "frame_crc":
                fields["crc32"] = f"{ui.control.crc32(self.rgb) ^ 1:08x}"
            if self.fault == "metadata":
                fields["encoded"] = 0
        elif request.verb == "SHOTNEXT":
            self.shot_requests += 1
            self.outstanding += 1
            self.max_outstanding = max(self.max_outstanding, self.outstanding)
            if self.fault in ("slow_writes", "write_timeout"):
                self.now += 3 if self.fault == "slow_writes" else 11
            if self.shot_requests == 2 and self.fault in ("short_write", "write_error"):
                if self.fault == "write_error":
                    raise OSError("injected CDC write failure")
                return len(wire) - 1
            if self.fault == "backpressure" and self.shot_requests >= 2:
                # Failed enqueue leaves last_seq/cursor unchanged; later seqs are rejected.
                return len(wire)
            chunk = self.encoded[self.cursor:self.cursor + 768]
            fields = dict(state="data", frame=self.frame, offset=self.cursor, data=chunk.hex())
            self.cursor += len(chunk)
            if self.shot_requests == 2:
                if self.fault == "frame":
                    fields["frame"] += 1
                if self.fault == "offset":
                    fields["offset"] += 1
                if self.fault == "short_chunk":
                    fields["data"] = fields["data"][:-2]
                if self.fault == "long_chunk":
                    fields["data"] += "00"
                if self.fault == "bad_hex":
                    fields["data"] = "zz" + fields["data"][2:]
            if self.cursor == len(self.encoded) and self.fault == "short_tail":
                fields["data"] = fields["data"][:-2]
            if self.fault == "silence" or (
                    self.shot_requests == 2 and self.fault == "missing") or (
                    self.cursor == len(self.encoded) and self.fault == "missing_tail"):
                return len(wire)
        else:
            raise AssertionError("unexpected command " + request.verb)
        options = {}
        if request.verb == "SHOTNEXT" and self.shot_requests == 2:
            if self.fault == "old_session":
                options["session"] = self.session - 1
            if self.fault in ("wrong_seq", "duplicate_seq"):
                options["seq"] = request.seq + (1 if self.fault == "wrong_seq" else -1)
            if self.fault == "error_reply":
                fields, options["status"] = {"state": "noimage"}, "ERR"
        reply = self.reply(request, fields, **options)
        if request.verb == "SHOTNEXT":
            if self.shot_requests == 2 and self.fault == "ack_crc":
                reply = reply[:-9] + b"00000000\n"
            if self.cursor == len(self.encoded):
                if self.fault == "ack_crc_tail":
                    reply = reply[:-9] + b"00000000\n"
                if self.fault == "truncated_tail":
                    reply = reply[:-5]
                if self.fault == "extra_ack":
                    reply += reply
        self.buffer += reply
        return len(wire)

    def read(self, count):
        self.now += 0.001 if self.read_limit < 65536 else 0.05
        if self.shot_requests:
            self.read_rounds += 1
            if self.fault == "timeout":
                self.now += 11
            if self.fault == "overall_timeout":
                self.now += 481
            if self.fault == "reorder" and not self.fault_used and self.buffer:
                lines = self.buffer.splitlines(keepends=True)
                if len(lines) >= 2:
                    lines[:2] = reversed(lines[:2])
                    self.buffer = b"".join(lines)
                    self.fault_used = True
        count = min(count, self.read_limit)
        result, self.buffer = self.buffer[:count], self.buffer[count:]
        if self.shot_requests:
            self.delivered += result
            complete, _, self.delivered = self.delivered.rpartition(b"\n")
            acks = complete.count(b" SHOTNEXT ")
            self.batch_counts.append(acks)
            self.outstanding = max(0, self.outstanding - acks)
        return result


class SnapshotPipelineTests(unittest.TestCase):
    def run_snapshot(self, port_type=SnapshotPort, error=None):
        port = port_type()
        serial = types.ModuleType("serial")
        serial.Serial = lambda *args, **kwargs: port
        serial.tools = types.ModuleType("serial.tools")
        serial.tools.list_ports = types.SimpleNamespace(comports=lambda: [
            types.SimpleNamespace(vid=0x1209, pid=0x316D, device="OFFLINE-FAKE")])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "local-device").mkdir()
            scripts = root / "references/community-pclm10/scripts"
            scripts.mkdir(parents=True)
            shutil.copyfile(ROOT / "references/community-pclm10/scripts/screenshot-xnu-usb.py",
                            scripts / "screenshot-xnu-usb.py")
            with patch.object(ui, "ROOT", root), \
                    patch.object(ui.time, "monotonic", lambda: port.now), \
                    patch.dict(sys.modules, {"serial": serial, "serial.tools": serial.tools}), \
                    patch.object(sys, "argv", ["renoace_phone_ui.py", "snapshot", "--observe", "0"]), \
                    patch("builtins.print"):
                if error is None:
                    ui.main()
                else:
                    with self.assertRaisesRegex((ui.control.ControlError, OSError), error):
                        ui.main()
            output, = (root / "local-device").iterdir()
            report = json.loads((output / "result.json").read_text())
            if error is not None:
                self.assertFalse((output / "phone.png").exists())
                self.assertNotIn("screenshot", report)
                self.assertIn("error", report)
            else:
                png = (output / "phone.png").read_bytes()
                self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
                self.assertEqual(report["screenshot"]["rgb_sha256"],
                                 hashlib.sha256(port.rgb).hexdigest())
                self.assertEqual(report["screenshot"]["png_sha256"],
                                 hashlib.sha256(png).hexdigest())
            self.assertEqual([r.verb for r in port.writes[:4]],
                             ["HELLO", "STATUS", "STATUS", "SCREENSHOT"])
            self.assertTrue(all(r.verb == "SHOTNEXT" for r in port.writes[4:]))
            self.assertEqual(len({r.seq for r in port.writes}), len(port.writes))
            self.assertLessEqual(port.max_outstanding, 4)
            return port, report

    def test_coalesced_four_acks_and_short_final_chunk(self):
        port, _ = self.run_snapshot()
        self.assertEqual(port.max_outstanding, 4)
        self.assertIn(4, port.batch_counts)
        self.assertEqual(port.shot_requests, (len(port.encoded) + 767) // 768)
        self.assertEqual(port.read_rounds, 2)

    def test_small_and_exact_chunk_boundaries_do_not_send_extra_requests(self):
        for size in (3, 768, 771, 1536, 2304, 3072, 3840):
            with self.subTest(size=size):
                payload = b"\x11\x22\x33" * (size // 3)
                port, _ = self.run_snapshot(type("BoundaryPort", (SnapshotPort,), {
                    "rgb": payload, "encoded": payload, "width": 1, "height": size // 3}))
                self.assertEqual(port.shot_requests, (size + 767) // 768)

    def test_fragmented_read_uses_production_reply_extractor(self):
        port, _ = self.run_snapshot(type("FragmentPort", (SnapshotPort,), {"read_limit": 37}))
        self.assertGreater(port.read_rounds, 200)

    def test_all_failure_paths_abort_without_png_or_command_retry(self):
        cases = {
            "missing": "transaction mismatch", "missing_tail": "timed out",
            "silence": "timed out", "truncated_tail": "timed out",
            "reorder": "transaction mismatch", "wrong_seq": "transaction mismatch",
            "duplicate_seq": "transaction mismatch", "old_session": "transaction mismatch",
            "ack_crc": "transaction mismatch", "ack_crc_tail": "timed out",
            "frame_crc": "frame CRC mismatch",
            "frame": "snapshot chunk", "offset": "snapshot chunk",
            "short_chunk": "chunk size mismatch", "long_chunk": "chunk size mismatch",
            "short_tail": "chunk size mismatch", "bad_hex": "chunk missing or malformed",
            "error_reply": "transaction mismatch", "short_write": "partial SHOTNEXT write",
            "write_error": "injected CDC write failure", "timeout": "timed out",
            "slow_writes": "timed out", "write_timeout": "timed out",
            "overall_timeout": "timed out", "backpressure": "timed out",
            "extra_ack": "unsolicited snapshot", "metadata": "metadata outside bounds",
        }
        for fault, error in cases.items():
            with self.subTest(fault=fault):
                port, _ = self.run_snapshot(type("FaultPort", (SnapshotPort,), {"fault": fault}),
                                            error)
                if fault == "metadata":
                    self.assertEqual(port.shot_requests, 0)
                if fault in ("short_write", "write_error"):
                    self.assertEqual(port.shot_requests, 2)
                if fault == "write_timeout":
                    self.assertEqual(port.shot_requests, 1)
                if fault == "slow_writes":
                    self.assertEqual(port.shot_requests, 4)

    def test_sequence_exhaustion_does_not_wrap(self):
        port, _ = self.run_snapshot(
            type("ExhaustPort", (SnapshotPort,), {"last_seq": 0xFFFFFFFB}),
            "sequence is outside")
        self.assertEqual(port.writes[-1].seq, 0xFFFFFFFF)

    def test_six_mib_rle_runs_through_full_production_decoder(self):
        # 1,572,864 RLE runs expand to the actual 1080x2400 panel dimensions.
        encoded = b"\x02\x12\x34\x56" * 1019136 + b"\x01\xab\xcd\xef" * 553728
        rgb = b"\x12\x34\x56" * 2038272 + b"\xab\xcd\xef" * 553728
        port, report = self.run_snapshot(type("LargeRlePort", (SnapshotPort,), {
            "encoded": encoded, "rgb": rgb, "width": 1080, "height": 2400, "encoding": "rle"}))
        self.assertEqual(port.shot_requests, 8192)
        self.assertEqual(port.read_rounds, 2048)
        self.assertEqual(report["screenshot"]["encoded_bytes"], 6 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
