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
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

SYSTEMCTL = "/usr/bin/systemctl"
SLICE = "vortex-background.slice"
TRAINING, TRAINING_JOB = "vortex-training.slice", "vortex-ai-job.service"      # see vortex_ai.py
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


def background_cgroup():
    """The cgroup folder of every browser, chat and store window, or None."""
    uid = os.getuid()
    path = Path(f"/sys/fs/cgroup/user.slice/user-{uid}.slice/user@{uid}.service/vortex.slice/{SLICE}")
    return path if (path / "memory.reclaim").exists() else None


def total_mib():
    match = re.search(r"MemTotal:\s+(\d+)", _read("/proc/meminfo"))
    return int(match[1]) // 1024 if match else 0


def reclaim_amount(total, available, used):
    """MiB of idle background memory to compress before a game.

    Only when free memory is short of what a big game wants (60% of the PC,
    at most 12 GiB). A quarter stays in place so the apps answer at once.
    """
    wanted = min(total * 0.6, 12288)
    return int(min(wanted - available, used * 0.75)) if available < wanted and used > 100 else 0


def reclaim(group=None):
    """Compress memory that background apps are not using. They stay open."""
    group = group or background_cgroup()
    if not group:
        return 0
    try:
        used = int(_read(group / "memory.current", "0")) // 2**20
        amount = reclaim_amount(total_mib(), available_mib(), used)
        # In steps: the kernel stops early with an error once nothing idle is left.
        for _ in range(0, amount, 64):
            (group / "memory.reclaim").write_text("64M")
    except (OSError, ValueError):
        pass
    return max(0, used - int(_read(group / "memory.current", "0")) // 2**20)


def set_weight(weight, run=_run):
    return run([SYSTEMCTL, "--user", "set-property", "--runtime", SLICE,
                f"CPUWeight={weight}"])[0] == 0


def training(run=_run):
    """True while an AI training runs and the user has not paused it.

    The job, not its slice: a slice stays "active" when empty, and nothing can
    start in a frozen one.
    """
    code, text = run([SYSTEMCTL, "--user", "show", TRAINING_JOB, "-p", "ActiveState,FreezerState"])
    return code == 0 and "ActiveState=active" in text and "FreezerState=running" in text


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
    if training(run):                     # an AI training waits until the game is over
        state["training_paused"] = run([SYSTEMCTL, "--user", "freeze", TRAINING], 15)[0] == 0
    if background_cgroup():               # takes a second or two; the game need not wait
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "reclaim"], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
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
    if state.get("training_paused"):
        run([SYSTEMCTL, "--user", "thaw", TRAINING], 15)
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
    run([SYSTEMCTL, "--user", "--no-block", "start", "vortex-tidy.service"])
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
        env.setdefault("MANGOHUD_DLSYM", "1")   # many native games (SDL) are only seen with this
        argv = ["/usr/bin/mangohud"] + argv
    return argv, env


def record_flag(home=None):
    return Path(home or Path.home()) / ".local/state/vortex/record-next"


def record_next(folder, home=None):
    """The next game writes its frame times to this folder (one CSV per 60 seconds)."""
    Path(folder).mkdir(parents=True, exist_ok=True)
    flag = record_flag(home)
    flag.parent.mkdir(parents=True, exist_ok=True)
    flag.write_text(str(folder))


def recording_env(env, home=None):
    """Turn MangoHud's recording on if the user asked for it; counts for one game only."""
    flag = record_flag(home)
    try:
        folder = flag.read_text().strip()
        flag.unlink()
    except OSError:
        return env
    if not folder or "," in folder:        # MangoHud separates its options with commas
        return env
    return dict(env, MANGOHUD="1", VORTEX_OVERLAY="1", MANGOHUD_CONFIG="fps,frametime,cpu_stats,gpu_stats,ram,vram,"
                f"output_folder={folder},log_duration=60,log_interval=0,toggle_logging=Shift_L+F2")


def register(pid, run=_run):
    """Ask GameMode to look after this process and everything it starts.

    gamemoderun preloads a library into every helper program instead. That
    library is missing inside Proton's container, and one Wine helper that
    stays behind would keep Gaming Mode on after the game.
    """
    name = "com.feralinteractive.GameMode"
    return run(["/usr/bin/busctl", "--user", "--timeout=5", "call", name, "/com/feralinteractive/GameMode",
                name, "RegisterGame", "i", str(pid)])


def main(argv):
    if Path(argv[0]).name == "vortex-game":
        try:
            args, env = game_command(argv[1:], recording_env(os.environ), gpus())
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        register(os.getpid())            # exec keeps this process id, so the game is registered
        os.execvpe(args[0], args, env)
    action = argv[1] if len(argv) == 2 else ""
    if action == "start":
        start()
    elif action == "end":
        end()
    elif action == "reclaim":
        print(f"{reclaim()} MiB of background apps compressed")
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
