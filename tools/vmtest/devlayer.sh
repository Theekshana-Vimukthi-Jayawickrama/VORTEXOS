#!/bin/sh
# Seconds instead of minutes: put only the repository's files in a second
# squashfs that live-boot stacks on top of the base from devimage.sh.
#   sh devlayer.sh REPO TREE OUT_DIR
set -eu
src=$1 tree=$2 out=$3
layer=$(mktemp -d)
mkdir -p "$out/cd/live"
cp -R "$src/rootfs/." "$layer/"
mkdir -p "$layer/usr/local/lib/vortex" "$layer/usr/share/applications"
cp "$src"/vortex*.py "$layer/usr/local/lib/vortex/"
cp "$src/vortex.desktop" "$layer/usr/share/applications/"
find "$layer" -type d -exec chmod 755 {} +
find "$layer" -type f -exec chmod 644 {} +
find "$layer/usr/local" "$layer/etc/X11/icewm/startup" "$layer/etc/grub.d" -type f -exec chmod 755 {} +
chown -R 0:0 "$layer"
rm -f "$out/cd/live/zz-dev.squashfs"
mksquashfs "$layer" "$out/cd/live/zz-dev.squashfs" -comp zstd -Xcompression-level 1 -quiet -no-progress
rm -rf "$layer"
[ -e "$out/cd/live/filesystem.squashfs" ] || ln "$out/base.squashfs" "$out/cd/live/filesystem.squashfs"
xorriso -as mkisofs -quiet -r -V VORTEX_DEV -iso-level 3 -o "$out/dev.iso" "$out/cd" 2>/dev/null
echo "layer ready"
