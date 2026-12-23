"""Boot a finished ISO through its own boot menu on three kinds of PC at once.

  python3 boot_iso.py ISO

Nothing is passed to the kernel and no key is pressed, so this also proves that
the menu starts by itself. The proof is in pictures: a boot menu and a desktop
for BIOS, UEFI and UEFI with Secure Boot (Microsoft keys enrolled).
"""
import sys
import time
from vm import VM

vms = {}
for kind in ("bios", "uefi", "secure"):
    vms[kind] = VM(f"iso-{kind}", mem=2048, cpus=2, iso=sys.argv[1], uefi=kind != "bios", secure=kind == "secure")
for second in (8, 50, 75, 100, 125):
    time.sleep(max(0, second - (time.time() - vms["bios"].started)))
    for kind, vm in vms.items():
        vm.shot(f"t{second:02}")
        print(kind, second, "running" if vm.process.poll() is None else "STOPPED", flush=True)
for vm in vms.values():
    vm.off(clean=False)
