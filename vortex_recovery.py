#!/usr/bin/python3 -I
"""Vortex restore points (Btrfs). Library used by vortex_admin, as root.

Layout made by the installer: the system is in subvolume "@", personal files
in "@home". A restore point is a snapshot of "@" stored as
"@snapshots/<name>". It never contains or changes /home. Every restore point
gets an entry in the boot menu, so it can be started when the desktop is
broken; "restore" then makes one permanent. The replaced system is kept as
"@replaced-<time>" until the next restore.
"""
import json
import os
import re
import subprocess
import time
from pathlib import Path

TOP = Path("/run/vortex-btrfs")
NAME = re.compile(r"\d{8}-\d{6}(-auto)?")
KEEP_AUTO = 4
INFO = "etc/vortex-restore-point.json"


class RecoveryError(Exception):
    pass


def run(*argv):
    done = subprocess.run(argv, capture_output=True, text=True, timeout=300)
    if done.returncode:
        raise RecoveryError(f"{argv[0].rsplit('/', 1)[-1]}: {done.stderr.strip()[-300:]}")
    return done.stdout


def root_device(mounts=None):
    """(device, subvolume) of / when it is a Vortex Btrfs layout, else None."""
    text = Path("/proc/self/mountinfo").read_text() if mounts is None else mounts
    for line in text.splitlines():
        left, _, right = line.partition(" - ")
        fields, tail = left.split(), right.split()
        if len(fields) > 4 and fields[4] == "/" and tail and tail[0] == "btrfs":
            subvolume = fields[3].strip("/")
            if subvolume == "@" or subvolume.startswith("@snapshots/"):
                return tail[1], subvolume
    return None


class Volume:
    """The top level of the Btrfs file system, mounted privately while in use."""

    def __init__(self, device=None, top=TOP):
        self.device, self.top, self.mounted = device, Path(top), False

    def __enter__(self):
        if self.device is None:
            found = root_device()
            if not found:
                raise RecoveryError("Restore points need a Vortex installation on Btrfs.")
            self.device = found[0]
        self.top.mkdir(mode=0o700, parents=True, exist_ok=True)
        run("/usr/bin/mount", "-t", "btrfs", "-o", "subvolid=5", self.device, str(self.top))
        self.mounted = True
        (self.top / "@snapshots").mkdir(mode=0o755, exist_ok=True)
        return self

    def __exit__(self, *_):
        if self.mounted:
            run("/usr/bin/umount", str(self.top))
        return False

    def path(self, name):
        if not NAME.fullmatch(name):
            raise RecoveryError("Unknown restore point.")
        path = self.top / "@snapshots" / name
        if not path.is_dir() or path.is_symlink():
            raise RecoveryError("Unknown restore point.")
        return path


def point_fstab(text, subvolume):
    """fstab with the root line pointing at another subvolume."""
    out = []
    for line in text.splitlines():
        fields = line.split()
        if len(fields) >= 4 and not line.lstrip().startswith("#") and fields[1] == "/":
            options = [o for o in fields[3].split(",") if not o.startswith(("subvol=", "subvolid="))]
            fields[3] = ",".join(options + ["subvol=/" + subvolume])
            line = "\t".join(fields)
        out.append(line)
    return "\n".join(out) + "\n"


def _set_root(tree, subvolume):
    fstab = tree / "etc/fstab"
    if fstab.is_file():
        fstab.write_text(point_fstab(fstab.read_text(), subvolume))


def listing(volume):
    points = []
    for path in sorted((volume.top / "@snapshots").iterdir(), reverse=True):
        if NAME.fullmatch(path.name) and path.is_dir():
            try:
                info = json.loads((path / INFO).read_text())
            except (OSError, ValueError):
                info = {}
            points.append({"name": path.name, "comment": str(info.get("comment", ""))[:120],
                           "auto": path.name.endswith("-auto")})
    return points


def create(volume, comment="", auto=False, source="@", now=None):
    name = time.strftime("%Y%m%d-%H%M%S", now or time.localtime()) + ("-auto" if auto else "")
    target = volume.top / "@snapshots" / name
    run("/usr/bin/btrfs", "subvolume", "snapshot", str(volume.top / source), str(target))
    (target / INFO).write_text(json.dumps({"comment": comment[:120], "created": name}))
    _set_root(target, "@snapshots/" + name)
    for old in [p for p in listing(volume) if p["auto"]][KEEP_AUTO:]:
        delete(volume, old["name"])
    return name


def delete(volume, name, current=""):
    if current == "@snapshots/" + name:
        raise RecoveryError("This restore point is running now.")
    run("/usr/bin/btrfs", "subvolume", "delete", str(volume.path(name)))


def restore(volume, name, now=None):
    """Make a restore point the normal system from the next boot on."""
    source = volume.path(name)
    system = volume.top / "@"
    for old in volume.top.glob("@replaced-*"):
        try:
            run("/usr/bin/btrfs", "subvolume", "delete", str(old))
        except RecoveryError:
            pass   # still mounted: it is deleted by a later restore
    fresh = volume.top / "@incoming"
    if fresh.exists():
        run("/usr/bin/btrfs", "subvolume", "delete", str(fresh))
    run("/usr/bin/btrfs", "subvolume", "snapshot", str(source), str(fresh))
    _set_root(fresh, "@")
    (fresh / INFO).unlink(missing_ok=True)
    replaced = volume.top / ("@replaced-" + time.strftime("%Y%m%d-%H%M%S", now or time.localtime()))
    os.rename(system, replaced)
    try:
        os.rename(fresh, system)
    except OSError:
        os.rename(replaced, system)      # never leave the PC without a system
        raise
    return replaced.name


def grub_entries(volume, uuid, options="quiet"):
    """Boot menu text for every restore point that has a kernel."""
    entries = []
    for point in listing(volume):
        boot = volume.top / "@snapshots" / point["name"] / "boot"
        kernels = sorted((p.name[8:] for p in boot.glob("vmlinuz-*")
                          if (boot / ("initrd.img-" + p.name[8:])).is_file()),
                         key=lambda v: [int(x) for x in re.findall(r"\d+", v)])
        if not kernels:
            continue
        version, name = kernels[-1], point["name"]
        date = f"{name[:4]}-{name[4:6]}-{name[6:8]} {name[9:11]}:{name[11:13]}"
        label = re.sub(r"[^A-Za-z0-9 .:_-]", "", point["comment"])[:60]
        prefix = f"/@snapshots/{name}/boot"
        entries.append(
            f"  menuentry 'Restore point {date} {label}' --class vortex {{\n"
            f"    insmod btrfs\n    search --no-floppy --fs-uuid --set=root {uuid}\n"
            f"    linux {prefix}/vmlinuz-{version} root=UUID={uuid} ro "
            f"rootflags=subvol=@snapshots/{name} {options}\n"
            f"    initrd {prefix}/initrd.img-{version}\n  }}\n")
    if not entries:
        return ""
    return "submenu 'Vortex Recovery: restore points' --class recovery {\n" + "".join(entries) + "}\n"


if __name__ == "__main__":       # called by /etc/grub.d/41_vortex_recovery
    import sys
    try:
        found = root_device()
        if found:
            disk = run("/usr/sbin/blkid", "-s", "UUID", "-o", "value", found[0]).strip()
            with Volume(found[0]) as opened:
                sys.stdout.write(grub_entries(opened, disk))
    except (RecoveryError, OSError) as error:
        print(f"Vortex Recovery entries skipped: {error}", file=sys.stderr)
