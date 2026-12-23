#!/bin/sh
# A disk laid out like a Windows PC, for dual-boot install tests. Contains no
# Microsoft files: the "boot loader" is a dummy with the right path.
#   sh make_windows_disk.sh OUT.qcow2 [size]
set -eu
out=$1 size=${2:-60G}
raw=$(mktemp -p "$(dirname "$out")" win.XXXX)
truncate -s "$size" "$raw"
sfdisk -q "$raw" <<'PARTS'
label: gpt
size=100MiB, type=C12A7328-F81F-11D2-BA4B-00A0C93EC93B, name="EFI system partition"
size=16MiB, type=E3C9E316-0B5C-4DB8-817D-F92DF00215AE, name="Microsoft reserved partition"
type=EBD0A0A2-B9E5-4433-87C0-68B6B72699C7, name="Basic data partition"
PARTS
loop=$(losetup -fP --show "$raw")
# Containers have no udev: create the partition nodes ourselves.
for p in 1 2 3; do
    dev=$(cat "/sys/block/$(basename "$loop")/$(basename "$loop")p$p/dev")
    [ -e "${loop}p$p" ] || mknod "${loop}p$p" b "${dev%:*}" "${dev#*:}"
done
mkfs.vfat -F32 -n SYSTEM "${loop}p1" >/dev/null
mkfs.ntfs -Q -q -L Windows "${loop}p3" >/dev/null
m=$(mktemp -d)
mount "${loop}p1" "$m"; mkdir -p "$m/EFI/Microsoft/Boot" "$m/EFI/Boot"
head -c 1500000 /dev/urandom > "$m/EFI/Microsoft/Boot/bootmgfw.efi"
echo bcd > "$m/EFI/Microsoft/Boot/BCD"
sha256sum "$m/EFI/Microsoft/Boot/bootmgfw.efi" | cut -c1-64 > "$out.efi.sha"; umount "$m"
ntfs-3g "${loop}p3" "$m"
mkdir -p "$m/Windows/System32/config" "$m/Program Files" "$m/Users/Me/Documents"
head -c 300000000 /dev/urandom > "$m/Users/Me/Documents/big.bin"
for i in $(seq 300); do echo "file $i" > "$m/Users/Me/Documents/note$i.txt"; done
(cd "$m" && find . -type f -print0 | sort -z | xargs -0 sha256sum | sha256sum | cut -c1-64) > "$out.ntfs.sha"
umount "$m"; rmdir "$m"
for p in 1 2 3; do rm -f "${loop}p$p"; done
losetup -d "$loop"
qemu-img convert -O qcow2 "$raw" "$out"; rm -f "$raw"
echo "ready: $(du -h "$out" | cut -f1)"
