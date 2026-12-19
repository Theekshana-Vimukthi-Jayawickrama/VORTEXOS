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

    def test_nonstream(self):
        self.assertEqual(vortex.command("Neverball", False, True),
                         ["/usr/games/gamemoderun", "/usr/games/neverball"])

    def test_stream(self):
        self.assertEqual(vortex.command("Neverball", True, True), ["/usr/games/neverball"])
        self.assertEqual(vortex.command("OBS Studio", True, True), ["/usr/bin/obs"])

    def test_no_gamemode(self):
        self.assertEqual(vortex.command("Neverball", False, False), ["/usr/games/neverball"])

    def test_no_obs(self):
        with self.assertRaises(ValueError):
            vortex.command("OBS Studio", False, True)

    def test_unknown_input(self):
        with self.assertRaises(KeyError):
            vortex.command("anything; echo", True, True)

    def test_memory(self):
        with patch.object(vortex.Path, "read_text", return_value="MemTotal: 4096 kB\nMemAvailable: 2048 kB"):
            self.assertEqual(vortex.memory(), "2 MiB available  /  4 MiB")


if __name__ == "__main__":
    unittest.main()
