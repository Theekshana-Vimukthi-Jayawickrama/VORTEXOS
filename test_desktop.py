"""Static checks on the desktop, installer and policy files."""
import ast
import json
import re
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

import vortex_admin
import vortex_system

ROOT = Path(__file__).parent
FS = ROOT / "rootfs"


def text(path):
    return (FS / path).read_text(encoding="utf-8")


class Desktop(unittest.TestCase):
    def test_python_files_parse(self):
        for path in ROOT.glob("*.py"):
            ast.parse(path.read_text(encoding="utf-8"))

    def test_menu_entries_open_existing_windows(self):
        shell = (ROOT / "vortex_shell.py").read_text(encoding="utf-8")
        windows = set(re.findall(r'"(\w+)": [A-Z]\w+', shell[shell.index("WINDOWS = {"):].split("}")[0]))
        self.assertGreaterEqual(windows, {"start", "quick", "settings", "tasks", "software",
                                          "updates", "recovery", "welcome"})
        windows |= {"games", "modes", "backup", "switch"}        # loaded from their own files only when opened
        used = set()
        for path in list((FS / "usr/share/applications").glob("*.desktop")) + [
                FS / "etc/X11/icewm/keys", FS / "etc/X11/icewm/toolbar"]:
            used |= set(re.findall(r"vortex-shell (\w+)", path.read_text(encoding="utf-8")))
        self.assertLessEqual(used, windows)
        for page in re.findall(r'\("(\w+)", "[^"]+", "[\w-]+"\)', shell[shell.index("PAGES = "):shell.index("def __init__(self, app, page=")]):
            self.assertIn(f"def page_{page}(", shell)

    def test_gtk4_apps(self):
        """Calls that GTK 4 removed fail only while the window is drawn, so look for them here."""
        for path in [*(ROOT / "vortex_island").glob("*.py"), *(ROOT / "vortex_files").glob("*.py")]:
            code = path.read_text(encoding="utf-8")
            for gone in (".queue_draw_area(", ".show_all(", ".pack_start(", "Gtk.main("):
                self.assertNotIn(gone, code, path.name)
        shell = (ROOT / "vortex_shell.py").read_text(encoding="utf-8")
        self.assertNotIn('"-m", "vortex_island"', shell)      # python would not find it
        startup = (ROOT / "rootfs/etc/X11/icewm/startup").read_text(encoding="utf-8")
        self.assertNotIn("vortex-island", startup)            # 73 MB that nothing uses yet

    def test_start_menu_gives_way_to_a_shortcut(self):
        """Win+M also presses Win. The function is run alone, because this PC may have no GTK."""
        import tempfile
        shell = (ROOT / "vortex_shell.py").read_text(encoding="utf-8")
        code = shell[shell.index("def opened_since("):shell.index("def main(argv):")]
        space = {"Path": Path}
        exec(code, space)
        with tempfile.TemporaryDirectory() as folder:
            def program(pid, name, when, *words):
                (Path(folder) / str(pid)).mkdir(exist_ok=True)
                (Path(folder) / str(pid) / "stat").write_text(f"{pid} ({name}) S " + "0 " * 18 + f"{when} 0\n")
                (Path(folder) / str(pid) / "cmdline").write_bytes(b"\0".join(w.encode() for w in ("python3", name, *words)))
            program(50, "vortex-shell", 1000, "start")
            program(40, "vortex-shell", 900, "settings")            # was open before
            program(60, "firefox (x) y", 1100)
            program(61, "vortex-shell", 1100, "start")              # Win pressed twice
            self.assertFalse(space["opened_since"](50, folder))
            program(51, "vortex-shell", 1000, "switch")
            self.assertTrue(space["opened_since"](50, folder))
            self.assertFalse(space["opened_since"](99, folder))

    def test_shell_actions_are_allowed_admin_actions(self):
        shell = (ROOT / "vortex_shell.py").read_text(encoding="utf-8")
        for name in re.findall(r'self\.admin\(\["([\w-]+)"', shell):
            self.assertIn(name, vortex_admin.ACTIONS)

    def test_password_never_on_command_line(self):
        shell = (ROOT / "vortex_shell.py").read_text(encoding="utf-8")
        self.assertIn('input=password + "\\n"', shell)
        self.assertNotIn('"password", password', shell)

    def test_software_catalogue(self):
        items = vortex_admin.catalog(FS / "usr/share/vortex/software.json")
        for item in items.values():
            for key in ("name", "group", "icon", "summary"):
                self.assertTrue(item[key], item["id"])

    def test_no_background_programs_from_desktop(self):
        session = (ROOT / "vortex_session.py").read_text(encoding="utf-8")
        # Only the screen reader, and only for a user who turned it on.
        self.assertEqual(re.findall(r'spawn\(\["(/usr/bin/[\w-]+)"', session), ["/usr/bin/systemctl"])
        self.assertRegex(session, r'if settings\["screen_reader"\]:\n\s+spawn\(\["/usr/bin/systemctl", "--user", "start", "vortex-screen-reader')

    def test_gaming_mode_hooks(self):
        ini = text("etc/gamemode.ini")
        self.assertIn("start=/usr/local/bin/vortex-boost start", ini)
        self.assertIn("end=/usr/local/bin/vortex-boost end", ini)
        # Without the group GameMode's CPU boost silently does nothing.
        self.assertIn("name: gamemode", text("etc/calamares/modules/users.conf"))
        self.assertIn("render,input,gamemode", (ROOT / "build.sh").read_text())
        self.assertIn("groupadd --system gamemode", (ROOT / "tools/image-hook.sh").read_text())


class Policies(unittest.TestCase):
    def test_only_harmless_actions_need_no_password(self):
        free = set()
        for path in (FS / "usr/share/polkit-1/actions").glob("*.policy"):
            for action in ET.parse(path).getroot().iter("action"):
                self.assertEqual(action.find("defaults/allow_any").text, "no")
                if action.find("defaults/allow_active").text == "yes":
                    free.add(action.get("id"))
        self.assertEqual(free, {"org.vortex.probe", "org.vortex.netboost"})

    def test_live_rule_is_limited_and_removed(self):
        rule = text("usr/share/polkit-1/rules.d/49-vortex-live.rules")
        self.assertIn("boot=live", rule)
        self.assertEqual(re.findall(r'action.id == "([^"]+)"', rule), ["com.github.calamares.calamares.pkexec.run"])
        self.assertIn("49-vortex-live.rules", text("usr/local/lib/vortex/vortex-finish-install"))

    def test_netboost_takes_only_two_words(self):
        script = text("usr/local/lib/vortex/vortex-netboost")
        self.assertIn("*) exit 2", script)
        self.assertNotIn("$2", script)


class Installer(unittest.TestCase):
    def test_every_step_is_configured(self):
        settings = text("etc/calamares/settings.conf")
        steps = re.findall(r"^  - ([\w@]+)$", settings, re.M)
        for step in ("partition", "mount", "unpackfs", "users", "bootloader", "umount"):
            self.assertIn(step, steps)
        self.assertLess(steps.index("shellprocess@vortex"), steps.index("bootloader"))
        for name in ("welcome", "partition", "mount", "unpackfs", "users", "bootloader"):
            self.assertTrue((FS / f"etc/calamares/modules/{name}.conf").is_file())

    def test_first_user_is_administrator(self):
        users = text("etc/calamares/modules/users.conf")
        groups = re.search(r"^defaultGroups: \[(.*)\]", users, re.M)[1]
        self.assertIn("sudo", [g.strip() for g in groups.split(",")])
        self.assertIn("setRootPassword: false", users)

    def test_layout_matches_recovery(self):
        mount = text("etc/calamares/modules/mount.conf")
        self.assertIn("{ mountPoint: /, subvolume: /@ }", mount)
        self.assertIn("{ mountPoint: /home, subvolume: /@home }", mount)

    def test_dual_boot(self):
        self.assertIn("GRUB_DISABLE_OS_PROBER=false", text("etc/default/grub.d/50-vortex.cfg"))
        packages = (ROOT / "packages.list").read_text().split()
        for name in ("os-prober", "ntfs-3g", "shim-signed", "grub-efi-amd64-signed", "grub-pc-bin"):
            self.assertIn(name, packages)

    def test_version_everywhere(self):
        import vortex
        self.assertIn(f'version: "{vortex.VERSION}"', text("etc/calamares/branding/vortex/branding.desc"))
        self.assertIn(f"version={vortex.VERSION}\n", (ROOT / "build.sh").read_text())


if __name__ == "__main__":
    unittest.main()
