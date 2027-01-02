#!/usr/bin/python3
"""Vortex live session controller. No privileged operations."""
import os
import subprocess
import sys
from pathlib import Path

VERSION = "0.11.1"
APPS = {
    "Neverball": ["/usr/games/neverball"],
    "Neverputt": ["/usr/games/neverputt"],
    "Chromium B.S.U.": ["/usr/games/chromium-bsu"],
    "OpenTTD": ["/usr/games/openttd"],
    "Windows game": ["/usr/bin/wine"],
    "GOG · Minigalaxy": ["/usr/games/minigalaxy"],
    "Browser": ["/usr/bin/firefox-esr"],
    "Music & video": ["/usr/bin/vlc"],
    "OBS Studio": ["/usr/bin/obs"],
}
GAMES = ("Neverball", "Neverputt", "Chromium B.S.U.", "OpenTTD", "Windows game")
WINE_DEMOS = {
    "32": "/usr/lib/i386-linux-gnu/wine/i386-windows/winemine.exe",
    "64": "/usr/lib/x86_64-linux-gnu/wine/x86_64-windows/winemine.exe",
}
SYSTEMD_RUN = "/usr/bin/systemd-run"
SYSTEMCTL = "/usr/bin/systemctl"
CHOOM = "/usr/bin/choom"
NM_APPLET = "/usr/bin/nm-applet"
WPCTL = "/usr/bin/wpctl"
GAME_SLICE = "vortex-game.slice"
BACKGROUND_SLICE = "vortex-background.slice"
TIDY_AFTER = ("-p", "OnSuccess=vortex-tidy.service")      # stops helpers nobody needs any more
# Must match CPUWeight= in rootfs/usr/lib/systemd/user/vortex-background.slice.
BACKGROUND_CPU_WEIGHT = 50
GAMING_CPU_WEIGHT = 10
# Raising oom_score_adj needs no privilege. Games keep the user-service default
# (200 on Debian 13, measured), so background apps normally score far higher.
BACKGROUND_OOM_SCORE = 900
# Must cover vortex_launch.ENV_KEYS: without these, systemd-run would
# drop the renderer/overlay environment before it reaches the game.
PASS_ENV = ("DISPLAY", "XAUTHORITY", "WAYLAND_DISPLAY", "LANG", "WINEPREFIX",
            "WINEDLLOVERRIDES", "WINEDEBUG", "DXVK_FRAME_RATE",
            "DXVK_LOG_LEVEL", "MANGOHUD", "MANGOHUD_CONFIG",
            # two-GPU laptops: run the game on the fast GPU (vortex_boost.gpu_env)
            "DRI_PRIME", "__NV_PRIME_RENDER_OFFLOAD", "__GLX_VENDOR_LIBRARY_NAME",
            "__VK_LAYER_NV_optimus")
RUNNING_STATES = ("active", "activating", "reloading", "deactivating")
# User-visible launcher modes. Internal identifiers are stable and separate
# from the exact display names, so labels can change without changing logic.
MODE_GAMING = "gaming"
MODE_GAME_STREAMING = "game_streaming"
MODES = (MODE_GAMING, MODE_GAME_STREAMING)
MODE_LABELS = {
    MODE_GAMING: "GAMING",
    MODE_GAME_STREAMING: "GAME STREAMING",
}


def normalize_mode(mode):
    """Return an explicit mode identifier.

    Booleans are accepted for backward compatibility with the old boolean
    state: False means GAMING, True means GAME STREAMING.
    """
    if isinstance(mode, bool):
        return MODE_GAME_STREAMING if mode else MODE_GAMING
    if mode in MODES:
        return mode
    raise ValueError(f"Unknown mode: {mode!r}")


def gaming_mode_command(on):
    """systemctl call that starts (on=True) or ends Gaming Mode. Reversible:
    it only changes the background slice's CPU weight for this login."""
    weight = GAMING_CPU_WEIGHT if on else BACKGROUND_CPU_WEIGHT
    return [SYSTEMCTL, "--user", "set-property", "--runtime", BACKGROUND_SLICE,
            f"CPUWeight={weight}"]


def audio_ready(timeout=6.0, runner=subprocess.run, clock=None, sleep=None):
    """Wake PipeWire (socket-activated) and wait until a default output exists.

    PipeWire starts only when first used. Measured in a VM, the first output
    appears about 3 s after that, and a game that opens audio earlier can end
    up silent. Returns True when an output is ready, False on timeout or if
    wpctl is missing. Never blocks longer than timeout.
    """
    import time
    clock = clock or time.monotonic
    sleep = sleep or time.sleep
    if not os.access(WPCTL, os.X_OK):
        return False
    end = clock() + timeout
    while True:
        try:
            if runner([WPCTL, "inspect", "@DEFAULT_AUDIO_SINK@"], capture_output=True,
                      timeout=2).returncode == 0:
                return True
        except (OSError, subprocess.TimeoutExpired):
            pass
        if clock() >= end:
            return False
        sleep(0.3)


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
        if name == "Windows game":
            cmd += ["--expand-environment=no", "-p", "ExitType=cgroup"]
        return cmd + ["--"] + list(args)
    scope = [SYSTEMD_RUN, "--user", "--quiet", "--collect", "--scope"]
    if name in ("OBS Studio", "GOG · Minigalaxy", "Steam", "Epic via Heroic"):
        return scope + [f"--slice={GAME_SLICE}", *TIDY_AFTER, "--"] + list(args)
    return ([CHOOM, "-n", str(BACKGROUND_OOM_SCORE), "--"] + scope
            + [f"--slice={BACKGROUND_SLICE}", *TIDY_AFTER, "--"] + list(args))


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


def process_running(comm):
    """True if a process of this user has the given name (kernel comm)."""
    for entry in Path("/proc").glob("[0-9]*/comm"):
        try:
            if entry.stat().st_uid == os.getuid() and entry.read_text().strip() == comm:
                return True
        except OSError:
            continue
    return False


def obs_running():
    return process_running("obs")


def command(name, mode, gamemode, overlay=False):
    """Build a launch command for a mode.

    ``mode`` is MODE_GAMING or MODE_GAME_STREAMING; the old boolean state
    (False/True) is still accepted. Behaviour is unchanged: OBS is allowed
    only in GAME STREAMING, and GameMode is requested only in GAMING.
    """
    mode = normalize_mode(mode)
    if name == "OBS Studio" and mode != MODE_GAME_STREAMING:
        raise ValueError("Select GAME STREAMING first.")
    args = APPS[name].copy()
    if name in GAMES and name != "Windows game":
        if overlay:
            args.insert(0, "/usr/bin/mangohud")
        if mode == MODE_GAMING and gamemode:
            args.insert(0, "/usr/games/gamemoderun")
    return args


def windows_game(path):
    """Only accept an existing local x86 or x86-64 PE executable."""
    path = Path(path).resolve(strict=True)
    if path.suffix.lower() != ".exe" or not path.is_file():
        raise ValueError("Choose a Windows game (.exe).")
    with path.open("rb") as f:
        header = f.read(64)
        if len(header) == 64 and header[:2] == b"MZ":
            f.seek(int.from_bytes(header[60:], "little"))
            if f.read(4) == b"PE\0\0" and f.read(2) in (b"\x64\x86", b"\x4c\x01"):
                return str(path)
    raise ValueError("Only x86 and x64 Windows games are supported in this build.")


def wine_folder(parent):
    """Confine a new prefix to its own user-private directory on Linux storage."""
    base = Path(parent).resolve(strict=True)
    prefix = base / "VortexWine"
    prefix.mkdir(mode=0o700, exist_ok=True)
    if prefix.is_symlink() or prefix.stat().st_uid != os.getuid() or prefix.stat().st_mode & 0o077:
        raise ValueError("Choose a private Linux folder on a drive with Unix permissions.")
    import tempfile
    with tempfile.TemporaryDirectory(dir=prefix) as probe:
        (Path(probe) / "link").symlink_to(".")
    return str(prefix)


def compatibility_db(folder, title="", renderer="", status="", notes="", machine=""):
    """User-maintained records. Never run instructions from a game report."""
    import sqlite3
    import contextlib
    path = Path(folder) / "vortex-games.sqlite3"
    if path.is_symlink():
        raise ValueError("Choose a regular database file.")
    with contextlib.closing(sqlite3.connect(path, timeout=2)) as db, db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("CREATE TABLE IF NOT EXISTS reports "
                   "(game TEXT, renderer TEXT, status TEXT, notes TEXT, machine TEXT, "
                   "tested TEXT DEFAULT CURRENT_TIMESTAMP)")
        if title.strip():
            db.execute("INSERT INTO reports(game,renderer,status,notes,machine) VALUES(?,?,?,?,?)",
                       (title.strip()[:120], renderer, status, notes[:300], machine))
        return db.execute("SELECT game,renderer,status,notes,machine,tested FROM reports "
                          "ORDER BY rowid DESC LIMIT 500").fetchall()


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
        return {"mangohud": False, "close_launcher": True, "network_icon": False}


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


def restore_saves(archive, destination, limit=512 * 1024 * 1024):
    """Extract into a new folder only. Reject ambiguous paths and ZIP bombs."""
    import shutil
    from zipfile import ZipFile
    target = Path(destination)
    with ZipFile(archive) as z:
        items = z.infolist()
        if not items or len(items) > 10000 or sum(i.file_size for i in items) > limit:
            raise ValueError("Choose a backup of up to 10,000 files and 512 MiB.")
        for item in items:
            parts = item.filename.rstrip("/").split("/")
            if (any(p in ("", ".", "..") for p in parts) or ":" in item.filename
                    or "\\" in item.filename or item.flag_bits & 1):
                raise ValueError("Unsupported or unsafe ZIP entry.")
        target.mkdir(mode=0o700)
        try:
            count = 0
            for item in items:
                if item.is_dir():
                    continue
                path = target / item.filename
                path.parent.mkdir(parents=True, exist_ok=True)
                with z.open(item) as src, path.open("xb") as dst:
                    shutil.copyfileobj(src, dst)
                count += 1
            if not count:
                raise ValueError("No saves found.")
            return count
        except Exception:
            shutil.rmtree(target, ignore_errors=True)
            raise


def memory():
    data = {line.split(':')[0]: int(line.split()[1])
            for line in Path('/proc/meminfo').read_text().splitlines()
            if line.startswith(('MemAvailable:', 'MemTotal:'))}
    return f"{data['MemAvailable']//1024:,} MiB available  /  {data['MemTotal']//1024:,} MiB"


def start(name, args, env=None, user_manager=False, popen=subprocess.Popen):
    """Launch an app. Returns an object with poll(), like Popen."""
    options = {}
    if name == "Windows game":
        options["cwd"] = str(Path(args[-1]).parent)
    final = wrap(name, args, user_manager, env)
    if user_manager and name in GAMES:
        runner = popen(final, env=env, **options)
        try:
            code = runner.wait(timeout=15)
        except subprocess.TimeoutExpired:
            code = 0
        if code == 0:
            return UnitHandle(unit_name(name))
        # systemd refused the transient unit: launch directly, without Gaming Mode.
        return popen(list(args), env=env, **options)
    return popen(final, env=env, **options)


def windows_launch_spec(path, settings=None, mode=MODE_GAMING,
                        overlay=False, prefix=None):
    """Concrete launch for a Windows game: profile + capability scan.

    Lazy imports and an on-demand scan only, at the moment the user
    asks to launch. A failed scan never blocks the launch; the plan
    then falls back to the safe WineD3D defaults.
    """
    import vortex_launch
    settings = dict(settings or {})
    if overlay:
        settings["overlay"] = True
    try:
        import vortex_gaming
        report = vortex_gaming.scan()
    except Exception:  # detection must never stop the launcher
        report = None
    return vortex_launch.exe_launch(path, settings, report,
                                    mode=normalize_mode(mode),
                                    prefix=prefix)


def library_entry_label(entry):
    """One-line label for a detected library game in the picker."""
    title = str(getattr(entry, "title", "") or "Game")
    source = str(getattr(entry, "source", "") or "unknown")
    return f"{title}  ·  {source}"


def library_launch_spec(entry, mode=MODE_GAMING, overlay=False):
    """Concrete launch for one detected library game.

    Same rules as windows_launch_spec: lazy imports, an on-demand scan
    only when the user asks, and a failed scan never blocks the launch.
    The caller runs spec.argv directly (no game slice): Steam, Lutris
    and `gio launch` all hand off to another process and exit, so a
    transient game service would end on handoff and restore Gaming
    Mode while the game is still starting.
    """
    import vortex_launch
    try:
        import vortex_gaming
        report = vortex_gaming.scan()
    except Exception:  # detection must never stop the launcher
        report = None
    return vortex_launch.library_launch(
        entry, {"overlay": bool(overlay)}, report,
        mode=normalize_mode(mode))


def fast_gpu_env():
    """On a PC with two GPUs, the settings that pick the faster one."""
    try:
        import vortex_boost
        return vortex_boost.gpu_env(vortex_boost.gpus())
    except Exception:  # never stop a game because of this
        return {}


def network_icon(popen=subprocess.Popen, running=process_running):
    """Start the Wi-Fi / network tray icon on demand. Returns True if started."""
    if running("nm-applet") or not os.access(NM_APPLET, os.X_OK):
        return False
    popen([NM_APPLET])
    return True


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


# Main launcher labels. Game titles and product names stay unchanged.
LANGUAGES = ("English", "සිංහල", "தமிழ்")
LABELS = {
    "Play session": ("ක්‍රීඩා අරඹන්න", "விளையாடுங்கள்"),
    "GAMING": ("සාමාන්‍ය ක්‍රීඩා", "வழக்கமான முறை"),
    "GAME STREAMING": ("සජීවී විකාශය", "நேரலை"),
    "Browser": ("වෙබ් බ්‍රවුසරය", "இணைய உலாவி"),
    "Music & video": ("සංගීතය සහ වීඩියෝ", "இசை மற்றும் காணொளி"),
    "Driver Manager": ("ඩ්‍රයිවර් කළමනාකරු", "இயக்கி மேலாளர்"),
    "System check": ("පද්ධතිය පරීක්ෂා කරන්න", "கணினி விவரங்கள்"),
    "Wi-Fi & network": ("Wi-Fi සහ ජාලය", "Wi-Fi மற்றும் பிணையம்"),
    "Export saves to ZIP": ("ZIP ලෙස සුරකින්න", "ZIP ஆகச் சேமி"),
    "Restore saves": ("නැවත ලබාගන්න", "மீட்டெடு"),
    "FPS & temperatures  ·  Linux games": ("Linux ක්‍රීඩා සඳහා FPS සහ උෂ්ණත්වය",
                                           "Linux விளையாட்டுகளில் FPS மற்றும் வெப்பநிலை"),
    "Close Vortex Play while a game runs (frees memory)": (
        "ක්‍රීඩාව ඇරඹෙන විට Vortex Play වසන්න", "விளையாட்டு தொடங்கும்போது Vortex Play ஐ மூடு"),
    "Live session   •   Local changes disappear on reboot": (
        "නැවත පණගැන්වීමේදී වෙනස්කම් මැකේ", "மறுதொடக்கத்தில் மாற்றங்கள் அழியும்"),
    "OBS available on demand. No automatic broadcast.": (
        "විකාශය සඳහා OBS විවෘත කරන්න.", "நேரலைக்கு OBS ஐத் திறக்கவும்."),
    "GameMode requested for the next game, if installed.": (
        "තිබේ නම් ඊළඟ ක්‍රීඩාවට GameMode යොදාගනී.", "இருந்தால் அடுத்த விளையாட்டில் GameMode இயங்கும்."),
    "Gaming Mode: background apps get less CPU while a game runs.": (
        "ක්‍රීඩා කරන විට අනෙක් යෙදුම්වල CPU ප්‍රමුඛතාව අඩු වේ.",
        "விளையாடும்போது பிற செயலிகளின் CPU முன்னுரிமை குறையும்."),
}


def translated(text, language):
    if language == 0 or text not in LABELS:
        return text
    return LABELS[text][language - 1]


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
    try:
        import vortex_ui as ui
    except ImportError:  # installed as a symlink: look next to the real file
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import vortex_ui as ui
    root = tk.Tk()
    root.title("Vortex  /  Play")
    # Vortex Glass: static fake glass (colour layering only, no live
    # blur, no compositor, no timers). See vortex_ui.py.
    bg, panel, mint = ui.BACKGROUND, ui.SURFACE, ui.ACCENT
    root.configure(bg=bg, padx=16, pady=6)
    root.resizable(False, False)
    menu = ui.style_menu(tk.Menu(root))
    root.config(menu=menu)
    library = tk.Menu(menu, tearoff=False)
    menu.add_cascade(label="Game tools", menu=library)
    language = tk.IntVar(value=0)
    languages = tk.Menu(menu, tearoff=False)
    menu.add_cascade(label="Language", menu=languages)
    for i, name in enumerate(LANGUAGES):
        languages.add_radiobutton(label=name, value=i, variable=language, command=lambda: refresh())
    mode = MODE_GAME_STREAMING if obs_running() else MODE_GAMING
    game = studio = None
    selected_profile = None  # vortex_profiles.GameProfile, if chosen
    def label(text, size=11, color=ui.TEXT):
        item = tk.Label(root, text=text, fg=color, bg=bg, font=("DejaVu Sans", size))
        item.pack(anchor="w", pady=2)
        return item
    live = "boot=live" in read("/proc/cmdline", "").split()
    label(f"V O R T E X    /    {VERSION}" + ("    LIVE" if live else ""), 10, mint)
    label("Play session", 18)
    modes = ui.glass_panel(root)
    modes.pack(fill="x", pady=4, ipadx=4, ipady=4)
    # Three equal columns: GAMING, GAME STREAMING, and room reserved
    # for the upcoming AI MODEL TRAINING switch. No placeholder button
    # is shown until that mode actually works.
    for col in (0, 1, 2):
        modes.columnconfigure(col, weight=1, uniform="modes")
    def button(parent, title, action):
        return ui.glass_button(parent, title, action)
    def active(proc):
        return proc is not None and proc.poll() is None
    def select(value):
        nonlocal mode
        if value != MODE_GAME_STREAMING and (active(studio) or obs_running()):
            messagebox.showinfo("OBS is open", "Finish recording or streaming and close OBS first.")
            return
        mode = value
        refresh()
    choices = [button(modes, MODE_LABELS[value], lambda v=value: select(v))
               for value in MODES]
    for col, item in enumerate(choices):
        item.grid(row=0, column=col, sticky="ew", padx=3, pady=2)
    tk.Frame(modes, bg=panel).grid(row=0, column=2, sticky="ew", padx=3, pady=2)
    note = label("", 10, ui.TEXT_SECONDARY)
    def playing():
        return active(game) or (user_manager and any(
            active(UnitHandle(unit_name(title))) for title in GAMES))

    def open_client(paths, title):
        for path in paths:
            if os.access(path, os.X_OK) and Path(path).is_file():
                try:
                    start(title, [path], dict(os.environ), user_manager)
                except OSError as err:
                    messagebox.showerror(title, str(err))
                return
        messagebox.showinfo(title, f"{title} is not installed on this system. "
                            "Use an installed client or play one of the four offline games.")
    clients = tk.Menu(menu, tearoff=False)
    menu.add_cascade(label="Stores", menu=clients)
    clients.add_command(label="GOG · Minigalaxy", command=lambda: launch("GOG · Minigalaxy"))
    for title, paths in (("Steam", ("/usr/games/steam", "/usr/bin/steam")),
                         ("Epic via Heroic", ("/usr/bin/heroic", "/opt/Heroic/heroic"))):
        installed = any(os.access(path, os.X_OK) for path in paths)
        clients.add_command(label=title + ("" if installed else " (not installed)"),
                            state="normal" if installed else "disabled",
                            command=lambda paths=paths, title=title: open_client(paths, title))

    def compatibility():
        import sqlite3
        from tkinter import ttk
        folder = filedialog.askdirectory(title="Open or create a game log on a trusted drive")
        if not folder:
            return
        view = tk.Toplevel(root)
        view.title("My game compatibility log · latest 500 tests")
        title, notes, query = (tk.StringVar() for _ in range(3))
        engine = tk.StringVar(value="Wine")
        result = tk.StringVar(value="Playable")
        tk.Label(view, text="Search games").pack(anchor="w")
        tk.Entry(view, textvariable=query).pack(fill="x")
        columns = ("Game", "Graphics", "Result", "Notes", "Profile", "Date")
        table = ttk.Treeview(view, columns=columns, show="headings", height=9)
        for col, width in zip(columns, (145, 85, 95, 215, 80, 95)):
            table.heading(col, text=col)
            table.column(col, width=width)
        table.pack(fill="both", expand=True)
        form = tk.Frame(view)
        form.pack(fill="x")
        for i, (text, var, values) in enumerate((
                ("Game", title, ()), ("Graphics", engine, ("Wine", "DXVK", "Native", "Other")),
                ("Result", result, ("Playable", "Issues", "Won't start")), ("Notes", notes, ()))):
            tk.Label(form, text=text).grid(row=0, column=i)
            field = (ttk.Combobox(form, textvariable=var, values=values, state="readonly", width=13)
                     if values else tk.Entry(form, textvariable=var, width=26))
            field.grid(row=1, column=i)
        records = []
        def render(*_):
            table.delete(*table.get_children())
            for row in records:
                if query.get().casefold() in str(row[0]).casefold():
                    table.insert("", "end", values=(*row[:-1], str(row[-1])[:10]))
        def reload(save=False):
            if save and not title.get().strip():
                messagebox.showinfo("Game log", "Enter a game title.", parent=view)
                return
            try:
                records[:] = compatibility_db(folder, title.get() if save else "",
                    engine.get(), result.get(), notes.get(), (hardware or {}).get("profile", "?"))
            except (sqlite3.Error, ValueError, OSError) as err:
                messagebox.showerror("Game log", str(err), parent=view)
                return
            query.set("")
        query.trace_add("write", render)
        tk.Button(view, text="Save test", command=lambda: reload(True)).pack()
        reload()
    library.add_command(label="My compatibility log…", command=compatibility)
    def gaming_report():
        # Lazy import: the scanner runs only when asked, never at startup.
        try:
            import vortex_gaming
            text = vortex_gaming.format_report(vortex_gaming.scan())
        except Exception as err:  # a failed scan must never break the launcher
            messagebox.showerror("Gaming capability report", str(err))
            return
        messagebox.showinfo("Gaming capability report", text)
    library.add_command(label="Gaming capability report…", command=gaming_report)
    def game_library():
        # Lazy import: manifests are read only when asked, never indexed.
        try:
            import vortex_library
            entries = vortex_library.scan_library()
        except Exception as err:  # a failed scan must never break the launcher
            messagebox.showerror("Game library", str(err))
            return
        if not entries:
            messagebox.showinfo("Game library",
                                vortex_library.format_library(entries))
            return
        view = tk.Toplevel(root)
        view.title("My game library")
        view.transient(root)
        tk.Label(view, text="Installed games found on this PC. "
                            "Pick one and press Launch.",
                 padx=12, pady=8).pack(anchor="w")
        picker = tk.Listbox(view, width=64, height=min(14, len(entries)),
                            exportselection=False)
        for entry in entries:
            picker.insert("end", library_entry_label(entry))
        picker.selection_set(0)
        picker.pack(fill="both", expand=True, padx=12)
        def launch_selected(_event=None):
            chosen = picker.curselection()
            if not chosen:
                return
            entry = entries[chosen[0]]
            if playing():
                messagebox.showinfo("Game running",
                                    "Close your current game first.",
                                    parent=view)
                return
            import vortex_launch
            try:
                spec = library_launch_spec(entry, mode, overlay.get())
            except Exception as err:  # planning must never break launch
                messagebox.showerror("Cannot open game", str(err),
                                     parent=view)
                return
            if not spec.launchable:
                messagebox.showinfo("Cannot open game",
                                    vortex_launch.format_spec(spec),
                                    parent=view)
                return
            if not messagebox.askyesno(
                    "Launch game?",
                    f"{library_entry_label(entry)}\n\n"
                    f"{vortex_launch.format_spec(spec)}",
                    parent=view):
                return
            env = dict(os.environ)
            env.update(spec.env)
            if "/usr/bin/mangohud" in spec.argv or \
                    "--mangoapp" in spec.argv:
                config = "fps,frametime,cpu_temp,gpu_temp,ram"
                if env.get("MANGOHUD_CONFIG"):
                    config += "," + env["MANGOHUD_CONFIG"]
                env["MANGOHUD_CONFIG"] = config
            try:
                # Direct launch, no game slice: Steam/Lutris/gio hand
                # off to another process and exit (see
                # library_launch_spec), so the launcher stays open and
                # the client keeps control of its game.
                subprocess.Popen(spec.argv, env=env)
            except OSError as err:
                messagebox.showerror("Launch failed", str(err),
                                     parent=view)
                return
            view.destroy()
            root.iconify()
        picker.bind("<Double-Button-1>", launch_selected)
        buttons = tk.Frame(view)
        buttons.pack(fill="x", padx=12, pady=8)
        tk.Button(buttons, text="Launch", command=launch_selected).pack(
            side="left")
        tk.Button(buttons, text="Close", command=view.destroy).pack(
            side="right")
    library.add_command(label="My game library…", command=game_library)

    def game_profile():
        nonlocal selected_profile
        # Per-game isolated Wine prefix, created lazily on request. The
        # shared VortexWine prefix and its saves are never touched.
        from tkinter import simpledialog
        title = simpledialog.askstring("Game profile", "Game title:")
        if not title:
            return
        folder = filedialog.askdirectory(
            title="Storage folder for game profiles (trusted Linux drive)")
        if not folder:
            return
        try:
            import vortex_profiles
            profile = vortex_profiles.ensure_profile(folder, title)
        except Exception as err:
            messagebox.showerror("Game profile", str(err))
            return
        selected_profile = profile
        os.environ["WINEPREFIX"] = str(profile.prefix)
        messagebox.showinfo("Game profile",
            f"{profile.title} will use its own Wine prefix:\n{profile.prefix}\n"
            "Its renderer/FPS/overlay/gamescope settings apply to the "
            "next Windows game launch. Other games and the shared "
            "VortexWine folder are untouched.")
    library.add_command(label="Create/select game profile…", command=game_profile)

    def select_storage():
        if playing():
            messagebox.showinfo("Wine", "Close your game first.")
            return
        if not messagebox.askyesno("Wine storage",
                "Choose a trusted Linux drive with free space for Windows games. "
                "Wine will use a VortexWine folder there. Existing Wine data in that folder "
                "can run programs. Choose the same folder again after each reboot."):
            return
        folder = filedialog.askdirectory(title="Choose storage for Wine")
        if folder:
            try:
                os.environ["WINEPREFIX"] = wine_folder(folder)
            except (ValueError, OSError) as err:
                messagebox.showerror("Wine storage", str(err))
            else:
                messagebox.showinfo("Wine storage", os.environ["WINEPREFIX"])
    library.add_command(label="Choose Wine storage…", command=select_storage)
    library.add_command(label="Open Wine C: drive", command=lambda: open_drive())

    def open_drive():
        drive = Path(os.environ.get("WINEPREFIX", Path.home() / ".wine")) / "drive_c"
        if drive.is_dir():
            subprocess.Popen(["/usr/bin/pcmanfm", str(drive)])
        else:
            messagebox.showinfo("Wine", "Open a Windows game or installer first.")

    def setup_dxvk(action):
        if playing() or process_running("wineserver") or process_running("wineserver64"):
            messagebox.showinfo("Wine", "Close games and Wine first.")
            return
        if action == "install" and (not hardware or hardware.get("vulkan") is not True):
            messagebox.showinfo("DXVK", "Hardware Vulkan was not detected. Use standard Wine.")
            return
        if not messagebox.askyesno("Wine graphics",
                f"{action.title()} DXVK for the selected Wine prefix? "
                "DXVK needs a compatible Vulkan driver. Use Uninstall to return to WineD3D. "
                "Initial setup may take several minutes and over 1 GB of live storage."):
            return
        try:
            task = subprocess.Popen(["/usr/bin/dxvk-setup", action, "-y"],
                                    stdin=subprocess.DEVNULL)
        except OSError as err:
            messagebox.showerror("DXVK", str(err))
            return
        wait = tk.Toplevel(root)
        wait.title("Wine graphics")
        tk.Label(wait, text="Configuring DXVK…", padx=40, pady=24).pack()
        wait.transient(root)
        wait.grab_set()
        wait.protocol("WM_DELETE_WINDOW", lambda: None)
        def check():
            if task.poll() is None:
                wait.after(500, check)
                return
            wait.destroy()
            if task.returncode:
                messagebox.showerror("DXVK", "Setup failed. Check free space and Wine.")
            else:
                messagebox.showinfo("DXVK", "Setup finished. Test your game now.")
        check()

    library.add_command(label="Install DXVK for Wine", command=lambda: setup_dxvk("install"))
    library.add_command(label="Uninstall DXVK", command=lambda: setup_dxvk("uninstall"))

    for bits, demo_path in WINE_DEMOS.items():
        library.add_command(label=f"Test Wine · {bits}-bit Winemine",
                            command=lambda path=demo_path: launch("Windows game", path))

    def launch(name, demo=None):
        nonlocal game, studio
        if name == "OBS Studio" and (active(studio) or obs_running()):
            return
        if name in GAMES and playing():
            messagebox.showinfo("Game running", "Close your current game first.")
            return
        args = command(name, mode, os.access('/usr/games/gamemoderun', os.X_OK),
                       overlay.get())
        launch_env = {}
        if name == "Windows game":
            path = demo or filedialog.askopenfilename(title="Select a trusted Windows game",
                                              filetypes=[("Windows game", "*.exe *.EXE")])
            if not path:
                return
            try:
                exe = windows_game(path)
            except (ValueError, OSError) as err:
                messagebox.showerror("Cannot open game", str(err))
                return
            import shutil
            prefix = Path(os.environ.get("WINEPREFIX", Path.home() / ".wine"))
            # Selected per-game profile settings apply only while its
            # prefix is the active one; otherwise safe defaults.
            settings = {}
            if selected_profile is not None and \
                    str(selected_profile.prefix) == str(prefix):
                settings = selected_profile.settings
            root.config(cursor="watch")
            root.update_idletasks()
            try:
                spec = windows_launch_spec(exe, settings, mode,
                                           overlay.get(), str(prefix))
            except Exception as err:  # planning must never break launch
                messagebox.showerror("Cannot open game", str(err))
                return
            finally:
                root.config(cursor="")
            if not spec.launchable:
                import vortex_launch
                messagebox.showinfo("Cannot open game",
                                    vortex_launch.format_spec(spec))
                return
            args = spec.argv
            launch_env = spec.env
            try:
                if not (prefix / "system.reg").is_file() and shutil.disk_usage(
                        prefix if prefix.is_dir() else prefix.parent).free < 1500 * 1024**2:
                    if not messagebox.askyesno("Low free space",
                            "Wine may run out of space. Use Game tools → Choose Wine storage "
                            "to select a Linux drive. Try here anyway?"):
                        return
            except OSError as err:
                messagebox.showerror("Wine storage", str(err))
                return
            import vortex_launch
            if not messagebox.askyesno("Run with Wine?",
                    f"{args[-1]}\n\n{vortex_launch.format_spec(spec)}\n\n"
                    "Only run games you trust. Wine can access your files. "
                    "The first launch needs extra RAM and may take a minute. "
                    "Some games will not work."):
                return
        env = dict(os.environ)
        env.update(launch_env)
        if name in GAMES:
            for key, value in fast_gpu_env().items():
                env.setdefault(key, value)
            root.config(cursor="watch")
            root.update_idletasks()
            audio_ready()  # at most 6 s; avoids a silent game on first sound
            root.config(cursor="")
        if "/usr/bin/mangohud" in args or "--mangoapp" in args:
            # Keep any fps_limit from the game profile, add the readout.
            config = "fps,frametime,cpu_temp,gpu_temp,ram"
            if env.get("MANGOHUD_CONFIG"):
                config += "," + env["MANGOHUD_CONFIG"]
            env["MANGOHUD_CONFIG"] = config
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
    grid = tk.Frame(root, bg=bg)
    grid.pack(fill="x")
    for col in (0, 1):
        grid.columnconfigure(col, weight=1, uniform="cards")
    for index, name in enumerate(APPS):
        title = "Wine · 32/64-bit EXE…" if name == "Windows game" else name
        cards[name] = button(grid, title, lambda name=name: launch(name))
        cards[name].grid(row=index // 2, column=index % 2, sticky="ew", padx=3, pady=3)
    def open_guide():
        args = APPS["Browser"] + ["file:///usr/share/vortex/games.html"]
        try:
            start("Browser", args, dict(os.environ), user_manager)
        except OSError as err:
            messagebox.showerror("Game guide", str(err))
    menu.add_command(label="Game guide · EN / SI / TA", command=open_guide)
    overlay = tk.BooleanVar(value=settings["mangohud"])
    close_after = tk.BooleanVar(value=settings["close_launcher"])
    for text, variable in (("FPS & temperatures  ·  Linux games", overlay),
                           ("Close Vortex Play while a game runs (frees memory)", close_after)):
        ui.style_checkbutton(tk.Checkbutton(
            root, text=text, variable=variable)).pack(anchor="w", pady=2)
    system = tk.Frame(root, bg=bg)
    system.pack(fill="x")
    def drivers():
        try:
            subprocess.Popen(["/usr/local/bin/vortex-shell", "drivers"])
        except OSError as err:
            messagebox.showerror("Driver Manager", str(err))
    for title, action in (("System check", lambda: messagebox.showinfo("System check", report(hardware))),
                          ("Driver Manager", drivers)):
        button(system, title, action).pack(side="left", fill="x", expand=True, padx=3, pady=2)
    def network():
        try:
            started = network_icon()
        except OSError as err:
            messagebox.showerror("Network", str(err))
            return
        messagebox.showinfo("Wi-Fi & network",
                            "The network icon is now in the taskbar, next to the clock. "
                            "Click it to choose a Wi-Fi network." if started else
                            "The network icon is already in the taskbar, next to the clock.")
    button(root, "Wi-Fi & network", network).pack(fill="x", padx=3, pady=3)
    def export():
        if playing():
            messagebox.showinfo("Save backup", "Close your game before exporting saves.")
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
    def restore():
        from zipfile import BadZipFile
        if playing():
            messagebox.showinfo("Save restore", "Close your game first.")
            return
        archive = filedialog.askopenfilename(title="Choose a backup", filetypes=[("ZIP", "*.zip")])
        if not archive:
            return
        folder = filedialog.askdirectory(title="Choose where to create Restored saves")
        if folder:
            destination = Path(folder) / "Restored saves"
            try:
                count = restore_saves(archive, destination)
            except (ValueError, OSError, BadZipFile, RuntimeError) as err:
                messagebox.showerror("Restore failed", str(err))
            else:
                messagebox.showinfo("Restored", f"{count} files in {destination}. "
                                    "Copy the saves to your game's save folder.")
    saves = tk.Frame(root, bg=bg)
    saves.pack(fill="x")
    for title, callback in (("Export saves to ZIP", export), ("Restore saves", restore)):
        button(saves, title, callback).pack(side="left", fill="x", expand=True, padx=3, pady=3)
    meter = label("", 10, mint)
    if live:
        label("Live session   •   Local changes disappear on reboot", 9, ui.TEXT_SECONDARY)
    def labels(parent):
        for child in parent.winfo_children():
            if isinstance(child, (tk.Label, tk.Button, tk.Checkbutton)) or getattr(child, "is_glass_button", False):
                text = child.cget("text")
                if text in LABELS:
                    yield child, text
            elif isinstance(child, tk.Frame):
                yield from labels(child)
    localizable = list(labels(root))
    def refresh():
        lang = language.get()
        for widget, original in localizable:
            widget.config(text=translated(original, lang))
        for item, value in zip(choices, MODES):
            selected = value == mode
            if getattr(item, "is_glass_button", False):
                item.config(selected=selected)  # mint illuminated border
            else:  # solid-colour fallback button
                item.config(bg=ui.ELEVATED if selected else panel,
                            fg=mint if selected else ui.TEXT,
                            highlightbackground=mint if selected else ui.BORDER)
        hint = translated("OBS available on demand. No automatic broadcast."
                          if mode == MODE_GAME_STREAMING
                          else "GameMode requested for the next game, if installed.", lang)
        if user_manager:
            hint += "\n" + translated("Gaming Mode: background apps get less CPU while a game runs.", lang)
        note.config(text=hint)
        cards["OBS Studio"].config(state="normal" if mode == MODE_GAME_STREAMING else "disabled")
    def update_panel():
        if mode != MODE_GAME_STREAMING and obs_running():
            select(MODE_GAME_STREAMING)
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
