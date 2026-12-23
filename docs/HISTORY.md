# Notes from versions 0.2 to 0.4

The README of these versions, kept for reference. See the current
[README](../README.md) first.

# Vortex OS 0.3 · Gaming preview

Debian 13 amd64 with IceWM. The default ISO is a temporary live session.
Back up saves to a different drive before restarting. The existing 0.2
ISO is unchanged and includes only Neverball.

## Preview verification

The 1,890,271,232-byte live image has SHA-256
`be6935dab1a7df11d872af1612007ea1cbb7b1da70c1a07b0cf995e2bb6005c0`.
QEMU/KVM reached the desktop in BIOS and UEFI modes. After 303 seconds at
idle the 4 GB BIOS guest used 222.5 MiB and the 8 GB UEFI guest used
297.4 MiB. Each is one run. These figures are not FPS results.

## Play

- **Offline** — pick Neverball, Neverputt, Chromium B.S.U. or OpenTTD.
  GAMING requests GameMode for native games. GAME STREAMING enables OBS.
- **Windows** — choose Wine, then a trusted x86 or x64 game EXE or setup
  program. Keep the game's directory intact. Wine is not a sandbox.
  Software can access personal files and mounted drives. Do not run unknown files.
  Test Wine without a download using Game tools → Test Wine and one of the
  packaged 32-bit or 64-bit Winemine executables.
- **Storage** — the first Wine start creates a large prefix. On a low-RAM PC
  select Game tools → Choose Wine storage on a trusted Linux drive with enough
  room for the prefix and game. Select that same parent folder after every boot.
  FAT and exFAT lack the necessary Unix permissions and symlinks. Find installed
  programs with Open Wine C: drive, then select the EXE in Vortex Play.
- **Graphics** — try Wine's default renderer first. If the GPU and driver
  support Vulkan, try Game tools → Install DXVK for Direct3D 8–11. Uninstall
  DXVK in the same menu to undo it. Changes affect all games in that prefix.
  A Vulkan detection result does not guarantee the required features.
- **Libraries** — Minigalaxy handles GOG sign-in and downloads on demand.
  The Stores menu detects standard system installations of Steam and Heroic.
  The ISO does not ship Steam, Proton, Heroic or any purchased games.
- **Compatibility** — Game tools → My compatibility log keeps local test
  results in vortex-games.sqlite3 in a folder you choose. Use a trusted USB
  drive to keep them. No compatibility data is uploaded. It starts empty.
  Release year alone does not predict whether a game runs. DRM, anti-cheat,
  launchers, CPU instructions, graphics features and available RAM all matter.
- **Saves** — close the game, export the save folder to a new ZIP on USB.
  Restore saves extracts into a new Restored saves folder without overwriting
  existing files. Copy the files into the game's save location. Restore accepts
  up to 10,000 entries and 512 MiB uncompressed.
- **Languages** — Language switches main launcher controls. Some menus, dialogs
  and system reports remain in English. Game guide opens offline instructions
  in English, Sinhala and Tamil.

## Vortex Glass UI

The launcher uses Vortex Glass: dark blue glass-style panels and rounded
buttons with thin silver-blue borders, a soft top-edge highlight and a mint
illuminated border on the active mode (GAMING or GAME STREAMING). It is
static fake glass, drawn once in code (`vortex_ui.py`): no live blur, no
compositor, no animations, no redraw timers and no image assets, so it
costs no background CPU and adds no processes on low-end PCs. If Canvas
drawing fails, solid-colour buttons with the same palette are used. The
offline game guide uses matching static glass CSS. Benchmark procedure and
acceptance limits: [docs/MEASUREMENT.md](MEASUREMENT.md).

## Build options

The default command below produces a live-only image. The experimental
`sudo sh build.sh --installer` option selects Debian's live installer and
writes a separate `Vortex-0.3-installer-amd64.iso` and `SHA256SUMS.installer`.
Only config generation has been checked. Test with a blank virtual disk
before considering physical installation. The live defaults disable scheduled
updates. Installed-system security updates and recovery still need validation.

## Previous milestone · 0.2

The v0.1 source is kept unchanged as the first git commit and in
`E:\VortexOS`. See [CHANGELOG.md](../CHANGELOG.md) for everything that changed.

## 0.2 targets versus measurements

The ISO has been built and booted in virtual machines (QEMU/KVM, BIOS and
UEFI) and its idle RAM measured at 2, 4 and 8 GB, three boots each. No
real-hardware idle RAM and no game FPS have been measured. Every number is
labelled:

- **Target**: an engineering goal, not a result.
- **Measured (Docker/Xvfb)**: measured during development in a Debian 13
  container with a virtual display. Real, but without GPU, sound or hardware.
- **Measured (VM)**: the built ISO booted in QEMU/KVM with virtual hardware.
- **To be measured**: needs a real PC, using
  [docs/MEASUREMENT.md](MEASUREMENT.md).

### Measured idle RAM (final ISO, VM, mean of 3 boots)

`MemTotal - MemAvailable`, 300 s after the desktop appeared, no input.

| VM RAM | Profile detected in the VM | Idle RAM | Target |
|---|---|---|---|
| 2 GB | Ultra Lite | **184.9 MiB (194 MB)** | 200–250 MB: below |
| 4 GB | Legacy (VM has no Vulkan) | **423.7 MiB (444 MB)** | 250–300 MB: above |
| 8 GB | Legacy (VM has no Vulkan) | **473.3 MiB (496 MB)** | 250–300 MB: above |

UEFI at 4 GB: 419.4 MiB (1 boot). Details, the process breakdown and every
functional test: [docs/MEASUREMENT.md](MEASUREMENT.md).

| Profile | Idle RAM target | Picked when |
|---|---|---|
| Ultra Lite | 200–250 MB | under 2.5 GiB RAM |
| Legacy | 250–300 MB | under 3.5 GiB, or no AVX, or no Vulkan |
| Low | 300–350 MB | under 6 GiB, or no AVX2 |
| Mid | 350–450 MB | under 12 GiB, no SSD or Vulkan unconfirmed |
| High | 450–600 MB | 12 GiB+, AVX2, Vulkan, SSD/NVMe |
| Laptop | 350–450 MB | Mid or High with a battery |

Profiles are internal. The only modes you choose are GAMING and
GAME STREAMING.

## What changed in 0.2

- **Desktop:** IceWM replaces Xfce. Measured (Docker/Xvfb, mean of 3 runs):
  IceWM 8.5 MiB, Fluxbox 9.2 MiB, Openbox + tint2 24.2 MiB, minimal Xfce
  149 MiB. IceWM has a taskbar, start menu and tray in one process. Settings
  tools open from the menu only when needed. Details and trade-offs:
  [docs/ARCHITECTURE.md](ARCHITECTURE.md).
- **RAM tuning:** zram sized to about 100% of RAM (capped at 8 GiB, zstd);
  `vm.swappiness=180`, `vm.page-cluster=0`, `vm.watermark_boost_factor=0`;
  MGLRU on; zswap off; the journal kept in RAM and capped at 16 MiB.
  (`vm.watermark_scale_factor=125` was tried and removed: measured, it held
  back about 3.75% of RAM.)
- **Game protection:** games run in `vortex-game.slice` (`MemoryLow=65%`,
  double CPU share); browser, VLC and tools run in `vortex-background.slice`
  with `oom_score_adj` 900; earlyoom picks background apps first.
- **Gaming Mode:** automatic when a game starts from Vortex Play. Background
  apps get a fifth of their usual CPU share while the game runs; systemd
  restores it when the game exits. Nothing is frozen or killed.
- **Vortex Play:** shows your hardware profile in System check, can close
  itself while a game runs (it uses about 36 MiB, measured under Xvfb), and
  caches hardware detection safely.
- **On-demand services:** PipeWire starts on first sound (Vortex Play waits
  for it before starting a game); the network icon starts at login only on
  Mid, High and Laptop ("Wi-Fi & network" in Vortex Play starts it
  elsewhere); Bluetooth runs only with an adapter; USB mounting (udisks2) and
  boot-time helpers start through D-Bus when needed; no automatic shell login
  on the text consoles. Full audit: [docs/SERVICES.md](SERVICES.md).
- **Ultra Lite (under 2.5 GiB):** transparent huge pages off and a smaller
  kernel free-memory reserve. Measured: 316 → 185 MiB idle at 2 GB.
- **Firefox:** tab unloading, no telemetry or sponsored content, fewer
  processes under 6 GiB. Safe Browsing and site isolation stay on.
- **Offline-first:** no update timers, no connectivity checks, no metadata
  downloads. The ISO works with no network.
- **Drivers:** `--backports` build flag for a newer kernel and Mesa, a safe
  graphics boot entry, and the NVIDIA plan in [docs/DRIVERS.md](DRIVERS.md).

## Build

The build needs root, internet and a Linux filesystem. **Do not run it on
Windows directly.** Use WSL2 with Debian 13 or a disposable Debian 13 VM with
25 GB free.

### WSL2 (Debian 13)

From PowerShell, install a Debian distribution if you do not have one, then
open it:

```powershell
wsl --install -d Debian
```

```powershell
wsl -d Debian
```

Inside Debian, check it is version 13 (`cat /etc/debian_version` shows 13.x)
and copy the kit to the Linux filesystem. Building on `/mnt/e` is slow and
loses Linux permissions.

```sh
sudo dpkg --add-architecture i386
sudo apt-get update
sudo apt-get install -y live-build debootstrap squashfs-tools xorriso isolinux syslinux-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools python3 python3-tk
cp -r "/mnt/e/OS Development/VortexOS" ~/VortexOS
cd ~/VortexOS
python3 -B -m unittest discover
sh build.sh --check
sudo sh build.sh --configure-only
sudo sh build.sh
sha256sum -c SHA256SUMS
cp Vortex-0.3-amd64.iso SHA256SUMS /mnt/e/
```

`sh build.sh --check` needs the `non-free-firmware` component in the WSL
Debian's apt sources (`Components: main non-free-firmware`).

For very new hardware, build with `sudo sh build.sh --backports` instead.

### Debian 13 VM

Same commands as above, without the `/mnt/e` copy steps. Revert the VM after
copying out the ISO.

The build writes `Vortex-0.3-amd64.iso` and `SHA256SUMS` next to `build.sh`.
Each run uses a fresh directory in `/var/tmp`. The checksum detects
accidental changes; it is not a publisher signature.

### How v0.2 was built and tested

The final ISO was built on 19 Dec 2026 with `build.sh` in a privileged
Debian 13 Docker container (isolated; no host disk or bootloader touched),
then booted in QEMU/KVM inside the same container with the harness in
[`tools/vmtest/`](../tools/vmtest/). Booting it found and fixed four problems
(see CHANGELOG). The checks below were done before the first build:

- `sh build.sh --check` passed (all packages resolve).
- `sh build.sh --configure-only` and `--backports --configure-only` produced
  live-build configs with trixie, amd64, `--apt-recommends false`, minbase,
  the safe-graphics entry and the backports pin.
- `systemd-analyze verify` accepted the slices and the Firefox service.
- In a container booted with systemd 257, a test game started through the
  real launcher code: the background slice went from CPU weight 50 to 10 and
  back to 50 when it exited; `memory.low` was set on every level from
  `user.slice` to `vortex-game.slice`; a background app ran with
  `oom_score_adj` 900; a timed `vortex-measure` reading ran from a user timer.
- All unit tests and the Xvfb UI smoke test passed.

The final ISO (`Vortex-0.2-amd64.iso`, 1,289,322,496 bytes) has SHA-256
`4d80ff5870d474afec3f66e5d3ec34e96a9bf4faee747c4449574de2d08258f1`.

To speed up rebuilds, set `VORTEX_CACHE` to a directory that keeps the
downloaded packages: `sudo VORTEX_CACHE=/var/cache/vortex sh build.sh`.

## Test in VirtualBox

1. New VM: Linux, Debian 64-bit, **2 CPU cores, 4096 MB RAM**, VMSVGA
   graphics with 128 MB video memory, no 3D acceleration, EFI off for the
   first test (then repeat with EFI on). Attach the ISO as an optical drive.
   No hard disk, no shared folders, network disconnected at first.
2. Boot **Live system**. The Vortex desktop (IceWM) should open with Vortex
   Play, without administrator rights. Also try the **fail-safe mode** entry
   (safe graphics, `nomodeset`) once.
3. The boot menu waits for Enter (it has no timeout).
   In **Menu → Terminal (advanced)** check:
   `id` (no sudo or disk group), `systemctl --failed`,
   `systemctl is-active nftables earlyoom`,
   `cat /sys/kernel/mm/lru_gen/enabled` (should be `0x0007`),
   `zramctl`, `swapon --show`, `cat /proc/sys/vm/swappiness` (180),
   `systemctl --user is-active pipewire` (inactive until sound plays),
   `cat /sys/module/apparmor/parameters/enabled`.
4. **System check** in Vortex Play shows "Your PC: … profile". A 4 GB VM
   with 2 cores normally shows Low or Legacy (VirtualBox may hide AVX or
   Vulkan).
5. Start Neverball in GAMING. In a terminal:
   `systemctl --user show vortex-background.slice -p CPUWeight` shows 10
   while it runs and 50 after you quit. `gamemoded -s` shows GameMode active.
6. Select GAME STREAMING and open OBS. GAMING must be refused until OBS is closed.
   Use a local test recording, no real stream keys.
7. Firefox: open `about:policies` (policies active) and
   `about:preferences#privacy` (Safe Browsing on). Check VLC, sound,
   Wi-Fi/network icon and input.
8. Measure idle RAM as below.

## Measure RAM on your own PC (real-hardware results are "to be measured")

Full protocol: [docs/MEASUREMENT.md](MEASUREMENT.md). In short, on
**three fresh boots** under identical conditions:

```sh
vortex-measure idle --after 300 --label boot1 --out /media/user/STICK/idle.csv
```

Close the terminal and do not touch the PC for six minutes. The tool records
`MemTotal - MemAvailable` with the profile, kernel and boot ID. Afterwards,
for reference:

```sh
free -m
grep -E 'MemTotal|MemAvailable|Shmem|Swap' /proc/meminfo
systemd-cgtop -1 --order=memory
zramctl
```

After three boots: `vortex-measure summary /media/user/STICK/idle.csv`.
Gaming benchmarks (FPS, 1% and 0.1% lows, frame-time stability, CPU and RAM)
use MangoHud logs and `vortex-measure bench`; see the protocol. Report every
figure as measured on a named machine, never as a general result.

## Tests

```sh
python3 -B -m unittest discover
xvfb-run -a python3 -B smoke.py
```

The smoke test needs `python3-tk`, `xvfb` and `xauth`, runs as a standard
user and does not launch games. `sh tools/compare-desktops.sh` repeats the
desktop memory comparison (needs the four desktops installed).

## Saves

Close games before using Export saves. Select only the save directory and a
new ZIP on persistent storage. The export is unencrypted, skips symlinks and
does not overwrite files. Inspect the ZIP before rebooting. To restore,
unpack to a separate folder, check the files and copy the saves back with the
game closed.

## Security and scope

The recipe uses Debian security updates at build time, locks the root
password, omits the live sudo setup and enables an inbound firewall with
exceptions for replies, DHCP and ICMP. Outbound traffic is unrestricted.
AppArmor is on. The launcher refuses to run as root, uses fixed executable
paths without a shell and kills no processes; menu and key commands also use
fixed paths. Its menu is not a system-wide allowlist.

The live desktop logs in automatically. Anyone with physical access can use
the session.

This milestone does not include Steam, Proton, proprietary NVIDIA drivers or
anti-cheat changes. No universal game support, minimum RAM figure or FPS
target has been verified.
