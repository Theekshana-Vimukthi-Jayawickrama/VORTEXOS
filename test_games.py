"""Vortex 0.3 game library, Wine integration and recovery tests."""
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import Mock

import vortex


class Games(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_native_games(self):
        for title in ("Neverball", "Neverputt", "OpenTTD", "Chromium B.S.U."):
            args = vortex.command(title, False, True, True)
            self.assertEqual(args[:2], ["/usr/games/gamemoderun", "/usr/bin/mangohud"])
            self.assertIn("--slice=vortex-game.slice", vortex.wrap(title, args))
            self.assertEqual(vortex.command(title, True, True), [args[-1]])

    def test_both_windows_architectures(self):
        path = self.folder / "Game $name 100%.EXE"
        for arch in (0x14c, 0x8664):
            path.write_bytes(b"MZ" + bytes(58) + (64).to_bytes(4, "little")
                             + b"PE\0\0" + arch.to_bytes(2, "little"))
            self.assertEqual(vortex.windows_game(path), str(path.resolve()))
        for binary in (b"", b"MZ", b"ELF", path.read_bytes()[:-2] + b"XX"):
            path.write_bytes(binary)
            with self.assertRaises(ValueError):
                vortex.windows_game(path)

    def test_wine_argv_and_working_directory(self):
        exe = self.folder / "hello $USER.exe"
        args = vortex.command("Windows game", False, True, True) + [str(exe)]
        env = {"WINEPREFIX": "example"}
        runner = Mock()
        runner.return_value.wait.return_value = 0
        vortex.start("Windows game", args, env, True, runner)
        cmd = runner.call_args.args[0]
        self.assertIn("--expand-environment=no", cmd)
        self.assertIn("WINEPREFIX", cmd)
        self.assertEqual(cmd[-2:], ["/usr/bin/wine", str(exe)])
        self.assertEqual(runner.call_args.kwargs, {"env": env, "cwd": str(self.folder)})

    @unittest.skipUnless(os.name == "posix", "Wine needs POSIX files")
    def test_wine_storage(self):
        prefix = Path(vortex.wine_folder(self.folder))
        self.assertEqual(prefix, self.folder / "VortexWine")
        prefix.chmod(0o755)
        with self.assertRaises(ValueError):
            vortex.wine_folder(self.folder)

    def test_log_roundtrip(self):
        title = "John's Quest"
        vortex.compatibility_db(self.folder, title, "Wine", "Playable", "2005", "Low")
        self.assertEqual(vortex.compatibility_db(self.folder)[0][:5],
                         (title, "Wine", "Playable", "2005", "Low"))

    def test_restore(self):
        folder = self.folder / "saves"
        (folder / "slot").mkdir(parents=True)
        (folder / "slot" / "scores").write_bytes(b"42")
        z = self.folder / "saves.zip"
        vortex.backup(folder, z)
        target = self.folder / "restored"
        with self.assertRaises(ValueError):
            vortex.restore_saves(z, target, limit=1)
        self.assertEqual(vortex.restore_saves(z, target), 1)
        self.assertEqual((target / "slot" / "scores").read_bytes(), b"42")
        with self.assertRaises(FileExistsError):
            vortex.restore_saves(z, target)

    def test_unsafe_archive(self):
        for path in ("../escape", "/absolute", "C:/drive", "..\\escape"):
            z = self.folder / "bad.zip"
            with zipfile.ZipFile(z, "w") as archive:
                info = zipfile.ZipInfo()
                info.filename = path
                archive.writestr(info, "no")
            with self.assertRaises(ValueError):
                vortex.restore_saves(z, self.folder / "restored")
            self.assertFalse((self.folder / "restored").exists())

    def test_installer_never_picks_a_disk_action_itself(self):
        root = Path(__file__).parent
        settings = (root / "rootfs/etc/calamares/modules/partition.conf").read_text()
        self.assertIn("initialPartitioningChoice: none", settings)
        self.assertIn("prompt-install: true", (root / "rootfs/etc/calamares/settings.conf").read_text())
        self.assertIn("--debian-installer none", (root / "build.sh").read_text())

    def test_packages(self):
        packages = Path(__file__).with_name("packages.list").read_text().splitlines()
        for package in ("wine32:i386", "wine64", "dxvk-wine32:i386", "dxvk-wine64",
                        "libgl1-mesa-dri:i386", "mesa-vulkan-drivers:i386", "minigalaxy",
                        "chromium-bsu", "neverputt", "openttd", "openttd-opengfx"):
            self.assertIn(package, packages)
