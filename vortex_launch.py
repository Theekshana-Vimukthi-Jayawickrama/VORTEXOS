#!/usr/bin/env python3
"""Turn a VortexOS game + profile into one concrete launch. On demand.

This is the wiring between detection (``vortex_gaming``), decisions
(``vortex_compat.launch_plan``), per-game profiles (``vortex_profiles``)
and the library (``vortex_library``): it produces the exact argument
list and environment the launcher runs, applying — only when the user
enabled them and the tool is actually installed — GameMode (GAMING
mode only), gamescope scaling, the MangoHud overlay and a Wine virtual
desktop for fixed-resolution old games.

Pure logic: nothing is launched, installed or polled here. Argument
lists are built as lists, never shell strings, so game paths with
spaces or ``$`` are safe. A missing optional wrapper degrades to a
plain launch with a warning, never to a failed launch. Kernel-level
anti-cheat titles return a non-launchable spec; there is no bypass.
"""
import os
import re
from dataclasses import dataclass, field

import vortex_compat

MODES = ("gaming", "game_streaming")  # match vortex.MODE_* identifiers
# Fixed paths on the VortexOS image; callers/tests may override with a
# mapping of name -> path (or None when the tool is not installed).
DEFAULT_TOOLS = {
    "wine": "/usr/bin/wine",
    "gamemoderun": "/usr/games/gamemoderun",
    "mangohud": "/usr/bin/mangohud",
    "gamescope": "/usr/bin/gamescope",
    "steam": "/usr/games/steam",
    "lutris": "/usr/games/lutris",
    "gio": "/usr/bin/gio",
}
# Environment keys a launch may set. vortex.PASS_ENV must carry these
# through systemd-run into the transient game service.
ENV_KEYS = ("WINEPREFIX", "WINEDLLOVERRIDES", "WINEDEBUG",
            "DXVK_FRAME_RATE", "DXVK_LOG_LEVEL", "MANGOHUD",
            "MANGOHUD_CONFIG")


@dataclass
class LaunchSpec:
    title: str
    source: str
    argv: list = field(default_factory=list)
    env: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)
    plan: dict = None

    @property
    def launchable(self):
        return bool(self.argv)

    def to_dict(self):
        return {"title": self.title, "source": self.source,
                "argv": list(self.argv), "env": dict(self.env),
                "warnings": list(self.warnings), "plan": self.plan}


def _tools(tools):
    """Resolved tool paths: explicit mapping wins, else check the image."""
    resolved = {}
    for name, default in DEFAULT_TOOLS.items():
        if tools is not None and name in tools:
            resolved[name] = tools[name] or None
        elif tools is not None:
            resolved[name] = default
        else:
            resolved[name] = default if os.access(default, os.X_OK) else None
    return resolved


def _check_mode(mode):
    if mode not in MODES:
        raise ValueError(f"Mode must be one of {', '.join(MODES)}.")
    return mode


def gamescope_args(settings, overlay=False):
    """gamescope wrapper arguments (without the inner command).

    Fullscreen nested compositor: a fixed-resolution game renders at
    its virtual-desktop size (``-w/-h``) and gamescope scales it to
    the display, which is cheaper than the game driving a modern
    resolution. An FPS cap becomes the nested refresh rate. MangoHud
    inside gamescope uses gamescope's own ``--mangoapp`` layer; the
    plain ``mangohud`` wrapper does not draw over gamescope.
    """
    settings = settings or {}
    args = ["-f"]
    desktop = settings.get("virtual_desktop")
    if desktop:
        width, _, height = str(desktop).partition("x")
        if width.isdigit() and height.isdigit():
            args += ["-w", width, "-h", height]
    fps_cap = settings.get("fps_cap")
    if isinstance(fps_cap, int) and not isinstance(fps_cap, bool) \
            and fps_cap > 0:
        args += ["-r", str(fps_cap)]
    if overlay:
        args.append("--mangoapp")
    return args


def _wrap(inner, settings, mode, tools, warnings):
    """Apply gamescope/MangoHud/GameMode around an inner command.

    Order, outermost first: gamemoderun (CPU/GPU tuning for the whole
    tree, GAMING mode only so GAME STREAMING keeps CPU for OBS),
    gamescope (scaling), mangohud (overlay, only without gamescope),
    then the game itself.
    """
    settings = settings or {}
    overlay = bool(settings.get("overlay"))
    argv = list(inner)
    if settings.get("gamescope"):
        if tools["gamescope"]:
            argv = [tools["gamescope"]] + gamescope_args(settings, overlay) \
                + ["--"] + argv
            overlay = False  # handled by --mangoapp above
        else:
            warnings.append("gamescope was enabled for this game but is "
                            "not installed; launching without scaling.")
    if overlay:
        if tools["mangohud"]:
            argv = [tools["mangohud"]] + argv
        else:
            warnings.append("MangoHud overlay was enabled but is not "
                            "installed; launching without it.")
    if mode == "gaming":
        if tools["gamemoderun"]:
            argv = [tools["gamemoderun"]] + argv
        else:
            warnings.append("GameMode is not installed; launching "
                            "without its CPU/GPU tuning.")
    return argv


def exe_launch(exe, settings=None, report=None, mode="gaming",
               prefix=None, tools=None, kernel_anticheat=False,
               year=None, title=None):
    """Launch spec for one Windows .exe in its (isolated) Wine prefix.

    ``settings`` is a vortex_profiles settings dict; ``report`` is a
    vortex_gaming capability report. The caller validates the PE file
    (``vortex.windows_game``) and asks the user before running this.
    """
    _check_mode(mode)
    exe = str(exe)
    if not exe.lower().endswith(".exe"):
        raise ValueError("Choose a Windows game (.exe).")
    settings = dict(settings or {})
    plan = vortex_compat.launch_plan(settings, report, source="exe",
                                     kernel_anticheat=kernel_anticheat,
                                     year=year)
    warnings = list(plan["decision"]["warnings"])
    env = dict(plan["env"])
    # launch_plan records the virtual desktop as an env hint; Wine has
    # no such variable — it is applied as explorer /desktop below.
    env.pop("WINE_VIRTUAL_DESKTOP", None)
    # Silence Wine's debug chatter: log spam costs CPU/disk on low-end
    # PCs. Users debugging a game can override WINEDEBUG themselves.
    env.setdefault("WINEDEBUG", "-all")
    if prefix:
        env["WINEPREFIX"] = str(prefix)
    spec = LaunchSpec(title=title or exe.rsplit("/", 1)[-1],
                      source="exe", env=env, warnings=warnings, plan=plan)
    if plan["decision"]["tier"] == "blocked":
        return spec  # argv stays empty: not launchable, no bypass
    tools = _tools(tools)
    if not tools["wine"]:
        warnings.append("Wine is not installed on this system.")
        return spec
    desktop = settings.get("virtual_desktop")
    # gamescope scales the fixed resolution itself; a Wine virtual
    # desktop inside it would only add a second window layer.
    if desktop and not (settings.get("gamescope") and tools["gamescope"]):
        inner = [tools["wine"], "explorer",
                 f"/desktop=Vortex,{desktop}", exe]
    else:
        inner = [tools["wine"], exe]
    spec.argv = _wrap(inner, settings, mode, tools, warnings)
    return spec


def _entry_field(entry, key):
    if isinstance(entry, dict):
        return entry.get(key, "")
    return getattr(entry, key, "")


def library_launch(entry, settings=None, report=None, mode="gaming",
                   tools=None):
    """Launch spec for one detected library game (vortex_library).

    Store clients keep control of their own games: Steam/Lutris get
    their documented per-game launch, and VortexOS wrappers are not
    forced around a client that forks. Epic/GOG entries have no
    reliable per-game command line, so they return a non-launchable
    spec telling the user which client to open — never a guessed URI.
    Native games launch directly and do get the wrappers.
    """
    _check_mode(mode)
    settings = dict(settings or {})
    title = str(_entry_field(entry, "title") or "Game")
    source = str(_entry_field(entry, "source") or "unknown")
    app_id = str(_entry_field(entry, "app_id") or "")
    path = str(_entry_field(entry, "path") or "")
    tools = _tools(tools)
    spec = LaunchSpec(title=title, source=source)
    if source == "steam":
        if not app_id.isdigit():
            spec.warnings.append("Steam app id unknown; open Steam and "
                                 "launch the game there.")
        elif not tools["steam"]:
            spec.warnings.append("Steam is not installed.")
        else:
            spec.argv = [tools["steam"], "-applaunch", app_id]
            spec.warnings.append(
                "Steam controls this launch; for GameMode/MangoHud set "
                "the game's Steam launch options to "
                "'gamemoderun mangohud %command%'.")
        return spec
    if source == "lutris":
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", app_id):
            spec.warnings.append("Lutris slug unknown; open Lutris and "
                                 "launch the game there.")
        elif not tools["lutris"]:
            spec.warnings.append("Lutris is not installed.")
        else:
            spec.argv = [tools["lutris"], f"lutris:rungame/{app_id}"]
        return spec
    if source == "epic":
        spec.warnings.append("Open Heroic to launch Epic games; it "
                             "handles login and updates.")
        return spec
    if source == "gog":
        spec.warnings.append("Open Minigalaxy to launch GOG games, or "
                             "run the game's .exe with Wine.")
        return spec
    if source == "native":
        if not path.endswith(".desktop"):
            spec.warnings.append("Native game entry has no .desktop "
                                 "file to launch.")
        elif not tools["gio"]:
            spec.warnings.append("gio is not installed; launch the "
                                 "game from the menu.")
        else:
            plan = vortex_compat.launch_plan(settings, report,
                                             source="native")
            spec.plan = plan
            spec.env = {k: v for k, v in plan["env"].items()
                        if k != "WINE_VIRTUAL_DESKTOP"}
            spec.argv = _wrap([tools["gio"], "launch", path], settings,
                              mode, tools, spec.warnings)
            spec.warnings.append(
                "Native launch hands off through gio, which exits once "
                "the game starts; GameMode/MangoHud wrappers may not "
                "stay attached for the whole session.")
        return spec
    spec.warnings.append(f"Unknown game source: {source}.")
    return spec


def format_spec(spec):
    """Short user-facing summary shown before the user confirms."""
    lines = []
    if spec.plan:
        lines.append(vortex_compat.format_plan(spec.plan))
    if spec.argv:
        lines.append("Command: " + " ".join(spec.argv))
    else:
        lines.append("This game cannot be launched from VortexOS.")
    lines += [f"Warning: {w}" for w in spec.warnings
              if not spec.plan
              or w not in spec.plan["decision"]["warnings"]]
    return "\n".join(lines)
