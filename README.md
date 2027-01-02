# Vortex OS

A light gaming system for PCs, based on Debian 13. Try it from a USB stick,
then install it next to Windows or on its own disk. No Linux commands needed.

**Status: 0.11.1 test release.** Installing, dual boot, updates, restore points,
the desktop and Gaming Mode work in virtual machines (UEFI and BIOS). It has
**not yet been tested on real graphics cards**, and no game FPS has been
measured. Use a spare PC or a spare disk, and back up first.

![Vortex desktop with the Start menu open](docs/images/desktop.jpg)

## What you get

| | |
|---|---|
| Desktop | Start menu with search, taskbar, quick settings and notifications, Settings, Files, Task Manager, window snapping. Windows shortcuts work: Win, Win+E, Win+I, Win+A, Win+L, Win+arrows, Ctrl+Shift+Esc. |
| Red glass look | Own modern icons in one shape. Transparency, blur and animations on PCs with a real graphics driver; plain and fast on weak PCs; always off during games. |
| Games | One library for Steam, Epic, GOG, Lutris and your own Windows games: add a folder, a setup file or a program, and Games finds the DirectX version, the parts it needs and known anti-cheat. Runs with Proton or Wine. Four small games work offline. |
| Web and media | Firefox is included; Google Chrome installs from Software and updates with everything else. Video, music, pictures (also WebP and HEIC), ZIP/7z/RAR, a download manager and a calculator. |
| Any app | Software searches everything Debian offers, and Flathub if you want. Helpers that apps leave behind are stopped. [General use](docs/MODES.md#general-use) |
| Mode Switcher | Win+M: choose General use, Gaming, Gaming + Streaming or AI training. Everything is put back when you return. [Modes](docs/MODES.md#mode-switcher) |
| Gaming Mode | Turns on by itself with a game and undoes everything afterwards. [What it changes](docs/ARCHITECTURE.md#gaming-mode-for-every-game-05) |
| Streaming | Record or stream with OBS, set up for your PC. [More](docs/MODES.md) |
| AI | Train models with PyTorch; it pauses while you play. [More](docs/MODES.md#ai-training) |
| Graphics | AMD and Intel are ready at once. NVIDIA's own driver is one button in Drivers. |
| Safety | A restore point before every update and driver change. Broken desktop? Pick Vortex Recovery in the boot menu. |
| Backup | Copy your own files to a USB drive and bring them back. Deleted and changed files stay on the drive. [More](docs/INSTALL.md#backup) |
| Encryption | Optional when installing: the disk opens only with your passphrase. [Read this first](docs/INSTALL.md#encryption) |
| Accessibility | Bigger text, high contrast and a screen reader (Win+Alt+S), also on the USB stick. |
| Privacy | No telemetry, no adverts. Once a day it reads Debian's public list of security fixes to remind you; you can turn that off. |

## Get started

1. Write the ISO to a USB stick (8 GB or more) with
   [Rufus](https://rufus.ie) or [balenaEtcher](https://etcher.balena.io).
2. Start the PC from the stick (often F12, F10 or Esc at power-on).
3. Try the games, sound and Wi-Fi. Your PC is not changed. Open **Drivers** and press
   **Test this PC**: [what to check](docs/REAL-PC-TEST.md).
4. Open **Install Vortex OS**. Full steps, dual boot and undoing it:
   [docs/INSTALL.md](docs/INSTALL.md).

Needs a 64-bit PC, 2 GB of RAM and 25 GB of disk space; more for large games.

## Games: what to expect

- Most Windows games on Steam run through Proton. Look a game up on
  [ProtonDB](https://www.protondb.com) before you rely on it.
- **Some online games refuse to run on Linux** because of their anti-cheat, for
  example GTA Online, Call of Duty and Battlefield. Vortex does not bypass
  anti-cheat. [What works, what does not, and what we tested](docs/COMPATIBILITY.md)
- Vortex uses little memory itself, so more is left for the game. It cannot lower
  what a game needs, and we do not claim it is faster than Windows: nobody has
  measured that yet. You can, with [docs/BENCHMARK.md](docs/BENCHMARK.md).

## For developers

```sh
# Debian 13 VM, WSL2 or privileged container; never on Windows directly
sudo dpkg --add-architecture i386 && sudo apt-get update
sudo apt-get install live-build debootstrap squashfs-tools xorriso isolinux \
    syslinux-common grub-pc-bin grub-efi-amd64-bin mtools dosfstools librsvg2-bin
python3 -B -m unittest discover          # needs Linux; two tests skip on Windows
sudo VORTEX_CACHE=/var/cache/vortex sh build.sh
```

- [Architecture](docs/ARCHITECTURE.md) · [Services](docs/SERVICES.md) ·
  [Drivers](docs/DRIVERS.md) · [Gaming](docs/GAMING.md) ·
  [Compatibility](docs/COMPATIBILITY.md) ·
  [Modes](docs/MODES.md) · [Real-PC test](docs/REAL-PC-TEST.md) ·
  [Measurements](docs/MEASUREMENT.md) · [Changelog](CHANGELOG.md)
- [tools/vmtest](tools/vmtest/README.md): VM tests for installs, desktop and memory.
- Versions 0.2 to 0.4: [docs/HISTORY.md](docs/HISTORY.md).
