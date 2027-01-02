"""freedesktop.org Trash (the same Trash PCManFM, GNOME and KDE use).

Vortex Files never deletes permanently: Delete moves to the Trash, after a
confirmation in the window. Files on another drive go to that drive's
.Trash-UID folder, so trashing is always a rename and never a copy + delete.
If a drive has no usable Trash (read-only, no permission) trashing fails with
an error and the file stays where it is.
"""
import configparser
import os
import stat
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, unquote

from . import fsops


class TrashError(OSError):
    pass


@dataclass
class TrashItem:
    name: str
    trashed: str
    original: str
    deleted: float
    info: str


def home_trash(home=None, data_home=None):
    home = Path(home or Path.home())
    return Path(data_home or os.environ.get("XDG_DATA_HOME") or home / ".local/share") / "Trash"


def _uid():
    return os.getuid() if hasattr(os, "getuid") else 0


def _existing_ancestor(path):
    path = Path(path)
    while not path.exists() and path.parent != path:
        path = path.parent
    return path


def mount_top(path, ismount=os.path.ismount):
    path = Path(os.path.abspath(path))
    while not ismount(str(path)) and path.parent != path:
        path = path.parent
    return path


def trash_for(path, home=None, data_home=None, uid=None):
    """(trash folder, topdir or None). topdir is set for a per-drive trash."""
    uid = _uid() if uid is None else uid
    own = home_trash(home, data_home)
    if os.lstat(path).st_dev == os.stat(_existing_ancestor(own)).st_dev:
        return own, None
    top = mount_top(os.path.dirname(os.path.abspath(path)))
    shared = top / ".Trash"
    try:
        info = os.lstat(shared)
        if stat.S_ISDIR(info.st_mode) and not stat.S_ISLNK(info.st_mode) and info.st_mode & stat.S_ISVTX:
            return shared / str(uid), top
    except OSError:
        pass
    return top / f".Trash-{uid}", top


def _prepare(trash):
    for sub in ("files", "info"):
        (trash / sub).mkdir(mode=0o700, parents=True, exist_ok=True)


def move_to_trash(path, home=None, data_home=None, now=None, uid=None):
    """Move one file or folder to the Trash. Returns the TrashItem."""
    path = os.path.abspath(str(path))
    if not os.path.lexists(path):
        raise FileNotFoundError(path)
    trash, top = trash_for(path, home, data_home, uid)
    try:
        _prepare(trash)
    except OSError as error:
        raise TrashError(f"This drive has no Trash Vortex can use ({error.strerror or error}). "
                         "Nothing was deleted.") from error
    name = os.path.basename(path.rstrip("/")) or "item"
    stored = top and os.path.relpath(path, top) or path
    stamp = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(now or time.time()))
    body = f"[Trash Info]\nPath={quote(stored, safe='/')}\nDeletionDate={stamp}\n"
    for number in range(1, 10000):
        stem, ext = fsops.split_ext(name)
        candidate = name if number == 1 else f"{stem}.{number}{ext}"
        info = trash / "info" / (candidate + ".trashinfo")
        try:
            fd = os.open(info, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        except FileExistsError:
            continue
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(body)
        target = trash / "files" / candidate
        if os.path.lexists(target):
            os.unlink(info)
            continue
        try:
            os.rename(path, target)
        except OSError as error:
            os.unlink(info)
            raise TrashError(f"Couldn't move “{name}” to the Trash ({error.strerror or error}). "
                             "Nothing was deleted.") from error
        return TrashItem(candidate, str(target), path, now or time.time(), str(info))
    raise TrashError("Trash is full of items with this name.")


def read_info(info_path, top=None):
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(Path(info_path).read_text(encoding="utf-8", errors="replace"))
        section = parser["Trash Info"]
        original = unquote(section.get("Path", ""))
    except (OSError, KeyError, configparser.Error):
        return None
    if top and not original.startswith("/"):
        original = str(Path(top) / original)
    try:
        deleted = time.mktime(time.strptime(section.get("DeletionDate", ""), "%Y-%m-%dT%H:%M:%S"))
    except ValueError:
        deleted = 0.0
    return original, deleted


def list_trash(home=None, data_home=None, extra=()):
    """Items in the home Trash, plus per-drive trashes given as (trash folder, topdir)."""
    found = []
    for trash, top in [(home_trash(home, data_home), None), *extra]:
        info_dir = Path(trash) / "info"
        try:
            names = sorted(os.listdir(info_dir))
        except OSError:
            continue
        for info_name in names:
            if not info_name.endswith(".trashinfo"):
                continue
            name = info_name[:-len(".trashinfo")]
            trashed = Path(trash) / "files" / name
            meta = read_info(info_dir / info_name, top)
            if meta is None or not os.path.lexists(trashed):
                continue
            found.append(TrashItem(name, str(trashed), meta[0], meta[1], str(info_dir / info_name)))
    return sorted(found, key=lambda item: item.deleted, reverse=True)


def restore(item):
    """Put a trashed item back. A file now in its place is kept; the restored one gets ' (2)'."""
    original = Path(item.original)
    original.parent.mkdir(parents=True, exist_ok=True)
    target = original.parent / fsops.unique_name(original.parent, original.name)
    os.rename(item.trashed, target)
    try:
        os.unlink(item.info)
    except OSError:
        pass
    return str(target)
