"""Coloured tags (Finder-style dots), kept in ~/.local/share/vortex/tags.json.

One JSON file instead of extended attributes: it works on every filesystem
(FAT USB sticks, NTFS, network shares) and survives copies made elsewhere.
Paths are updated when Vortex Files renames, moves or trashes a file.
"""
import json
import os
from pathlib import Path

TAGS = {  # name: dot colour
    "Red": "#FF4D5E",
    "Orange": "#FF9F43",
    "Yellow": "#FFD43B",
    "Green": "#4CD787",
    "Blue": "#4C9DFF",
    "Purple": "#B57BFF",
    "Gray": "#A8989C",
}


class TagStore:
    def __init__(self, path):
        self.path = Path(path)
        self.data = {}
        self.load()

    @classmethod
    def for_home(cls, home):
        return cls(Path(home) / ".local/share/vortex/tags.json")

    def load(self):
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = {}
        self.data = {str(k): [t for t in v if t in TAGS] for k, v in data.items()
                     if isinstance(v, list)} if isinstance(data, dict) else {}

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({k: v for k, v in sorted(self.data.items()) if v}, indent=1), encoding="utf-8")
        os.replace(tmp, self.path)

    def get(self, path):
        return list(self.data.get(str(path), []))

    def set(self, path, tags):
        tags = [t for t in TAGS if t in set(tags)]       # keep the palette order
        if tags:
            self.data[str(path)] = tags
        else:
            self.data.pop(str(path), None)
        self.save()

    def toggle(self, path, tag):
        if tag not in TAGS:
            raise ValueError(tag)
        current = self.get(path)
        self.set(path, [t for t in current if t != tag] if tag in current else current + [tag])
        return tag not in current

    def tagged(self, tag):
        """Existing paths carrying tag (missing files are dropped from the list, not the store)."""
        return sorted((p for p, tags in self.data.items() if tag in tags and os.path.lexists(p)),
                      key=lambda p: os.path.basename(p).casefold())

    def moved(self, old, new):
        old, new = str(old), str(new)
        changed = False
        for path in list(self.data):
            if path == old or path.startswith(old.rstrip("/\\") + os.sep) or path.startswith(old.rstrip("/") + "/"):
                self.data[new + path[len(old):]] = self.data.pop(path)
                changed = True
        if changed:
            self.save()

    def forget(self, path):
        path = str(path)
        before = len(self.data)
        self.data = {p: t for p, t in self.data.items()
                     if not (p == path or p.startswith(path.rstrip("/") + "/") or p.startswith(path.rstrip("\\") + os.sep))}
        if len(self.data) != before:
            self.save()
