#!/bin/sh
# Developer incremental build, run in a fresh Linux staging directory containing
# the completed filesystem.squashfs. $1 is the unchanged v0.3 live-build binary
# tree used for the kernel, package list, EFI and BIOS boot files.
set -eu
base=$(realpath "$1")
test -s filesystem.squashfs
test -f "$base/live/filesystem.packages"
test ! -e Vortex-0.4-amd64.iso
mkdir binary
tar -C "$base" --exclude=./live/filesystem.squashfs -cf boot.tar .
tar -C binary -xf boot.tar
ln filesystem.squashfs binary/live/filesystem.squashfs
sed -i 's/VORTEX_03/VORTEX_04/g;s/Vortex OS 0\.3/Vortex OS 0.4/g' binary/.disk/mkisofs
# Recompute exactly the set of files selected by Debian live-build.
(cd binary && cut -c67- sha256sum.txt | while IFS= read -r name; do
    sha256sum -- "$name"
done > ../newmanifest)
cp newmanifest binary/sha256sum.txt
xorriso -as mkisofs -R -r -J -joliet-long -l -cache-inodes -iso-level 3 \
    -isohybrid-mbr /usr/lib/ISOLINUX/isohdpfx.bin -partition_offset 16 \
    -A "Vortex OS 0.4" -V VORTEX_04 \
    -b isolinux/isolinux.bin -c isolinux/boot.cat -no-emul-boot -boot-load-size 4 \
    -boot-info-table -eltorito-alt-boot -e boot/grub/efi.img -no-emul-boot \
    -isohybrid-gpt-basdat -isohybrid-apm-hfsplus -o Vortex-0.4-amd64.iso binary
sha256sum Vortex-0.4-amd64.iso > SHA256SUMS
