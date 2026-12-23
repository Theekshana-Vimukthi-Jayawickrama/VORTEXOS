#!/bin/sh
# Vortex OS v0.4 live ISO build: Debian 13 (trixie), amd64, live-build.
#
#   sh build.sh --check                Simulate installing packages.list
#   sudo sh build.sh --configure-only  Write the live-build config and stop
#   sudo sh build.sh                   Build the ISO (root + internet, Linux only)
#   sudo sh build.sh --installer       Experimental Debian live installer image
#   sudo sh build.sh --backports ...   Use the trixie-backports kernel, Mesa and
#                                      firmware for very new hardware
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$src"
version=0.4
check=false
configure_only=false
backports=false
installer=none
for arg in "$@"; do
    case "$arg" in
        --check) check=true ;;
        --configure-only) configure_only=true ;;
        --installer) installer=live ;;
        --backports) backports=true ;;
        *) echo "Unknown option: $arg"; exit 2 ;;
    esac
done
packages=$(grep -v '^[[:space:]]*#' packages.list | grep -v '^[[:space:]]*$')
if $check; then
    if ! dpkg --print-foreign-architectures | grep -qx i386; then
        echo "For --check run dpkg --add-architecture i386 and apt-get update in the Debian build VM." >&2
        exit 1
    fi
    apt-get -s install --no-install-recommends $packages > /dev/null
    echo "Dependency simulation passed"
    exit
fi
test "$(id -u)" = 0 || { echo 'Run as root in a disposable Debian 13 VM'; exit 1; }
command -v lb >/dev/null
dir=$(mktemp -d /var/tmp/vortex.XXXXXXXX)
echo "Build directory: $dir"
cd "$dir"
# Optional: keep downloaded packages between builds (VORTEX_CACHE=/some/dir).
if [ -n "${VORTEX_CACHE:-}" ]; then
    mkdir -p "$VORTEX_CACHE"
    ln -s "$VORTEX_CACHE" cache
fi
# zswap.enabled=0: zram already compresses swap; zswap would compress twice.
# live-config.nottyautologin: no automatic shell login on the text consoles
# (the desktop still logs in). Saves a login + shell and is safer.
live="boot=live components live-config.nocomponents=sudo live-config.nottyautologin live-config.user-default-groups=audio,video,plugdev,netdev,render zswap.enabled=0"
lb config --distribution trixie --architectures amd64 --binary-images iso-hybrid \
    --archive-areas "main non-free-firmware" --apt-recommends false --apt-indices false \
    --debootstrap-options "--variant=minbase" \
    --debian-installer "$installer" --security true --updates true --backports "$backports" \
    --bootappend-live "$live quiet" \
    --bootappend-live-failsafe "$live nomodeset" \
    --memtest none \
    --iso-volume VORTEX_04 --iso-application "Vortex OS $version"
printf '%s\n' "$packages" > config/package-lists/vortex.list.chroot
if $backports; then
    # gamescope did not enter trixie main (RC bug 1104410); it exists
    # in trixie-backports only, so it must never go in packages.list
    # or the default ISO build would fail to find it. The launcher
    # degrades gracefully when gamescope is absent.
    echo gamescope >> config/package-lists/vortex.list.chroot
    # Only these packages come from backports; everything else stays on stable.
    cat > config/archives/vortex-backports.pref.chroot <<'PREF'
Package: linux-image-* linux-headers-* linux-kbuild-* firmware-* mesa-* libgl1-mesa-dri libglx-mesa0 libegl-mesa0 libgbm1 libdrm* libllvm* mesa-vulkan-drivers gamescope
Pin: release n=trixie-backports
Pin-Priority: 990
PREF
fi
base=config/includes.chroot
mkdir -p "$base"
cp -R "$src/rootfs/." "$base/"
install -Dm644 "$src/vortex.py" "$base/usr/local/lib/vortex/vortex.py"
install -Dm644 "$src/vortex_drivers.py" "$base/usr/local/lib/vortex/vortex_drivers.py"
install -Dm644 "$src/vortex_hw.py" "$base/usr/local/lib/vortex/vortex_hw.py"
install -Dm644 "$src/vortex_ui.py" "$base/usr/local/lib/vortex/vortex_ui.py"
install -Dm644 "$src/vortex_measure.py" "$base/usr/local/lib/vortex/vortex_measure.py"
install -Dm644 "$src/vortex_gaming.py" "$base/usr/local/lib/vortex/vortex_gaming.py"
install -Dm644 "$src/vortex_profiles.py" "$base/usr/local/lib/vortex/vortex_profiles.py"
install -Dm644 "$src/vortex_compat.py" "$base/usr/local/lib/vortex/vortex_compat.py"
install -Dm644 "$src/vortex_library.py" "$base/usr/local/lib/vortex/vortex_library.py"
install -Dm644 "$src/vortex_launch.py" "$base/usr/local/lib/vortex/vortex_launch.py"
install -Dm644 "$src/vortex.desktop" "$base/usr/share/applications/vortex.desktop"
install -Dm644 "$src/firewall.conf" "$base/etc/nftables.conf"
install -Dm644 "$src/zram-generator.conf" "$base/etc/systemd/zram-generator.conf"
chown -R 0:0 "$base"
find "$base" -type d -exec chmod 755 {} +
find "$base" -type f -exec chmod 644 {} +
chmod 755 "$base/etc/X11/icewm/startup" "$base/usr/local/lib/vortex/vortex.py" \
    "$base/usr/local/lib/vortex/vortex_drivers.py" "$base/usr/local/lib/vortex/vortex-probe" \
    "$base/usr/local/lib/vortex/vortex_measure.py" \
    "$base/usr/local/lib/vortex/vortex_gaming.py"
mkdir -p config/hooks/live
cat > config/hooks/live/0900-vortex.hook.chroot <<'HOOK'
#!/bin/sh
set -eu
passwd -l root
for app in /usr/bin/pkexec /usr/sbin/modprobe /usr/local/lib/vortex/vortex-probe /usr/bin/obs /usr/games/neverball /usr/games/neverputt /usr/games/openttd /usr/games/chromium-bsu /usr/bin/wine /usr/games/gamemoderun /usr/bin/vlc \
        /usr/bin/firefox-esr /usr/bin/icewm-session /usr/bin/earlyoom /usr/bin/nm-applet \
        /usr/bin/systemd-run /usr/bin/systemctl /usr/bin/choom /usr/bin/wpctl \
        /usr/bin/pcmanfm /usr/bin/xsetroot /usr/bin/vulkaninfo /usr/bin/xterm; do
    test -x "$app" || { echo "Missing $app"; exit 1; }
done
test -x /usr/games/minigalaxy
test -x /usr/bin/dxvk-setup
test -x /usr/bin/mangohud
# Optional (backports builds only): report, never fail the build.
if test -x /usr/bin/gamescope; then echo "gamescope: present"; else echo "gamescope: absent (default trixie build)"; fi
python3 -c 'import sys; sys.path.insert(0, "/usr/local/lib/vortex"); import vortex_launch, vortex_compat, vortex_library, vortex_profiles'
test -x /usr/lib/wine/wine
test -x /usr/lib/wine/wine64
python3 -c 'import tkinter'
ln -sf /usr/local/lib/vortex/vortex.py /usr/local/bin/vortex
ln -sf /usr/local/lib/vortex/vortex_measure.py /usr/local/bin/vortex-measure
ln -sf /usr/local/lib/vortex/vortex_gaming.py /usr/local/bin/vortex-gaming-report
python3 -m compileall -q /usr/local/lib/vortex
ln -sf /etc/firefox-esr/policies.json /usr/share/firefox-esr/distribution/policies.json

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
systemctl --global disable mpris-proxy.service blueman-applet.service 2>/dev/null || true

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
HOOK
chmod 755 config/hooks/live/0900-vortex.hook.chroot
if $configure_only; then
    echo "Live image configuration prepared in $dir"
    exit
fi
lb build
iso="Vortex-$version-amd64.iso"
if [ "$installer" = live ]; then
    iso="Vortex-$version-installer-amd64.iso"
fi
cp live-image-amd64.hybrid.iso "$src/$iso"
cd "$src"
if [ "$installer" = live ]; then
    sha256sum "$iso" > SHA256SUMS.installer
else
    sha256sum "$iso" > SHA256SUMS
fi
