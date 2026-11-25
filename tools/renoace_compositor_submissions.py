"""Join bounded backboardd copy reports to completed submissions in one boot."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re


SUMMARY = re.compile(rb"\|backboardd\| GPU318: fence=(\d+) ibs=(\d+) words=(\d+) parsed=(\d+) mapped=([0-9a-f]+) full=([0-9a-f]+) blits=(\d+) row-u/b/up/down=(\d+)/(\d+)/(\d+)/(\d+) ")
WIDTH = re.compile(rb"\|backboardd\| GPU318W: fence=(\d+) width=(\d+|other) (?:ib-mask=[0-9a-f]+ )?u/b/up/down=(\d+)/(\d+)/(\d+)/(\d+)(?=\s|$)")
DONE = re.compile(rb"GPU258: fence=(\d+) kind=2 ahead=\d+ ibs=(\d+) dwords=(\d+) queue-valid=1 queue-us=(\d+) gpu-us=(\d+) host=(\d+) epoch=(\d+) ")


def compare(captures):
    summaries, widths, completions = (defaultdict(list) for _ in range(3))
    session = None
    for folder in captures:
        report = json.loads((folder / "result.json").read_text(encoding="utf-8"))
        current = report["hello"]["session"]
        if not current or report.get("rebooted") or session not in (None, current):
            raise ValueError("Capture sequence must share one phone control session")
        session = current
        raw = (folder / "console.bin").read_bytes()
        for pattern, table in ((SUMMARY, summaries), (WIDTH, widths), (DONE, completions)):
            for match in pattern.finditer(raw):
                table[int(match[1])].append((folder.name, match.groups()[1:]))

    rows, without_timing = [], []
    for fence, reports in sorted(summaries.items()):
        if len(reports) != 1:
            continue
        source, fields = reports[0]
        ibs, words, parsed = map(int, fields[:3])
        mapped, full = (int(v, 16) for v in fields[3:5])
        if not (0 < ibs <= 16 and parsed == words and mapped == full == (1 << ibs) - 1):
            continue
        row_counts = tuple(map(int, fields[6:]))
        bins = {values[0]: tuple(map(int, values[1:])) for _, values in widths[fence]}
        # A missing serial line must not turn a width into an apparent zero.
        complete = len(bins) == len(widths[fence]) and tuple(
            sum(counts[i] for counts in bins.values()) for i in range(4)
        ) == row_counts
        # Width 1125 has a reserved slot. Other widths can fall into "other".
        upload = bins.get(b"1125", (0,) * 4)[2] if complete else None
        buffer = None
        if complete and (b"16384" in bins or b"other" not in bins):
            buffer = bins.get(b"16384", (0,) * 4)[1]
        row = dict(fence=fence, summary_capture=source, ibs=ibs, words=words,
                   width_table_complete=complete, upload_rows_1125=upload, buffer_rows_16384=buffer)
        if len(completions[fence]) == 1:
            done_source, done = completions[fence][0]
            done_ibs, done_words, queued, elapsed, _, epoch = map(int, done)
            if (ibs, words) == (done_ibs, done_words):
                rows.append(dict(row, epoch=epoch, completion_capture=done_source,
                                 gpu_us=elapsed, queue_us=queued))
                continue
        without_timing.append(row)
    return {"reported_submissions": len(summaries), "matched_full_top_level": rows,
            "full_top_level_without_unique_timing": without_timing}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("captures", nargs="+", type=Path)
    print(json.dumps(compare(parser.parse_args().captures), indent=2))
