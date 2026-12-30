"""Static checks on the files that go into the image."""
import fnmatch
import json
import re
import shlex
import subprocess
import unittest
from pathlib import Path

import vortex
import vortex_hw

ROOT = Path(__file__).parent
FS = ROOT / "rootfs"


def recipe():
    """The build script plus the hook it runs inside the image."""
    return text("build.sh") + text("tools/image-hook.sh")


def text(path):
    return (ROOT / path).read_text(encoding="utf-8")


class LineEndings(unittest.TestCase):
    def test_no_crlf_in_tracked_files(self):
        try:
            files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True,
                                   text=True, check=True).stdout.split()
        except (OSError, subprocess.CalledProcessError):
            self.skipTest("git not available")
        for name in files:
            if name.endswith((".png", ".jpg")):
                continue        # binary
            data = (ROOT / name).read_bytes()
            self.assertNotIn(b"\r", data, name)


class Memory(unittest.TestCase):
    def test_zram(self):
        conf = text("zram-generator.conf")
        self.assertIn("zram-size = min(ram, 8192)", conf)
        self.assertIn("compression-algorithm = zstd", conf)
        self.assertEqual(vortex_hw.ZRAM_CAP_MIB, 8192)

    def test_sysctl_values(self):
        values = dict(line.replace(" ", "").split("=") for line in
                      text("rootfs/etc/sysctl.d/90-vortex-zram.conf").splitlines()
                      if line and not line.startswith("#"))
        self.assertTrue(150 <= int(values["vm.swappiness"]) <= 200)
        self.assertEqual(values["vm.page-cluster"], "0")
        # Measured: 125 reserved ~3.75% of RAM at idle; kernel default kept.
        self.assertNotIn("vm.watermark_scale_factor", values)
        self.assertEqual(values["vm.watermark_boost_factor"], "0")

    def test_mglru(self):
        self.assertIn("w- /sys/kernel/mm/lru_gen/enabled - - - - y",
                      text("rootfs/usr/lib/tmpfiles.d/vortex-mglru.conf"))

    def test_memory_protection_chain(self):
        # systemd nests vortex-game.slice in vortex.slice; both need protection.
        self.assertIn("MemoryLow=65%", text("rootfs/usr/lib/systemd/user/vortex.slice"))
        game = text("rootfs/usr/lib/systemd/user/vortex-game.slice")
        self.assertRegex(game, r"\nMemoryLow=\d+%\n")
        self.assertNotRegex(game, r"\nMemoryMin=")
        for unit in ("user.slice.d", "user-.slice.d", "user@.service.d"):
            self.assertIn("MemoryLow=75%", text(f"rootfs/usr/lib/systemd/system/{unit}/50-vortex.conf"))

    def test_earlyoom_args_survive_systemd_splitting(self):
        line = next(l for l in text("rootfs/etc/default/earlyoom").splitlines()
                    if l.startswith("EARLYOOM_ARGS="))
        args = line.split("=", 1)[1].strip('"').split()
        self.assertNotIn("'", line.split("=", 1)[1])
        prefer = args[args.index("--prefer") + 1]
        avoid = args[args.index("--avoid") + 1]
        for name in ("Isolated Web Co", "firefox-esr", "vlc"):
            self.assertRegex(name, prefer)
        for name in ("neverball", "obs", "icewm", "Xorg", "pipewire", "wine64-preloader"):
            self.assertRegex(name, avoid)
            self.assertNotRegex(name, prefer)

    def test_lowram_threshold_matches_profiles(self):
        unit = text("rootfs/usr/lib/systemd/system/vortex-firefox-lowram.service")
        self.assertIn(f"ConditionMemory=<{vortex_hw.LOW_MAX_GIB}G", unit)

    def test_ultralite_memory_unit(self):
        unit = text("rootfs/usr/lib/systemd/system/vortex-ultralite-memory.service")
        self.assertIn(f"ConditionMemory=<{int(vortex_hw.ULTRA_LITE_MAX_GIB * 1024)}M", unit)
        self.assertIn("echo never > /sys/kernel/mm/transparent_hugepage/enabled", unit)
        self.assertIn("vm.min_free_kbytes=8192", unit)
        self.assertIn("vortex-ultralite-memory.service", recipe())

    def test_journal_is_capped(self):
        conf = text("rootfs/usr/lib/systemd/journald.conf.d/50-vortex.conf")
        self.assertIn("Storage=volatile", conf)
        self.assertIn("RuntimeMaxUse=16M", conf)


class Firefox(unittest.TestCase):
    def load(self, name):
        return json.loads(text(name))["policies"]

    def test_policies_keep_safe_browsing(self):
        for name in ("rootfs/etc/firefox-esr/policies.json",
                     "rootfs/usr/share/vortex/firefox/policies-lowram.json"):
            raw = text(name)
            self.assertNotIn("safebrowsing", raw.lower())
            self.assertNotIn("DisableSafeBrowsing", raw)
            self.assertNotIn("fission", raw.lower())

    def test_lowram_only_adds_memory_preferences(self):
        normal = self.load("rootfs/etc/firefox-esr/policies.json")
        self.assertEqual(normal, self.load("rootfs/usr/share/vortex/firefox/policies.json"))
        low = self.load("rootfs/usr/share/vortex/firefox/policies-lowram.json")
        extra = set(low["Preferences"]) - set(normal["Preferences"])
        self.assertEqual(extra, {"dom.ipc.processCount", "dom.ipc.processPrelaunch.enabled",
                                 "browser.sessionhistory.max_total_viewers",
                                 "browser.cache.memory.capacity"})
        self.assertEqual({k: v for k, v in low.items() if k != "Preferences"},
                         {k: v for k, v in normal.items() if k != "Preferences"})
        self.assertTrue(normal["Preferences"]["browser.tabs.unloadOnLowMemory"]["Value"])


class Desktop(unittest.TestCase):
    def test_packages(self):
        names = [l.strip() for l in text("packages.list").splitlines()
                 if l.strip() and not l.lstrip().startswith("#")]
        self.assertEqual(len(names), len(set(names)))
        for required in ("icewm", "earlyoom", "dbus-user-session", "systemd-zram-generator",
                         "firefox-esr", "obs-studio", "neverball", "network-manager-applet"):
            self.assertIn(required, names)
        for removed in ("xfce4", "xfce4-power-manager"):
            self.assertNotIn(removed, names)

    def test_icewm_commands_use_fixed_paths_without_shell(self):
        for name in ("menu", "toolbar", "keys"):
            for line in text(f"rootfs/etc/X11/icewm/{name}").splitlines():
                line = line.strip()
                if not line or line.startswith("#") or line in ("separator", "}"):
                    continue
                if line.startswith("menu "):
                    continue
                parts = shlex.split(line)
                # key "Keys" command... | prog/menuprog "Label" icon command...
                command = parts[2] if parts[0] == "key" else parts[3]
                self.assertTrue(command.startswith("/usr/"), line)
                for bad in (";", "|", "&&", "sh -c", "$("):
                    self.assertNotIn(bad, line)

    def test_background_menu_wrapper_matches_launcher(self):
        menu = text("rootfs/etc/X11/icewm/menu")
        self.assertIn("/usr/local/bin/vortex-browser", menu)
        wrapper = " ".join(vortex.wrap("Browser", ["/usr/bin/firefox-esr"])[:-1])
        self.assertIn(f'exec {wrapper} "$@"', text("rootfs/usr/local/bin/vortex-browser"))

    def test_session_and_autologin(self):
        session = text("rootfs/usr/share/xsessions/vortex.desktop")
        self.assertIn("Exec=/usr/bin/icewm-session --nobg --notray", session)
        self.assertIn("autologin-session=vortex", text("rootfs/etc/lightdm/lightdm.conf.d/50-vortex.conf"))
        startup = text("rootfs/etc/X11/icewm/startup")
        self.assertTrue(startup.startswith("#!/bin/sh\n"))
        self.assertIn("/usr/local/bin/vortex-session &", startup)


class Build(unittest.TestCase):
    def test_build_options(self):
        build = recipe()
        for option in ("--distribution trixie", "--architectures amd64", "--apt-recommends false",
                       '--debootstrap-options "--variant=minbase"', '--backports "$backports"',
                       "nomodeset", "zswap.enabled=0", "--iso-volume VORTEX_08"):
            self.assertIn(option, build)
        self.assertIn(f"version={vortex.VERSION}\n", build)

    def test_offline_first_timers_masked(self):
        build = recipe()
        self.assertIn("systemctl disable blueman-mechanism.service", build)
        self.assertIn("\nlxpolkit\n", text("packages.list"))
        for timer in ("apt-daily.timer", "apt-daily-upgrade.timer", "man-db.timer"):
            self.assertIn(timer, build)
        self.assertNotIn("unattended-upgrades", text("packages.list"))
        self.assertIn("enabled=false", text("rootfs/usr/lib/NetworkManager/conf.d/50-vortex-offline.conf"))

    def test_audio_on_demand(self):
        build = recipe()
        self.assertIn("systemctl --global disable pipewire.service pipewire-pulse.service filter-chain.service", build)
        self.assertIn("systemctl --global enable pipewire.socket pipewire-pulse.socket wireplumber.service", build)

    def test_every_module_is_installed_in_image(self):
        # A module the launcher imports but build.sh forgets would
        # break only on the ISO, never in these tests.
        build = recipe()
        # One loop installs every vortex*.py, so nothing can be forgotten.
        self.assertIn('for module in "$src"/vortex*.py; do\n    install -Dm644 "$module" '
                      '"$base/usr/local/lib/vortex/$(basename "$module")"', build)
        for source in ROOT.glob("vortex*.py"):
            for name in re.findall(r"^\s*(?:import|from) (vortex\w*)", source.read_text(encoding="utf-8"), re.M):
                self.assertTrue((ROOT / f"{name}.py").is_file(), f"{source.name} imports {name}")
        # Every command the menus use must exist after the build.
        for command in re.findall(r"/usr/local/bin/([\w-]+)", "".join(
                p.read_text(encoding="utf-8") for p in (FS / "etc/X11/icewm").iterdir())):
            self.assertTrue(f"/usr/local/bin/{command}\n" in build or
                            (FS / "usr/local/bin" / command).is_file(), command)

    def test_build_install_sources_exist(self):
        for source in re.findall(r'install -Dm644 "\$src/([^"]+)"',
                                 text("build.sh")):
            self.assertTrue((ROOT / source).is_file(), source)

    def test_installer_leaves_partition_table_to_firmware_type(self):
        """A forced GPT table made BIOS installs unbootable."""
        text = (Path(__file__).parent / "rootfs/etc/calamares/modules/partition.conf").read_text(encoding="utf-8")
        keys = [line.split(":")[0] for line in text.splitlines() if line and line[0] not in "# "]
        self.assertNotIn("defaultPartitionTableType", keys)

    def test_every_script_is_made_executable(self):
        """build.sh resets all permissions, then lists the programs again."""
        build = text("build.sh")
        block = build[build.index('chmod 755 "$base/etc/X11'):].split("\nmkdir")[0]
        patterns = [w.replace('"', "").replace("$base/", "") for w in block.replace("\\\n", " ").split()[2:]]
        for path in FS.rglob("*"):
            if path.is_file() and path.read_bytes()[:2] == b"#!":
                name = path.relative_to(FS).as_posix()
                self.assertTrue(any(fnmatch.fnmatch(name, p) for p in patterns), name)

    def test_every_rootfs_file_is_documented(self):
        services = text("docs/SERVICES.md") + text("docs/ARCHITECTURE.md")
        for path in FS.rglob("*"):
            if path.is_file() and "icons/Vortex" not in path.as_posix():
                self.assertIn(path.name, services, path)

    def test_icons_come_from_the_script(self):
        import runpy
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            runpy.run_path(str(ROOT / "tools/make-icons.py"))["main"](folder)
            made, kept = Path(folder) / "usr/share/icons/Vortex", FS / "usr/share/icons/Vortex"
            names = {p.relative_to(made).as_posix() for p in made.rglob("*") if p.is_file()}
            self.assertEqual(names, {p.relative_to(kept).as_posix() for p in kept.rglob("*") if p.is_file()})
            for name in names:
                self.assertEqual((made / name).read_text(), (kept / name).read_text(), name)

    def test_taskbar_and_menu_icons_exist(self):
        found = re.findall(r"/usr/share/icons/Vortex/\S+", text("rootfs/etc/X11/icewm/toolbar") + text("rootfs/etc/X11/icewm/menu"))
        self.assertGreater(len(found), 8)
        for name in found:
            self.assertTrue((FS / name.lstrip("/")).is_file(), name)

    def test_windows_do_not_start_the_portal(self):
        """Gtk.Application would leave 45 MB of helpers behind after every first window."""
        for path in ROOT.glob("vortex*.py"):
            code = path.read_text(encoding="utf-8")
            self.assertNotRegex(code, r"Gtk\.Application\(|\(Gtk\.ApplicationWindow\)|Gtk\.ApplicationWindow\(", path.name)

    def test_red_look_stays_readable(self):
        import vortex_ui as ui
        for back in ("#E5203A", "#C20F2A", "#D9152F"):       # white on red buttons
            self.assertGreaterEqual(ui.contrast_ratio("#FFFFFF", back), 4.5, back)
        css = text("vortex_shell.py")
        for fore in ("#D2B4B9", "#86E3AE", "#FFC46B", "#FF6B78"):
            self.assertIn(fore, css)
            self.assertGreaterEqual(ui.contrast_ratio(fore, "#241116"), 4.5, fore)


if __name__ == "__main__":
    unittest.main()
