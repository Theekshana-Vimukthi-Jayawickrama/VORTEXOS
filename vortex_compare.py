#!/usr/bin/python3
"""Compare the same game on two systems, honestly.

  vortex-compare --a "Windows 11" win1.csv win2.csv win3.csv \\
                 --b "Vortex OS"  vtx1.csv vtx2.csv vtx3.csv [--json out.json]

Reads PresentMon 1.x/2.x and CapFrameX CSV files (Windows) and MangoHud CSV
files (Vortex). Same PC, scene, settings, resolution and duration on both
sides; at least three runs each. A difference counts only if it is larger
than 2% and larger than how much the runs of one system differ from each
other. Otherwise the answer is "no clear difference".
"""
import csv
import json
import statistics
import sys
from pathlib import Path

MIN_RUNS, MIN_SECONDS, NOISE = 3, 30, 0.02
FRAME = ("frametime", "msbetweenpresents", "msbetweenappstart")
EXTRA = {"latency_ms": ("clicktophotonlatency", "msclicktophotonlatency", "allinputtophotonlatency", "mspclatency"),
         "cpu_pct": ("cpu_load",), "ram_gb": ("ram_used",)}
# name, label, unit, True when a higher number is better
METRICS = (("avg_fps", "Average FPS", "", True), ("low_1pct_fps", "1% low FPS", "", True),
           ("low_01pct_fps", "0.1% low FPS", "", True), ("p99_ms", "99th percentile frame time", " ms", False),
           ("uneven_ms", "Frame-to-frame change", " ms", False), ("latency_ms", "Click-to-photon latency", " ms", False),
           ("cpu_pct", "Processor use", "%", False), ("ram_gb", "System RAM used", " GB", False))


def percentile(values, pct):
    ordered = sorted(values)
    return ordered[min(len(ordered) - 1, max(0, -int(-len(ordered) * pct // 100) - 1))]


def read_log(path):
    """One run → its measurements."""
    lines = [l for l in Path(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()
             if l and not l.startswith("//")]
    start = next((i for i, line in enumerate(lines)
                  if {c.strip().strip('"').casefold() for c in line.split(",")} & set(FRAME)), None)
    if start is None:
        raise ValueError(f"{path}: not a PresentMon, CapFrameX or MangoHud log")
    frames, extra = [], {key: [] for key in EXTRA}
    for row in csv.DictReader(lines[start:]):
        row = {k.strip().casefold(): v for k, v in row.items() if k}
        try:
            frame = float(next(row[c] for c in FRAME if row.get(c)))
        except (StopIteration, ValueError):
            continue
        if frame <= 0:
            continue
        frames.append(frame)
        for key, columns in EXTRA.items():
            for column in columns:
                try:
                    value = float(row.get(column) or "nan")
                except ValueError:
                    continue
                if value > 0:
                    extra[key].append(value)
                    break
    seconds = sum(frames) / 1000
    if seconds < MIN_SECONDS:
        raise ValueError(f"{path}: only {seconds:.0f} s of frames; record at least {MIN_SECONDS} s")
    result = {"avg_fps": len(frames) / seconds, "low_1pct_fps": 1000 / percentile(frames, 99),
              "low_01pct_fps": 1000 / percentile(frames, 99.9), "p99_ms": percentile(frames, 99),
              "uneven_ms": statistics.fmean(abs(b - a) for a, b in zip(frames, frames[1:]))}
    result.update({k: statistics.fmean(v) for k, v in extra.items() if v})
    return result


def compare(runs_a, runs_b):
    """[{metric, a, b, change, verdict}] using medians and the runs' own spread."""
    rows = []
    for key, label, unit, higher in METRICS:
        a = [r[key] for r in runs_a if key in r]
        b = [r[key] for r in runs_b if key in r]
        if len(a) != len(runs_a) or len(b) != len(runs_b):
            continue
        mid_a, mid_b = statistics.median(a), statistics.median(b)
        change = (mid_b - mid_a) / mid_a if mid_a else 0.0
        spread = max((max(v) - min(v)) / (statistics.median(v) or 1) for v in (a, b))
        if min(len(a), len(b)) < MIN_RUNS:
            verdict = "not enough runs"
        elif abs(change) <= max(NOISE, spread):
            verdict = "no clear difference"
        else:
            verdict = "b" if (change > 0) == higher else "a"
        rows.append({"metric": key, "label": label, "unit": unit, "a": mid_a, "b": mid_b,
                     "change": change, "spread": spread, "verdict": verdict})
    return rows


def report(name_a, name_b, rows, count_a, count_b):
    lines = [f"{name_a}: {count_a} runs   {name_b}: {count_b} runs   (median of runs)", ""]
    for r in rows:
        words = {"a": f"{name_a} better", "b": f"{name_b} better"}.get(r["verdict"], r["verdict"])
        lines.append(f"{r['label']:<28}{r['a']:>9.1f}{r['unit']:<4}{r['b']:>9.1f}{r['unit']:<4}"
                     f"{r['change']:>+8.1%}  {words} (runs vary {r['spread']:.1%})")
    if min(count_a, count_b) < MIN_RUNS:
        lines += ["", f"Record at least {MIN_RUNS} runs on each system before drawing any conclusion."]
    return "\n".join(lines)


def main(argv):
    groups, output, current = [], None, None
    rest = iter(argv[1:])
    for arg in rest:
        if arg in ("--a", "--b"):
            current = (next(rest, arg), [])
            groups.append(current)
        elif arg == "--json":
            output = next(rest, None)
        elif current:
            if not arg.endswith("_summary.csv"):     # MangoHud's averages, next to each recording
                current[1].append(arg)
        else:
            groups = []
            break
    if len(groups) != 2 or not all(files for _, files in groups):
        print(__doc__.strip())
        return 2
    try:
        runs = [[read_log(f) for f in files] for _, files in groups]
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    rows = compare(*runs)
    print(report(groups[0][0], groups[1][0], rows, len(runs[0]), len(runs[1])))
    if output:
        Path(output).write_text(json.dumps({"a": groups[0][0], "b": groups[1][0], "runs_a": runs[0],
                                            "runs_b": runs[1], "result": rows}, indent=1), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
