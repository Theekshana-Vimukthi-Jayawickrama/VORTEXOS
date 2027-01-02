#!/bin/sh
# Vortex OS live + installer ISO build: Debian 13 (trixie), amd64, live-build.
#
#   sh build.sh --check                Simulate installing packages.list
#   sudo sh build.sh --configure-only  Write the live-build config and stop
#   sudo sh build.sh                   Build the ISO (root + internet, Linux only)
#   sudo sh build.sh --backports ...   Use the trixie-backports kernel, Mesa and
#                                      firmware for very new hardware
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$src"
version=0.11.1
check=false
configure_only=false
backports=false
for arg in "$@"; do
    case "$arg" in
        --check) check=true ;;
        --configure-only) configure_only=true ;;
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
# VORTEX_TMP: build somewhere else, for example on a disk image mounted with
# barrier=0, where dpkg does not wait for the disk after every package.
dir=$(mktemp -d "${VORTEX_TMP:-/var/tmp}/vortex.XXXXXXXX")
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
live="boot=live components live-config.nocomponents=sudo live-config.nottyautologin live-config.hostname=vortex live-config.user-fullname=Vortex live-config.user-default-groups=audio,video,plugdev,netdev,render,input,gamemode zswap.enabled=0"
lb config --distribution trixie --architectures amd64 --binary-images iso-hybrid \
    --archive-areas "main contrib non-free non-free-firmware" --apt-recommends false --apt-indices false --apt-source-archives false \
    --debootstrap-options "--variant=minbase" \
    --debian-installer none --security true --updates true --backports "$backports" \
    --bootappend-live "$live quiet" \
    --bootappend-live-failsafe "$live nomodeset" \
    --memtest none \
    --iso-volume VORTEX_08 --iso-application "Vortex OS $version"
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
for module in "$src"/vortex*.py; do
    install -Dm644 "$module" "$base/usr/local/lib/vortex/$(basename "$module")"
done
# Vortex Files + Vortex Island (GTK 4 native apps, packages not single modules).
for app in vortex_files vortex_island; do
    mkdir -p "$base/usr/local/lib/vortex/$app"
    cp "$src/$app"/*.py "$base/usr/local/lib/vortex/$app/"
done
install -Dm644 "$src/vortex.desktop" "$base/usr/share/applications/vortex.desktop"
install -Dm644 "$src/firewall.conf" "$base/etc/nftables.conf"
install -Dm644 "$src/zram-generator.conf" "$base/etc/systemd/zram-generator.conf"
# umu runs Proton outside Steam (GPL-3.0, one Python file). Fixed version and checksum.
umu=1.4.4
umu_sum=eb590691841f7fad3fc3ad8fd5db4ccb87849fe7948e62b28ece7a4ee48cc851
store=${VORTEX_CACHE:-$dir}
umu_file="$store/umu-launcher-$umu-zipapp.tar"
[ -s "$umu_file" ] || /usr/bin/python3 -c 'import sys, urllib.request as u; open(sys.argv[2], "wb").write(u.urlopen(sys.argv[1], timeout=60).read())' \
    "https://github.com/Open-Wine-Components/umu-launcher/releases/download/$umu/umu-launcher-$umu-zipapp.tar" "$umu_file"
echo "$umu_sum  $umu_file" | sha256sum -c -
tar -xOf "$umu_file" umu/umu-run > "$base/usr/local/lib/vortex/umu-run"
# IceWM with the fix for its constant wakeups (tools/icewm).
debs="$store/vortex-debs"
ls "$debs"/icewm_*vortex1_amd64.deb >/dev/null 2>&1 || sh "$src/tools/icewm/build.sh" "$debs"
mkdir -p config/packages.chroot
cp "$debs"/icewm*vortex1*.deb config/packages.chroot/
chown -R 0:0 "$base"
find "$base" -type d -exec chmod 755 {} +
find "$base" -type f -exec chmod 644 {} +
chmod 755 "$base/etc/X11/icewm/startup" "$base/etc/grub.d/41_vortex_recovery" \
    "$base"/usr/local/bin/* "$base"/usr/local/lib/vortex/vortex-* "$base/usr/local/lib/vortex/umu-run" \
    "$base"/usr/local/lib/vortex/*.py "$base/etc/initramfs-tools/hooks/vortex-small" \
    "$base"/etc/systemd/*-environment-generators/*
mkdir -p config/hooks/live config/hooks/normal config/bootloaders
# Building only: do not wait for the disk after every unpacked file. The image
# hook removes this again, so installed systems keep dpkg's safe default.
mkdir -p config/includes.chroot_before_packages/etc/dpkg/dpkg.cfg.d
echo force-unsafe-io > config/includes.chroot_before_packages/etc/dpkg/dpkg.cfg.d/vortex-build
install -m644 "$src/tools/bootmenu/splash.svg" config/bootloaders/splash.svg
install -m755 "$src/tools/bootmenu/9000-vortex-menu.hook.binary" config/hooks/normal/9000-vortex-menu.hook.binary
install -m755 "$src/tools/image-hook.sh" config/hooks/live/0900-vortex.hook.chroot
if $configure_only; then
    echo "Live image configuration prepared in $dir"
    exit
fi
lb build
iso="Vortex-$version-amd64.iso"
cp live-image-amd64.hybrid.iso "$src/$iso"
cd "$src"
sha256sum "$iso" > SHA256SUMS
