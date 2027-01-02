"""Real Linux volumes for 'Devices and drives': /proc/self/mountinfo + statvfs.

No drive letters: a volume is named by its label, its role (the Vortex system
drive, Home) or its size, and opens at its real mount point.
"""
import os
import posixpath
import re
from dataclasses import dataclass
from pathlib import Path

LOCAL_FS = {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "jfs", "reiserfs", "zfs", "bcachefs",
            "vfat", "exfat", "ntfs", "ntfs3", "fuseblk", "hfsplus", "iso9660", "udf"}
NETWORK_FS = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "fuse.sshfs", "fuse.rclone", "davfs", "fuse.davfs2"}
OPTICAL_FS = {"iso9660", "udf"}
HIDDEN_POINTS = ("/boot", "/boot/efi", "/efi", "/recovery")
HIDDEN_PREFIXES = ("/proc", "/sys", "/dev", "/run/live", "/snap", "/var/lib/docker", "/var/lib/containers",
                   "/var/snap", "/run/credentials", "/.snapshots")


@dataclass(frozen=True)
class Mount:
    major_minor: str
    root: str
    point: str
    fstype: str
    source: str
    options: str


@dataclass
class Volume:
    name: str
    point: str
    source: str
    fstype: str
    total: int
    free: int
    used: int
    kind: str          # system | home | disk | usb | optical | network
    removable: bool = False

    @property
    def fraction_used(self):
        return (self.used / self.total) if self.total else 0.0

    @property
    def nearly_full(self):
        return self.total > 0 and self.free / self.total < 0.10


def unescape(text):
    return re.sub(r"\\([0-7]{3})", lambda m: chr(int(m.group(1), 8)), text)


def parse_mountinfo(text):
    mounts = []
    for line in text.splitlines():
        fields = line.split()
        if "-" not in fields or len(fields) < 7:
            continue
        dash = fields.index("-")
        if len(fields) < dash + 3:
            continue
        mounts.append(Mount(fields[2], unescape(fields[3]), unescape(fields[4]), fields[dash + 1],
                            unescape(fields[dash + 2]), fields[5]))
    return mounts


def read_mounts(path="/proc/self/mountinfo"):
    try:
        return parse_mountinfo(Path(path).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return []


def usage(point, statvfs=None):
    """(total, free for the user, used) bytes from statvfs, like df."""
    statvfs = statvfs or os.statvfs
    info = statvfs(point)
    size = info.f_frsize or info.f_bsize
    total = info.f_blocks * size
    used = (info.f_blocks - info.f_bfree) * size
    return total, info.f_bavail * size, used


def labels(folder="/dev/disk/by-label"):
    """{real device path: label}"""
    found = {}
    try:
        for item in os.scandir(folder):
            label = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), item.name)
            found[os.path.realpath(item.path)] = label
    except OSError:
        pass
    return found


def is_removable(source, sys_root="/sys"):
    name = os.path.basename(os.path.realpath(source)) if source.startswith("/dev/") else ""
    if not name:
        return False
    block = Path(sys_root) / "class/block" / name
    try:
        real = os.path.realpath(block)
    except OSError:
        return False
    if "/usb" in real:
        return True
    for candidate in (Path(real) / "removable", Path(real).parent / "removable"):
        try:
            if candidate.read_text().strip() == "1":
                return True
        except OSError:
            continue
    return False


def shown(mount, home="/home"):
    point = mount.point
    if point == "/":
        return True
    if point in HIDDEN_POINTS or any(point == p or point.startswith(p + "/") for p in HIDDEN_PREFIXES):
        return False
    if mount.fstype in NETWORK_FS:
        return True
    return mount.fstype in LOCAL_FS and mount.source.startswith("/dev/")


def classify(mount, home, removable):
    if mount.fstype in NETWORK_FS:
        return "network"
    if mount.point == "/":
        return "system"
    if mount.fstype in OPTICAL_FS:
        return "optical"
    if removable or mount.point.startswith(("/media/", "/run/media/")):
        return "usb"
    if mount.point in ("/home", str(home)):
        return "home"
    return "disk"


def volume_name(mount, kind, label, total):
    if kind == "system":
        return "Vortex (live session)" if mount.fstype == "overlay" else "Vortex system"
    if label:
        return label
    if kind == "home":
        return "Home"
    if kind == "network":
        return mount.source.rsplit("/", 1)[-1] or mount.source
    if mount.point.startswith(("/media/", "/run/media/")):
        return os.path.basename(mount.point)
    from .fsops import human_size
    return f"{human_size(total)} volume"


def volumes(mounts=None, statvfs=None, label_map=None, removable=None, home=None):
    """Volumes to show, one per device (Btrfs subvolumes such as /home are one drive)."""
    mounts = read_mounts() if mounts is None else mounts
    label_map = labels() if label_map is None else label_map
    removable = removable or is_removable
    home = str(home or Path.home())
    seen, result = {}, []
    for mount in sorted((m for m in mounts if shown(m, home)), key=lambda m: (m.point != "/", len(m.point))):
        key = mount.source if mount.source.startswith("/dev/") else mount.point
        if key in seen:
            continue
        try:
            total, free, used = usage(mount.point, statvfs)
        except (OSError, AttributeError):
            continue
        if total <= 0:
            continue
        seen[key] = True
        is_removable_drive = mount.source.startswith("/dev/") and removable(mount.source)
        kind = classify(mount, home, is_removable_drive)
        label = label_map.get(os.path.realpath(mount.source)) if mount.source.startswith("/dev/") else None
        result.append(Volume(volume_name(mount, kind, label, total), mount.point, mount.source, mount.fstype,
                             total, free, used, kind, is_removable_drive))
    order = {"system": 0, "home": 1, "disk": 2, "usb": 3, "optical": 4, "network": 5}
    return sorted(result, key=lambda v: (order.get(v.kind, 9), v.name.casefold()))


def volume_for(path, mounts):
    """The mount a path lives on (longest mount point prefix)."""
    path = str(path)
    path = posixpath.normpath(path) if path.startswith("/") else os.path.abspath(path)
    best = None
    for mount in mounts:
        point = mount.point
        if point == "/" or path == point or path.startswith(point.rstrip("/") + "/"):
            if best is None or len(point) > len(best.point):
                best = mount
    return best


def other_mounts(mounts, source):
    """Mount points that are NOT on this device: a disk walk must not cross into them."""
    return {m.point for m in mounts if m.source != source and m.point != "/"}


def network_places(mounts, uid=None, run="/run/user"):
    """Mounted network shares: kernel mounts plus gvfs shares (smb-share:..., sftp:...)."""
    uid = os.getuid() if uid is None and hasattr(os, "getuid") else uid
    found = [(m.source, m.point) for m in mounts if m.fstype in NETWORK_FS]
    gvfs = Path(run) / str(uid) / "gvfs"
    try:
        for item in sorted(os.scandir(gvfs), key=lambda i: i.name):
            if not item.name.startswith("google-drive:"):
                found.append((item.name, item.path))
    except OSError:
        pass
    return found


def gvfs_mounts(uid=None, run="/run/user"):
    uid = os.getuid() if uid is None and hasattr(os, "getuid") else uid
    try:
        return [item.path for item in os.scandir(Path(run) / str(uid) / "gvfs")]
    except OSError:
        return []
