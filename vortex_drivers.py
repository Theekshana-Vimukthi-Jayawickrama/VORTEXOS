#!/usr/bin/python3 -I
"""Vortex driver inventory. No downloads or changes during a scan."""
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import re
import subprocess
import sys

LIB = Path("/usr/local/lib/vortex")
MODPROBE = "/usr/sbin/modprobe"
PCI_CLASSES = {"01": "Storage", "02": "Network", "03": "Graphics",
               "04": "Multimedia", "0c": "Bus controller", "0d": "Wireless"}
USB_CLASSES = {"01": "Audio", "02": "Network", "03": "Input", "08": "Storage",
               "0e": "Camera", "e0": "Wireless", "ff": "USB interface"}
# Only drivers which match the kernel's device-specific modalias may be loaded.
GROUPS = {
    "firmware-iwlwifi": "iwlwifi iwlegacy iwl3945 iwl4965",
    "firmware-amd-graphics": "amdgpu radeon",
    "firmware-intel-graphics": "i915 xe",
    "firmware-nvidia-graphics": "nouveau",
    "firmware-realtek": "r8169 r8152 rtl8xxxu rtl8192ce rtl8192cu rtl8821ae rtl8723be",
    "firmware-atheros": "ath9k ath9k_htc ath10k_pci ath10k_usb ath11k_pci ath12k_pci",
    "firmware-brcm80211": "brcmfmac brcmsmac",
    "firmware-mediatek": "mt7921e mt7921u mt7925e mt7925u mt76x0u mt76x2u",
    "firmware-sof-signed": "sof_audio_pci_intel_tgl sof_audio_pci_intel_mtl",
    "firmware-bnx2": "bnx2",
    "firmware-bnx2x": "bnx2x",
}
FIRMWARE = {mod: pkg for pkg, mods in GROUPS.items() for mod in mods.split()}
BASIC = set("e1000 e1000e igb igc ixgbe virtio_net virtio_gpu virtio_pci bochs qxl "
            "vmwgfx vboxvideo snd_hda_intel snd_usb_audio usbhid uvcvideo btusb "
            "cdc_ether cdc_ncm rndis_host asix ax88179_178a tg3 atlantic".split())


def read(path):
    try:
        return path.read_text(errors="replace").strip()
    except OSError:
        return ""


def live():
    return "boot=live" in read(Path("/proc/cmdline")).split() or Path("/run/live/medium").exists()


def packages():
    data = read(Path("/var/lib/dpkg/status"))
    return {s.splitlines()[0][9:] for s in data.split("\n\n")
            if s.startswith("Package: ") and "\nStatus: install ok installed\n" in s}


def names(path=Path("/usr/share/misc/pci.ids")):
    result = {}
    vendor = ""
    for line in read(path).splitlines():
        if line.startswith("C "):
            break
        if re.match(r"^[a-f0-9]{4}  ", line):
            vendor = line[:4]
            result[vendor] = line[6:]
        elif line.startswith("\t") and not line.startswith("\t\t"):
            result[vendor + ":" + line[1:5]] = line[7:]
    return result


def resolve(alias):
    if not re.fullmatch(r"(pci|usb):[a-zA-Z0-9]{5,180}", alias):
        return []
    try:
        p = subprocess.run([MODPROBE, "--resolve-alias", alias], capture_output=True,
                           text=True, timeout=4)
        return list(dict.fromkeys(line.replace("-", "_") for line in p.stdout.split()
                                  if re.fullmatch(r"[A-Za-z0-9_-]+", line)))
    except (OSError, subprocess.TimeoutExpired):
        return []


def firmware(module, ident):
    if module == "btusb":
        return {"8087": "firmware-iwlwifi", "0bda": "firmware-realtek",
                "0cf3": "firmware-atheros", "0e8d": "firmware-mediatek"}.get(ident[:4], "")
    if re.fullmatch(r"rtw(?:88|89)_\w+", module):
        return "firmware-realtek"
    if module.startswith("snd_sof_pci_intel_"):
        return "firmware-sof-signed"
    return FIRMWARE.get(module, "")


@dataclass
class Device:
    bus: str
    slot: str
    kind: str
    ident: str
    name: str
    driver: str
    candidates: list
    package: str
    status: str
    load: str = ""


def scan(base=Path("/sys/bus"), lookup=resolve, installed=None, ids=None, safe=None):
    installed = packages() if installed is None else installed
    ids = names() if ids is None else ids
    if safe is None:
        safe = "nomodeset" in read(Path("/proc/cmdline")).split()
    devices = []
    for bus in ("pci", "usb"):
        for node in sorted((base / bus / "devices").glob("*")):
            if bus == "pci":
                kind = PCI_CLASSES.get(read(node / "class")[2:4])
                ident = ":".join(read(node / key)[2:] for key in ("vendor", "device"))
                title = " ".join((ids.get(ident[:4], ""), ids.get(ident, ""))).strip()
            else:
                if ":" not in node.name:
                    continue
                kind = USB_CLASSES.get(read(node / "bInterfaceClass"), "USB")
                if read(node / "bInterfaceClass") == "09":
                    continue
                parent = node.parent / node.name.split(":")[0]
                ident = ":".join(read(parent / key) for key in ("idVendor", "idProduct"))
                title = read(parent / "product")
            if not kind or not re.fullmatch(r"[0-9a-f]{4}:[0-9a-f]{4}", ident):
                continue
            link = node / "driver"
            driver = link.resolve().name if link.is_symlink() else ""
            module = (link / "module").resolve().name if (link / "module").is_symlink() else driver
            candidates = lookup(read(node / "modalias")) if not driver else []
            candidate = candidates[0] if len(candidates) == 1 else ""
            pkg = firmware((module or candidate).replace("-", "_"), ident)
            load = ""
            if driver:
                status = "Bound"
            elif safe and kind == "Graphics":
                status = "Safe graphics"
            elif len(candidates) > 1:
                status = "Multiple matches"
            elif candidate and (pkg or candidate in BASIC) and kind != "Storage":
                status, load = "Ready offline", candidate
            elif candidates:
                status = "Review required"
            else:
                status = "No match"
            if pkg and pkg not in installed:
                status += " / firmware absent"
            devices.append(Device(bus, node.name, kind, ident, title or kind, driver,
                                  candidates, pkg, status, load))
    return devices


def recommended(devices):
    result = {d.package for d in devices if d.package}
    if any(d.kind == "Graphics" and d.ident[:4] in {"1002", "8086", "10de"} for d in devices):
        result.update(("libgl1-mesa-dri", "mesa-vulkan-drivers"))
    return sorted(result)


def activate(devices, run=subprocess.run):
    modules = sorted({d.load for d in devices if d.load})
    if not modules:
        print("No unambiguous offline driver to load.")
    failed = []
    for module in modules:
        print("Loading", module, flush=True)
        if run([MODPROBE, "--use-blacklist", module], timeout=45).returncode:
            failed.append(module)
    if modules and not failed:
        print("Module requests completed. Check the Bound status after rescanning.")
    if failed:
        raise RuntimeError("Could not load " + ", ".join(failed))
    return modules


NVIDIA = {"nvidia-driver", "nvidia-open-driver", "nvidia-tesla-535-driver"}
ACTIONS = {
    "online": "Install or update matching firmware and Mesa from Debian",
    "cached": "Install matching packages from the local APT cache without downloads",
    "newer": "Install the Debian backports kernel alongside the current kernel",
    "detect": "Install Debian nvidia-detect and check all NVIDIA GPUs",
    "nvidia": "Install the recommended NVIDIA driver and matching kernel headers",
}


def nvidia_extras(driver):
    """What games need besides the driver. Debian only recommends these, and
    Vortex installs no recommends: Vulkan (DXVK, Proton), the 32-bit libraries
    (Steam and older games), the NVENC video encoder and the control panel."""
    legacy = re.fullmatch(r"nvidia-(tesla-\d+)-driver", driver)
    part = legacy[1] + "-" if legacy else ""
    return [f"nvidia-{part}vulkan-icd", f"nvidia-{part}vulkan-icd:i386",
            f"nvidia-{part}driver-libs:i386", f"libnvidia-{part}encode1", "nvidia-settings"]


def nvidia_package(devices, check=subprocess.check_output):
    cards = [d.ident for d in devices if d.kind == "Graphics" and d.ident.startswith("10de:")]
    if not cards:
        raise ValueError("No NVIDIA graphics controller detected.")
    packages_found = set()
    for card in cards:
        output = check(["/usr/bin/nvidia-detect", card], text=True, timeout=30)
        print(output)
        selected = re.findall(r"^    (nvidia-[a-z0-9-]*driver)$", output, re.M)
        if len(selected) != 1 or selected[0] not in NVIDIA:
            raise ValueError("No approved NVIDIA driver for " + card + ". Keep the current driver.")
        packages_found.add(selected[0])
    if len(packages_found) != 1:
        raise ValueError("NVIDIA GPUs require different branches. No change made.")
    return packages_found.pop()


def restore_point(comment):
    """A driver that breaks the screen can be undone from the boot menu."""
    sys.path.insert(0, str(LIB))
    import vortex_admin
    vortex_admin.safety_point(comment)
    vortex_admin.update_grub()


def install(action, devices, run=subprocess.run):
    if action not in ACTIONS or live():
        raise ValueError("Package changes require an installed Vortex system.")
    if not re.search(r"^VERSION_CODENAME=trixie$", read(Path("/etc/os-release")), re.M):
        raise ValueError("Only Debian 13 is supported.")
    apt = ["/usr/bin/apt-get", "-o", "Acquire::Retries=2", "-o", "DPkg::Lock::Timeout=30"]
    targets = recommended(devices)
    if action in ("detect", "nvidia", "newer"):
        source = "backports" if action == "newer" else "nvidia"
        apt += ["-o", f"Dir::Etc::sourcelist=/usr/share/vortex/{source}.sources",
                "-o", "Dir::Etc::sourceparts=-", "-o", "APT::Get::List-Cleanup=0"]
    if action == "newer":
        if packages() & (NVIDIA | {"nvidia-kernel-dkms", "nvidia-open-kernel-dkms"}):
            raise ValueError("A proprietary NVIDIA stack is installed. Check kernel compatibility manually.")
        targets = ["linux-image-amd64/trixie-backports"]
    elif action == "detect":
        if not any(d.kind == "Graphics" and d.ident.startswith("10de:") for d in devices):
            raise ValueError("No NVIDIA GPU found.")
        targets = ["nvidia-detect"]
    elif action == "nvidia":
        if Path("/sys/firmware/efi").exists():
            flags = list(Path("/sys/firmware/efi/efivars").glob("SecureBoot-*"))
            if not flags or flags[0].read_bytes()[4:5] != b"\0":
                raise ValueError("Secure Boot is on, and it blocks NVIDIA's driver. Turn Secure Boot off "
                                 "in the PC's firmware settings (often F2 or Del at power-on), then try again.")
        if "bpo" in os.uname().release:
            raise ValueError("Backports kernel detected. Verify compatible DKMS packages manually.")
        if "nvidia-detect" not in packages():       # picks the right driver for the card
            print("Checking which driver fits this card…", flush=True)
            run(apt + ["-qq", "update"], check=True)
            run(apt + ["-y", "-qq", "--no-remove", "--no-install-recommends", "install", "nvidia-detect"], check=True)
        driver = nvidia_package(devices)
        targets = [driver, *nvidia_extras(driver), "linux-headers-" + os.uname().release,
                   "linux-headers-amd64", "dkms"]
    if not targets:
        raise ValueError("No supported firmware package identified.")
    print("Requested packages:", *targets, flush=True)
    if action != "cached":
        run(apt + ["--error-on=any", "update"], check=True)
    else:
        apt += ["--no-download"]
    args = ["--no-remove", "--no-install-recommends", "install", *targets]
    run(apt + ["-s", *args], check=True)
    if run is subprocess.run:
        restore_point("Before driver change: " + action)
    run(apt + ["-y", *args], check=True)
    if action == "detect":
        print("Recommended:", nvidia_package(devices))
    else:
        print("APT finished. Restart when ready, then check the driver again.")


def plain_status(device, installed):
    """(short words for people, whether it needs attention)."""
    if device.load:
        return "Can be turned on", True
    if device.package and device.package not in installed:   # without it a driver may load but not work
        return "Needs a download", True
    if device.driver == "nouveau":
        return "Basic driver", True
    if device.driver:
        return "Working", False
    return "No driver found", True


def main(args):
    if args == ["--json"]:
        print(json.dumps([asdict(d) for d in scan()]))
    elif args == ["--activate"] and os.geteuid() == 0:
        activate(scan())
    elif len(args) == 2 and args[0] == "--admin" and os.geteuid() == 0:
        install(args[1], scan())
    elif not args and os.geteuid() != 0:
        os.execv("/usr/local/bin/vortex-shell", ["vortex-shell", "drivers"])
    else:
        raise ValueError("Open Drivers from the Start menu.")


if __name__ == "__main__":
    try:
        main(sys.argv[1:])
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
