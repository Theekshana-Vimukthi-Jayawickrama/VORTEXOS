# Vortex OS 0.1 · Debian live prototype

This source kit targets a temporary amd64 Xfce live session. It includes a two-mode launcher, a native game, Firefox ESR, VLC and OBS. The image has no disk installer. Keep personal files off the test system. Local changes disappear after reboot.

## Resource and hardware changes

This revision limits the configured ZRAM swap size to half of memory or 2 GiB, whichever is smaller. Verify with `swapon --show` after boot. Compression costs CPU time. Compare frame times with and without it on older processors. The launcher skips periodic RAM and OBS checks when hidden. System check reads local CPU, GPU driver, battery, swap and service information on demand. A running firewall service alone does not verify its rules.

MangoHud is optional and off by default. Temperature readings depend on driver and sensor support. The package list includes Bluetooth, controller rules, power management and graphics tools. Test actual devices before making compatibility claims.

Close games before using Export saves. Select only the save directory and a new ZIP on persistent storage. The export is unencrypted, skips symlinks and does not overwrite files. Inspect the ZIP before rebooting. A failed write may leave an incomplete archive. To restore, unpack to a separate folder, verify the files and copy the required saves back with the game closed.

For a virtual display smoke test install python3-tk, xvfb and xauth, then run `xvfb-run -a python3 -B smoke.py` as a standard user. This checks the UI with simulated OBS status. It does not launch games or record.

## Build in an isolated Debian 13 amd64 VM

Copy the source directory into a fresh VM with internet access, 25 GB free and a Linux filesystem. Use a separate VM for boot tests. These commands assume a standard Debian mirror with main and non-free-firmware enabled. The build uses root to construct a Linux filesystem and mount build directories. Do not run it on a production host.

```sh
sudo apt-get update
sudo apt-get install live-build debootstrap squashfs-tools xorriso isolinux syslinux-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools python3
python3 -B test_vortex.py
sh build.sh --check
sudo sh build.sh
sha256sum -c SHA256SUMS
```

The build writes Vortex-0.1-amd64.iso and SHA256SUMS beside the script. Each run uses a fresh directory in /var/tmp. Revert the disposable build VM after copying out the artifacts. The checksum checks for accidental changes and is not a publisher signature.

## Boot test

1. Attach the ISO as a virtual DVD in a fresh VM with 2 cores, 4 GB RAM, no host drives or shared folders and networking initially disconnected. Select Live. Verify Xfce opens Vortex Play without administrator privileges.
2. In a terminal check `id`, `systemctl is-active nftables`, `systemctl --failed` and `cat /sys/module/apparmor/parameters/enabled`. Confirm no sudo or disk group membership. Inspect the firewall rules from a trusted administrator environment before wider use.
3. Launch Neverball in Non-Stream. Check `gamemoded -s` while playing. Close the game. Select Stream and open OBS manually. Use a local test recording without real stream keys. Check that Non-Stream is blocked until OBS closes. Switching mode changes the next game launch. It does not reconfigure an existing game.
4. Check Firefox, VLC, audio and input. Test physical GPUs separately. Record idle MemAvailable, frame times, 1% lows and dropped recording frames on each hardware configuration. An old CPU or GPU may lack features needed by individual apps.

## Security and scope

The recipe requests Debian security updates at build time, locks the root password, omits the live sudo setup, and enables an inbound firewall with exceptions for replies, DHCP and ICMP. Outbound traffic is unrestricted. Some LAN discovery or hosting may require specific rules. Verify effective controls after boot. Rebuild regularly from updated Debian repositories. No persistent patch service is implemented.

The live desktop uses local autologin. Anyone with physical access can use the session. The launcher uses fixed executable paths without a shell and refuses to run as root. Its menu is not a system-wide application allowlist. Xfce can still launch other applications. OBS is optional in Stream mode. No processes are killed.

This milestone does not bundle Steam, Proton, proprietary NVIDIA drivers or anti-cheat modifications. No universal game support, minimum RAM figure or FPS target has been verified. A Windows-style panel layout and gaming software policy are still pending.
