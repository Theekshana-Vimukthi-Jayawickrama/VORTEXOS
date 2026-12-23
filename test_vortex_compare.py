import json
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_compare as cmp


def presentmon(ms, n=2500, two=False):
    column = "FrameTime" if two else "msBetweenPresents"
    return f"Application,ProcessID,{column},ClickToPhotonLatency\n" + f"GTA5.exe,1,{ms},NA\nGTA5.exe,1,{ms},31.5\n" * (n // 2)


def mangohud(ms, n=2500):
    return ("os,cpu,gpu,ram\nDebian,x,y,z\nfps,frametime,cpu_load,gpu_load,ram_used\n"
            + f"{1000 / ms:.1f},{ms},40,95,5.5\n" * n)


class Compare(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)

    def file(self, name, text):
        path = Path(self.tmp.name) / name
        path.write_text(text, encoding="utf-8")
        return str(path)

    def test_reads_all_formats(self):
        for text in (presentmon(20), presentmon(20, two=True), "//CapFrameX\n" + presentmon(20), mangohud(20)):
            self.assertAlmostEqual(cmp.read_log(self.file("x.csv", text))["avg_fps"], 50, places=3)
        self.assertAlmostEqual(cmp.read_log(self.file("y.csv", presentmon(20)))["latency_ms"], 31.5)
        self.assertNotIn("latency_ms", cmp.read_log(self.file("z.csv", mangohud(20))))

    def test_rejects_short_and_foreign_logs(self):
        for text in (mangohud(20, 100), "a,b\n1,2\n"):
            with self.assertRaises(ValueError):
                cmp.read_log(self.file("bad.csv", text))

    def verdict(self, a, b):
        return cmp.compare([{"avg_fps": v} for v in a], [{"avg_fps": v} for v in b])[0]["verdict"]

    def test_only_real_differences_count(self):
        self.assertEqual(self.verdict([60, 61, 60], [70, 71, 70]), "b")
        self.assertEqual(self.verdict([70, 71, 70], [60, 61, 60]), "a")
        self.assertEqual(self.verdict([60, 61, 60], [61, 61, 60]), "no clear difference")
        self.assertEqual(self.verdict([50, 60, 70], [65, 66, 67]), "no clear difference")   # noisy runs
        self.assertEqual(self.verdict([60, 60], [90, 90]), "not enough runs")

    def test_lower_is_better_for_frame_time(self):
        rows = cmp.compare([{"p99_ms": 20}] * 3, [{"p99_ms": 15}] * 3)
        self.assertEqual(rows[0]["verdict"], "b")

    def test_command_line(self):
        win = [self.file(f"w{i}.csv", presentmon(20)) for i in range(3)]
        vtx = [self.file(f"v{i}.csv", mangohud(16)) for i in range(3)]
        out = str(Path(self.tmp.name) / "r.json")
        with redirect_stdout(StringIO()) as text:
            self.assertEqual(cmp.main(["x", "--a", "Windows", *win, "--b", "Vortex", *vtx, "--json", out]), 0)
        self.assertIn("Vortex better", text.getvalue())
        self.assertEqual(json.loads(Path(out).read_text())["b"], "Vortex")
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            self.assertEqual(cmp.main(["x", *win]), 2)
            self.assertEqual(cmp.main(["x", "--a", "W", "missing.csv", "--b", "V", *vtx]), 1)


if __name__ == "__main__":
    unittest.main()
