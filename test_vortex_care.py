"""Update reminder, backup and accessibility (0.10)."""
import json
import lzma
import os
import shutil
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_access as access
import vortex_backup as backup
import vortex_system as system
import vortex_updates as updates

ROOT = Path(__file__).resolve().parent
LIST = lzma.compress(b"Package: openssl\nVersion: 3.5-2\nArchitecture: amd64\n\nPackage: firefox-esr\nVersion: 140.9\n\nPackage: other\nVersion: 1\n")


class Reminder(unittest.TestCase):
    def check(self, folder, now, get, have, lists="/nowhere"):
        shown = []
        words = updates.check(now, Path(folder), get, lambda: have, lambda *w: shown.append(w), lambda a, b: a > b, lists)
        return words, shown

    def test_one_reminder_and_one_look_a_day(self):
        have, asked = {"openssl": "3.5-1", "firefox-esr": "140.9"}, []

        def get(url, tag):
            asked.append((url, tag))
            return (None, tag) if tag else (LIST, '"x"')
        with TemporaryDirectory() as folder:
            words, shown = self.check(folder, 1e9, get, have)
            self.assertEqual(len(shown), 1)
            self.assertIn("1 security update is ready", shown[0][0])
            self.assertTrue(asked[0][0].startswith("https://security.debian.org/"))
            self.assertEqual(self.check(folder, 1e9 + 3600, get, have), ("checked today", []))
            self.assertEqual(len(asked), 1)
            # Next day: the list did not change, the same fix is not mentioned again.
            self.assertEqual(self.check(folder, 1e9 + 90000, get, have)[1], [])
            self.assertEqual(asked[1][1], '"x"')
            # After a week it is.
            self.assertEqual(len(self.check(folder, 1e9 + 8 * 86400, get, have)[1]), 1)
            self.assertEqual(self.check(folder, 1e9 + 9 * 86400, get, {"openssl": "3.5-2"})[1], [])

    def test_offline_is_not_counted_as_checked(self):
        def offline(*_):
            raise OSError("no network")
        with TemporaryDirectory() as folder:
            with self.assertRaises(OSError):
                self.check(folder, 1e9, offline, {})
            self.assertEqual(updates.load(Path(folder)), {})

    def test_reminds_after_a_month_without_updates(self):
        now = 1e9
        self.assertIsNone(updates.reminder([], {}, now, now - 5 * 86400))
        self.assertIn("month", updates.reminder([], {}, now, now - 40 * 86400)[0])
        self.assertIsNone(updates.reminder([], {"told_at": now - 86400}, now, now - 40 * 86400))

    def test_metered(self):
        for text, answer in (("yes\n\nno\n", True), ("yes (guessed)\n", True), ("no (guessed)\n\nunknown\n", False), ("", False)):
            self.assertEqual(updates.metered(lambda *_: (0, text)), answer, text)

    def test_it_only_looks(self):
        source = (ROOT / "vortex_updates.py").read_text(encoding="utf-8")
        for word in ("apt-get", "pkexec", "sudo", "hostname", "machine-id"):
            self.assertNotIn(word, source)


class Backup(unittest.TestCase):
    def test_only_outside_drives(self):
        tree = {"blockdevices": [
            {"path": "/dev/nvme0n1", "tran": "nvme", "rm": False, "hotplug": False, "children": [
                {"path": "/dev/nvme0n1p3", "fstype": "ntfs", "size": 9, "rm": False, "hotplug": False}]},
            {"path": "/dev/sdb", "tran": "usb", "rm": True, "hotplug": True, "model": "Stick ", "children": [
                {"path": "/dev/sdb1", "fstype": "exfat", "size": 64, "fsavail": "50", "mountpoint": "/media/a/x", "rm": True}]},
            {"path": "/dev/sdc", "tran": "usb", "rm": True, "fstype": "iso9660", "mountpoint": "/run/live/medium", "size": 1}]}
        found = backup.drives(lambda _c: (0, json.dumps(tree)))
        self.assertEqual([(d["path"], d["name"], d["free"], d["mount"]) for d in found], [("/dev/sdb1", "Stick", 50, "/media/a/x")])
        self.assertEqual(backup.drives(lambda _c: (1, "broken")), [])

    def test_place_must_be_outside_home(self):
        with TemporaryDirectory() as folder:
            home = Path(folder) / "home/me"
            (home / "Documents").mkdir(parents=True)
            for bad in (home, home / "Documents", Path(folder)):
                with self.assertRaises(backup.BackupError):
                    backup.check_place(bad, home)
            (Path(folder) / "usb").mkdir()
            self.assertTrue(backup.check_place(Path(folder) / "usb", home))

    def test_messages(self):
        self.assertIsNone(backup.result(0, []))
        self.assertIsNone(backup.result(24, []))
        self.assertIn("full", backup.result(11, []))
        self.assertIn("full", backup.result(23, ['rsync: write failed on "x": No space left on device (28)']))
        self.assertIn(": a?.txt. ", backup.result(23, ['rsync: [receiver] mkstemp "/media/u/.a?.txt.a1B2c3" failed: Invalid argument (22)']))
        self.assertIn("connected", backup.result(10, []))
        self.assertIn("connected", backup.result(-15, []))
        self.assertEqual(backup.percent("  31,457,280  87%  120.00MB/s    0:00:01"), 87)
        self.assertIsNone(backup.percent("rsync: 50% of"))

    @unittest.skipUnless(shutil.which("rsync"), "rsync not installed")
    def test_backup_and_restore_lose_nothing(self):
        def go(command):
            return subprocess.run(command[command.index(backup.RSYNC):], capture_output=True, text=True, check=True)
        with TemporaryDirectory() as folder:
            home, usb = Path(folder) / "me", Path(folder) / "usb"
            files = backup.place(usb, home) / "files"
            for path in (home / ".config", home / ".cache", home / "Docs", files):
                path.mkdir(parents=True)
            for name, words in (("Docs/a", "old"), ("Docs/b", "b"), (".config/app", "set"), (".cache/c", "junk")):
                (home / name).write_text(words)
            go(backup.backup_command(usb, True, True, home, 0))
            self.assertEqual((files / ".config/app").read_text(), "set")
            self.assertFalse((files / ".cache").exists())
            (home / "Docs/a").write_text("newer text")
            (home / "Docs/b").unlink()
            # Without app settings: those already on the drive stay there.
            go(backup.backup_command(usb, False, True, home, 1e9))
            self.assertEqual((files / ".config/app").read_text(), "set")
            self.assertFalse((files / "Docs/b").exists())
            older = {p.name: p.read_text() for p in (files.parent / "older").rglob("*") if p.is_file()}
            self.assertEqual(older, {"a": "old", "b": "b"})
            (home / "Docs/a").write_text("mine")
            shutil.rmtree(home / ".config")
            go(backup.restore_command(usb, True, home))
            self.assertEqual((home / "Docs/a").read_text(), "mine")
            self.assertEqual((home / ".config/app").read_text(), "set")

    def test_installation_number(self):
        with TemporaryDirectory() as folder:
            first = backup.own_id(folder)
            self.assertEqual(first, backup.own_id(folder))
            self.assertIn("/.local/state/vortex/backup.json", backup.SKIP)   # never restored onto another PC


class Access(unittest.TestCase):
    def test_contrast_keeps_the_users_own_css(self):
        mine = "window { color: red; }\n"
        on = access.with_contrast(mine, True)
        self.assertTrue(on.startswith(mine))
        self.assertEqual(access.with_contrast(on, True), on)
        self.assertEqual(access.with_contrast(on, False), mine)
        self.assertEqual(access.with_contrast(on + "label { color: blue; }\n", False), mine + "label { color: blue; }\n")
        self.assertEqual(access.with_contrast("", False), "")

    def test_text_size(self):
        self.assertEqual(access.resources(100), "Xft.dpi: 96\nXcursor.size: 24\n")
        self.assertEqual(access.resources(150), "Xft.dpi: 144\nXcursor.size: 36\n")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "settings.json"
            path.write_text('{"text_size": 900}')
            self.assertEqual(system.load_settings(path)["text_size"], 100)

    def test_nothing_runs_while_it_is_off(self):
        hook = (ROOT / "tools/image-hook.sh").read_text(encoding="utf-8")
        self.assertIn("--global mask at-spi-dbus-bus.service", hook)
        self.assertIn("--global disable speech-dispatcher.socket", hook)
        for name in ("vortex-screen-reader", "vortex-a11y-bus"):
            self.assertNotIn("[Install]", (ROOT / f"rootfs/usr/lib/systemd/user/{name}.service").read_text())


class Encryption(unittest.TestCase):
    def text(self, path):
        return (ROOT / path).read_text(encoding="utf-8")

    def test_grub_can_open_what_the_installer_makes(self):
        self.assertIn("luksGeneration: luks1", self.text("rootfs/etc/calamares/modules/partition.conf"))
        finish = self.text("rootfs/usr/local/lib/vortex/vortex-finish-install")
        self.assertIn("GRUB_ENABLE_CRYPTODISK=y", finish)
        self.assertIn("UMASK=0077", finish)              # the start image holds the key
        steps = self.text("rootfs/etc/calamares/settings.conf")
        order = [steps.index(f"\n  - {s}", steps.index("- exec:")) for s in
                 ("partition", "luksbootkeyfile", "fstab", "shellprocess@vortex", "bootloader")]
        self.assertEqual(order, sorted(order))
        self.assertIn("\ncryptsetup-initramfs\n", self.text("packages.list"))


if __name__ == "__main__":
    unittest.main()
