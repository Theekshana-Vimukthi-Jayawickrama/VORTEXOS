# VortexOS gaming support

Goal: play as many games from 2005 to today as legally and technically
possible on low-end PCs, using minimum resources. Gaming Mode is complete; streaming
and AI training modes come later. Gaming support
adds no always-running service: detection and decisions happen on
demand, only when the user asks or launches a game.

## Compatibility layers (all open source)

| Layer | Covers | Needs |
|---|---|---|
| Native Linux build | Vulkan/OpenGL Linux games | matching GPU driver |
| DXVK | DirectX 8–11 → Vulkan | hardware Vulkan |
| VKD3D-Proton | DirectX 12 → Vulkan | hardware Vulkan, via Proton/GE-Proton |
| WineD3D | DirectX → OpenGL fallback | OpenGL (slower, no Vulkan needed) |
| Wine (32+64-bit) | Windows EXE/installers, old games | per-game isolated prefix |
| Steam + Proton / GE-Proton | Steam library | Steam installed by user |
| Lutris / Heroic / Minigalaxy | GOG, Epic, other stores | detected if installed |

No Microsoft Windows files or code are copied into VortexOS, and there
is no anti-cheat bypass. Windows API documentation may be referenced;
the implementation is Wine/Proton/DXVK/VKD3D-Proton.

## Honest limits

- **Kernel-level anti-cheat games cannot run on Linux.** They are
  reported as tier `blocked`; no setting changes this. Check ProtonDB
  before buying.
- Without a hardware Vulkan driver (old/unsupported GPU, software
  rendering), DirectX 9–11 games fall back to slower WineD3D and
  DirectX 12 games generally will not run.
- A compatibility tier (`native`, `likely`, `possible`, `unlikely`,
  `blocked`) is an estimate from detected components, not a promise
  about a specific game. Real results go in the user's compatibility
  log.
- Runtimes (Visual C++, DirectX helpers, .NET) are never installed
  silently. `vortex_compat.suggested_runtimes()` only names winetricks
  verbs to try if a game reports a missing DLL, inside that game's own
  prefix, at the user's request.

## Game eras

- **2005–2009:** mostly 32-bit DirectX 9 / DirectDraw. Needs 32-bit
  Wine + 32-bit graphics libraries; fixed-resolution games often want
  a virtual desktop or gamescope scaling.
- **2010–2015:** DirectX 11 era. DXVK on hardware Vulkan is the fast
  path.
- **2016–2020:** DirectX 11/12 and Vulkan. Prefer native Vulkan or
  Proton.
- **2021–today:** DirectX 12 era. Needs VKD3D-Proton via Proton and a
  current Vulkan driver; check anti-cheat first.

## The Games window (0.6)

`vortex-shell games` shows one list from Steam, Heroic, Lutris, Minigalaxy, the included games and
the programs the user added (`vortex_games.py`, `vortex_library_ui.py`). Nothing runs when it is closed.

1. **Adding.** `vortex_exe.py` reads the Windows program file, never runs it, and finds bits, DirectX
   version, engine, runtimes, anti-cheat and the icon. In a folder it ranks the programs and skips
   uninstallers, crash reporters and redistributables.
2. **Installing.** A setup file (`.exe` or `.msi`) runs in a new private Windows folder. The game that appears there is
   offered for the library and stays with that folder, whatever name it gets.
3. **Choosing a runner.** Automatic takes Proton when it is downloaded and the PC has hardware
   Vulkan, else Wine. A DirectX 12 game asks to download Proton. The user can force either one.
4. **Missing parts.** Runtimes that the program needs and does not bring are offered before the first
   start and added with winetricks to that game's folder only. Proton brings most of them itself.
5. **Running.** `vortex-play KEY` runs in its own unit in the protected `vortex-game.slice`, writes a
   log and the play time, and waits until the last program of the game has ended, so launchers work.
   A game that stops at once opens Games again with the reason.

Proton comes from [umu-launcher](https://github.com/Open-Wine-Components/umu-launcher) (GPL-3.0),
included in a fixed, checksummed version. It downloads UMU-Proton and Valve's runtime (about 900 MB
to download, 2.1 GB on disk) once for all games, only after the user agrees.

## How the older Vortex Play window decides a launch

The command `vortex` still opens it; it is no longer in the menus.

1. `vortex_gaming.scan()` detects Wine, Vulkan/OpenGL, drivers, DXVK,
   VKD3D-Proton, Steam/Proton/GE-Proton, Lutris, Heroic, Minigalaxy,
   winetricks, GameMode, gamescope, MangoHud, controller and audio —
   on demand, read-only.
2. Each game has an isolated profile (`vortex_profiles`): its own Wine
   prefix plus renderer/API/FPS-cap/overlay/gamescope/virtual-desktop
   settings. The shared `VortexWine` prefix is never touched.
3. `vortex_compat.launch_plan()` combines profile + scan into a
   renderer, runner, environment and warnings. A forced renderer is
   respected but warned about when its requirements were not detected.
4. `vortex_launch.exe_launch()` turns the plan into the exact command
   and environment, shown to the user before anything runs:
   `gamemoderun` (GAMING mode only, so GAME STREAMING keeps CPU for
   OBS) → optional gamescope → optional MangoHud → Wine in the game's
   own prefix. A fixed-resolution old game gets a Wine virtual
   desktop (`explorer /desktop=Vortex,1024x768`), or gamescope
   scaling (`-w/-h` game size, fullscreen, `-r` FPS cap,
   `--mangoapp` overlay) when gamescope is enabled for that game.
   Missing optional wrappers degrade to a plain launch with a
   warning. The renderer environment (`WINEDLLOVERRIDES`, FPS cap,
   overlay) is passed through systemd-run into the game service.
5. Library games (`vortex_launch.library_launch()`): Steam
   (`-applaunch`) and Lutris (`lutris:rungame/<slug>`) launch
   per-game; Epic/GOG open Heroic/Minigalaxy (no reliable per-game
   command line is guessed); native games launch via `gio launch`
   with the same wrappers. The launcher's "My game library…" picker
   lists detected games and shows the exact command and warnings
   before launching. Library launches run directly, not in the game
   slice: Steam, Lutris and `gio launch` hand off to another process
   and exit, so a transient game service would end on handoff and
   restore Gaming Mode while the game is still starting. For the
   same reason GameMode/MangoHud wrappers around a native `gio
   launch` may not stay attached for the whole session; the launch
   dialog says so.
6. The launcher closes while a game runs when the user enables it,
   freeing its memory for the game.

## gamescope availability

gamescope did not enter Debian trixie main (RC bug), so it is **not**
in `packages.list` — adding it there would break the default ISO
build. It is installed only in `--backports` builds
(trixie-backports), pinned in `build.sh`. On a default build, a game
with gamescope enabled launches without scaling and says so.
