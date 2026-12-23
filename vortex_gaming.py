#!/usr/bin/env python3
"""Vortex gaming capability scanner. On demand only, read-only, no network.

Reports what gaming support is actually present on this PC: Wine, Vulkan,
OpenGL, drivers, DXVK / VKD3D-Proton, Steam + Proton, launchers, GameMode,
gamescope, MangoHud, controllers and audio. It never installs, downloads or
starts anything persistent; the only programs it may run are vulkaninfo and
glxinfo with a short timeout, and every probe degrades to "unknown" instead
of raising when a tool is missing or its output is malformed.

Statuses: installed, missing, unsupported (present but software-rendered /
not usable for hardware gaming), unknown (could not confirm either way).
"""
import os
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("installed", "missing", "unsupported", "unknown")
SOFTWARE_RENDERERS = ("llvmpipe", "swiftshader", "lavapipe", "softpipe",
                      "software rasterizer", "microsoft basic render")
VENDORS = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}
MESA_DRIVERS = {"amdgpu", "radeon", "i915", "xe", "nouveau", "virtio-pci",
                "vmwgfx", "qxl", "bochs-drm", "lima", "panfrost", "v3d", "vc4"}


@dataclass
class Component:
    key: str
    name: str
    status: str
    detail: str = ""

    def to_dict(self):
        return {"key": self.key, "name": self.name,
                "status": self.status, "detail": self.detail}


@dataclass
class GamingReport:
    components: list = field(default_factory=list)

    def get(self, key):
        return next((c for c in self.components if c.key == key), None)

    def summary(self):
        counts = {status: 0 for status in STATUSES}
        for component in self.components:
            counts[component.status] = counts.get(component.status, 0) + 1
        return counts

    def to_dict(self):
        return {"summary": self.summary(),
                "components": [c.to_dict() for c in self.components]}


def _run(runner, argv, timeout):
    """Run a probe; return (returncode, stdout) or (None, reason). Never raises."""
    try:
        result = runner(argv, capture_output=True, text=True, timeout=timeout)
    except subprocess.TimeoutExpired:
        return None, "timed out"
    except (OSError, ValueError) as err:
        return None, str(err) or "could not run"
    stdout = getattr(result, "stdout", "") or ""
    if not isinstance(stdout, str):
        stdout = stdout.decode(errors="replace") if isinstance(stdout, bytes) else ""
    return getattr(result, "returncode", None), stdout


def _is_software(text):
    lowered = (text or "").lower()
    return any(name in lowered for name in SOFTWARE_RENDERERS)


def _first_existing(root, relatives):
    for relative in relatives:
        path = Path(root) / relative
        try:
            if path.exists():
                return path
        except OSError:
            continue
    return None


def _tool(which, names, root, relatives=()):
    """(path or None) for a tool found on PATH or at a known system location."""
    for name in names:
        try:
            found = which(name)
        except Exception:
            found = None
        if found:
            return str(found)
    found = _first_existing(root, relatives)
    return str(found) if found else None


def _simple(key, name, path, missing_detail):
    if path:
        return Component(key, name, "installed", path)
    return Component(key, name, "missing", missing_detail)


def _wine(root, which):
    wine64 = _tool(which, ("wine64",), root,
                   ("usr/lib/wine/wine64", "usr/lib/x86_64-linux-gnu/wine/wine64"))
    wine32 = _tool(which, (), root,
                   ("usr/lib/wine/wine", "usr/lib/i386-linux-gnu/wine/wine"))
    plain = _tool(which, ("wine",), root, ("usr/bin/wine",))
    if wine64:
        c64 = Component("wine64", "Wine 64-bit", "installed", wine64)
    elif plain:
        c64 = Component("wine64", "Wine 64-bit", "unknown",
                        f"{plain} found; 64-bit loader not confirmed")
    else:
        c64 = Component("wine64", "Wine 64-bit", "missing", "wine64 not found")
    if wine32:
        c32 = Component("wine32", "Wine 32-bit", "installed", wine32)
    elif plain:
        c32 = Component("wine32", "Wine 32-bit", "unknown",
                        f"{plain} found; 32-bit loader not confirmed")
    else:
        c32 = Component("wine32", "Wine 32-bit", "missing",
                        "32-bit Wine loader not found (needed for older games)")
    return c64, c32


def _vulkan(root, which, runner, timeout):
    info = _tool(which, ("vulkaninfo",), root, ("usr/bin/vulkaninfo",))
    loader = _first_existing(root, (
        "usr/lib/x86_64-linux-gnu/libvulkan.so.1", "usr/lib64/libvulkan.so.1",
        "usr/lib/libvulkan.so.1"))
    icds = []
    for relative in ("usr/share/vulkan/icd.d", "etc/vulkan/icd.d"):
        try:
            icds += sorted(p.name for p in (Path(root) / relative).glob("*.json"))
        except OSError:
            pass
    if info:
        code, out = _run(runner, [info, "--summary"], timeout)
        if code is None:
            return Component("vulkan", "Vulkan", "unknown",
                             f"vulkaninfo {out}; support not confirmed")
        devices, types, drivers = [], [], []
        for line in out.splitlines():
            stripped = line.strip()
            for label, sink in (("deviceName", devices), ("deviceType", types),
                                ("driverName", drivers)):
                if stripped.startswith(label) and "=" in stripped:
                    sink.append(stripped.split("=", 1)[1].strip())
        hardware = [name for name, kind in zip(devices, types)
                    if kind != "PHYSICAL_DEVICE_TYPE_CPU" and not _is_software(name)]
        if hardware:
            detail = hardware[0]
            if drivers:
                detail += f" ({drivers[0]})"
            return Component("vulkan", "Vulkan", "installed", detail)
        if devices and all(_is_software(name) or kind == "PHYSICAL_DEVICE_TYPE_CPU"
                           for name, kind in zip(devices, types or [""] * len(devices))):
            return Component("vulkan", "Vulkan", "unsupported",
                             f"software rendering only ({devices[0]}); "
                             "DXVK needs a hardware Vulkan device")
        if code != 0 or not devices:
            if loader or icds:
                return Component("vulkan", "Vulkan", "unknown",
                                 "Vulkan loader/ICD present but no device confirmed")
            return Component("vulkan", "Vulkan", "missing",
                             "vulkaninfo found no Vulkan device")
        return Component("vulkan", "Vulkan", "unknown",
                         "device list could not be classified")
    if loader or icds:
        detail = "Vulkan loader present"
        if icds:
            detail += f"; ICDs: {', '.join(icds)}"
        return Component("vulkan", "Vulkan", "unknown",
                         detail + "; install vulkan-tools to confirm the device")
    return Component("vulkan", "Vulkan", "missing", "no Vulkan loader or ICD found")


def _opengl(root, which, runner, timeout):
    info = _tool(which, ("glxinfo",), root, ("usr/bin/glxinfo",))
    library = _first_existing(root, (
        "usr/lib/x86_64-linux-gnu/libGL.so.1", "usr/lib64/libGL.so.1",
        "usr/lib/libGL.so.1"))
    if info:
        code, out = _run(runner, [info, "-B"], timeout)
        if code is None:
            return Component("opengl", "OpenGL", "unknown",
                             f"glxinfo {out}; renderer not confirmed")
        renderer = version = ""
        for line in out.splitlines():
            stripped = line.strip()
            if stripped.startswith("OpenGL renderer string:"):
                renderer = stripped.split(":", 1)[1].strip()
            elif stripped.startswith("OpenGL version string:"):
                version = stripped.split(":", 1)[1].strip()
        if renderer and _is_software(renderer):
            return Component("opengl", "OpenGL", "unsupported",
                             f"software rendering only ({renderer})")
        if renderer:
            detail = renderer + (f", OpenGL {version}" if version else "")
            return Component("opengl", "OpenGL", "installed", detail)
        if library:
            return Component("opengl", "OpenGL", "unknown",
                             "libGL present but renderer not confirmed")
        return Component("opengl", "OpenGL", "missing", "no OpenGL renderer found")
    if library:
        return Component("opengl", "OpenGL", "unknown",
                         "libGL present; install mesa-utils to confirm the renderer")
    return Component("opengl", "OpenGL", "missing", "no libGL found")


def _driver(root):
    devices = Path(root) / "sys/bus/pci/devices"
    gpus = []
    try:
        entries = sorted(devices.glob("*"))
    except OSError:
        entries = []
    for device in entries:
        try:
            klass = (device / "class").read_text(errors="replace").strip()
            vendor = (device / "vendor").read_text(errors="replace").strip()
        except OSError:
            continue
        if not klass.startswith("0x03"):
            continue
        driver_link = device / "driver"
        try:
            driver = driver_link.resolve().name if driver_link.exists() else "none"
        except OSError:
            driver = "none"
        gpus.append((VENDORS.get(vendor, vendor or "unknown"), driver))
    if not gpus:
        return Component("graphics_driver", "Graphics driver", "unknown",
                         "no PCI graphics device found")
    details = []
    for vendor, driver in gpus:
        if driver == "nvidia":
            details.append(f"{vendor} proprietary NVIDIA driver")
        elif driver in MESA_DRIVERS:
            details.append(f"{vendor} Mesa ({driver})")
        elif driver == "none":
            details.append(f"{vendor} GPU, no driver bound")
        else:
            details.append(f"{vendor} ({driver})")
    if all(driver == "none" for _, driver in gpus):
        return Component("graphics_driver", "Graphics driver", "unsupported",
                         "; ".join(details))
    return Component("graphics_driver", "Graphics driver", "installed",
                     "; ".join(details))


def _graphics32(root):
    found = _first_existing(root, (
        "usr/lib/i386-linux-gnu/libGL.so.1",
        "usr/lib/i386-linux-gnu/libvulkan.so.1",
        "usr/lib/i386-linux-gnu/dri",
        "usr/lib32/libGL.so.1"))
    if found:
        return Component("graphics32", "32-bit graphics libraries", "installed",
                         str(found))
    return Component("graphics32", "32-bit graphics libraries", "missing",
                     "no i386 libGL/libVulkan found (needed by 32-bit games)")


def _dxvk(root, which):
    path = _tool(which, ("dxvk-setup",), root, (
        "usr/bin/dxvk-setup", "usr/lib/dxvk", "usr/share/dxvk",
        "usr/lib/x86_64-linux-gnu/dxvk", "usr/lib/dxvk-wine64"))
    if path:
        return Component("dxvk", "DXVK (DirectX 8–11 → Vulkan)", "installed", path)
    return Component("dxvk", "DXVK (DirectX 8–11 → Vulkan)", "missing",
                     "dxvk not found; Wine will use slower OpenGL translation")


def _vkd3d(root, proton_dirs):
    path = _first_existing(root, (
        "usr/share/vkd3d-proton", "usr/lib/vkd3d-proton",
        "usr/lib/x86_64-linux-gnu/vkd3d-proton"))
    if path:
        return Component("vkd3d_proton", "VKD3D-Proton (DirectX 12 → Vulkan)",
                         "installed", str(path))
    for proton in proton_dirs:
        for relative in ("lib/wine/vkd3d-proton", "files/lib/wine/vkd3d-proton",
                         "lib64/wine/vkd3d-proton"):
            if (Path(proton) / relative).exists():
                return Component("vkd3d_proton",
                                 "VKD3D-Proton (DirectX 12 → Vulkan)",
                                 "installed", f"inside {Path(proton).name}")
    library = _first_existing(root, (
        "usr/lib/x86_64-linux-gnu/libvkd3d.so.1", "usr/lib/libvkd3d.so.1"))
    if library:
        return Component("vkd3d_proton", "VKD3D-Proton (DirectX 12 → Vulkan)",
                         "unknown",
                         "libvkd3d present; VKD3D-Proton itself not confirmed")
    return Component("vkd3d_proton", "VKD3D-Proton (DirectX 12 → Vulkan)",
                     "missing",
                     "not found; DirectX 12 games need Proton/VKD3D-Proton")


def _steam_roots(home):
    home = Path(home)
    return [
        home / ".steam/steam",
        home / ".local/share/Steam",
        home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
        home / ".var/app/com.valvesoftware.Steam/.steam/steam",
    ]


def _proton_dirs(home):
    """(proton_names, ge_names, all_dirs) discovered under Steam roots."""
    proton, ge, dirs = [], [], []
    for base in _steam_roots(home):
        for parent in (base / "steamapps/common", base / "compatibilitytools.d"):
            try:
                entries = sorted(parent.glob("*"))
            except OSError:
                continue
            for entry in entries:
                try:
                    if not entry.is_dir():
                        continue
                except OSError:
                    continue
                name = entry.name
                if "proton" not in name.lower():
                    continue
                dirs.append(entry)
                if name.lower().startswith("ge-proton") or "ge-proton" in name.lower():
                    ge.append(name)
                else:
                    proton.append(name)
    return sorted(set(proton)), sorted(set(ge)), dirs


def _steam(home, which):
    path = _tool(which, ("steam",), "/", ())
    roots = [str(r) for r in _steam_roots(home) if r.exists()]
    if path or roots:
        detail = path or roots[0]
        if roots and path:
            detail += f"; library at {roots[0]}"
        return Component("steam", "Steam", "installed", detail)
    return Component("steam", "Steam", "missing", "steam not found")


def _flatpak_app(home, app_id):
    path = Path(home) / ".var/app" / app_id
    return str(path) if path.exists() else None


def _controller(root):
    base = Path(root) / "dev/input"
    try:
        joysticks = sorted(p.name for p in base.glob("js*"))
        events = sorted(p.name for p in base.glob("event*"))
    except OSError:
        joysticks, events = [], []
    if joysticks:
        return Component("controller", "Controller / gamepad", "installed",
                         f"{len(joysticks)} joystick device(s): {', '.join(joysticks)}")
    if events:
        return Component("controller", "Controller / gamepad", "unknown",
                         f"{len(events)} input device(s) via evdev; "
                         "no joystick device confirmed")
    if not base.exists():
        return Component("controller", "Controller / gamepad", "unknown",
                         "/dev/input not available to check")
    return Component("controller", "Controller / gamepad", "missing",
                     "no controller detected; plug one in and rescan")


def _audio(root, which, env):
    runtime = env.get("XDG_RUNTIME_DIR", "")
    sockets = []
    if runtime:
        for relative, label in (("pipewire-0", "PipeWire"),
                                ("pulse/native", "PulseAudio")):
            if (Path(runtime) / relative).exists():
                sockets.append(label)
    binaries = []
    for name, label in (("pipewire", "PipeWire"), ("pulseaudio", "PulseAudio"),
                        ("wpctl", "WirePlumber tools"), ("pactl", "PulseAudio tools")):
        if _tool(which, (name,), root, (f"usr/bin/{name}",)):
            binaries.append(label)
    if sockets:
        return Component("audio", "Audio (PipeWire/Pulse)", "installed",
                         f"{', '.join(sorted(set(sockets)))} socket present")
    if binaries:
        return Component("audio", "Audio (PipeWire/Pulse)", "unknown",
                         f"{', '.join(sorted(set(binaries)))} installed; "
                         "server socket not confirmed (starts on demand)")
    return Component("audio", "Audio (PipeWire/Pulse)", "missing",
                     "no PipeWire/PulseAudio found")


def scan(runner=subprocess.run, which=shutil.which, env=None, home=None,
         root="/", timeout=5):
    """Run the on-demand capability scan. Never raises; no network, no daemon."""
    env = dict(os.environ if env is None else env)
    home = Path(home) if home is not None else Path(env.get("HOME") or Path.home())
    root = Path(root)
    components = []
    components.extend(_wine(root, which))
    components.append(_vulkan(root, which, runner, timeout))
    components.append(_opengl(root, which, runner, timeout))
    components.append(_driver(root))
    components.append(_graphics32(root))
    components.append(_dxvk(root, which))
    proton, ge, proton_dirs = _proton_dirs(home)
    components.append(_vkd3d(root, proton_dirs))
    components.append(_steam(home, which))
    if proton:
        components.append(Component("proton", "Proton", "installed",
                                    ", ".join(proton)))
    else:
        components.append(Component("proton", "Proton", "missing",
                                    "no Proton in Steam library "
                                    "(Steam downloads it on first use)"))
    if ge:
        components.append(Component("ge_proton", "GE-Proton", "installed",
                                    ", ".join(ge)))
    else:
        components.append(Component("ge_proton", "GE-Proton", "missing",
                                    "no GE-Proton in compatibilitytools.d"))
    components.append(_simple(
        "lutris", "Lutris",
        _tool(which, ("lutris",), root, ("usr/games/lutris", "usr/bin/lutris"))
        or _flatpak_app(home, "net.lutris.Lutris"),
        "lutris not found"))
    components.append(_simple(
        "heroic", "Heroic Games Launcher",
        _tool(which, ("heroic",), root, ("usr/bin/heroic",))
        or _flatpak_app(home, "com.heroicgameslauncher.hgl"),
        "heroic not found"))
    components.append(_simple(
        "minigalaxy", "Minigalaxy (GOG)",
        _tool(which, ("minigalaxy",), root,
              ("usr/games/minigalaxy", "usr/bin/minigalaxy")),
        "minigalaxy not found"))
    components.append(_simple(
        "winetricks", "winetricks (runtime helper)",
        _tool(which, ("winetricks",), root, ("usr/bin/winetricks",)),
        "winetricks not found; only needed if a game misses a runtime"))
    components.append(_simple(
        "gamemode", "GameMode",
        _tool(which, ("gamemoderun", "gamemoded"), root,
              ("usr/games/gamemoderun", "usr/bin/gamemoderun")),
        "gamemoderun not found"))
    components.append(_simple(
        "gamescope", "gamescope",
        _tool(which, ("gamescope",), root, ("usr/bin/gamescope",)),
        "gamescope not found"))
    components.append(_simple(
        "mangohud", "MangoHud",
        _tool(which, ("mangohud",), root, ("usr/bin/mangohud",)),
        "mangohud not found"))
    components.append(_controller(root))
    components.append(_audio(root, which, env))
    return GamingReport(components)


def format_report(report):
    counts = report.summary()
    lines = ["Gaming capability report (checked on demand; nothing installed)",
             f"Installed {counts['installed']} · Missing {counts['missing']} · "
             f"Unsupported {counts['unsupported']} · Unknown {counts['unknown']}",
             ""]
    marks = {"installed": "✓", "missing": "✗", "unsupported": "!", "unknown": "?"}
    for component in report.components:
        line = f"{marks.get(component.status, '?')} {component.name}: {component.status}"
        if component.detail:
            line += f" — {component.detail}"
        lines.append(line)
    vulkan = report.get("vulkan")
    if vulkan and vulkan.status == "unsupported":
        lines += ["", "Note: software Vulkan means DXVK/VKD3D-Proton cannot give "
                      "hardware speed. A hardware Vulkan driver is needed for "
                      "most DirectX 9–12 games."]
    elif vulkan and vulkan.status in ("missing", "unknown"):
        lines += ["", "Note: without confirmed hardware Vulkan, Windows games "
                      "fall back to slower OpenGL translation."]
    lines += ["", "Kernel-level anti-cheat games cannot run on Linux; "
                  "check a game's ProtonDB rating before buying."]
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_report(scan()))
