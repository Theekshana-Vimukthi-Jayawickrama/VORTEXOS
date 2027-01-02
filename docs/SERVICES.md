# Vortex OS v0.2 service and startup audit

## How this list was made

On 19 Dec 2026 every package in `packages.list` was installed without
Recommends into a clean Debian 13 container (776 packages; the kernel and
live-boot were left out because a container does not boot). The
service commands from the `build.sh` hook were then applied, and
`systemctl list-unit-files --state=enabled` was read before and after.

This shows what is *enabled*. The built ISO was then booted in QEMU/KVM and
the running services were read inside it; see "Measured in the booted ISO"
below. The real build writes the same lists into
the image at `/usr/share/doc/vortex/` (`enabled-system-units.txt`,
`enabled-user-units.txt`, `xdg-autostart.txt`, `packages-by-size.txt`) and
prints them in the build log, so every ISO can be checked.

## System services

| Unit | Before | After | Runs at idle? | Why |
|---|---|---|---|---|
| `NetworkManager.service` | enabled | enabled | yes | networking (Wi-Fi, Ethernet, DHCP) |
| `NetworkManager-dispatcher.service` | enabled | enabled | no | D-Bus alias; starts only when a connection changes |
| `NetworkManager-wait-online.service` | enabled | **disabled** | — | only delays boot; nothing in the image needs "network online" |
| `lightdm.service` | enabled | enabled | yes | display manager and Xorg |
| `earlyoom.service` | enabled | enabled | yes | out-of-memory protection (`earlyoom` file) |
| `systemd-timesyncd.service` | enabled | enabled | yes | clock sync when online; HTTPS fails with a wrong clock, common on old PCs with flat CMOS batteries |
| `bluetooth.service` | enabled | enabled | only with an adapter | `ConditionPathIsDirectory=/sys/class/bluetooth`; started by `bluetooth.target` when the kernel sees an adapter |
| `blueman-mechanism.service` | enabled | **disabled** | no | Python root helper; D-Bus starts it when the Bluetooth manager needs it |
| `nftables.service` | — | **enabled** | no (oneshot) | loads the firewall, then exits |
| `vortex-firefox-lowram.service` | — | **enabled** | no (oneshot) | under 6 GiB only: copies `policies-lowram.json` over `policies.json`, then exits |
| `vortex-ultralite-memory.service` | — | **enabled** | no (oneshot) | under 2.5 GiB only: transparent huge pages off, `min_free_kbytes` 8192 |
| `udisks2.service` | enabled | **disabled** | no | USB mounting for the file manager; D-Bus starts it when needed |
| `apparmor.service` | enabled | enabled | no (oneshot) | loads AppArmor profiles |
| `live-config.service` | enabled | enabled | no (oneshot) | live user, autologin, hostname |
| `systemd-pstore.service` | enabled | enabled | no (oneshot) | saves kernel crash records if any |
| `getty@.service` | enabled | enabled | one getty on tty1 | text-console login prompt for recovery. live-config's automatic login on the consoles is off (`live-config.nottyautologin`), which removed a `login` and a shell (about 7 MiB) |
| `remote-fs.target` | enabled | enabled | no | target, no process |

Always running from the base system (static units): systemd, journald
(capped at 16 MiB in RAM by journald `50-vortex.conf`), udevd, logind,
dbus-daemon.

### Masked by Vortex (offline-first, live system)

| Unit | Why |
|---|---|
| `apt-daily.timer`, `apt-daily-upgrade.timer` | no background package downloads |
| `man-db.timer` | rebuilds man page cache; no man pages needed at runtime |
| `e2scrub_all.timer`, `e2scrub_reap.service` | ext4 LVM checks; no LVM on a live system |
| `fstrim.timer` | TRIM of mounted disks; a live system does not write to them |
| `dpkg-db-backup.timer` | daily dpkg database backup; pointless on read-only media |
| `logrotate.timer` | the journal is in RAM and capped; no log files to rotate |

Already masked by Debian (sysv stubs): `cryptdisks`, `cryptdisks-early`,
`hwclock`, `x11-common`.

### Started on demand only (D-Bus activation)

`polkitd`, `upower`, `udisks2`, `wpa_supplicant` (when NetworkManager sees a
Wi-Fi device), `org.freedesktop.hostname1` / `locale1` / `timedate1`,
`nm-priv-helper`, `blueman-mechanism`. None ran at idle in the VM.

## User services (per login)

| Unit | Before | After | Runs at idle? | Why |
|---|---|---|---|---|
| `pipewire.service`, `pipewire-pulse.service` | enabled (start at login) | **disabled** | no | started by their sockets on first sound |
| `pipewire.socket`, `pipewire-pulse.socket` | enabled | enabled | socket only | socket activation: PipeWire starts when a program plays or records |
| `wireplumber.service` | enabled | enabled | with PipeWire | `WantedBy=pipewire.service`, so it starts together with PipeWire, not at login |
| `filter-chain.service` | enabled | **disabled** | — | runs an extra PipeWire instance for user-configured audio filters; none are configured |
| `mpris-proxy.service` | enabled | **disabled** | — | forwards Bluetooth headset media buttons; can be started by the user |
| `obex.service` | enabled | enabled | no | D-Bus alias only (Bluetooth file transfer), starts on request |
| `gpg-agent*.socket`, `dirmngr.socket`, `keyboxd.socket` | enabled | enabled | socket only | from GnuPG (needed by apt's signature checks); daemons start only if used |

Also present: `vortex.slice`, `vortex-game.slice`, `vortex-background.slice`
(slices have no processes of their own).

## Startup applications

IceWM does **not** read `/etc/xdg/autostart`. These files are installed by
packages and are ignored:

| File | Package | Replacement in Vortex |
|---|---|---|
| `nm-applet.desktop` | network-manager-applet | started by `vortex --session` on Mid, High and Laptop only (it measured 61 MiB PSS); others use "Wi-Fi & network" in Vortex Play or Menu → Settings → Network icon |
| `blueman.desktop` | blueman | Menu → Settings → Bluetooth (on demand) |
| `lxpolkit.desktop` | lxpolkit | not started; NetworkManager allows the active local session without a password prompt |

What does start at login, from `/etc/X11/icewm/startup`:

1. `xsetroot` sets the background colour and exits;
2. `vortex-session` applies the user's settings and exits. It starts picom on
   PCs with a real GPU (without one only if effects are set to On),
   `lxpolkit` on installed systems (the password window),
   and Welcome in the live session or on the first login.

`icewm-session` itself runs with `--nobg --notray`, so no wallpaper process.
The session file is `/usr/share/xsessions/vortex.desktop` and LightDM uses it
via `/etc/lightdm/lightdm.conf.d/50-vortex.conf`.

## Measured in the booted ISO (QEMU/KVM, 19 Dec 2026)

Running system services after five idle minutes (same at 2, 4 and 8 GB):
dbus, earlyoom, getty@tty1, lightdm, NetworkManager, systemd-journald,
systemd-logind, systemd-timesyncd, systemd-udevd, user@1000. No failed units.
Running user services: only the session D-Bus (PipeWire starts on first
sound). `bluetooth` was inactive because the VM has no Bluetooth adapter.

Found and fixed by booting the ISO:

| Problem | Cause | Fix |
|---|---|---|
| LightDM showed a login screen; no live user | live-config only recommends `user-setup`, and the image installs no recommends | `user-setup` added to `packages.list` |
| USB stick detected but could not be mounted without root | no `udisks2` | `gvfs` added (pulls `udisks2`); `udisks2.service` disabled at boot, D-Bus starts it |
| `login` + shell running on tty1 | live-config autologin on text consoles | `live-config.nottyautologin` boot option |
| `polkitd` running at idle | started by `nm-applet` | `nm-applet` on demand on low profiles |

## Package findings

- Without an explicit polkit agent, apt satisfies `nm-applet`'s
  `polkit-1-auth-agent` dependency with `ukui-polkit`, which pulls in Qt5 and
  OpenCV. Naming `lxpolkit` in `packages.list` removes 70 packages
  (712 → 642 in an `apt-get -s` simulation).
- `blueman` requires `bluez-obexd`, which links Evolution Data Server
  libraries. Only libraries and on-demand D-Bus services are installed; no
  Evolution process runs.
- OBS Studio brings Qt6. It is only loaded while OBS runs.
- GTK3 apps can start the accessibility bus (`at-spi-bus-launcher`) when they
  open. It is left enabled for accessibility.

## Image files and what they change

| File | Role |
|---|---|
| `90-vortex-zram.conf` | swap and reclaim tuning for zram |
| `vortex-mglru.conf` | MGLRU on, `min_ttl_ms=1000` |
| `vortex.slice`, `vortex-game.slice`, `vortex-background.slice` | user slices for games and background apps |
| `50-vortex.conf` (user.slice.d, user-.slice.d, user@.service.d) | parent memory protection |
| `50-vortex.conf` (journald.conf.d) | journal in RAM, capped |
| `50-vortex.conf` (lightdm.conf.d) | Vortex session |
| `earlyoom` | earlyoom options |
| `policies.json`, `policies-lowram.json`, `vortex-firefox-lowram.service` | Firefox |
| `vortex-ultralite-memory.service` | THP off and smaller `min_free_kbytes` under 2.5 GiB |
| `50-vortex-offline.conf` | no NetworkManager connectivity checks |
| `vlcrc` | no VLC metadata downloads or first-run prompt |
| `preferences`, `menu`, `toolbar`, `keys`, `startup`, `vortex.desktop` | IceWM desktop |

## 0.3 memory experiment

The oneshot vortex-compact-memory.service disables transparent huge pages on machines with 2.5 to under 9 GiB of visible RAM. It leaves min_free_kbytes untouched. Append vortex.keep_thp to the kernel command line to compare with the original behaviour. Game performance on actual hardware remains unmeasured.

## 0.4 driver manager

vortex-drivers.service runs vortex-probe once before the display manager.
org.vortex.probe.policy permits the active local session to request that
same fixed offline operation. No arguments, package actions or network access
are delegated to this launcher. vortex-drivers.desktop opens the unprivileged
Drivers window. nvidia.sources and backports.sources are explicit opt-in APT source
lists for the corresponding administrator operations.

## 0.5 image files

| File | Role |
|---|---|
| `vortex-install`, `vortex-screenshot` | start the installer; Print key |
| `vortex-install.desktop`, `vortex-settings.desktop`, `vortex-tasks.desktop`, `vortex-software.desktop`, `vortex-updates.desktop`, `vortex-recovery.desktop`, `vortex-welcome.desktop` | Start menu entries |
| `theme.txt`, `background.png` | boot menu look |
| `vortex-nvidia.conf` | tear-free output with NVIDIA's own driver |
| `vortex-netboost`, `org.vortex.admin.policy` | Wi-Fi power saving during games; administrator actions |

Removed by the installer on a real disk: live-boot, live-config, Calamares and
the live polkit rule. Turned back on: `fstrim.timer`, `dpkg-db-backup.timer`,
`logrotate.timer`.

## 0.6 image files

| File | Role |
|---|---|
| `vortex-boot-drivers` | runs at every start in place of the Python probe; calls it only when a device has no driver |
| `70-vortex-ntsync.rules` | lets games use the kernel's `ntsync` device where the kernel has it |
| `google-chrome.sources`, `google-linux.asc` | Google's signed package source; copied into place only when the user installs Chrome |
| `mimeapps.list` | which app opens which file on a new account |
| `vortex-exe.desktop` | a double-clicked Windows program opens in Games |
| `vortex-browser` | taskbar button for the user's default browser, in the background slice |
| `ristretto.xml`, `galculator.conf` | picture viewer without a thumbnail service; readable calculator colours |

## 0.8 look

| File | Why |
|---|---|
| `/usr/share/icons/Vortex/` | icons, made by `tools/make-icons.py`; its `icon-theme.cache` and Papirus's are made in the image |
| `50-vortex.conf`, `themes/Vortex/gtk-3.0/gtk.css` | login screen with the desktop's picture and colours |

## 0.7 image files

| File | Role |
|---|---|
| `vortex-small` | initramfs hook: leaves out network and server drivers that a start from disk never uses (60 to 42 MB) |
| `60-flatpak`, `60-flatpak-system-only`, `flatpak-env.sh` | the two fixed Flatpak folders, without starting Flatpak at every login |
| `vortex-training.slice` | AI Mode's programs; only gets processor time that nothing else wants, frozen while a game runs |
| `vortex-tidy.service`, `vortex-tidy` | runs once, 15 seconds after an app, a game or a Vortex window closed; stops leftover helpers (portals, gvfs, dconf, sound, password window) if no other program is open |
| `vortex-modes.desktop` | Start menu entry for the Mode Switcher |

The image build also removes one `xrdb` file that started the C compiler at each login.

## 0.10 image files

| File | Role |
|---|---|
| `vortex-updates.timer`, `vortex-updates.service` | update reminder: starts a few minutes after login and every six hours, reads Debian's list of security fixes at most once a day and ends. Not on the live system, during games or on metered connections |
| `vortex-screen-reader.service`, `vortex-a11y-bus.service` | the screen reader and its connection to programs; started only by the user |
| `35vortex-text` | login script: loads the chosen text size. One file check when the size is normal |
| `vortex-backup.desktop` | Start menu entry |

Debian starts the accessibility bus for every window once `at-spi2-core` is
installed. Vortex masks `at-spi-dbus-bus.service`, turns off
`speech-dispatcher.socket` and removes `90qt-a11y`, so none of it runs until the
screen reader is turned on. `cryptsetup` does nothing on an unencrypted disk.

## 0.11 image files

| File | Why |
|---|---|
| `vortex-mode.service` | keeps Gaming Mode on while Gaming is chosen in the Mode Switcher. Never starts by itself |

## Vortex Files + Island image files (local integration)

| File | Role |
|---|---|
| `vortex-files`, `vortex-island` | launchers for the GTK 4 apps in `/usr/local/lib/vortex/vortex_files` and `vortex_island` |
| `vortex-files.desktop`, `vortex-island.desktop`, `vortex-storage.desktop` | Start menu entries; Files is the default for folders, PCManFM stays installed as classic fallback |
| `picom-software.conf` | light effects without a graphics card, only if effects are set to On |

Vortex Island does not start at login: it needs about 73 MB and no program reports to it yet. Settings > Appearance starts and stops it.
