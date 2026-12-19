#!/usr/bin/python3
"""Vortex live session controller. No privileged operations."""
import os
import subprocess
import sys
from pathlib import Path

VERSION = "0.2"
APPS = {
    "Neverball": ["/usr/games/neverball"],
    "Browser": ["/usr/bin/firefox-esr"],
    "Music & video": ["/usr/bin/vlc"],
    "OBS Studio": ["/usr/bin/obs"],
}
GAMES = ("Neverball",)
SYSTEMD_RUN = "/usr/bin/systemd-run"
SYSTEMCTL = "/usr/bin/systemctl"
CHOOM = "/usr/bin/choom"
NM_APPLET = "/usr/bin/nm-applet"
GAME_SLICE = "vortex-game.slice"
BACKGROUND_SLICE = "vortex-background.slice"
# Must match CPUWeight= in rootfs/usr/lib/systemd/user/vortex-background.slice.
BACKGROUND_CPU_WEIGHT = 50
GAMING_CPU_WEIGHT = 10
# Raising oom_score_adj needs no privilege. Games keep the user-service default
# (200 on Debian 13, measured), so background apps normally score far higher.
BACKGROUND_OOM_SCORE = 900
PASS_ENV = ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "MANGOHUD_CONFIG", "LANG")
RUNNING_STATES = ("active", "activating", "reloading", "deactivating")


def gaming_mode_command(on):
    """systemctl call that starts (on=True) or ends Gaming Mode. Reversible:
    it only changes the background slice's CPU weight for this login."""
    weight = GAMING_CPU_WEIGHT if on else BACKGROUND_CPU_WEIGHT
    return [SYSTEMCTL, "--user", "set-property", "--runtime", BACKGROUND_SLICE,
            f"CPUWeight={weight}"]


def unit_name(name):
    slug = "".join(c if c.isalnum() else "-" for c in name.lower()).strip("-")
    return f"vortex-game-{slug}.service"


def wrap(name, args, user_manager=True, env=None):
    """Place a launch in the right slice. Returns the final argument list.

    Games run as a transient user service in the protected slice. Gaming Mode
    starts before the game and is undone by systemd when the game exits, even
    if Vortex Play was closed. OBS joins the protected slice as a scope.
    Everything else runs in the background slice with a high oom_score_adj.
    Without a user manager the command is returned unchanged (v0.1 behaviour).
    """
    if not user_manager:
        return list(args)
    if name in GAMES:
        start = "ExecStartPre=-" + " ".join(gaming_mode_command(True))
        stop = "ExecStopPost=-" + " ".join(gaming_mode_command(False))
        cmd = [SYSTEMD_RUN, "--user", "--quiet", "--collect", "--same-dir",
               f"--unit={unit_name(name)}", f"--slice={GAME_SLICE}", "-p", start, "-p", stop]
        for key in PASS_ENV:
            if env and key in env:
                cmd += ["-E", key]
        return cmd + ["--"] + list(args)
    scope = [SYSTEMD_RUN, "--user", "--quiet", "--collect", "--scope"]
    if name == "OBS Studio":
        return scope + [f"--slice={GAME_SLICE}", "--"] + list(args)
    return ([CHOOM, "-n", str(BACKGROUND_OOM_SCORE), "--"] + scope
            + [f"--slice={BACKGROUND_SLICE}", "--"] + list(args))


def user_manager_available():
    runtime = os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")
    return (all(os.access(p, os.X_OK) for p in (SYSTEMD_RUN, SYSTEMCTL, CHOOM))
            and Path(runtime, "bus").exists())


class UnitHandle:
    """Popen-like poll() for a game running as a transient user service."""

    def __init__(self, unit):
        self.unit = unit

    def poll(self):
        try:
            state = subprocess.run([SYSTEMCTL, "--user", "show", "-p", "ActiveState",
                                    "--value", self.unit],
                                   capture_output=True, text=True, timeout=3).stdout.strip()
        except (OSError, subprocess.TimeoutExpired):
            return None  # unknown: treat as running so we never start a second copy
        return None if state in RUNNING_STATES else 0


def obs_running():
    for entry in Path("/proc").glob("[0-9]*/comm"):
        try:
            if entry.stat().st_uid == os.getuid() and entry.read_text().strip() == "obs":
                return True
        except OSError:
            continue
    return False


def command(name, stream, gamemode, overlay=False):
    if name == "OBS Studio" and not stream:
        raise ValueError("Select Stream first.")
    args = APPS[name].copy()
    if name == "Neverball":
        if overlay:
            args.insert(0, "/usr/bin/mangohud")
        if not stream and gamemode:
            args.insert(0, "/usr/games/gamemoderun")
    return args


def read(path, default="unknown"):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def profile():
    """Cached hardware detection result, or None if detection fails."""
    try:
        import vortex_hw
        return vortex_hw.detect()
    except Exception:  # detection must never stop the launcher
        return None


def profile_settings(result):
    """Defaults for the detected profile. Unknown hardware gets the Low defaults."""
    try:
        import vortex_hw
        return vortex_hw.SETTINGS[result["profile"] if result else "Low"]
    except Exception:
        return {"mangohud": False, "close_launcher": True, "network_icon": True}


def report(result=None):
    cpu = next((s.partition(":")[2].strip() for s in read("/proc/cpuinfo").splitlines()
                if s.startswith("model name")), "unknown")
    lines = []
    if result:
        import vortex_hw
        lines += vortex_hw.summary(result) + [""]
    lines += [cpu, memory()]
    vendors = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}
    for device in Path("/sys/bus/pci/devices").glob("*"):
        if read(device / "class").startswith("0x03"):
            vendor = read(device / "vendor")
            driver = device / "driver"
            lines.append(f"GPU  {vendors.get(vendor, vendor)} {read(device / 'device')} · "
                         + (driver.resolve().name if driver.exists() else "no driver detected"))
    for battery in Path("/sys/class/power_supply").glob("BAT*"):
        lines.append(f"Battery  {read(battery/'capacity')}% · {read(battery/'status')}")
    lines.append("ZRAM swap  " + ("active" if "/dev/zram" in read("/proc/swaps") else "not detected"))
    lines.append("AppArmor kernel flag  " + read("/sys/module/apparmor/parameters/enabled"))
    try:
        result = subprocess.run(["/usr/bin/systemctl", "is-active", "nftables"],
                                capture_output=True, text=True, timeout=2)
        state = result.stdout.strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        state = "unknown"
    lines.append("Firewall service  " + state)
    return "\n".join(lines)


def backup(folder, target):
    from zipfile import ZipFile, ZIP_DEFLATED
    folder = Path(folder).resolve(strict=True)
    target = Path(target).resolve()
    if not folder.is_dir() or target.is_relative_to(folder):
        raise ValueError("Choose a destination outside the save folder.")
    paths = [p for p in folder.rglob("*") if not p.is_symlink() and p.is_file()]
    if not paths:
        raise ValueError("No save files found.")
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for path in paths:
            archive.write(path, path.relative_to(folder))
    return len(paths)


def memory():
    data = {line.split(':')[0]: int(line.split()[1])
            for line in Path('/proc/meminfo').read_text().splitlines()
            if line.startswith(('MemAvailable:', 'MemTotal:'))}
    return f"{data['MemAvailable']//1024:,} MiB available  /  {data['MemTotal']//1024:,} MiB"


def start(name, args, env=None, user_manager=False, popen=subprocess.Popen):
    """Launch an app. Returns an object with poll(), like Popen."""
    final = wrap(name, args, user_manager, env)
    if user_manager and name in GAMES:
        runner = popen(final, env=env)
        try:
            code = runner.wait(timeout=15)
        except subprocess.TimeoutExpired:
            code = 0
        if code == 0:
            return UnitHandle(unit_name(name))
        # systemd refused the transient unit: launch directly, without Gaming Mode.
        return popen(list(args), env=env)
    return popen(final, env=env)


def session_start(settings, popen=subprocess.Popen):
    """Login-time helpers that depend on the profile. Returns what was started."""
    started = []
    if settings["network_icon"] and os.access(NM_APPLET, os.X_OK):
        try:
            popen([NM_APPLET])
            started.append(NM_APPLET)
        except OSError:
            pass
    return started


def main(session=False):
    import tkinter as tk
    from tkinter import messagebox, filedialog
    if os.geteuid() == 0:
        raise SystemExit("Open Vortex as a regular desktop user.")
    hardware = profile()
    settings = profile_settings(hardware)
    if session:
        session_start(settings)
    user_manager = user_manager_available()
    root = tk.Tk()
    root.title("Vortex  /  Play")
    bg, panel, mint = "#101622", "#223049", "#69ebc6"
    root.configure(bg=bg, padx=26, pady=22)
    root.resizable(False, False)
    stream = obs_running()
    game = studio = None
    def label(text, size=11, color="white"):
        item = tk.Label(root, text=text, fg=color, bg=bg, font=("DejaVu Sans", size))
        item.pack(anchor="w", pady=5)
        return item
    label(f"V O R T E X    /    {VERSION}    LIVE", 10, mint)
    label("Play session", 23)
    modes = tk.Frame(root, bg=bg)
    modes.pack(fill="x", pady=8)
    def button(parent, title, action):
        return tk.Button(parent, text=title, command=action, bg=panel, fg="white",
                         relief="flat", padx=16, pady=10, font=("DejaVu Sans", 11))
    def active(proc):
        return proc is not None and proc.poll() is None
    def select(value):
        nonlocal stream
        if not value and (active(studio) or obs_running()):
            messagebox.showinfo("OBS is open", "Finish recording or streaming and close OBS first.")
            return
        stream = value
        refresh()
    choices = [button(modes, title, lambda v=v: select(v))
               for v, title in enumerate(["Non-Stream", "Stream"])]
    for item in choices:
        item.pack(side="left", expand=True, fill="x", padx=2)
    note = label("", 10, "#b9cbe3")
    def launch(name):
        nonlocal game, studio
        if name == "OBS Studio" and (active(studio) or obs_running()):
            return
        if name == "Neverball" and active(game):
            return
        args = command(name, stream, os.access('/usr/games/gamemoderun', os.X_OK),
                       overlay.get())
        env = dict(os.environ)
        if "/usr/bin/mangohud" in args:
            env["MANGOHUD_CONFIG"] = "fps,frametime,cpu_temp,gpu_temp,ram"
        try:
            child = start(name, args, env, user_manager)
        except OSError as err:
            messagebox.showerror("Launch failed", str(err))
            return
        if name in GAMES:
            game = child
            if close_after.get():
                root.destroy()  # frees the launcher's memory; reopen from the menu
                return
        if name == "OBS Studio":
            studio = child
        root.iconify()
    cards = {}
    for name in APPS:
        cards[name] = button(root, name, lambda name=name: launch(name))
        cards[name].pack(fill="x", pady=3)
    overlay = tk.BooleanVar(value=settings["mangohud"])
    close_after = tk.BooleanVar(value=settings["close_launcher"])
    for text, variable in (("FPS & temperatures  ·  Neverball", overlay),
                           ("Close Vortex Play while a game runs (frees memory)", close_after)):
        tk.Checkbutton(root, text=text, variable=variable,
                       bg=bg, fg=mint, selectcolor=panel, activebackground=bg,
                       activeforeground=mint).pack(anchor="w", pady=2)
    button(root, "System check",
           lambda: messagebox.showinfo("System check", report(hardware))).pack(fill="x")
    def export():
        if active(game):
            messagebox.showinfo("Save backup", "Close Neverball before exporting saves.")
            return
        folder = filedialog.askdirectory(title="Select only your game save folder")
        if not folder:
            return
        target = filedialog.asksaveasfilename(title="Choose a new file on persistent storage",
                                              defaultextension=".zip", initialfile="saves.zip")
        if target:
            try:
                count = backup(folder, target)
            except (ValueError, OSError) as err:
                messagebox.showerror("Backup failed", str(err))
            else:
                messagebox.showinfo("Backup complete", f"{count} files exported to {target}")
    button(root, "Export saves to ZIP", export).pack(fill="x", pady=3)
    meter = label("", 10, mint)
    label("Live session   •   Local changes disappear on reboot", 9, "#b9cbe3")
    def refresh():
        for index, item in enumerate(choices):
            item.config(bg=mint if index == stream else panel, fg=bg if index == stream else "white")
        note.config(text="OBS available on demand. No automatic broadcast." if stream
                    else "GameMode requested for the next game, if installed.")
        if user_manager:
            note.config(text=note.cget("text") + "\nGaming Mode: background apps get less CPU while a game runs.")
        cards["OBS Studio"].config(state="normal" if stream else "disabled")
    def update_panel():
        if not stream and obs_running():
            select(True)
        meter.config(text=memory())
    def poll():
        if root.winfo_viewable():
            update_panel()
        root.after(10000, poll)
    root.bind("<Map>", lambda event: update_panel() if event.widget == root else None)
    refresh()
    poll()
    root.mainloop()


if __name__ == "__main__":
    main(session="--session" in sys.argv[1:])
