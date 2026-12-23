#!/usr/bin/env python3
"""Vortex game library detection. On demand only, read-only.

Finds games the user already has installed — Steam (including extra
library folders), Lutris, Heroic/Legendary (Epic), Minigalaxy (GOG) and
native Linux games from .desktop files — by reading their existing
manifests. Nothing is downloaded, launched, indexed in the background
or sent anywhere; every parser is size-bounded, treats files as data
(never executes or evaluates them) and degrades to "no games from this
source" instead of raising.
"""
import json
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

MAX_FILE = 1024 * 1024        # manifests larger than 1 MiB are skipped
MAX_ENTRIES = 2000            # hard cap across all sources
SOURCES = ("steam", "lutris", "epic", "gog", "native")


@dataclass
class GameEntry:
    title: str
    source: str
    path: str = ""
    size_bytes: int = 0
    app_id: str = ""

    def to_dict(self):
        return {"title": self.title, "source": self.source,
                "path": self.path, "size_bytes": self.size_bytes,
                "app_id": self.app_id}


def _read_text(path):
    try:
        if path.is_symlink() or not path.is_file() \
                or path.stat().st_size > MAX_FILE:
            return ""
        return path.read_text(errors="replace")
    except OSError:
        return ""


def _field(text, key):
    match = re.search(r'"%s"\s+"([^"]*)"' % re.escape(key), text,
                      re.IGNORECASE)
    return match.group(1).strip() if match else ""


def _steam_libraries(home):
    """Steam root folders plus extra libraries from libraryfolders.vdf."""
    roots = [home / ".steam/steam", home / ".local/share/Steam",
             home / ".var/app/com.valvesoftware.Steam/.local/share/Steam",
             home / ".var/app/com.valvesoftware.Steam/.steam/steam"]
    libraries, seen = [], set()
    for root in roots:
        candidates = [root]
        for relative in ("steamapps/libraryfolders.vdf",
                         "config/libraryfolders.vdf"):
            text = _read_text(root / relative)
            candidates += [Path(p) for p in
                           re.findall(r'"path"\s+"([^"]+)"', text)]
        for candidate in candidates:
            key = str(candidate)
            if key not in seen and (candidate / "steamapps").is_dir():
                seen.add(key)
                libraries.append(candidate)
    return libraries


def _steam_games(home):
    entries = []
    for library in _steam_libraries(home):
        steamapps = library / "steamapps"
        try:
            manifests = sorted(steamapps.glob("appmanifest_*.acf"))
        except OSError:
            continue
        for manifest in manifests[:MAX_ENTRIES]:
            text = _read_text(manifest)
            title = _field(text, "name")
            install_dir = _field(text, "installdir")
            if not title or not install_dir \
                    or "/" in install_dir or install_dir in (".", ".."):
                continue
            path = steamapps / "common" / install_dir
            if not path.is_dir():
                continue  # manifest without files = not installed
            size = _field(text, "SizeOnDisk")
            entries.append(GameEntry(
                title=title[:120], source="steam", path=str(path),
                size_bytes=int(size) if size.isdigit() else 0,
                app_id=_field(text, "appid")[:20]))
    return entries


def _lutris_games(home):
    entries = []
    for relative in (".local/share/lutris/pga.db",
                     ".var/app/net.lutris.Lutris/data/lutris/pga.db"):
        entries += _lutris_database(home / relative)
    return entries


def _lutris_database(db_path):
    if db_path.is_symlink() or not db_path.is_file():
        return []
    entries = []
    try:
        db = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True,
                             timeout=2)
        try:
            db.execute("PRAGMA trusted_schema=OFF")
            rows = db.execute(
                "SELECT name, slug, directory FROM games "
                "WHERE installed=1 LIMIT ?", (MAX_ENTRIES,)).fetchall()
        finally:
            db.close()
    except sqlite3.Error:
        return []
    for name, slug, directory in rows:
        if isinstance(name, str) and name.strip():
            entries.append(GameEntry(
                title=name.strip()[:120], source="lutris",
                path=str(directory or "")[:500],
                app_id=str(slug or "")[:80]))
    return entries


def _epic_games(home):
    """Heroic uses Legendary; its installed.json lists Epic installs."""
    entries = []
    flatpak = ".var/app/com.heroicgameslauncher.hgl/config/"
    for relative in (".config/legendary/installed.json",
                     ".config/heroic/legendaryConfig/legendary/installed.json",
                     flatpak + "legendary/installed.json",
                     flatpak + "heroic/legendaryConfig/legendary/installed.json"):
        text = _read_text(home / relative)
        if not text:
            continue
        try:
            data = json.loads(text)
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        for app_id, info in list(data.items())[:MAX_ENTRIES]:
            if not isinstance(info, dict):
                continue
            title = info.get("title") or info.get("app_name") or ""
            if isinstance(title, str) and title.strip():
                entries.append(GameEntry(
                    title=title.strip()[:120], source="epic",
                    path=str(info.get("install_path") or "")[:500],
                    app_id=str(app_id)[:80]))
    return entries


def _json(path):
    try:
        return json.loads(_read_text(path) or "null")
    except ValueError:
        return None


def _heroic_gog_games(home):
    """GOG games installed by Heroic: ids in one file, names in another."""
    entries = []
    for base in (home / ".config/heroic",
                 home / ".var/app/com.heroicgameslauncher.hgl/config/heroic"):
        installed = _json(base / "gog_store/installed.json")
        library = _json(base / "store_cache/gog_library.json")
        installed = installed.get("installed") if isinstance(installed, dict) else None
        library = library.get("games") if isinstance(library, dict) else None
        titles = {str(g.get("app_name")): g.get("title") for g in library or []
                  if isinstance(g, dict)}
        for item in (installed if isinstance(installed, list) else [])[:MAX_ENTRIES]:
            if not isinstance(item, dict) or item.get("is_dlc"):
                continue
            app_id, path = str(item.get("appName") or ""), str(item.get("install_path") or "")
            title = titles.get(app_id) or Path(path).name
            if app_id and isinstance(title, str) and title.strip():
                entries.append(GameEntry(title=title.strip()[:120], source="gog",
                                         path=path[:500], app_id=app_id[:80]))
    return entries


def _gog_games(home):
    """Minigalaxy: games are folders under its configured install dir."""
    install_dir = home / "GOG Games"
    text = _read_text(home / ".config/minigalaxy/config.json")
    if text:
        try:
            config = json.loads(text)
            configured = config.get("install_dir") \
                if isinstance(config, dict) else None
            if isinstance(configured, str) and configured.strip():
                install_dir = Path(configured).expanduser()
        except ValueError:
            pass
    entries = []
    try:
        children = sorted(install_dir.iterdir())
    except OSError:
        return entries
    for child in children[:MAX_ENTRIES]:
        try:
            if child.is_dir() and not child.is_symlink():
                entries.append(GameEntry(title=child.name[:120],
                                         source="gog", path=str(child)))
        except OSError:
            continue
    return entries


def _native_games(root):
    entries = []
    applications = Path(root) / "usr/share/applications"
    try:
        files = sorted(applications.glob("*.desktop"))
    except OSError:
        return entries
    for desktop in files[:MAX_ENTRIES]:
        text = _read_text(desktop)
        if not text:
            continue
        categories = ""
        name = ""
        in_entry = False
        for line in text.splitlines():
            line = line.strip()
            if line.startswith("["):
                in_entry = line == "[Desktop Entry]"
            elif in_entry and line.startswith("Categories="):
                categories = line.split("=", 1)[1]
            elif in_entry and line.startswith("Name=") and not name:
                name = line.split("=", 1)[1].strip()
        if name and "Game" in categories.split(";"):
            entries.append(GameEntry(title=name[:120], source="native",
                                     path=str(desktop),
                                     app_id=desktop.stem[:80]))
    return entries


def scan_library(home=None, root="/"):
    """All detected installed games, deduplicated and sorted.

    Read-only and on demand; a broken source never hides the others.
    """
    home = Path(home) if home is not None else Path.home()
    found = []
    for parser in (_steam_games, _lutris_games, _epic_games, _heroic_gog_games,
                   _gog_games):
        try:
            found += parser(home)
        except Exception:  # one bad source must not break the library
            continue
    try:
        found += _native_games(root)
    except Exception:
        pass
    entries, seen = [], set()
    for entry in found:
        key = (entry.source, entry.title.casefold())
        if key in seen:
            continue
        seen.add(key)
        entries.append(entry)
        if len(entries) >= MAX_ENTRIES:
            break
    return sorted(entries, key=lambda e: (e.source, e.title.casefold()))


def format_library(entries, limit=100):
    counts = {source: 0 for source in SOURCES}
    for entry in entries:
        counts[entry.source] = counts.get(entry.source, 0) + 1
    summary = " · ".join(f"{source} {counts[source]}"
                         for source in SOURCES if counts[source])
    lines = [f"Installed games found: {len(entries)}"
             + (f" ({summary})" if summary else ""),
             "Detected on demand from existing manifests; "
             "nothing was downloaded or launched.", ""]
    labels = {"steam": "Steam", "lutris": "Lutris", "epic": "Epic",
              "gog": "GOG", "native": "Native"}
    for entry in entries[:limit]:
        size = (f" · {entry.size_bytes / 1024**3:.1f} GiB"
                if entry.size_bytes else "")
        lines.append(f"{labels.get(entry.source, entry.source)}: "
                     f"{entry.title}{size}")
    if len(entries) > limit:
        lines.append(f"…and {len(entries) - limit} more")
    if not entries:
        lines.append("No installed games detected yet. Install Steam, "
                     "Minigalaxy, Heroic or Lutris games, or run a "
                     "Windows .exe with Wine.")
    return "\n".join(lines)


if __name__ == "__main__":
    print(format_library(scan_library()))
