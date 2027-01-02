import json
import unittest
import unittest.mock
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_system as system

XRANDR = """Screen 0: minimum 320 x 200, current 1920 x 1080, maximum 16384 x 16384
eDP-1 connected primary 1920x1080+0+0 (normal left inverted right x axis y axis) 344mm x 194mm
   1920x1080    144.00*+  60.01    59.97
   1280x720     60.00    59.86
HDMI-1 disconnected (normal left inverted right x axis y axis)
   800x600      60.32
DP-1 connected 2560x1440+1920+0 (normal) 600mm x 340mm
   2560x1440     59.95*+ 164.96
"""


class Logic(unittest.TestCase):
    def test_xrandr(self):
        first, second = system.parse_xrandr(XRANDR)
        self.assertEqual(first["current"], ("1920x1080", 144.0))
        self.assertEqual(first["modes"]["1920x1080"], [144.0, 60.01, 59.97])
        self.assertTrue(first["primary"] and not second["primary"])
        self.assertEqual(second["modes"]["2560x1440"], [59.95, 164.96])
        self.assertEqual(system.display_command("DP-1", "2560x1440", 164.96)[-1], "164.96")
        with self.assertRaises(ValueError):
            system.display_command("DP-1;x", "1x1", 60)

    def test_effects_modes(self):
        mode = system.effects_mode
        self.assertEqual(mode("auto", "Mid", "NVIDIA GeForce GTX 1650"), "gpu")
        # Software rendering still gets the lightweight xrender compositor
        # so liquid-glass alpha edges stay transparent/antialiased in VMs.
        self.assertEqual(mode("auto", "Mid", "llvmpipe (LLVM 19)"), "software")
        self.assertEqual(mode("on", "High", "llvmpipe"), "software")
        self.assertEqual(mode("auto", "Legacy", ""), "software")
        self.assertEqual(mode("auto", "Ultra Lite", "Mesa Intel(R) HD"), "off")
        self.assertEqual(mode("off", "High", "AMD Radeon"), "off")
        self.assertEqual(mode("off", "High", "llvmpipe"), "off")
        self.assertEqual(mode("on", "Legacy", "AMD Radeon HD 5450"), "gpu")

    def test_graphics_advice(self):
        intel, nouveau, nvidia = ("0x8086", "i915", True), ("0x10de", "nouveau", False), ("0x10de", "nvidia", False)
        self.assertTrue(system.graphics_advice([intel, nouveau])[0])
        self.assertEqual(system.graphics_advice([intel, nvidia]),
                         (False, "Your Intel and NVIDIA graphics driver is ready. Nothing to do."))
        self.assertTrue(system.graphics_advice([("0x1002", "", True)])[0])
        self.assertEqual(system.graphics_advice([("0x1234", "bochs", True)])[1], "Your graphics driver is ready. Nothing to do.")

    def test_commands(self):
        game = system.command_for("/usr/games/neverball %f", "Game;ArcadeGame;")
        self.assertEqual(game, system.GAME + ["/usr/games/neverball"])
        self.assertEqual(system.command_for("steam %U", "Game;Network;"), ["steam"])
        self.assertEqual(system.command_for("vlc --started-from-file %U", "AudioVideo;")[-2:],
                         ["vlc", "--started-from-file"])
        self.assertIn("--slice=vortex-background.slice", system.command_for("mousepad 'a b'"))
        self.assertEqual(system.command_for("/usr/local/bin/vortex", "Game;"), ["/usr/local/bin/vortex"])
        self.assertEqual(system.command_for("htop", terminal=True)[-3:], ["/usr/bin/xterm", "-e", "htop"])
        with self.assertRaises(ValueError):
            system.command_for("%U")

    def test_heavy_apps(self):
        for command, kinds in (("kdenlive %F", "Qt;KDE;AudioVideo;AudioVideoEditing;"), ("blender %f", "Graphics;3DGraphics;"),
                               ("/usr/bin/flatpak run --command=ghb fr.handbrake.ghb", "AudioVideo;Video;"),
                               ("/opt/resolve/bin/resolve %u", "AudioVideo;")):
            self.assertTrue(system.is_heavy(command, kinds), command)
        for command, kinds in (("/usr/bin/vlc --started-from-file %U", "AudioVideo;Player;Recorder;"), ("mousepad %F", "Utility;"),
                               ("audacity %F", "AudioVideo;Audio;AudioVideoEditing;"), ("firefox-esr %u", "Network;WebBrowser;")):
            self.assertFalse(system.is_heavy(command, kinds), command)

    def test_password_helper_starts_once(self):
        with TemporaryDirectory() as tmp:
            started = []
            run = lambda argv, **kw: started.append(argv)
            with unittest.mock.patch.object(system.os, "getuid", lambda: Path(tmp).stat().st_uid, create=True):
                self.assertTrue(system.ensure_agent(tmp, run))
                (Path(tmp) / "9").mkdir()
                (Path(tmp) / "9/comm").write_text("lxpolkit\n")
                self.assertFalse(system.ensure_agent(tmp, run))
        self.assertEqual(started, [["/usr/bin/lxpolkit"]])

    def test_approve_waits_for_the_password_helper(self):
        answers = [(127, ["Error executing command as another user: No authentication agent found.\n"])] * 2 + [
            (0, ["working\n", "JSON {}\n"])]
        calls, shown = [], []
        def popen(argv, **_kw):
            calls.append(argv)
            code, lines = answers[len(calls) - 1]
            return unittest.mock.Mock(stdout=lines, wait=lambda: code)
        quick = dict(popen=popen, sleep=lambda s: None, agent=lambda: None)
        self.assertEqual(system.approve(["x"], shown.append, **quick), (0, "working\nJSON {}"))
        self.assertEqual((len(calls), shown), (3, ["working", "JSON {}"]))
        # Cancelling is an answer: never ask twice.
        calls.clear(); answers[:] = [(126, ["dismissed\n"])]
        self.assertEqual(system.approve(["x"], **quick)[0], 126)
        self.assertEqual(len(calls), 1)

    def test_search(self):
        self.assertTrue(system.matches("fire WEB", "Firefox", "Browse the web"))
        self.assertFalse(system.matches("fire game", "Firefox", "Browse the web"))

    def test_wifi(self):
        nets = system.parse_wifi(" :Home:40:WPA2\n*:Home:70:WPA2\n :Caf\\:e:90:\n ::50:WPA2\n :Home:99:WPA2\n")
        self.assertEqual([(n["ssid"], n["active"], n["secure"]) for n in nets],
                         [("Home", True, True), ("Caf:e", False, False)])

    def test_volume_and_history(self):
        self.assertEqual(system.parse_volume("Volume: 0.45 [MUTED]"), (0.45, True))
        self.assertEqual(system.parse_volume("error"), (None, False))
        text = json.dumps({"data": [[{"appname": {"data": "Steam"}, "summary": {"data": "<b>Done</b>"},
                                      "body": {"data": "x"}, "id": {"data": 4}}]]})
        self.assertEqual(system.parse_history(text)[0]["title"], "Done")
        self.assertEqual(system.parse_history("broken"), [])

    def test_settings_ignore_bad_values(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "a/settings.json"
            self.assertEqual(system.load_settings(path)["effects"], "auto")
            system.save_settings({"effects": "off", "unknown": 1}, path)
            self.assertEqual(system.load_settings(path)["effects"], "off")
            self.assertNotIn("unknown", json.loads(path.read_text()))
            path.write_text('{"effects": 5, "overlay": "yes", "pinned": ["a"]}')
            loaded = system.load_settings(path)
            self.assertEqual((loaded["effects"], loaded["overlay"], loaded["pinned"]), ("auto", False, ["a"]))

    def test_process_sampler(self):
        with TemporaryDirectory() as tmp:
            proc = Path(tmp)
            (proc / "meminfo").write_text("MemTotal: 4096000 kB\nMemAvailable: 3072000 kB\n")
            def write(total_idle, busy, used):
                (proc / "stat").write_text(f"cpu {busy} 0 0 {total_idle} 0 0 0 0 0 0\n")
                (proc / "77").mkdir(exist_ok=True)
                tail = ["S"] + ["0"] * 10 + [str(used), "0"] + ["0"] * 6 + ["500", "0", "25600"]
                (proc / "77/stat").write_text("77 (my (odd) app) " + " ".join(tail))
                (proc / "78").mkdir(exist_ok=True)
                tail[6] = str(0x200000)
                (proc / "78/stat").write_text("78 (kworker/0:1) " + " ".join(tail))
            sampler = system.Sampler(proc)
            write(100, 100, 10)
            sampler.sample()
            write(150, 150, 60)
            rows = sampler.sample()
            self.assertEqual((len(rows), sampler.kernel), (1, {"78"}))
            row = rows[0]
            self.assertEqual((row["name"], round(row["cpu"]), round(row["mib"])), ("my (odd) app", 50, 100))
            self.assertEqual((sampler.cpu, sampler.memory()), (50, (4000, 1000)))
            self.assertTrue(system.same_process(row, proc))
            self.assertFalse(system.same_process(dict(row, start="1"), proc))
        self.assertFalse(system.may_end({"name": "Xorg", "uid": 5}, 5))
        self.assertFalse(system.may_end({"name": "game", "uid": 0}, 5))


if __name__ == "__main__":
    unittest.main()
