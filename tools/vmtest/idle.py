"""Idle memory by the protocol in docs/MEASUREMENT.md, several PCs at once.

  python3 idle.py OUT.jsonl LABEL MEM[,MEM...] (--iso ISO | --disk DISK [--bios])

Boots by the normal boot menu with no input and no debug options, waits 90 s for
the desktop and 300 s more, then reads MemTotal and MemAvailable from the guest
kernel through the memory balloon, which touches nothing inside the guest.
Disks are used through a throwaway overlay.
"""
import json
import subprocess
import sys
import time
from vm import VM

out, label, sizes = sys.argv[1], sys.argv[2], [int(m) for m in sys.argv[3].split(",")]
kind, path = sys.argv[4:6]
vms = {}
for mem in sizes:
    name = f"idle-{label}-{mem}"
    disks = []
    if kind == "--disk":
        disks = [f"/work/disks/{name}.qcow2"]
        subprocess.run(["qemu-img", "create", "-q", "-f", "qcow2", "-F", "qcow2", "-b", path, disks[0]], check=True)
    vms[mem] = VM(name, mem=mem, cpus=2, iso=path if kind == "--iso" else None, disks=disks,
                  uefi=kind == "--disk" and "--bios" not in sys.argv)
time.sleep(390)
for mem, vm in vms.items():
    vm.shot("idle")
    row = {"label": label, "mem": mem, "used_mib": vm.idle_ram()}
    print(json.dumps(row), flush=True)
    with open(out, "a") as f:
        f.write(json.dumps(row) + "\n")
    vm.off(clean=False)
