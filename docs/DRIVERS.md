# Vortex OS v0.2 drivers and kernels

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

## NVIDIA

| GPU generation | Driver | v0.2 status |
|---|---|---|
| GeForce 8000 to GTX 700 (Tesla, Fermi, Kepler) | Nouveau (open, in the kernel) | Included. Proprietary 340/390/470 drivers are no longer supported by NVIDIA. |
| GTX 900 and 10-series (Maxwell, Pascal), Volta | Proprietary **580** branch | Not in the ISO. Planned optional step. NVIDIA dropped these GPUs from the 590+ drivers. Nouveau works but is slow because these cards cannot be reclocked. |
| GTX 16-series and RTX (Turing and newer) | Current proprietary driver, or Nouveau + NVK (Mesa) | Nouveau/NVK included. Proprietary driver: planned optional step. |

Proprietary NVIDIA drivers stay out of the default ISO because they are
non-free, must be built for each kernel (DKMS), and a wrong branch can leave
a black screen. Planned for a later version:

1. Detect the PCI ID and map it to a driver branch (580 for Maxwell/Pascal/
   Volta, current for Turing+).
2. Install `nvidia-driver` from Debian non-free (or backports for newer
   branches) only after the user agrees, on an installed system.
3. Keep Nouveau as the fallback and the safe-graphics entry as recovery.

## Safe graphics boot entry

The boot menu has a second entry, labelled by live-build as **"fail-safe
mode"**. In Vortex it boots with `nomodeset`: the kernel GPU drivers do not
take over the display, and Xorg falls back to the firmware framebuffer
(`fbdev`/`vesa` or `simpledrm`). Use it when the normal entry shows a black
screen. Games will be slow in this mode; it is for recovery and for
checking hardware.

## Vulkan detection

`vortex_hw.py` runs `vulkaninfo --summary` once and caches the result. A
GPU that only has the lavapipe software device counts as "no Vulkan", which
puts the PC in the Legacy profile (no DXVK for Windows games).
