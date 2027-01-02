# Changelog

## Test branch: Vortex Files and Vortex Island (not released)

- **Vortex Files** (by Dinuwan): a new file manager with tabs, tags, a Trash and a Storage page. PCManFM stays as "Files (classic)".
- **Vortex Island** (by Dinuwan): a pill at the top of the screen for music, timers and training. Off until started in
  Settings > Appearance, because it needs memory all the time and no program reports to it yet.
- Combined with 0.11.1. Fixed on the way: the Island stopped moving after its first change and opened at the left;
  its Settings buttons did nothing; copying blocked the Files window; grey lists and too high selections.
- Effects without a graphics card run only if set to On, as before.

## 0.11.1 (2 Jan 2027)

- Fixed: Win+M and other shortcuts with the Windows key could open the Start menu instead, mostly the first time after a start.

## 0.11 (2 Jan 2027)

- **Mode Switcher**: choose General use, Gaming, Gaming + Streaming or AI training yourself. Open it with Win+M, from the
  taskbar or the Start menu, then press a button or the keys 1 to 4. In a terminal: `vortex-mode`.
- Gaming can now be kept on between games. It still turns on by itself with a game.
- AI training turns desktop effects off, so that the graphics card is free for the training.
- Going back to General use undoes everything, also after a crash. A choice ends when you log out.
- A mode never closes an app. It asks before it pauses a training.
- The window "Modes" is now "Tools and details" in the Mode Switcher.

## 0.10 (2 Jan 2027)

**New: safer and for more people**
- **Update reminder:** once a day Vortex checks whether security fixes wait for your PC and shows a message. It installs
  nothing by itself, stays quiet during games and can be turned off in Settings → Updates and recovery.
- **Backup:** copies your own files to a USB drive and brings them back. Changed and deleted files stay on the drive.
- **Encryption:** tick **Encrypt system** while installing, and the disk opens only with your passphrase. Works with
  Secure Boot and restore points. [Read this first](docs/INSTALL.md#encryption)
- **Accessibility:** bigger text (up to 200%), high contrast, and a screen reader that Windows key + Alt + S turns on, also
  on the USB stick before installing.
- None of these use memory while they are off or finished.

## 0.9 (30 Dec 2026)

**New: General use** ([docs/MODES.md](docs/MODES.md))
- **Any app:** Software now searches all of Debian's programs with windows and, when you ask, Flathub. Install and
  remove with one button. The Start menu passes a search on when an app is not on the PC yet.
- **Nothing left behind:** 15 seconds after the last app or game closes, the helpers it started end too. In our test
  that brought memory use of the desktop's programs from 72 MB back to 17 MB. They start again when needed.
- Update checks no longer download lists of source code: 148 instead of 211 MB on the disk.
- "Streaming and AI" is now called **Modes** and shows all four: general use, gaming, streaming, AI training.

## 0.8.2 (29 Dec 2026)

**Lighter, same features**
- Opening any Vortex window, even just the Start menu, no longer starts the sandbox portal and the sound system.
  They took 47 MB and stayed until logout; now 3 MB stay. Sound still starts by itself when something needs it.
- The Start menu needs about half the processor time to open.
- Streaming and AI uses about a quarter, and Task Manager about a third, of the processor time while open.

## 0.8.1 (29 Dec 2026)

- Video and the browser stay smooth while AI trains. Before, VLC lost about two thirds of its frames when
  training used only the processor. Training is slower while a video plays, and as fast as before alone.
- Opening a video editor or 3D program from the Start menu during training asks first: pause the training,
  open anyway, or cancel.
- [docs/MODES.md](docs/MODES.md) says which apps fit each mode.

## 0.8 (28 Dec 2026)

**A new look for gaming: red glass**
- Black glass with a red glow in every window, the taskbar, boot menu, login screen and installer.
- 71 icons made for Vortex, in one rounded modern shape. Other programs keep their own logo on a matching tile.
- Start menu: a direct way to your games. Games: **Continue playing** starts the last game with one press.
- Red marks what you can press, amber warns, green means it works.

**Lighter, not heavier**
- Windows of Vortex use 52 to 57 MB instead of 74 to 77 MB, because icons now have an index.
- Nothing in the new look moves or stays in memory. PCs without a graphics driver get it without blur.

## 0.7 (27 Dec 2026)

**New: Streaming and AI** ([docs/MODES.md](docs/MODES.md))
- Stream or record with OBS, set up once with the best encoder the PC has.
- Train AI models with PyTorch, downloaded only when you ask. Training pauses while you play a game.
- Video drivers for AMD and Intel graphics: films and recordings no longer have to use only the processor.

**Testing on real PCs** ([docs/REAL-PC-TEST.md](docs/REAL-PC-TEST.md))
- Drivers → **Test this PC** checks graphics, sound, Wi-Fi and Bluetooth, and saves a report without
  private details.
- **Measure a game's speed** records any game for a fair comparison with Windows.

**Fixed**
- "Show FPS" did not appear in native Linux games that use OpenGL.
- OBS showed empty buttons, because its icons could not be drawn.

**Start time and idle memory: no proven improvement**
- Less work: a boot file 18 MB smaller (60 to 42 MB), and logging in no longer starts the C compiler
  and Flatpak. In tests the difference was smaller than the variation between starts.
- Tried and left out, because it did not help: reading files ahead on hard drives, fewer AppArmor
  profiles, login before the network.

## 0.6 (23 Dec 2026)

**Games**
- New Games window: one library for Steam, Epic, GOG, Lutris, the included games and Windows games
  you add yourself, with covers, search, play time, settings, saves backup and logs.
- Add a game folder, run a setup file (.exe or .msi), choose one program, or double-click a Windows program in Files.
- Games reads the program file and finds 32/64-bit, the DirectX version, missing runtimes and known
  anti-cheat. It offers the missing parts and adds them to that game only.
- Proton without Steam (umu-launcher): DirectX 12 now works for your own games. Downloaded once, when
  you agree.
- Gaming Mode compresses idle memory of background apps when a game is short of memory.
- Controllers are listed in Settings, with a test window.

**Apps**
- Google Chrome in Software, from Google's signed source, updated through Updates.
- Picture viewer, calculator, download manager, WebP/AVIF/HEIC pictures and RAR archives. Files open in the right app,
  disc images (ISO) too.
- Chinese, Japanese, Hindi, Bengali and Thai text is shown instead of boxes. Complete Asian fonts,
  Korean included, are in Software.
- Also in Software: phones and network folders, Transmission, Telegram, Zoom, Strawberry, Ludusavi, AntiMicroX, Piper, OpenRGB, LACT.

**Less work in the background**
- Fixed a bug in the IceWM window manager that woke the processor 62 times a second, all the time.
- The driver check at every start no longer needs Python.
- The EFI partition is mounted only while something uses it (new installations).

**Fixed**
- Gaming Mode could stay on after a Windows game, because a Wine helper kept it registered.
- GameMode's library did not load inside Proton. Games are now registered by process id.
- Opening a Settings page while Settings was already open did nothing.

## 0.5 (23 Dec 2026)

**Install**
- Graphical installer on the ISO: erase a disk or install next to Windows, on UEFI
  and BIOS PCs. A boot menu lists both systems.
- New look and friendly names for the USB boot menus.

**Desktop**
- Start menu with search, quick settings with notifications, Settings, Task Manager,
  Software, Updates, Recovery, Drivers and Welcome. They run only while open.
- Glass look with blur and animations on real graphics drivers; plain elsewhere.
- Windows keyboard shortcuts and window snapping.

**Gaming**
- Gaming Mode for every game, through GameMode: stops desktop effects, pauses
  notifications, keeps the screen on, lowers background apps and turns Wi-Fi power
  saving off. All of it is undone when the game ends.
- One switch adds Gaming Mode to every installed Steam game.
- Drivers installs NVIDIA's driver with its Vulkan and 32-bit parts in one step.
- `vortex-compare` compares recorded runs from Windows and Vortex and names a winner
  only when the difference is larger than the noise.

**Safety**
- Restore points before every update and driver change, startable from the boot menu.
- System changes go through fixed, password-protected actions.

**Fixed while testing 0.5**
- BIOS installs failed at the boot loader because the disk always got a GPT table.
- The installed user was not an administrator, so updates asked for a root password.
- GameMode could not switch the processor to full speed: the user lacked its group.
- The password window could be missed on slow disks, which cancelled the action.

## 0.4 (never released on its own; part of 0.5)

- Gaming capability scanner: on-demand, read-only detection of Wine,
  Vulkan/OpenGL, drivers, DXVK, VKD3D-Proton, Steam/Proton/GE-Proton,
  Lutris, Heroic, Minigalaxy, winetricks, GameMode, gamescope,
  MangoHud, controller and audio. Nothing runs in the background.
- Per-game isolated Wine profiles with renderer/API/FPS-cap/overlay/
  gamescope/virtual-desktop settings; the shared VortexWine prefix is
  never touched.
- Renderer/runner selection with honest compatibility tiers
  (native/likely/possible/unlikely/blocked). Kernel-level anti-cheat
  games are reported blocked; there is no bypass and no Windows files
  are copied.
- Installed-game library detection from Steam/Lutris/Heroic/
  Minigalaxy/native manifests, read-only and on demand, with a
  launcher picker that shows the exact command and warnings before
  launching. Library launches run directly (the store client or
  `gio` hands off and exits, so no game-slice service is faked).
- Launch integration: a Windows game launch now shows the plan first
  and runs gamemoderun (GAMING only) → optional gamescope scaling →
  optional MangoHud → Wine in the game's own prefix, with the
  renderer environment passed into the game service. Fixed-resolution
  old games get a Wine virtual desktop or gamescope scaling.
- gamescope is not in Debian trixie main, so it is installed only in
  `--backports` builds; default builds launch without it and say so.
- Driver Manager and the first, static Vortex Glass UI. GAMING / GAME STREAMING mode names;
  AI MODEL TRAINING is not built yet.

## 0.3 gaming preview

- Added three offline games, 32-bit and 64-bit Wine with Mesa, optional DXVK
  setup, Minigalaxy and launch shortcuts for separately installed store clients.
- Added selectable Wine storage, a local SQLite compatibility log, safe ZIP
  restore to a new folder, multilingual launcher labels and an offline guide.
- Test transparent huge pages off on 2.5–9 GiB systems. Use the boot option
  vortex.keep_thp for the original setting on those machines.
- Added a separate experimental --installer recipe and VM game probes.

## 0.2 "Low-RAM Foundation" (19 Dec 2026, built and VM-tested)

Goal: leave almost all RAM to the game on 2 GB to 16 GB+ PCs. Idle-RAM
targets per profile: Ultra Lite 200–250 MB, Legacy 250–300 MB, Low
300–350 MB, Mid 350–450 MB, High 450–600 MB.

Final ISO SHA-256 `4d80ff5870d474afec3f66e5d3ec34e96a9bf4faee747c4449574de2d08258f1`.
Measured in QEMU/KVM (mean of 3 boots, 300 s idle): 184.9 MiB at 2 GB,
423.7 MiB at 4 GB, 473.3 MiB at 8 GB. BIOS and UEFI boot verified. Not
measured on real hardware; no game FPS measured.

### Found by building and booting the ISO
- No live user and no autologin: live-config only *recommends* `user-setup`.
  Added `user-setup`.
- USB sticks could not be mounted without root. Added `gvfs` (pulls
  `udisks2`); `udisks2.service` disabled at boot, D-Bus starts it.
- A `login` + shell ran on tty1 (live-config console autologin). Added
  `live-config.nottyautologin`.
- First sound could be lost: PipeWire's output appears 1.3–3.5 s after it is
  socket-activated. Vortex Play now waits up to 6 s before starting a game.
- `vm.watermark_scale_factor=125` held back about 3.75% of RAM (idle grew
  from 372 to 727 MiB between 2 and 8 GB with the same processes). Removed;
  kernel default used.
- `nm-applet` measured 61 MiB PSS and kept `polkitd` running. Now started at
  login only on Mid, High and Laptop; a "Wi-Fi & network" button in Vortex
  Play starts it on demand.
- Transparent huge pages cost about 140 MiB of idle RAM at 2 GB. New
  `vortex-ultralite-memory.service` turns THP off and sets `min_free_kbytes`
  to 8192 under 2.5 GiB only.
- `build.sh` accepts `VORTEX_CACHE` to reuse downloaded packages.
- New `tools/vmtest/` harness: QEMU/KVM boots, idle RAM via virtio-balloon
  statistics, in-guest functional tests.

### Desktop
- Replaced Xfce with IceWM (`icewm-session --nobg --notray`) after a measured
  comparison under Xvfb: IceWM 8.5 MiB, Fluxbox 9.2 MiB, Openbox + tint2
  24.2 MiB, minimal Xfce 149 MiB (desktop PSS, mean of 3 runs).
- New "Vortex" session for LightDM; start menu, quick-launch toolbar,
  volume and brightness keys, all with fixed-path commands and no shell.
- Settings tools are on-demand menu items: pavucontrol, arandr, nm-applet /
  nm-connection-editor, blueman-manager, pcmanfm, xterm.
- Removed: `xfce4`, `xfce4-power-manager`. Lost: compositor, desktop icons,
  notifications.

### Memory
- zram: `min(ram / 2, 2048)` → `min(ram, 8192)` MiB, zstd.
- New sysctl drop-in: swappiness 180, page-cluster 0,
  watermark_scale_factor 125, watermark_boost_factor 0.
- MGLRU enabled with `min_ttl_ms=1000`; zswap disabled at boot.
- journald in RAM, capped at 16 MiB.
- earlyoom added and enabled, preferring Firefox content processes and VLC,
  avoiding the desktop, audio, OBS and games.
- User slices `vortex.slice`, `vortex-game.slice` (`MemoryLow=65%`,
  `CPUWeight=200`) and `vortex-background.slice` (`CPUWeight=50`), with
  `MemoryLow=75%` on `user.slice`, `user-.slice` and `user@.service`.
- Firefox policies: tab unloading on low memory and privacy/offline settings;
  on PCs under 6 GiB, fewer content processes, no pre-launched process, no
  back/forward cache and a smaller memory cache. Safe Browsing kept.

### Vortex Play
- Games start as transient user services in `vortex-game.slice` with
  automatic, reversible Gaming Mode (background CPU weight 50 → 10 → 50,
  restored by systemd even if the launcher is closed).
- OBS runs in the protected slice; Browser and VLC run in the background
  slice with `oom_score_adj` 900.
- New option "Close Vortex Play while a game runs", on by default for Ultra
  Lite, Legacy and Low.
- System check starts with a plain-language profile line, e.g. "Your PC: Low
  profile, best for games up to around 2012–2015."
- MangoHud default follows the profile (on for High only).
- `--session` mode starts the network icon except on Ultra Lite.
- Falls back to the v0.1 launch path when the user manager is unavailable.
- Existing behaviour kept: no root, fixed paths, no shell, no processes
  killed, Stream mode blocks switching while OBS is open.

### Hardware detection (new `vortex_hw.py`)
- Classifies Ultra Lite, Legacy, Low, Mid, High or Laptop from RAM, AVX/AVX2,
  GPU vendor and driver, Vulkan (`vulkaninfo --summary`), storage type and
  battery.
- Per-profile defaults: zram size (reported), network icon, MangoHud, close
  launcher, recommended free games.
- Cache in `~/.cache/vortex/hardware-v1.json`: fingerprint-keyed, atomic,
  0600, symlinks refused, schema-checked.

### Services and offline-first
- Masked: apt-daily, apt-daily-upgrade, man-db, e2scrub_all, e2scrub_reap,
  fstrim, dpkg-db-backup, logrotate.
- Disabled: NetworkManager-wait-online, blueman-mechanism (D-Bus activated
  instead).
- PipeWire and pipewire-pulse socket-activated instead of started at login;
  filter-chain and mpris-proxy disabled.
- NetworkManager connectivity checks off; VLC metadata downloads off.
- `lxpolkit` named explicitly so apt does not pick `ukui-polkit` (70 fewer
  packages, including Qt5 and OpenCV).
- Each build records enabled system and user units, XDG autostart files and
  package sizes in `/usr/share/doc/vortex/`.

### Build
- Debian 13 amd64 with `--apt-recommends false` kept; added debootstrap
  `minbase`, `--apt-indices false`, `--memtest none`.
- `--backports` flag: trixie-backports kernel, firmware and Mesa, pinned.
- Fail-safe boot entry now boots with `nomodeset` (safe graphics).
- Python files installed under `/usr/local/lib/vortex`, linked from
  `/usr/local/bin`; new `vortex-measure` command.
- ISO renamed `Vortex-0.2-amd64.iso`, volume `VORTEX_02`.
- Unknown options are rejected.

### Tools, tests and docs
- `vortex-measure`: idle RAM readings via a delayed user timer, three-boot
  summaries against targets, MangoHud benchmark statistics.
- `tools/compare-desktops.sh`: desktop memory comparison under Xvfb.
- Tests grew from 9 to 79: profile detection and cache safety, slice and
  Gaming Mode commands, measurement maths, and static checks of every image
  file (LF line endings, sysctl ranges, earlyoom patterns, policies, IceWM
  commands, build options).
- `.gitattributes` enforces LF line endings.
- New docs: `docs/ARCHITECTURE.md`, `docs/SERVICES.md`, `docs/DRIVERS.md`,
  `docs/MEASUREMENT.md`.

## 0.1 (prototype)

Debian 13 Xfce live kit with the Vortex Play launcher (Non-Stream/Stream),
Neverball, Firefox ESR, VLC, OBS, zram at half of RAM up to 2 GiB, nftables
firewall and AppArmor.
