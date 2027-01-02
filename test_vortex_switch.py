"""The Mode Switcher (0.11)."""
import json
import re
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import vortex_boost as boost
import vortex_mode as modes

ROOT = Path(__file__).parent


class Pc:
    """A pretend PC: systemd, GameMode and the effects, as far as the switcher sees them."""
    def __init__(self, folder, effects=True):
        self.state = Path(folder) / "vortex-boost.json"
        self.kept, self.games, self.effects, self.broken = False, 0, effects, False

    def gaming(self):
        want = self.kept or self.games
        if want and not self.state.exists():
            self.state.write_text(json.dumps({"effects": self.effects}))
            self.effects = False
        elif not want and self.state.exists():
            if json.loads(self.state.read_text())["effects"]:
                self.effects = True
            self.state.unlink()

    def run(self, argv, timeout=5):
        if "is-active" in argv:
            return (0 if self.kept else 3), ""
        if "ClientCount" in argv:
            return 0, f"i {self.games + self.kept}"
        if argv[-1] == modes.UNIT and argv[2] in ("start", "stop"):
            self.kept = argv[2] == "start" and not self.broken
            self.gaming()
            return (1 if self.broken and argv[2] == "start" else 0), ""
        if argv == [boost.EFFECTS, "stop"]:
            self.effects = False
            return 0, ""
        return 3, ""

    def popen(self, argv, **_):
        assert argv == [boost.EFFECTS, "start"]
        self.effects = True

    def game(self, number):
        self.games = number
        self.gaming()


class Switching(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.pc = Pc(folder.name)
        for change in (patch.object(boost, "state_file", lambda: self.pc.state),
                       patch.object(boost, "own_pids", lambda name: [1] if name == "picom" and self.pc.effects else []),
                       patch.object(modes.ai, "glance", lambda run: {"active": False, "paused": False, "seconds": 0})):
            change.start()
            self.addCleanup(change.stop)

    def to(self, mode):
        modes.switch(mode, self.pc.run, self.pc.popen, 0.3)
        now = modes.status(self.pc.run)
        self.assertEqual(now["mode"], mode)
        return now

    def test_every_change_ends_as_it_began(self):
        for first in modes.NAMES:
            for second in modes.NAMES:
                with self.subTest(first=first, second=second):
                    self.to(first)
                    self.to(second)
                    gaming = second in modes.KEEPS_GAMING
                    self.assertEqual(self.pc.state.exists(), gaming)
                    self.assertEqual(self.pc.effects, second == "general")
                    self.to("general")
                    self.assertTrue(self.pc.effects)
                    self.assertFalse(self.pc.state.exists() or modes.mode_file().exists())

    def test_effects_that_were_off_stay_off(self):
        self.pc.effects = False
        for mode in ("ai", "gaming", "ai", "streaming", "general"):
            self.to(mode)
            self.assertFalse(self.pc.effects, mode)

    def test_a_running_game_keeps_gaming_mode(self):
        self.to("gaming")
        self.assertFalse(modes.status(self.pc.run)["game"])
        self.pc.game(1)
        self.assertTrue(modes.status(self.pc.run)["game"])
        self.assertEqual(self.to("general")["active"], "gaming")
        self.assertTrue(self.pc.state.exists())
        self.pc.game(0)
        self.assertTrue(self.pc.effects)
        self.assertEqual(modes.status(self.pc.run)["active"], "general")

    def test_leaving_ai_during_a_game_brings_effects_back_after_it(self):
        self.to("ai")
        self.pc.game(1)
        self.to("general")
        self.assertFalse(self.pc.effects)
        self.pc.game(0)
        self.assertTrue(self.pc.effects)

    def test_choosing_ai_during_a_game_keeps_effects_off_after_it(self):
        self.pc.game(1)
        self.to("ai")
        self.pc.game(0)
        self.assertFalse(self.pc.effects)
        self.to("general")
        self.assertTrue(self.pc.effects)

    def test_failure_changes_nothing(self):
        self.to("ai")
        self.pc.broken = True
        with self.assertRaisesRegex(ValueError, "Nothing was changed"):
            modes.switch("gaming", self.pc.run, self.pc.popen, 0.2)
        self.assertEqual(modes.status(self.pc.run)["mode"], "ai")
        self.pc.broken = False
        self.to("general")
        self.assertTrue(self.pc.effects)
        with self.assertRaises(ValueError):
            modes.switch("turbo", self.pc.run)

    def test_state_is_honest_after_a_crash_or_a_damaged_file(self):
        self.to("gaming")
        self.pc.kept = False                   # the sleeping program is gone
        self.pc.gaming()
        self.assertEqual(modes.status(self.pc.run)["active"], "general")
        for text in ("", "[]", '{"mode": "turbo", "effects": 1}'):
            modes.mode_file().write_text(text)
            self.assertEqual(modes.load(), {"mode": "general", "effects": False})

    def test_a_choice_ends_with_the_session(self):
        self.to("gaming")
        modes.forget(self.pc.run)
        self.assertFalse(self.pc.kept or modes.mode_file().exists())
        self.assertIn("vortex_mode.forget()", (ROOT / "vortex_session.py").read_text())


class Files(unittest.TestCase):
    def test_service_registers_and_unregisters(self):
        text = (ROOT / "rootfs/usr/lib/systemd/user" / modes.UNIT).read_text()
        self.assertRegex(text, r"ExecStartPost=/usr/bin/busctl .* RegisterGame i \$MAINPID")
        self.assertRegex(text, r"ExecStop=-/usr/bin/busctl .* UnregisterGame i \$MAINPID")
        self.assertNotIn("[Install]", text)    # never starts by itself

    def test_tidy_keeps_a_chosen_gaming_mode(self):
        """Runs the real script with a pretend ps and systemctl."""
        script = (ROOT / "rootfs/usr/local/lib/vortex/vortex-tidy").read_text()
        line = lambda unit, name: f"0::/user.slice/user@1000.service/app.slice/{unit}".ljust(512) + f" {name}"
        for held in (True, False):
            with TemporaryDirectory() as folder:
                shown = [line("gamemoded.service", "gamemoded"), line("dconf.service", "dconf-service")]
                shown += [line(modes.UNIT, "sleep")] if held else []
                (Path(folder) / "ps.txt").write_text("\n".join(shown) + "\n")
                fakes = {"ps": f"cat {folder}/ps.txt", "systemctl": f'echo "$@" > {folder}/stopped', "pgrep": "exit 0"}
                for name, body in fakes.items():
                    (Path(folder) / name).write_text(f"#!/bin/sh\n{body}\n")
                    (Path(folder) / name).chmod(0o755)
                subprocess.run(["sh", "-c", script], env={"PATH": f"{folder}:/usr/bin:/bin"}, check=True)
                stopped = (Path(folder) / "stopped").read_text()
                self.assertIn("dconf.service", stopped)
                self.assertEqual("gamemoded.service" in stopped, not held)

    def test_window_shows_every_mode(self):
        text = (ROOT / "vortex_mode_ui.py").read_text()
        block = text[text.index("CHOICES = {"):text.index("\n}\n")]
        self.assertEqual(re.findall(r'^    "(\w+)": \(', block, re.M), list(modes.NAMES))
        self.assertNotIn("timeout_add", text)  # looks once, no polling


if __name__ == "__main__":
    unittest.main()
