import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import vortex_ai as ai
import vortex_boost as boost
import vortex_check as check
import vortex_session as session
import vortex_stream as stream

PLAN = {"encoder": "obs_x264", "words": "processor (x264)", "screen": (1920, 1080), "output": (1280, 720), "fps": 60,
        "rate": 4500, "node": ""}


class Streaming(unittest.TestCase):
    def test_encoder_needs_driver_and_library(self):
        with TemporaryDirectory() as folder:
            lib = Path(folder)
            self.assertEqual(stream.encoder([("0x10de", "nvidia", True)], lib)[0], "obs_x264")
            (lib / "nvidia").mkdir()
            (lib / "nvidia/libnvidia-encode.so.1").touch()
            self.assertEqual(stream.encoder([("0x8086", "i915", True), ("0x10de", "nvidia", False)], lib)[0], "ffmpeg_nvenc")
            self.assertEqual(stream.encoder([("0x10de", "nouveau", True)], lib)[0], "obs_x264")
            (lib / "dri").mkdir()
            (lib / "dri/iHD_drv_video.so").touch()
            with patch.object(stream, "render_node", return_value="/dev/dri/renderD128"):
                self.assertEqual(stream.encoder([("0x8086", "i915", True)], lib)[0], "ffmpeg_vaapi")

    def test_quality_fits_the_processor_and_screen(self):
        self.assertEqual(stream.quality("obs_x264", 4), (720, 30, 2500))
        self.assertEqual(stream.quality("obs_x264", 8), (720, 60, 4500))
        self.assertEqual(stream.quality("ffmpeg_nvenc", 4), (1080, 60, 6000))
        self.assertEqual(stream.quality("ffmpeg_nvenc", 4, (1366, 768))[0], 768)

    def test_profile_is_written_once_and_never_overwritten(self):
        with TemporaryDirectory() as folder:
            plan = dict(PLAN, videos=str(Path(folder) / "Videos"))
            self.assertTrue(stream.prepare(folder, plan))
            base = Path(folder) / ".config/obs-studio/basic"
            ini = base / "profiles/Vortex/basic.ini"
            self.assertIn("OutputCY=720", ini.read_text())
            self.assertIn("Encoder=obs_x264", ini.read_text())
            self.assertEqual(json.loads((base / "profiles/Vortex/streamEncoder.json").read_text())["bitrate"], 4500)
            scene = json.loads((base / "scenes/Vortex.json").read_text())
            self.assertEqual({s["id"] for s in scene["sources"]}, {"xshm_input", "scene"})
            ini.write_text("mine")
            self.assertFalse(stream.prepare(folder, plan))
            self.assertEqual(ini.read_text(), "mine")

    def test_no_stream_key_is_ever_written(self):
        self.assertFalse(any("service.json" in name or '"key"' in text
                             for name, text in stream.files(dict(PLAN, videos="/v")).items()))


class Training(unittest.TestCase):
    def test_right_pytorch_for_each_card(self):
        self.assertEqual(ai.build_for([("0x8086", "0x9bc4", "i915"), ("0x10de", "0x1f9d", "nvidia")]), "cu126")
        self.assertEqual(ai.build_for([("0x10de", "0x2c02", "nvidia")]), "cu128")
        self.assertEqual(ai.build_for([("0x10de", "0x1f9d", "nouveau")]), "cpu")
        self.assertEqual(ai.build_for([("0x1002", "0x73bf", "amdgpu")]), "rocm7.2")
        self.assertEqual(ai.build_for([]), "cpu")
        self.assertIn("driver", ai.advice([("0x10de", "0x1f9d", "nouveau")]))

    def test_training_command_is_protected_and_checked(self):
        with TemporaryDirectory() as folder:
            script = Path(folder) / "my train.py"
            script.write_text("print(1)")
            with self.assertRaises(ValueError):                 # not set up yet
                ai.train_command(script, home=folder)
            ai.python(folder).parent.mkdir(parents=True)
            ai.python(folder).touch()
            (ai.folder(folder) / "setup.json").write_text('{"build": "cpu", "version": "2", "gpu": false}')
            command = ai.train_command(script, ["--epochs", "3"], folder)
            self.assertIn("--slice=vortex-training.slice", command)
            self.assertIn("--what=sleep:idle", command)
            self.assertEqual(command[-3:], [str(script.resolve()), "--epochs", "3"])
            with self.assertRaises(ValueError):
                ai.train_command(ai.python(folder), home=folder)

    def test_other_apps_come_before_training(self):
        text = (Path(__file__).parent / "rootfs/usr/lib/systemd/user/vortex-training.slice").read_text()
        self.assertIn("\nCPUWeight=idle\n", text)

    def test_setup_refuses_a_full_disk_and_cleans_up_after_failure(self):
        with TemporaryDirectory() as folder:
            with patch.object(ai.shutil, "disk_usage", return_value=SimpleNamespace(free=2**20)), self.assertRaises(ValueError):
                ai.setup(folder, build="cpu")
            with patch.object(ai.shutil, "disk_usage", return_value=SimpleNamespace(free=2**50)), patch("builtins.print"), \
                    self.assertRaises(ValueError):
                ai.setup(folder, run=lambda *a, **k: SimpleNamespace(returncode=1), build="cpu")
            self.assertIsNone(ai.installed(folder))
            self.assertEqual([p.name for p in ai.folder(folder).iterdir()], ["lock"])

    def test_state_reads_running_and_paused(self):
        def fake(frozen):
            def run(argv, timeout=5):
                return 0, f"FreezerState={frozen}" if ai.SLICE in argv else "ActiveState=active\nActiveEnterTimestampMonotonic=0"
            return run
        self.assertEqual(ai.state(fake("running"))["paused"], False)
        self.assertEqual(ai.state(fake("frozen"))["paused"], True)
        self.assertEqual(ai.state(lambda *a: (0, "ActiveState=inactive"))["active"], False)

    def test_no_program_is_started_without_a_training(self):
        def never(*_):
            raise AssertionError("started a program")
        with TemporaryDirectory() as folder, patch.object(ai.os, "getuid", return_value=1000, create=True):
            manager = Path(folder) / "user.slice/user-1000.slice/user@1000.service"
            manager.mkdir(parents=True)
            self.assertFalse(ai.glance(never, folder)["active"])
            (manager / "vortex.slice" / ai.SLICE / ai.UNIT).mkdir(parents=True)
            self.assertTrue(ai.glance(lambda *_: (0, "ActiveState=active\nFreezerState=running"), folder)["active"])

    def test_log_shows_only_the_last_state_of_progress_bars(self):
        with TemporaryDirectory() as folder:
            ai.log_file(folder).write_bytes(b"one\n10%\r50%\r100%\n\x1b[32mdone\x1b[0m\n")
            self.assertEqual(ai.last_lines(home=folder), "one\n100%\ndone")


class GamesFirst(unittest.TestCase):
    def play(self, frozen_by_user):
        calls = []

        def run(argv, timeout=5):
            calls.append(argv)
            if "show" in argv and boost.TRAINING_JOB in argv:
                return 0, "ActiveState=active\nFreezerState=" + ("frozen-by-parent" if frozen_by_user else "running")
            if "show" in argv and boost.TRAINING in argv:      # an empty slice also says this
                return 0, "ActiveState=active\nFreezerState=running"
            return 0, ""
        with TemporaryDirectory() as folder, patch.object(boost, "background_cgroup", return_value=None):
            path = Path(folder) / "state"
            boost.start(run, lambda _n: [], None, path)
            boost.end(run, lambda *a, **k: None, path)
        return [a[2] for a in calls if boost.TRAINING in a and a[2] in ("freeze", "thaw")]

    def test_a_game_pauses_training_and_continues_it(self):
        self.assertEqual(self.play(False), ["freeze", "thaw"])

    def test_no_training_during_a_game(self):
        with TemporaryDirectory() as folder:
            game = Path(folder) / "state"
            game.touch()
            with patch.object(boost, "state_file", return_value=game), self.assertRaisesRegex(ValueError, "game"):
                ai.train(home=folder, run=lambda *a: (0, "ActiveState=inactive"))

    def test_training_paused_by_the_user_stays_paused(self):
        self.assertEqual(self.play(True), [])


class Recording(unittest.TestCase):
    def test_only_the_next_game_is_recorded(self):
        with TemporaryDirectory() as folder:
            boost.record_next(Path(folder) / "Game speed", folder)
            env = boost.recording_env({"MANGOHUD_CONFIG": "fps"}, folder)
            self.assertIn("log_duration=60", env["MANGOHUD_CONFIG"])
            self.assertIn("/Game speed,", env["MANGOHUD_CONFIG"].replace("\\", "/"))
            self.assertEqual(boost.recording_env({"A": "b"}, folder), {"A": "b"})


class HardwareTest(unittest.TestCase):
    def test_software_graphics_is_a_problem(self):
        def run(argv, timeout=8):
            return 0, ("OpenGL renderer string: llvmpipe (LLVM 19)" if "glxinfo" in argv[0] else
                       "deviceName = llvmpipe (LLVM 19)\n")
        rows = list(check.graphics(run, [("0x10de", "nouveau", True)]))
        self.assertEqual([r[0] for r in rows[:2]], [check.BAD, check.BAD])
        self.assertEqual(rows[2][0], check.NOTE)

    def test_wifi_names_are_not_in_the_report(self):
        with TemporaryDirectory() as folder:
            (Path(folder) / "wlan0/wireless").mkdir(parents=True)
            run = lambda argv, timeout=8: (0, "80:5180 MHz\n40:2412 MHz\n" if "list" in argv else "full\n")
            rows = list(check.network(run, folder))
        self.assertEqual(rows[0], (check.OK, "Wi-Fi", "2 networks seen, 1 on 5 or 6 GHz"))

    def test_one_broken_test_does_not_hide_the_others(self):
        def broken():
            raise OSError("x")
            yield
        rows = check.collect((broken, lambda: [(check.OK, "a", "b")]))
        self.assertEqual([r[0] for r in rows], [check.BAD, check.OK])
        self.assertIn("1 problem(s)", check.report(rows, [("PC", "x")]))


class RememberedDriver(unittest.TestCase):
    def test_glxinfo_runs_once_until_the_card_changes(self):
        calls = []

        def run(argv, timeout=8):
            calls.append(argv)
            return 0, "OpenGL renderer string: Radeon"
        with TemporaryDirectory() as folder, patch.object(session.Path, "home", return_value=Path(folder)), \
                patch.object(session.system, "run", run), patch.object(session, "GL", Path(folder)):
            with patch.object(boost, "gpus", return_value=[("a", "b", True)]):
                self.assertEqual([session.renderer(), session.renderer()], ["Radeon", "Radeon"])
                self.assertEqual(len(calls), 1)
            with patch.object(boost, "gpus", return_value=[("c", "d", True)]):
                session.renderer()
            self.assertEqual(len(calls), 2)


if __name__ == "__main__":
    unittest.main()
