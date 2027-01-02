#!/usr/bin/python3
"""Backup of personal files to a USB drive or another folder, with rsync. Runs as the user.

  DRIVE/Vortex backup/USER/files    a plain copy; any PC can open it
  DRIVE/Vortex backup/USER/older    what a later backup replaced or removed, by date

Nothing is ever deleted from the drive, and a restore never replaces a file.
"""
import json
import os
import re
import subprocess
import time
import uuid
from pathlib import Path

RSYNC = "/usr/bin/rsync"
GENTLE = ["/usr/bin/systemd-inhibit", "--what=sleep:idle", "--who=Vortex Backup", "--why=Copying your files",
          "/usr/bin/nice", "-n", "15", "/usr/bin/ionice", "-c", "3"]
FOLDER = "Vortex backup"
UNIX = {"ext4", "ext3", "ext2", "btrfs", "xfs", "f2fs"}
DRIVES = UNIX | {"vfat", "exfat", "ntfs", "ntfs3", "fuseblk"}
# Programs download these again; they only make a backup slow.
SKIP = ("/.cache", "/.local/share/Trash", "/.local/share/flatpak", "/.local/share/vortex/ai", "/.local/share/umu", "/.steam",
        "/.local/share/Steam/steamapps/common", "/.local/share/Steam/steamapps/downloading", "/.local/share/Steam/steamapps/temp",
        "/.local/share/Steam/steamapps/shadercache", "/.local/share/Steam/ubuntu12_*", "/.local/share/Steam/compatibilitytools.d",
        "/.var/app/*/cache", "drive_c/windows", "/.Xauthority", "/.xsession-errors*", "/.local/state/vortex/backup.json")


class BackupError(Exception):
    pass


def drives(run):
    """Drives one can plug in: [{path, name, size, free, mount, type}]."""
    try:
        tree = json.loads(run(["/usr/bin/lsblk", "-J", "-b", "-o",
                               "PATH,LABEL,SIZE,FSAVAIL,FSTYPE,MOUNTPOINT,RM,HOTPLUG,TRAN,RO,MODEL"])[1])["blockdevices"]
    except (ValueError, KeyError, TypeError):
        return []
    found = []

    def walk(item, outside, model):
        outside = outside or item.get("tran") == "usb" or bool(item.get("rm")) or bool(item.get("hotplug"))
        model = (item.get("model") or model or "").strip()
        mount = item.get("mountpoint") or ""
        if outside and item.get("fstype") in DRIVES and not item.get("ro") and not mount.startswith(("/boot", "/run/live")) and mount != "/":
            found.append({"path": item["path"], "name": item.get("label") or model or "USB drive", "size": int(item.get("size") or 0),
                          "free": int(item["fsavail"]) if item.get("fsavail") else None, "mount": mount, "type": item["fstype"]})
        for child in item.get("children", []):
            walk(child, outside, model)
    for item in tree:
        walk(item, False, "")
    return found


def mount(drive, run):
    """Folder of the drive; opens it if needed."""
    if drive["mount"]:
        return Path(drive["mount"])
    code, text = run(["/usr/bin/udisksctl", "mount", "--no-user-interaction", "-b", drive["path"]], 60)
    match = re.search(r" at (/.+?)\.?$", text.strip())
    if code != 0 or not match:
        raise BackupError("This drive could not be opened. Open it in Files first, then try again.")
    return Path(match[1])


def eject(drive, run):
    """True when the drive can be unplugged."""
    return run(["/usr/bin/udisksctl", "unmount", "--no-user-interaction", "-b", drive["path"]], 120)[0] == 0


def place(top, home=None):
    return Path(top) / FOLDER / Path(home or Path.home()).name


def check_place(top, home=None):
    top, home = Path(top).resolve(), Path(home or Path.home()).resolve()
    if top == home or home in top.parents or top in home.parents:
        raise BackupError("Choose a place outside your own folder, best on another drive.")
    if not os.access(top, os.W_OK):
        raise BackupError("Vortex may not write there. Choose another drive or folder.")
    return top


def info(top, home=None):
    """{"time", "id"} of the last finished backup there, or {}."""
    try:
        data = json.loads((place(top, home) / "backup.json").read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and isinstance(data.get("time"), (int, float)) else {}
    except (OSError, ValueError):
        return {}


def own_id(home=None):
    """A random number that tells backups of this installation from those of another one."""
    path = Path(home or Path.home()) / ".local/state/vortex/backup.json"
    try:
        return str(json.loads(path.read_text())["id"])
    except (OSError, ValueError, KeyError, TypeError):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"id": uuid.uuid4().hex}))
        return own_id(home)


def file_system(path, run):
    return run(["/usr/bin/findmnt", "-n", "-o", "FSTYPE", "-T", str(path)])[1].strip()


def rules(settings):
    return [f"--exclude={p}" for p in SKIP] + ([] if settings else ["--exclude=/.*"])


def copy(unix):
    # Windows file systems know no owners, rights or links, and store times to two seconds.
    return ["-rlptE"] if unix else ["-rt", "--no-links", "--modify-window=2"]


def backup_command(top, settings, unix, home=None, now=None):
    home, goal = Path(home or Path.home()), place(top, home)
    older = goal / "older" / time.strftime("%Y-%m-%d %H-%M-%S", time.localtime(now))
    return [*GENTLE, RSYNC, *copy(unix), "--delete", "--delete-delay", "--backup", f"--backup-dir={older}", "--partial",
            "--no-inc-recursive", "--info=progress2,name0", "--outbuf=L", *([] if settings else ["--filter=P /.*"]),
            *rules(settings), "--", f"{home}/", f"{goal / 'files'}/"]


def restore_command(top, unix, home=None):
    """Brings back what is missing and leaves everything else alone."""
    home = Path(home or Path.home())
    return [*GENTLE, RSYNC, *copy(unix), "--ignore-existing", "--no-inc-recursive", "--info=progress2,name0", "--outbuf=L",
            "--", f"{place(top, home) / 'files'}/", f"{home}/"]


def need(command, run):
    """Bytes that a command would copy."""
    plain = command[command.index(RSYNC):]
    text = run([plain[0], "--dry-run", "--stats", *[a for a in plain[1:] if not a.startswith("--info")]], 600)[1]
    match = re.search(r"Total transferred file size: ([\d,.]+)", text)
    return int(re.sub(r"\D", "", match[1])) if match else 0


def percent(line):
    match = re.match(r"\s*[\d,.]+\s+(\d{1,3})%\s", line)
    return min(100, int(match[1])) if match else None


def result(code, errors):
    """None if everything was copied, else what to tell the user."""
    if code in (0, 24):                          # 24: a file disappeared while copying, such as a browser's
        return None
    if code == 11 or any("No space left" in e for e in errors):
        return "The drive is full. Free some space on it, for example in the folder “older”."
    files = [e for e in errors if "rsync: " in e]
    if code == 23 and files:
        # rsync names its temporary file: .NAME.a1B2c3
        names = [re.sub(r"^\.(.+)\.\w{6}$", r"\1", m[1].rsplit("/", 1)[-1]) for m in (re.search(r'"(.+?)"', e) for e in files) if m]
        return (f"{len(files)} file{'s' if len(files) > 1 else ''} could not be copied, for example: {', '.join(names[:3])}. "
                "Everything else was. Drives made for Windows do not take every file name, and FAT32 no file over 4 GB.")
    return "The copy stopped. Is the drive still connected?"


def finish(top, home=None, now=None):
    """Note the time of a finished backup."""
    (place(top, home) / "backup.json").write_text(json.dumps({"time": int(now or time.time()), "id": own_id(home)}), encoding="utf-8")


def flush(top):
    subprocess.run(["/usr/bin/sync", "-f", str(top)], timeout=900, check=False)
