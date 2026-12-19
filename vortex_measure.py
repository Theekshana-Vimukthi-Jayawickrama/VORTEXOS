#!/usr/bin/python3
"""Vortex measurement helper. Unprivileged; reads /proc and log files only.

  vortex-measure idle --out FILE [--after 300] [--label TEXT]
      Record idle RAM (MemTotal - MemAvailable). With --after, the reading is
      taken later by a one-shot systemd user timer, so you can close the
      terminal and leave the desktop untouched while it waits.
  vortex-measure summary FILE
      Summarise idle readings per profile across boots against the targets.
  vortex-measure bench MANGOHUD_LOG.csv [...]
      Average FPS, 1% and 0.1% lows, frame-time stability, CPU and RAM use.

Every number this prints is a measurement of the machine it ran on. Targets
are shown next to it and are never reported as results.
"""
import csv
import statistics
import subprocess
import sys
import time
from pathlib import Path

FIELDS = ["time", "boot_id", "label", "profile", "kernel", "uptime_s", "mem_total_mib",
          "mem_available_mib", "used_mib", "shmem_mib", "swap_used_mib", "tool_pss_mib"]
SYSTEMD_RUN = "/usr/bin/systemd-run"
MIN_BOOTS = 3
MIN_IDLE_S = 300


def meminfo(text):
    values = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        parts = rest.split()
        if parts and parts[0].isdigit():
            values[key] = int(parts[0])
    return values


def _read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def own_pss_kib():
    data = meminfo(_read("/proc/self/smaps_rollup"))
    return data.get("Pss", 0)


def idle_row(mem_text, label="", profile="unknown", boot_id="", kernel="", uptime=0.0, pss_kib=0):
    m = meminfo(mem_text)
    mib = lambda kib: round(kib / 1024, 1)
    return {
        "time": time.strftime("%Y-%m-%dT%H:%M:%S"), "boot_id": boot_id, "label": label,
        "profile": profile, "kernel": kernel, "uptime_s": int(uptime),
        "mem_total_mib": mib(m["MemTotal"]), "mem_available_mib": mib(m["MemAvailable"]),
        "used_mib": mib(m["MemTotal"] - m["MemAvailable"]), "shmem_mib": mib(m.get("Shmem", 0)),
        "swap_used_mib": mib(m.get("SwapTotal", 0) - m.get("SwapFree", 0)),
        "tool_pss_mib": mib(pss_kib),
    }


def append_row(path, row):
    path = Path(path)
    new = not path.exists() or path.stat().st_size == 0
    with open(path, "a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, FIELDS)
        if new:
            writer.writeheader()
        writer.writerow(row)


def detected_profile():
    try:
        import vortex_hw
        return vortex_hw.detect()["profile"]
    except Exception:
        return "unknown"


def target_range(profile):
    try:
        import vortex_hw
        text = vortex_hw.SETTINGS[profile]["idle_target"]
    except Exception:
        return None
    low, high = text.replace(" MB", "").split("–")
    return int(low), int(high)


def summarize_idle(rows):
    """Group readings by profile and label. Returns printable lines."""
    groups = {}
    for row in rows:
        groups.setdefault((row["profile"], row["label"]), []).append(row)
    lines = []
    for (profile, label), items in sorted(groups.items()):
        used = [float(r["used_mib"]) for r in items]
        boots = len({r["boot_id"] for r in items})
        name = profile + (f" / {label}" if label else "")
        # MemInfo is in KiB; targets are written in MB. 1 MiB = 1.048576 MB.
        mean_mb = statistics.mean(used) * 1.048576
        line = (f"{name}: measured idle RAM {statistics.mean(used):.0f} MiB "
                f"(min {min(used):.0f}, max {max(used):.0f}; {len(items)} readings, "
                f"{boots} boot{'' if boots == 1 else 's'})")
        target = target_range(profile)
        if target:
            verdict = ("within" if target[0] <= mean_mb <= target[1]
                       else "above" if mean_mb > target[1] else "below")
            line += f"; target {target[0]}–{target[1]} MB: {verdict} target"
        lines.append(line)
        if boots < MIN_BOOTS:
            lines.append(f"  warning: protocol needs {MIN_BOOTS} fresh boots, found {boots}")
        if any(int(r["uptime_s"]) < MIN_IDLE_S for r in items):
            lines.append(f"  warning: a reading was taken less than {MIN_IDLE_S} s after boot")
    return lines


def percentile(values, pct):
    """Nearest-rank percentile of a non-empty list."""
    ordered = sorted(values)
    rank = max(1, -(-len(ordered) * pct // 100))
    return ordered[int(rank) - 1]


def read_mangohud(text):
    """Return a list of dicts from a MangoHud CSV log (system info lines skipped)."""
    lines = text.splitlines()
    start = next((i for i, line in enumerate(lines) if line.startswith("fps,")), None)
    if start is None:
        raise ValueError("Not a MangoHud log: no 'fps,' header line")
    rows = []
    for record in csv.DictReader(lines[start:]):
        try:
            rows.append({k: float(v) for k, v in record.items() if k and v not in (None, "")})
        except ValueError:
            continue
    if not rows:
        raise ValueError("MangoHud log has no frames")
    return rows


def bench_stats(rows):
    frametimes = [r["frametime"] for r in rows if r.get("frametime", 0) > 0]
    if not frametimes:
        raise ValueError("MangoHud log has no frame times")
    p50 = percentile(frametimes, 50)
    p99 = percentile(frametimes, 99)
    p999 = percentile(frametimes, 99.9)
    stats = {
        "frames": len(frametimes),
        "avg_fps": 1000 * len(frametimes) / sum(frametimes),
        "low_1pct_fps": 1000 / p99,
        "low_01pct_fps": 1000 / p999,
        "frametime_p50_ms": p50,
        "frametime_p99_ms": p99,
        "frametime_stdev_ms": statistics.pstdev(frametimes),
        "stutter_ratio": p99 / p50,
    }
    for key, column in (("cpu_avg_pct", "cpu_load"), ("ram_avg_gb", "ram_used"),
                        ("ram_max_gb", "ram_used"), ("game_rss_max_gb", "process_rss")):
        values = [r[column] for r in rows if column in r]
        if values:
            stats[key] = max(values) if key.endswith("max_gb") else statistics.mean(values)
    return stats


def format_bench(name, stats):
    out = [f"{name}: {stats['frames']} frames (measured)",
           f"  average FPS {stats['avg_fps']:.1f}, 1% low {stats['low_1pct_fps']:.1f}, "
           f"0.1% low {stats['low_01pct_fps']:.1f}",
           f"  frame time p50 {stats['frametime_p50_ms']:.2f} ms, p99 {stats['frametime_p99_ms']:.2f} ms, "
           f"std dev {stats['frametime_stdev_ms']:.2f} ms, p99/p50 {stats['stutter_ratio']:.2f}"]
    if "cpu_avg_pct" in stats:
        out.append(f"  CPU average {stats['cpu_avg_pct']:.0f}%")
    if "ram_avg_gb" in stats:
        out.append(f"  system RAM used average {stats['ram_avg_gb']:.2f} GB, max {stats['ram_max_gb']:.2f} GB")
    if "game_rss_max_gb" in stats:
        out.append(f"  game resident memory max {stats['game_rss_max_gb']:.2f} GB")
    return out


def schedule(after, out, label):
    """Re-run this tool once, later, as a transient user timer. No shell."""
    me = str(Path(__file__).resolve())
    # AccuracySec=1s: the default (1 min) would let the reading drift late.
    cmd = [SYSTEMD_RUN, "--user", "--quiet", "--collect", f"--on-active={int(after)}s",
           "--timer-property=AccuracySec=1s",
           "--unit=vortex-measure-idle", "/usr/bin/python3", me, "idle", "--out",
           str(Path(out).resolve())]
    if label:
        cmd += ["--label", label]
    return cmd


def main(argv):
    if len(argv) < 2 or argv[1] not in ("idle", "summary", "bench"):
        print(__doc__.strip())
        return 2
    action, rest = argv[1], argv[2:]
    if action == "idle":
        options = {"--out": None, "--after": "0", "--label": ""}
        for key, value in zip(rest[::2], rest[1::2]):
            if key not in options:
                print(f"Unknown option {key}")
                return 2
            options[key] = value
        if not options["--out"]:
            print("--out FILE is required (use persistent storage on a live system)")
            return 2
        after = int(options["--after"])
        if after > 0:
            subprocess.run(schedule(after, options["--out"], options["--label"]), check=True)
            print(f"Reading scheduled in {after} s. Close this window and do not touch the PC.")
            return 0
        mem_text = _read("/proc/meminfo")  # read first, before anything else allocates
        row = idle_row(mem_text, options["--label"], detected_profile(),
                       _read("/proc/sys/kernel/random/boot_id"), _read("/proc/sys/kernel/osrelease"),
                       float(_read("/proc/uptime", "0").split()[0]), own_pss_kib())
        append_row(options["--out"], row)
        print(f"Idle RAM used: {row['used_mib']} MiB (measured; tool itself {row['tool_pss_mib']} MiB PSS)")
        return 0
    if action == "summary":
        with open(rest[0], newline="", encoding="utf-8") as handle:
            print("\n".join(summarize_idle(list(csv.DictReader(handle)))))
        return 0
    for name in rest:
        print("\n".join(format_bench(name, bench_stats(read_mangohud(Path(name).read_text())))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
