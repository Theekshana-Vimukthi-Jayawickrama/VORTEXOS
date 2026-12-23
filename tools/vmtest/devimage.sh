#!/bin/sh
# Fast development image: sync the repository into an unpacked system tree,
# run the real image hook and pack a quick squashfs for vm.py.
#   sh devimage.sh REPO TREE OUT_DIR [--no-pack]
set -eu
src=$1 tree=$2 out=$3
cp -R "$src/rootfs/." "$tree/"
for module in "$src"/vortex*.py; do
    install -Dm644 "$module" "$tree/usr/local/lib/vortex/$(basename "$module")"
done
install -Dm644 "$src/vortex.desktop" "$tree/usr/share/applications/vortex.desktop"
install -Dm644 "$src/firewall.conf" "$tree/etc/nftables.conf"
install -Dm644 "$src/zram-generator.conf" "$tree/etc/systemd/zram-generator.conf"
# docker cp from Windows marks everything executable; set the modes build.sh sets.
(cd "$src/rootfs" && find . -type f) | while IFS= read -r f; do chmod 644 "$tree/$f"; chown 0:0 "$tree/$f"; done
(cd "$src/rootfs" && find . -mindepth 1 -type d) | while IFS= read -r d; do chmod 755 "$tree/$d"; chown 0:0 "$tree/$d"; done
chmod 755 "$tree/etc/X11/icewm/startup" "$tree/etc/grub.d/41_vortex_recovery" \
    "$tree"/usr/local/lib/vortex/*.py "$tree"/usr/local/lib/vortex/vortex-*
find "$tree/usr/local/bin" -type f -exec chmod 755 {} +
chown -R 0:0 "$tree/usr/local"
chmod 440 "$tree"/etc/sudoers 2>/dev/null || true
install -m755 "$src/tools/image-hook.sh" "$tree/tmp/hook"
chroot "$tree" /tmp/hook > "$out/hook.log" 2>&1 || { tail -5 "$out/hook.log"; exit 1; }
rm -f "$tree/tmp/hook"
tail -1 "$out/hook.log"
[ "${4:-}" = --no-pack ] && exit 0
for m in dev/pts dev sys proc; do mountpoint -q "$tree/$m" && umount -l "$tree/$m"; done
rm -f "$out/base.squashfs"
mksquashfs "$tree" "$out/base.squashfs" -comp zstd -Xcompression-level 3 -no-progress -quiet \
    -wildcards -e 'var/cache/apt/archives/*.deb' 'var/lib/apt/lists/*' 'usr/sbin/policy-rc.d' 'tmp/*'
cp "$tree"/boot/vmlinuz-* "$out/vmlinuz"; cp "$tree"/boot/initrd.img-* "$out/initrd"
rm -rf "$out/cd"
sh "$(dirname "$0")/devlayer.sh" "$src" "$tree" "$out"
