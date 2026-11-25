#!/usr/bin/env python3
"""Operate only the PCLM10 phone's opt-in USB HID endpoint and capture phone evidence."""
import argparse
from collections import deque
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "out/tools/community-fat32"),
               str(ROOT / "references/community-pclm10/scripts")]
import xnu_usb_control as control

INPUT_VERBS = ("TOUCH", "HOME")
CONTINUOUS_MOVE_INTERVAL = 1 / 60
# Span multiple ten-second compositor telemetry windows with one held gesture.
CONTINUOUS_DRAG_SECONDS = 30
if "TOUCH" not in control.VERBS:
    control.VERBS += INPUT_VERBS
    original_validate = control.validate_reply

    def validate_reply(reply):
        if reply.verb in INPUT_VERBS:
            if reply.status not in ("OK", "ERR") or set(reply.fields) != {"state"}:
                raise control.ControlError("invalid phone input acknowledgment")
            return reply
        return original_validate(reply)

    control.validate_reply = validate_reply


def encode_input(verb, values, session, sequence):
    if verb not in INPUT_VERBS:
        raise ValueError("only TOUCH and HOME are phone input commands")
    bounds = (1, 1079, 2399) if verb == "TOUCH" else (1,)
    if len(values) != len(bounds) or any(type(v) is not int or not 0 <= v <= limit
                                       for v, limit in zip(values, bounds)):
        raise ValueError("phone input outside physical panel or button bounds")
    # Reuse the upstream session/sequence checks, then add the bounded payload.
    body = control.encode_request(verb, session, sequence).rsplit(b" ", 1)[0]
    payload = (f"{values[0]},{values[1]:04},{values[2]:04}" if verb == "TOUCH"
               else str(values[0])).encode("ascii")
    body += b" " + payload
    frame = body + f" {control.crc32(body):08x}\n".encode("ascii")
    assert len(frame) <= control.FRAME_BYTES
    return frame


@contextmanager
def desktop_drag_timer():
    """Pair the Windows timer request over only the continuous gesture."""
    if sys.platform != "win32":
        yield {"api": "none", "reason": "non-Windows"}
        return
    import ctypes
    winmm = ctypes.WinDLL("winmm")
    for function in (winmm.timeBeginPeriod, winmm.timeEndPeriod):
        function.argtypes = [ctypes.c_uint]
        function.restype = ctypes.c_uint
    timer = {"api": "timeBeginPeriod", "requested_ms": 1,
             "begin_result": winmm.timeBeginPeriod(1)}
    if timer["begin_result"] != 0:
        raise RuntimeError(f"timeBeginPeriod(1) failed: {timer['begin_result']}")
    try:
        yield timer
    finally:
        timer["end_result"] = winmm.timeEndPeriod(1)
        if timer["end_result"] != 0:
            raise RuntimeError(f"timeEndPeriod(1) failed: {timer['end_result']}")


def continuous_desktop_drag(touch, drain):
    """Hold across telemetry windows, following one-second legs between safe endpoints."""
    began = time.monotonic()
    deadline = began + CONTINUOUS_DRAG_SECONDS
    interval = CONTINUOUS_MOVE_INTERVAL
    next_move = began + interval
    x, y = 880, 1300
    try:
        touch(1, x, y)
        while time.monotonic() < deadline:
            drain(max(0, min(next_move, deadline) - time.monotonic()))
            elapsed = time.monotonic() - began
            if elapsed >= CONTINUOUS_DRAG_SECONDS:
                break
            phase = elapsed % 2.0
            x = round(880 - 680 * (1 - abs(1 - phase)))
            touch(1, x, y)
            # Advance the existing deadline; a late ACK permits one fresh move immediately.
            next_move = max(next_move + interval, time.monotonic())
    finally:
        # A lost down/move ACK can still mean the phone applied it.
        touch(0, x, y)


def pipeline_desktop_drag(port, capture, report, session, sequence, started):
    """One bounded, opt-in gesture; reserve the fourth slot for an unretried release."""
    report["input_mode"] = "pipeline71"
    reads = report.setdefault("capture_reads", [])
    info = report["pipeline_input"] = {
        "schema": "touch-pipeline71-v1", "window_limit": 4, "move_window_limit": 3,
        "request_timeout_seconds": 1.0, "write_timeout_seconds": 0.25,
        "pending_peak": 0, "backpressure_polls": 0, "out_of_order_replies": 0,
        "errors": [], "ignored_replies": [],
        "release": {"state": "unconfirmed", "physical_release_verified": False,
                    "fallback": "kernel input expires after 2 seconds"}}
    pending = {}
    buffer = bytearray()
    buffer_offset = capture.tell()
    old_timeout, old_write_timeout = port.timeout, port.write_timeout
    x, y = 880, 1300
    attempted_down = False

    def problem(message, **where):
        info["errors"].append({"error": message, "elapsed": time.monotonic() - started, **where})
        return control.ControlError(message)

    def submit(down):
        nonlocal sequence, attempted_down
        # Even a partial/exceptional write may have executed: consume its seq forever.
        if down and sequence >= 0xfffffffe:
            raise problem("sequence space must retain one release slot")
        sequence += 1
        wire = b"\n" + encode_input("TOUCH", (down, x, y), session, sequence)
        event = {"touch": [down, x, y], "request_session": session,
                 "request_sequence": sequence, "request_verb": "TOUCH",
                 "request_frame_ascii": wire.decode("ascii"),
                 "host_request_start_elapsed": time.monotonic() - started,
                 "console_byte_offset_before": capture.tell(), "write_expected_bytes": len(wire)}
        report["events"].append(event)
        pending[sequence] = event
        info["pending_peak"] = max(info["pending_peak"], len(pending))
        if down:
            attempted_down = True
        else:
            info["release"]["request_sequence"] = sequence
        event["host_send_start_elapsed"] = time.monotonic() - started
        try:
            event["write_bytes"] = port.write(wire)
        except BaseException as error:
            event.update(error=str(error), host_send_error_elapsed=time.monotonic() - started)
            raise
        event.update(host_send_return_elapsed=time.monotonic() - started,
                     console_byte_offset_after_send=capture.tell(), pending_after_send=len(pending))
        if event["write_bytes"] != len(wire):
            event["error"] = "partial command write; no automatic retry"
            raise problem(event["error"], sequence=sequence)
        return event

    def pump(wake, *, cleanup=False):
        nonlocal buffer_offset
        before = time.monotonic() - started
        offset = capture.tell()
        data = port.read(max(1, min(65536, port.in_waiting)))
        observed = time.monotonic() - started
        capture.write(data)
        capture.flush()
        if data:
            reads.append({"byte_start": offset, "byte_end": capture.tell(),
                          "host_read_start_elapsed": before, "host_read_return_elapsed": observed})
        buffer.extend(data)
        error = None
        while buffer:
            at = buffer.find(control.ReplyExtractor.MAGIC)
            if at < 0:
                discard = max(0, len(buffer) - len(control.ReplyExtractor.MAGIC) + 1)
                del buffer[:discard]
                buffer_offset += discard
                break
            if at:
                del buffer[:at]
                buffer_offset += at
            end = buffer.find(b"\n")
            if end < 0 and len(buffer) < control.REPLY_BYTES:
                break
            size = end + 1 if end >= 0 else len(buffer)
            raw = bytes(buffer[:size])
            where = {"byte_start": buffer_offset, "byte_end": buffer_offset + size}
            del buffer[:size]
            buffer_offset += size
            try:
                reply = control.validate_reply(control.parse_reply(raw))
            except control.ControlError as invalid:
                error = problem(str(invalid), **where)
                continue
            where.update(session=reply.session, sequence=reply.seq, verb=reply.verb)
            if reply.session != session:
                info["ignored_replies"].append({"reason": "other session", **where})
                continue
            event = pending.get(reply.seq)
            if event is None or reply.verb != event["request_verb"]:
                error = problem("unknown/duplicate current-session reply or verb mismatch", **where)
                continue
            if reply.seq != next(iter(pending)):
                info["out_of_order_replies"] += 1
            # Record observation separately, including rejected or late replies.
            event.update(host_ack_observed_elapsed=observed,
                         reply_status=reply.status, reply_fields=reply.fields,
                         ack_console_byte_start=where["byte_start"],
                         ack_console_byte_end=where["byte_end"],
                         console_byte_offset=capture.tell())
            late = observed >= event["host_send_start_elapsed"] + 1.0
            if late or reply.status != "OK" or reply.fields != {"state": "queued"}:
                event["error"] = "late ACK" if late else "TOUCH rejected or state is not queued"
                error = problem(event["error"], **where)
            else:
                event.update(ack=reply.fields, ack_session=reply.session, ack_sequence=reply.seq)
            event["host_reply_completion_elapsed"] = time.monotonic() - started
            del pending[reply.seq]
        if not data:
            time.sleep(min(0.005, max(0, wake - time.monotonic())))
        if not cleanup:
            if error:
                raise error
            for seq, event in pending.items():
                if time.monotonic() - started >= event["host_send_start_elapsed"] + 1.0:
                    event["error"] = "TOUCH timed out; no automatic retry"
                    raise problem(event["error"], sequence=seq)

    try:
        port.write_timeout = 0.25
        # pySerial timeout setters reconfigure Windows CDC; never do that in the pump.
        port.timeout = 0
        began = time.monotonic()
        deadline, next_move = began + CONTINUOUS_DRAG_SECONDS, began + CONTINUOUS_MOVE_INTERVAL
        submit(1)
        while time.monotonic() < deadline:
            now = time.monotonic()
            wake = min(deadline, next_move if next_move > now else
                       now + (0.005 if len(pending) >= 3 else 0))
            if pending:
                wake = min(wake, started + min(e["host_send_start_elapsed"] + 1.0
                                               for e in pending.values()))
            pump(wake)
            now = time.monotonic()
            if now >= deadline:
                break
            if now >= next_move:
                if len(pending) >= 3:
                    info["backpressure_polls"] += 1
                    continue
                phase = (now - began) % 2.0
                x = round(880 - 680 * (1 - abs(1 - phase)))
                submit(1)
                # Advance the deadline; a late write permits one fresh move immediately.
                next_move = max(next_move + CONTINUOUS_MOVE_INTERVAL, time.monotonic())
    except BaseException as error:
        info["failure"] = str(error) or type(error).__name__
        raise
    finally:
        active_error = sys.exc_info()[0]
        release_error = None
        try:
            if attempted_down:
                x, y = report["events"][-1]["touch"][1:]
                release = submit(0)
                until = started + release["host_send_start_elapsed"] + 1.0
                while pending and time.monotonic() < until:
                    pump(min(until, time.monotonic() + 0.005), cleanup=True)
                if "ack" in release:
                    info["release"]["state"] = "queued"
                else:
                    raise problem("release unconfirmed; kernel expiry remains last fallback")
                if pending:
                    raise problem("uncompleted requests at pipeline shutdown")
        except BaseException as error:
            release_error = error
            info["release"]["error"] = str(error) or type(error).__name__
        finally:
            for event in pending.values():
                event.setdefault("error", "unconfirmed at pipeline shutdown")
                event["host_abandoned_elapsed"] = time.monotonic() - started
            info["pending_at_exit"] = list(pending)
            port.timeout, port.write_timeout = old_timeout, old_write_timeout
        if active_error is None and (release_error or info["errors"]):
            raise release_error or control.ControlError(info["errors"][0]["error"])
    return sequence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("snapshot", "home", "tap", "swipe", "desktop",
                                          "desktop-drag"))
    parser.add_argument("coordinates", type=int, nargs="*")
    parser.add_argument("--screenshot", action="store_true")
    parser.add_argument("--observe", type=int, default=8)
    parser.add_argument("--pipeline-input", action="store_true",
                        help="opt in to bounded asynchronous TOUCH for desktop-drag only")
    args = parser.parse_args()
    if args.pipeline_input and args.action != "desktop-drag":
        parser.error("--pipeline-input is only valid for desktop-drag")
    if not 0 <= args.observe <= 60:
        parser.error("observation must be 0..60 seconds")
    expected = {"snapshot": 0, "home": 0, "tap": 2, "swipe": 4, "desktop": 0,
                "desktop-drag": 0}
    if (args.action == "tap" and (not args.coordinates or len(args.coordinates) % 2)) or \
            (args.action != "tap" and len(args.coordinates) != expected[args.action]):
        parser.error("wrong coordinate count")
    for i in range(0, len(args.coordinates), 2):
        encode_input("TOUCH", (0, *args.coordinates[i:i+2]), 1, 1)
    import serial
    from serial.tools import list_ports
    ports = [p for p in list_ports.comports() if (p.vid, p.pid) == (0x1209, 0x316d)]
    if len(ports) != 1:
        raise RuntimeError("expected exactly one PCLM10 XNU CDC device")
    output = ROOT / "local-device" / (
        "phone-ui-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"))
    output.mkdir()
    report = {"action": args.action, "coordinates": args.coordinates,
              "ui_effect_verified": False, "rebooted": False,
              "navigation_events": [], "events": []}
    if args.pipeline_input:
        report.update(input_mode="pipeline71", capture_reads=[])
    read_timeout = 0.005 if args.action == "desktop-drag" else 0.05
    report["serial_read_timeout_seconds"] = read_timeout
    report["serial_initial_drain_seconds"] = 20 if args.action in ("desktop", "desktop-drag") else 1
    print("PHONE_UI_EVIDENCE", output.relative_to(ROOT), flush=True)
    extractor = control.ReplyExtractor()
    session = sequence = 0
    started = time.monotonic()
    with (output / "console.bin").open("xb") as capture, serial.Serial(
            ports[0].device, 115200, timeout=read_timeout, write_timeout=3) as port:
        def read():
            if args.pipeline_input:
                before, offset = time.monotonic() - started, capture.tell()
            data = port.read(max(1, min(65536, port.in_waiting)))
            if args.pipeline_input:
                observed = time.monotonic() - started
            capture.write(data)
            capture.flush()
            if args.pipeline_input and data:
                report["capture_reads"].append({
                    "byte_start": offset, "byte_end": capture.tell(),
                    "host_read_start_elapsed": before, "host_read_return_elapsed": observed})
            return extractor.feed(data)

        def drain(seconds):
            until = time.monotonic() + seconds
            while time.monotonic() < until:
                read()

        def request(verb, values=(), timeout=10):
            nonlocal sequence
            sid = session if verb != "HELLO" else 0
            if verb != "HELLO":
                sequence += 1
            seq = sequence if sid else 0
            frame = (encode_input(verb, values, sid, seq) if verb in INPUT_VERBS
                     else control.encode_request(verb, sid, seq))
            if port.write(b"\n" + frame) != len(frame) + 1:
                raise RuntimeError("partial command write; input will expire")
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                for reply in read():
                    if reply.verb == verb and (verb == "HELLO" or
                            (reply.session, reply.seq) == (sid, seq)):
                        if reply.status != "OK":
                            raise RuntimeError(f"{verb} rejected: {reply.fields}")
                        return reply
            raise RuntimeError(verb + " timed out; no automatic retry")

        def touch(down, x, y, *, navigation=False):
            event = {"host_request_start_elapsed": time.monotonic() - started,
                     "console_byte_offset_before": capture.tell(), "touch": [down, x, y]}
            report["navigation_events" if navigation else "events"].append(event)
            try:
                reply = request("TOUCH", (down, x, y))
                event.update(host_ack_elapsed=time.monotonic() - started,
                             ack=reply.fields, ack_session=reply.session, ack_sequence=reply.seq)
            except BaseException as error:
                event["error"] = str(error)
                raise
            finally:
                returned = time.monotonic() - started
                event.update(elapsed=round(returned, 3), host_return_elapsed=returned,
                             console_byte_offset=capture.tell())

        def home():
            if sequence >= 0xfffffffe:
                raise control.ControlError("HOME sequence space must retain one release slot")
            wake = report["home_wake"] = {
                "session": session, "press_sequence": sequence + 1,
                "release_state": "unconfirmed", "physical_release_verified": False}
            press_failed = False
            try:
                wake["press_ack"] = request("HOME", (1,)).fields
                if wake["press_ack"] != {"state": "queued"}:
                    raise control.ControlError("HOME press state is not queued")
            except BaseException as error:
                press_failed = True
                wake["press_error"] = str(error) or type(error).__name__
                raise
            finally:
                try:
                    wake["release_sequence"] = sequence + 1
                    wake["release_ack"] = request("HOME", (0,)).fields
                    if wake["release_ack"] != {"state": "queued"}:
                        raise control.ControlError("HOME release state is not queued")
                    wake["release_state"] = "queued"
                except BaseException as error:
                    wake["release_error"] = str(error) or type(error).__name__
                    if not press_failed:
                        raise
            # SweetHID latches FromEdgeTip at contact start; bottom edge is y > 2351.
            touch(1, 540, 2390, navigation=True)
            touch(1, 540, 1900, navigation=True)
            touch(1, 540, 1400, navigation=True)
            touch(0, 540, 1400, navigation=True)
            drain(2)

        def swipe(x0, y0, x1, y1, *, navigation=False):
            touch(1, x0, y0, navigation=navigation)
            for i in range(1, 17):
                drain(0.015)
                touch(1, round(x0 + (x1-x0)*i/16), round(y0 + (y1-y0)*i/16),
                      navigation=navigation)
            touch(0, x1, y1, navigation=navigation)

        try:
            drain(report["serial_initial_drain_seconds"])
            # Reopening CDC can rotate its session; only read-only HELLO is retried.
            for attempt in range(3):
                try:
                    hello = request("HELLO", timeout=5)
                    break
                except RuntimeError:
                    if attempt == 2:
                        raise
            session, sequence = control._hello_fields(hello)
            report["hello"] = hello.fields
            report["status_before"] = request("STATUS").fields
            if args.action in ("home", "desktop", "desktop-drag"):
                home()
            if args.action == "tap":
                for i in range(0, len(args.coordinates), 2):
                    touch(1, *args.coordinates[i:i+2])
                    drain(0.08)
                    touch(0, *args.coordinates[i:i+2])
                    if i + 2 < len(args.coordinates):
                        drain(0.5)
            elif args.action == "swipe":
                swipe(*args.coordinates)
            elif args.action == "desktop":
                report["gesture_start_elapsed"] = time.monotonic() - started
                report["gesture_start_console_offset"] = capture.tell()
                # Identical opposing gestures provide a repeatable scene, not an FPS assertion.
                for unused in range(6):
                    swipe(880, 1300, 200, 1300)
                    drain(0.3)
                    swipe(200, 1300, 880, 1300)
                    drain(0.3)
                report["gesture_end_elapsed"] = time.monotonic() - started
                report["gesture_end_console_offset"] = capture.tell()
            elif args.action == "desktop-drag":
                with desktop_drag_timer() as timer:
                    report["gesture_timer"] = timer
                    report["gesture_start_elapsed"] = time.monotonic() - started
                    report["gesture_start_console_offset"] = capture.tell()
                    report["gesture_plan"] = {"duration_seconds": CONTINUOUS_DRAG_SECONDS, "leg_seconds": 1.0,
                                              "target_move_interval_seconds": CONTINUOUS_MOVE_INTERVAL,
                                              "pacing": "advance-deadline-v2",
                                              "endpoints": [[880, 1300], [200, 1300]]}
                    try:
                        if args.pipeline_input:
                            report["gesture_plan"]["pacing"] = "bounded-pipeline71-v1"
                            sequence = pipeline_desktop_drag(
                                port, capture, report, session, sequence, started)
                        else:
                            continuous_desktop_drag(touch, drain)
                    finally:
                        report["gesture_end_elapsed"] = time.monotonic() - started
                        report["gesture_end_console_offset"] = capture.tell()
            drain(args.observe)
            report["status_after"] = request("STATUS").fields
            if args.screenshot or args.action == "snapshot":
                spec = importlib.util.spec_from_file_location("phone_snapshot",
                    ROOT / "references/community-pclm10/scripts/screenshot-xnu-usb.py")
                snapshot = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(snapshot)
                first = request("SCREENSHOT", timeout=15)
                print("PHONE_SNAPSHOT_METADATA", json.dumps(first.fields), flush=True)
                deadline = time.monotonic() + 480

                def chunks():
                    nonlocal sequence
                    encoded = int(first.fields["encoded"])
                    remaining = (encoded + snapshot.MAX_CHUNK - 1) // snapshot.MAX_CHUNK
                    pending, ready = deque(), deque()
                    while remaining or pending or ready:
                        now = time.monotonic()
                        if now >= deadline or (pending and now >= pending[0][1]):
                            raise control.ControlError("SHOTNEXT timed out; no automatic retry")
                        # Bound both in-flight requests and buffered ACKs to four.
                        while remaining and len(pending) + len(ready) < 4:
                            now = time.monotonic()
                            if now >= deadline or (pending and now >= pending[0][1]):
                                raise control.ControlError("SHOTNEXT timed out; no automatic retry")
                            sequence += 1
                            frame = control.encode_request("SHOTNEXT", session, sequence)
                            expires = min(deadline, now + 10)
                            if port.write(b"\n" + frame) != len(frame) + 1:
                                raise control.ControlError("partial SHOTNEXT write; no automatic retry")
                            now = time.monotonic()
                            if now >= expires or (pending and now >= pending[0][1]):
                                raise control.ControlError("SHOTNEXT timed out; no automatic retry")
                            pending.append((sequence, expires))
                            remaining -= 1
                        if not ready:
                            for reply in read():
                                if not pending:
                                    raise control.ControlError("unsolicited snapshot acknowledgment")
                                seq, expires = pending.popleft()
                                if time.monotonic() >= expires:
                                    raise control.ControlError("SHOTNEXT timed out; no automatic retry")
                                if (reply.verb != "SHOTNEXT" or reply.status != "OK" or
                                        (reply.session, reply.seq) != (session, seq)):
                                    raise control.ControlError("snapshot transaction mismatch")
                                size = min(snapshot.MAX_CHUNK,
                                           encoded - (seq - first.seq - 1) * snapshot.MAX_CHUNK)
                                if len(reply.fields.get("data", "")) != size * 2:
                                    raise control.ControlError("snapshot chunk size mismatch")
                                ready.append(reply)
                            continue
                        yield ready.popleft()

                replies = chunks()
                png, metadata = snapshot.receive_snapshot(
                    first, lambda: next(replies), deadline)
                (output / "phone.png").write_bytes(png)
                report["screenshot"] = {**metadata, "png_sha256": hashlib.sha256(png).hexdigest()}
            print("PHONE_UI_COMMANDS_ACKNOWLEDGED; screen effects require inspection", flush=True)
        except BaseException as error:
            report["error"] = str(error)
            raise
        finally:
            report["elapsed_seconds"] = time.monotonic() - started
            (output / "result.json").write_text(json.dumps(report, indent=2) + "\n")
            print("PHONE_UI_SAVED", output.relative_to(ROOT), flush=True)


if __name__ == "__main__":
    main()
