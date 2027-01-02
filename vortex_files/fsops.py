"""Folder listing, sorting, breadcrumbs, back/forward history and file operations.

Nothing here deletes: removing a file is trash.move_to_trash().
"""
import os
import shutil
import stat
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import places

KINDS = {
    "image": ("png jpg jpeg gif webp avif heic heif bmp tif tiff svg ico"),
    "video": ("mp4 mkv webm avi mov flv wmv m4v mpg mpeg ts"),
    "audio": ("mp3 flac ogg oga opus wav m4a aac wma"),
    "document": ("pdf doc docx odt rtf xls xlsx ods ppt pptx odp epub"),
    "text": ("txt md log csv ini conf cfg json xml yaml yml toml"),
    "code": ("py sh c h cpp hpp rs go js ts html css java lua"),
    "archive": ("zip 7z rar tar gz tgz xz bz2 zst"),
    "disk-image": ("iso img qcow2 vdi vmdk"),
    "program": ("exe msi appimage deb flatpakref bat"),
}
EXTENSIONS = {ext: kind for kind, names in KINDS.items() for ext in names.split()}
KIND_NAMES = {"folder": "Folder", "image": "Picture", "video": "Video", "audio": "Music", "document": "Document",
              "text": "Text", "code": "Code", "archive": "Archive", "disk-image": "Disk image",
              "program": "Program", "link": "Shortcut", "file": "File"}
SORT_KEYS = ("name", "modified", "size", "kind")


@dataclass
class Entry:
    name: str
    path: str
    is_dir: bool
    size: int = 0
    mtime: float = 0.0
    kind: str = "file"
    hidden: bool = False
    is_link: bool = False
    readable: bool = True

    @property
    def kind_name(self):
        return KIND_NAMES.get(self.kind, "File")


def kind_of(name, is_dir=False):
    if is_dir:
        return "folder"
    ext = name.rsplit(".", 1)[-1].lower() if "." in name.strip(".") else ""
    return EXTENSIONS.get(ext, "file")


def entry_for(path):
    path = str(path)
    name = os.path.basename(path.rstrip("/\\")) or path
    try:
        info = os.lstat(path)
    except OSError:
        return None
    is_link = stat.S_ISLNK(info.st_mode)
    if is_link:
        try:
            info = os.stat(path)
        except OSError:          # broken link: still listed so it can be trashed
            return Entry(name, path, False, 0, 0.0, "link", name.startswith("."), True, False)
    is_dir = stat.S_ISDIR(info.st_mode)
    return Entry(name, path, is_dir, 0 if is_dir else info.st_size, info.st_mtime, kind_of(name, is_dir),
                 name.startswith(".") or name.endswith("~"), is_link, os.access(path, os.R_OK))


def list_dir(path, show_hidden=False):
    """Entries of a folder. Raises OSError (e.g. PermissionError) for the caller to show."""
    found = []
    with os.scandir(path) as it:
        for item in it:
            entry = entry_for(item.path)
            if entry and (show_hidden or not entry.hidden):
                found.append(entry)
    return found


def sort_entries(entries, key="name", reverse=False, folders_first=True):
    if key not in SORT_KEYS:
        key = "name"
    getters = {"name": lambda e: e.name.casefold(), "modified": lambda e: e.mtime,
               "size": lambda e: e.size, "kind": lambda e: (e.kind_name, e.name.casefold())}
    ordered = sorted(entries, key=lambda e: (getters[key](e), e.name.casefold()), reverse=reverse)
    if folders_first:
        ordered = [e for e in ordered if e.is_dir] + [e for e in ordered if not e.is_dir]
    return ordered


def human_size(n):
    """Decimal units like the drive makers and Settings (1 GB = 1000**3 bytes)."""
    if n is None:
        return "—"
    n = float(n)
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if abs(n) < 1000 or unit == "TB":
            if unit == "bytes":
                return f"{int(n)} byte" + ("" if int(n) == 1 else "s")
            return f"{n:.1f} {unit}" if n < 100 else f"{n:.0f} {unit}"
        n /= 1000
    return f"{n:.0f} TB"


def format_date(ts, now=None):
    if not ts:
        return "—"
    now = now if now is not None else time.time()
    then, today = time.localtime(ts), time.localtime(now)
    clock = time.strftime("%H:%M", then)
    if then[:3] == today[:3]:
        return f"Today {clock}"
    if time.localtime(now - 86400)[:3] == then[:3]:
        return f"Yesterday {clock}"
    if then.tm_year == today.tm_year:
        return time.strftime("%d %b ", then) + clock
    return time.strftime("%d %b %Y", then)


def breadcrumbs(location, home, root_name="Vortex"):
    """[(label, location)] for the breadcrumb pill; This PC is always first."""
    crumbs = [("This PC", places.THIS_PC)]
    if places.is_virtual(location):
        if location != places.THIS_PC:
            crumbs.append((places.title_for(location, home), location))
        return crumbs
    path, home = Path(location), Path(home)
    try:
        rest = path.relative_to(home).parts
        base, label = home, "Home"
    except ValueError:
        anchor = Path(path.anchor or "/")
        rest = path.relative_to(anchor).parts
        base, label = anchor, root_name
    crumbs.append((label, str(base)))
    for part in rest:
        base = base / part
        crumbs.append((part, str(base)))
    return crumbs


def parent(location, home):
    """Where Up goes: the parent folder, and This PC above the root or from a page."""
    if places.is_virtual(location):
        return None if location == places.THIS_PC else places.THIS_PC
    path = Path(location)
    if path.parent == path:
        return places.THIS_PC
    return str(path.parent)


@dataclass
class History:
    """Back/forward list of one tab."""
    current: str
    back_stack: list = field(default_factory=list)
    forward_stack: list = field(default_factory=list)

    def visit(self, location):
        if location == self.current:
            return False
        self.back_stack.append(self.current)
        self.forward_stack.clear()
        self.current = location
        return True

    def back(self):
        if not self.back_stack:
            return None
        self.forward_stack.append(self.current)
        self.current = self.back_stack.pop()
        return self.current

    def forward(self):
        if not self.forward_stack:
            return None
        self.back_stack.append(self.current)
        self.current = self.forward_stack.pop()
        return self.current

    @property
    def can_back(self):
        return bool(self.back_stack)

    @property
    def can_forward(self):
        return bool(self.forward_stack)


def valid_name(name):
    name = name.strip()
    return bool(name) and name not in (".", "..") and "/" not in name and "\0" not in name


def split_ext(name):
    """('photo', '.jpg'), ('backup', '.tar.gz'), ('.bashrc', '')."""
    for double in (".tar.gz", ".tar.xz", ".tar.zst", ".tar.bz2"):
        if name.lower().endswith(double) and len(name) > len(double):
            return name[:-len(double)], name[-len(double):]
    cut = name.rfind(".")
    return (name[:cut], name[cut:]) if cut > 0 else (name, "")


def unique_name(folder, name):
    """name, or 'name (2).ext', 'name (3).ext'... so nothing is ever overwritten."""
    folder = Path(folder)
    if not os.path.lexists(folder / name):
        return name
    stem, ext = split_ext(name)
    for number in range(2, 10000):
        candidate = f"{stem} ({number}){ext}"
        if not os.path.lexists(folder / candidate):
            return candidate
    raise FileExistsError(name)


def new_folder(folder, name="New folder"):
    path = Path(folder) / unique_name(folder, name)
    path.mkdir()
    return str(path)


def new_text_file(folder, name="New text file.txt"):
    path = Path(folder) / unique_name(folder, name)
    with open(path, "x", encoding="utf-8"):
        pass
    return str(path)


def rename(path, new_name):
    if not valid_name(new_name):
        raise ValueError("A name can't be empty or contain '/'.")
    path = Path(path)
    target = path.with_name(new_name.strip())
    if target == path:
        return str(path)
    if os.path.lexists(target):
        raise FileExistsError(f"“{new_name}” already exists here.")
    os.rename(path, target)
    return str(target)


def inside(child, folder):
    child, folder = os.path.realpath(child), os.path.realpath(folder)
    return child == folder or child.startswith(folder.rstrip(os.sep) + os.sep)


def paste(sources, destination, mode="copy"):
    """Copy or move sources into destination. Returns [(source, new path)].

    Names that exist get ' (2)'; a folder is never pasted into itself.
    Moving onto the same folder is a no-op, copying there makes a duplicate.
    """
    if mode not in ("copy", "move"):
        raise ValueError(mode)
    destination = Path(destination)
    if not destination.is_dir():
        raise NotADirectoryError(str(destination))
    done = []
    for source in sources:
        source = Path(source)
        if source.is_dir() and not source.is_symlink() and inside(destination, source):
            raise ValueError(f"Can't put “{source.name}” inside itself.")
        if mode == "move" and source.parent.resolve() == destination.resolve():
            done.append((str(source), str(source)))
            continue
        target = destination / unique_name(destination, source.name)
        if mode == "move":
            shutil.move(str(source), str(target))
        elif source.is_dir() and not source.is_symlink():
            shutil.copytree(source, target, symlinks=True)
        else:
            shutil.copy2(source, target, follow_symlinks=False)
        done.append((str(source), str(target)))
    return done


def search(root, query, limit=500, max_depth=8, show_hidden=False):
    """Files and folders under root whose name contains query (case-insensitive)."""
    query = query.strip().casefold()
    if not query:
        return []
    found, stack = [], [(str(root), 0)]
    while stack and len(found) < limit:
        folder, depth = stack.pop()
        try:
            with os.scandir(folder) as it:
                items = sorted(it, key=lambda i: i.name.casefold())
        except OSError:
            continue
        for item in items:
            if not show_hidden and item.name.startswith("."):
                continue
            if query in item.name.casefold():
                entry = entry_for(item.path)
                if entry:
                    found.append(entry)
                    if len(found) >= limit:
                        break
            try:
                if depth < max_depth and item.is_dir(follow_symlinks=False):
                    stack.append((item.path, depth + 1))
            except OSError:
                pass
    return found


def folder_count(path):
    try:
        with os.scandir(path) as it:
            return sum(1 for item in it if not item.name.startswith("."))
    except OSError:
        return None


def status_text(count, selected=(), free=None):
    """Win7 status bar: '12 items · 2 selected (4.1 MB) · 45 GB free'."""
    parts = [f"{count} item" + ("" if count == 1 else "s")]
    if selected:
        files = [e for e in selected if not e.is_dir]
        text = f"{len(selected)} selected"
        if files:
            text += f" ({human_size(sum(e.size for e in files))})"
        parts.append(text)
    if free is not None:
        parts.append(f"{human_size(free)} free")
    return "  ·  ".join(parts)


def read_text_preview(path, limit=4096):
    try:
        with open(path, "rb") as handle:
            data = handle.read(limit)
    except OSError:
        return None
    if b"\0" in data:
        return None
    return data.decode("utf-8", "replace")
