"""Read CPU and completed GPU work from a single boot's console capture."""
import argparse
import json
from pathlib import Path
import re


CPU = re.compile(rb"CPU317 valid=1 host0=(\d+) host1=(\d+) ms=[\d.]+ cpus=(\d+) idle=(\d+) user=(\d+) sys=(\d+) nice=(\d+) busy_pct=[\d.]+(?=\s)")
GPU = re.compile(rb"GPU331: host0=(\d+) host1=(\d+) ns=(\d+) ticks=(\d+) completed=(\d+) missed=(\d+) untimed=(\d+) lost=(\d+) epoch0=(\d+) epoch1=(\d+)(?=\s)")
OWNER = rb"[A-Za-z0-9_.-]*/(?:\d+\.\d{3}|-1\.000)"
OWNERS = re.compile(rb"CPU323 listed=(\d+) first=(\d+) paired=(\d+) err=(\d+) cores=("
                    + OWNER + b"," + OWNER + b"," + OWNER + rb")(?=[\r\n])")


def samples(raw):
    gpu = []
    for match in GPU.finditer(raw):
        start, end, ns, ticks, completed, missed, untimed, lost, first, last = map(int, match.groups())
        if start >= end or not ns or untimed > completed or first > last:
            continue
        gpu.append(dict(host0=start, host1=end, window_ms=ns / 1e6, completed=completed,
                        missed=missed, untimed=untimed, lost=lost, epoch0=first, epoch1=last,
                        timed_service_pct=round(100 * ticks * 1e9 / (19_200_000 * ns), 3)))
    cpu = []
    for match in CPU.finditer(raw):
        start, end, cores, idle, user, system, nice = map(int, match.groups())
        total = idle + user + system + nice
        if start >= end or not total or not cores:
            continue
        # A contained CPU sample does not give an instantaneous GPU reading.
        windows = [i for i, g in enumerate(gpu) if g["host0"] <= start and end <= g["host1"]]
        cpu.append(dict(host0=start, host1=end, cores=cores, busy_pct=round(100 * (total-idle) / total, 2),
                        containing_gpu_window=windows[0] if len(windows) == 1 else None))
    rankings = []
    for match in OWNERS.finditer(raw):
        listed, first, paired, err = map(int, match.groups()[:4])
        processes = []
        for entry in match[5].decode("ascii").split(","):
            name, cores = entry.split("/")
            if cores != "-1.000":
                processes.append(dict(name=name, cores=float(cores)))
        if len(processes) == min(paired, 3) and paired <= first <= listed:
            # Each PID has its own interval. This record carries no system-wide timestamp.
            rankings.append(dict(listed=listed, first=first, paired=paired, error=err,
                                 processes=processes))
    return {"cpu": cpu, "gpu": gpu, "process_rankings": rankings}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("console", type=Path)
    print(json.dumps(samples(parser.parse_args().console.read_bytes()), indent=2))
