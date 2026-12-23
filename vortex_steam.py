#!/usr/bin/python3
"""Turn on Vortex Gaming Mode for installed Steam games, safely.

Steam keeps per-game launch options in userdata/<id>/config/localconfig.vdf.
This adds "vortex-game %command%" to games that have no launch options yet.
It refuses to run while Steam is open (Steam would overwrite the file),
never changes options the user typed, and keeps a backup next to the file.
"""
import os
import re
import shutil
import sys
from pathlib import Path

OPTION = "vortex-game %command%"
MAX_SIZE = 32 * 1024 * 1024
TOKEN = re.compile(r'\s*(?:"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*)')


def parse(text):
    """Parse VDF into nested lists of [key, value] so order is preserved."""
    root, stack, key, pos = [], [], None, 0
    current = root
    while pos < len(text):
        match = TOKEN.match(text, pos)
        if not match:
            if text[pos:].strip():
                raise ValueError("Unexpected text in Steam settings.")
            break
        pos = match.end()
        string, brace = match.group(1), match.group(2)
        if string is not None:
            if key is None:
                key = string
            else:
                current.append([key, string])
                key = None
        elif brace == "{":
            if key is None:
                raise ValueError("Malformed Steam settings.")
            child = []
            current.append([key, child])
            stack.append(current)
            current, key = child, None
        elif brace == "}":
            if not stack or key is not None:
                raise ValueError("Malformed Steam settings.")
            current = stack.pop()
    if stack or key is not None:
        raise ValueError("Steam settings end too early.")
    return root


def dump(node, depth=0):
    tab, out = "\t" * depth, []
    for key, value in node:
        if isinstance(value, list):
            out.append(f'{tab}"{key}"\n{tab}{{\n{dump(value, depth + 1)}{tab}}}\n')
        else:
            out.append(f'{tab}"{key}"\t\t"{value}"\n')
    return "".join(out)


def child(node, key, create=False):
    for name, value in node:
        if name.casefold() == key.casefold() and isinstance(value, list):
            return value
    if not create:
        return None
    node.append([key, []])
    return node[-1][1]


def apply_option(text, app_ids, option=OPTION):
    """Return (new text, number of games changed)."""
    tree = parse(text)
    node = tree
    for key in ("UserLocalConfigStore", "Software", "Valve", "Steam", "apps"):
        node = child(node, key, create=True)
    changed = 0
    for app_id in app_ids:
        if not str(app_id).isdigit():
            continue
        app = child(node, str(app_id), create=True)
        existing = [pair for pair in app if pair[0].casefold() == "launchoptions"]
        if existing and existing[0][1].strip():
            continue
        if existing:
            existing[0][1] = option
        else:
            app.append(["LaunchOptions", option])
        changed += 1
    return dump(tree), changed


def steam_root(home):
    for relative in (".local/share/Steam", ".steam/steam", ".steam/debian-installation"):
        path = Path(home) / relative
        if (path / "userdata").is_dir():
            return path
    return None


def enable(home, app_ids, running):
    """Apply to every local Steam account. Returns games changed."""
    if running("steam"):
        raise ValueError("Close Steam completely first (Steam menu → Exit).")
    root = steam_root(home)
    if root is None:
        raise ValueError("Start Steam once and sign in first.")
    total = 0
    for path in sorted((root / "userdata").glob("[0-9]*/config/localconfig.vdf")):
        if path.is_symlink() or path.stat().st_size > MAX_SIZE:
            continue
        # surrogateescape keeps any odd bytes unchanged on the round trip
        text = path.read_text(encoding="utf-8", errors="surrogateescape")
        updated, changed = apply_option(text, app_ids)
        if not changed:
            continue
        shutil.copy2(path, path.with_suffix(".vdf.vortex-backup"))
        temp = path.with_suffix(".vdf.vortex-new")
        temp.write_text(updated, encoding="utf-8", errors="surrogateescape")
        os.chmod(temp, path.stat().st_mode & 0o777)
        os.replace(temp, path)
        total += changed
    return total


if __name__ == "__main__":
    from vortex_boost import own_pids
    from vortex_library import scan_library
    ids = [g.app_id for g in scan_library() if g.source == "steam"]
    try:
        print(f"Gaming Mode enabled for {enable(Path.home(), ids, own_pids)} game(s).")
    except ValueError as error:
        sys.exit(str(error))
