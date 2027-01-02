#!/bin/sh
# Runs inside the image while it is built (live-build chroot hook).
set -eu
passwd -l root
for app in /usr/bin/pkexec /usr/sbin/modprobe /usr/local/lib/vortex/vortex-probe /usr/bin/obs /usr/games/neverball /usr/games/neverputt /usr/games/openttd /usr/games/chromium-bsu /usr/bin/wine /usr/games/gamemoderun /usr/bin/vlc \
        /usr/bin/firefox-esr /usr/bin/icewm-session /usr/bin/earlyoom /usr/bin/nm-applet \
        /usr/bin/systemd-run /usr/bin/systemctl /usr/bin/choom /usr/bin/wpctl \
        /usr/bin/pcmanfm /usr/bin/xsetroot /usr/bin/vulkaninfo /usr/bin/xterm \
        /usr/bin/calamares /usr/bin/picom /usr/bin/dunst /usr/bin/feh /usr/bin/scrot /usr/sbin/grub-install \
        /usr/bin/ristretto /usr/bin/galculator /usr/bin/uget-gtk /usr/bin/jstest-gtk /usr/bin/unrar \
        /usr/local/lib/vortex/umu-run /usr/bin/os-prober /usr/bin/btrfs /usr/sbin/iw /usr/games/steam /usr/bin/flatpak; do
    test -x "$app" || { echo "Missing $app"; exit 1; }
done
test -x /usr/games/minigalaxy
test -x /usr/bin/dxvk-setup
test -x /usr/bin/mangohud
# Optional (backports builds only): report, never fail the build.
if test -x /usr/bin/gamescope; then echo "gamescope: present"; else echo "gamescope: absent (default trixie build)"; fi
python3 -c 'import sys; sys.path.insert(0, "/usr/local/lib/vortex"); import vortex_launch, vortex_compat, vortex_library, vortex_profiles, vortex_boost, vortex_steam, vortex_system, vortex_recovery; import vortex_admin; vortex_admin.catalog(); import vortex_games, vortex_exe, vortex_stream, vortex_ai, vortex_check; import ast; ast.parse(open("/usr/local/lib/vortex/vortex_ai_sample.py").read())'
python3 -c 'import gi; gi.require_version("Gtk", "3.0"); from gi.repository import Gtk; import sys; sys.path.insert(0, "/usr/local/lib/vortex"); import vortex_modes_ui, vortex_mode_ui'
python3 -c 'import gi; gi.require_version("Gtk", "4.0"); from gi.repository import Gtk; import sys; sys.path.insert(0, "/usr/local/lib/vortex"); import vortex_files, vortex_island'
python3 -c 'import ensurepip, venv'
for script in /etc/systemd/*-environment-generators/60-* /etc/initramfs-tools/hooks/vortex-small; do test -x "$script"; done
for driver in iHD radeonsi i965; do test -e /usr/lib/x86_64-linux-gnu/dri/${driver}_drv_video.so; done
test -x /usr/lib/wine/wine
test -x /usr/lib/wine/wine64
python3 -c 'import tkinter'
ln -sf /usr/local/lib/vortex/vortex.py /usr/local/bin/vortex
ln -sf /usr/local/lib/vortex/vortex_measure.py /usr/local/bin/vortex-measure
ln -sf /usr/local/lib/vortex/vortex_compare.py /usr/local/bin/vortex-compare
ln -sf /usr/local/lib/vortex/vortex_boost.py /usr/local/bin/vortex-boost
ln -sf /usr/local/lib/vortex/vortex_boost.py /usr/local/bin/vortex-game
ln -sf /usr/local/lib/vortex/vortex_mode.py /usr/local/bin/vortex-mode
ln -sf /usr/local/lib/vortex/vortex_games.py /usr/local/bin/vortex-play
ln -sf /usr/local/lib/vortex/vortex_session.py /usr/local/bin/vortex-session
ln -sf /usr/local/lib/vortex/vortex_session.py /usr/local/bin/vortex-effects
ln -sf /usr/local/lib/vortex/vortex_shell.py /usr/local/bin/vortex-shell
ln -sf /usr/local/lib/vortex/vortex_stream.py /usr/local/bin/vortex-stream
ln -sf /usr/local/lib/vortex/vortex_ai.py /usr/local/bin/vortex-ai
ln -sf /usr/local/lib/vortex/vortex_check.py /usr/local/bin/vortex-check
mkdir -p /etc/xdg/dunst
ln -sf /etc/xdg/vortex/dunstrc /etc/xdg/dunst/dunstrc
gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true
# Group used by GameMode's helper; the live and installed users join it.
getent group gamemode >/dev/null || groupadd --system gamemode
ln -sf /usr/local/lib/vortex/vortex_gaming.py /usr/local/bin/vortex-gaming-report
python3 -m compileall -q /usr/local/lib/vortex
ln -sf /etc/firefox-esr/policies.json /usr/share/firefox-esr/distribution/policies.json

dpkg-query -W -f='IceWM ${Version}\n' icewm | tee /dev/stderr | grep -q vortex1
# Our apps are the defaults for these files; Debian's menus list them once.
update-desktop-database -q /usr/share/applications 2>/dev/null || true

# Services: see docs/SERVICES.md for the reason behind each line.
systemctl enable vortex-drivers.service nftables.service earlyoom.service vortex-firefox-lowram.service \
    vortex-ultralite-memory.service vortex-compact-memory.service
systemctl disable NetworkManager-wait-online.service 2>/dev/null || true
# blueman's root helper is a Python daemon enabled at boot; D-Bus starts it
# on demand when the Bluetooth manager needs it.
systemctl disable blueman-mechanism.service 2>/dev/null || true
# udisks2 (USB mounting for the file manager) is started by D-Bus on demand.
systemctl disable udisks2.service 2>/dev/null || true
# Offline-first: no scheduled downloads or maintenance jobs on a live system.
systemctl mask apt-daily.timer apt-daily-upgrade.timer man-db.timer \
    e2scrub_all.timer e2scrub_reap.service fstrim.timer dpkg-db-backup.timer \
    logrotate.timer
# Audio on demand: PipeWire starts when a program first plays or records
# sound (socket activation), not at login. filter-chain is unused.
systemctl --global disable pipewire.service pipewire-pulse.service filter-chain.service
systemctl --global enable pipewire.socket pipewire-pulse.socket wireplumber.service
# Looks once a day for security fixes; stops at once on the live system and during games.
systemctl --global enable vortex-updates.timer
# The screen reader brings helpers that Debian would start for every window. Vortex starts
# them only together with the reader (vortex-screen-reader.service).
systemctl --global mask at-spi-dbus-bus.service
systemctl --global disable speech-dispatcher.socket
systemctl disable speech-dispatcherd.service 2>/dev/null || true
rm -f /etc/X11/Xsession.d/90qt-a11y /etc/environment.d/90qt-a11y.conf
systemctl --global disable mpris-proxy.service blueman-applet.service 2>/dev/null || true

# A faster start (docs/SERVICES.md, 0.7). Every login ran xrdb, which starts the C
# compiler, for one file with only scrollbar settings of very old programs.
rm -f /etc/X11/Xresources/x11-common
# These two start flatpak at every login only to print two fixed folders.
for script in /etc/X11/Xsession.d/20flatpak /etc/profile.d/flatpak.sh; do
    dpkg-divert --quiet --local --rename --divert "/usr/share/vortex/$(basename "$script").debian" --add "$script"
    install -m644 /usr/share/vortex/flatpak-env.sh "$script"
done

# An index of all icons. Without it every program searches thousands of files itself,
# which cost 22 MB and a quarter of a second per window (docs/MEASUREMENT.md, 0.8).
for theme in Vortex Papirus Papirus-Dark hicolor; do
    gtk-update-icon-cache --quiet --force "/usr/share/icons/$theme"
    test -s "/usr/share/icons/$theme/icon-theme.cache"
done

rm -f /etc/dpkg/dpkg.cfg.d/vortex-build      # only speeds up the image build

# Record the real result of the steps above for the service audit.
doc=/usr/share/doc/vortex
mkdir -p "$doc"
systemctl list-unit-files --state=enabled --no-legend --no-pager > "$doc/enabled-system-units.txt"
systemctl --global list-unit-files --state=enabled --no-legend --no-pager > "$doc/enabled-user-units.txt"
ls /etc/xdg/autostart > "$doc/xdg-autostart.txt" 2>/dev/null || true
dpkg-query -W -f='${Installed-Size}\t${Package}\n' | sort -rn > "$doc/packages-by-size.txt"
echo "== Enabled system units"; cat "$doc/enabled-system-units.txt"
echo "== Enabled user units"; cat "$doc/enabled-user-units.txt"
echo "== Packages: $(wc -l < "$doc/packages-by-size.txt")"
