# Vortex OS 0.2 · Low-RAM Foundation (Debian 13 live prototype)

This source kit builds an amd64 live ISO from Debian 13 (trixie). Its goal is
to leave almost all RAM to the game, on PCs from 2 GB legacy machines to
16 GB+ systems. It contains the two-mode Vortex Play launcher, a native game
(Neverball), Firefox ESR, VLC and OBS. The image has no disk installer. Keep
personal files off the test system. Local changes disappear after reboot.

The v0.1 source is kept unchanged as the first git commit and in
`E:\VortexOS`. See [CHANGELOG.md](CHANGELOG.md) for everything that changed.

## Targets versus measurements

No idle-RAM or FPS figure for a booted Vortex system has been measured yet.
Every number below is labelled:

- **Target**: an engineering goal, not a result.
- **Measured (Docker/Xvfb)**: measured during development in a Debian 13
  container with a virtual display. Real, but without GPU, sound or hardware.
- **To be measured**: needs a real PC or VirtualBox, using
  [docs/MEASUREMENT.md](docs/MEASUREMENT.md).

| Profile | Idle RAM target | Picked when |
|---|---|---|
| Ultra Lite | 200–250 MB | under 2.5 GiB RAM |
| Legacy | 250–300 MB | under 3.5 GiB, or no AVX, or no Vulkan |
| Low | 300–350 MB | under 6 GiB, or no AVX2 |
| Mid | 350–450 MB | under 12 GiB, no SSD or Vulkan unconfirmed |
| High | 450–600 MB | 12 GiB+, AVX2, Vulkan, SSD/NVMe |
| Laptop | 350–450 MB | Mid or High with a battery |

Profiles are internal. The only modes you choose are still Non-Stream and
Stream.

## What changed in 0.2

- **Desktop:** IceWM replaces Xfce. Measured (Docker/Xvfb, mean of 3 runs):
  IceWM 8.5 MiB, Fluxbox 9.2 MiB, Openbox + tint2 24.2 MiB, minimal Xfce
  149 MiB. IceWM has a taskbar, start menu and tray in one process. Settings
  tools open from the menu only when needed. Details and trade-offs:
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).
- **RAM tuning:** zram sized to about 100% of RAM (capped at 8 GiB, zstd);
  `vm.swappiness=180`, `vm.page-cluster=0`, `vm.watermark_scale_factor=125`;
  MGLRU on; zswap off; the journal kept in RAM and capped at 16 MiB.
- **Game protection:** games run in `vortex-game.slice` (`MemoryLow=65%`,
  double CPU share); browser, VLC and tools run in `vortex-background.slice`
  with `oom_score_adj` 900; earlyoom picks background apps first.
- **Gaming Mode:** automatic when a game starts from Vortex Play. Background
  apps get a fifth of their usual CPU share while the game runs; systemd
  restores it when the game exits. Nothing is frozen or killed.
- **Vortex Play:** shows your hardware profile in System check, can close
  itself while a game runs (it uses about 36 MiB, measured under Xvfb), and
  caches hardware detection safely.
- **On-demand services:** PipeWire starts on first sound; the network icon
  is skipped on Ultra Lite; Bluetooth runs only with an adapter; boot-time
  helpers that D-Bus can start later are disabled. Full audit:
  [docs/SERVICES.md](docs/SERVICES.md).
- **Firefox:** tab unloading, no telemetry or sponsored content, fewer
  processes under 6 GiB. Safe Browsing and site isolation stay on.
- **Offline-first:** no update timers, no connectivity checks, no metadata
  downloads. The ISO works with no network.
- **Drivers:** `--backports` build flag for a newer kernel and Mesa, a safe
  graphics boot entry, and the NVIDIA plan in [docs/DRIVERS.md](docs/DRIVERS.md).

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
sudo apt-get update
sudo apt-get install -y live-build debootstrap squashfs-tools xorriso isolinux syslinux-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools python3 python3-tk
cp -r "/mnt/e/OS Development/VortexOS" ~/VortexOS
cd ~/VortexOS
python3 -B -m unittest test_vortex test_vortex_hw test_vortex_measure test_config
sh build.sh --check
sudo sh build.sh --configure-only
sudo sh build.sh
sha256sum -c SHA256SUMS
cp Vortex-0.2-amd64.iso SHA256SUMS /mnt/e/
```

`sh build.sh --check` needs the `non-free-firmware` component in the WSL
Debian's apt sources (`Components: main non-free-firmware`).

For very new hardware, build with `sudo sh build.sh --backports` instead.

### Debian 13 VM

Same commands as above, without the `/mnt/e` copy steps. Revert the VM after
copying out the ISO.

The build writes `Vortex-0.2-amd64.iso` and `SHA256SUMS` next to `build.sh`.
Each run uses a fresh directory in `/var/tmp`. The checksum detects
accidental changes; it is not a publisher signature.

### What was validated without building

On 19 Dec 2026, in Debian 13 Docker containers:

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

The ISO itself has not been built or booted.

## Test in VirtualBox

1. New VM: Linux, Debian 64-bit, **2 CPU cores, 4096 MB RAM**, VMSVGA
   graphics with 128 MB video memory, no 3D acceleration, EFI off for the
   first test (then repeat with EFI on). Attach the ISO as an optical drive.
   No hard disk, no shared folders, network disconnected at first.
2. Boot **Live system**. The Vortex desktop (IceWM) should open with Vortex
   Play, without administrator rights. Also try the **fail-safe mode** entry
   (safe graphics, `nomodeset`) once.
3. In **Menu → Terminal (advanced)** check:
   `id` (no sudo or disk group), `systemctl --failed`,
   `systemctl is-active nftables earlyoom`,
   `cat /sys/kernel/mm/lru_gen/enabled` (should be `0x0007`),
   `zramctl`, `swapon --show`, `cat /proc/sys/vm/swappiness` (180),
   `systemctl --user is-active pipewire` (inactive until sound plays),
   `cat /sys/module/apparmor/parameters/enabled`.
4. **System check** in Vortex Play shows "Your PC: … profile". A 4 GB VM
   with 2 cores normally shows Low or Legacy (VirtualBox may hide AVX or
   Vulkan).
5. Start Neverball in Non-Stream. In a terminal:
   `systemctl --user show vortex-background.slice -p CPUWeight` shows 10
   while it runs and 50 after you quit. `gamemoded -s` shows GameMode active.
6. Select Stream and open OBS. Non-Stream must be refused until OBS is closed.
   Use a local test recording, no real stream keys.
7. Firefox: open `about:policies` (policies active) and
   `about:preferences#privacy` (Safe Browsing on). Check VLC, sound,
   Wi-Fi/network icon and input.
8. Measure idle RAM as below.

## Measure RAM (results are "to be measured")

Full protocol: [docs/MEASUREMENT.md](docs/MEASUREMENT.md). In short, on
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
python3 -B -m unittest test_vortex test_vortex_hw test_vortex_measure test_config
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
