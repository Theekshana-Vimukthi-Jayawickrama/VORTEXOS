import unittest
from unittest.mock import patch
import vortex


class Controller(unittest.TestCase):
    def test_backup(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from zipfile import ZipFile
        with TemporaryDirectory() as tmp:
            folder = Path(tmp) / "saves"
            folder.mkdir()
            (folder / "data").write_bytes(b"sample")
            out = Path(tmp) / "backup.zip"
            with self.assertRaises(ValueError):
                vortex.backup(folder, folder / "inside.zip")
            self.assertEqual(vortex.backup(folder, out), 1)
            with ZipFile(out) as archive:
                self.assertEqual(archive.read("data"), b"sample")
            with self.assertRaises(FileExistsError):
                vortex.backup(folder, out)

    def test_overlay(self):
        self.assertEqual(vortex.command("Neverball", False, True, True),
                         ["/usr/games/gamemoderun", "/usr/bin/mangohud", "/usr/games/neverball"])

    def test_overlay_only_for_game(self):
        self.assertEqual(vortex.command("OBS Studio", True, True, True), ["/usr/bin/obs"])

    def test_gaming_mode(self):
        self.assertEqual(vortex.command("Neverball", vortex.MODE_GAMING, True),
                         ["/usr/games/gamemoderun", "/usr/games/neverball"])

    def test_game_streaming_mode(self):
        self.assertEqual(vortex.command("Neverball", vortex.MODE_GAME_STREAMING, True),
                         ["/usr/games/neverball"])
        self.assertEqual(vortex.command("OBS Studio", vortex.MODE_GAME_STREAMING, True),
                         ["/usr/bin/obs"])

    def test_mode_identifiers_and_labels(self):
        self.assertEqual(vortex.MODES, (vortex.MODE_GAMING, vortex.MODE_GAME_STREAMING))
        self.assertEqual(vortex.MODE_LABELS[vortex.MODE_GAMING], "GAMING")
        self.assertEqual(vortex.MODE_LABELS[vortex.MODE_GAME_STREAMING], "GAME STREAMING")
        # Sinhala/Tamil labels still resolve from the new English names.
        for label in ("GAMING", "GAME STREAMING"):
            self.assertIn(label, vortex.LABELS)
            self.assertNotEqual(vortex.translated(label, 1), label)
            self.assertNotEqual(vortex.translated(label, 2), label)

    def test_command_boolean_backward_compatibility(self):
        # Old boolean state: False was the gaming mode, True the streaming mode.
        self.assertEqual(vortex.normalize_mode(False), vortex.MODE_GAMING)
        self.assertEqual(vortex.normalize_mode(True), vortex.MODE_GAME_STREAMING)
        self.assertEqual(vortex.command("Neverball", False, True),
                         vortex.command("Neverball", vortex.MODE_GAMING, True))
        self.assertEqual(vortex.command("Neverball", True, True),
                         vortex.command("Neverball", vortex.MODE_GAME_STREAMING, True))
        self.assertEqual(vortex.command("OBS Studio", True, True), ["/usr/bin/obs"])
        with self.assertRaises(ValueError):
            vortex.command("OBS Studio", False, True)

    def test_unknown_mode_rejected(self):
        with self.assertRaises(ValueError):
            vortex.normalize_mode("training")
        with self.assertRaises(ValueError):
            vortex.command("Neverball", "training", True)

    def test_no_gamemode(self):
        self.assertEqual(vortex.command("Neverball", False, False), ["/usr/games/neverball"])

    def test_no_obs(self):
        with self.assertRaisesRegex(ValueError, "GAME STREAMING"):
            vortex.command("OBS Studio", vortex.MODE_GAMING, True)

    def test_unknown_input(self):
        with self.assertRaises(KeyError):
            vortex.command("anything; echo", True, True)

    def test_memory(self):
        with patch.object(vortex.Path, "read_text", return_value="MemTotal: 4096 kB\nMemAvailable: 2048 kB"):
            self.assertEqual(vortex.memory(), "2 MiB available  /  4 MiB")


class Slices(unittest.TestCase):
    """v0.2: slice placement, Gaming Mode and launcher lifetime."""

    def test_game_runs_as_protected_service_with_gaming_mode(self):
        args = vortex.command("Neverball", False, True, True)
        cmd = vortex.wrap("Neverball", args, True, {"DISPLAY": ":0", "MANGOHUD_CONFIG": "fps"})
        self.assertEqual(cmd[:2], ["/usr/bin/systemd-run", "--user"])
        self.assertIn("--unit=vortex-game-neverball.service", cmd)
        self.assertIn("--slice=vortex-game.slice", cmd)
        self.assertNotIn("--scope", cmd)
        self.assertIn("ExecStartPre=-/usr/bin/systemctl --user set-property --runtime "
                      "vortex-background.slice CPUWeight=10", cmd)
        self.assertIn("ExecStopPost=-/usr/bin/systemctl --user set-property --runtime "
                      "vortex-background.slice CPUWeight=50", cmd)
        self.assertEqual(cmd[cmd.index("--") + 1:], args)
        self.assertIn("DISPLAY", cmd)
        self.assertIn("MANGOHUD_CONFIG", cmd)
        self.assertNotIn("XAUTHORITY", cmd)  # only variables that are set

    def test_obs_is_protected_scope(self):
        cmd = vortex.wrap("OBS Studio", ["/usr/bin/obs"])
        self.assertIn("--scope", cmd)
        self.assertIn("--slice=vortex-game.slice", cmd)
        self.assertNotIn("/usr/bin/choom", cmd)

    def test_background_apps_get_low_priority(self):
        for name in ("Browser", "Music & video"):
            cmd = vortex.wrap(name, vortex.APPS[name])
            self.assertEqual(cmd[:4], ["/usr/bin/choom", "-n", "900", "--"])
            self.assertIn("--slice=vortex-background.slice", cmd)
            self.assertEqual(cmd[-1], vortex.APPS[name][0])

    def test_no_user_manager_keeps_v01_behaviour(self):
        args = vortex.command("Neverball", False, True)
        self.assertEqual(vortex.wrap("Neverball", args, False), args)

    def test_only_fixed_absolute_paths(self):
        for name in vortex.APPS:
            for part in vortex.wrap(name, vortex.APPS[name]):
                if part.startswith("/"):
                    self.assertTrue(part.startswith(("/usr/bin/", "/usr/games/")), part)
                self.assertNotIn(";", part)
                self.assertNotIn("|", part)

    def test_gaming_mode_restores_slice_default(self):
        from pathlib import Path
        text = (Path(__file__).parent / "rootfs/usr/lib/systemd/user/vortex-background.slice").read_text()
        self.assertIn(f"CPUWeight={vortex.BACKGROUND_CPU_WEIGHT}\n", text)
        self.assertTrue(vortex.gaming_mode_command(False)[-1].endswith(f"={vortex.BACKGROUND_CPU_WEIGHT}"))
        self.assertLess(vortex.GAMING_CPU_WEIGHT, vortex.BACKGROUND_CPU_WEIGHT)

    def test_start_game_returns_unit_handle(self):
        calls = []
        class Runner:
            def __init__(self, args, env=None):
                calls.append(args)
            def wait(self, timeout):
                return 0
        handle = vortex.start("Neverball", ["/usr/games/neverball"], {}, True, Runner)
        self.assertIsInstance(handle, vortex.UnitHandle)
        self.assertEqual(handle.unit, "vortex-game-neverball.service")
        self.assertEqual(len(calls), 1)

    def test_start_game_falls_back_when_systemd_refuses(self):
        calls = []
        class Runner:
            def __init__(self, args, env=None):
                calls.append(args)
            def wait(self, timeout):
                return 1
        vortex.start("Neverball", ["/usr/games/neverball"], {}, True, Runner)
        self.assertEqual(calls[-1], ["/usr/games/neverball"])

    def test_unit_handle_states(self):
        import subprocess
        for state, expected in (("active", None), ("activating", None), ("inactive", 0), ("failed", 0), ("", 0)):
            done = subprocess.CompletedProcess([], 0, state + "\n", "")
            with patch("vortex.subprocess.run", return_value=done) as run:
                self.assertEqual(vortex.UnitHandle("u.service").poll(), expected)
                self.assertNotIn("shell", run.call_args.kwargs)
        with patch("vortex.subprocess.run", side_effect=subprocess.TimeoutExpired("x", 3)):
            self.assertIsNone(vortex.UnitHandle("u.service").poll())

    def test_session_start_follows_profile(self):
        started = []
        with patch("vortex.os.access", return_value=True):
            vortex.session_start({"network_icon": False}, started.append)
            self.assertEqual(started, [])
            vortex.session_start({"network_icon": True}, started.append)
        self.assertEqual(started, [["/usr/bin/nm-applet"]])

    def test_audio_ready_waits_then_succeeds(self):
        import subprocess
        codes = iter([1, 1, 0])
        calls = []
        def runner(args, **kw):
            calls.append(args)
            self.assertNotIn("shell", kw)
            return subprocess.CompletedProcess(args, next(codes))
        now = [0.0]
        with patch("vortex.os.access", return_value=True):
            ok = vortex.audio_ready(6, runner, lambda: now[0], lambda s: now.__setitem__(0, now[0] + s))
        self.assertTrue(ok)
        self.assertEqual(calls[0], ["/usr/bin/wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])
        self.assertEqual(len(calls), 3)

    def test_audio_ready_gives_up(self):
        import subprocess
        now = [0.0]
        runner = lambda args, **kw: subprocess.CompletedProcess(args, 1)
        with patch("vortex.os.access", return_value=True):
            self.assertFalse(vortex.audio_ready(2, runner, lambda: now[0],
                                                lambda s: now.__setitem__(0, now[0] + s)))
        self.assertLessEqual(now[0], 2.4)
        with patch("vortex.os.access", return_value=False):
            self.assertFalse(vortex.audio_ready())

    def test_network_icon_on_demand(self):
        started = []
        with patch("vortex.os.access", return_value=True):
            self.assertTrue(vortex.network_icon(started.append, lambda comm: False))
            self.assertFalse(vortex.network_icon(started.append, lambda comm: True))
        self.assertEqual(started, [["/usr/bin/nm-applet"]])

    def test_low_profiles_skip_network_icon(self):
        for name in ("Ultra Lite", "Legacy", "Low"):
            self.assertFalse(vortex.profile_settings({"profile": name})["network_icon"])
        self.assertTrue(vortex.profile_settings({"profile": "Mid"})["network_icon"])

    def test_settings_fallback(self):
        settings = vortex.profile_settings(None)
        self.assertIn("close_launcher", settings)
        self.assertEqual(vortex.profile_settings({"profile": "High"})["mangohud"], True)

    def test_library_entry_label(self):
        import vortex_library
        entry = vortex_library.GameEntry(title="Dota 2", source="steam",
                                         app_id="570")
        self.assertEqual(vortex.library_entry_label(entry),
                         "Dota 2  ·  steam")

    def test_library_launch_spec_survives_failed_scan(self):
        # A failed capability scan must never block a library launch;
        # the spec then uses the safe defaults (here: Epic stays
        # non-launchable with the open-Heroic warning, no exception).
        import vortex_library
        entry = vortex_library.GameEntry(title="Game", source="epic")
        with patch("vortex_gaming.scan", side_effect=RuntimeError("x")):
            spec = vortex.library_launch_spec(entry, vortex.MODE_GAMING)
        self.assertFalse(spec.launchable)
        self.assertIn("Heroic", spec.warnings[0])

    def test_library_launch_spec_rejects_unknown_mode(self):
        import vortex_library
        entry = vortex_library.GameEntry(title="Game", source="epic")
        with self.assertRaises(ValueError):
            vortex.library_launch_spec(entry, "training")


if __name__ == "__main__":
    unittest.main()
