import json
import os
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_hw as hw

GIB = 1024 * 1024  # kB


def make_tree(root, mem_gib=4, flags="sse4_2 avx avx2", gpu=("0x8086", "i915"),
              disks=(("sda", "0", "0"),), battery=False, threads=4):
    """Build a fake /proc + /sys tree. disks: (name, rotational, removable)."""
    root = Path(root)
    (root / "proc/sys/kernel").mkdir(parents=True)
    (root / "proc/meminfo").write_text(
        f"MemTotal: {int(mem_gib * GIB)} kB\nMemAvailable: {int(mem_gib * GIB) // 2} kB\n")
    cpu = "".join(f"processor\t: {i}\nmodel name\t: Test CPU\nflags\t\t: fpu {flags}\n\n"
                  for i in range(threads))
    (root / "proc/cpuinfo").write_text(cpu)
    (root / "proc/sys/kernel/osrelease").write_text("6.12.0-test\n")
    if gpu:
        dev = root / "sys/bus/pci/devices/0000-00-02.0"
        dev.mkdir(parents=True)
        (dev / "class").write_text("0x030000\n")
        (dev / "vendor").write_text(gpu[0] + "\n")
        (dev / "device").write_text("0x1234\n")
        target = root / "sys/bus/pci/drivers" / gpu[1]
        target.mkdir(parents=True)
        try:
            os.symlink(target, dev / "driver", target_is_directory=True)
        except OSError:
            pass  # no symlink rights (Windows); driver then reads as "none"
    for name, rotational, removable in disks:
        disk = root / "sys/block" / name
        (disk / "queue").mkdir(parents=True)
        (disk / "queue/rotational").write_text(rotational + "\n")
        (disk / "removable").write_text(removable + "\n")
    supply = root / "sys/class/power_supply"
    supply.mkdir(parents=True)
    if battery:
        (supply / "BAT0").mkdir()
        (supply / "BAT0/type").write_text("Battery\n")
    return root


def facts(**kw):
    base = {"mem_kib": 4 * GIB, "cpu": "x", "threads": 4, "sse4_2": True, "avx": True,
            "avx2": True, "gpus": [], "storage": "ssd", "battery": False}
    base.update(kw)
    return base


class Classify(unittest.TestCase):
    def test_ultra_lite(self):
        self.assertEqual(hw.classify(facts(mem_kib=int(1.9 * GIB)), True)[0], "Ultra Lite")

    def test_legacy_by_ram(self):
        self.assertEqual(hw.classify(facts(mem_kib=3 * GIB), True)[0], "Legacy")

    def test_legacy_without_avx(self):
        profile, reasons = hw.classify(facts(mem_kib=8 * GIB, avx=False, avx2=False), True)
        self.assertEqual(profile, "Legacy")
        self.assertIn("AVX", reasons[1])

    def test_legacy_without_vulkan(self):
        self.assertEqual(hw.classify(facts(mem_kib=8 * GIB), False)[0], "Legacy")

    def test_unknown_vulkan_is_not_penalised_below_high(self):
        self.assertEqual(hw.classify(facts(mem_kib=8 * GIB), None)[0], "Mid")

    def test_low(self):
        self.assertEqual(hw.classify(facts(mem_kib=int(3.7 * GIB)), True)[0], "Low")
        self.assertEqual(hw.classify(facts(mem_kib=8 * GIB, avx2=False), True)[0], "Low")

    def test_mid(self):
        self.assertEqual(hw.classify(facts(mem_kib=8 * GIB), True)[0], "Mid")
        self.assertEqual(hw.classify(facts(mem_kib=16 * GIB, storage="hdd"), True)[0], "Mid")
        self.assertEqual(hw.classify(facts(mem_kib=16 * GIB), None)[0], "Mid")

    def test_high(self):
        self.assertEqual(hw.classify(facts(mem_kib=16 * GIB, storage="nvme"), True)[0], "High")

    def test_laptop_only_for_capable_machines(self):
        self.assertEqual(hw.classify(facts(mem_kib=16 * GIB, battery=True), True)[0], "Laptop")
        self.assertEqual(hw.classify(facts(mem_kib=8 * GIB, battery=True), True)[0], "Laptop")
        self.assertEqual(hw.classify(facts(mem_kib=3 * GIB, battery=True), True)[0], "Legacy")

    def test_every_profile_has_settings(self):
        keys = {"idle_target", "era", "mangohud", "close_launcher", "network_icon", "games"}
        self.assertEqual(set(hw.SETTINGS), set(hw.PROFILES))
        for settings in hw.SETTINGS.values():
            self.assertEqual(set(settings), keys)

    def test_idle_targets_match_project_decisions(self):
        self.assertEqual([hw.SETTINGS[p]["idle_target"] for p in hw.PROFILES[:5]],
                         ["200–250 MB", "250–300 MB", "300–350 MB", "350–450 MB", "450–600 MB"])

    def test_zram_size(self):
        self.assertEqual(hw.zram_mib(2 * GIB), 2048)
        self.assertEqual(hw.zram_mib(32 * GIB), 8192)


class Facts(unittest.TestCase):
    def test_read_tree(self):
        with TemporaryDirectory() as tmp:
            make_tree(tmp, mem_gib=4, flags="sse4_2 avx", threads=2,
                      disks=(("sda", "1", "0"), ("sdb", "0", "1"), ("loop0", "0", "0"), ("nvme0n1", "0", "0")),
                      battery=True)
            found = hw.read_facts(tmp)
        self.assertEqual(found["mem_kib"], 4 * GIB)
        self.assertEqual((found["avx"], found["avx2"], found["threads"]), (True, False, 2))
        self.assertEqual(found["storage"], "nvme")
        self.assertTrue(found["battery"])
        self.assertEqual(found["gpus"][0]["vendor"], "Intel")
        self.assertIn(found["gpus"][0]["driver"], ("i915", "none"))

    def test_removable_and_hdd(self):
        with TemporaryDirectory() as tmp:
            make_tree(tmp, disks=(("sda", "1", "0"), ("sdb", "0", "1")))
            self.assertEqual(hw.read_facts(tmp)["storage"], "hdd")

    def test_peripheral_battery_ignored(self):
        with TemporaryDirectory() as tmp:
            make_tree(tmp)
            mouse = Path(tmp) / "sys/class/power_supply/hidpp_battery_0"
            mouse.mkdir()
            (mouse / "type").write_text("Battery\n")
            (mouse / "scope").write_text("Device\n")
            self.assertFalse(hw.read_facts(tmp)["battery"])

    def test_empty_tree(self):
        with TemporaryDirectory() as tmp:
            found = hw.read_facts(tmp)
        self.assertEqual((found["mem_kib"], found["storage"], found["gpus"]), (0, "unknown", []))


class Vulkan(unittest.TestCase):
    def run_with(self, code, out):
        def runner(args, **kw):
            self.assertEqual(args, [hw.VULKANINFO, "--summary"])
            self.assertNotIn("shell", kw)
            return subprocess.CompletedProcess(args, code, out, "")
        original = hw.os.access
        hw.os.access = lambda *a: True
        try:
            return hw.vulkan_available(runner)
        finally:
            hw.os.access = original

    def test_gpu(self):
        self.assertTrue(self.run_with(0, "\tdeviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU\n"))

    def test_software_only(self):
        self.assertFalse(self.run_with(0, "\tdeviceType = PHYSICAL_DEVICE_TYPE_CPU\n"))

    def test_failure(self):
        self.assertFalse(self.run_with(1, ""))

    def test_timeout(self):
        def runner(args, **kw):
            raise subprocess.TimeoutExpired(args, 8)
        original = hw.os.access
        hw.os.access = lambda *a: True
        try:
            self.assertIsNone(hw.vulkan_available(runner))
        finally:
            hw.os.access = original


class Cache(unittest.TestCase):
    def test_detect_reuses_cache_until_hardware_changes(self):
        calls = []
        def probe():
            calls.append(1)
            return True
        with TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "root", mem_gib=8)
            cache = Path(tmp) / "cache/vortex/hw.json"
            first = hw.detect(root, cache, probe)
            second = hw.detect(root, cache, probe)
            self.assertEqual(first, second)
            self.assertEqual(len(calls), 1)
            self.assertEqual(first["profile"], "Mid")
            if os.name == "posix":
                self.assertEqual(cache.stat().st_mode & 0o777, 0o600)
            (root / "proc/meminfo").write_text(f"MemTotal: {16 * GIB} kB\n")
            hw.detect(root, cache, probe)
            self.assertEqual(len(calls), 2)

    def test_new_vulkan_driver_invalidates(self):
        with TemporaryDirectory() as tmp:
            root = make_tree(tmp)
            before = hw.fingerprint(hw.read_facts(root), root)
            icd = root / "usr/share/vulkan/icd.d"
            icd.mkdir(parents=True)
            (icd / "nvidia_icd.json").write_text("{}")
            self.assertNotEqual(before, hw.fingerprint(hw.read_facts(root), root))

    def test_corrupt_or_tampered_cache_is_ignored(self):
        with TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "root")
            cache = Path(tmp) / "hw.json"
            good = hw.detect(root, cache, lambda: True)
            for bad in ("not json", json.dumps([1, 2]),
                        json.dumps(dict(good, profile="; rm -rf /")),
                        json.dumps(dict(good, version=99)),
                        json.dumps(dict(good, facts=dict(good["facts"], storage="tape")))):
                cache.write_text(bad)
                if os.name == "posix":
                    os.chmod(cache, 0o600)
                self.assertIsNone(hw.load_cache(cache))
            self.assertIsNone(hw.load_cache(Path(tmp) / "missing.json"))

    @unittest.skipUnless(os.name == "posix", "permission and symlink checks are POSIX")
    def test_unsafe_cache_files_rejected(self):
        with TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "root")
            cache = Path(tmp) / "hw.json"
            hw.detect(root, cache, lambda: True)
            os.chmod(cache, 0o666)
            self.assertIsNone(hw.load_cache(cache))
            os.chmod(cache, 0o600)
            link = Path(tmp) / "link.json"
            link.symlink_to(cache)
            self.assertIsNone(hw.load_cache(link))

    def test_unwritable_cache_is_not_fatal(self):
        with TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "root")
            blocker = Path(tmp) / "file"
            blocker.write_text("x")
            result = hw.detect(root, blocker / "sub/hw.json", lambda: None)
            self.assertIn(result["profile"], hw.PROFILES)

    def test_summary_plain_language(self):
        with TemporaryDirectory() as tmp:
            root = make_tree(Path(tmp) / "root", mem_gib=3.7, flags="sse4_2 avx avx2")
            lines = hw.summary(hw.detect(root, Path(tmp) / "c.json", lambda: True))
        self.assertEqual(lines[0], "Your PC: Low profile, best for games up to around 2012–2015.")
        self.assertIn("not a measured result", lines[2])


if __name__ == "__main__":
    unittest.main()
