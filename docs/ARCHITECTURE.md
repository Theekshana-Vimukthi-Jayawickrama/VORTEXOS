# Vortex OS architecture

v0.2 rebuilds the v0.1 live kit around one goal: **leave almost all RAM to the
game**, on PCs from 2 GB legacy machines to 16 GB+ systems, without trading
away security, hardware support or stability.

## How to read numbers in this document

| Label | Meaning |
|---|---|
| **Target** | An engineering goal. Not a result. |
| **Measured (Docker/Xvfb)** | Measured during development in a Debian 13 container with a virtual X server. Real numbers, but no GPU, sound, network or real hardware. They compare options; they do not predict idle RAM on a PC. |
| **Measured (VM)** | Measured by booting the built ISO in QEMU/KVM (2 vCPUs, standard VGA without 3D). Real boots of the real image, but virtual hardware. See [MEASUREMENT.md](MEASUREMENT.md). |
| **Not yet measured** | Needs real hardware. |

Idle RAM of the built ISO has been measured in VMs (2, 4 and 8 GB, three
boots each). No real-hardware idle RAM or game FPS has been measured.

## Idle RAM targets per profile (targets)

Idle RAM is `MemTotal - MemAvailable` after five minutes without input, the
mean of three fresh boots under identical conditions.

| Profile | Target | Who it is for |
|---|---|---|
| Ultra Lite | 200–250 MB | under 2.5 GiB RAM (2 GB PCs) |
| Legacy | 250–300 MB | under 3.5 GiB, or CPU without AVX, or GPU without Vulkan |
| Low | 300–350 MB | under 6 GiB, or CPU without AVX2 |
| Mid | 350–450 MB | under 12 GiB, or no confirmed Vulkan, or no SSD |
| High | 450–600 MB | 12 GiB+, AVX2, Vulkan, SSD/NVMe |
| Laptop | 350–450 MB | a Mid or High machine with a battery |

Laptop and the Ultra Lite tier are internal profiles. The only user-visible
modes are GAMING and GAME STREAMING.

## Desktop evaluation

Each candidate was started on Xvfb with its own D-Bus session. The sum of
the proportional set size (PSS) of the desktop's own processes was read after
20 seconds. Three runs each. Script: [`tools/compare-desktops.sh`](../tools/compare-desktops.sh).

**Measured (Docker/Xvfb), 19 Dec 2026, Debian 13 packages:**

| Desktop | Run 1 | Run 2 | Run 3 | Mean | Processes |
|---|---|---|---|---|---|
| IceWM 3.7.4 (`icewm-session --nobg --notray`) | 8.5 MiB | 8.6 MiB | 8.3 MiB | **8.5 MiB** | icewm-session, icewm |
| Fluxbox | 9.3 MiB | 9.3 MiB | 9.2 MiB | 9.2 MiB | fluxbox (+ a 2.4 MiB first-run xmessage) |
| Openbox + tint2 | 24.1 MiB | 24.4 MiB | 24.2 MiB | 24.2 MiB | openbox, tint2 |
| Xfce minimal (session, xfwm4, panel, xfdesktop, settings) | 128 MiB | 161 MiB | 158 MiB | 149 MiB | 8 processes |

Xfce's spread comes from xfwm4's compositor (about 10 MiB without it,
62–68 MiB with it on Xvfb's software rendering).

**Decision: IceWM for every profile.**

- Lowest memory of the four, with a taskbar, start menu, system tray, window
  list, clock and battery meter built into one process. That is the most
  familiar layout for Windows users, which Fluxbox and Openbox only reach
  with extra programs.
- It ignores `/etc/xdg/autostart`, so other packages cannot add background
  programs at login. Vortex decides what starts (see `startup` below).
- One desktop for all profiles keeps one code path to test. On Mid and High
  PCs, Xfce would cost about 140 MiB of desktop for features games do not use.
  It could return later as an optional session.

Changed in 0.5: the trade-offs of 0.2 (no compositor, no notifications, no
common settings, no screen lock) are solved by the Vortex shell below, without
adding a permanent process on weak PCs.

## Vortex shell and glass effects (0.5)

IceWM still manages windows and draws the taskbar. Everything else is one
program, `vortex_shell.py`, started on demand and gone when its window closes:
Start menu, quick settings and notifications, Settings, Task Manager, Software,
Updates, Recovery and Welcome. Logic without a GUI lives in `vortex_system.py`
so it can be tested alone.

| Part | How it works | Memory when not in use |
|---|---|---|
| Glass (transparency, blur, rounded corners, animations) | picom with `picom.conf` (glx) on a real GPU if the profile is Low or better. Without one: off, or the light `picom-software.conf` (xrender) if effects are set to On | none if off |
| During games | Gaming Mode stops picom; fullscreen windows bypass it even before that | none |
| Notifications | dunst (`dunstrc`), started by D-Bus at the first notification | none until then |
| Start menu and apps | GTK 3 windows | none |
| Look | `default.theme`, title buttons `closeA.xpm`, `closeI.xpm`, `maximizeA.xpm`, `maximizeI.xpm`, `minimizeA.xpm`, `minimizeI.xpm`, `restoreA.xpm`, `restoreI.xpm`, title bar `titleAS.xpm`, `titleAT.xpm`, `titleAB.xpm`, `titleIS.xpm`, `titleIT.xpm`, `titleIB.xpm`, `taskbarbg.xpm`, `theme`, `wallpaper.png`, `vortex.svg`, `settings.ini`, `gtk.css`, login screen `50-vortex.conf`; original artwork from `tools/make-artwork.py` and `tools/make-icons.py` | wallpaper pixmap only |

**Windows without helpers (0.8.2).** `vortex_shell.Window` is a plain `Gtk.Window` in a `Gio.Application`. Do not
use `Gtk.Application`: it starts the desktop portal and with it PipeWire, about 45 MB that stay until logout.
Windows that refresh change only what differs (`set_text`), and ask less often while they are in the background.

**Red glass (0.8).** Colours, gradients and icons are fixed files: nothing moves by itself and no program
stays in memory for the look. PCs without a graphics driver get the same colours without blur. Red marks
what you can press or have chosen; warnings are amber and good news is green, so red never means both.
The icon theme `Vortex` (71 small SVG files) is original work in the rounded style of current systems.
Other programs keep their own logos, on a matching tile. An index of all icons makes windows open with
less memory than before ([measured](MEASUREMENT.md)).

`vortex-session` (`vortex_session.py`) runs once at login: wallpaper, saved
display mode, keyboard, screen timeout, effects, the password agent on
installed systems and the first-run Welcome window. Then it exits.

## Installer, updates and restore points (0.5)

The ISO is both the live system and the installer (Calamares). It copies
`filesystem.squashfs`, so it works offline. Files: `settings.conf`,
`welcome.conf`, `locale.conf`, `keyboard.conf`, `partition.conf`, `mount.conf`,
`unpackfs.conf`, `machineid.conf`, `fstab.conf`, `users.conf`,
`displaymanager.conf`, `shellprocess-vortex.conf`, `bootloader.conf`,
`umount.conf`, `finished.conf`, branding `branding.desc`, `show.qml`,
`stylesheet.qss`, `logo.png`, `welcome.png`.

- The disk page selects nothing by itself. "Install alongside" shrinks Windows;
  `50-vortex.cfg` turns on os-prober so Windows is in the boot menu.
- Btrfs by default: `@` (system), `@home`, `@log`, `@cache`. ext4 is offered
  too, without restore points.
- `vortex-finish-install` removes the live parts and the installer.
- `vortex_recovery.py` makes restore points of `@` and `41_vortex_recovery`
  lists them in the boot menu, so a broken driver or update can be undone when
  the desktop does not start. Personal files are never part of one.
- `vortex_admin.py` is the only program that changes the system. It runs
  through polkit (`org.vortex.admin.policy`), knows a fixed list of actions and
  installs only what `software.json` names or what passes the checks under General use. Updates and driver changes make a
  restore point first.
- `49-vortex-live.rules` lets the live user start the installer; it checks for
  a live boot and is deleted during installation.

## What runs at idle (measured in the VM)

Process list read inside the guest after the idle reading (resident memory;
PSS where the live user may read it). Identical at 2, 4 and 8 GB.

| Layer | Process | Memory | Why it stays |
|---|---|---|---|
| System | Xorg | 95–97 MiB RSS | display; in the VM it renders with llvmpipe (software), which inflates it |
| System | NetworkManager | 18–19 MiB RSS | networking; wpa_supplicant starts only with a Wi-Fi device |
| System | systemd, journald, udevd, logind, dbus-daemon | 4–13 MiB RSS each | core OS |
| System | lightdm (2 processes) | 7–8 MiB RSS each | display manager |
| System | systemd-timesyncd | 7–8 MiB RSS | correct clock; old PCs often have flat CMOS batteries and HTTPS fails with a wrong date |
| System | earlyoom | 1 MiB RSS | OOM protection |
| System | agetty on tty1 | <1 MiB | text-console login prompt (no automatic login) |
| User | systemd --user, dbus-daemon (session) | 12 + 4 MiB RSS | session services |
| User | icewm + icewm-session | 6 MiB PSS + 3 MiB RSS | desktop |
| User | Vortex Play | none | not opened at login since 0.5 (it measured 21–22 MiB) |
| User | nm-applet | none | not started since 0.5: Settings has a Wi-Fi page (it measured 61 MiB) |

Not running at idle (measured): PipeWire and WirePlumber (start on first
sound, about 19 MiB PSS together), polkitd (it was started by nm-applet
before nm-applet became on-demand), udisks2, upower, gvfs, gamemoded,
blueman. The full audit is in [SERVICES.md](SERVICES.md).

## Gaming Mode for every game (0.5)

GameMode calls `vortex-boost start` when the first game registers and
`vortex-boost end` when the last one exits (`gamemode.ini`). This covers games
started by Steam, Heroic, Lutris and Wine, not only from Vortex Play. Steam
games use it through the launch option `vortex-game %command%`; Settings →
Gaming adds that to all installed games that have no options yet
(`vortex_steam.py`, with a backup).

| While a game runs | Undone afterwards |
|---|---|
| CPU governor `performance` (GameMode helper) | yes |
| Background apps: CPU weight 50 → 10 | yes |
| Glass effects stopped | started again only if they were on |
| Notifications paused | only if they were not already paused |
| Screen blanking off | yes |
| Wi-Fi power saving off (`vortex-netboost`) | yes, per device |
| Two-GPU laptops: the game runs on the faster GPU | per game |

Since 0.6, `vortex-game` registers the game with GameMode over D-Bus by its process id and then becomes
the game. Everything the game starts inherits the priority, also inside Proton's container. The old way,
`gamemoderun`, preloads a library into every helper program.

When free memory is short of what a large game wants (60% of the PC, at most 12 GB), `vortex-boost`
also asks the kernel to compress memory that background apps are not using (`memory.reclaim` of
`vortex-background.slice`). A quarter stays in place and nothing is closed.

Before 0.5 the CPU governor never changed: GameMode's helper only works for
members of the `gamemode` group and no user was in it. Build and installer now
add it. `91-vortex-gaming.conf` raises `vm.max_map_count`, which many large
Windows games need. No program the user opened is closed.

## Gaming Mode (automatic, reversible)

When Vortex Play starts a game it runs it as a transient systemd user service
in `vortex-game.slice`:

```
systemd-run --user --unit=vortex-game-neverball.service --slice=vortex-game.slice \
  -p "ExecStartPre=-systemctl --user set-property --runtime vortex-background.slice CPUWeight=10" \
  -p "ExecStopPost=-systemctl --user set-property --runtime vortex-background.slice CPUWeight=50" \
  -- [gamemoderun] [mangohud] /usr/games/neverball
```

- **Before** the game: the background slice (browser, VLC, file manager,
  settings tools) drops from CPU weight 50 to 10. It only matters when the
  CPU is busy; music and voice chat keep playing. Nothing is frozen or
  killed.
- **After** the game, by systemd, even if Vortex Play was closed or crashed:
  the weight returns to 50. `--runtime` means a reboot or logout also resets it.
- GameMode (`gamemoderun`) is requested in GAMING mode.
- OBS in GAME STREAMING mode joins the protected `vortex-game.slice` as a scope, so it
  is not slowed down.
- If the user manager is not reachable, Vortex Play launches the game
  directly as in v0.1, without Gaming Mode.

IO weight is not changed: the Debian 13 user manager is delegated the
`cpu`, `memory` and `pids` controllers, not `io`.

## Memory protection

| Layer | Setting | File |
|---|---|---|
| zram | `min(ram, 8192)` MiB, zstd, priority 100 | `zram-generator.conf` |
| Swap tuning | swappiness 180, page-cluster 0, watermark_boost_factor 0; watermark_scale_factor left at the kernel default (see below) | `90-vortex-zram.conf` |
| Ultra Lite only | transparent huge pages `never`, `min_free_kbytes` 8192 (under 2.5 GiB) | `vortex-ultralite-memory.service` |
| MGLRU | enabled, `min_ttl_ms=1000` (stops thrashing) | `vortex-mglru.conf` |
| zswap | off (`zswap.enabled=0`), it would compress twice | `build.sh` |
| Reclaim order | `vortex.slice` and `vortex-game.slice` `MemoryLow=65%`; user.slice, user-UID.slice, user@UID.service `MemoryLow=75%` | `vortex.slice`, `vortex-game.slice`, three `50-vortex.conf` drop-ins |
| OOM order | background apps `oom_score_adj 900` via `choom`; games keep the user-service default 200. Measured: VLC and PCManFM keep 900, but Firefox's main process resets itself to 0 (its content processes use 133); earlyoom's `--prefer` still picks it before games | `vortex.py`, `menu` |
| OOM daemon | earlyoom, prefers Firefox content processes and VLC, avoids desktop, audio, OBS, games | `earlyoom` |
| Journal | in RAM, capped at 16 MiB | journald `50-vortex.conf` |

`MemoryLow` is best-effort: protection that is not used is free for others,
and it never causes an out-of-memory kill. `MemoryMin` (a hard reservation)
is deliberately not used. The parent drop-ins are required: a cgroup's
protection only counts up to its parent's.

systemd-oomd was rejected because it ignores `ManagedOOMPreference=avoid` for
cgroups owned by a normal user, which is every game.

zram size per profile is reported, not set: zram-generator reads its config
before any Vortex code runs, so the formula does the scaling.

### Two settings changed after measuring

- **`vm.watermark_scale_factor`**: the first build used 125, a common zram
  recommendation. In the VM it kept about 1.25% of RAM per watermark step
  free, so `MemAvailable` fell by about 3.75% of RAM (idle RAM 372 / 536 /
  727 MiB at 2 / 4 / 8 GB, growing with RAM while the processes stayed the
  same). Part of that reserve stays free under load too. Its benefit (fewer
  reclaim stalls) is unmeasured, so the kernel default (10) is used.
- **Transparent huge pages on Ultra Lite**: Debian enables THP "always", and
  khugepaged then raises `min_free_kbytes` (44 MiB at 2 GB, 66 MiB at 4 GB+).
  One 2 GB boot with `transparent_hugepage=never` measured 175 MiB idle
  against 316 MiB with THP. On PCs under 2.5 GiB, memory limits games more
  than TLB efficiency, so `vortex-ultralite-memory.service` turns THP off
  there. Larger PCs keep Debian's default because THP can help game
  performance; that trade-off needs a real-hardware FPS benchmark.

## Hardware detection and cache

`vortex_hw.py` reads `/proc` and `/sys` only, plus one run of
`/usr/bin/vulkaninfo --summary` (fixed path, no shell, 8 s timeout). Results
are cached at `~/.cache/vortex/hardware-v1.json`:

- keyed by a SHA-256 fingerprint of kernel version, RAM, CPU, GPU and driver,
  disks, battery and installed Vulkan drivers, so any hardware or driver
  change re-runs detection;
- written atomically (temporary file + rename) with mode 0600 in a 0700
  directory;
- read only if it is a regular file (no symlinks followed), owned by the
  user, not writable by others, under 64 KiB, and every field passes a schema
  check (profile must be one of the six names, and so on). Anything else is
  ignored and detection runs again;
- optional: if the cache cannot be written, detection still works.

## Vortex Play memory

**Measured:** about 36 MiB resident under Xvfb (including the smoke-test
harness) and 21–22 MiB PSS in the booted VM.

- "Close Vortex Play while a game runs" frees all of it. It defaults to on for
  Ultra Lite, Legacy and Low. Closing is safe because the game and the
  Gaming Mode restore belong to systemd, not to the launcher.
- Hardware detection is cached, so reopening it does not re-probe Vulkan.
- The meter refreshes every 10 s only while the window is visible.
- `tkinter`, `zipfile` and the detection module load only when needed.
- Before a game starts, it waits up to 6 s until PipeWire has an output.
  PipeWire starts on demand and its first output appeared 1.5–3.5 s later in
  the VM; a game opening audio earlier could end up silent.
- "Wi-Fi & network" starts the network icon on demand on profiles that do not
  start it at login.

## Firefox (largest RAM user)

Policies in `/etc/firefox-esr/policies.json`, linked from Firefox's
`distribution` directory:

- all PCs: tab unloading on low memory, no telemetry, studies, Pocket,
  sponsored content, captive-portal probes, link prefetching or search
  suggestions;
- under 6 GiB (`vortex-firefox-lowram.service`, `ConditionMemory=<6G`, copies
  `policies-lowram.json`): at most 2 shared content processes, no
  pre-launched process, no cached back/forward pages, 16 MiB memory cache;
- **kept on:** Safe Browsing and site isolation (Fission). Safe Browsing
  downloads small list updates when online. That traffic is accepted for
  security.

## Offline-first

The ISO works with no network. Only one thing is read in the background, and only on an
installed system: Debian's public list of security fixes, at most once a day (330 KB, or nothing
if it did not change), for the [update reminder](#update-reminder-backup-accessibility-encryption-010).
Everything else is off:

- apt, man-db, e2scrub, fstrim, dpkg-db-backup and logrotate timers masked;
  no unattended-upgrades;
- NetworkManager connectivity checks off (`50-vortex-offline.conf`);
- Firefox: updates are Debian's; telemetry and sponsored fetches off (above);
- VLC: no metadata or album-art downloads, no first-run prompt (`vlcrc`);
- systemd-timesyncd sends a time request only when a network is up.

## Desktop session files

| File | Purpose |
|---|---|
| `/usr/share/xsessions/vortex.desktop` | the "Vortex" session: `icewm-session --nobg --notray` |
| `/etc/lightdm/lightdm.conf.d/50-vortex.conf` | log in to the Vortex session |
| `/etc/X11/icewm/startup` | solid background via `xsetroot`, then `vortex-session` |
| `/etc/X11/icewm/preferences` | no polling taskbar monitors; battery and clock on |
| `/etc/X11/icewm/menu`, `toolbar`, `keys` | fixed-path commands, no shell |

## Drivers

See [DRIVERS.md](DRIVERS.md): Debian 13 stable by default, `--backports`
for kernel 7.x and Mesa 26 on very new hardware, NVIDIA plan, and the
safe-graphics boot entry.

## Conflicts and limits found

1. The master specification (§31) says implementation is not authorised and
   its roadmap makes v0.2 "Desktop Experience". `Project Decisions.md` and
   the v0.2 instructions are newer, so v0.2 is the Low-RAM Foundation.
2. The specification's Xfce desktop is replaced by IceWM (measured above).
3. Idle targets follow the revised instructions (200–600 MB by profile),
   which are lower than both the specification (450–900 MB) and the first
   decisions (350–600 MB). They remain targets until measured.
4. A live session keeps everything written after boot in RAM (the overlay is
   a tmpfs). Logs and caches therefore count as used memory, which an
   installed system would not have. Measurements must say which they are.
5. earlyoom works on process names and scores, not cgroups. A game that is
   not in its avoid list and uses most of the RAM can outscore a small
   background app. A game that
   alone needs more than the RAM and zram available can still be stopped.
6. The live boot menu label for safe graphics is live-build's fixed
   "fail-safe mode" text.
7. Neither boot menu (ISOLINUX for BIOS, GRUB for UEFI) has a timeout: the PC
   waits at the menu until Enter is pressed (live-build defaults).
8. Most of the remaining idle RAM is kernel accounting that scales with RAM
   (reserves and watermarks), not processes: anonymous memory was 79 MiB at
   every RAM size in the VM.

## 0.3 game guide

The launcher opens the local games.html in Firefox on demand. It includes English, Sinhala and Tamil instructions.

## Software that is not plain Debian (0.6)

| What | Why | Kept safe by |
|---|---|---|
| IceWM 3.7.4-1+0vortex1 | Debian's version wakes the processor 62 times a second ([patch](../tools/icewm/idle-wakeups.patch)) | built from Debian's signed source; a later Debian security update has a higher version and replaces it |
| umu-launcher 1.4.4 | Proton without Steam; not in Debian 13 | fixed version and SHA-256 in `build.sh` |
| Google Chrome | only if the user installs it; not on the ISO | Google's key is on the ISO and signs only Google's source |

## General use (0.9)

- **Search.** `vortex_apps.py` asks `apt-cache` for Debian and Flathub's web search for Flathub, and shows only
  programs with windows (tags, toolkit, section). It runs as the user and changes nothing.
- **Installing.** `vortex_admin.py app-install debian:NAME` or `flathub:ID`, after the user's password. It checks the
  name again as root, simulates the installation and refuses if anything installed would be removed or a login
  screen, window manager or session would come along. Added Debian apps are noted in `/var/lib/vortex/apps.json`;
  only those can be removed again.
- **Cleaning up.** Every app starts in a scope with `OnSuccess=vortex-tidy.service`, so nothing waits in the
  background. `vortex-tidy` compares the user's programs with a fixed list of helpers and desktop parts; one
  unknown name and it does nothing. All helpers are started again by D-Bus or a socket.

## Update reminder, backup, accessibility, encryption (0.10)

- **Update reminder** (`vortex_updates.py`): a user timer, a second of work, no rights. It compares
  the list with the installed packages and shows one message; the same fixes are mentioned again after
  a week. It installs nothing: in Updates, apt checks Debian's signatures. A forged list could
  only cause or hide a message, so after a month without an update check it reminds anyway.
- **Backup** (`vortex_backup.py`, `vortex_backup_ui.py`): `rsync` as the user, at the lowest priority,
  running only while the window is open. Files that a run would replace or remove move to a dated
  folder; a restore only adds files. Programs' caches and installed games are left out.
- **Accessibility** (`vortex_access.py`): the text size is one X setting that GTK, Qt, IceWM and the
  browsers follow. High contrast adds a marked block to the user's `gtk.css`. The screen reader is
  Orca with the eSpeak NG voice. The login screen, the boot menu and the encryption question are not read aloud.
- **Encryption**: LUKS1 over the whole Btrfs partition, with `/boot` inside. Debian's signed GRUB opens it, so
  Secure Boot and restore points keep working. LUKS2 with Argon2 would resist guessing better, but this GRUB cannot open
  it. A second key lies in the encrypted system and its start image (root only), so there is one question, not two. Free space is reported to the SSD
  (`discard`), so someone with the disk could see how full it is, but not what is on it.

## Streaming and AI (0.7)

Both modes only start other programs; no Vortex process stays behind.

- `vortex_stream.py` writes an OBS profile and scene called "Vortex" once and starts OBS in
  `vortex-game.slice`, so recording is protected like the game. It never touches stream keys.
- `vortex_ai.py` runs one training at a time as the user unit `vortex-ai-job.service` in
  `vortex-training.slice`, inside `systemd-inhibit` so the PC stays awake. `vortex_boost.py` freezes
  that slice when a game starts and thaws it when the game ends, unless the user paused it. The slice has
  `CPUWeight=idle`: with a normal weight, video players lost most frames (see MEASUREMENT.md, 0.8.1).
- The Start menu asks before it opens a heavy program (`vortex_system.is_heavy`: menu category or name)
  while a training runs.
- PyTorch is not on the ISO. "Set up" installs it from pytorch.org into the user's own folder.
- `vortex_boost.recording_env` turns MangoHud's recording on for one game when asked.

## Mode Switcher (0.11)

`vortex_mode.py` switches, `vortex_mode_ui.py` is the window. Nothing of them stays in memory.

- **Gaming is kept on by GameMode itself.** `vortex-mode.service` runs `sleep infinity` and registers it with GameMode as if it
  were a game. So the same code turns everything on and off as for a real game, both can overlap, and if the sleeping
  program dies, GameMode notices within seconds and puts everything back.
- **Desktop effects have one owner at a time.** Whoever stopped them owes them back: Gaming Mode in
  `vortex-boost.json`, AI training in `vortex-mode.json`. A switch hands the debt over, so effects that were off
  before stay off.
- `vortex-tidy` ends GameMode when no app is open. It skips that while `vortex-mode.service` runs.
- Both files are in `/run/user`, so a restart clears them. At login `vortex-session` also ends a mode left from a
  session before.
- The window asks for the state once when it opens. It does not poll.

## Vortex Files and Vortex Island (GTK 4, by Dinuwan)

- `vortex_files` is the file manager with a Storage page. Delete moves files to the Trash and never deletes for good.
  Copying runs beside the window; closing the window lets a copy finish.
- `vortex_island` is a small pill at the top of the screen. Programs send it messages through a private socket
  in `/run/user`. No part of Vortex does that yet, so it shows only the time and is not started at login.
