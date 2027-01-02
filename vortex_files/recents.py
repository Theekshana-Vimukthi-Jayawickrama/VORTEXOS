"""Recent files for the This PC page and the Recents place.

Reads GTK's ~/.local/share/recently-used.xbel (written by GTK apps, VLC,
Mousepad, and Vortex Files itself). If it is empty, falls back to the newest
files in the user folders. Thumbnails come from the freedesktop.org cache
(~/.cache/thumbnails) when another app already made one.
"""
import hashlib
import os
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, unquote, urlparse

from . import fsops

URI_SAFE = "/!$&'()*+,;=:@-._~"


def path_to_uri(path):
    text = str(path)
    if text.startswith("/"):
        return "file://" + quote(text, safe=URI_SAFE)
    return Path(path).resolve().as_uri()


def uri_to_path(uri):
    parsed = urlparse(uri)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        return None
    raw = unquote(parsed.path)
    if os.name == "nt" and len(raw) > 2 and raw[0] == "/" and raw[2] == ":":
        return raw[1:].replace("/", "\\")
    return raw


def _timestamp(text):
    if not text:
        return 0.0
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def parse_xbel(text):
    """[(path, time used)] newest first; non-file URIs are skipped."""
    try:
        root = ET.fromstring(text)
    except ET.ParseError:
        return []
    found = {}
    for mark in root.iter("bookmark"):
        path = uri_to_path(mark.get("href", ""))
        if not path:
            continue
        used = max(_timestamp(mark.get("visited")), _timestamp(mark.get("modified")), _timestamp(mark.get("added")))
        found[path] = max(used, found.get(path, 0.0))
    return sorted(found.items(), key=lambda item: item[1], reverse=True)


def newest_in(folders, limit=24, max_depth=1):
    found = []
    for folder in folders:
        stack = [(str(folder), 0)]
        while stack:
            current, depth = stack.pop()
            try:
                items = list(os.scandir(current))
            except OSError:
                continue
            for item in items:
                if item.name.startswith("."):
                    continue
                try:
                    if item.is_dir(follow_symlinks=False):
                        if depth < max_depth:
                            stack.append((item.path, depth + 1))
                    elif item.is_file():
                        found.append((item.path, item.stat().st_mtime))
                except OSError:
                    continue
    return sorted(found, key=lambda item: item[1], reverse=True)[:limit]


def recent_files(home, limit=12, xbel_text=None, fallback_folders=None):
    """Entries of recently used files that still exist, newest first."""
    home = Path(home)
    if xbel_text is None:
        try:
            xbel_text = (home / ".local/share/recently-used.xbel").read_text(encoding="utf-8", errors="replace")
        except OSError:
            xbel_text = ""
    items = parse_xbel(xbel_text) if xbel_text else []
    if not items and fallback_folders:
        items = newest_in(fallback_folders, limit * 2)
    result = []
    for path, used in items:
        entry = fsops.entry_for(path)
        if entry is None or entry.is_dir:
            continue
        entry.mtime = used or entry.mtime
        result.append(entry)
        if len(result) >= limit:
            break
    return result


def thumbnail_path(path, home=None, cache=None):
    """An existing freedesktop.org thumbnail for path, or None (never generates one)."""
    home = Path(home or Path.home())
    cache = Path(cache or os.environ.get("XDG_CACHE_HOME") or home / ".cache") / "thumbnails"
    name = hashlib.md5(path_to_uri(path).encode()).hexdigest() + ".png"
    try:
        mtime = os.stat(path).st_mtime
    except OSError:
        return None
    for size in ("x-large", "large", "normal"):
        candidate = cache / size / name
        try:
            if candidate.stat().st_mtime >= mtime - 1:
                return str(candidate)
        except OSError:
            continue
    return None


def add_recent_xbel(home, path, now=None):
    """Record a file opened in Vortex Files when GTK's RecentManager is not there (tests, CLI)."""
    home = Path(home)
    target = home / ".local/share/recently-used.xbel"
    stamp = datetime.fromtimestamp(now or time.time(), timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000000Z")
    uri = path_to_uri(path)
    try:
        root = ET.fromstring(target.read_text(encoding="utf-8"))
    except (OSError, ET.ParseError):
        root = ET.Element("xbel", version="1.0")
    for mark in root.findall("bookmark"):
        if mark.get("href") == uri:
            mark.set("modified", stamp)
            mark.set("visited", stamp)
            break
    else:
        ET.SubElement(root, "bookmark", href=uri, added=stamp, modified=stamp, visited=stamp)
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text('<?xml version="1.0" encoding="UTF-8"?>\n' + ET.tostring(root, encoding="unicode"),
                   encoding="utf-8")
    os.replace(tmp, target)
