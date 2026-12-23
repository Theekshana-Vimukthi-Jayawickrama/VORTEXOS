#!/usr/bin/python3
"""Vortex Gaming Mode: everything that changes while a game runs.

GameMode calls "vortex-boost start" when the first game registers and
"vortex-boost end" when the last one exits (see /etc/gamemode.ini), so this
works for Steam, Heroic, Wine and native games alike, and is undone even if
the launcher or the game crashes. GameMode itself switches the CPU governor.

  vortex-boost start | end | status
  vortex-game [--] COMMAND...     run any game with Gaming Mode (for Steam:
                                  set launch options to: vortex-game %command%)

Nothing here kills a user's program. The only process stopped is the desktop
effects compositor, which is started again afterwards.
"""
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

SYSTEMCTL = "/usr/bin/systemctl"
SLICE = "vortex-background.slice"
NORMAL_WEIGHT, GAMING_WEIGHT = 50, 10   # must match vortex-background.slice
EFFECTS = "/usr/local/bin/vortex-effects"
NETBOOST = "/usr/local/lib/vortex/vortex-netboost"


def _run(argv, timeout=5):
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return done.returncode, done.stdout.strip()
    except (OSError, subprocess.TimeoutExpired):
        return None, ""


def _read(path, default=""):
    try:
        return Path(path).read_text(errors="replace").strip()
    except OSError:
        return default


def state_file():
    base = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return Path(base) / "vortex-boost.json"


def own_pids(comm, proc="/proc"):
    """Process ids of this user's processes with exactly this name."""
    found = []
    for entry in Path(proc).glob("[0-9]*/comm"):
        try:
            if entry.stat().st_uid == os.getuid() and entry.read_text().strip() == comm:
                found.append(int(entry.parent.name))
        except (OSError, ValueError):
            continue
    return found


def available_mib():
    for line in _read("/proc/meminfo").splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 0


def set_weight(weight, run=_run):
    return run([SYSTEMCTL, "--user", "set-property", "--runtime", SLICE,
                f"CPUWeight={weight}"])[0] == 0


def start(run=_run, pids=own_pids, kill=os.kill, path=None):
    """Enter Gaming Mode once. Returns the saved state."""
    path = path or state_file()
    if path.exists():
        return json.loads(path.read_text())
    state = {"started": int(time.time()), "ram_before_mib": available_mib(),
             "effects": False, "notifications_paused": None, "dpms": False,
             "wifi": False}
    compositor = pids("picom")
    for pid in compositor:
        try:
            kill(pid, signal.SIGTERM)
            state["effects"] = True
        except OSError:
            pass
    if pids("dunst"):
        code, paused = run(["/usr/bin/dunstctl", "is-paused"])
        if code == 0 and paused == "false":
            run(["/usr/bin/dunstctl", "set-paused", "true"])
            state["notifications_paused"] = False
    code, xset = run(["/usr/bin/xset", "q"])
    if code == 0 and "DPMS is Enabled" in xset:
        run(["/usr/bin/xset", "s", "off", "-dpms"])
        state["dpms"] = True
    if any(Path("/sys/class/net").glob("*/wireless")) and os.access(NETBOOST, os.X_OK):
        state["wifi"] = run(["/usr/bin/pkexec", "--disable-internal-agent", NETBOOST, "on"])[0] == 0
    set_weight(GAMING_WEIGHT, run)
    state["ram_after_mib"] = available_mib()
    path.write_text(json.dumps(state))
    return state


def end(run=_run, popen=subprocess.Popen, path=None):
    """Leave Gaming Mode and put back exactly what start() changed."""
    path = path or state_file()
    try:
        state = json.loads(path.read_text())
    except (OSError, ValueError):
        state = {}
    set_weight(NORMAL_WEIGHT, run)
    if state.get("wifi"):
        run(["/usr/bin/pkexec", "--disable-internal-agent", NETBOOST, "off"])
    if state.get("dpms"):
        run(["/usr/bin/xset", "s", "on", "+dpms"])
    if state.get("notifications_paused") is False:
        run(["/usr/bin/dunstctl", "set-paused", "false"])
    if state.get("effects"):
        try:
            popen([EFFECTS, "start"], stdout=subprocess.DEVNULL,
                  stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass
    try:
        path.unlink()
    except OSError:
        pass
    return state


def gpus(root="/"):
    """[(vendor id, driver, is_boot_display)] for every graphics controller."""
    found = []
    for dev in sorted((Path(root) / "sys/bus/pci/devices").glob("*")):
        if _read(dev / "class").startswith("0x03"):
            link = dev / "driver"
            driver = link.resolve().name if link.exists() else ""
            found.append((_read(dev / "vendor"), driver, _read(dev / "boot_vga") == "1"))
    return found


def gpu_env(cards):
    """Environment that sends a game to the fast GPU on two-GPU laptops."""
    bound = [c for c in cards if c[1] and c[1] != "vfio-pci"]
    if len(bound) < 2:
        return {}
    if any(vendor == "0x10de" and driver == "nvidia" for vendor, driver, _ in bound):
        return {"__NV_PRIME_RENDER_OFFLOAD": "1", "__GLX_VENDOR_LIBRARY_NAME": "nvidia",
                "__VK_LAYER_NV_optimus": "NVIDIA_only"}
    return {"DRI_PRIME": "1"}


def game_command(args, env, cards, access=os.access):
    """(argv, env) that runs a game with Gaming Mode on the right GPU."""
    if args and args[0] == "--":
        args = args[1:]
    if not args:
        raise ValueError("Give a game command to run.")
    env = dict(env)
    for key, value in gpu_env(cards).items():
        env.setdefault(key, value)       # the user's own choice wins
    env.setdefault("__GL_SHADER_DISK_CACHE_SKIP_CLEANUP", "1")
    argv = list(args)
    if env.get("VORTEX_OVERLAY") == "1" and access("/usr/bin/mangohud", os.X_OK):
        argv = ["/usr/bin/mangohud"] + argv
    if access("/usr/games/gamemoderun", os.X_OK):
        argv = ["/usr/games/gamemoderun"] + argv
    return argv, env


def main(argv):
    if Path(argv[0]).name == "vortex-game":
        try:
            args, env = game_command(argv[1:], os.environ, gpus())
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        os.execvpe(args[0], args, env)
    action = argv[1] if len(argv) == 2 else ""
    if action == "start":
        start()
    elif action == "end":
        end()
    elif action == "status":
        active = state_file().exists()
        governor = _read("/sys/devices/system/cpu/cpu0/cpufreq/scaling_governor", "not available")
        print(f"Gaming Mode: {'on' if active else 'off'}\nCPU governor: {governor}\n"
              f"Desktop effects: {'on' if own_pids('picom') else 'off'}")
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
