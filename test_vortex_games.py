import json
import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import vortex_boost as boost
import vortex_exe as exe
import vortex_games as games
import vortex_library as library
import vortex_profiles as profiles
import vortex_system as system


def program(dlls=(), bits=64, late=()):
    """A tiny valid PE file that imports these DLLs."""
    plus, base = bits == 64, 0x1000
    body, names, at = bytearray(0x1000), {}, 0x600
    for dll in [*dlls, *late]:
        names[dll] = base + at
        body[at:at + len(dll) + 1] = dll.encode() + b"\0"
        at += len(dll) + 1
    for i, dll in enumerate(dlls):
        struct.pack_into("<5I", body, 20 * i, 1, 0, 0, names[dll], 1)
    for i, dll in enumerate(late):
        struct.pack_into("<8I", body, 0x400 + 32 * i, 1, names[dll], 0, 0, 0, 0, 0, 0)
    tables = [(0, 0)] * 16
    tables[1] = (base, 20 * len(dlls) + 20) if dlls else (0, 0)
    tables[13] = (base + 0x400, 64) if late else (0, 0)
    optional = struct.pack("<H", 0x20B if plus else 0x10B).ljust(108 if plus else 92, b"\0") + struct.pack("<I", 16)
    optional += b"".join(struct.pack("<2I", *t) for t in tables)
    coff = struct.pack("<2H3I2H", 0x8664 if plus else 0x14C, 1, 0, 0, 0, len(optional), 2)
    section = b".rdata\0\0" + struct.pack("<6I2HI", 0x1000, base, 0x1000, 0x400, 0, 0, 0, 0, 0)
    head = b"MZ".ljust(60, b"\0") + struct.pack("<I", 64) + b"PE\0\0" + coff + optional + section
    return head.ljust(0x400, b"\0") + bytes(body)


class Files(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)

    def write(self, name, data=b"x"):
        path = self.dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path


class Programs(Files):
    def test_directx_version_and_bits(self):
        for dlls, bits, api in ((["d3d9.dll"], 32, "dx9"), (["D3D11.dll", "dxgi.dll"], 64, "dx11"),
                                (["d3d11.dll", "d3d12.dll"], 64, "dx12"), (["vulkan-1.dll"], 64, "vulkan"),
                                (["kernel32.dll"], 64, "unknown")):
            facts = exe.inspect(self.write(f"g{api}/Game.exe", program(dlls, bits)))
            self.assertEqual((facts["api"], facts["bits"]), (api, bits))

    def test_late_loaded_dlls_count(self):
        self.assertEqual(exe.inspect(self.write("a/G.exe", program(["kernel32.dll"], late=["d3d12.dll"])))["api"], "dx12")

    def test_unity_uses_the_engine_file(self):
        self.write("u/UnityPlayer.dll", program(["d3d11.dll", "d3d12.dll"]))
        facts = exe.inspect(self.write("u/My Game.exe", program(["unityplayer.dll"])))
        self.assertEqual((facts["api"], facts["engine"]), ("dx11", "Unity"))

    def test_anticheat_and_runtime_needs(self):
        self.write("g/EasyAntiCheat/EasyAntiCheat_Setup.exe")
        self.write("g/steam_appid.txt", b"271590\n")
        facts = exe.inspect(self.write("g/bin/game.exe", program(["d3d11.dll", "msvcp140.dll", "physxloader.dll"])))
        self.assertEqual(facts["anticheat"][0]["name"], "Easy Anti-Cheat")
        self.assertEqual({n["verb"] for n in facts["needs"]}, {"vcrun2022", "physx"})
        self.assertEqual(facts["steam_id"], "271590")
        self.assertIn("Online play", exe.advice(facts)[0])

    def test_own_copy_of_a_runtime_is_not_missing(self):
        self.write("g/msvcp140.dll")
        self.assertEqual(exe.inspect(self.write("g/game.exe", program(["msvcp140.dll"])))["needs"], [])

    def test_setup_files_do_not_describe_their_folder(self):
        self.write("Downloads/EasyAntiCheat/x")
        facts = exe.inspect(self.write("Downloads/setup_my_game_1.0.exe", program(["kernel32.dll"])))
        self.assertTrue(facts["installer"])
        self.assertEqual(facts["anticheat"], [])
        self.assertFalse(exe.inspect(self.write("x/Resetupper.exe", program()))["installer"])

    def test_broken_files_are_refused_not_crashed(self):
        good = program(["d3d9.dll"])
        for data in (b"", b"MZ" * 200, b"\x7fELF" + b"\0" * 400, good[:300], good[:0x410]):
            path = self.write("b/x.exe", data)
            try:
                exe.inspect(path)
            except ValueError:
                pass
        import random
        random.seed(6)
        for _ in range(400):                    # damaged headers must end in ValueError at worst
            data = bytearray(good)
            for _i in range(12):
                data[random.randrange(60, 0x420)] = random.randrange(256)
            try:
                image = exe.Image(bytes(data))
                image.imports()
                image.icon()
            except ValueError:
                pass

    def test_best_program_in_a_folder(self):
        big = program(["d3d11.dll"])
        for name in ("Space Game/unins000.exe", "Space Game/redist/vcredist_x64.exe", "Space Game/UnityCrashHandler64.exe",
                     "Space Game/tools/editor.exe", "Space Game/SpaceGame.exe"):
            self.write(name, big)
        found = [Path(p).name for p in exe.candidates(self.dir / "Space Game")]
        self.assertEqual(found[0], "SpaceGame.exe")
        self.assertNotIn("unins000.exe", found)
        self.assertNotIn("vcredist_x64.exe", found)


class Library(Files):
    def add(self, dlls=("d3d11.dll",), title="Test Game"):
        path = self.write("games/T/game.exe", program(dlls))
        with patch.object(profiles, "_private_dir", self.private):
            return games.add_game(title, path, self.dir)

    @staticmethod
    def private(path):
        path.mkdir(parents=True, exist_ok=True)
        return path

    def test_add_list_record_remove(self):
        key = self.add()
        game = next(g for g in games.games(self.dir, self.dir) if g["key"] == key)
        self.assertEqual((game["title"], game["source"], game["missing"]), ("Test Game", "own", False))
        self.assertIn("DirectX 11", games.facts_text(game["facts"]))
        games.record(key, 3780, 0, self.dir)
        games.record(key, 3780, 0, self.dir)
        self.assertIn("2.1 hours", games.played_text(games.load_state(self.dir)["played"][key]))
        games.remove_game(key, self.dir)
        self.assertEqual(games.games(self.dir, self.dir), [])
        self.assertTrue((self.dir / "games/T/game.exe").is_file())

    def test_installed_game_keeps_its_windows_folder_when_renamed(self):
        with patch.object(profiles, "_private_dir", self.private):
            profile = profiles.ensure_profile(games.data_dir(self.dir), "Wz")
            path = profile.directory / "prefix/drive_c/Program Files/Warzone/game.exe"
            path.parent.mkdir(parents=True)
            path.write_bytes(program(["d3d11.dll"]))
            self.assertEqual(games.add_game("Warzone 2100", path, self.dir), "own:wz")
        self.assertEqual(games.games(self.dir, self.dir)[0]["title"], "Warzone 2100")

    def test_same_name_does_not_replace_another_game(self):
        self.add()
        other = self.write("games/B/other.exe", program(["d3d9.dll"]))
        with patch.object(profiles, "_private_dir", self.private):
            with self.assertRaises(ValueError):
                games.add_game("Test Game", other, self.dir)
            (self.dir / "games/T/game.exe").unlink()        # the old one is gone: a moved game may take its place
            self.assertEqual(games.add_game("Test Game", other, self.dir), "own:test-game")

    def test_broken_state_file_is_empty_library(self):
        (games.data_dir(self.dir) / "games.json").write_text("[1,")
        self.assertEqual(games.games(self.dir, self.dir), [])

    def test_runner_choice(self):
        dx11, dx12 = {"api": "dx11"}, {"api": "dx12"}
        self.assertEqual(games.runner_for(dx11, {}, "/p", True)[0], "proton")
        self.assertEqual(games.runner_for(dx11, {}, None, True)[0], "wine")
        self.assertEqual(games.runner_for(dx11, {}, "/p", False)[0], "wine")
        self.assertEqual(games.runner_for(dx12, {}, None, True)[0], "setup-proton")
        self.assertEqual(games.runner_for(dx11, {"runner": "wine"}, "/p", True)[0], "wine")
        self.assertEqual(games.runner_for(dx11, {"runner": "proton"}, None, False)[0], "setup-proton")

    def test_proton_brings_most_runtimes_itself(self):
        game = {"facts": {"needs": [{"verb": "vcrun2022"}, {"verb": "physx"}]}, "parts": []}
        self.assertEqual([p["verb"] for p in games.missing_parts(game, "proton")], ["physx"])
        self.assertEqual(len(games.missing_parts(game, "wine")), 2)
        self.assertEqual(games.missing_parts(dict(game, parts=["physx"]), "proton"), [])

    def test_proton_command_and_settings(self):
        with patch.object(profiles, "_private_dir", self.private):
            key = self.add(["d3d12.dll"])
        profile = games.own_profile(key[4:], self.dir)
        profile.settings.update(fps_cap=60, args=["-windowed"], overlay=True)
        game = next(g for g in games.games(self.dir, self.dir) if g["key"] == key)
        argv, env, runner = games.own_command(game, profile, None, Path("/p/UMU-Proton-11"))
        self.assertEqual(runner, "proton")
        self.assertEqual(argv[:3], [games.VORTEX_GAME, "--", games.UMU])
        self.assertEqual(argv[-1], "-windowed")
        self.assertEqual((env["VKD3D_FRAME_RATE"], env["MANGOHUD"], env["UMU_RUNTIME_UPDATE"]), ("60", "1", "0"))
        with self.assertRaises(ValueError):
            games.own_command(game, profile, None, None)

    def test_store_commands_are_strict(self):
        base = {"path": "", "title": "x"}
        self.assertEqual(games.store_command(dict(base, source="steam", app_id="271590"))[-1], "271590")
        self.assertIn("heroic://launch/legendary/Fortnite_1", games.store_command(dict(base, source="epic", app_id="Fortnite_1")))
        for source, app_id in (("steam", "1; rm"), ("epic", "../x"), ("lutris", "--evil"), ("gog", "")):
            with self.assertRaises(ValueError):
                games.store_command(dict(base, source=source, app_id=app_id))

    def test_newest_complete_proton_wins(self):
        tools = self.dir / ".local/share/Steam/compatibilitytools.d"
        for name in ("UMU-Proton-9.0-4", "UMU-Proton-11.0-2e", "GE-Proton10-3", "UMU-Proton-12.0-1"):
            (tools / name).mkdir(parents=True)
            if "12.0" not in name:             # an interrupted download has no files yet
                (tools / name / "proton").write_text("")
                (tools / name / "toolmanifest.vdf").write_text("")
        with patch.object(games, "UMU_OK", lambda: True):
            self.assertIsNone(games.proton_dir(self.dir))       # no runtime yet
            self.write(".local/share/umu/steamrt4/umu")
            self.assertEqual(games.proton_dir(self.dir).name, "UMU-Proton-11.0-2e")

    def test_heroic_gog_and_flatpak_lutris(self):
        base = ".var/app/com.heroicgameslauncher.hgl/config/heroic/"
        self.write(base + "gog_store/installed.json", json.dumps(
            {"installed": [{"appName": "123", "install_path": "/g/x"}, {"appName": "9", "is_dlc": True}]}).encode())
        self.write(base + "store_cache/gog_library.json", json.dumps({"games": [{"app_name": "123", "title": "Witcher"}]}).encode())
        found = library.scan_library(self.dir, self.dir)
        self.assertEqual([(g.title, g.source, g.app_id) for g in found], [("Witcher", "gog", "123")])
        import contextlib
        import sqlite3
        path = self.write(".var/app/net.lutris.Lutris/data/lutris/pga.db", b"")
        with contextlib.closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE games (name, slug, directory, installed)")
            db.execute("INSERT INTO games VALUES ('Old Game','old-game','/x',1)")
        self.assertIn("Old Game", [g.title for g in library.scan_library(self.dir, self.dir)])

    def test_start_command_keeps_only_known_variables(self):
        argv = games.unit_command("own:my-game", {"DISPLAY": ":0", "SECRET": "x"})
        self.assertIn("--unit=vortex-game-own-my-game", argv)
        self.assertNotIn("SECRET", argv)
        self.assertEqual(argv[-1], "own:my-game")

    def test_play_writes_log_and_time(self):
        key = self.add(["d3d9.dll"])
        calls = []

        def run(argv, **options):
            calls.append((argv, options["env"].get("WINEPREFIX")))
            return SimpleNamespace(returncode=0)
        with patch.object(games, "capability_report", lambda: None), patch.object(games, "proton_dir", lambda h: None), \
                patch("os.access", return_value=True):
            self.assertEqual(games.play(key, self.dir, run)[0], 0)
        self.assertTrue(calls[-1][1].endswith("prefix"))
        self.assertIn("Runs with: wine", games.log_path(key, self.dir).read_text())


class Profiles(unittest.TestCase):
    def test_new_settings_are_checked(self):
        self.assertEqual(profiles.validate_settings({"runner": "proton", "args": ["-w"]})["args"], ["-w"])
        for bad in ({"runner": "x"}, {"args": "-w"}, {"args": [1]}):
            with self.assertRaises(ValueError):
                profiles.validate_settings(bad)


class GamingMemory(unittest.TestCase):
    def test_reclaims_only_when_memory_is_short(self):
        self.assertEqual(boost.reclaim_amount(32000, 28000, 3000), 0)      # plenty free
        self.assertEqual(boost.reclaim_amount(8000, 3000, 1600), 1200)     # keeps a quarter
        self.assertEqual(boost.reclaim_amount(8000, 4500, 1600), 300)      # only what is missing
        self.assertEqual(boost.reclaim_amount(4000, 500, 50), 0)           # nothing worth it

    def test_controllers_are_named_once(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "devices"
            path.write_text('N: Name="Xbox Pad"\nH: Handlers=event5 js0 \n\nN: Name="Mouse"\nH: Handlers=mouse0 event3\n')
            self.assertEqual(system.controllers(path), ["Xbox Pad"])


class Installers(unittest.TestCase):
    def test_msi_runs_with_msiexec_and_others_are_refused(self):
        with TemporaryDirectory() as folder:
            msi, fake = Path(folder) / "My Game.msi", Path(folder) / "fake.msi"
            msi.write_bytes(bytes.fromhex("d0cf11e0a1b11ae1") + bytes(100))
            fake.write_text("hello")
            command = games.installer_command(msi)
            self.assertEqual(command[:2], ["msiexec", "/i"])
            self.assertTrue(command[2].startswith("Z:\\") and command[2].endswith("\\My Game.msi"))
            with self.assertRaises(ValueError):
                games.installer_command(fake)


class GamePath(unittest.TestCase):
    def test_games_are_found_when_started_by_the_service_manager(self):
        self.assertEqual(games.game_path("/usr/local/bin:/usr/bin"), "/usr/local/bin:/usr/bin:/usr/local/games:/usr/games")
        self.assertEqual(games.game_path("/usr/bin:/usr/local/games:/usr/games"), "/usr/bin:/usr/local/games:/usr/games")

    def test_vortex_play_uses_it(self):
        with patch.dict("os.environ", {"PATH": "/usr/bin"}), patch.object(games, "play", return_value=(0, 60)):
            games.main(["vortex-play", "native:neverball"])
            self.assertIn("/usr/games", games.os.environ["PATH"].split(":"))


if __name__ == "__main__":
    unittest.main()
