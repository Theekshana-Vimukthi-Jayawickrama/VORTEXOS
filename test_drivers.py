"""Driver matching on a fake sysfs. Never load a module or run APT."""
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock, patch
import xml.etree.ElementTree as ET

import vortex_drivers as d


class DriverTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.bus = Path(tmp.name)
        self.slot = self.bus / "pci/devices/0000:01:00.0"
        self.slot.mkdir(parents=True)
        for key, data in {"class": "0x030000", "vendor": "0x10de", "device": "0x1b80",
                          "modalias": "pci:v000010DEd00001B80"}.items():
            (self.slot / key).write_text(data)

    def scan(self, matches, installed=(), safe=False):
        return d.scan(self.bus, lambda _: matches, installed, {}, safe)

    def test_gpu(self):
        card, = self.scan(["nouveau"])
        self.assertEqual(card.load, "nouveau")
        self.assertIn("firmware absent", card.status)
        self.assertIn("firmware-nvidia-graphics", d.recommended([card]))
        run = Mock(return_value=Mock(returncode=0))
        d.activate([card, card], run)
        run.assert_called_once_with([d.MODPROBE, "--use-blacklist", "nouveau"], timeout=45)

    def test_safe_graphics(self):
        self.assertFalse(self.scan(["nouveau"], safe=True)[0].load)

    def test_no_guessing(self):
        for matches in ([], ["nvidia", "nouveau"], ["experimental"], ["-r"]):
            card, = self.scan(matches)
            self.assertFalse(card.load)
            self.assertFalse(card.package)
        with patch("vortex_drivers.subprocess.run") as call:
            for alias in ("", "--help", "pci:foo;bad", "usb:../../not-a-device"):
                self.assertEqual(d.resolve(alias), [])
            call.assert_not_called()

    def test_bound_never_replaced(self):
        try:
            (self.slot / "driver").symlink_to(self.bus / "nvidia", target_is_directory=True)
        except OSError:
            self.skipTest("Symlinks unavailable")
        card, = self.scan(["nouveau"])
        self.assertEqual((card.driver, card.status, card.load), ("nvidia", "Bound", ""))

    def test_usb(self):
        usb = self.bus / "usb/devices"
        node = usb / "1-2:1.0"
        node.mkdir(parents=True)
        (usb / "1-2").mkdir()
        (usb / "1-2/idVendor").write_text("8087")
        (usb / "1-2/idProduct").write_text("0026")
        (node / "bInterfaceClass").write_text("e0")
        (node / "modalias").write_text("usb:v8087p0026")
        dev = self.scan(["btusb"], {"firmware-iwlwifi"})[-1]
        self.assertEqual((dev.bus, dev.ident, dev.package, dev.status),
                         ("usb", "8087:0026", "firmware-iwlwifi", "Ready offline"))

    def test_chipsets(self):
        for module, pkg in (("i915", "intel-graphics"), ("xe", "intel-graphics"),
                            ("radeon", "amd-graphics"), ("amdgpu", "amd-graphics"),
                            ("iwlwifi", "iwlwifi"), ("rtw89_8852be", "realtek"),
                            ("ath9k", "atheros"), ("brcmfmac", "brcm80211"),
                            ("mt7925e", "mediatek"), ("snd_sof_pci_intel_tgl", "sof-signed")):
            self.assertEqual(d.firmware(module, ""), "firmware-" + pkg)

    def test_pci_names(self):
        ids = self.bus / "pci.ids"
        ids.write_text("10de  NVIDIA\n\t1b80  Card\n\t\t1234 5678  Board\nC 01  Mass storage\n")
        self.assertEqual(d.names(ids)["10de:1b80"], "Card")

    def test_plain_status(self):
        make = lambda driver="", package="", load="": d.Device("pci", "1", "Network", "1:1", "Card", driver, [], package, "", load)
        self.assertEqual(d.plain_status(make("iwlwifi", "firmware-iwlwifi"), {"firmware-iwlwifi"}), ("Working", False))
        self.assertEqual(d.plain_status(make("iwlwifi", "firmware-iwlwifi"), set())[0], "Needs a download")
        self.assertEqual(d.plain_status(make(load="e1000e"), set())[0], "Can be turned on")
        self.assertTrue(d.plain_status(make(), set())[1])

    def test_nvidia_gets_vulkan_and_32_bit_libraries(self):
        extras = d.nvidia_extras("nvidia-driver")
        for name in ("nvidia-vulkan-icd", "nvidia-vulkan-icd:i386", "nvidia-driver-libs:i386", "libnvidia-encode1"):
            self.assertIn(name, extras)
        self.assertEqual(d.nvidia_extras("nvidia-open-driver"), extras)
        self.assertIn("nvidia-tesla-535-vulkan-icd", d.nvidia_extras("nvidia-tesla-535-driver"))

    def test_nvidia(self):
        devices = self.scan(["nouveau"])
        for name in d.NVIDIA:
            self.assertEqual(d.nvidia_package(devices, Mock(return_value=f"    {name}\n")), name)
        for answer in ("unsupported", "    nvidia-legacy-340xx-driver", "    other-driver"):
            with self.assertRaises(ValueError):
                d.nvidia_package(devices, Mock(return_value=answer))
        with self.assertRaises(ValueError):
            d.nvidia_package(devices * 2, Mock(side_effect=["    nvidia-driver", "    nvidia-open-driver"]))

    @patch("vortex_drivers.live", return_value=True)
    def test_live_rejects_install(self, _):
        run = Mock()
        for key in d.ACTIONS:
            with self.assertRaises(ValueError):
                d.install(key, [], run)
        run.assert_not_called()

    @patch("vortex_drivers.read", return_value="VERSION_CODENAME=trixie")
    @patch("vortex_drivers.live", return_value=False)
    def test_apt_actions(self, *_):
        for key in ("cached", "online", "newer"):
            run = Mock()
            d.install(key, [d.Device("pci", "1", "Graphics", "10de:1b80", "Card", "nouveau", [], "firmware-nvidia-graphics", "Bound")], run)
            calls = [c.args[0] for c in run.call_args_list]
            self.assertIn("-s", calls[-2])
            self.assertIn("--no-remove", calls[-1])
            self.assertEqual("--no-download" in calls[-1], key == "cached")
            self.assertEqual("update" in calls[0], key != "cached")
            if key == "newer":
                self.assertIn("linux-image-amd64/trixie-backports", calls[-1])
        with self.assertRaises(ValueError):
            d.install("--arbitrary", [], Mock())

    def test_privilege_boundary(self):
        base = Path(__file__).parent / "rootfs/usr"
        policy = ET.parse(base / "share/polkit-1/actions/org.vortex.probe.policy")
        self.assertEqual(policy.findtext(".//annotate"), "/usr/local/lib/vortex/vortex-probe")
        wrapper = (base / "local/lib/vortex/vortex-probe").read_text()
        self.assertIn('test "$#" = 0', wrapper)
        self.assertNotIn("$@", wrapper)
        self.assertNotIn("--admin", wrapper)
        self.assertTrue(wrapper.strip().endswith("--activate"))
