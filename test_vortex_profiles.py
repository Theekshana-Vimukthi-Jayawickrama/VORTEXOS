"""Per-game isolated profile tests."""
import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_profiles as profiles


class Slug(unittest.TestCase):
    def test_special_characters_and_traversal(self):
        self.assertEqual(profiles.slugify("Grand Theft Auto: Vice City!"),
                         "grand-theft-auto-vice-city")
        self.assertEqual(profiles.slugify("../../etc/passwd"), "etc-passwd")
        self.assertEqual(profiles.slugify("  Café Racer 2  "), "cafe-racer-2")
        for bad in ("", "   ", "!!!", None, 42, "x" * 121):
            with self.assertRaises(ValueError):
                profiles.slugify(bad)


class EnsureProfile(unittest.TestCase):
    def test_creates_isolated_private_prefix_lazily(self):
        with TemporaryDirectory() as tmp:
            profile = profiles.ensure_profile(tmp, "Need for Speed Underground")
            self.assertTrue(profile.prefix.is_dir())
            self.assertEqual(profile.prefix.stat().st_mode & 0o777, 0o700)
            self.assertTrue(profile.settings_path.is_file())
            self.assertEqual(profile.settings["renderer"], "auto")
            again = profiles.ensure_profile(tmp, "need for speed underground")
            self.assertEqual(again.slug, profile.slug)

    def test_existing_shared_prefix_untouched(self):
        with TemporaryDirectory() as tmp:
            shared = Path(tmp) / "VortexWine"
            shared.mkdir(mode=0o700)
            save = shared / "savegame.dat"
            save.write_bytes(b"precious")
            profiles.ensure_profile(tmp, "Some Game")
            self.assertEqual(save.read_bytes(), b"precious")
            self.assertEqual(sorted(p.name for p in shared.iterdir()),
                             ["savegame.dat"])

    def test_slug_collision_gets_suffix_not_overwrite(self):
        with TemporaryDirectory() as tmp:
            first = profiles.ensure_profile(tmp, "Game!")
            second = profiles.ensure_profile(tmp, "Game?")
            third = profiles.ensure_profile(tmp, "Game")
            self.assertEqual((first.slug, second.slug, third.slug),
                             ("game", "game-2", "game-3"))
            self.assertNotEqual(first.prefix, second.prefix)

    def test_symlink_refused(self):
        with TemporaryDirectory() as tmp:
            root = profiles.profiles_root(tmp)
            elsewhere = Path(tmp) / "elsewhere"
            elsewhere.mkdir()
            (root / "evil-game").symlink_to(elsewhere)
            with self.assertRaises(ValueError):
                profiles.ensure_profile(tmp, "Evil Game")

    def test_settings_round_trip_and_validation(self):
        with TemporaryDirectory() as tmp:
            profile = profiles.ensure_profile(
                tmp, "Old Racer", {"api": "dx9", "fps_cap": 30,
                                   "virtual_desktop": "1024x768"})
            profiles.save_settings(profile, {"renderer": "wined3d",
                                             "overlay": True})
            loaded = profiles.list_profiles(tmp)[0]
            self.assertEqual(loaded.settings["renderer"], "wined3d")
            self.assertEqual(loaded.settings["fps_cap"], 30)
            for bad in ({"renderer": "magic"}, {"api": "dx99"},
                        {"fps_cap": 5}, {"fps_cap": True},
                        {"virtual_desktop": "big"}, {"unknown": 1}):
                with self.assertRaises(ValueError):
                    profiles.save_settings(profile, bad)

    def test_corrupt_settings_fall_back_to_defaults(self):
        with TemporaryDirectory() as tmp:
            profile = profiles.ensure_profile(tmp, "Broken Game")
            profile.settings_path.write_text("{not json")
            loaded = profiles.ensure_profile(tmp, "Broken Game")
            self.assertEqual(loaded.settings, profiles.DEFAULT_SETTINGS)
            profile.settings_path.write_text(json.dumps(
                {"title": "Broken Game", "settings": {"renderer": "magic"}}))
            loaded = profiles.list_profiles(tmp)[0]
            self.assertEqual(loaded.settings["renderer"], "auto")

    def test_list_profiles_empty_and_sorted(self):
        with TemporaryDirectory() as tmp:
            self.assertEqual(profiles.list_profiles(tmp), [])
            profiles.ensure_profile(tmp, "Zebra Game")
            profiles.ensure_profile(tmp, "Alpha Game")
            self.assertEqual([p.title for p in profiles.list_profiles(tmp)],
                             ["Alpha Game", "Zebra Game"])


class BuildIntegration(unittest.TestCase):
    def test_build_sh_installs_profiles_module(self):
        build = (Path(__file__).parent / "build.sh").read_text()
        self.assertIn("vortex_profiles.py", build)
        self.assertIn("/usr/local/lib/vortex/vortex_profiles.py", build)


if __name__ == "__main__":
    unittest.main()
