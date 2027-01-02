"""Drive the real graphical installer with the mouse and keyboard.

  python3 install.py NAME bios|uefi|secure erase|alongside DISK.qcow2 [--final ISO] [--push REPO] [--encrypt PASSPHRASE]

With --final it starts the ISO's own boot menu entry via its kernel files and
uses nothing but the ISO. Leaves the installed disk ready to boot, with a
serial debug shell added to that test disk. Screen positions are for 1280x800.
"""
import os
import subprocess
import sys
import time
from vm import VM


def pause(seconds):
    """Wait for a page. VM_SLOW=3 for a busy computer."""
    time.sleep(seconds * float(os.environ.get("VM_SLOW", 1)))


name, firmware, mode, disk = sys.argv[1:5]
options = dict(zip(sys.argv[5::2], sys.argv[6::2]))
ENCRYPT = {"bios": (316, 462)}            # the "Encrypt system" box; BIOS has one more row below it
out = "/work/out"
if "--final" in options:
    iso, out = options["--final"], f"/work/results/{name}"
    subprocess.run(["mkdir", "-p", out], check=True)
    subprocess.run(["xorriso", "-osirrox", "on", "-indev", iso, "-extract", "/live/vmlinuz", f"{out}/vmlinuz",
                    "-extract", "/live/initrd.img", f"{out}/initrd"], check=True, capture_output=True)
else:
    iso = f"{out}/dev.iso"
vm = VM(name, mem=4096, cpus=4, uefi=firmware != "bios", secure=firmware == "secure", iso=iso,
        kernel=f"{out}/vmlinuz", initrd=f"{out}/initrd", disks=[disk])
print("shell", vm.wait_shell(), "desktop", vm.desktop(), flush=True)
if "--push" in options:
    print("push", vm.push(options["--push"]), flush=True)
# Use the Welcome window that login opens. One started from the root console is
# outside the login session, and polkit then refuses to open the installer.
time.sleep(6)
for _ in range(12):                      # Welcome may still be loading
    vm.click(921, 378)                   # Install
    time.sleep(4)
    if vm.shell("pgrep -x calamares")[0] == 0:
        break
else:
    sys.exit("the installer did not open")
pause(6)
vm.shot("i1-welcome")
for page in range(3):                    # welcome, location, keyboard
    vm.click(969, 694)
    pause(2.5 if page == 2 else 1.5)
pause(2)
if mode == "alongside":
    vm.click(313, 187)
    pause(1.5)
    vm.click(760, 538)
else:
    rows = {"bios": 187, "uefi": 187, "secure": 187}   # first choice on an empty disk
    vm.click(313, 285 if options.get("--used") else rows[firmware])
pause(1.5)
if "--encrypt" in options:
    vm.click(*ENCRYPT.get(firmware, (316, 499)))
    pause(1)
    vm.key("tab")
    vm.type(options["--encrypt"])
    vm.key("tab")
    vm.type(options["--encrypt"])
    pause(1)
vm.shot("i2-partitions")
vm.click(969, 694)
pause(1.5)
vm.click(480, 170)
vm.type("Test Player")
vm.click(405, 376)
vm.type("vmtest-93xk")
vm.click(610, 376)
vm.type("vmtest-93xk")
vm.click(313, 446)                       # log in automatically
pause(0.5)
vm.shot("i3-user")
vm.click(969, 694)
pause(2)
vm.shot("i4-summary")
vm.click(969, 702)
pause(1.5)
vm.click(685, 422)                       # Install now
start = time.time()
log = "/root/.cache/calamares/session.log"
while time.time() - start < 1500:
    time.sleep(5)
    code, text = vm.shell(f"grep -aE 'Starting job|ERROR|Installation failed|Sleep was never' {log} | tail -1 | cut -c1-140")
    if "Sleep was never" in text or "failed" in text:
        break
print("installer finished after", round(time.time() - start), "s:", text, flush=True)
time.sleep(2)
vm.shot("i5-done")
if "--encrypt" in options:
    # The installer leaves the disk open, so the file system below is found as usual.
    print(vm.shell("lsblk -rno PATH,FSTYPE /dev/vda; d=$(lsblk -rno PATH,FSTYPE /dev/vda | "
                   "awk '$2==\"crypto_LUKS\"{print $1}' | tail -1); [ -n \"$d\" ] || echo FAILED: NOT ENCRYPTED; "
                   "cryptsetup luksDump $d 2>/dev/null | grep -E 'Version|Cipher|ENABLED'", 30)[1])
print(vm.shell(r'''
r=$(lsblk -rno PATH,FSTYPE /dev/vda | awk '$2=="btrfs"||$2=="ext4"{print $1}' | tail -1); mkdir -p /m
mount -o subvol=@ $r /m 2>/dev/null || mount $r /m
sed -i 's#zswap.enabled=0#zswap.enabled=0 console=tty0 systemd.debug-shell=1 systemd.default_debug_tty=ttyS0#' /m/boot/grub/grub.cfg /m/etc/default/grub.d/50-vortex.cfg
grep -E "^menuentry|^submenu" /m/boot/grub/grub.cfg | cut -d"'" -f2; grep -c ttyS0 /m/boot/grub/grub.cfg
grep -E "^sudo:|^gamemode:" /m/etc/group; grep ^luks /m/etc/crypttab; umount /m; sync''', 40)[1])
vm.off(clean=False)
