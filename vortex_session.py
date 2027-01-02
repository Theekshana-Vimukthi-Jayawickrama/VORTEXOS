#!/usr/bin/python3
"""Desktop session helper. Runs, sets things up and exits.

  vortex-session             called once at login
  vortex-effects start|stop|restart
"""
import json
import os
import re
import signal
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_system as system  # noqa: E402

LIB = Path("/usr/local/lib/vortex")
GL = Path("/usr/lib/x86_64-linux-gnu")
PICOM = ["/usr/bin/picom", "--config", "/etc/xdg/vortex/picom.conf"]
PICOM_SOFTWARE = ["/usr/bin/picom", "--config", "/etc/xdg/vortex/picom-software.conf"]


def spawn(argv):
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    except OSError:
        pass


def renderer():
    """The name of the OpenGL driver, remembered until the graphics card or its driver changes.

    Asking loads about 150 MB of graphics libraries, so not at every login.
    """
    import vortex_boost
    version = [f"{path}:{path.stat().st_mtime_ns}" for path in sorted(GL.glob("libGLX_*.so.0"))]
    key = repr((vortex_boost.gpus(), version, os.uname().release))
    cache = Path.home() / ".cache/vortex/renderer.json"
    try:
        known = json.loads(cache.read_text())
        if known["key"] == key and known["name"]:
            return known["name"]
    except (OSError, ValueError, KeyError, TypeError):
        pass
    match = re.search(r"OpenGL renderer string: (.*)", system.run(["/usr/bin/glxinfo", "-B"], 12)[1])
    if not match:
        return ""
    try:
        cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        cache.write_text(json.dumps({"key": key, "name": match[1]}))
    except OSError:
        pass
    return match[1]


def profile_name():
    try:
        import vortex_hw
        return vortex_hw.detect()["profile"]
    except Exception:  # unknown hardware simply gets the plain desktop
        return "Legacy"


def effects(action):
    import vortex_boost
    running = vortex_boost.own_pids("picom")
    if action in ("stop", "restart"):
        for pid in running:
            os.kill(pid, signal.SIGTERM)
        for _ in range(100):               # a new one cannot start before this one ends
            if not vortex_boost.own_pids("picom"):
                break
            time.sleep(0.05)
        else:
            for pid in vortex_boost.own_pids("picom"):
                os.kill(pid, signal.SIGKILL)
            time.sleep(0.2)
        running = []
    if action == "stop" or running or vortex_boost.state_file().exists():
        return
    settings = system.load_settings()
    if settings["high_contrast"]:
        return
    mode = system.effects_mode(settings["effects"], profile_name(), renderer())
    if mode == "gpu":
        spawn(PICOM)
    elif mode == "software":
        spawn(PICOM_SOFTWARE)


def apply_display(settings):
    """Re-apply saved modes, but only ones the connected screen offers."""
    if not settings["display"]:
        return
    for output in system.parse_xrandr(system.run(["/usr/bin/xrandr", "--query"])[1]):
        saved = settings["display"].get(output["name"])
        if saved and len(saved) == 2 and saved[1] in output["modes"].get(saved[0], []) \
                and tuple(saved) != output["current"]:
            system.run(system.display_command(output["name"], *saved))


def login():
    settings = system.load_settings()
    if (Path(os.environ.get("XDG_RUNTIME_DIR", "/nowhere")) / "vortex-mode.json").exists():
        import vortex_mode
        vortex_mode.forget()
    apply_display(settings)
    picture = settings["wallpaper"] if Path(settings["wallpaper"] or "/x").is_file() else system.WALLPAPER
    system.run(["/usr/bin/feh", "--no-fehbg", "--bg-fill", picture])
    if settings["keyboard"]:
        system.run(["/usr/bin/setxkbmap", f"us,{settings['keyboard']}", "-option", "grp:alt_shift_toggle"])
    seconds = str(settings["screen_off_minutes"] * 60)
    system.run(["/usr/bin/xset", "s", seconds, "dpms", seconds, seconds, seconds])
    live = "boot=live" in Path("/proc/cmdline").read_text().split()
    if not live:
        system.run(["/usr/bin/xdg-user-dirs-update"])
    effects("start")
    if settings["screen_reader"]:
        spawn(["/usr/bin/systemctl", "--user", "start", "vortex-screen-reader.service"])
    # nm-applet (61 MiB measured) is not needed: Settings has a Wi-Fi page.
    seen = system.CONFIG.parent / "welcomed"
    if live or not seen.exists():
        seen.parent.mkdir(parents=True, exist_ok=True)
        seen.touch()
        spawn([str(LIB / "vortex_shell.py"), "welcome"])


if __name__ == "__main__":
    if Path(sys.argv[0]).name == "vortex-effects":
        if sys.argv[1:] not in (["start"], ["stop"], ["restart"]):
            sys.exit(__doc__.strip())
        effects(sys.argv[1])
    else:
        login()
