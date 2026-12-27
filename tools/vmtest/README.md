# Vortex VM test harness (development only, not in the ISO)

Boots a built ISO in QEMU/KVM, measures idle RAM without touching the guest,
and runs functional checks inside it. Used for the v0.2 results in
[docs/MEASUREMENT.md](../../docs/MEASUREMENT.md).

Run it in a privileged Debian 13 container (or a Linux host) with
`qemu-system-x86`, `ovmf`, `python3` and `dosfstools`, and `/dev/kvm`
available. It never touches host disks: the ISO is a virtual CD and the
USB stick is a 64 MiB image file.

| File | Purpose |
|---|---|
| `vmrun.py` | One boot: BIOS or UEFI, RAM size, optional boot entry or kernel options. Presses Enter at the boot menu, detects the desktop from screenshots (Vortex background colour), waits exactly 300 s with no input, then reads `MemTotal` and `MemAvailable` from the guest kernel through virtio-balloon statistics. With `--diag` it then opens a terminal, types one line and runs `guest_diag.py` in the guest. |
| `guest_diag.py` | Runs in the guest as the live user: process list with RSS/PSS, cgroup and OOM score; settings; network, audio, USB, Gaming Mode and app launch tests. Posts JSON back to the host. Runs after the idle reading, so it does not affect it. |
| `run_matrix.sh` | N fresh boots per RAM size, diagnostics on the last boot. |
| `top.py`, `func.py` | Print the process table and functional results from a `diag.json`. |
| `ppm2png.py` | Converts QEMU screenshots. |
| `vm.py`, `session.py` | Keep a VM running and drive it with a root shell, mouse, keyboard and screenshots. |
| `boot_iso.py` | Boots a finished ISO by its own menu on BIOS, UEFI and Secure Boot at once. |
| `install.py` | Clicks through the real installer and leaves a disk ready to boot. On a busy computer, set `VM_SLOW=3` for longer waits. |
| `make_windows_disk.sh` | Makes a small disk that looks like a Windows PC, for dual-boot tests. |
| `d3d9probe.c`, `d3d10probe.c`, `d3d11probe.c`, `d3d12probe.c` | Tiny Windows programs: draw one colour, read it back, exit 0 if it is right. |
| `launcher.c` | Windows program that starts a second one and exits, like a game launcher. |
| `btrfs_recovery.py` | Tests restore points on a real Btrfs loop disk. |

Example (in the container, with the ISO at `/work/b3.iso`):

```sh
mkdir -p /work/vm /work/results && cp tools/vmtest/* /work/vm/
truncate -s 64M /work/vm/usb.img && mkfs.vfat -n VORTEXUSB /work/vm/usb.img
sh /work/vm/run_matrix.sh /work/b3.iso final 3 "2048 4096 8192"
python3 /work/vm/vmrun.py --iso /work/b3.iso --mem 4096 --firmware uefi --label uefi --idle 300
```

Limits: QEMU's standard VGA has no 3D, so Xorg and games use software
rendering (llvmpipe) and the profile detects "no Vulkan". The guest CPU is
the host CPU (`-cpu host`). Results describe this virtual machine, not real
hardware.

## Gaming preview

Pass --diag --script /work/vm/guest_games.py to vmrun.py in a disposable
guest. It starts the four offline games one at a time, captures screens
and stops each test unit. Wine probes use its packaged utilities only.
These probes do not test purchased games, FPS or real GPU acceleration.
