"""Sidebar places, user folders, Vortex libraries and the settings file.

Locations are plain strings: a filesystem path, or a "vortex:" name for the
pages that are not folders (This PC, Recents, Network, Trash, a tag).
"""
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path

THIS_PC = "vortex:this-pc"
RECENTS = "vortex:recents"
NETWORK = "vortex:network"
TRASH = "vortex:trash"
TAG_PREFIX = "vortex:tag:"
SEARCH_PREFIX = "vortex:search:"

VIRTUAL_TITLES = {THIS_PC: "This PC", RECENTS: "Recents", NETWORK: "Network", TRASH: "Trash"}

# Folder colours (light, dark) for the glass folder icons and sidebar glyphs.
COLORS = {
    "red": ("#FF5A6E", "#C20F2A"),
    "orange": ("#FFB25C", "#E0670F"),
    "yellow": ("#FFD95C", "#D69A00"),
    "green": ("#6EE7A0", "#13965A"),
    "teal": ("#5EE0D6", "#0E8C86"),
    "blue": ("#6FB2FF", "#1E5FD0"),
    "purple": ("#C49BFF", "#7240D6"),
    "pink": ("#FF8FC8", "#D0327F"),
    "gray": ("#C8B8BC", "#6E5F63"),
}

XDG_DEFAULTS = {"DESKTOP": "Desktop", "DOWNLOAD": "Downloads", "DOCUMENTS": "Documents",
                "PICTURES": "Pictures", "MUSIC": "Music", "VIDEOS": "Videos"}

CONFIG_DEFAULTS = {
    "show_hidden": False,
    "view": "icons",            # icons | list | columns
    "sort": "name",             # name | modified | size | kind
    "sort_reverse": False,
    "preview": False,
    "chrome": "both",           # both | traffic | windows (title bar buttons)
    "libraries": {},            # {"ai": path, "captures": path, "streaming": path}
}


@dataclass(frozen=True)
class Place:
    key: str
    name: str
    location: str
    glyph: str
    color: str
    section: str


def is_virtual(location):
    return str(location).startswith("vortex:")


def user_dirs(home, text=None):
    """XDG user folders from ~/.config/user-dirs.dirs, {KEY: Path}; defaults when missing."""
    home = Path(home)
    result = {key: home / name for key, name in XDG_DEFAULTS.items()}
    if text is None:
        try:
            text = (home / ".config/user-dirs.dirs").read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            text = ""
    for key, value in re.findall(r'^\s*XDG_(\w+)_DIR\s*=\s*"([^"]*)"', text, re.M):
        if key not in result:
            continue
        value = value.replace("$HOME", str(home)).replace("${HOME}", str(home))
        # xdg-user-dirs sets a folder to $HOME to switch it off: keep the default then.
        if os.path.isabs(value) and Path(value) != home:
            result[key] = Path(value)
    return result


def config_path(home):
    return Path(home) / ".config/vortex/files.json"


def load_config(home):
    config = json.loads(json.dumps(CONFIG_DEFAULTS))
    try:
        saved = json.loads(config_path(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return config
    if isinstance(saved, dict):
        for key, default in CONFIG_DEFAULTS.items():
            if key in saved and isinstance(saved[key], type(default)):
                config[key] = saved[key]
    if config["view"] not in ("icons", "list", "columns"):
        config["view"] = "icons"
    if config["chrome"] not in ("both", "traffic", "windows"):
        config["chrome"] = "both"
    return config


def save_config(home, config):
    path = config_path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    clean = {key: config.get(key, default) for key, default in CONFIG_DEFAULTS.items()}
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(clean, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, path)


def library_paths(home, config=None, dirs=None):
    """The three Vortex libraries. Defaults are folders Vortex itself uses:
    AI Mode keeps its files in ~/.local/share/vortex/ai (vortex_ai.folder),
    the OBS profile records into the Videos folder (vortex_stream.videos).
    Streaming has no Vortex folder yet, so it defaults to ~/Streaming and is
    only created when the user asks for it."""
    home = Path(home)
    dirs = dirs or user_dirs(home)
    chosen = dict((config or {}).get("libraries") or {})
    defaults = {"ai": home / ".local/share/vortex/ai", "captures": dirs["VIDEOS"], "streaming": home / "Streaming"}
    return {key: Path(chosen[key]).expanduser() if isinstance(chosen.get(key), str) and chosen[key] else path
            for key, path in defaults.items()}


def favorites(home, dirs=None):
    home = Path(home)
    dirs = dirs or user_dirs(home)
    return [
        Place("recents", "Recents", RECENTS, "clock", "red", "Favorites"),
        Place("desktop", "Desktop", str(dirs["DESKTOP"]), "desktop", "teal", "Favorites"),
        Place("downloads", "Downloads", str(dirs["DOWNLOAD"]), "download", "green", "Favorites"),
        Place("documents", "Documents", str(dirs["DOCUMENTS"]), "document", "blue", "Favorites"),
        Place("pictures", "Pictures", str(dirs["PICTURES"]), "picture", "pink", "Favorites"),
        Place("music", "Music", str(dirs["MUSIC"]), "music", "orange", "Favorites"),
        Place("videos", "Videos", str(dirs["VIDEOS"]), "video", "purple", "Favorites"),
        Place("games", "Games", str(home / "Games"), "games", "red", "Favorites"),
    ]


def locations():
    return [
        Place("this-pc", "This PC", THIS_PC, "vortex", "red", "Locations"),
        Place("network", "Network", NETWORK, "network", "blue", "Locations"),
        Place("trash", "Trash", TRASH, "trash", "gray", "Locations"),
    ]


def libraries(home, config=None, dirs=None):
    paths = library_paths(home, config, dirs)
    return [
        Place("ai", "AI Models", str(paths["ai"]), "ai", "purple", "Vortex"),
        Place("captures", "Captures", str(paths["captures"]), "capture", "red", "Vortex"),
        Place("streaming", "Streaming", str(paths["streaming"]), "stream", "teal", "Vortex"),
    ]


def cloud(home, mounts=()):
    """Only real sync folders and mounted online accounts; never placeholder entries."""
    home = Path(home)
    found = []
    if (home / "Nextcloud").is_dir():
        found.append(Place("nextcloud", "Nextcloud", str(home / "Nextcloud"), "cloud", "blue", "Cloud"))
    for point in mounts:
        name = os.path.basename(str(point))
        if name.startswith("google-drive:"):
            label = name.split("user=", 1)[-1].split(",")[0] or "Drive"
            found.append(Place("gdrive:" + name, f"Drive ({label})", str(point), "cloud", "green", "Cloud"))
    return found


def home_folders(home, dirs=None):
    """Big coloured folders on the This PC page (Win7 'Folders' group)."""
    home = Path(home)
    dirs = dirs or user_dirs(home)
    items = [("Home", home, "home", "red"), ("Desktop", dirs["DESKTOP"], "desktop", "teal"),
             ("Documents", dirs["DOCUMENTS"], "document", "blue"), ("Downloads", dirs["DOWNLOAD"], "download", "green"),
             ("Music", dirs["MUSIC"], "music", "orange"), ("Pictures", dirs["PICTURES"], "picture", "pink"),
             ("Videos", dirs["VIDEOS"], "video", "purple"), ("Games", home / "Games", "games", "yellow")]
    return [Place(name.lower(), name, str(path), glyph, color, "Folders")
            for name, path, glyph, color in items if name == "Home" or Path(path).is_dir()]


def folder_style(path, home, dirs=None, config=None):
    """(glyph, colour) for a folder: user folders and libraries keep their colours, others are red."""
    path = str(path)
    for place in favorites(home, dirs) + libraries(home, config, dirs) + home_folders(home, dirs):
        if place.location == path:
            return place.glyph, place.color
    return None, "red"


def title_for(location, home):
    if location in VIRTUAL_TITLES:
        return VIRTUAL_TITLES[location]
    if location.startswith(TAG_PREFIX):
        return location[len(TAG_PREFIX):]
    if location.startswith(SEARCH_PREFIX):
        return "Search"
    if Path(location) == Path(home):
        return "Home"
    name = os.path.basename(location.rstrip("/\\"))
    return name or "Vortex"
