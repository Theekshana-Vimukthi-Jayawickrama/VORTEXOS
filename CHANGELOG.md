# Changelog

## 0.2 "Low-RAM Foundation" (19 Dec 2026, not yet built or booted)

Goal: leave almost all RAM to the game on 2 GB to 16 GB+ PCs. Idle-RAM
targets per profile: Ultra Lite 200–250 MB, Legacy 250–300 MB, Low
300–350 MB, Mid 350–450 MB, High 450–600 MB. These are targets; nothing has
been measured on a booted system yet.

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
- Tests grew from 9 to 74: profile detection and cache safety, slice and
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
