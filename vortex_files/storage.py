"""Storage page: what fills a drive, measured for real.

Sizes come from a du-style walk (allocated blocks, hard links counted once,
never crossing into another drive) and the drive totals from statvfs. The
result is cached with its time so the page opens instantly and says how old
the numbers are ("Updated 18:40"). Nothing is estimated: what can't be
measured is shown as such, never as a made-up number.
"""
import json
import os
import re
import time
from dataclasses import dataclass
from pathlib import Path

from . import drives, places

CATEGORIES = [  # key, row name, colour (segment bar and dot)
    ("system", "Vortex system", "#E5203A"),
    ("snapshots", "Snapshots", "#8E7F83"),
    ("ai", "AI models", "#B57BFF"),
    ("games", "Games", "#FF9F43"),
    ("captures", "Streaming captures", "#FF6B9A"),
    ("media", "Media", "#4CD787"),
    ("documents", "Documents", "#4C9DFF"),
    ("other", "Everything else", "#C8B8BC"),
    ("free", "Free space", "#4A3A3F"),
]
NAMES = {key: name for key, name, _ in CATEGORIES}
COLORS = {key: color for key, _, color in CATEGORIES}
SYSTEM_ROOTS = ("/usr", "/boot", "/etc", "/opt", "/var", "/srv")
# OBS's default recording names, e.g. "2026-12-30 18-40-02.mkv" (Vortex's OBS profile records into Videos).
OBS_NAME = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}-\d{2}-\d{2}(-\d+)?\.(mkv|mp4|mov|flv|ts)$", re.I)
SNAPSHOT_NOTE = ("Restore points share blocks with the system, so they only take the space of what changed "
                 "since. Btrfs can count that only with quotas switched on: not measured.")


class Cancelled(Exception):
    pass


@dataclass
class Root:
    path: str
    category: str
    label: str = None
    top_rule: object = None      # f(file name) -> (category, label) | None, for files directly in this folder


def obs_rule(name):
    return ("captures", None) if OBS_NAME.match(name) else None


def loose_rule(name):
    return ("other", "loose")


def game_dirs(home, library=None):
    """[(title, folder)] of installed games: Vortex's game library scan, ~/Games and Steam's common folder."""
    home = Path(home)
    found, seen = [], set()

    def add(title, path):
        path = os.path.normpath(str(path))
        if path not in seen and os.path.isdir(path):
            seen.add(path)
            found.append((title, path))

    if library is None:
        try:
            import vortex_library
            library = vortex_library.scan_library
        except ImportError:
            library = None
    if library:
        try:
            for entry in library(home):
                if entry.source != "native" and entry.path:
                    add(entry.title, entry.path)
        except Exception:   # a broken launcher file must not break the storage page
            pass
    for folder in (home / "Games", home / ".local/share/Steam/steamapps/common"):
        try:
            for item in sorted(os.scandir(folder), key=lambda i: i.name.casefold()):
                if item.is_dir(follow_symlinks=False) and not item.name.startswith("."):
                    add(item.name, item.path)
        except OSError:
            continue
    return found


def plan(home, dirs=None, libraries=None, games=(), system_roots=SYSTEM_ROOTS):
    """Folders to measure and the category each one counts for. First claim on a folder wins."""
    home = Path(home)
    dirs = dirs or places.user_dirs(home)
    libraries = libraries or places.library_paths(home, None, dirs)
    videos = str(dirs["VIDEOS"])
    roots = [Root(path, "system") for path in system_roots]
    roots.append(Root(str(libraries["ai"]), "ai"))
    roots += [Root(path, "games", title) for title, path in games]
    if str(libraries["captures"]) != videos:
        roots.append(Root(str(libraries["captures"]), "captures"))
    roots.append(Root(str(libraries["streaming"]), "captures", "Streaming library"))
    roots += [Root(str(dirs["PICTURES"]), "media"), Root(str(dirs["MUSIC"]), "media"),
              Root(videos, "media", top_rule=obs_rule)]
    roots += [Root(str(dirs[key]), "documents") for key in ("DOCUMENTS", "DESKTOP", "DOWNLOAD")]
    roots.append(Root(str(home), "other", "home", top_rule=loose_rule))
    unique, seen = [], set()
    for root in roots:
        key = os.path.normpath(root.path)
        if key not in seen:
            seen.add(key)
            root.path = key
            unique.append(root)
    return unique


def disk_bytes(info):
    blocks = getattr(info, "st_blocks", None)
    return blocks * 512 if blocks is not None else info.st_size


def measure_roots(roots, skip=(), cancelled=None):
    """({(category, label): bytes}, [folders that could not be read])."""
    sizes, unreadable, seen = {}, [], set()
    claimed = {os.path.normpath(r.path) for r in roots}
    skip = {os.path.normpath(p) for p in skip}
    for root in roots:
        top = os.path.normpath(root.path)
        if top in skip or not os.path.isdir(top):
            continue
        default = (root.category, root.label)
        stack = [top]
        while stack:
            if cancelled and cancelled():
                raise Cancelled()
            folder = stack.pop()
            try:
                with os.scandir(folder) as it:
                    items = list(it)
            except OSError:
                unreadable.append(folder)
                continue
            for item in items:
                try:
                    info = item.stat(follow_symlinks=False)
                    is_dir = item.is_dir(follow_symlinks=False)
                except OSError:
                    continue
                key = default
                if is_dir:
                    path = os.path.normpath(item.path)
                    if path in claimed or path in skip:
                        continue
                    stack.append(path)
                else:
                    if folder == top and root.top_rule:
                        key = root.top_rule(item.name) or default
                    if info.st_nlink > 1:
                        inode = (info.st_dev, info.st_ino)
                        if inode in seen:
                            continue
                        seen.add(inode)
                sizes[key] = sizes.get(key, 0) + disk_bytes(info)
    return sizes, unreadable


def build_report(volume, sizes, unreadable=(), measured_at=None, btrfs=None):
    """Rows for the page. volume: dict with name, point, kind, fstype, total, used, free."""
    total, used, free = volume["total"], volume["used"], volume["free"]
    btrfs = volume.get("fstype") == "btrfs" if btrfs is None else btrfs
    measured = sum(sizes.values())
    rows = []
    for key in ("system", "snapshots", "ai", "games", "captures", "media", "documents"):
        if key == "snapshots":
            if btrfs:
                rows.append(row(key, None, SNAPSHOT_NOTE))
            else:
                rows.append(row(key, 0, "No Btrfs restore points on this filesystem."))
            continue
        parts = {label: size for (cat, label), size in sizes.items() if cat == key}
        children = []
        named = sorted(((label, size) for label, size in parts.items() if label), key=lambda item: -item[1])
        if key == "games" or len(named) > 0:
            children = [row(key, size, name=label) for label, size in named if size > 0]
        rows.append(row(key, sum(parts.values()), children=children))
    home_other = sizes.get(("other", "home"), 0)
    loose = sizes.get(("other", "loose"), 0)
    elsewhere = sizes.get(("other", "drive"), 0)
    unmeasured = max(0, used - measured)
    notes = []
    if unreadable:
        notes.append(f"{len(unreadable)} folder{'s' if len(unreadable) != 1 else ''} couldn't be read without "
                     "admin rights; their space is in 'Not measured'.")
    if measured > used:
        notes.append("Files add up to more than the drive reports as used (compression or shared blocks).")
    children = [row("other", loose, name="Files not in a folder"),
                row("other", home_other, name="Other folders in Home (app data, caches, settings)")]
    if elsewhere:
        children.append(row("other", elsewhere, name="Other folders on this drive"))
    children.append(row("other", unmeasured, name="Not measured (system files Vortex can't read, other folders)"))
    rows.append(row("other", home_other + loose + elsewhere + unmeasured, " ".join(notes) or None, children=children))
    rows.append(row("free", free))
    return {"volume": dict(volume), "rows": rows, "measured_at": measured_at or time.time(),
            "unreadable": list(unreadable)[:50], "total": total, "used": used, "free": free}


def row(key, size, note=None, children=(), name=None):
    return {"key": key, "name": name or NAMES[key], "color": COLORS[key], "size": size, "note": note,
            "children": list(children)}


def segments(report, minimum=0.004):
    """[(key, colour, fraction of the drive)] for the bar; tiny parts are dropped, nothing is invented."""
    total = report["total"] or 1
    parts = [(r["key"], r["color"], r["size"] / total) for r in report["rows"] if r["size"]]
    scale = sum(f for _, _, f in parts)
    if scale > 1:
        parts = [(k, c, f / scale) for k, c, f in parts]
    return [p for p in parts if p[2] >= minimum]


def updated_text(ts, now=None):
    now = now if now is not None else time.time()
    then = time.localtime(ts)
    if then[:3] == time.localtime(now)[:3]:
        return time.strftime("Updated %H:%M", then)
    return time.strftime("Updated %d %b %H:%M", then)


def cache_path(home, point):
    name = re.sub(r"[^A-Za-z0-9]+", "-", point).strip("-") or "root"
    return Path(home) / ".cache/vortex" / f"storage-{name}.json"


def save_cache(home, report):
    path = cache_path(home, report["volume"]["point"])
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report), encoding="utf-8")
    os.replace(tmp, path)


def load_cache(home, point):
    try:
        report = json.loads(cache_path(home, point).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return report if isinstance(report, dict) and "rows" in report else None


def volume_dict(volume):
    return {"name": volume.name, "point": volume.point, "kind": volume.kind, "fstype": volume.fstype,
            "source": volume.source, "total": volume.total, "used": volume.used, "free": volume.free}


def measure(volume, home=None, mounts=None, games=None, system_roots=SYSTEM_ROOTS, cancelled=None,
            statvfs=None):
    """Measure one drive (a drives.Volume) and cache the report."""
    home = Path(home or Path.home())
    mounts = drives.read_mounts() if mounts is None else mounts
    try:
        volume.total, volume.free, volume.used = drives.usage(volume.point, statvfs)
    except (OSError, AttributeError):
        pass
    dirs = places.user_dirs(home)
    libraries = places.library_paths(home, places.load_config(home), dirs)
    games = game_dirs(home) if games is None else games
    roots = plan(home, dirs, libraries, games, system_roots if volume.kind == "system" else ())
    if volume.kind != "system":
        roots.insert(0, Root(volume.point, "other", "drive"))
    on_drive = []
    for root in roots:
        where = drives.volume_for(root.path, mounts) if mounts else None
        if where is None or where.source == volume.source or where.point == volume.point:
            on_drive.append(root)
    skip = drives.other_mounts(mounts, volume.source) if mounts else set()
    sizes, unreadable = measure_roots(on_drive, skip, cancelled)
    report = build_report(volume_dict(volume), sizes, unreadable)
    try:
        save_cache(home, report)
    except OSError:
        pass
    return report
