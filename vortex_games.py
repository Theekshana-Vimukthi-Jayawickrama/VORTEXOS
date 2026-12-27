#!/usr/bin/python3
"""Vortex Game Library: every game on this PC, and how each one is started.

  vortex-play KEY                  start one game and wait until it ends
  vortex-play --setup-proton       download or update Proton (asks nothing)

Store games stay with their store, which handles sign-in and updates. Games you
add yourself get their own private Windows folder below ~/.local/share/vortex.
No GUI code here; the windows are in vortex_library_ui.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_exe  # noqa: E402
import vortex_library  # noqa: E402
import vortex_profiles as profiles  # noqa: E402

UMU = "/usr/local/lib/vortex/umu-run"
VORTEX_GAME = "/usr/local/bin/vortex-game"
STEAM = "/usr/games/steam"
FLATPAK = "/usr/bin/flatpak"
HEROIC, LUTRIS = "com.heroicgameslauncher.hgl", "net.lutris.Lutris"
PROTON_MB = 900                     # download, measured 23 Dec 2026, rounded up
SOURCE_NAMES = {"steam": "Steam", "epic": "Epic Games", "gog": "GOG", "lutris": "Lutris",
                "native": "Included", "own": "Added by you"}
# Parts that Proton or Wine do not bring along themselves.
PROTON_NEEDS = {"physx", "openal"}
WINE_NEEDS = PROTON_NEEDS | {"vcrun2022", "vcrun2013", "vcrun2012", "vcrun2010", "d3dcompiler_47", "xact"}


def data_dir(home=None):
    path = Path(home or Path.home()) / ".local/share/vortex"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


# --- saved facts ---------------------------------------------------------------
def load_state(home=None):
    try:
        state = json.loads((data_dir(home) / "games.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        state = {}
    state = state if isinstance(state, dict) else {}
    for key in ("own", "played"):
        if not isinstance(state.get(key), dict):
            state[key] = {}
    return state


def save_state(state, home=None):
    path = data_dir(home) / "games.json"
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(temp, path)


def own_profile(slug, home=None):
    for profile in profiles.list_profiles(data_dir(home)):
        if profile.slug == slug:
            return profile
    raise ValueError("This game's settings are missing. Add the game again.")


def add_game(title, exe, home=None):
    """Put one program in the library. Returns its key."""
    exe = Path(exe).resolve(strict=True)
    if exe.suffix.lower() == ".exe":
        kind, facts = "windows", vortex_exe.inspect(exe)
    elif exe.is_file() and (exe.suffix.lower() in (".sh", ".appimage", ".x86_64", ".x86") or os.access(exe, os.X_OK)):
        kind, facts = "linux", {}
    else:
        raise ValueError("Choose a Windows program (.exe) or a Linux game (.sh, .AppImage, .x86_64).")
    title, state = title.strip(), load_state(home)
    # A game installed by a setup file stays with the Windows folder it is in, whatever its name.
    profile = next((p for p in profiles.list_profiles(data_dir(home)) if exe.is_relative_to(p.directory.resolve())), None)
    if not profile or not title:
        profile = profiles.ensure_profile(data_dir(home), title)
    known = state["own"].get(profile.slug)
    if known and known["exe"] != str(exe) and Path(known["exe"]).is_file():
        raise ValueError(f"The library already has a game called {known['title']}. Choose another name.")
    if facts.get("api", "unknown") != "unknown" and profile.settings["api"] == "unknown":
        profiles.save_settings(profile, {"api": facts["api"]})
    if kind == "windows":
        try:
            icon = vortex_exe.open_image(exe).icon()
        except (OSError, ValueError):
            icon = b""
        if icon:
            (profile.directory / "icon.ico").write_bytes(icon)
    state["own"][profile.slug] = {"title": title[:100], "exe": str(exe), "kind": kind, "facts": facts,
                                  "added": int(time.time()), "parts": (known or {}).get("parts", [])}
    save_state(state, home)
    return "own:" + profile.slug


def remove_game(key, home=None):
    """Forget a game the user added. Its Windows folder and saves are kept."""
    state = load_state(home)
    state["own"].pop(key.partition(":")[2], None)
    save_state(state, home)


def record(key, seconds, code, home=None):
    state = load_state(home)
    entry = state["played"].setdefault(key, {"seconds": 0})
    entry["seconds"] = int(entry.get("seconds", 0)) + int(seconds)
    entry["last"], entry["code"] = int(time.time()), code
    save_state(state, home)


# --- the list --------------------------------------------------------------------
def _steam_cover(home, app_id):
    for root in (".local/share/Steam", ".steam/steam"):
        cache = Path(home) / root / "appcache/librarycache"
        for pattern in (f"{app_id}_library_600x900.jpg", f"{app_id}/library_600x900.jpg",
                        f"{app_id}/*/library_600x900.jpg", f"{app_id}/*/library_capsule.jpg"):
            for path in cache.glob(pattern):
                return str(path)
    return ""


def _desktop_field(path, key):
    try:
        for line in Path(path).read_text(errors="replace").splitlines():
            if line.startswith(key + "="):
                return line.partition("=")[2].strip()
    except OSError:
        pass
    return ""


# Programs filed under "Game" that are not games.
NOT_GAMES = {"vortex", "steam", "steam-installer", "minigalaxy", "lutris", "wine", "winetricks", "jstest-gtk",
             "io.github.sharkwouter.Minigalaxy", "org.freedesktop.Piper", HEROIC, LUTRIS, "mangohud"}


def games(home=None, root="/"):
    """Every game as a dict: key, title, source, path, app_id, cover, icon, played."""
    home = Path(home or Path.home())
    state, found = load_state(home), []
    for slug, item in state["own"].items():
        icon = data_dir(home) / profiles.PROFILES_DIR / slug / "icon.ico"
        found.append({"key": "own:" + slug, "title": item["title"], "source": "own", "path": item["exe"],
                      "app_id": slug, "size": 0, "icon": str(icon) if icon.is_file() else "", "cover": "",
                      "facts": item.get("facts") or {}, "kind": item.get("kind", "windows"),
                      "parts": item.get("parts") or [], "missing": not Path(item["exe"]).is_file()})
    for entry in vortex_library.scan_library(home, root):
        if entry.source == "native" and (entry.app_id in NOT_GAMES or entry.app_id.startswith("vortex")):
            continue
        # Steam lists its own tools as games.
        if entry.source == "steam" and re.match(r"(Proton |Steam Linux Runtime|Steamworks Common)", entry.title):
            continue
        found.append({"key": f"{entry.source}:{entry.app_id or entry.title}", "title": entry.title,
                      "source": entry.source, "path": entry.path, "app_id": entry.app_id, "size": entry.size_bytes,
                      "cover": _steam_cover(home, entry.app_id) if entry.source == "steam" else "",
                      "icon": _desktop_field(entry.path, "Icon") if entry.source == "native" else "",
                      "facts": {}, "kind": "store", "parts": [], "missing": False})
    for game in found:
        game["played"] = state["played"].get(game["key"], {})
    return sorted(found, key=lambda g: (-g["played"].get("last", 0), g["title"].casefold()))


def played_text(played):
    minutes = int(played.get("seconds", 0)) // 60
    if not played.get("last"):
        return "Not played yet"
    length = f"{minutes} min" if minutes < 60 else f"{minutes / 60:.1f} hours"
    return f"Played {length} · last on {time.strftime('%d %b %Y', time.localtime(played['last']))}"


def facts_text(facts):
    if not facts:
        return ""
    parts = [f"{facts['bits']}-bit", vortex_exe.API_NAMES.get(facts["api"], "")
             if facts["api"] != "unknown" else "", facts.get("engine", ""), ".NET" if facts.get("dotnet") else ""]
    return " · ".join(p for p in parts if p)


# --- Proton -----------------------------------------------------------------------
def proton_version(path):
    return [int(n) for n in re.findall(r"\d+", Path(path).name)]


def proton_dir(home=None):
    """The newest complete Proton that Vortex can start, or None."""
    home = Path(home or Path.home())
    if not (UMU_OK() and any((home / ".local/share/umu").glob("*/umu"))):
        return None
    found = [p for p in (home / ".local/share/Steam/compatibilitytools.d").glob("*Proton*")
             if (p / "proton").is_file() and (p / "toolmanifest.vdf").is_file()]
    return max(found, key=lambda p: (p.name.startswith("UMU"), proton_version(p)), default=None)


def UMU_OK():
    return os.access(UMU, os.X_OK)


def proton_env(prefix, game_id="", proton=None, settings=None):
    settings = settings or {}
    env = {"WINEPREFIX": str(prefix), "GAMEID": f"umu-{game_id}" if game_id else "umu-default",
           "WINEDEBUG": "-all", "UMU_LOG": "warning"}
    if proton:
        # Use what is here. No network wait at each start, and a game keeps its version until the user updates.
        env.update(PROTONPATH=str(proton), UMU_RUNTIME_UPDATE="0")
    if settings.get("renderer") == "wined3d":
        env["PROTON_USE_WINED3D"] = "1"
    if settings.get("fps_cap"):
        env["DXVK_FRAME_RATE"] = env["VKD3D_FRAME_RATE"] = str(settings["fps_cap"])
    if settings.get("overlay"):
        env["MANGOHUD"] = "1"
        env["MANGOHUD_CONFIG"] = "fps,frametime,cpu_temp,gpu_temp,ram,vram"
    return env


def setup_proton(home=None, run=subprocess.run):
    """Download the newest Proton and its runtime by starting it once."""
    home = Path(home or Path.home())
    if shutil.disk_usage(home).free < 4 * 1024**3:
        raise ValueError("Proton needs 4 GB of free space.")
    prefix = data_dir(home) / "proton-check"
    env = dict(os.environ, WINEPREFIX=str(prefix), GAMEID="umu-default", UMU_LOG="info", WINEDEBUG="-all")
    env.pop("PROTONPATH", None)
    code = run([UMU, "wineboot", "-u"], env=env).returncode
    shutil.rmtree(prefix, ignore_errors=True)
    if not proton_dir(home):
        raise ValueError(f"Proton could not be downloaded (code {code}). Check the internet connection and try again.")
    return proton_dir(home).name


# --- how a game starts --------------------------------------------------------------
def runner_for(facts, settings, proton, vulkan):
    """("proton" | "wine" | "setup-proton", reason) for a Windows game."""
    wanted = settings.get("runner", "auto")
    if wanted == "proton" or (wanted == "auto" and (vulkan or facts.get("api") == "dx12")):
        if proton:
            return "proton", "Proton gives the best results with most games."
        if wanted == "proton" or facts.get("api") == "dx12":
            return "setup-proton", "This game needs Proton, which is a free one-time download."
    if wanted == "auto" and not vulkan:
        return "wine", "No graphics driver with Vulkan was found, so the built-in Wine is used."
    return "wine", "The built-in Wine works without a download."


def installer_command(path):
    """What Windows has to run for this setup file. Refuses files that are not installers."""
    path = Path(path)
    if path.suffix.lower() != ".msi":
        vortex_exe.inspect(path)
        return [str(path)]
    with path.open("rb") as file:
        if file.read(8) != bytes.fromhex("d0cf11e0a1b11ae1"):
            raise ValueError("This is not a Windows installer.")
    return ["msiexec", "/i", "Z:" + str(path.resolve()).replace("/", "\\")]


def missing_parts(game, runner):
    """Runtimes this game loads that the chosen runner does not include."""
    wanted = PROTON_NEEDS if runner == "proton" else WINE_NEEDS
    return [n for n in game["facts"].get("needs", []) if n["verb"] in wanted and n["verb"] not in game["parts"]]


def parts_command(profile, verbs, runner, proton, game_id=""):
    """(argv, env) that adds Microsoft and other runtimes to one game's folder."""
    if runner == "proton":
        return [UMU, "winetricks", "-q", *verbs], proton_env(profile.directory / "proton", game_id, proton)
    return ["/usr/bin/winetricks", "-q", *verbs], {"WINEPREFIX": str(profile.prefix), "WINEDEBUG": "-all"}


def store_command(game, home=None, access=os.access):
    """Argument list that asks the game's own store to start it."""
    source, app_id = game["source"], game["app_id"]
    home = Path(home or Path.home())
    if source == "steam" and app_id.isdigit():
        return [STEAM, "-applaunch", app_id]
    if source in ("epic", "gog") and re.fullmatch(r"[A-Za-z0-9_-]{1,80}", app_id or ""):
        store = "legendary" if source == "epic" else "gog"
        return [FLATPAK, "run", HEROIC, "--no-gui", f"heroic://launch/{store}/{app_id}"]
    if source == "gog" and access(Path(game["path"]) / "start.sh", os.R_OK):
        return ["/bin/sh", str(Path(game["path"]) / "start.sh")]
    if source == "lutris" and re.fullmatch(r"[a-z0-9][a-z0-9-]*", app_id):
        native = "/usr/games/lutris"
        return ([native] if access(native, os.X_OK) else [FLATPAK, "run", LUTRIS]) + [f"lutris:rungame/{app_id}"]
    if source == "native" and game["path"].endswith(".desktop"):
        import vortex_system
        return vortex_system.command_for(_desktop_field(game["path"], "Exec"), "Game;")
    raise ValueError("Open this game in its own store.")


def update_command(game):
    """Stores update their own games; this opens the right page."""
    if game["source"] == "steam":
        return [STEAM, "steam://open/downloads"]
    if game["source"] in ("epic", "gog") and game["app_id"]:
        return [FLATPAK, "run", HEROIC]
    if game["source"] == "lutris":
        return [FLATPAK, "run", LUTRIS]
    return None


def capability_report():
    try:
        import vortex_gaming
        return vortex_gaming.scan()
    except Exception:  # a failed check must not stop a game
        return None


def has_vulkan(report):
    component = report.get("vulkan") if report else None
    return getattr(component, "status", "") == "installed"


def own_command(game, profile, report, proton):
    """(argv, extra environment, runner) for a game the user added."""
    settings, exe = profile.settings, game["path"]
    extra = settings.get("args") or []
    if game["kind"] == "linux":
        env = {"VORTEX_OVERLAY": "1"} if settings["overlay"] else {}
        start = ["/bin/sh", exe] if exe.lower().endswith(".sh") else [exe]
        return [VORTEX_GAME, "--", *start, *extra], env, "linux"
    runner, reason = runner_for(game["facts"], settings, proton, has_vulkan(report))
    if runner == "setup-proton":
        raise ValueError(reason)
    if runner == "proton":
        env = proton_env(profile.directory / "proton", game["facts"].get("steam_id", ""), proton, settings)
        inner = [UMU, exe, *extra]
        if settings["virtual_desktop"]:
            inner = [UMU, "explorer", f"/desktop=Vortex,{settings['virtual_desktop']}", exe, *extra]
        return [VORTEX_GAME, "--", *inner], env, runner
    import vortex_launch
    spec = vortex_launch.exe_launch(exe, settings, report, prefix=str(profile.prefix), title=game["title"])
    if not spec.launchable:
        raise ValueError("\n".join(spec.warnings) or "This game cannot be started.")
    argv = [part for part in spec.argv if not part.endswith("/gamemoderun")]
    return [VORTEX_GAME, "--", *argv, *extra], spec.env, runner


def prepare_wine(profile, env, run=subprocess.run):
    """Put DXVK in a new Wine folder once, if this launch wants it."""
    if "d3d11" not in env.get("WINEDLLOVERRIDES", "") or not env["WINEDLLOVERRIDES"].endswith("n,b"):
        return
    marker = profile.directory / "dxvk-ready"
    if not marker.exists() and run(["/usr/bin/dxvk-setup", "install", "-y"], env=dict(os.environ, **env),
                                   stdin=subprocess.DEVNULL).returncode == 0:
        marker.touch()


# --- playing ---------------------------------------------------------------------------
def unit_command(key, env=None):
    """Start vortex-play in the protected game slice, apart from the desktop."""
    env = os.environ if env is None else env
    slug = re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")[:60]
    keep = [k for k in ("DISPLAY", "XAUTHORITY", "LANG", "DBUS_SESSION_BUS_ADDRESS") if k in env]
    return ["/usr/bin/systemd-run", "--user", "--quiet", "--collect", f"--unit=vortex-game-{slug}",
            "--slice=vortex-game.slice", "-p", "TimeoutStopSec=10", *[a for k in keep for a in ("-E", k)],
            "/usr/local/bin/vortex-play", key]


def log_path(key, home=None):
    folder = data_dir(home) / "logs"
    folder.mkdir(mode=0o700, exist_ok=True)
    return folder / (re.sub(r"[^A-Za-z0-9-]+", "-", key)[:80] + ".log")


def play(key, home=None, run=subprocess.run):
    """Run one game to its end. Returns (exit code, seconds)."""
    game = next((g for g in games(home) if g["key"] == key), None)
    if not game:
        raise ValueError("This game is no longer in the library.")
    if game["missing"]:
        raise ValueError("The game's files are gone. Was a drive unplugged?")
    with open(log_path(key, home), "w", encoding="utf-8", errors="replace") as log:
        folder, extra, runner = None, {}, ""
        if game["source"] == "own":
            profile = own_profile(game["app_id"], home)
            argv, extra, runner = own_command(game, profile, capability_report(), proton_dir(home))
            folder = str(Path(game["path"]).parent)
            if runner == "proton":
                (profile.directory / "proton").mkdir(mode=0o700, exist_ok=True)
            elif runner == "wine":
                prepare_wine(profile, extra)
            print("Runs with:", runner, file=log)
        else:
            argv = store_command(game, home)
        print("Command:", " ".join(argv), file=log, flush=True)
        started = time.monotonic()
        code = run(argv, env=dict(os.environ, **extra), cwd=folder, stdin=subprocess.DEVNULL,
                   stdout=log, stderr=subprocess.STDOUT).returncode
        if runner == "wine":            # a launcher may end while the game it started is still open
            run(["/usr/bin/wineserver", "-w"], env=dict(os.environ, **extra), stdin=subprocess.DEVNULL)
        seconds = time.monotonic() - started
        print(f"Ended with code {code} after {seconds:.0f} s", file=log)
    record(key, seconds, code, home)
    return code, seconds


def game_path(path):
    """PATH with Debian's games folders: the user's service manager, which starts games, leaves them out."""
    folders = [f for f in path.split(":") if f]
    return ":".join(folders + [f for f in ("/usr/local/games", "/usr/games") if f not in folders])


def main(argv):
    os.environ["PATH"] = game_path(os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"))
    if argv[1:] == ["--setup-proton"]:
        print("Ready:", setup_proton())
        return 0
    if len(argv) != 2 or argv[1].startswith("-"):
        print(__doc__.strip())
        return 2
    try:
        code, seconds = play(argv[1])
    except (ValueError, OSError) as error:
        code, seconds, problem = 1, 0, str(error)
    else:
        problem = ""
    # A game that ends at once with an error did not really start: say so.
    if code and seconds < 20:
        subprocess.Popen(["/usr/local/bin/vortex-shell", "games", argv[1], problem or "failed"],
                         start_new_session=True)
        time.sleep(3)
    return code


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
