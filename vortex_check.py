#!/usr/bin/python3
"""Hardware test for a real PC: what works and what does not, as a short report.

  vortex-check [FOLDER]     test and save vortex-check-<date>.txt (default: Documents)

It changes nothing and takes about 20 seconds. The report has no serial
numbers, network names, addresses or user names, so it is safe to share.
"""
import re
import sys
import tempfile
import time
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_boost as boost  # noqa: E402
import vortex_system as system  # noqa: E402

SOFTWARE = re.compile(r"llvmpipe|softpipe|swrast|lavapipe|software", re.I)
OK, BAD, NOTE = "OK", "PROBLEM", "note"


def graphics(run=system.run, cards=None):
    cards = boost.gpus() if cards is None else cards
    text = run(["/usr/bin/glxinfo", "-B"], 15)[1]
    name = re.search(r"OpenGL renderer string: (.*)", text)
    name = name[1].strip() if name else "none"
    yield (BAD if name == "none" or SOFTWARE.search(name) else OK, "3D graphics (OpenGL)", name)
    text = run(["/usr/bin/vulkaninfo", "--summary"], 15)[1]
    names = [n.strip() for n in re.findall(r"deviceName\s*=\s*(.*)", text)]
    real = [n for n in names if not SOFTWARE.search(n)]
    yield (OK if real else BAD, "Vulkan (Windows games)", ", ".join(real) or "no graphics card with Vulkan")
    for vendor, driver, _ in cards:
        maker = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}.get(vendor, vendor)
        slow = vendor == "0x10de" and driver != "nvidia"
        yield (NOTE if slow else OK if driver else BAD, f"{maker} driver",
               (driver or "none") + (" (install NVIDIA's driver in Drivers for full speed)" if slow else ""))
    import vortex_stream
    kind, words = vortex_stream.encoder(cards)
    yield (NOTE if kind == "obs_x264" else OK, "Video encoder for streaming", words)


def sound(run=system.run, play=True):
    code, text = run(["/usr/bin/wpctl", "status"], 8)
    block = re.search(r"Sinks:(.*?)(?:Sources:|$)", text, re.S)
    outputs = re.findall(r"\d+\.\s+(.*?)\s+\[vol", block[1]) if code == 0 and block else []
    real = [o for o in outputs if "dummy" not in o.lower()]
    yield (OK if real else BAD, "Sound output", ", ".join(real) or "none found")
    if play and real:
        with tempfile.NamedTemporaryFile(suffix=".wav") as file:
            tone(file.name)
            done = run(["/usr/bin/pw-play", file.name], 8)[0] == 0
        yield (OK if done else BAD, "Test tone", "played; you should have heard two notes" if done else "could not be played")


def tone(path):
    import math
    import struct
    rate, data = 48000, bytearray()
    for note in (440, 660):
        for i in range(rate // 3):
            fade = min(1, i / 2000, (rate // 3 - i) / 2000)
            data += struct.pack("<h", int(6000 * fade * math.sin(2 * math.pi * note * i / rate))) * 2
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(bytes(data))


def network(run=system.run, root="/sys/class/net"):
    wifi = [p.parent.name for p in Path(root).glob("*/wireless")]
    if wifi:
        code, text = run(["/usr/bin/nmcli", "-t", "-f", "SIGNAL,FREQ", "device", "wifi", "list", "--rescan", "yes"], 20)
        rows = [line.split(":") for line in text.splitlines() if ":" in line] if code == 0 else []
        fast = sum(1 for r in rows if (re.match(r"\d+", r[1]) or ["0"])[0] >= "5")
        yield (OK if rows else BAD, "Wi-Fi", f"{len(rows)} networks seen, {fast} on 5 or 6 GHz" if rows else "no networks seen")
    else:
        yield (NOTE, "Wi-Fi", "no working adapter")
    cable = [p.name for p in Path(root).glob("e*") if (p / "device").exists()]
    yield (OK if cable else NOTE, "Network cable port", "ready" if cable else "none")
    state = run(["/usr/bin/nmcli", "-t", "-f", "CONNECTIVITY", "general"], 8)[1].strip()
    yield (OK if state == "full" else NOTE, "Internet", {"full": "connected"}.get(state, "not connected"))


def bluetooth(run=system.run, root="/sys/class/bluetooth"):
    if not any(Path(root).glob("hci*")):
        yield (NOTE, "Bluetooth", "no working adapter")
        return
    code, text = run(["/usr/bin/bluetoothctl", "show"], 8)
    found = code == 0 and "Controller" in text
    yield (OK if found else BAD, "Bluetooth", ("on" if "Powered: yes" in text else "off, ready to turn on") if found
           else "adapter does not answer")


def rest(run=system.run):
    pads = system.controllers()
    yield (OK if pads else NOTE, "Game controller", ", ".join(pads) or "none connected")
    battery = [boost._read(p / "capacity") for p in Path("/sys/class/power_supply").glob("BAT*")]
    if battery:
        yield (OK, "Battery", f"{battery[0]}%")
        yield (OK if any(Path("/sys/class/backlight").iterdir()) else BAD, "Screen brightness keys",
               "can be changed" if any(Path("/sys/class/backlight").iterdir()) else "no control found")
    cameras = any(Path("/sys/class/video4linux").glob("video*")) if Path("/sys/class/video4linux").exists() else False
    yield (OK if cameras else NOTE, "Camera", "found" if cameras else "none found")
    failed = [l.split()[0] for l in run(["/usr/bin/systemctl", "--failed", "--no-legend", "--plain"], 8)[1].splitlines() if l.strip()]
    yield (BAD if failed else OK, "System services", "failed: " + ", ".join(failed) if failed else "all running")


def devices_without_driver():
    import vortex_drivers
    installed = vortex_drivers.packages()
    for device in vortex_drivers.scan():
        words, attention = vortex_drivers.plain_status(device, installed)
        if attention:
            yield (BAD, device.kind, f"{device.name} [{device.ident}]: {words}")


def facts():
    memory = boost.total_mib()
    cpu = re.search(r"model name\s*:\s*(.*)", boost._read("/proc/cpuinfo"))
    product = " ".join(filter(None, (boost._read(f"/sys/class/dmi/id/{n}") for n in ("sys_vendor", "product_name"))))
    return [("PC", product or "unknown"), ("Processor", cpu[1] if cpu else "unknown"), ("Memory", f"{memory / 1024:.1f} GB"),
            ("Memory in use", f"{memory - boost.available_mib()} MB"), ("Kernel", boost._read("/proc/sys/kernel/osrelease")),
            ("Started from", "USB stick" if "boot=live" in boost._read("/proc/cmdline") else "disk"),
            ("Start time", (system.run(["/usr/bin/systemd-analyze", "time"], 8)[1].splitlines() or [""])[0])]


def collect(parts=(graphics, sound, network, bluetooth, rest, devices_without_driver)):
    results = []
    for part in parts:
        try:
            results += list(part())
        except Exception as error:        # one broken test must not hide the others
            results.append((BAD, part.__name__, f"test failed: {error}"))
    return results


def report(results, about):
    lines = [f"Vortex OS hardware test, {time.strftime('%d %b %Y %H:%M')}", ""]
    lines += [f"{name + ':':<18} {value}" for name, value in about]
    lines += [""] + [f"{state:<8} {name}: {value}" for state, name, value in results]
    bad = sum(1 for state, _n, _v in results if state == BAD)
    lines += ["", f"{bad} problem(s) found." if bad else "No problems found."]
    return "\n".join(lines) + "\n"


def save(folder=None):
    if not folder:
        found = system.run(["/usr/bin/xdg-user-dir", "DOCUMENTS"])[1].strip()
        folder = found if found.startswith("/") else Path.home()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"vortex-check-{time.strftime('%Y-%m-%d-%H%M')}.txt"
    path.write_text(report(collect(), facts()), encoding="utf-8")
    return path


if __name__ == "__main__":
    if len(sys.argv) > 2 or sys.argv[1:2] in (["-h"], ["--help"]):
        sys.exit(__doc__.strip())
    result = save(*sys.argv[1:])
    print(result.read_text(encoding="utf-8"))
    print("Saved:", result)
