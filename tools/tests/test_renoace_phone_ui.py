"""Offline checks for the continuous desktop gesture and its captured evidence."""
from contextlib import nullcontext
from copy import deepcopy
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import renoace_phone_ui as ui

spec = importlib.util.spec_from_file_location(
    "analyze_continuous", ROOT / "out/community-pclm10/agent-performance-analysis/analyze_continuous.py")
analysis = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analysis)


class FakeClock:
    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def drain(self, seconds):
        if seconds < 0:
            raise AssertionError("negative delay")
        self.now += seconds


class ContinuousDragTests(unittest.TestCase):
    def run_gesture(self, ack_seconds):
        clock = FakeClock()
        events = []

        def touch(down, x, y):
            events.append((clock.now, down, x, y))
            clock.now += ack_seconds

        with patch.object(ui.time, "monotonic", clock.monotonic):
            ui.continuous_desktop_drag(touch, clock.drain)
        return events

    def test_continuous_path_is_bounded_and_reverses_without_releases(self):
        events = self.run_gesture(0.002)
        self.assertEqual(events[0], (0.0, 1, 880, 1300))
        self.assertTrue(all(e[1] == 1 for e in events[:-1]))
        self.assertEqual(events[-1][1:], (0, *events[-2][2:]))
        self.assertGreaterEqual(events[-1][0], 30.0)
        self.assertLess(events[-1][0], 30.003)
        self.assertTrue(all(200 <= e[2] <= 880 and e[3] == 1300 for e in events))
        # Every one-second leg reaches the opposite side, with no 0.3s pause.
        for second in range(1, 30):
            near = min(events, key=lambda e: abs(e[0] - second))
            self.assertLessEqual(abs(near[2] - (200 if second % 2 else 880)), 35)
        gaps = [b[0] - a[0] for a, b in zip(events, events[1:])]
        self.assertLessEqual(max(gaps), 1 / 60 + 1e-9)
        self.assertGreater(len(events), 1790)

    def test_slow_ack_skips_slots_and_does_not_extend_each_leg(self):
        events = self.run_gesture(0.23)
        self.assertLessEqual(len(events), 132)
        self.assertGreaterEqual(events[-1][0], 30.0)
        self.assertLess(events[-1][0], 30.24)
        self.assertTrue(all(b[0] - a[0] >= 0.23 - 1e-9
                            for a, b in zip(events, events[1:])))

    def test_ack_just_past_deadline_does_not_add_another_frame_wait(self):
        events = self.run_gesture(0.017)
        self.assertAlmostEqual(events[1][0], 0.017)
        self.assertAlmostEqual(events[2][0], 0.034)
        self.assertGreater(len(events), 1750)

    def test_pipeline_late_write_keeps_due_move_and_acknowledges_release(self):
        clock = FakeClock()

        class SlowPort:
            timeout, write_timeout = .005, 3
            replies = b""

            @property
            def in_waiting(self):
                return len(self.replies)

            def write(self, wire):
                words = wire.strip().split()
                body = b" ".join((b"SXNU1R", words[1], words[2], b"TOUCH",
                                  b"OK", b"state=queued"))
                self.replies += body + f" {ui.control.crc32(body):08x}\n".encode()
                clock.now += .023
                return len(wire)

            def read(self, count):
                clock.now += .00002
                data, self.replies = self.replies[:count], self.replies[count:]
                return data

        port, report = SlowPort(), {"events": []}
        with patch.object(ui.time, "monotonic", clock.monotonic), \
                patch.object(ui.time, "sleep", clock.drain):
            sequence = ui.pipeline_desktop_drag(
                port, io.BytesIO(), report, 0x123456789abcdef0, 100, 0)
        events, state = report["events"], report["pipeline_input"]
        self.assertGreater(len(events), 1250)
        self.assertLess(events[1]["host_send_start_elapsed"] -
                        events[0]["host_send_return_elapsed"], .001)
        self.assertTrue(all(event["host_send_start_elapsed"] < 30 for event in events[:-1]))
        self.assertEqual(sequence, 100 + len(events))
        self.assertEqual(state["release"]["state"], "queued")
        self.assertEqual(state["pending_at_exit"], [])
        self.assertEqual(state["errors"], [])
        self.assertEqual(events[-1]["touch"], [0, *events[-2]["touch"][1:]])
        self.assertEqual((port.timeout, port.write_timeout), (.005, 3))

    def test_windows_timer_is_paired_on_success_and_interrupt(self):
        for interrupted in (False, True):
            with self.subTest(interrupted=interrupted):
                winmm = types.SimpleNamespace(timeBeginPeriod=Mock(return_value=0),
                                              timeEndPeriod=Mock(return_value=0))
                with patch.object(ui.sys, "platform", "win32"), \
                        patch("ctypes.WinDLL", return_value=winmm, create=True):
                    try:
                        with ui.desktop_drag_timer() as timer:
                            self.assertEqual(timer["begin_result"], 0)
                            winmm.timeEndPeriod.assert_not_called()
                            if interrupted:
                                raise KeyboardInterrupt
                    except KeyboardInterrupt:
                        self.assertTrue(interrupted)
                winmm.timeBeginPeriod.assert_called_once_with(1)
                winmm.timeEndPeriod.assert_called_once_with(1)
                self.assertEqual(timer["end_result"], 0)

    def test_timer_failure_prevents_gesture_and_does_not_unbalance_period(self):
        winmm = types.SimpleNamespace(timeBeginPeriod=Mock(return_value=97),
                                      timeEndPeriod=Mock(return_value=0))
        with patch.object(ui.sys, "platform", "win32"), \
                patch("ctypes.WinDLL", return_value=winmm, create=True):
            with self.assertRaisesRegex(RuntimeError, "timeBeginPeriod.*97"):
                with ui.desktop_drag_timer():
                    self.fail("gesture must not run after a rejected timer request")
        winmm.timeEndPeriod.assert_not_called()

    def test_down_and_move_failures_still_attempt_release(self):
        for fail_at in (1, 3):
            with self.subTest(fail_at=fail_at):
                clock, events = FakeClock(), []

                def touch(down, x, y):
                    events.append((down, x, y))
                    if len(events) == fail_at:
                        raise RuntimeError("missing ACK")

                with patch.object(ui.time, "monotonic", clock.monotonic):
                    with self.assertRaisesRegex(RuntimeError, "missing ACK"):
                        ui.continuous_desktop_drag(touch, clock.drain)
                self.assertEqual(events[-1], (0, *events[-2][1:]))

    def test_main_captures_host_times_offsets_and_ack_without_hardware(self):
        clock = FakeClock()
        ports = []

        class FakePort:
            in_waiting = 4096

            def __init__(self, *args, **kwargs):
                self.pending = b""
                self.writes = []
                self.timeout = kwargs["timeout"]
                self.sequence = 0
                ports.append(self)

            def __enter__(self):
                return self

            def __exit__(self, *args):
                pass

            def write(self, data):
                if self.pending:
                    raise AssertionError("next request sent before previous ACK was read")
                self.writes.append(data)
                body, crc = data.strip().rsplit(b" ", 1)
                if ui.control.crc32(body) != int(crc, 16):
                    raise AssertionError("bad request CRC")
                words = data.strip().split()
                session, seq, verb = words[1:4]
                if verb == b"HELLO":
                    session, seq = b"123456789abcdef0", b"00000000"
                    fields = b"session=123456789abcdef0 last_seq=00000000 control=1"
                else:
                    self.sequence += 1
                    if session != b"123456789abcdef0" or int(seq, 16) != self.sequence:
                        raise AssertionError("session/sequence changed or skipped")
                    if verb in (b"TOUCH", b"HOME"):
                        fields = b"state=queued"
                    elif verb == b"STATUS":
                        fields = b"usb=1 er=0 rx=0 rxo=0 tx=0 bp=0 bo=0 poll=0 ev=0 gen=0 rej=0"
                    else:
                        raise AssertionError("unexpected request: " + verb.decode())
                body = b" ".join((b"SXNU1R", session, seq, verb, b"OK", fields))
                self.pending = body + f" {ui.control.crc32(body):08x}\n".encode()
                return len(data)

            def read(self, count):
                clock.now += self.timeout
                data, self.pending = self.pending, b""
                return data

        # Only the clock, timer and physical port are replaced; use the real wire
        # encoder, ReplyExtractor, HELLO validation, main dispatch and capture.
        serial = types.ModuleType("serial")
        serial.Serial = FakePort
        tools = types.ModuleType("serial.tools")
        tools.list_ports = types.SimpleNamespace(comports=lambda: [
            types.SimpleNamespace(vid=0x1209, pid=0x316d, device="OFFLINE-FAKE")])
        serial.tools = tools
        for action in ("home", "desktop-drag", "desktop", "tap", "swipe"):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as directory:
                clock.now = 0
                root = Path(directory)
                (root / "local-device").mkdir()
                with patch.object(ui, "ROOT", root), \
                        patch.object(ui.time, "monotonic", clock.monotonic), \
                        patch.object(ui, "desktop_drag_timer",
                                     return_value=nullcontext({"api": "mock"})) as timer, \
                        patch.dict(sys.modules, {"serial": serial, "serial.tools": tools}), \
                        patch.object(sys, "argv", ["renoace_phone_ui.py", action,
                                     *(["100", "200", "300", "400"] if action in ("tap", "swipe") else []),
                                     "--observe", "0"]), \
                        patch("builtins.print"):
                    ui.main()
                output, = (root / "local-device").iterdir()
                report = json.loads((output / "result.json").read_text())
                console = (output / "console.bin").read_bytes()
                events = report["events"]
                navigation = report["navigation_events"]
                all_events = navigation + events
                self.assertEqual(report["action"], action)
                expected_drain = 20 if action in ("desktop", "desktop-drag") else 1
                self.assertEqual(report["serial_initial_drain_seconds"], expected_drain)
                self.assertGreaterEqual(all_events[0]["host_request_start_elapsed"], expected_drain)
                self.assertLess(all_events[0]["host_request_start_elapsed"], expected_drain + 1)
                self.assertNotIn("error", report)
                self.assertIs(report["ui_effect_verified"], False)
                waking = action in ("home", "desktop", "desktop-drag")
                home_wires = [wire for wire in ports[-1].writes if b" HOME " in wire]
                expected_home = [b"\n" + ui.encode_input("HOME", (down,), 0x123456789abcdef0, seq)
                                 for down, seq in ((1, 2), (0, 3))] if waking else []
                self.assertEqual(home_wires, expected_home)
                first_touch_seq = 4 if waking else 2
                self.assertEqual([e["ack_sequence"] for e in all_events],
                                 list(range(first_touch_seq, first_touch_seq + len(all_events))))
                if waking:
                    self.assertEqual(report["home_wake"]["release_state"], "queued")
                    self.assertFalse(report["home_wake"]["physical_release_verified"])
                    self.assertEqual([wire.strip().split()[3] for wire in ports[-1].writes[:5]],
                                     [b"HELLO", b"STATUS", b"HOME", b"HOME", b"TOUCH"])
                else:
                    self.assertNotIn("home_wake", report)
                if action in ("home", "desktop", "desktop-drag"):
                    self.assertEqual([e["touch"] for e in navigation],
                                     [[1, 540, 2390], [1, 540, 1900],
                                      [1, 540, 1400], [0, 540, 1400]])
                    for previous, current in zip(navigation, navigation[1:]):
                        self.assertEqual(current["host_request_start_elapsed"],
                                         previous["host_return_elapsed"])
                    if action != "home":
                        self.assertGreaterEqual(report["gesture_start_elapsed"] -
                                                navigation[-1]["host_return_elapsed"], 2)
                        self.assertLessEqual(navigation[-1]["console_byte_offset"],
                                             report["gesture_start_console_offset"])
                else:
                    self.assertEqual(navigation, [])
                if action == "desktop-drag":
                    timer.assert_called_once_with()
                    self.assertEqual(report["serial_read_timeout_seconds"], 0.005)
                    self.assertEqual(report["gesture_plan"]["target_move_interval_seconds"], 1 / 60)
                    self.assertEqual(report["gesture_plan"]["duration_seconds"], 30)
                    self.assertGreater(len(events), 1500)
                    self.assertTrue(all(e["touch"][0] == 1 for e in events[:-1]))
                    self.assertEqual(events[-1]["touch"][0], 0)
                    self.assertAlmostEqual(events[-1]["host_ack_elapsed"] -
                                           events[0]["host_request_start_elapsed"], 30.01, delta=0.02)
                elif action == "desktop":
                    timer.assert_not_called()
                    self.assertNotIn("gesture_timer", report)
                    self.assertEqual(report["serial_read_timeout_seconds"], 0.05)
                    self.assertEqual(len(events), 216)
                    self.assertEqual(sum(e["touch"][0] == 0 for e in events), 12)
                elif action == "tap":
                    timer.assert_not_called()
                    self.assertEqual([e["touch"] for e in events],
                                     [[1, 100, 200], [0, 100, 200],
                                      [1, 300, 400], [0, 300, 400]])
                    self.assertGreaterEqual(events[2]["host_request_start_elapsed"] -
                                            events[1]["host_return_elapsed"], 0.5)
                elif action == "swipe":
                    timer.assert_not_called()
                    self.assertEqual(len(events), 18)
                    self.assertEqual(events[0]["touch"], [1, 100, 200])
                    self.assertEqual(events[-1]["touch"], [0, 300, 400])
                else:
                    timer.assert_not_called()
                    self.assertEqual(events, [])
                    self.assertNotIn("gesture_start_elapsed", report)
                for event in all_events:
                    self.assertLess(event["host_request_start_elapsed"], event["host_ack_elapsed"])
                    self.assertLessEqual(event["host_ack_elapsed"], event["host_return_elapsed"])
                    before, after = event["console_byte_offset_before"], event["console_byte_offset"]
                    self.assertTrue(0 <= before < after <= len(console))
                    self.assertIn(b"TOUCH OK state=", console[before:after])
                    self.assertEqual(event["ack"], {"state": "queued"})
                    reply = ui.control.validate_reply(ui.control.parse_reply(console[before:after]))
                    self.assertEqual((reply.session, reply.seq, reply.verb),
                                     (event["ack_session"], event["ack_sequence"], "TOUCH"))
                if action in ("desktop", "desktop-drag"):
                    self.assertEqual(events[0]["console_byte_offset_before"],
                                     report["gesture_start_console_offset"])
                if action == "desktop-drag":
                    self.assertEqual(events[-1]["console_byte_offset"],
                                     report["gesture_end_console_offset"])
                    self.check_analysis_navigation(root, output, report, console)

    def check_analysis_navigation(self, root, capture, report, console):
        """Feed a real main() capture to the analyzer; corrupt evidence must fail."""
        destination = root / "analysis"
        destination.mkdir()

        def analyze(data, raw):
            (capture / "result.json").write_text(json.dumps(data), encoding="utf-8")
            (capture / "console.bin").write_bytes(raw)
            with patch.object(analysis, "ROOT", root), \
                    patch.object(analysis, "HERE", destination), \
                    patch.object(sys, "argv", ["analyze_continuous.py", capture.name]), \
                    patch("builtins.print"):
                analysis.main()

        analyze(report, console)
        metrics_path, = destination.iterdir()
        metrics = json.loads(metrics_path.read_text())
        self.assertEqual(metrics["navigation"], {"events": 4, "included_in_held_window": False})
        self.assertEqual(metrics["host_input"]["events"], len(report["events"]))
        self.assertEqual(metrics["host_input"]["conservative_held_byte_range"],
                         [report["events"][0]["console_byte_offset"],
                          report["events"][-1]["console_byte_offset_before"]])
        self.assertEqual(len(metrics["host_input"]["per_second_requests"]), 30)
        self.assertEqual(sum(row["down_requests"] for row in metrics["host_input"]["per_second_requests"]),
                         len(report["events"]) - 1)

        # Older captures have neither navigation_events nor navigation TOUCHs.
        # Remove that byte span from this fixture and rebase measured offsets.
        legacy = deepcopy(report)
        navigation = legacy.pop("navigation_events")
        before, after = navigation[0]["console_byte_offset_before"], navigation[-1]["console_byte_offset"]
        for event in legacy["events"]:
            for key in ("console_byte_offset_before", "console_byte_offset"):
                event[key] -= after - before
        for key in ("gesture_start_console_offset", "gesture_end_console_offset"):
            legacy[key] -= after - before
        analyze(legacy, console[:before] + console[after:])
        legacy_metrics = json.loads(metrics_path.read_text())
        self.assertEqual(legacy_metrics["navigation"]["events"], 0)
        self.assertEqual(legacy_metrics["host_input"]["events"], len(report["events"]))
        self.assertEqual(legacy_metrics["host_input"]["per_second_requests"],
                         metrics["host_input"]["per_second_requests"])

        for group in ("navigation_events", "events"):
            for fault in ("crc", "session", "sequence", "byte_range"):
                with self.subTest(group=group, fault=fault):
                    bad, raw = deepcopy(report), bytearray(console)
                    event = bad[group][-1 if group == "navigation_events" else 0]
                    before, after = event["console_byte_offset_before"], event["console_byte_offset"]
                    if fault == "crc":
                        raw[after - 2] = ord("1") if raw[after - 2] != ord("1") else ord("0")
                    elif fault == "byte_range":
                        event["console_byte_offset_before"] += 1
                    else:
                        # Keep the modified ACK and JSON internally consistent:
                        # the analyzer must reject session changes/sequence gaps.
                        words = bytes(raw[before:after]).strip().split()
                        if fault == "session":
                            event["ack_session"] ^= 1
                            words[1] = f'{event["ack_session"]:016x}'.encode()
                        else:
                            event["ack_sequence"] += 1
                            words[2] = f'{event["ack_sequence"]:08x}'.encode()
                        body = b" ".join(words[:-1])
                        raw[before:after] = body + f" {ui.control.crc32(body):08x}\n".encode()
                    with self.assertRaises(AssertionError):
                        analyze(bad, raw)

        bad = deepcopy(report)
        bad["navigation_events"][-1]["host_return_elapsed"] = bad["gesture_start_elapsed"] + 0.1
        with self.assertRaises(AssertionError):
            analyze(bad, console)


if __name__ == "__main__":
    unittest.main()
