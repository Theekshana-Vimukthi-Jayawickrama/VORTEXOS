import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_admin as admin
import vortex_apps as apps

ROOT = Path(__file__).parent
SHOWN = """Package: kdenlive
Section: video
Depends: kdenlive-data (= 1), libqt6widgets6
Description-en: non-linear video editor
 long text
Tag: implemented-in::c++, interface::graphical,
 interface::x11, role::program

Package: kdenlive-data
Section: video
Description-en: video editor data
Tag: role::app-data

Package: gdm3
Section: gnome
Provides: x-display-manager
Depends: libgtk-3-0t64
Description-en: login screen

Package: newthing
Section: graphics
Depends: libgtk-4-1 (>= 4)
Description-en: draws pictures

Package: postgresql
Section: database
Description-en: database server
"""


class Search(unittest.TestCase):
    def test_only_programs_with_windows(self):
        found = apps.records(SHOWN)
        self.assertEqual([n for n in found if apps.is_app(found[n])], ["kdenlive", "newthing"])
        self.assertIn("interface::x11", found["kdenlive"]["Tag"])

    def test_debian_search(self):
        asked = []

        def ask(args):
            asked.append(args)
            return SHOWN if args[0] == "show" else (
                "kdenlive - video editor\nkdenlive-data - x\ngdm3 - x\nnewthing - x\npostgresql - x\n-o=evil - x\n")
        result = apps.debian("Video (editor) -o", ask)
        self.assertEqual([a["id"] for a in result], ["debian:kdenlive", "debian:newthing"])
        self.assertEqual(result[0]["summary"], "Non-linear video editor")
        self.assertEqual(asked[0][:2], ["search", "--"])             # words can never be options
        self.assertNotIn("-o=evil", asked[1])
        self.assertEqual(apps.debian(" ", ask), [])

    def test_flathub_answers_are_checked(self):
        good = {"app_id": "org.kde.kdenlive", "name": "Kdenlive", "summary": "Video editor", "arches": ["x86_64"],
                "type": "desktop-application", "verification_verified": True}
        hits = [good, dict(good, app_id="--evil.a.b"), dict(good, app_id="a.b.c; rm"), dict(good, arches=["aarch64"]),
                dict(good, type="runtime"), {}]
        sent = []
        found = apps.flathub("video", lambda url, data: sent.append(data) or {"hits": hits})
        self.assertEqual([a["id"] for a in found], ["flathub:org.kde.kdenlive"])
        self.assertEqual(sent, [{"query": "video"}])                 # nothing but the words


class Install(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path, self.calls = Path(folder.name) / "vortex/apps.json", []

    def do(self, install, what, plan=(["kdenlive"], [])):
        def ask(args):                   # like apt-cache: only the packages asked for
            blocks = (SHOWN + "\nPackage: xfwm4\nSection: xfce\nProvides: x-window-manager\n").split("\n\n")
            return "\n\n".join(b for b in blocks if b.splitlines()[0].split()[1] in args)
        admin.any_app(install, what, self.calls.append, ask, lambda name: plan, self.path)

    def test_install_and_remove(self):
        self.do(True, "debian:kdenlive")
        self.assertIn(admin.APT + ["-y", "--no-remove", "install", "--no-install-recommends", "kdenlive"], self.calls)
        self.assertEqual(json.loads(self.path.read_text()), ["kdenlive"])
        self.do(False, "debian:kdenlive")
        self.assertEqual(self.calls[-1][-2:], ["remove", "kdenlive"])
        self.assertEqual(apps.added(self.path), [])

    def test_refuses_everything_else(self):
        for install, what in ((True, "debian:gdm3"), (True, "debian:postgresql"), (True, "debian:-oX"), (True, "debian:nothere"),
                              (True, "debian:a b"), (True, "flathub:--x.y.z"), (True, "flathub:x"), (True, "kdenlive"),
                              (True, "file:/tmp/x.deb"), (True, None), (False, "debian:bash"), (False, "debian:kdenlive")):
            with self.assertRaises(admin.AdminError, msg=what):
                self.do(install, what)
        self.assertTrue(all(c == admin.APT + ["update"] for c in self.calls), self.calls)

    def test_keeps_the_desktop(self):
        for plan in ((["kdenlive", "sddm"], []), (["kdenlive"], ["icewm"]), (["kdenlive", "xfwm4"], [])):
            with self.assertRaises(admin.AdminError):
                self.do(True, "debian:kdenlive", plan)

    def test_what_was_here_before_is_not_removable(self):
        self.do(True, "debian:kdenlive", ([], []))
        self.assertEqual(apps.added(self.path), [])

    def test_flathub(self):
        self.do(True, "flathub:org.kde.kdenlive")
        self.assertEqual(self.calls[-1][-2:], ["flathub", "org.kde.kdenlive"])


class CleanUp(unittest.TestCase):
    def test_every_app_start_cleans_up_afterwards(self):
        """Every scope in the background group ends with vortex-tidy."""
        for name in ("rootfs/etc/X11/icewm/toolbar", "rootfs/etc/X11/icewm/menu", "rootfs/usr/local/bin/vortex-browser",
                     "vortex_system.py"):
            text = (ROOT / name).read_text(encoding="utf-8")
            self.assertGreater(text.count("vortex-background.slice"), 0, name)
            self.assertEqual(text.count("--slice=vortex-background.slice"), text.count("OnSuccess=vortex-tidy.service"), name)


if __name__ == "__main__":
    unittest.main()
