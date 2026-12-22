import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import vortex_gaming as gaming


class Result:
    def __init__(self, returncode=0, stdout=""):
        self.returncode = returncode
        self.stdout = stdout


VULKAN_HW = """Vulkan Instance Version: 1.3.0
Devices:
GPU0:
        deviceType         = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
        deviceName         = NVIDIA GeForce GTX 1650
        driverName         = NVIDIA
"""
VULKAN_SW = """Devices:
GPU0:
        deviceType         = PHYSICAL_DEVICE_TYPE_CPU
        deviceName         = llvmpipe (LLVM 17.0.6, 256 bits)
        driverName         = llvmpipe
"""
GL_HW = """OpenGL vendor string: NVIDIA Corporation
OpenGL renderer string: NVIDIA GeForce GTX 1650/PCIe/SSE2
OpenGL version string: 4.6.0 NVIDIA 535.1
"""
GL_SW = """OpenGL renderer string: llvmpipe (LLVM 17.0.6, 256 bits)
OpenGL version string: 4.5 (Compatibility Profile) Mesa 23.0
"""


def make_runner(vulkan=VULKAN_HW, gl=GL_HW, fail=None):
    def runner(argv, capture_output=True, text=True, timeout=5):
        if fail == "timeout":
            raise subprocess.TimeoutExpired(argv, timeout)
        if fail == "oserror":
            raise OSError("cannot execute")
        if "vulkaninfo" in argv[0]:
            return Result(0 if vulkan else 1, vulkan or "")
        if "glxinfo" in argv[0]:
            return Result(0 if gl else 1, gl or "")
        return Result(1, "")
    return runner


def which_from(names):
    table = {name: f"/usr/bin/{name}" for name in names}
    return lambda name: table.get(name)


ALL_TOOLS = ("wine64", "wine", "vulkaninfo", "glxinfo", "dxvk-setup", "steam",
             "lutris", "heroic", "minigalaxy", "gamemoderun", "gamescope",
             "mangohud", "pipewire", "wpctl")


def scan(tmp, tools=ALL_TOOLS, runner=None, env=None):
    root = Path(tmp) / "root"
    home = Path(tmp) / "home"
    root.mkdir(exist_ok=True)
    home.mkdir(exist_ok=True)
    return gaming.scan(runner=runner or make_runner(), which=which_from(tools),
                       env=env or {}, home=home, root=root)


class Scanner(unittest.TestCase):
    def test_hardware_system_all_core_installed(self):
        with TemporaryDirectory() as tmp:
            report = scan(tmp)
            for key in ("wine64", "vulkan", "opengl", "dxvk", "steam",
                        "lutris", "heroic", "minigalaxy", "gamemode",
                        "gamescope", "mangohud"):
                self.assertEqual(report.get(key).status, "installed", key)
            self.assertIn("GTX 1650", report.get("vulkan").detail)
            counts = report.summary()
            self.assertEqual(sum(counts.values()), len(report.components))
            self.assertEqual(set(counts), set(gaming.STATUSES))

    def test_missing_everything(self):
        with TemporaryDirectory() as tmp:
            report = scan(tmp, tools=())
            for key in ("wine64", "wine32", "vulkan", "opengl", "dxvk",
                        "steam", "proton", "ge_proton", "lutris", "gamemode"):
                self.assertEqual(report.get(key).status, "missing", key)
            self.assertEqual(report.get("graphics_driver").status, "unknown")
            self.assertEqual(report.get("controller").status, "unknown")

    def test_software_rendering_is_unsupported(self):
        with TemporaryDirectory() as tmp:
            report = scan(tmp, runner=make_runner(vulkan=VULKAN_SW, gl=GL_SW))
            self.assertEqual(report.get("vulkan").status, "unsupported")
            self.assertEqual(report.get("opengl").status, "unsupported")
            self.assertIn("software", gaming.format_report(report).lower())

    def test_malformed_output_never_raises(self):
        with TemporaryDirectory() as tmp:
            report = scan(tmp, runner=make_runner(vulkan="garbage\n===\n",
                                                  gl="not glxinfo"))
            self.assertIn(report.get("vulkan").status, ("unknown", "missing"))
            self.assertEqual(report.get("opengl").status, "missing")

    def test_timeout_and_oserror_become_unknown(self):
        for fail in ("timeout", "oserror"):
            with TemporaryDirectory() as tmp:
                report = scan(tmp, runner=make_runner(fail=fail))
                self.assertEqual(report.get("vulkan").status, "unknown", fail)
                self.assertEqual(report.get("opengl").status, "unknown", fail)

    def test_wine32_loader_and_graphics32_from_filesystem(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "usr/lib/wine").mkdir(parents=True)
            (root / "usr/lib/wine/wine").write_text("")
            (root / "usr/lib/wine/wine64").write_text("")
            lib = root / "usr/lib/i386-linux-gnu"
            lib.mkdir(parents=True)
            (lib / "libGL.so.1").write_text("")
            report = scan(tmp, tools=())
            self.assertEqual(report.get("wine32").status, "installed")
            self.assertEqual(report.get("wine64").status, "installed")
            self.assertEqual(report.get("graphics32").status, "installed")

    def test_vulkan_loader_without_vulkaninfo_is_unknown(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            icd = root / "usr/share/vulkan/icd.d"
            icd.mkdir(parents=True)
            (icd / "radeon_icd.x86_64.json").write_text("{}")
            report = scan(tmp, tools=())
            self.assertEqual(report.get("vulkan").status, "unknown")
            self.assertIn("radeon_icd", report.get("vulkan").detail)

    def test_proton_and_ge_discovery(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            common = home / ".local/share/Steam/steamapps/common"
            (common / "Proton 9.0 (Beta)").mkdir(parents=True)
            (common / "Proton - Experimental").mkdir()
            (common / "Some Game").mkdir()
            compat = home / ".local/share/Steam/compatibilitytools.d"
            (compat / "GE-Proton9-20").mkdir(parents=True)
            flat = (home / ".var/app/com.valvesoftware.Steam/.local/share/Steam"
                    / "steamapps/common/Proton 8.0")
            flat.mkdir(parents=True)
            report = scan(tmp, tools=())
            self.assertEqual(report.get("proton").status, "installed")
            self.assertIn("Proton 9.0", report.get("proton").detail)
            self.assertIn("Proton 8.0", report.get("proton").detail)
            self.assertNotIn("Some Game", report.get("proton").detail)
            self.assertEqual(report.get("ge_proton").status, "installed")
            self.assertIn("GE-Proton9-20", report.get("ge_proton").detail)
            self.assertEqual(report.get("steam").status, "installed")

    def test_vkd3d_inside_proton(self):
        with TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            proton = home / ".steam/steam/steamapps/common/Proton 9.0"
            (proton / "files/lib/wine/vkd3d-proton").mkdir(parents=True)
            report = scan(tmp, tools=())
            self.assertEqual(report.get("vkd3d_proton").status, "installed")
            self.assertIn("Proton 9.0", report.get("vkd3d_proton").detail)

    def test_driver_hints(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            dev = root / "sys/bus/pci/devices/0000-01-00.0"
            dev.mkdir(parents=True)
            (dev / "class").write_text("0x030000\n")
            (dev / "vendor").write_text("0x10de\n")
            target = root / "sys/bus/pci/drivers/nvidia"
            target.mkdir(parents=True)
            try:
                (dev / "driver").symlink_to(target, target_is_directory=True)
            except OSError:
                self.skipTest("no symlink rights")
            report = scan(tmp, tools=())
            self.assertEqual(report.get("graphics_driver").status, "installed")
            self.assertIn("NVIDIA", report.get("graphics_driver").detail)

    def test_gpu_without_driver_is_unsupported(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            dev = root / "sys/bus/pci/devices/0000-01-00.0"
            dev.mkdir(parents=True)
            (dev / "class").write_text("0x030000\n")
            (dev / "vendor").write_text("0x1002\n")
            report = scan(tmp, tools=())
            self.assertEqual(report.get("graphics_driver").status, "unsupported")

    def test_controller_and_audio(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "dev/input").mkdir(parents=True)
            (root / "dev/input/js0").write_text("")
            runtime = Path(tmp) / "runtime"
            runtime.mkdir()
            (runtime / "pipewire-0").write_text("")
            report = scan(tmp, tools=(), env={"XDG_RUNTIME_DIR": str(runtime)})
            self.assertEqual(report.get("controller").status, "installed")
            self.assertEqual(report.get("audio").status, "installed")
            self.assertIn("PipeWire", report.get("audio").detail)

    def test_no_controller_missing_audio_unknown(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / "root"
            (root / "dev/input").mkdir(parents=True)
            report = scan(tmp, tools=("pipewire",))
            self.assertEqual(report.get("controller").status, "missing")
            self.assertEqual(report.get("audio").status, "unknown")

    def test_report_dict_and_text(self):
        with TemporaryDirectory() as tmp:
            report = scan(tmp)
            data = report.to_dict()
            self.assertEqual(len(data["components"]), len(report.components))
            text = gaming.format_report(report)
            self.assertIn("Gaming capability report", text)
            self.assertIn("anti-cheat", text)

    def test_build_installs_scanner(self):
        build = (Path(__file__).parent / "build.sh").read_text()
        self.assertIn('install -Dm644 "$src/vortex_gaming.py"', build)


if __name__ == "__main__":
    unittest.main()
