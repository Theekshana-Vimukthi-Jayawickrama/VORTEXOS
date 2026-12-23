import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

import vortex_library as library


class LibraryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        self.root = Path(self.tmp.name) / "root"
        self.home.mkdir()
        self.root.mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def make_steam(self):
        steamapps = self.home / ".local/share/Steam/steamapps"
        (steamapps / "common/Example Game").mkdir(parents=True)
        (steamapps / "appmanifest_123.acf").write_text(
            '"AppState"\n{\n"appid" "123"\n"name" "Example Game"\n'
            '"installdir" "Example Game"\n"SizeOnDisk" "1073741824"\n}\n')
        # Manifest without installed files must be skipped.
        (steamapps / "appmanifest_999.acf").write_text(
            '"AppState"\n{\n"appid" "999"\n"name" "Ghost Game"\n'
            '"installdir" "Ghost Game"\n}\n')

    def test_steam_manifests(self):
        self.make_steam()
        entries = library.scan_library(self.home, self.root)
        self.assertEqual([e.title for e in entries], ["Example Game"])
        self.assertEqual(entries[0].source, "steam")
        self.assertEqual(entries[0].size_bytes, 1073741824)

    def test_steam_extra_library_folder(self):
        self.make_steam()
        extra = Path(self.tmp.name) / "extra"
        (extra / "steamapps/common/Second Game").mkdir(parents=True)
        (extra / "steamapps/appmanifest_456.acf").write_text(
            '"AppState"\n{\n"appid" "456"\n"name" "Second Game"\n'
            '"installdir" "Second Game"\n}\n')
        vdf = self.home / ".local/share/Steam/steamapps/libraryfolders.vdf"
        vdf.write_text('"libraryfolders"\n{\n"1"\n{\n"path" "%s"\n}\n}\n'
                       % extra)
        titles = [e.title for e in library.scan_library(self.home,
                                                        self.root)]
        self.assertEqual(titles, ["Example Game", "Second Game"])

    def test_lutris_epic_gog_native(self):
        db_dir = self.home / ".local/share/lutris"
        db_dir.mkdir(parents=True)
        db = sqlite3.connect(db_dir / "pga.db")
        db.execute("CREATE TABLE games (name TEXT, slug TEXT, "
                   "directory TEXT, installed INTEGER)")
        db.execute("INSERT INTO games VALUES ('Old Racer','old-racer',"
                   "'/games/old',1)")
        db.execute("INSERT INTO games VALUES ('Not Installed','no',"
                   "'',0)")
        db.commit()
        db.close()

        legendary = self.home / ".config/legendary"
        legendary.mkdir(parents=True)
        (legendary / "installed.json").write_text(json.dumps(
            {"abc": {"title": "Epic Adventure",
                     "install_path": "/games/epic"}}))

        (self.home / "GOG Games/Classic RPG").mkdir(parents=True)

        apps = self.root / "usr/share/applications"
        apps.mkdir(parents=True)
        (apps / "racer.desktop").write_text(
            "[Desktop Entry]\nName=Native Racer\n"
            "Categories=Game;SportsGame;\nExec=racer\n")
        (apps / "editor.desktop").write_text(
            "[Desktop Entry]\nName=Text Editor\n"
            "Categories=Utility;\nExec=editor\n")

        entries = library.scan_library(self.home, self.root)
        by_source = {(e.source, e.title) for e in entries}
        self.assertEqual(by_source, {
            ("lutris", "Old Racer"), ("epic", "Epic Adventure"),
            ("gog", "Classic RPG"), ("native", "Native Racer")})
        text = library.format_library(entries)
        self.assertIn("Installed games found: 4", text)

    def test_empty_and_broken_sources_do_not_raise(self):
        legendary = self.home / ".config/legendary"
        legendary.mkdir(parents=True)
        (legendary / "installed.json").write_text("{not json")
        entries = library.scan_library(self.home, self.root)
        self.assertEqual(entries, [])
        self.assertIn("No installed games", library.format_library([]))

    def test_build_installs_library_module(self):
        build = Path("build.sh").read_text()
        self.assertIn("/usr/local/lib/vortex/vortex_library.py", build)


if __name__ == "__main__":
    unittest.main()
