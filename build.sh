#!/bin/sh
set -eu
src=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$src"
if [ "${1:-}" = "--check" ]; then
    apt-get -s install --no-install-recommends $(cat packages.list) > /dev/null
    echo "Dependency simulation passed"
    exit
fi
test "$(id -u)" = 0 || { echo 'Run as root in a disposable Debian 13 VM'; exit 1; }
command -v lb >/dev/null
dir=$(mktemp -d /var/tmp/vortex.XXXXXXXX)
echo "Build directory: $dir"
cd "$dir"
lb config --distribution trixie --architectures amd64 --binary-images iso-hybrid \
    --archive-areas "main non-free-firmware" --apt-recommends false \
    --debian-installer none --security true --updates true \
    --bootappend-live "boot=live components live-config.nocomponents=sudo live-config.user-default-groups=audio,video,plugdev,netdev,render quiet" \
    --iso-volume VORTEX_01
cp "$src/packages.list" config/package-lists/vortex.list.chroot
base=config/includes.chroot
install -Dm755 "$src/vortex.py" "$base/usr/local/bin/vortex"
install -Dm644 "$src/vortex.desktop" "$base/usr/share/applications/vortex.desktop"
install -Dm644 "$src/vortex.desktop" "$base/etc/xdg/autostart/vortex.desktop"
install -Dm644 "$src/firewall.conf" "$base/etc/nftables.conf"
install -Dm644 "$src/zram-generator.conf" "$base/etc/systemd/zram-generator.conf"
mkdir -p "$base/etc/systemd/system/multi-user.target.wants"
ln -s /usr/lib/systemd/system/nftables.service "$base/etc/systemd/system/multi-user.target.wants/nftables.service"
mkdir -p config/hooks/live
cat > config/hooks/live/0900-vortex.hook.chroot <<'HOOK'
#!/bin/sh
set -eu
passwd -l root
for app in /usr/bin/obs /usr/games/neverball /usr/games/gamemoderun /usr/bin/vlc /usr/bin/firefox-esr; do
    test -x "$app" || { echo "Missing $app"; exit 1; }
done
python3 -c 'import tkinter'
HOOK
chmod 755 config/hooks/live/0900-vortex.hook.chroot
if [ "${1:-}" = "--configure-only" ]; then
    echo "Live image configuration prepared"
    exit
fi
lb build
cp live-image-amd64.hybrid.iso "$src/Vortex-0.1-amd64.iso"
cd "$src"
sha256sum Vortex-0.1-amd64.iso > SHA256SUMS
