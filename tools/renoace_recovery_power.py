#!/usr/bin/env python3
"""Collect timestamped power-supply readings from the Reno Ace in Recovery."""

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import time


TARGET = "{{SERIAL_ajfv2uyz}}"
WALL_SAMPLES = 24
WALL_INTERVAL = 5
DIAGNOSTIC_KEYS = (
    "health charge_type charge_timeout notify_code input_suspend "
    "typec_mode connector_health die_health skin_health"
)
STOP_REASONS = ("battery_temperature", "charger_voltage", "battery_overvoltage",
                "charge_timeout", "full")
NOTIFICATIONS = {
    1: "charger_overvoltage", 2: "charger_undervoltage", 3: "battery_overtemperature",
    4: "battery_low_temperature", 5: "battery_disconnected", 6: "battery_overvoltage",
    7: "battery_full", 8: "charging_current", 9: "charge_timeout",
    10: "full_high_temperature", 11: "full_low_temperature", 14: "third_party_battery",
    15: "short_circuit_cv", 16: "short_circuit_full_2", 17: "short_circuit_full_3",
    18: "short_circuit_dynamic_4", 19: "short_circuit_dynamic_5", 20: "charger_terminal",
}
VENDOR_STATUS = re.compile(
    r"STATUS\[\s*(0x[\da-f]+)\s*/\s*(\d+)\s*/\s*(\d+)\s*/\s*"
    r"(\d+)\s*/\s*(\d+)\s*/\s*(0x[\da-f]+)\s*\]", re.I,
)
CHARGE_LOG = re.compile(
    r"\b(?:usbin[-_]plugin|typec[-_]attach[-_]detach|apsd|vbus|mp2650|"
    r"vooc|svooc|notify_code|tbatt_status)(?:\b|_)|"
    r"\b(?:usb|charger)\s+(?:plug(?:ged)?|unplug(?:ged)?|attached|detached)|"
    r"\bcharger insertion\b|"
    r"\b(?:battery|connector|usb|charg\w*)\b.*\b(?:thermal|temperature|overheat)\b",
    re.I,
)
COLLECT = """\
printf 'bootmode='; getprop ro.bootmode
printf 'device='; getprop ro.product.device
printf 'model='; getprop ro.product.model
printf 'kernel='; uname -r
printf 'uptime='; cat /proc/uptime
for node in /sys/class/power_supply/*; do
    [ -d "$node" ] || continue
    for key in type status present online usb_type real_type capacity chip_soc batt_rm batt_fcc battery_rm battery_fcc current_now voltage_now voltage_min temp charge_counter input_current_limit current_max voltage_max voocchg_ing fast_chg_type fast_charge input_current_now; do
        [ -r "$node/$key" ] || continue
        value=$(cat "$node/$key" 2>/dev/null) || continue
        printf '%s.%s=%s\\n' "${node##*/}" "$key" "$value"
    done
done
for addr in 005c 0055; do
    for node in /sys/bus/i2c/devices/*-"$addr"; do
        [ -r "$node/name" ] || continue
        name=$(cat "$node/name") || continue
        driver=$(readlink "$node/driver")
        printf 'i2c.%s=%s/%s\\n' "${node##*/}" "$name" "${driver##*/}"
    done
done
"""


def adb(*args):
    try:
        result = subprocess.run(
            ["adb", *args], capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=12, check=False,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError("ADB timed out") from None
    if result.returncode:
        raise RuntimeError("ADB command failed")
    return result.stdout


def recovery_transport(listing):
    matching = []
    for line in listing.splitlines():
        words = line.split()
        if len(words) < 2 or words[1] not in ("recovery", "device"):
            continue
        if words[0] == TARGET or (
            words[1] == "recovery"
            and "model:PCLM10" in words[2:]
            and "device:OP4A89" in words[2:]
        ):
            matching.append(words)
    if len(matching) != 1:
        raise RuntimeError("Expected exactly one Reno Ace Recovery ADB transport")
    serial, state, *details = matching[0]
    for item in details:
        if re.fullmatch(r"transport_id:[0-9]+", item):
            return ("-t", item.split(":", 1)[1]), state
    return ("-s", serial), state


def recovery_shell():
    selector, state = recovery_transport(adb("devices", "-l"))
    identity = adb(*selector, "shell",
                   "getprop ro.bootmode; getprop ro.product.device; getprop ro.product.model")
    if identity.split() != ["recovery", "OP4A89", "PCLM10"]:
        raise RuntimeError("ADB shell identity did not match Reno Ace Recovery")
    return selector, state


def parse_sample(raw):
    values = {}
    for line in raw.splitlines():
        key, sep, value = line.partition("=")
        if sep and re.fullmatch(r"[A-Za-z0-9_.-]+", key) and value:
            values[key] = value
    if (values.get("bootmode"), values.get("device"), values.get("model")) != (
        "recovery", "OP4A89", "PCLM10",
    ):
        raise RuntimeError("ADB did not return Reno Ace Recovery telemetry")
    if "uptime" not in values or not any(
        key.endswith((".status", ".online", ".current_now", ".capacity"))
        for key in values
    ):
        raise RuntimeError("Recovery did not return power-supply telemetry")
    return values


def capture():
    selector, state = recovery_shell()
    values = parse_sample(adb(*selector, "shell", COLLECT))
    return {
        "captured_at": datetime.now(timezone.utc).isoformat(),
        "adb_state": state,
        "sysfs_raw": values,
    }


def wall_path(session):
    if not re.fullmatch(r"[0-9a-f]{16}", session):
        raise ValueError("Invalid wall capture ID")
    return f"/tmp/renoace-wall-{session}"


def wall_worker(interval, diagnostic=False):
    collect = COLLECT
    if diagnostic:
        collect = collect.replace("for key in type ", f"for key in {DIAGNOSTIC_KEYS} type ")
        # Publish only after the ring read completes. dmesg without -c preserves the ring.
        finish = """\
{ dmesg; printf '\nDMESG_EXIT=%s\n' "$?"; } >kernel.partial
mv kernel.partial kernel
"""
    else:
        finish = ""
    return f"""\
i=0
while [ "$i" -lt {WALL_SAMPLES} ]; do
{collect}
    printf 'END_SAMPLE\\n'
    i=$((i + 1))
    if [ "$i" -lt {WALL_SAMPLES} ]; then sleep {interval}; fi
done
{finish}
"""


def arm_wall(session=None, *, diagnostic=False):
    if session is None:
        session = secrets.token_hex(8)
    path = wall_path(session)
    selector, _ = recovery_shell()
    worker = shlex.quote(wall_worker(WALL_INTERVAL, diagnostic))
    identity_guard = """\
[ "$(getprop ro.bootmode)" = recovery ] &&
[ "$(getprop ro.product.device)" = OP4A89 ] &&
[ "$(getprop ro.product.model)" = PCLM10 ] || exit 1
"""
    launch = identity_guard + f"""\
command -v nohup >/dev/null || exit 1
umask 077
mkdir {path} || exit 1
cd {path} || exit 1
nohup sh -c {worker} </dev/null >{path}/samples 2>{path}/errors &
printf '%s\\n' "$!" >worker.pid || exit 1
printf 'started\\n'
"""
    try:
        if adb(*selector, "shell", launch).strip() == "started":
            return session
    except RuntimeError:
        pass
    # A lost launch reply does not establish whether the worker started.
    probe = identity_guard + f"""\
if grep -qx END_SAMPLE {path}/samples 2>/dev/null ||
   {{ read -r pid <{path}/worker.pid && kill -0 "$pid" 2>/dev/null; }}; then
    printf 'started\\n'
fi
"""
    try:
        if adb(*selector, "shell", probe).strip() == "started":
            return session
    except RuntimeError:
        pass
    raise RuntimeError(f"Wall capture start unconfirmed for {session}. "
                       "Retain this ID and try reading the same capture after two minutes.")


def read_wall(session, output):
    path = wall_path(session)
    selector, state = recovery_shell()
    raw = adb(*selector, "shell", f"cat {path}/samples")
    frames = raw.split("END_SAMPLE\n")[:-1]
    if not 0 < len(frames) <= WALL_SAMPLES:
        raise RuntimeError("Recovery did not return a valid set of wall samples")
    samples = [parse_sample(frame) for frame in frames]
    with output.open("x", encoding="utf-8") as stream:
        for values in samples:
            record = {"adb_state": state, "wall_session": session, "sysfs_raw": values}
            stream.write(json.dumps(record, sort_keys=True) + "\n")
    return len(samples)


def decode_mask(mask, labels):
    known = sum(1 << bit for bit in labels)
    return {
        "mask": mask,
        "flags": [label for bit, label in labels.items() if mask & (1 << bit)],
        "unknown_mask": mask & ~known,
    }


def wall_diagnostics(samples, kernel):
    start = float(samples[0]["uptime"].split()[0])
    end = float(samples[-1]["uptime"].split()[0])
    events = []
    oldest = None
    kernel_log, marker, status = kernel.rpartition("\nDMESG_EXIT=")
    if not marker or not status.strip().isdigit():
        raise RuntimeError("Recovery did not return a completed kernel log read")
    if status.strip() == "0":
        for line in kernel_log.splitlines():
            stamp = re.match(r"^(?:<\d+>)?\[\s*(\d+\.\d+)\]", line)
            if not stamp:
                continue
            uptime = float(stamp[1])
            if oldest is None:
                oldest = uptime
            if not start <= uptime <= end:
                continue
            vendor = VENDOR_STATUS.search(line) if "GAUGE[" in line and "CHGR[" in line else None
            if not vendor and not CHARGE_LOG.search(line):
                continue
            event = {"uptime_seconds": uptime, "raw": line}
            if vendor:
                overvoltage, timeout, vchg, tbatt, voter, notify = vendor.groups()
                event["pinned_vendor_status"] = {
                    "battery_overvoltage": int(overvoltage, 16),
                    "charge_timeout": int(timeout),
                    "charger_voltage_status": int(vchg),
                    "battery_temperature_status": int(tbatt),
                    "stop_voter": decode_mask(int(voter), dict(enumerate(STOP_REASONS))),
                    "notify_code": decode_mask(int(notify, 16), NOTIFICATIONS),
                }
            events.append(event)

    transitions = []
    notifications = []
    previous = {}
    keys = ("usb.present", "usb.online", "usb.real_type", "ac.online", "pc_port.online",
            "battery.status", "battery.health", "battery.notify_code", "usb.input_suspend")
    for values in samples:
        notify = values.get("battery.notify_code", "")
        if re.fullmatch(r"[0-9]+|0[xX][0-9a-fA-F]+", notify):
            notifications.append({
                "uptime": values["uptime"],
                **decode_mask(int(notify, 16 if notify.lower().startswith("0x") else 10),
                              NOTIFICATIONS),
            })
        for key in keys:
            if key in previous and key in values and previous[key] != values[key]:
                transitions.append({"uptime": values["uptime"], "key": key,
                                    "before": previous[key], "after": values[key]})
        previous = values
    return {
        "sample_window_uptime_seconds": [start, end],
        "samples": samples,
        "sampled_transitions": transitions,
        "sampled_notifications_pinned_vendor": notifications,
        "kernel_log": {"exit_status": int(status), "oldest_uptime_seconds": oldest,
                       "events": events},
    }


def read_wall_diagnostics(session, output):
    path = wall_path(session)
    selector, state = recovery_shell()
    kernel = adb(*selector, "shell", f"cat {path}/kernel")
    raw = adb(*selector, "shell", f"cat {path}/samples")
    frames = raw.split("END_SAMPLE\n")
    if len(frames) != WALL_SAMPLES + 1 or frames[-1]:
        raise RuntimeError("Recovery did not return the complete diagnostic sample set")
    report = wall_diagnostics([parse_sample(frame) for frame in frames[:-1]], kernel)
    report.update(adb_state=state, wall_session=session)
    with output.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--arm-wall", action="store_true",
                      help="start two minutes of read-only logging in Recovery")
    mode.add_argument("--read-wall", metavar="ID", help="retrieve an armed capture")
    mode.add_argument("--arm-wall-diagnostics", action="store_true",
                      help="start a wall capture with charger status and kernel events")
    mode.add_argument("--read-wall-diagnostics", metavar="ID",
                      help="save the completed diagnostic capture as JSON")
    parser.add_argument("--output", type=Path)
    parser.add_argument("--interval", type=int, default=20, choices=range(1, 61),
                        metavar="SECONDS")
    parser.add_argument("--samples", type=int, default=2, choices=range(1, 7),
                        metavar="COUNT")
    args = parser.parse_args()
    if not (args.arm_wall or args.arm_wall_diagnostics) and args.output is None:
        parser.error("--output is required unless arming a wall capture")
    try:
        if args.arm_wall or args.arm_wall_diagnostics:
            session = secrets.token_hex(8)
            print(session, flush=True)
            arm_wall(session, diagnostic=args.arm_wall_diagnostics)
            return
        if args.read_wall_diagnostics:
            read_wall_diagnostics(args.read_wall_diagnostics, args.output)
            return
        if args.read_wall:
            print(f"Saved {read_wall(args.read_wall, args.output)} complete samples")
            return
        sample = capture()
        with args.output.open("x", encoding="utf-8") as stream:
            for index in range(args.samples):
                if index:
                    time.sleep(args.interval)
                    sample = capture()
                stream.write(json.dumps(sample, sort_keys=True) + "\n")
                stream.flush()
    except (OSError, RuntimeError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
