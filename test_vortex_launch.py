import unittest
from pathlib import Path

import vortex_gaming as gaming
import vortex_launch as launch
import vortex_library as library


def report(**statuses):
    return gaming.GamingReport(
        [gaming.Component(k, k, v) for k, v in statuses.items()])


FULL = report(vulkan="installed", opengl="installed", dxvk="installed",
              vkd3d_proton="installed", proton="installed")
TOOLS = dict(launch.DEFAULT_TOOLS)
EXE = "/games/My Game $100%.exe"


class ExeLaunchTests(unittest.TestCase):
    def test_plain_wine_launch_with_gamemode_in_gaming_mode(self):
        spec = launch.exe_launch(EXE, {"api": "dx11"}, FULL,
                                 prefix="/home/u/VortexProfiles/g/prefix",
                                 tools=TOOLS)
        self.assertTrue(spec.launchable)
        self.assertEqual(spec.argv,
                         ["/usr/games/gamemoderun", "/usr/bin/wine", EXE])
        self.assertEqual(spec.env["WINEPREFIX"],
                         "/home/u/VortexProfiles/g/prefix")
        self.assertIn("d3d11", spec.env["WINEDLLOVERRIDES"])
        self.assertEqual(spec.env["WINEDEBUG"], "-all")

    def test_streaming_mode_skips_gamemode(self):
        spec = launch.exe_launch(EXE, {}, FULL, mode="game_streaming",
                                 tools=TOOLS)
        self.assertNotIn("/usr/games/gamemoderun", spec.argv)

    def test_missing_gamemode_degrades_with_warning(self):
        tools = dict(TOOLS, gamemoderun=None)
        spec = launch.exe_launch(EXE, {}, FULL, tools=tools)
        self.assertEqual(spec.argv, ["/usr/bin/wine", EXE])
        self.assertTrue(any("GameMode" in w for w in spec.warnings))

    def test_overlay_and_fps_cap(self):
        spec = launch.exe_launch(
            EXE, {"api": "dx11", "overlay": True, "fps_cap": 30}, FULL,
            tools=TOOLS)
        self.assertEqual(spec.argv[:3], ["/usr/games/gamemoderun",
                                         "/usr/bin/mangohud",
                                         "/usr/bin/wine"])
        self.assertEqual(spec.env["DXVK_FRAME_RATE"], "30")
        self.assertEqual(spec.env["MANGOHUD"], "1")

    def test_virtual_desktop_for_old_fixed_resolution_game(self):
        spec = launch.exe_launch(
            EXE, {"api": "dx9", "virtual_desktop": "1024x768"}, FULL,
            tools=TOOLS)
        self.assertEqual(spec.argv[1:], ["/usr/bin/wine", "explorer",
                                         "/desktop=Vortex,1024x768", EXE])
        self.assertNotIn("WINE_VIRTUAL_DESKTOP", spec.env)

    def test_gamescope_scales_and_uses_mangoapp(self):
        settings = {"api": "dx9", "gamescope": True, "overlay": True,
                    "fps_cap": 30, "virtual_desktop": "1024x768"}
        spec = launch.exe_launch(EXE, settings, FULL, tools=TOOLS)
        self.assertEqual(
            spec.argv,
            ["/usr/games/gamemoderun", "/usr/bin/gamescope", "-f",
             "-w", "1024", "-h", "768", "-r", "30", "--mangoapp",
             "--", "/usr/bin/wine", EXE])
        self.assertNotIn("/usr/bin/mangohud", spec.argv)
        self.assertNotIn("explorer", spec.argv)

    def test_missing_gamescope_falls_back_to_virtual_desktop(self):
        settings = {"gamescope": True, "virtual_desktop": "800x600"}
        spec = launch.exe_launch(EXE, settings, FULL,
                                 tools=dict(TOOLS, gamescope=None))
        self.assertIn("/desktop=Vortex,800x600", spec.argv)
        self.assertTrue(any("gamescope" in w for w in spec.warnings))

    def test_kernel_anticheat_is_not_launchable(self):
        spec = launch.exe_launch(EXE, {"api": "dx11"}, FULL, tools=TOOLS,
                                 kernel_anticheat=True)
        self.assertFalse(spec.launchable)
        self.assertEqual(spec.plan["decision"]["tier"], "blocked")
        self.assertIn("cannot be launched", launch.format_spec(spec))

    def test_wined3d_fallback_env_without_vulkan(self):
        no_vulkan = report(vulkan="unsupported", opengl="installed",
                           dxvk="installed")
        spec = launch.exe_launch(EXE, {"api": "dx9"}, no_vulkan,
                                 tools=TOOLS)
        self.assertEqual(spec.plan["decision"]["renderer"], "wined3d")
        self.assertTrue(spec.env["WINEDLLOVERRIDES"].endswith("=b"))

    def test_invalid_inputs_raise(self):
        with self.assertRaises(ValueError):
            launch.exe_launch("/games/game.iso", {}, FULL, tools=TOOLS)
        with self.assertRaises(ValueError):
            launch.exe_launch(EXE, {}, FULL, mode="training", tools=TOOLS)

    def test_env_keys_are_all_passable(self):
        spec = launch.exe_launch(
            EXE, {"api": "dx11", "overlay": True, "fps_cap": 60}, FULL,
            prefix="/p", tools=TOOLS)
        self.assertLessEqual(set(spec.env), set(launch.ENV_KEYS))


class LibraryLaunchTests(unittest.TestCase):
    def entry(self, source, app_id="", path=""):
        return library.GameEntry(title="Game", source=source, path=path,
                                 app_id=app_id)

    def test_steam_applaunch_without_forced_wrappers(self):
        spec = launch.library_launch(self.entry("steam", "570"),
                                     tools=TOOLS)
        self.assertEqual(spec.argv, ["/usr/games/steam", "-applaunch",
                                     "570"])
        self.assertTrue(any("launch options" in w
                            for w in spec.warnings))

    def test_steam_without_app_id_is_not_launchable(self):
        spec = launch.library_launch(self.entry("steam", "x; rm -rf"),
                                     tools=TOOLS)
        self.assertFalse(spec.launchable)

    def test_lutris_rungame(self):
        spec = launch.library_launch(self.entry("lutris", "my-game"),
                                     tools=TOOLS)
        self.assertEqual(spec.argv,
                         ["/usr/games/lutris", "lutris:rungame/my-game"])

    def test_epic_and_gog_open_their_client(self):
        for source, client in (("epic", "Heroic"), ("gog", "Minigalaxy")):
            spec = launch.library_launch(self.entry(source), tools=TOOLS)
            self.assertFalse(spec.launchable)
            self.assertIn(client, spec.warnings[0])

    def test_native_game_gets_wrappers(self):
        spec = launch.library_launch(
            self.entry("native", "neverball",
                       "/usr/share/applications/neverball.desktop"),
            {"overlay": True}, FULL, tools=TOOLS)
        self.assertEqual(spec.argv[:3], ["/usr/games/gamemoderun",
                                         "/usr/bin/mangohud",
                                         "/usr/bin/gio"])
        # gio hands off and exits, so wrappers may not stay attached;
        # the user is told instead of promised a wrapped session.
        self.assertTrue(any("hands off through gio" in w
                            for w in spec.warnings))


class BuildTests(unittest.TestCase):
    def test_build_installs_launch_module(self):
        build = Path("build.sh").read_text()
        self.assertIn("/usr/local/lib/vortex/vortex_launch.py", build)

    def test_pass_env_carries_launch_environment(self):
        # systemd-run drops env not in PASS_ENV before the game starts.
        import vortex
        self.assertLessEqual(set(launch.ENV_KEYS), set(vortex.PASS_ENV))

    def test_gamescope_is_backports_only(self):
        # gamescope is not in trixie main; in packages.list it would
        # break the default ISO build.
        packages = [line.strip() for line in
                    Path("packages.list").read_text().splitlines()
                    if line.strip() and not line.lstrip().startswith("#")]
        self.assertNotIn("gamescope", packages)
        build = Path("build.sh").read_text()
        self.assertIn("echo gamescope >> config/package-lists/"
                      "vortex.list.chroot", build)
        self.assertIn("mesa-vulkan-drivers gamescope", build)


if __name__ == "__main__":
    unittest.main()
