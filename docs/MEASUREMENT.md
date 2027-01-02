# Vortex OS measurements

Targets are not results. A number goes in the results tables below only after
it has been measured with this protocol, and the table says on what.

## 1. Idle RAM

Definition: `MemTotal - MemAvailable` from `/proc/meminfo`, read after five
minutes without keyboard or mouse input, on three fresh boots under identical
conditions.

Identical conditions means the same machine or VM settings, the same ISO
(check `SHA256SUMS`), the same boot entry, the network in the same state
(connected or not), no USB devices added or removed, and the launcher in its
default state after login.

Steps, for each of three boots:

1. Boot the ISO and wait for the desktop.
2. Plug in a USB stick for the results file, open **Menu → Terminal
   (advanced)** and run, with the path of the stick:

   ```sh
   vortex-measure idle --after 300 --label boot1 --out /media/user/STICK/idle.csv
   ```

3. Close the terminal. Do not touch the PC for six minutes. A systemd user
   timer takes the reading 300 s later. The reading includes the measuring
   tool itself; its own PSS is recorded in the `tool_pss_mib` column.
4. Also record, for reference: `free -m`, `zramctl`, and `systemd-cgtop -1`
   (process memory per cgroup). These need a terminal, so take them after the
   timed reading.
5. Reboot (fresh boot) and repeat with `--label boot2`, then `boot3`.

Then summarise:

```sh
vortex-measure summary /media/user/STICK/idle.csv
```

It prints the mean, minimum and maximum per profile, the number of distinct
boots (from the kernel boot ID), and the target for that profile. It warns if
there are fewer than three boots or a reading was taken less than 300 s after
boot.

## 2. Gaming benchmark

Use MangoHud logging. Same game, same level or replay, same settings and
resolution, same duration, three runs. Example for Neverball:

```sh
MANGOHUD_CONFIG=output_folder=/media/user/STICK,log_duration=120,autostart_log=10,fps,frametime,cpu_stats,ram,procmem \
  mangohud /usr/games/neverball
```

Then:

```sh
vortex-measure bench /media/user/STICK/neverball_*.csv
```

For each log it prints:

- average FPS (frames divided by total frame time);
- 1% low and 0.1% low FPS (1000 / 99th and 99.9th percentile frame time,
  nearest-rank);
- frame-time stability: median, 99th percentile, standard deviation and the
  p99/p50 ratio (1.0 is perfectly even);
- average CPU load, system RAM used (average and maximum) and the game's
  resident memory, if MangoHud logged them.

Compare with the same game on the same PC under another OS, and between
GAMING and GAME STREAMING mode. Record the driver and kernel from the log header.

## 3. VirtualBox reference setup

2 CPU cores, 4096 MB RAM, VMSVGA graphics with 128 MB video memory, no 3D
acceleration, ISO as optical drive, no shared folders, network initially
disconnected. VirtualBox numbers are useful for regressions between builds,
not as hardware results.

## 4. Vortex Glass UI benchmark

The glass UI is static fake glass (colour layering drawn once, no live
blur, no compositor, no animation, no redraw timers, no image assets).
Measure it against the previous launcher on the same machine/VM, same
profile, three runs each, and publish regressions too:

1. **Launcher PSS** after login with the launcher open and untouched for
   60 s (e.g. `smem` or `/proc/<pid>/smaps_rollup`).
2. **Idle RAM** with the section 1 protocol, launcher in its default state.
3. **Idle CPU** over the same idle window (percentage points, not percent).
4. **Process count** at idle: the UI must add no new processes.
5. **Game FPS** with the section 2 protocol, launcher closed during play
   as usual: average FPS and 1% low.

Acceptance criteria (targets, not results, until measured): launcher PSS
+5 MiB at most, idle RAM +10 MiB at most, idle CPU +0.1 percentage points
at most, 0 new processes, average FPS regression 1% at most, 1% low
regression 2% at most.

## Results

### How the v0.2 numbers were measured

The built ISO was booted in QEMU 10.0 with KVM inside a privileged Debian 13
Docker container on the development PC (Intel Core i5-10300H host). No host
disk, bootloader or Windows installation was touched: the ISO is a virtual
CD and the USB stick a 64 MiB image file. Harness: [`tools/vmtest/`](../tools/vmtest/).

- VM: 2 vCPUs (`-cpu host`), standard VGA (no 3D, so software rendering and
  "no Vulkan"), virtio network (NAT), Intel HDA sound, xHCI USB with a tablet
  and a USB stick, virtio-balloon for statistics only (never inflated).
- Each boot: default boot entry, no input after Enter at the boot menu.
  Desktop detected from screenshots; exactly 300 s later the guest kernel's
  `MemTotal` and `MemAvailable` were read through the balloon statistics. No
  login, terminal or extra process existed in the guest at that moment.
- Three fresh boots (new VM each time) per RAM size, run one after another.
- Diagnostics (processes, functional tests) ran only on the third boot,
  after its idle reading.

MiB = 1,048,576 bytes; MB = 1,000,000 bytes (targets are in MB).

### Idle RAM, final ISO (build 4), measured in VM

SHA-256 `4d80ff5870d474afec3f66e5d3ec34e96a9bf4faee747c4449574de2d08258f1`,
19 Dec 2026. Profile is what Vortex detected in this VM.

| VM RAM | Firmware | Profile (VM) | Boot 1 | Boot 2 | Boot 3 | Mean | Mean in MB | Target for that profile |
|---|---|---|---|---|---|---|---|---|
| 2 GB | BIOS | Ultra Lite | 182.1 MiB | 184.3 MiB | 188.3 MiB | **184.9 MiB** | 193.9 MB | 200–250 MB: **below** |
| 4 GB | BIOS | Legacy | 426.4 MiB | 424.6 MiB | 420.0 MiB | **423.7 MiB** | 444.2 MB | 250–300 MB: **above** |
| 8 GB | BIOS | Legacy | 473.8 MiB | 476.5 MiB | 469.5 MiB | **473.3 MiB** | 496.3 MB | 250–300 MB: **above** |
| 4 GB | UEFI | Legacy | 419.4 MiB | — | — | 419.4 MiB (1 boot) | 439.8 MB | 250–300 MB: above |

The 4 GB and 8 GB VMs are "Legacy" only because QEMU's display has no
Vulkan. On real hardware with Vulkan, a 4 GB PC would be Low (target
300–350 MB, still above) and an 8 GB PC Mid (target 350–450 MB, above by
about 46 MB).

Boot to desktop: 55–92 s at 2 and 4 GB, 68 s at 8 GB (BIOS); 116 s UEFI.

### What makes up idle RAM (measured, third boot)

Anonymous memory (all process heaps) was 75–79 MiB at every size. The
process list is the same at 2, 4 and 8 GB:

| Process | Memory |
|---|---|
| Xorg (software rendering in the VM) | 93–97 MiB RSS |
| Vortex Play window | 21–22 MiB PSS |
| NetworkManager | 18 MiB RSS |
| systemd (system) / systemd (user) | 13 / 11–12 MiB RSS |
| icewm | 6 MiB PSS (11 MiB RSS) |
| udevd, journald, logind, lightdm ×2, timesyncd | 7–10 MiB RSS each |
| dbus-daemon ×2, earlyoom, agetty | 1–4 MiB RSS each |

The rest is kernel memory and accounting that grows with RAM: free-memory
reserves and watermarks (subtracted from `MemAvailable`), slab (40–42 MiB)
and page tables. On 4 GB and 8 GB, transparent huge pages set
`min_free_kbytes` to 66 MiB, and the reserves derived from it are most of
the difference to 2 GB, where Vortex turns THP off.

### Optimisation history (measured in VM, mean idle RAM)

| Build | Change | 2 GB | 4 GB | 8 GB |
|---|---|---|---|---|
| test ISO (build 1 + user-setup) | first bootable desktop | 371.7 (1 boot) | 536.3 (1 boot) | 726.7 (1 boot) |
| build 3 | network icon on demand on low profiles, no tty autologin, kernel-default `watermark_scale_factor` | 316.4 | 419.3 | 461.7 |
| build 4 (final) | THP off and `min_free_kbytes` 8192 under 2.5 GiB | **184.9** | **423.7** | **473.3** |

All values in MiB. Builds 3 and 4 are means of three boots. Build 4 only
changes PCs under 2.5 GiB; its 4 GB and 8 GB values differ from build 3 by
+4 and +12 MiB, which is boot-to-boot and build-to-build variation.

Single-boot experiment (build 3, 2 GB, `transparent_hugepage=never` typed at
the boot menu): 174.9 MiB. The safe-graphics entry (`nomodeset`, build 3,
2 GB) reached the desktop; 293.3 MiB 60 s after it.

### Functional tests, final ISO, measured in VM

All passed at 2, 4 and 8 GB (BIOS) and at 4 GB (UEFI) unless noted.

| Area | Result |
|---|---|
| Boot | BIOS (ISOLINUX) and UEFI (GRUB via OVMF) both reach the desktop. Safe-graphics entry boots (build 3). Boot menus wait for Enter (no timeout). |
| Desktop | Automatic login to IceWM, Vortex Play opens, no failed system or user units. |
| Settings | swappiness 180, page-cluster 0, MGLRU `0x0007`, `min_ttl_ms` 1000, zswap off, zram = 100% of RAM (zstd), AppArmor on, nftables and earlyoom active, user has no sudo. |
| Profiles | Ultra Lite at 2 GB, Legacy at 4/8 GB (no Vulkan in VM). Low-memory Firefox policy active under 6 GiB, not at 8 GB. |
| Network | NetworkManager connected automatically; DNS, HTTPS to the internet and HTTP to the host worked. |
| Audio | PipeWire inactive at idle; first sound starts it, output ready after 1.3–3.5 s, a 1 s tone played without error, volume-key command worked. PipeWire + WirePlumber: about 19 MiB PSS once started. |
| USB | Stick detected (`sda`, vfat). As the normal user: mounted with `udisksctl` at `/media/user/VORTEXUSB`, file written and read back, `vortex-measure` CSV saved to it, unmounted (build 3). |
| Gaming Mode | Neverball started as `vortex-game-neverball.service` in `vortex-game.slice`; background CPU weight 50 → 10 while running → 50 after; `gamemoded` reported active; game OOM score 200. |
| App launching | Firefox, VLC and PCManFM started in `vortex-background.slice`. VLC and PCManFM had OOM score 900; Firefox's main process 0 (it resets its own score) and its content processes 133. Firefox's first window took about 45 s in the VM (software rendering, cold CD reads). |

Not tested: Wi-Fi, Bluetooth, real GPUs and Vulkan, HDD/SSD speed, laptops
and batteries, real audio output (the VM's sound card has no speaker), game
FPS and frame times, OBS recording, controllers, multiple monitors, Secure
Boot.

### Gaming

| Date | Build | Machine | Game / scene | Runs | Avg FPS | 1% low | 0.1% low | p99 frame time | CPU | RAM max |
|---|---|---|---|---|---|---|---|---|---|---|
| — | — | — | — | — | not measured | | | | | |

FPS was not measured: the VM has no GPU, so frame rates would describe
software rendering on the host CPU, not Vortex.

### Development measurements (Docker/Xvfb, not hardware)

| Date | What | Result |
|---|---|---|
| 19 Dec 2026 | Desktop session PSS, mean of 3 runs (ARCHITECTURE.md) | IceWM 8.5 MiB, Fluxbox 9.2 MiB, Openbox + tint2 24.2 MiB, Xfce minimal 149 MiB |
| 19 Dec 2026 | Vortex Play window, VmRSS | about 36 MiB |

## 0.3 live preview (20 Dec 2026)

The default live build used the existing Debian package cache with x86
multiarch enabled. The launcher, game guide and memory service were synced
from the final config before live-build copied includes into the chroot.
The relevant build log and raw measurements are in Builds/v0.3-preview.

| Boot | MemTotal MiB | MemAvailable MiB | Used MiB | Seconds after desktop |
|---|---:|---:|---:|---:|
| BIOS 4 GB | 3921.8 | 3699.3 | 222.5 | 303 |
| UEFI 8 GB | 7941.8 | 7644.4 | 297.4 | 303 |

One boot per setting with QEMU/KVM and two vCPUs. The 4 GB guest confirmed
THP was disabled. The previous 0.2 results are three-run means. Firmware,
packages and the kernel also differ, so this is not an isolated THP experiment.

The 4 GB guest started all four native games in the game slice. OpenTTD
reported no compatible GPU and disabled hardware acceleration. Wine 10
initialisation logged OLE/RPC messages but exited successfully. Both x86 and
x64 command probes passed. After prefix creation only 564 MiB remained on
the 2 GiB overlay. The 32-bit WineMine window appeared. Stopping the Wine
unit exceeded the original 25 s test timeout. The revised test asks Wine
to close its test window first and allows more time for service shutdown.

No commercial game, store account, real GPU or physical installation has
been tested. Real GPU DXVK and FPS validation remains outstanding.
The 8 GB BIOS follow-up (games8.json) launched both 64-bit and 32-bit WineMine in the protected game slice. Both exited after a normal close request. This short-idle run is excluded from RAM comparisons.

## 0.5 release (23 Dec 2026)

`Vortex-0.5-amd64.iso`, 2.0 GB, SHA-256
`840b226e1229b00ab51ff2b0aa5e605ee9597e385aad1af23c344d113fb4595f`.
All results are from QEMU/KVM virtual machines without a real graphics card.

### Boot and install

| Test | Result |
|---|---|
| USB boot menu starts by itself: BIOS, UEFI, UEFI with Secure Boot | desktop on all three |
| Install, erase disk, Secure Boot on | boots from its own disk, Secure Boot active, no failed services |
| Install next to Windows, UEFI (test disk with NTFS and a stand-in boot loader) | boots, Windows in the menu, all 301 Windows files and its boot loader unchanged (SHA-256) |
| Install, erase disk, BIOS | boots, no failed services. Run on the development image just before release |
| New account | administrator, in the `gamemode` group; installer and live parts removed |
| Files in the ISO compared with the source commit | 107 files, 0 differences |

### Idle memory

`tools/vmtest/idle.py`: three fresh boots each, no input, read 390 s after power-on
from outside the VM. MiB used (`MemTotal - MemAvailable`), **with the Welcome window
open**, 2 virtual processors.

| VM memory | From USB: boot 1 / 2 / 3 | Mean | Installed: boot 1 / 2 / 3 | Mean |
|---|---|---|---|---|
| 2 GB | 244.5 / 243.3 / 244.8 | **244** | 249.3 / 252.7 / 253.2 | **252** |
| 4 GB | 278.4 / 278.7 / 279.7 | **279** | 288.8 / 289.3 / 288.9 | **289** |
| 8 GB | 347.1 / 353.9 / 348.8 | **350** | 361.2 / 355.1 / 357.8 | **358** |

Welcome opens only at the first start. One reading of the plain installed desktop
(4 GB, soon after start) was 266 MiB. Version 0.2 used 185, 424 and 473 MiB on 2, 4
and 8 GB: 0.5 uses less on 4 and 8 GB and more on 2 GB. A real graphics driver and
the glass effects need extra memory that a VM cannot show. Windows was not measured.

### Desktop, on an installed system

Run on a development install updated with the release code, except the 64-bit DXVK
test, which ran on the release ISO.

| Test | Result |
|---|---|
| Updates: check, install 4 security updates | works, restore point made first |
| Start an older restore point from the boot menu and keep it | system file back, personal file kept |
| Software: install and remove GParted | works |
| Drivers: install the backports kernel (7.3.4) | works, boots, old kernel kept in the menu |
| Steam | starts to its own installer question; not taken further |
| Gaming Mode with Neverball | effects, notifications, background priority and screen timeout change and come back |
| Direct3D 11 test program through DXVK, 32-bit and 64-bit | right pixel, on software Vulkan |
| NVIDIA driver 550.163.01 | installs and its modules build; never loaded, no card present |

### Not tested

Real PCs, real graphics cards, glass effects on a GPU, game FPS, GTA V or any other
bought game, Proton, comparison with Windows, input latency, Wi-Fi, Bluetooth,
suspend, processor speed switching, Heroic and the other Flatpak apps.

## 0.6 release (23 Dec 2026)

Virtual machine, 2 processors, 4 GB of memory, no graphics card. These numbers say nothing about
game speed on a real PC.

| What | 0.5 | 0.6 |
|---|---|---|
| IceWM wakeups with an empty desktop | 62 per second | 1 per second |
| IceWM processor use with an empty desktop | about 1.3% of one processor | 0.15% |
| Driver check during start, fast disk | 254 ms | 60 ms |
| Driver check during start, slow disk | 5.6 and 6.0 s | 0.1 s |
| **Whole start, fast disk** | 4.5 s | 4.7 s, no real difference |
| **Whole start, slow disk** | 45.7 and 46.6 s | 47.0 and 46.4 s, no real difference |

*Correction (27 Dec 2026):* the slow disk was meant to act like an old hard drive with 130 reads per
second and 110 MB/s. A wrong setting counted each large read as many small ones, so it managed only
about 8 MB/s, slower than real hard drives. The comparison between 0.5 and 0.6 was equal for both; the
seconds themselves are too high. See 0.7 below for corrected ones. The driver check ran next to other services that take longer, so the whole start did not get shorter.

**Memory for a game.** With a program holding 2.3 GB in the background, Gaming Mode raised free memory
from 533 to 2,357 MB in 2.2 seconds. The test data compresses easily; real programs give less. With
Firefox and four tabs open 3 GB were still free, so nothing was compressed, as intended.

**Idle memory did not change.** 0.5 and 0.6 ran side by side, installed on disk, with the Welcome window
already seen, 390 seconds after power-on, two starts each:

| PC memory | 0.5 | 0.6 |
|---|---|---|
| 2 GB | 187.5 and 187.4 MiB | 187.7 and 187.3 MiB |
| 4 GB | 223.8 and 223.3 MiB | 221.6 and 221.8 MiB |
| 8 GB | 298.0 and 298.3 MiB | 291.6 and 294.9 MiB |

The higher numbers in the 0.5 section were taken with the Welcome window open.

**ISO check.** `Vortex-0.6-amd64.iso`, SHA-256
`174d39b351177ac870c0ee984ced86a0d5f09efb12abb7cbdbac8705f001a805`: starts with BIOS, UEFI and Secure
Boot; installed on an empty BIOS disk and, with Secure Boot, next to a stand-in Windows disk, whose
files and boot loader were unchanged afterwards; both installations started without a failed service
and played an included game from the Games window. Not tested: real PCs, graphics cards, Wi-Fi,
Bluetooth, commercial games.

## 0.7 (27 Dec 2026)

**Start time: no proven improvement.** An installed 0.6 and the same system with all start-up changes
tried for 0.7, started in turn. Virtual machine with 4 processors, 3 GB of memory and no graphics card;
the time counts from the kernel's start until the desktop is complete.

| Disk | 0.6, seconds | All changes, seconds |
|---|---|---|
| Hard-drive speed (130 reads per second, 110 MB/s) | 22.2, 22.7, 23.0, 24.4, 26.2, 36.2 | 21.1, 22.0, 22.7, 22.9, 24.8, 24.8 |
| Fast, without reading ahead | 7.3, 7.7, 8.9, 11.2, 13.2 | 5.8, 8.0, 10.4, 14.2, 15.5 |

The PC that ran the tests was busy with other programs, so equal starts differed by up to three times.
Counts that do not depend on this: 259 MB instead of 297 MB is read during a start, but in about 3,090
separate reads instead of 2,850. On a hard drive the number of reads decides, so nothing was won there.

Kept, because they are simple and do less work: the smaller boot file (60 to 42 MB), no C compiler and
no Flatpak at login, and the graphics driver's name remembered between logins. This final set was not
timed on its own. Left out: reading files ahead, turning off AppArmor profiles without rules, login
before the network.

**Idle memory is the same as in 0.6**, measured the same way: 187.1 MiB with 2 GB, 221.0 and 222.1 MiB
with 4 GB. At 4 GB, all programs together use about 150 MB, and 87 MB of
that is the display server with software graphics, which PCs with a graphics driver do not load.
What is left is mostly the Linux kernel. Hiding it with other settings would not give games more memory.

**Streaming Mode.** In the virtual machine, Record made a 720p video with picture that plays; the processor
encoder managed 20 to 24 of 30 FPS there while other work ran. Not tested: NVENC, VA-API, a real stream.

**AI Mode.** PyTorch 2.16 for the processor was downloaded and installed (1.3 GB). The sample trained, saved
and loaded a model. Starting a program with Gaming Mode froze the training within a second and it
continued afterwards. Not tested: CUDA, ROCm.

**Recording game speed.** Neverball was recorded with Left Shift + F2. A tap of 0.1 to 0.4 seconds starts it;
holding the keys for longer than half a second ends the recording again.

**Release check.** `Vortex-0.7-amd64.iso`, 2,020,474,880 bytes, SHA-256
`eef7d55c20c24f0c18e97531c8550519ee1b3e1c1caa1aa08cef34a4994e15e4`. The first packing of this system had
two login scripts without permission to run. The ISO was packed again with only those two permissions
changed: all 101,593 files were compared and have the same contents.

| Check, in virtual machines | ISO | Result |
|---|---|---|
| Start from the ISO: BIOS, UEFI, Secure Boot | final | Welcome window in all three |
| Install on an empty BIOS disk | final | 11 minutes; no failed services, also after a restart |
| AI training on that system | final | set up in 3 minutes; paused during Neverball, then finished |
| Install next to a stand-in for Windows, Secure Boot on | first packing | 15 minutes; both in the start menu, all Windows files and its boot loader unchanged |
| Record from the Streaming and AI window during a game | first packing | recording ran; OBS showed 7 of 30 FPS, because processor and graphics are shared in a VM without a graphics card |
| Idle memory (above) | first packing | |

Not tested: any real PC, graphics card, Wi-Fi, Bluetooth, commercial game, or speed against Windows.
Steps for that: [REAL-PC-TEST.md](REAL-PC-TEST.md). Known and harmless: Flatpak's folder is listed twice
in the environment of background services.

## 0.8 (28 Dec 2026)

**Cost of the red glass look.** 0.7's windows without the icon index against 0.8's with it. Installed system in a virtual
machine, 4 GB of memory, no graphics card, no blur. Each window was opened four to six times; medians. Memory
is PSS of the window's process, processor time counts its first 2.2 seconds.

| Window | Memory 0.7 | Memory 0.8 | Processor 0.7 | Processor 0.8 |
|---|---|---|---|---|
| Start menu | 74.4 MB | 52.4 MB | 0.68 s | 0.39 s |
| Games | 76.2 MB | 55.2 MB | 1.42 s | 0.40 s |
| Settings | 76.7 MB | 56.8 MB | 0.71 s | 0.83 s |

The new look alone costs about 1 MB per window (Start menu, both without the index: 74.4 and 75.6 MB); the
index of all icons saves more than 20 MB. The PC was also building the ISO during the Games and Settings
runs, so those processor times are rough; the memory figures do not depend on that. The taskbar program
uses about 1.5 MB more (6.2 to 7.7 MB).

Blur was only looked at with software graphics, where the taskbar's picture did not refresh. Vortex never
turns it on there; on a real graphics card it is untested.

**Release check.** `Vortex-0.8-amd64.iso`, 2,020,474,880 bytes, SHA-256
`0d7eeff45ed60d8a2c055e3be510a0d22c1974f64f393ac2502a3bbb1e357cbc`. After the build only the colours of the two
start menus were changed on the ISO; the packed system is the one that was tested. All 292 checksums on it match.

| Check, in virtual machines | Result |
|---|---|
| Files compared with the source | 211 files, 0 differences |
| Start from the ISO: BIOS, UEFI, Secure Boot | Welcome window in all three |
| Install next to a stand-in for Windows, Secure Boot on (before the menu colours) | 11 minutes; no failed services after two starts; all Windows files and its boot loader unchanged |
| Memory of windows on that system | Start menu 49.8 MB, Games 51.4 MB |
| Continue playing | starts the game; Gaming Mode on, and off again after it |

Not tested again for 0.8: installing on an empty disk, Streaming and AI (their code did not change). Not tested
at all: real PCs, graphics cards and real blur.

## 0.8.1 (29 Dec 2026)

**Everyday apps in each mode.** A 720p film with 30 frames per second in VLC for 10 seconds, then in Firefox for
12 seconds. Installed system in a virtual machine without a graphics card, so the processor also draws the picture
and the game, and trains; a real graphics card takes much of that work away. This PC was also running another
program, so the settings for training were measured four to six times in changing order; the range is given.

| While this runs | VLC: frames lost of about 300 | Firefox: seconds played of 12 |
|---|---|---|
| Nothing else, 3 cores | 17 to 22 | 11.8 to 12 |
| AI training, 0.8 (weight 150), 4 runs | 185 to 225 | 5.1 to 6.9 |
| AI training, weight 20, 4 runs | 15 to 61 | 12 |
| AI training, 0.8.1 (idle), 6 runs | 4 to 48 | 12 |
| A game (Neverball), 4 cores, once | 47 | 12, but more than half of the frames dropped |
| A game, 3 cores, once | 192 | 6.4 |
| A game and an OBS recording, 4 cores, once | 182 | 4.4 |

- The last of the six runs used 0.8.1's files after a restart: 26 frames lost.
- Left out: one run at weight 150 in which PyTorch was still loading, and runs in which a forgotten OBS recording
  was still active or two tests overlapped.
- Training without video is as fast as before: 713 to 861 steps per 100 seconds, against 746 to 894. While both
  videos play it is about half as fast: 234 to 299 against 468 to 495.
- Sound lost at most one buffer in every run.
- During a game, video loses frames on purpose: the game gets the processor first. Not tested: a real
  graphics card, streaming to a website, and training on a graphics card.

**The question before heavy programs**, tried with a stand-in for a video editor: Cancel, Open anyway and Pause
training and open do what they say; VLC opens without a question; a game still pauses and continues the training.

**Release check.** `Vortex-0.8.1-amd64.iso`, 2,020,474,880 bytes, SHA-256
`74e886c7f39723a91734474e9e993a67561a72b0aa264cbe80cee9af5e24376a`. It is 0.8's system with the changed files,
packed again: of 163,471 paths, only the 19 intended ones differ. All 292 checksums on it match. In virtual
machines it starts with BIOS, UEFI and Secure Boot, and installs next to a stand-in for Windows with Secure Boot
on (12 minutes; no failed services after the first start, Windows files and boot loader unchanged).

## 0.8.2 (29 Dec 2026)

**Where memory went after login.** Installed 0.8.1 in a virtual machine (3 cores, 3 GB). At rest 19 processes run
and nothing of Vortex stays open. But the first Vortex window started seven more programs that never ended: GTK's
application class asks for the desktop portal, whose camera part starts PipeWire and WirePlumber. Vortex's windows
now use GLib's plain application class instead.

Old and new files on the same system, in turn. PSS of all the user's programs, before and one second after:

| Start menu opened and closed, 3 runs each | 0.8.1 | 0.8.2 |
|---|---|---|
| Stays in memory | 47, 47, 47 MB | 3, 3, 3 MB |
| Programs left running | 7 | 1 (gvfsd) |
| Processor time, whole PC, first 5 seconds | 1.57, 1.80, 1.16 s | 0.59, 0.55, 0.99 s |

| Window open and untouched, 2 runs each | 0.8.1 | 0.8.2 |
|---|---|---|
| Streaming and AI, share of one core | 1.7, 1.3 % | 0.4, 0.5 % |
| Task Manager, share of one core | 3.3, 1.8 % | 1.1, 0.7 % |

- After a restart, all eleven windows were opened one after another: only gvfsd stayed. Quick settings also
  starts the sound system and notifications, because it shows them.
- The saving ends when an app that needs these services runs, such as a browser, a game with sound or an app from
  Flatpak: they start as before. Memory right after login is unchanged, because nothing was open then.
- Checked again: second click, Escape, reuse of an open window, training display, the question before heavy
  programs and the password window.

**ISO 0.8.2** (2,020,474,880 bytes, SHA-256 `b3ea68efcb6e028d9e81cc2723a3f184b176a7359c410255f98bcbaff9a77781`),
checked on 30 Dec 2026 in virtual machines:

- All 292 checksums inside are right. Compared with 0.8.1, only the 11 intended files differ.
- It starts to the desktop with BIOS, UEFI and UEFI with Secure Boot.
- Installed next to a stand-in Windows partition in 5 min 49 s. The installed system starts with Secure Boot,
  no service failed, and the Windows files and boot loader are unchanged.
- After five windows were opened and closed there, only gvfsd stayed.
- Not tested: a real PC, a real graphics card, a real Windows installation.

## 0.9 (30 Dec 2026)

Installed 0.8.2 with the new files, virtual machine with 3 cores and 3 GB, no graphics card. PSS of all the user's
programs (the graphics server is not included):

| Step | Memory | Still running besides the desktop |
|---|---|---|
| VLC and the text editor open | 164 MB | both, and 11 helpers |
| VLC closed, editor open, after 18 s | 103 MB | the editor and its helpers: untouched |
| Both closed, after 3 s | 72 MB | 11 helpers. Up to 0.8.2 it stayed like this |
| After 18 s | **17 MB** | nothing |
| A game (Neverball) open, Gaming Mode on | 174 MB | |
| Game closed, after 24 s | **17 MB** | nothing |

One run each; the exact figure depends on the apps. With only a few helpers the saving is smaller.

- Sound started again by itself after the clean-up. A running background job prevented the clean-up.
- Search in Debian's list: 0.9 to 1.2 s, without the network. Flathub: about 2 s, 50 KB. Flathub's complete offline
  list would have needed 115 MB and 25 s, so Vortex does not use it.
- Lists of available packages: 211 MB before, 148 MB without source code.
- Installed through the window with the password, opened from the Start menu and removed: Mines (Debian). Installed
  with the same helper and opened: OpenTTD (Flathub). Refused as intended: sddm, fluxbox, xfce4, lxqt, openbox,
  mariadb-server.
- Not every app was tried. An app that is listed can still have faults of its own.

**ISO 0.9** (2,020,474,880 bytes, SHA-256 `406603aec238d118b18a84101494e8d0467fef1b587b720c26d63c4c5ce7be57`), checked
on 30 Dec 2026 in virtual machines:

- All 292 checksums inside are right. Compared with 0.8.2, 4 intended files are new and 20 differ.
- It starts to the desktop with BIOS, UEFI and UEFI with Secure Boot.
- Installed next to a stand-in Windows partition in 6 min 10 s. The installed system starts with Secure Boot, no
  service failed, and the Windows files and boot loader are unchanged.
- There, the first search asked for the password, downloaded Debian's list (148 MB on the disk) and found the app.
  After all windows were closed, the user's programs used 17 MB.
- Not tested: a real PC, a real graphics card, a real Windows installation, Bluetooth devices, phones over USB.

## 0.10 (2 Jan 2027)

Virtual machine with 3 cores and 3 GB, no graphics card. One run each unless stated.

**Update reminder**
- Debian's list of security fixes is 332 KB; if it has not changed, only a few bytes are read. On the test PC it found a real
  waiting fix (the kernel) and showed one message. A second run on the same day stops before it uses the network (unit test).

**Backup**, with two virtual USB drives (FAT32 and ext4)
- First run, change and delete files, second run, restore: the older versions were in `older`, missing files came back
  identical, and a newer file on the PC was not touched.
- A file name that FAT32 cannot store was named in the message; everything else was copied.
- Found by testing with the mouse and fixed: that message said "Is the drive still connected?", and after a backup the
  window went back to the first drive in the list.
- Not tested: a real USB drive, a drive pulled out while copying, exFAT and NTFS drives, very large collections.

**Accessibility**
- Text at 150 and 200%, and high contrast, in the Start menu, Settings, Software, Backup and the text editor. All of it still fits on a
  1280×800 screen.
- Screen reader: its log shows it spoke the buttons and lists of Settings, the Start menu's search field and typed
  letters. While on it uses about 65 MB (Orca 46, speech 17, connection 2). Turned off, nothing of it was left after 7 s.
- Not tested: how it sounds (the virtual machine has no speakers), braille displays, the installer with the screen reader.

**Encryption**
- Empty disk, UEFI with Secure Boot: installed in 5 min 27 s from a quickly packed test ISO. One passphrase
  at start (after the fix below), no service failed, the key file and start image are unreadable for normal users, free space is reported to the disk.
- From Enter to the boot menu it took between about 10 and 31 seconds (two starts timed). The boot loader does
  this work without the processor's fast instructions.
- A wrong passphrase opens nothing. A restore point started from the boot menu.
- Found by testing and fixed: the system asked for the passphrase a second time, without showing the question.
- Not tested: the effect on game loading times, other keyboards, a real PC.

**The ISO** (2 047 148 032 bytes, 1.9 GiB; 27 MB more than 0.9; SHA-256
`a1586792ecc03739c3a4d00b8c778b823fbec2c62569f768356114c37e42fc24`)
- All 292 checksums inside are right. Compared with 0.9, only the intended files and 33 new packages differ.
- Starts to the desktop with BIOS, UEFI and UEFI with Secure Boot.
- Installed next to a stand-in for Windows (Secure Boot on, 6 min 3 s on a busy PC): the boot menu lists both, all 301
  files on the Windows partition and its boot file are bit for bit the same as before. No service failed at the first start.
- With all windows closed the installed system used 209 MB and no swap, and no Vortex program was running. The screen
  reader's services were off and the daily check was scheduled.
- Encrypted installation on a BIOS machine with an empty disk (7 min 15 s on a busy PC): the passphrase is asked once, the
  desktop appears, no service failed, and nothing had to be corrected by hand.
- The live system also starts to its desktop in VirtualBox 7.2 on Windows (UEFI, 2 cores, 3 GB).

## 0.11 Mode Switcher (2 Jan 2027)

Virtual machine with 3 cores and 2.5 GB, no graphics card. Each case once, on the installed system with the new files.

- Checked after every switch: effects, notifications, screen blanking, priority of background apps, and GameMode. General,
  Gaming and AI training in changing order: each time everything was as it should be, and back to normal at the end.
- A game still running when General use is chosen: Gaming Mode stayed on and ended with the game.
- The sleeping program killed: Gaming Mode had ended by itself when checked 7 seconds later, and the effects were back.
- A stand-in for a training: paused in Gaming, running again after it. The window asks first.
- Gaming + Streaming opened OBS with the Vortex scene. Nothing was streamed or recorded.
- New login while a mode was chosen: General use. Text at 200% with high contrast fits on 1280×800.
- Keeping Gaming on costs about 6 MB (GameMode 4, sleeping program 2).
- Effects needed a test switch, because Vortex does not use them without a graphics card.
- Not tested: a real graphics card, laptop battery life, full processor speed (a virtual machine has no such control), a
  real training while switching.

### Installed from the 0.11 ISO, and the fix in 0.11.1

- The 0.11 ISO started with BIOS, UEFI and Secure Boot. Installed next to a Windows stand-in with Secure Boot: all
  Windows files and its starter were identical afterwards. No service failed.
- Found there: Win+M opened the Start menu instead of the Mode Switcher. Win alone opens the Start menu, and the slower of
  the two windows won.
- With the fix, in the same installation: Win+M, Win+A and Win opened the right window 8 out of 8 times, three of them with
  empty caches. Then Gaming, AI training and General use by keyboard: every setting was right.
- The finished 0.11.1 ISO: 292 checksums right, and it reached the desktop with BIOS, Secure Boot and UEFI. It was not
  installed again; it differs from 0.11 only in this fix and the version number.

## Vortex Files and Vortex Island on the test branch (2 Jan 2027)

Virtual machine, 3 cores, 2.5 GB, no graphics card, each value measured once. Memory used at rest after login:

| | Memory |
|---|---|
| 0.11.1 alone | 199 MB |
| with both apps, Island started at login and light effects on | 272 MB |
| with both apps, neither running (as set on this branch) | 196 MB |

- Window open: Vortex Files 165 MB, PCManFM 26 MB (PSS, same system).
- Island at rest: no measurable processor use. Expanded with music playing: 58% of one core, because the processor draws it here.
- Tried by mouse: copy, delete, restore, and copying 15 001 files while changing folders. All files arrived.
- Not tested: a real graphics card, USB sticks, network shares, high contrast and 200% text in the new windows, and an ISO.
