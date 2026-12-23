#!/usr/bin/env python3
"""Vortex gaming compatibility decisions. Pure logic, on demand only.

Given a game's graphics API / era / source and a capability report from
``vortex_gaming.scan()``, decide which open-source renderer and runner to
use, what environment to launch with, and an honest compatibility tier.
Nothing here installs, downloads, runs or polls anything; it only turns
already-detected facts into a plan the launcher can show the user.

Renderers (all open source; no Windows files are copied):
- DXVK: DirectX 8-11 -> Vulkan (needs hardware Vulkan)
- VKD3D-Proton: DirectX 12 -> Vulkan (needs hardware Vulkan, via Proton)
- WineD3D: DirectX -> OpenGL fallback (slower, works without Vulkan)
- native Vulkan / native OpenGL for Linux builds

Honest limits: kernel-level anti-cheat games are ``blocked`` on Linux.
A tier is an estimate from detected components, never a promise that a
specific game works; per-game results belong in the compatibility log.
"""
from dataclasses import dataclass, field

APIS = ("unknown", "directdraw", "dx8", "dx9", "dx10", "dx11", "dx12",
        "vulkan", "opengl")
RENDERERS = ("dxvk", "vkd3d-proton", "wined3d", "native-vulkan",
             "native-opengl", "none")
SOURCES = ("steam", "gog", "epic", "exe", "native", "unknown")
TIERS = ("native", "likely", "possible", "unlikely", "blocked")

# DLL overrides select native (DXVK/VKD3D-Proton, installed into the
# prefix by their own setup) over Wine's builtin translation, or force
# builtin for the WineD3D fallback. These name open-source components
# already in the prefix; no Microsoft DLLs are shipped or copied.
_OVERRIDES = {
    "dxvk": "d3d8,d3d9,d3d10core,d3d11,dxgi=n,b",
    "vkd3d-proton": "d3d12,d3d12core=n,b",
    "wined3d": "d3d8,d3d9,d3d10core,d3d11,d3d12,dxgi=b",
}


@dataclass
class Decision:
    renderer: str
    tier: str
    reason: str
    warnings: list = field(default_factory=list)
    env: dict = field(default_factory=dict)

    def to_dict(self):
        return {"renderer": self.renderer, "tier": self.tier,
                "reason": self.reason, "warnings": list(self.warnings),
                "env": dict(self.env)}


def _status(report, key):
    """Component status from a GamingReport, dict report, or plain mapping."""
    if report is None:
        return "unknown"
    getter = getattr(report, "get", None)
    if callable(getter):
        try:
            component = getter(key)
        except TypeError:
            component = None
        if component is not None and not isinstance(component, dict):
            return getattr(component, "status", "unknown")
        if isinstance(component, dict):
            return component.get("status", "unknown")
    if isinstance(report, dict):
        for component in report.get("components", []):
            if component.get("key") == key:
                return component.get("status", "unknown")
        value = report.get(key)
        if isinstance(value, str):
            return value
    return "unknown"


def era_profile(year):
    """Typical shape of a game from a release year (2005-today guidance).

    Returns suggested APIs, likely bitness and practical notes. This is
    era guidance for choosing defaults, not a claim about a specific game.
    """
    if isinstance(year, bool) or not isinstance(year, int) \
            or not 1990 <= year <= 2100:
        raise ValueError("Release year must be a number like 2015.")
    if year <= 2009:
        return {"era": "2005-2009", "apis": ("dx9", "directdraw"),
                "bitness": 32, "virtual_desktop": "1024x768",
                "notes": ("Mostly 32-bit DirectX 9; needs 32-bit Wine and "
                          "graphics libraries. Fixed-resolution games "
                          "often behave better in a virtual desktop or "
                          "gamescope.")}
    if year <= 2015:
        return {"era": "2010-2015", "apis": ("dx11", "dx9"),
                "bitness": 64, "virtual_desktop": None,
                "notes": ("DirectX 11 era; DXVK on hardware Vulkan is "
                          "usually the fastest path.")}
    if year <= 2020:
        return {"era": "2016-2020", "apis": ("dx11", "dx12", "vulkan"),
                "bitness": 64, "virtual_desktop": None,
                "notes": ("DirectX 11/12 and Vulkan; prefer a native "
                          "Vulkan build or Proton when offered.")}
    return {"era": "2021-today", "apis": ("dx12", "vulkan"),
            "bitness": 64, "virtual_desktop": None,
            "notes": ("DirectX 12 era; needs VKD3D-Proton via Proton and "
                      "a current Vulkan driver. Check anti-cheat first.")}


def choose_renderer(api="unknown", report=None, override="auto",
                    kernel_anticheat=False):
    """Pick a renderer for one game from detected capabilities.

    ``override`` is a per-game profile setting ("auto" or a renderer);
    a forced choice is respected but warned about when the hardware or
    components it needs were not detected.
    """
    if api not in APIS:
        raise ValueError(f"API must be one of {', '.join(APIS)}.")
    if override != "auto" and override not in RENDERERS:
        raise ValueError("Renderer override must be 'auto' or one of "
                         f"{', '.join(RENDERERS)}.")
    vulkan = _status(report, "vulkan") == "installed"
    opengl = _status(report, "opengl") in ("installed", "unknown")
    dxvk = _status(report, "dxvk") == "installed"
    vkd3d = _status(report, "vkd3d_proton") == "installed" \
        or _status(report, "proton") == "installed" \
        or _status(report, "ge_proton") == "installed"
    warnings = []

    if kernel_anticheat:
        return Decision(
            "none", "blocked",
            "Kernel-level anti-cheat cannot run on Linux; no renderer "
            "choice changes this.",
            ["Do not buy this game for VortexOS unless the publisher "
             "enables Linux/Proton anti-cheat support."])

    if override != "auto":
        renderer = override
        if renderer == "dxvk" and not (vulkan and dxvk):
            warnings.append("DXVK was forced but hardware Vulkan/DXVK "
                            "was not confirmed; the game may not start.")
        if renderer == "vkd3d-proton" and not (vulkan and vkd3d):
            warnings.append("VKD3D-Proton was forced but hardware "
                            "Vulkan/Proton was not confirmed.")
        if renderer == "wined3d" and not opengl:
            warnings.append("WineD3D was forced but OpenGL looks "
                            "software-rendered; expect very low FPS.")
        tier = "possible" if warnings else "likely"
        return Decision(renderer, tier,
                        f"Per-game profile forces {renderer}.", warnings,
                        _env_for(renderer))

    if api == "vulkan":
        if vulkan:
            return Decision("native-vulkan", "native",
                            "Native Vulkan build on hardware Vulkan.")
        return Decision("none", "unlikely",
                        "Native Vulkan game but no hardware Vulkan "
                        "device was confirmed.",
                        ["Install/enable a hardware Vulkan driver."])
    if api == "opengl":
        tier = "native" if _status(report, "opengl") == "installed" \
            else "possible"
        return Decision("native-opengl", tier,
                        "Native OpenGL build.",
                        [] if tier == "native" else
                        ["OpenGL renderer not confirmed; it may be "
                         "software-rendered."])
    if api == "dx12":
        if vulkan and vkd3d:
            return Decision("vkd3d-proton", "likely",
                            "DirectX 12 via VKD3D-Proton on hardware "
                            "Vulkan.", [], _env_for("vkd3d-proton"))
        if vulkan:
            return Decision("none", "possible",
                            "DirectX 12 needs VKD3D-Proton, which was "
                            "not found.",
                            ["Run the game through Steam Proton or "
                             "GE-Proton, which bundle VKD3D-Proton."])
        return Decision("none", "unlikely",
                        "DirectX 12 needs hardware Vulkan; none was "
                        "confirmed.",
                        ["A hardware Vulkan driver is required."])
    # DirectDraw / DX8-DX11 / unknown Windows game.
    if vulkan and dxvk:
        tier = "likely" if api != "unknown" else "possible"
        return Decision("dxvk", tier,
                        "DirectX 8-11 via DXVK on hardware Vulkan "
                        "(fastest open-source path).",
                        [] if api != "unknown" else
                        ["Graphics API unknown; if the game is "
                         "DirectX 12 it needs Proton instead."],
                        _env_for("dxvk"))
    if opengl:
        reason = ("No confirmed hardware Vulkan/DXVK, so WineD3D "
                  "(DirectX -> OpenGL) is the fallback; slower but "
                  "widely compatible.")
        if api in ("directdraw", "dx8"):
            reason = ("Old DirectDraw/DirectX 8 games often run best "
                      "through WineD3D; DXVK covers DirectX 8-11 when "
                      "hardware Vulkan is present.")
        return Decision("wined3d", "possible", reason,
                        ["Expect lower FPS than DXVK; a hardware "
                         "Vulkan driver would help most DirectX "
                         "9-11 games."], _env_for("wined3d"))
    return Decision("none", "unlikely",
                    "Neither hardware Vulkan nor usable OpenGL was "
                    "confirmed.",
                    ["Check the graphics driver first (Driver "
                     "Manager / gaming capability report)."])


def _env_for(renderer):
    env = {}
    if renderer in _OVERRIDES:
        env["WINEDLLOVERRIDES"] = _OVERRIDES[renderer]
    if renderer == "dxvk":
        env["DXVK_LOG_LEVEL"] = "none"  # no per-frame log files
    return env


def choose_runner(source="unknown", report=None):
    """Recommended runner/launcher for where a game comes from."""
    if source not in SOURCES:
        raise ValueError(f"Source must be one of {', '.join(SOURCES)}.")
    installed = lambda key: _status(report, key) == "installed"  # noqa: E731
    if source == "steam":
        if installed("ge_proton"):
            return {"runner": "steam-ge-proton",
                    "reason": "GE-Proton found; good for games needing "
                              "extra media/codec fixes.",
                    "fallback": "steam-proton"}
        if installed("steam"):
            return {"runner": "steam-proton",
                    "reason": "Steam with Proton (downloads on first "
                              "use) covers most Windows Steam games.",
                    "fallback": "wine"}
        return {"runner": "wine", "reason": "Steam not found; a plain "
                "Wine prefix is the fallback.", "fallback": None}
    if source == "gog":
        if installed("minigalaxy"):
            return {"runner": "minigalaxy",
                    "reason": "Minigalaxy is installed for GOG games.",
                    "fallback": "lutris" if installed("lutris") else "wine"}
        if installed("lutris"):
            return {"runner": "lutris", "reason": "Lutris can manage "
                    "GOG installers with per-game Wine settings.",
                    "fallback": "wine"}
        return {"runner": "wine", "reason": "Run the GOG installer in "
                "the game's own Wine profile.", "fallback": None}
    if source == "epic":
        if installed("heroic"):
            return {"runner": "heroic",
                    "reason": "Heroic is installed for Epic games.",
                    "fallback": "lutris" if installed("lutris") else "wine"}
        if installed("lutris"):
            return {"runner": "lutris", "reason": "Lutris can manage "
                    "Epic games via its runner scripts.",
                    "fallback": "wine"}
        return {"runner": "wine", "reason": "Heroic/Lutris not found; "
                "Epic games usually need one of them for login/DRM.",
                "fallback": None}
    if source == "native":
        return {"runner": "native", "reason": "Linux build; no "
                "compatibility layer needed.", "fallback": None}
    # exe / unknown: isolated per-game Wine profile is the safe default.
    return {"runner": "wine-profile",
            "reason": "Isolated per-game Wine prefix, so one game's "
                      "settings cannot break another.",
            "fallback": "lutris" if installed("lutris") else None}


def suggested_runtimes(api="unknown", year=None):
    """Winetricks verbs a user *may* need. Guidance only, never auto-run.

    Installing runtimes downloads Microsoft redistributables into the
    game's own prefix at the user's request; VortexOS ships none of
    them and never installs them silently.
    """
    verbs = []
    if api in ("directdraw", "dx8", "dx9") or (year and year <= 2009):
        verbs += ["d3dx9", "xact"]
    if api in ("dx10", "dx11") or (year and 2010 <= year <= 2015):
        verbs += ["d3dcompiler_47", "vcrun2019"]
    if api == "dx12" or (year and year >= 2021):
        verbs += ["vcrun2022"]
    return {"verbs": verbs,
            "note": ("Only install a runtime if the game asks for a "
                     "missing DLL; each one uses prefix space and can "
                     "break a working game. .NET (dotnet48) is heavy "
                     "and should be a last resort.")}


def performance_profile(name="low"):
    """Suggested per-game settings for a hardware class. Suggestions
    only; nothing is applied without the user saving the profile."""
    profiles = {
        "ultra-lite": {"fps_cap": 30, "overlay": False,
                       "gamescope": True,
                       "note": "Cap FPS and scale a lower internal "
                               "resolution up; overlay off saves CPU."},
        "low": {"fps_cap": 60, "overlay": False, "gamescope": False,
                "note": "60 FPS cap avoids wasted frames on weak GPUs."},
        "mid": {"fps_cap": None, "overlay": True, "gamescope": False,
                "note": "Uncapped; MangoHud available to verify FPS."},
        "high": {"fps_cap": None, "overlay": False, "gamescope": False,
                 "note": "Uncapped, no wrappers beyond GameMode."},
    }
    if name not in profiles:
        raise ValueError("Profile must be one of "
                         f"{', '.join(profiles)}.")
    return dict(profiles[name])


def launch_plan(settings=None, report=None, source="unknown",
                kernel_anticheat=False, year=None):
    """Combine profile settings + capabilities into one launch plan.

    ``settings`` is a vortex_profiles settings dict. Returns renderer
    decision, runner, environment and wrapper flags; the launcher still
    asks the user before running anything.
    """
    settings = dict(settings or {})
    api = settings.get("api", "unknown")
    if api == "unknown" and year:
        api = era_profile(year)["apis"][0]
    decision = choose_renderer(api, report,
                               settings.get("renderer", "auto"),
                               kernel_anticheat)
    env = dict(decision.env)
    fps_cap = settings.get("fps_cap")
    if fps_cap:
        env["DXVK_FRAME_RATE"] = str(fps_cap)
        env["MANGOHUD_CONFIG"] = f"fps_limit={fps_cap}"
    if settings.get("overlay"):
        env["MANGOHUD"] = "1"
    if settings.get("virtual_desktop"):
        env["WINE_VIRTUAL_DESKTOP"] = settings["virtual_desktop"]
    return {"api": api, "decision": decision.to_dict(),
            "runner": choose_runner(source, report), "env": env,
            "gamescope": bool(settings.get("gamescope")),
            "runtimes": suggested_runtimes(api, year)}


def format_plan(plan):
    decision = plan["decision"]
    lines = [f"Renderer: {decision['renderer']} "
             f"(compatibility tier: {decision['tier']})",
             decision["reason"],
             f"Runner: {plan['runner']['runner']} — "
             f"{plan['runner']['reason']}"]
    lines += [f"Warning: {w}" for w in decision["warnings"]]
    if plan["runtimes"]["verbs"]:
        lines.append("If a DLL is missing, winetricks verbs to try: "
                     + ", ".join(plan["runtimes"]["verbs"]))
    lines.append("Tier is an estimate from detected components, not a "
                 "promise; check ProtonDB / your compatibility log.")
    return "\n".join(lines)


if __name__ == "__main__":
    import vortex_gaming
    print(format_plan(launch_plan(report=vortex_gaming.scan())))
