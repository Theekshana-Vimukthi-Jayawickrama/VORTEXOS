#!/usr/bin/python3
"""Desktop logic for the Vortex shell. No GUI code, so it can be tested alone."""
import json
import os
import re
import shlex
import subprocess
import time
from pathlib import Path

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "vortex/settings.json"
DEFAULTS = {"effects": "auto", "overlay": False, "wallpaper": "", "display": {},
            "screen_off_minutes": 10, "keyboard": "", "pinned": [], "update_reminder": True,
            "backup_settings": False, "text_size": 100, "high_contrast": False, "screen_reader": False}
TEXT_SIZES = (100, 125, 150, 200)
WALLPAPER = "/usr/share/vortex/wallpaper.png"
BACKGROUND = ["/usr/bin/choom", "-n", "900", "--", "/usr/bin/systemd-run", "--user", "--quiet",
              "--collect", "--scope", "--slice=vortex-background.slice", "-p", "OnSuccess=vortex-tidy.service", "--"]
TIDY = ["/usr/bin/systemctl", "--user", "--no-block", "start", "vortex-tidy.service"]
GAME = ["/usr/local/bin/vortex-game", "--"]
# Vortex's own windows and the launcher keep normal priority.
FOREGROUND = ("/usr/local/", "/usr/bin/pkexec")
# Heavy programs whose menu entry does not say so.
HEAVY = re.compile(r"\b(handbrake|ghb|resolve|lightworks|blender|kdenlive|shotcut|openshot|pitivi)\b", re.IGNORECASE)


def run(argv, timeout=8):
    """(return code, output). Never raises for a missing or slow tool."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout,
                              errors="replace")
        return done.returncode, done.stdout + (done.stderr if done.returncode else "")
    except (OSError, subprocess.TimeoutExpired) as error:
        return None, str(error)


# --- settings ---------------------------------------------------------------
def load_settings(path=None):
    settings = dict(DEFAULTS)
    try:
        data = json.loads(Path(path or CONFIG).read_text(encoding="utf-8"))
        settings.update({k: v for k, v in data.items()
                         if k in DEFAULTS and type(v) is type(DEFAULTS[k])})
    except (OSError, ValueError, AttributeError):
        pass
    if settings["effects"] not in ("auto", "on", "off"):
        settings["effects"] = "auto"
    if settings["text_size"] not in TEXT_SIZES:
        settings["text_size"] = 100
    return settings


def save_settings(changes, path=None):
    path = Path(path or CONFIG)
    settings = load_settings(path)
    settings.update({k: v for k, v in changes.items() if k in DEFAULTS})
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(settings, indent=1), encoding="utf-8")
    os.replace(temp, path)
    return settings


# --- password window ---------------------------------------------------------
PKEXEC = ["/usr/bin/pkexec", "--disable-internal-agent"]
NO_AGENT = ("No authentication agent found", "Interactive authentication required")


def ensure_agent(proc="/proc", popen=subprocess.Popen):
    """Start the password window helper when a system change needs it.

    It uses 38 MiB, so it does not run all the time. Returns True if started.
    """
    for entry in Path(proc).glob("[0-9]*/comm"):
        try:
            if entry.read_text().strip() == "lxpolkit" and entry.stat().st_uid == os.getuid():
                return False
        except OSError:
            continue
    try:
        popen(["/usr/bin/lxpolkit"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
              stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        return False
    return True


def approve(argv, on_line=None, tries=60, popen=subprocess.Popen, sleep=time.sleep, agent=ensure_agent):
    """Run a command that asks for the administrator password.

    Returns (exit code, output). The password helper needs a moment to
    register, longer on a slow disk, so "no agent" means try again.
    """
    agent()
    for attempt in range(tries):
        lines, waiting = [], False
        process = popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                        text=True, errors="replace")
        for line in process.stdout:
            line = line.rstrip("\n")
            if any(phrase in line for phrase in NO_AGENT):
                waiting = True
            if waiting:
                continue
            lines.append(line)
            if on_line:
                on_line(line)
        code = process.wait()
        if not waiting:
            return code, "\n".join(lines)
        sleep(0.5)
    return 127, "The password window could not be opened."


# --- desktop effects --------------------------------------------------------
def effects_mode(setting, profile, renderer):
    """Which compositor config to run: "gpu", "software" or "off".

    Real GPU: picom glx + dual_kawase blur. Software rendering (VM, no GPU
    driver yet): off, because the processor would have to draw it. Only an
    explicit "on" gives the light picom xrender config there.
    """
    if setting == "off":
        return "off"
    software = not renderer or any(n in renderer.lower() for n in
                                   ("llvmpipe", "softpipe", "swrast", "software"))
    if software:
        return "software" if setting == "on" else "off"
    if setting == "on" or profile in ("Low", "Mid", "High", "Laptop"):
        return "gpu"
    return "off"


def effects_wanted(setting, profile, renderer):
    return effects_mode(setting, profile, renderer) != "off"


def controllers(path="/proc/bus/input/devices"):
    """Names of connected game controllers."""
    try:
        blocks = Path(path).read_text(errors="replace").split("\n\n")
    except OSError:
        return []
    found = []
    for block in blocks:
        name = re.search(r'^N: Name="(.*)"', block, re.M)
        if name and re.search(r"^H: Handlers=.*\bjs\d+", block, re.M):
            found.append(name[1])
    return list(dict.fromkeys(found))


def graphics_advice(cards, names=None):
    """(needs the user to act, one plain sentence) from vortex_boost.gpus()."""
    names = names or {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}
    if not cards:
        return False, "No graphics card was detected."
    for vendor, driver, _boot in cards:
        if vendor == "0x10de" and driver != "nvidia":
            return True, ("Your NVIDIA card runs on a basic driver. Games need NVIDIA's own driver.")
    missing = [names.get(v, "Unknown") for v, driver, _boot in cards if not driver]
    if missing:
        return True, f"No driver is running for your {missing[0]} graphics."
    found = " and ".join(dict.fromkeys(names[v] + " " for v, _d, _b in cards if v in names)).replace("  ", " ")
    return False, f"Your {found}graphics driver is ready. Nothing to do."


# --- applications -----------------------------------------------------------
def command_for(commandline, categories="", terminal=False):
    """Turn a .desktop Exec line into the argument list Vortex starts."""
    argv = [part for part in shlex.split(commandline)
            if not re.fullmatch(r"%[a-zA-Z]", part)]
    argv = [part.replace("%%", "%") for part in argv]
    if not argv:
        raise ValueError("This app has no command.")
    if terminal:
        argv = ["/usr/bin/xterm", "-e", *argv]
    kinds = categories.split(";")
    stores = ("steam", "minigalaxy", "lutris", "heroic", "flatpak", "vortex")
    if "Game" in kinds and not any(s in Path(argv[0]).name for s in stores):
        return GAME + argv
    if argv[0].startswith(FOREGROUND) or Path(argv[0]).name.startswith(("vortex", "steam")):
        return argv
    return BACKGROUND + argv


def is_heavy(commandline, categories=""):
    """True for video editors and 3D programs: they need what an AI training is using."""
    kinds = set(categories.split(";"))
    return bool("3DGraphics" in kinds or ("AudioVideoEditing" in kinds and "Audio" not in kinds) or HEAVY.search(commandline))


def matches(query, *texts):
    words = query.casefold().split()
    joined = " ".join(t.casefold() for t in texts if t)
    return all(word in joined for word in words)


# --- displays ---------------------------------------------------------------
def parse_xrandr(text):
    """[{name, primary, modes: {"1920x1080": [60.0, 144.0]}, current: (mode, rate)}]"""
    outputs, current = [], None
    for line in text.splitlines():
        head = re.match(r"(\S+) connected( primary)?", line)
        if head:
            current = {"name": head[1], "primary": bool(head[2]), "modes": {}, "current": None}
            outputs.append(current)
        elif re.match(r"\S", line):
            current = None
        elif current is not None:
            mode = re.match(r"\s+(\d+x\d+)i?\s+(.*)", line)
            if mode:
                for rate, active in re.findall(r"(\d+\.\d+)\s?(\*?)", mode[2]):
                    rates = current["modes"].setdefault(mode[1], [])
                    if float(rate) not in rates:
                        rates.append(float(rate))
                    if active:
                        current["current"] = (mode[1], float(rate))
    return outputs


def display_command(output, mode, rate):
    if not (re.fullmatch(r"[A-Za-z0-9-]+", output) and re.fullmatch(r"\d+x\d+", mode)):
        raise ValueError("Unknown display mode.")
    return ["/usr/bin/xrandr", "--output", output, "--mode", mode, "--rate", f"{float(rate):.2f}"]


# --- Wi-Fi ------------------------------------------------------------------
def _split_terse(line):
    return [part.replace("\\:", ":").replace("\\\\", "\\")
            for part in re.split(r"(?<!\\):", line)]


def parse_wifi(text):
    """nmcli -t -f IN-USE,SSID,SIGNAL,SECURITY → strongest entry per network."""
    networks = {}
    for line in text.splitlines():
        parts = _split_terse(line)
        if len(parts) != 4 or not parts[1]:
            continue
        item = {"active": parts[0] == "*", "ssid": parts[1],
                "signal": int(parts[2]) if parts[2].isdigit() else 0, "secure": bool(parts[3].strip("- "))}
        old = networks.get(item["ssid"])
        if old is None or item["active"] or (item["signal"] > old["signal"] and not old["active"]):
            networks[item["ssid"]] = item
    return sorted(networks.values(), key=lambda n: (not n["active"], -n["signal"]))


# --- sound ------------------------------------------------------------------
def parse_volume(text):
    match = re.search(r"Volume:\s*([\d.]+)", text)
    return (min(1.0, float(match[1])) if match else None), "[MUTED]" in text


# --- notifications ----------------------------------------------------------
def parse_history(text):
    """dunstctl history → [{app, title, body, id}], newest first."""
    try:
        groups = json.loads(text)["data"]
    except (ValueError, KeyError, TypeError):
        return []
    value = lambda n, k: str((n.get(k) or {}).get("data", ""))  # noqa: E731
    clean = lambda t: re.sub(r"<[^>]*>", "", t)  # noqa: E731
    return [{"app": value(n, "appname"), "title": clean(value(n, "summary")),
             "body": clean(value(n, "body")), "id": value(n, "id")}
            for group in groups for n in group][:60]


# --- processes --------------------------------------------------------------
class Sampler:
    """CPU and memory use per process between two refreshes. No threads."""

    def __init__(self, proc="/proc"):
        self.proc, self.last, self.total = Path(proc), {}, 0
        self.busy = self.cpu = 0
        self.kernel, self.count = set(), 0   # numbers of kernel threads, skipped for a minute

    def _cpu(self):
        fields = [int(v) for v in (self.proc / "stat").read_text().split("\n", 1)[0].split()[1:9]]
        idle = fields[3] + fields[4]
        return sum(fields), sum(fields) - idle

    def memory(self):
        data = {}
        for line in (self.proc / "meminfo").read_text().splitlines():
            key, _, rest = line.partition(":")
            data[key] = int(rest.split()[0])
        return data["MemTotal"] // 1024, (data["MemTotal"] - data["MemAvailable"]) // 1024

    def sample(self):
        total, busy = self._cpu()
        span = max(1, total - self.total)
        self.cpu = round(100 * (busy - self.busy) / span) if self.total else 0
        rows, seen = [], {}
        self.count += 1
        if self.count % 30 == 0:             # numbers are used again some day
            self.kernel.clear()
        for entry in os.listdir(self.proc):
            if not entry.isdigit() or entry in self.kernel:
                continue
            try:
                with open(f"{self.proc}/{entry}/stat", errors="replace") as file:
                    stat = file.read()
                uid = os.stat(f"{self.proc}/{entry}").st_uid
            except OSError:
                continue
            name = stat[stat.index("(") + 1:stat.rindex(")")]
            fields = stat[stat.rindex(")") + 2:].split()
            if int(fields[6]) & 0x200000:   # PF_KTHREAD: never has memory of its own
                self.kernel.add(entry)
                continue
            pages = int(fields[21])
            if pages == 0:
                continue
            pid, used = int(entry), int(fields[11]) + int(fields[12])
            start = fields[19]
            seen[(pid, start)] = used
            before = self.last.get((pid, start), used)
            rows.append({"pid": pid, "name": name, "uid": uid, "start": start,
                         "cpu": 100 * (used - before) / span if self.total else 0.0,
                         "mib": pages * 4 / 1024})
        self.last, self.total, self.busy = seen, total, busy
        return sorted(rows, key=lambda r: (-r["cpu"], -r["mib"]))


ESSENTIAL = {"Xorg", "icewm", "icewm-session", "systemd", "dbus-daemon", "lightdm", "(sd-pam)",
             "pipewire", "wireplumber", "pipewire-pulse"}


def may_end(row, uid):
    return row["uid"] == uid and row["name"] not in ESSENTIAL


def same_process(row, proc="/proc"):
    """True if the pid still belongs to the process shown in the list."""
    try:
        stat = (Path(proc) / str(row["pid"]) / "stat").read_text(errors="replace")
    except OSError:
        return False
    return stat[stat.rindex(")") + 2:].split()[19] == row["start"]
