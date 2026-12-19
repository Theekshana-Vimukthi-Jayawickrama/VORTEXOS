import csv
import io
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_measure as vm

MEM = """MemTotal:        3906250 kB
MemFree:         3000000 kB
MemAvailable:    3600000 kB
Shmem:             40960 kB
SwapTotal:       3906250 kB
SwapFree:        3906250 kB
"""


class Idle(unittest.TestCase):
    def test_used_is_total_minus_available(self):
        row = vm.idle_row(MEM, "boot1", "Low", "b1", "6.12", 400, 8192)
        self.assertEqual(row["used_mib"], round((3906250 - 3600000) / 1024, 1))
        self.assertEqual((row["shmem_mib"], row["swap_used_mib"], row["tool_pss_mib"]), (40.0, 0.0, 8.0))

    def test_append_and_summary(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "idle.csv"
            for boot, avail in (("a", 3600000), ("b", 3610000), ("c", 3590000)):
                vm.append_row(out, vm.idle_row(MEM.replace("3600000", str(avail)), "", "Low", boot, "", 400))
            rows = list(csv.DictReader(out.open(newline="")))
        self.assertEqual(len(rows), 3)
        lines = vm.summarize_idle(rows)
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("3 boots", lines[0])
        self.assertIn("target 300–350 MB: within target", lines[0])

    def test_summary_warns_about_protocol(self):
        rows = [vm.idle_row(MEM, "", "Ultra Lite", "same", "", 60)] * 2
        rows = [{k: str(v) for k, v in r.items()} for r in rows]
        text = "\n".join(vm.summarize_idle(rows))
        self.assertIn("above target", text)
        self.assertIn("needs 3 fresh boots, found 1", text)
        self.assertIn("less than 300 s", text)

    def test_schedule_uses_fixed_paths_and_no_shell(self):
        cmd = vm.schedule(300, "/media/usb/idle.csv", "boot 1")
        self.assertEqual(cmd[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertIn("--on-active=300s", cmd)
        self.assertIn("--timer-property=AccuracySec=1s", cmd)
        self.assertEqual(cmd[-2:], ["--label", "boot 1"])

    def test_cli_requires_output(self):
        self.assertEqual(vm.main(["vortex-measure", "idle"]), 2)
        self.assertEqual(vm.main(["vortex-measure"]), 2)


LOG = """os,cpu,gpu,ram,kernel,driver,cpuscheduler
Debian,Test CPU,Test GPU,4GB,6.12,Mesa,
fps,frametime,cpu_load,gpu_load,cpu_temp,gpu_temp,gpu_core_clock,gpu_mem_clock,gpu_vram_used,gpu_power,ram_used,swap_used,process_rss,elapsed
"""


class Bench(unittest.TestCase):
    def log(self, frametimes):
        rows = "".join(f"{1000 / f:.1f},{f},50,90,60,70,0,0,0,0,2.5,0,0.8,{i}\n"
                       for i, f in enumerate(frametimes))
        return LOG + rows

    def test_steady_60fps(self):
        stats = vm.bench_stats(vm.read_mangohud(self.log([16.667] * 1000)))
        self.assertAlmostEqual(stats["avg_fps"], 60, places=1)
        self.assertAlmostEqual(stats["low_1pct_fps"], 60, places=1)
        self.assertAlmostEqual(stats["frametime_stdev_ms"], 0, places=3)
        self.assertAlmostEqual(stats["cpu_avg_pct"], 50)
        self.assertAlmostEqual(stats["ram_max_gb"], 2.5)

    def test_stutter_lowers_lows_not_average_much(self):
        frames = [10.0] * 990 + [50.0] * 10
        stats = vm.bench_stats(vm.read_mangohud(self.log(frames)))
        self.assertAlmostEqual(stats["low_1pct_fps"], 100)    # p99 is still 10 ms
        self.assertAlmostEqual(stats["low_01pct_fps"], 20)    # p99.9 is 50 ms
        self.assertGreater(stats["avg_fps"], 95)
        self.assertGreater(stats["frametime_stdev_ms"], 3)

    def test_percentile_nearest_rank(self):
        self.assertEqual(vm.percentile(list(range(1, 101)), 99), 99)
        self.assertEqual(vm.percentile([5.0], 99.9), 5.0)

    def test_rejects_other_files(self):
        with self.assertRaises(ValueError):
            vm.read_mangohud("a,b\n1,2\n")
        with self.assertRaises(ValueError):
            vm.read_mangohud(LOG)

    def test_format_labels_measured(self):
        text = "\n".join(vm.format_bench("run1", vm.bench_stats(vm.read_mangohud(self.log([20.0] * 100)))))
        self.assertIn("(measured)", text)
        self.assertIn("average FPS 50.0", text)


if __name__ == "__main__":
    unittest.main()
