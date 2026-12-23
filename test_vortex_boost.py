import json
import os
import signal
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_boost as boost
import vortex_steam as steam

ROOT = Path(__file__).parent


class Mode(unittest.TestCase):
    def cycle(self, pids, answers):
        calls, killed, started = [], [], []
        def run(argv, timeout=5):
            calls.append(argv)
            return answers.get(argv[0].rsplit("/", 1)[-1] + " " + argv[1], (0, ""))
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "state.json"
            boost.start(run, lambda name: pids.get(name, []),
                        lambda pid, sig: killed.append((pid, sig)), path)
            first = len(calls)
            again = boost.start(run, lambda name: [99], lambda *a: killed.append(a), path)
            self.assertEqual(len(calls), first)          # second game changes nothing
            self.assertTrue(json.loads(path.read_text()) == again)
            del calls[:]
            boost.end(run, lambda argv, **kw: started.append(argv), path)
            self.assertFalse(path.exists())
        return calls, killed, started

    def test_everything_changed_is_restored(self):
        calls, killed, started = self.cycle(
            {"picom": [42], "dunst": [43]},
            {"dunstctl is-paused": (0, "false"), "xset q": (0, "DPMS is Enabled")})
        self.assertEqual(killed, [(42, signal.SIGTERM)])
        self.assertEqual(started, [[boost.EFFECTS, "start"]])
        flat = [" ".join(c) for c in calls]
        self.assertTrue(any("CPUWeight=50" in c for c in flat))
        self.assertIn("/usr/bin/dunstctl set-paused false", flat)
        self.assertIn("/usr/bin/xset s on +dpms", flat)

    def test_user_choices_are_not_overridden(self):
        calls, killed, started = self.cycle(
            {"dunst": [43]}, {"dunstctl is-paused": (0, "true"), "xset q": (0, "DPMS is Disabled")})
        self.assertEqual((killed, started), ([], []))    # effects were off: stay off
        self.assertEqual([c for c in calls if "dunstctl" in c[0] or "xset" in c[0]], [])

    def test_end_without_start_only_resets_weight(self):
        calls = []
        with TemporaryDirectory() as tmp:
            boost.end(lambda a, timeout=5: calls.append(a) or (0, ""), None, Path(tmp) / "none")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0][-1], "CPUWeight=50")

    def test_weights_match_slice(self):
        text = (ROOT / "rootfs/usr/lib/systemd/user/vortex-background.slice").read_text()
        self.assertIn(f"CPUWeight={boost.NORMAL_WEIGHT}\n", text)


class Gpu(unittest.TestCase):
    def test_choice(self):
        intel, nv = ("0x8086", "i915", True), ("0x10de", "nvidia", False)
        self.assertEqual(boost.gpu_env([intel]), {})
        self.assertEqual(boost.gpu_env([intel, ("0x10de", "", False)]), {})
        self.assertEqual(boost.gpu_env([intel, nv])["__GLX_VENDOR_LIBRARY_NAME"], "nvidia")
        self.assertEqual(boost.gpu_env([intel, ("0x1002", "amdgpu", False)]), {"DRI_PRIME": "1"})

    def test_command(self):
        yes = lambda *a: True
        argv, env = boost.game_command(["--", "game", "a b"], {"DRI_PRIME": "0"},
                                       [("0x8086", "i915", True), ("0x1002", "amdgpu", False)], yes)
        self.assertEqual(argv, ["/usr/games/gamemoderun", "game", "a b"])
        self.assertEqual(env["DRI_PRIME"], "0")
        argv, _ = boost.game_command(["game"], {"VORTEX_OVERLAY": "1"}, [], yes)
        self.assertEqual(argv[1], "/usr/bin/mangohud")
        with self.assertRaises(ValueError):
            boost.game_command([], {}, [], yes)


VDF = '''"UserLocalConfigStore"
{
\t"Software"
\t{
\t\t"Valve"
\t\t{
\t\t\t"Steam"
\t\t\t{
\t\t\t\t"apps"
\t\t\t\t{
\t\t\t\t\t"570"
\t\t\t\t\t{
\t\t\t\t\t\t"LaunchOptions"\t\t"-novid \\"x\\""
\t\t\t\t\t}
\t\t\t\t\t"271590"
\t\t\t\t\t{
\t\t\t\t\t\t"LastPlayed"\t\t"1"
\t\t\t\t\t}
\t\t\t\t}
\t\t\t}
\t\t}
\t}
\t"friends"
\t{
\t\t"name"\t\t"caf\u00e9 { }"
\t}
}
'''


class Steam(unittest.TestCase):
    def test_round_trip_is_exact(self):
        self.assertEqual(steam.dump(steam.parse(VDF)), VDF)

    def test_only_empty_options_change(self):
        text, count = steam.apply_option(VDF, ["570", "271590", "10", "evil\""])
        self.assertEqual(count, 2)
        self.assertIn('"-novid \\"x\\""', text)
        self.assertEqual(text.count(steam.OPTION), 2)
        self.assertEqual(steam.apply_option(text, ["570", "271590", "10"])[1], 0)

    def test_broken_file_refused(self):
        for bad in ('"a" {', '"a" "b" }', 'x', '{ }'):
            with self.assertRaises(ValueError):
                steam.apply_option(bad, ["1"])

    def test_enable_backs_up_and_needs_steam_closed(self):
        with TemporaryDirectory() as home:
            config = Path(home) / ".local/share/Steam/userdata/7/config/localconfig.vdf"
            config.parent.mkdir(parents=True)
            config.write_text(VDF, encoding="utf-8", newline="\n")
            with self.assertRaises(ValueError):
                steam.enable(home, ["271590"], lambda name: [1])
            self.assertEqual(config.read_text(encoding="utf-8"), VDF)
            self.assertEqual(steam.enable(home, ["271590"], lambda name: []), 1)
            self.assertIn(steam.OPTION, config.read_text(encoding="utf-8"))
            backup = config.with_suffix(".vdf.vortex-backup")
            self.assertEqual(backup.read_text(encoding="utf-8"), VDF)


if __name__ == "__main__":
    unittest.main()
