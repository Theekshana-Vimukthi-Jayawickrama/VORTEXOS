# Vortex OS drivers and kernels

## Default: Debian 13 stable

The default ISO uses Debian 13 (trixie) stable with its security updates:
Linux 6.12 LTS and Mesa 25.0 at the time of writing. This is the most tested
combination and the right choice for old and mid-range hardware.

Included open drivers and firmware:

- Mesa: `libgl1-mesa-dri` (OpenGL), `mesa-vulkan-drivers` (RADV for AMD,
  ANV/HASVK for Intel, NVK for recent NVIDIA, lavapipe software fallback).
- Kernel drivers: amdgpu/radeon, i915/xe, nouveau.
- Firmware: `firmware-amd-graphics`, `firmware-intel-graphics`,
  `firmware-iwlwifi`, `firmware-realtek` from `non-free-firmware` (Debian's
  redistributable firmware section).
- Xorg: `xserver-xorg` pulls in the modesetting, vesa and fbdev drivers, so
  very old GPUs still get a picture.

## Optional: backports kernel and Mesa for new hardware

```sh
sudo sh build.sh --backports
```

This adds the `trixie-backports` archive and pins only the kernel, firmware,
Mesa, libdrm and LLVM packages to it (`config/archives/vortex-backports.pref.chroot`,
priority 990). Everything else stays on stable.

Checked on 19 Dec 2026 in a Debian 13 container: backports offered
`linux-image-amd64` 7.3.4-1~bpo13+1 and `mesa-vulkan-drivers`
26.1.6-1~bpo13+1 (stable: 6.12.117 and 25.0.7). Versions change over time.

Use it for hardware newer than the stable kernel: very recent Intel and AMD
CPUs and GPUs, Wi-Fi 7 cards. Backports get security fixes less
predictably than stable, so the default ISO does not use it.

## The Drivers window

Start → Drivers lists the parts of the PC as Working, Basic driver, Can be turned
on, Needs a download or No driver found, and offers one button for the fix.
Nothing is downloaded or changed before you agree. Every change makes a restore
point first, so a driver that breaks the screen can be undone from the boot menu.

## NVIDIA

| GPU generation | What to use |
|---|---|
| GeForce 8000 to GTX 700 (Tesla, Fermi, Kepler) | Nouveau, included. NVIDIA no longer supports its own drivers for these. |
| GTX 900, 10, 16 series, RTX 20, 30, 40 | **Install NVIDIA driver** in Drivers: Debian 13's 550 branch. |
| RTX 50 series | Newer than Debian 13's driver. Nouveau only for now. |

The button asks Debian's `nvidia-detect` which driver fits, then installs the
driver, its Vulkan part, the 32-bit libraries Steam and older games need, the
NVENC video encoder and the control panel. The kernel module is built on the PC.
On laptops with two graphics chips, games started from Vortex use the NVIDIA one.

**Secure Boot must be off** for NVIDIA's driver: the module built on your PC is not
signed by a key the firmware knows. The button checks this and says so.

Checked so far: driver 550.163.01 installs and its modules build against the
release kernel in a Debian 13 test tree, with the 64-bit and 32-bit Vulkan files in
place. It has **not run on a real NVIDIA card yet**.

## Safe graphics boot entry

The USB boot menu has a second entry, **Start Vortex OS (safe graphics)**. It boots with `nomodeset`: the kernel GPU drivers do not
take over the display, and Xorg falls back to the firmware framebuffer
(`fbdev`/`vesa` or `simpledrm`). Use it when the normal entry shows a black
screen. Games will be slow in this mode; it is for recovery and for
checking hardware.

## Vulkan detection

`vortex_hw.py` runs `vulkaninfo --summary` once and caches the result. A
GPU that only has the lavapipe software device counts as "no Vulkan", which
puts the PC in the Legacy profile (no DXVK for Windows games).
