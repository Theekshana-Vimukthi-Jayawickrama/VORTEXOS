import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import vortex_admin as admin
import vortex_recovery as recovery

ROOT = Path(__file__).parent
CATALOG = ROOT / "rootfs/usr/share/vortex/software.json"


class Admin(unittest.TestCase):
    def test_catalogue_is_valid_and_strict(self):
        items = admin.catalog(CATALOG)
        self.assertIn("steam", items)
        with TemporaryDirectory() as tmp:
            for change in ({"targets": ["-o=Evil"]}, {"targets": ["a; rm"]}, {"targets": []},
                           {"kind": "shell"}, {"id": "../x"}):
                bad = dict(items["steam"], **change)
                path = Path(tmp) / "c.json"
                path.write_text(json.dumps({"software": [bad]}))
                with self.assertRaises(admin.AdminError):
                    admin.catalog(path)

    def test_software_only_by_catalogue_id(self):
        calls, items = [], admin.catalog(CATALOG)
        admin.act("install", "steam", calls.append, items, live=False)
        self.assertIn("--no-remove", calls[-1])
        self.assertEqual(calls[-1][-1], "steam-installer")
        for bad in ("bash", "steam-installer", "-y", None):
            with self.assertRaises(admin.AdminError):
                admin.act("install", bad, calls.append, items, live=False)

    def test_chrome_brings_and_removes_its_source(self):
        items = admin.catalog(CATALOG)
        with TemporaryDirectory() as tmp:
            target = Path(tmp) / "google-chrome.sources"
            with patch.object(admin, "SOURCES", {"google-chrome": target}), \
                    patch.object(admin, "SHIPPED", ROOT / "rootfs/usr/share/vortex"):
                admin.act("install", "chrome", lambda argv: None, items, live=False)
                text = target.read_text()
                self.assertIn("Signed-By: /usr/share/vortex/google-linux.asc", text)
                self.assertIn("https://dl.google.com", text)
                target.write_text("kept by Chrome")

                def broken(argv):
                    raise admin.AdminError("offline")
                with self.assertRaises(admin.AdminError):
                    admin.act("install", "chrome", broken, items, live=False)
                self.assertEqual(target.read_text(), "kept by Chrome")
                admin.act("remove", "chrome", lambda argv: None, items, live=False)
                self.assertFalse(target.exists())

                def fail(argv):
                    raise admin.AdminError("offline")
                with self.assertRaises(admin.AdminError):
                    admin.act("install", "chrome", fail, items, live=False)
                self.assertFalse(target.exists())

    def test_live_system_refuses_changes(self):
        for action in ("install", "remove", "update", "restore", "snapshot"):
            with self.assertRaises(admin.AdminError):
                admin.act(action, "steam", None, {}, live=True)
        self.assertTrue(admin.is_live("BOOT_IMAGE=/live/vmlinuz boot=live quiet"))
        self.assertFalse(admin.is_live("root=UUID=1 quiet"))

    def test_command_line_is_fixed(self):
        for argv in (["x"], ["x", "shell"], ["x", "update", "extra"], ["x", "install"]):
            with self.assertRaises(admin.AdminError):
                admin.main(argv)

    def test_update_makes_restore_point_before_upgrade(self):
        order = []
        with patch.object(admin, "safety_point", lambda c: order.append("point")), \
                patch.object(admin, "update_grub", lambda: order.append("grub")), \
                patch.object(admin.os, "access", return_value=False):
            admin.act("update", None, lambda argv: order.append(argv[-1]), {}, live=False)
        self.assertLess(order.index("point"), order.index("dist-upgrade"))
        self.assertEqual(order[-1], "grub")

    def test_progress_text_is_plain(self):
        for argv, text in ((admin.APT + ["-qq", "update"], "Looking"), (admin.APT + ["-y", "dist-upgrade"], "updates"),
                           (["/usr/bin/flatpak", "install", "x"], "installing"), (["/x"], "Working")):
            self.assertIn(text, admin.describe(argv))
            self.assertNotIn("/usr", admin.describe(argv))

    def test_upgrade_parser(self):
        text = ("Inst libc6 [2.41-12] (2.41-13 Debian:13.8/stable, Debian-Security:13/stable-security [amd64])\n"
                "Inst newpkg (1.0 Debian:13.8/stable [amd64])\nConf libc6 (2.41-13 x)\n")
        self.assertEqual([(u["package"], u["security"]) for u in admin.upgradable(text)],
                         [("libc6", True), ("newpkg", False)])


MOUNTS = "29 1 0:26 /{sub} / rw,relatime shared:1 - btrfs /dev/sda2 rw,compress=zstd:1\n"


class Recovery(unittest.TestCase):
    def test_only_vortex_btrfs_layout(self):
        self.assertEqual(recovery.root_device(MOUNTS.format(sub="@")), ("/dev/sda2", "@"))
        self.assertEqual(recovery.root_device(MOUNTS.format(sub="@snapshots/x"))[1], "@snapshots/x")
        self.assertIsNone(recovery.root_device(MOUNTS.format(sub="other")))
        self.assertIsNone(recovery.root_device("1 1 8:1 / / rw - ext4 /dev/sda1 rw\n"))

    def test_fstab_changes_only_root(self):
        text = ("# <file system>\nUUID=a / btrfs defaults,subvol=/@,noatime 0 0\n"
                "UUID=a /home btrfs subvol=/@home 0 0\nUUID=b /boot/efi vfat umask=0077 0 2\n")
        out = recovery.point_fstab(text, "@snapshots/20261223-101500")
        self.assertIn("defaults,noatime,subvol=/@snapshots/20261223-101500", out)
        self.assertIn("UUID=a /home btrfs subvol=/@home 0 0", out)
        back = recovery.point_fstab(out, "@").splitlines()[1].split()
        self.assertEqual(back[3], "defaults,noatime,subvol=/@")

    def test_names_cannot_escape(self):
        with TemporaryDirectory() as tmp:
            volume = recovery.Volume("/dev/null", tmp)
            (Path(tmp) / "@snapshots/20261223-101500").mkdir(parents=True)
            volume.path("20261223-101500")
            for bad in ("../@", "@", "", "20261223-101500/..", "20261223-101501"):
                with self.assertRaises(recovery.RecoveryError):
                    volume.path(bad)

    def test_grub_entries(self):
        with TemporaryDirectory() as tmp:
            volume = recovery.Volume("/dev/null", tmp)
            boot = Path(tmp) / "@snapshots/20261223-101500-auto/boot"
            boot.mkdir(parents=True)
            (Path(tmp) / "@snapshots/20261223-090000").mkdir()   # no kernel: skipped
            for version in ("6.12.9-amd64", "6.12.122-amd64"):
                (boot / f"vmlinuz-{version}").write_text("")
                (boot / f"initrd.img-{version}").write_text("")
            info = boot.parent / recovery.INFO
            info.parent.mkdir()
            info.write_text(json.dumps({"comment": "Before 'x' {update}"}))
            text = recovery.grub_entries(volume, "abcd")
        self.assertEqual(text.count("menuentry '"), 1)
        self.assertIn("vmlinuz-6.12.122-amd64", text)
        self.assertIn("rootflags=subvol=@snapshots/20261223-101500-auto", text)
        self.assertIn("Before x update' --class", text)


if __name__ == "__main__":
    unittest.main()
