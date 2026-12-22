"""Vortex hardware detection. Read-only, unprivileged, cached per user.

Classifies the PC into an internal profile (Ultra Lite, Legacy, Low, Mid,
High or Laptop). Profiles tune defaults only; they are not user modes.
Everything here reads /proc and /sys. The only program it runs is
/usr/bin/vulkaninfo, with a fixed path, no shell and a timeout.
"""
import hashlib
import json
import os
import stat
import subprocess
import tempfile
from pathlib import Path

CACHE_VERSION = 1
PROFILES = ("Ultra Lite", "Legacy", "Low", "Mid", "High", "Laptop")

# network_icon: nm-applet measured 61 MiB PSS in a VM (19 Dec 2026), so the
# three low-memory profiles start it only on demand ("Wi-Fi & network" in
# Vortex Play, or the Settings menu). NetworkManager still connects
# automatically to wired and saved Wi-Fi networks without it.
# Profile boundaries in GiB of MemTotal. MemTotal is a little below the
# installed RAM (the kernel and integrated graphics take a share), so a
# "4 GB" PC reports about 3.6-3.8 GiB.
ULTRA_LITE_MAX_GIB = 2.5
LEGACY_MAX_GIB = 3.5
LOW_MAX_GIB = 6
MID_MAX_GIB = 12
ZRAM_CAP_MIB = 8192
VULKANINFO = "/usr/bin/vulkaninfo"
VENDORS = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}

SETTINGS = {
    "Ultra Lite": {
        "idle_target": "200–250 MB",
        "era": "light native Linux games and older games up to around 2005",
        "mangohud": False, "close_launcher": True, "network_icon": False,
        "games": ["Neverball (installed)", "SuperTux", "Frozen Bubble", "OpenTTD"],
    },
    "Legacy": {
        "idle_target": "250–300 MB",
        "era": "native Linux games and older games up to around 2008",
        "mangohud": False, "close_launcher": True, "network_icon": False,
        "games": ["Neverball (installed)", "SuperTux", "OpenTTD", "OpenArena"],
    },
    "Low": {
        "idle_target": "300–350 MB",
        "era": "games up to around 2012–2015",
        "mangohud": False, "close_launcher": True, "network_icon": False,
        "games": ["Neverball (installed)", "SuperTuxKart", "Xonotic (low settings)", "OpenTTD"],
    },
    "Mid": {
        "idle_target": "350–450 MB",
        "era": "most games up to around 2020, many newer ones at low settings",
        "mangohud": False, "close_launcher": False, "network_icon": True,
        "games": ["Neverball (installed)", "SuperTuxKart", "Xonotic", "0 A.D."],
    },
    "High": {
        "idle_target": "450–600 MB",
        "era": "modern games",
        "mangohud": True, "close_launcher": False, "network_icon": True,
        "games": ["Neverball (installed)", "0 A.D.", "Xonotic", "Veloren"],
    },
    "Laptop": {
        "idle_target": "350–450 MB",
        "era": "most games up to around 2020; plug in the charger for best speed",
        "mangohud": False, "close_launcher": False, "network_icon": True,
        "games": ["Neverball (installed)", "SuperTuxKart", "Xonotic", "0 A.D."],
    },
}


def _read(path, default=""):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return default


def zram_mib(mem_kib):
    """Size zram-generator gives with min(ram, 8192), in MiB."""
    return min(mem_kib // 1024, ZRAM_CAP_MIB)


def read_facts(root="/"):
    """Collect hardware facts from a /proc and /sys tree (root for tests)."""
    root = Path(root)
    meminfo = _read(root / "proc/meminfo")
    mem_kib = next((int(line.split()[1]) for line in meminfo.splitlines()
                    if line.startswith("MemTotal:")), 0)
    cpuinfo = _read(root / "proc/cpuinfo")
    model, flags, threads = "unknown", set(), 0
    for line in cpuinfo.splitlines():
        key, _, value = line.partition(":")
        key = key.strip()
        if key == "processor":
            threads += 1
        elif key == "model name" and model == "unknown":
            model = value.strip()
        elif key == "flags" and not flags:
            flags = set(value.split())
    gpus = []
    for device in sorted((root / "sys/bus/pci/devices").glob("*")):
        if _read(device / "class").startswith("0x03"):
            driver = device / "driver"
            vendor = _read(device / "vendor")
            gpus.append({
                "vendor": VENDORS.get(vendor, vendor or "unknown"),
                "device": _read(device / "device") or "unknown",
                "driver": driver.resolve().name if driver.exists() else "none",
            })
    storage = "unknown"
    rank = {"unknown": 0, "hdd": 1, "ssd": 2, "nvme": 3}
    for disk in sorted((root / "sys/block").glob("*")):
        name = disk.name
        if name.startswith(("loop", "ram", "zram", "sr", "dm-", "md", "fd")):
            continue
        if _read(disk / "removable") == "1":
            continue  # the live USB stick is not where games will live
        kind = ("nvme" if name.startswith("nvme")
                else "hdd" if _read(disk / "queue/rotational") == "1" else "ssd")
        if rank[kind] > rank[storage]:
            storage = kind
    battery = False
    for supply in (root / "sys/class/power_supply").glob("*"):
        if _read(supply / "type") == "Battery" and _read(supply / "scope") != "Device":
            battery = True
    return {
        "mem_kib": mem_kib, "cpu": model, "threads": threads,
        "sse4_2": "sse4_2" in flags, "avx": "avx" in flags, "avx2": "avx2" in flags,
        "gpus": gpus, "storage": storage, "battery": battery,
    }


def vulkan_available(runner=subprocess.run):
    """True if a hardware Vulkan device is present, False if not, None if unknown."""
    if not os.access(VULKANINFO, os.X_OK):
        return None
    try:
        result = runner([VULKANINFO, "--summary"], capture_output=True, text=True, timeout=8)
    except (OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return False
    types = [line.split("=", 1)[1].strip() for line in result.stdout.splitlines()
             if line.strip().startswith("deviceType")]
    return any(kind != "PHYSICAL_DEVICE_TYPE_CPU" for kind in types)


def classify(facts, vulkan):
    """Return (profile, reasons). Reasons are short plain-language strings."""
    gib = facts["mem_kib"] / (1024 * 1024)
    ram = f"{gib:.1f} GB RAM"
    if gib < ULTRA_LITE_MAX_GIB:
        return "Ultra Lite", [ram]
    if gib < LEGACY_MAX_GIB:
        return "Legacy", [ram]
    if not facts["avx"]:
        return "Legacy", [ram, "processor without AVX (many games since ~2015 need it)"]
    if vulkan is False:
        return "Legacy", [ram, "graphics without Vulkan (no DXVK for Windows games)"]
    if gib < LOW_MAX_GIB:
        profile, reasons = "Low", [ram]
    elif not facts["avx2"]:
        profile, reasons = "Low", [ram, "processor without AVX2"]
    elif gib < MID_MAX_GIB:
        profile, reasons = "Mid", [ram]
    elif vulkan is not True:
        profile, reasons = "Mid", [ram, "Vulkan support not confirmed"]
    elif facts["storage"] not in ("ssd", "nvme"):
        profile, reasons = "Mid", [ram, "no SSD found (slow loading)"]
    else:
        profile, reasons = "High", [ram, "AVX2", "Vulkan", facts["storage"].upper()]
    if facts["battery"] and profile in ("Mid", "High"):
        return "Laptop", reasons + ["battery present"]
    return profile, reasons


def fingerprint(facts, root="/"):
    """Changes when hardware, kernel or installed Vulkan drivers change."""
    root = Path(root)
    icds = sorted(str(p.name) for d in ("usr/share/vulkan/icd.d", "etc/vulkan/icd.d")
                  for p in (root / d).glob("*.json"))
    blob = json.dumps({"kernel": _read(root / "proc/sys/kernel/osrelease"),
                       "facts": facts, "icds": icds}, sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def default_cache_path():
    base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "vortex" / f"hardware-v{CACHE_VERSION}.json"


def _valid(data):
    try:
        facts = data["facts"]
        ok = (data["version"] == CACHE_VERSION
              and data["profile"] in PROFILES
              and isinstance(data["fingerprint"], str) and len(data["fingerprint"]) == 64
              and data["vulkan"] in (True, False, None)
              and all(isinstance(r, str) for r in data["reasons"])
              and isinstance(facts["mem_kib"], int)
              and isinstance(facts["cpu"], str)
              and isinstance(facts["gpus"], list)
              and facts["storage"] in ("unknown", "hdd", "ssd", "nvme")
              and isinstance(facts["battery"], bool))
    except (KeyError, TypeError):
        return False
    return ok


def load_cache(path):
    """Read the cache only if it is a small regular file we own and only we can write."""
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if (not stat.S_ISREG(info.st_mode) or info.st_size > 65536
                or (os.name == "posix"
                    and (info.st_uid != os.getuid() or info.st_mode & 0o022))):
            return None
        with os.fdopen(fd, "r", encoding="utf-8") as handle:
            fd = None
            data = json.load(handle)
    except (OSError, ValueError):
        return None
    finally:
        if fd is not None:
            os.close(fd)
    return data if isinstance(data, dict) and _valid(data) else None


def save_cache(path, data):
    """Atomic write with private permissions. Failure only means no cache."""
    path = Path(path)
    try:
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if path.parent.is_symlink():
            return False
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".hardware-", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, path)
        except OSError:
            os.unlink(tmp)
            raise
    except OSError:
        return False
    return True


def detect(root="/", cache=None, probe=vulkan_available):
    """Return the detection result, reusing the cache while the fingerprint matches."""
    facts = read_facts(root)
    current = fingerprint(facts, root)
    cache = default_cache_path() if cache is None else cache
    cached = load_cache(cache) if cache else None
    if cached and cached["fingerprint"] == current:
        return cached
    vulkan = probe()
    profile, reasons = classify(facts, vulkan)
    result = {"version": CACHE_VERSION, "fingerprint": current, "facts": facts,
              "vulkan": vulkan, "profile": profile, "reasons": reasons}
    if cache:
        save_cache(cache, result)
    return result


def summary(result):
    """Plain-language lines for System check."""
    profile = result["profile"]
    settings = SETTINGS[profile]
    facts = result["facts"]
    vulkan = {True: "yes", False: "no", None: "unknown"}[result["vulkan"]]
    return [
        f"Your PC: {profile} profile, best for {settings['era']}.",
        "Why: " + ", ".join(result["reasons"]) + ".",
        f"Idle memory target for this profile: {settings['idle_target']} (target, not a measured result).",
        f"Compressed swap (zram): up to {zram_mib(facts['mem_kib']):,} MiB of data.",
        f"Vulkan: {vulkan}  ·  Storage: {facts['storage'].upper()}  ·  CPU threads: {facts['threads']}",
        "Free games to look for: " + "; ".join(settings["games"]),
    ]


if __name__ == "__main__":
    print("\n".join(summary(detect())))
