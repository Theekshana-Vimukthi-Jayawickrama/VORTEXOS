#!/usr/bin/env python3
"""Per-game isolated Wine profiles for VortexOS. On demand only.

Each game gets its own private directory with a Wine prefix and a small
JSON settings file, created lazily when the profile is first requested.
The existing shared ``VortexWine`` prefix is never touched, moved or
migrated: games already using it keep working exactly as before, and
their saves are not modified.

Safety rules: titles become strict ``[a-z0-9-]`` slugs (no path traversal
is possible), symlinked profile/prefix/settings paths are refused, and a
corrupt settings file falls back to defaults instead of breaking launch.
Nothing here runs in the background or touches the network.
"""
import json
import os
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

PROFILES_DIR = "VortexProfiles"
SETTINGS_FILE = "profile.json"
PREFIX_DIR = "prefix"
MAX_TITLE = 120
RENDERERS = ("auto", "dxvk", "wined3d", "vkd3d-proton", "native-vulkan",
             "native-opengl")
APIS = ("unknown", "directdraw", "dx8", "dx9", "dx10", "dx11", "dx12",
        "vulkan", "opengl")
RUNNERS = ("auto", "proton", "wine")
DEFAULT_SETTINGS = {
    "runner": "auto",         # "proton" or the built-in "wine"; auto picks per game
    "args": [],               # extra start options, one list item per word
    "renderer": "auto",       # manual override; "auto" = capability-aware
    "api": "unknown",         # graphics API the game uses, if known
    "fps_cap": None,          # None = uncapped, else 10..360
    "overlay": False,         # MangoHud for this game
    "gamescope": False,       # scaling wrapper for fixed-resolution games
    "virtual_desktop": None,  # e.g. "1024x768" for old fixed-res games
    "notes": "",
}


def slugify(title):
    """Strict slug for a game title; empty/invalid titles raise ValueError."""
    if not isinstance(title, str):
        raise ValueError("Game title must be text.")
    title = title.strip()
    if not title or len(title) > MAX_TITLE:
        raise ValueError("Enter a game title (up to 120 characters).")
    folded = unicodedata.normalize("NFKD", title).encode(
        "ascii", "ignore").decode("ascii").lower()
    slug = re.sub(r"[^a-z0-9]+", "-", folded).strip("-")[:64].strip("-")
    if not slug:
        raise ValueError("Game title needs at least one letter or number.")
    return slug


def validate_settings(updates):
    """Return a clean settings dict; unknown keys/values raise ValueError."""
    if not isinstance(updates, dict):
        raise ValueError("Profile settings must be a mapping.")
    clean = {}
    for key, value in updates.items():
        if key not in DEFAULT_SETTINGS:
            raise ValueError(f"Unknown profile setting: {key}")
        if key == "renderer" and value not in RENDERERS:
            raise ValueError(f"Renderer must be one of {', '.join(RENDERERS)}.")
        if key == "api" and value not in APIS:
            raise ValueError(f"API must be one of {', '.join(APIS)}.")
        if key == "runner" and value not in RUNNERS:
            raise ValueError(f"Runner must be one of {', '.join(RUNNERS)}.")
        if key == "args" and not (isinstance(value, list) and len(value) <= 40
                                  and all(isinstance(v, str) and len(v) <= 300 for v in value)):
            raise ValueError("Start options must be a short list of words.")
        if key == "fps_cap" and value is not None and (
                isinstance(value, bool) or not isinstance(value, int)
                or not 10 <= value <= 360):
            raise ValueError("FPS cap must be empty or a number from 10 to 360.")
        if key in ("overlay", "gamescope") and not isinstance(value, bool):
            raise ValueError(f"{key} must be true or false.")
        if key == "virtual_desktop" and value is not None:
            match = re.fullmatch(r"(\d{3,5})x(\d{3,5})", str(value))
            if not match or not (320 <= int(match[1]) <= 7680
                                 and 200 <= int(match[2]) <= 4320):
                raise ValueError("Virtual desktop must look like 1024x768.")
            value = f"{int(match[1])}x{int(match[2])}"
        if key == "notes":
            value = str(value)[:300]
        clean[key] = value
    return clean


@dataclass
class GameProfile:
    title: str
    slug: str
    directory: Path
    settings: dict = field(default_factory=lambda: dict(DEFAULT_SETTINGS))

    @property
    def prefix(self):
        return self.directory / PREFIX_DIR

    @property
    def settings_path(self):
        return self.directory / SETTINGS_FILE

    def to_dict(self):
        return {"title": self.title, "slug": self.slug,
                "directory": str(self.directory),
                "prefix": str(self.prefix), "settings": dict(self.settings)}


def _private_dir(path):
    """Create/verify a user-private directory; refuse symlinks and sharing."""
    if path.is_symlink():
        raise ValueError(f"Refusing symlinked profile path: {path}")
    path.mkdir(mode=0o700, exist_ok=True)
    if path.is_symlink() or not path.is_dir():
        raise ValueError(f"Profile path is not a private folder: {path}")
    stat = path.stat()
    if hasattr(os, "getuid") and stat.st_uid != os.getuid():
        raise ValueError("Profile folder belongs to another user.")
    if stat.st_mode & 0o077:
        raise ValueError("Choose a private Linux folder with Unix permissions.")
    return path


def profiles_root(parent):
    """The VortexProfiles folder under a user-chosen storage parent."""
    base = Path(parent).resolve(strict=True)
    if not base.is_dir():
        raise ValueError("Choose an existing storage folder.")
    return _private_dir(base / PROFILES_DIR)


def _read_settings(path):
    """(title or None, settings) — corrupt files fall back to defaults."""
    settings = dict(DEFAULT_SETTINGS)
    title = None
    try:
        if path.is_symlink() or not path.is_file():
            return None, settings
        data = json.loads(path.read_text(errors="replace"))
    except (OSError, ValueError):
        return None, settings
    if isinstance(data, dict):
        if isinstance(data.get("title"), str) and data["title"].strip():
            title = data["title"].strip()[:MAX_TITLE]
        try:
            settings.update(validate_settings(data.get("settings") or {}))
        except ValueError:
            pass  # keep defaults; never break launch on a bad file
    return title, settings


def _write_settings(profile):
    path = profile.settings_path
    if path.is_symlink():
        raise ValueError("Refusing to write through a symlinked profile file.")
    payload = {"title": profile.title, "slug": profile.slug,
               "settings": profile.settings}
    tmp = profile.directory / (SETTINGS_FILE + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)


def ensure_profile(parent, title, settings=None):
    """Create (lazily) or open the isolated profile for one game.

    Same title returns the same profile. A different title that slugifies
    to the same slug gets a ``-2``, ``-3`` … suffix, so prefixes never
    collide. The shared VortexWine prefix is left completely untouched.
    """
    slug = slugify(title)
    title = title.strip()
    root = profiles_root(parent)
    candidate, number = slug, 1
    while True:
        directory = root / candidate
        existing_title, existing_settings = (None, None)
        if directory.exists() or directory.is_symlink():
            if directory.is_symlink():
                raise ValueError("Refusing symlinked profile folder.")
            existing_title, existing_settings = _read_settings(
                directory / SETTINGS_FILE)
            if existing_title is not None and \
                    existing_title.casefold() != title.casefold():
                number += 1
                candidate = f"{slug}-{number}"
                continue
        break
    _private_dir(directory)
    profile = GameProfile(
        title=existing_title or title, slug=candidate, directory=directory,
        settings=existing_settings or dict(DEFAULT_SETTINGS))
    _private_dir(profile.prefix)
    if settings:
        profile.settings.update(validate_settings(settings))
    if not profile.settings_path.exists() or settings:
        _write_settings(profile)
    return profile


def save_settings(profile, updates):
    """Validate and persist settings for an existing profile."""
    profile.settings.update(validate_settings(updates))
    _write_settings(profile)
    return profile


def list_profiles(parent):
    """All profiles under a storage parent, sorted by title. Read-only."""
    root = Path(parent) / PROFILES_DIR
    if root.is_symlink() or not root.is_dir():
        return []
    profiles = []
    for directory in sorted(root.iterdir()):
        if directory.is_symlink() or not directory.is_dir():
            continue
        title, settings = _read_settings(directory / SETTINGS_FILE)
        profiles.append(GameProfile(title=title or directory.name,
                                    slug=directory.name,
                                    directory=directory, settings=settings))
    return sorted(profiles, key=lambda p: p.title.casefold())


if __name__ == "__main__":
    import sys
    parent = sys.argv[1] if len(sys.argv) > 1 else str(Path.home())
    for item in list_profiles(parent):
        print(f"{item.title}  [{item.slug}]  prefix={item.prefix}")
