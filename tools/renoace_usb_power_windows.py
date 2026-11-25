"""Summarize completed gauge windows from an existing Reno Ace console capture."""
import argparse
import json
from pathlib import Path
import re


METER = re.compile(
    rb"PCLM10 METER376 polls=(\d+) elapsed_ms=(\d+) power=(\w+) "
    rb"ext/off/unk=(\d+)/(\d+)/(\d+) valid=(\d+) pos/zero/neg=(\d+)/(\d+)/(\d+) "
    rb"raw_ma_sum/min/max/avg=(-?\d+)/(-?\d+)/(-?\d+)/(-?\d+) soc=(\d+)@(\d+)"
)
CAPACITY = re.compile(rb"PCLM10 CAP395 .*?std_mAh=(\d+)/(\d+) est=(\d+)/(\d+)")
DISPLAY = re.compile(rb"SWEET DVFS371: off=([01])")
RADIO = re.compile(rb"\|wland\| .*?radio: stats: state (\d+), tx (\d+) .*?, rx (\d+) ")
WIFI_EVENT = re.compile(rb"WIFI_DIAG56 .*?powered=([01]) assoc=([01])")


def summarize(console):
    windows = []
    display_on = associated = None
    prior_state = None
    on_and_associated = False

    with console.open("rb") as stream:
        for line_number, line in enumerate(stream, 1):
            if not line.endswith(b"\n"):
                break  # A capture can end inside a record.
            if marker := DISPLAY.search(line):
                display_on = marker[1] == b"0"
            elif b"SWEET STANDBY371: enter" in line or b"SWEET FB: display off" in line:
                display_on = False
            elif b"SWEET STANDBY371: exit" in line or b"SWEET FB: display on" in line:
                display_on = True

            if marker := RADIO.search(line):
                associated = marker[1] == b"5" and int(marker[2]) > 0 and int(marker[3]) > 0
            elif marker := WIFI_EVENT.search(line):
                if marker[1] == b"0" or marker[2] == b"0":
                    associated = False
            elif b"exec wland" in line:
                associated = None

            state = display_on is True and associated is True
            on_and_associated = on_and_associated and state
            if meter := METER.search(line):
                polls, duration = map(int, meter.group(1, 2))
                ext, off, unknown, valid = map(int, meter.group(4, 5, 6, 7))
                pos, zero, neg, total, low, high = map(int, meter.group(8, 9, 10, 11, 12, 13))
                if (ext + off + unknown != polls or pos + zero + neg != valid or valid > polls
                        or (valid and (low > high or not low * valid <= total <= high * valid))):
                    raise ValueError(f"Inconsistent battery counters at line {line_number}")
                external = meter[3] == b"external" and polls == ext and duration > 0
                windows.append(dict(line=line_number, elapsed_ms=duration, polls=polls, valid=valid,
                                    external_on_every_poll=external,
                                    awake_and_associated_in_capture=bool(prior_state and on_and_associated),
                                    positive=pos, zero=zero, negative=neg,
                                    net_ma=round(total / valid, 2) if valid else None,
                                    soc_percent=int(meter[15]) if int(meter[16]) else None))
                prior_state = state
                on_and_associated = state
            elif (capacity := CAPACITY.search(line)) and windows and windows[-1]["line"] == line_number - 1:
                remaining, full, estimated_remaining, estimated_full = map(int, capacity.groups())
                if not (estimated_remaining or estimated_full) and 0 <= remaining <= full:
                    windows[-1].update(remaining_mah=remaining, full_mah=full)

    return windows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("console", type=Path)
    args = parser.parse_args()
    print(json.dumps(summarize(args.console), indent=2))
