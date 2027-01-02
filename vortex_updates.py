#!/usr/bin/python3
"""Update reminder. Runs as the user for a second, a few minutes after login and then every six hours.

At most once a day it reads Debian's list of security fixes (330 KB, or nothing
if the list has not changed), compares it with what is installed and shows one
notification. It installs nothing and needs no rights: installing stays in the
Updates window, where apt checks every signature. It sends nothing about this PC.
"""
import json
import lzma
import os
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_boost as boost  # noqa: E402
import vortex_system as system  # noqa: E402

URL = "https://security.debian.org/debian-security/dists/{}-security/main/binary-amd64/Packages.xz"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "vortex"
DAY = 86400
LISTS = Path("/var/lib/apt/lists")


def release(path="/etc/os-release"):
    match = re.search(r"^VERSION_CODENAME=([a-z]+)$", Path(path).read_text(), re.M)
    return match[1] if match else "trixie"


def load(cache=CACHE):
    try:
        state = json.loads((cache / "updates.json").read_text())
        return state if isinstance(state, dict) else {}
    except (OSError, ValueError):
        return {}


def save(state, cache=CACHE):
    cache.mkdir(mode=0o700, parents=True, exist_ok=True)
    temp = cache / "updates.tmp"
    temp.write_text(json.dumps(state))
    temp.replace(cache / "updates.json")


def fetch(url, etag=""):
    """(list, its tag), or (None, tag) when it is still the same."""
    import urllib.error
    import urllib.request
    request = urllib.request.Request(url, headers={"User-Agent": "VortexOS", **({"If-None-Match": etag} if etag else {})})
    try:
        with urllib.request.urlopen(request, timeout=30) as answer:
            return answer.read(8_000_000), answer.headers.get("ETag", "")
    except urllib.error.HTTPError as error:
        if error.code == 304:
            return None, etag
        raise


def offered(data):
    """[(package, version)] from a Packages.xz file."""
    text = lzma.decompress(data).decode("utf-8", "replace")
    found = []
    for block in text.split("\n\n"):
        name, version = re.search(r"^Package: (\S+)", block, re.M), re.search(r"^Version: (\S+)", block, re.M)
        if name and version:
            found.append((name[1], version[1]))
    return found


def installed(run=system.run):
    lines = run(["/usr/bin/dpkg-query", "-W", "-f", "${db:Status-Abbrev}${Package} ${Version}\n"], 30)[1].splitlines()
    return dict(line[3:].split(" ", 1) for line in lines if line.startswith("ii "))


def newer(a, b, run=system.run):
    return run(["/usr/bin/dpkg", "--compare-versions", a, "gt", b])[0] == 0


def waiting(fixes, have, is_newer=newer):
    """Installed packages with a newer security fix."""
    return sorted({name for name, version in fixes if name in have and version != have[name] and is_newer(version, have[name])})


def metered(run=system.run):
    return run(["/usr/bin/nmcli", "-g", "GENERAL.METERED", "device", "show"])[1].split()[:1] in (["yes"], ["yes(guessed)"])


def reminder(names, state, now, last_update):
    """(title, text) to show, or None. The same fixes are mentioned again after a week."""
    if names and (set(names) - set(state.get("told", [])) or now - state.get("told_at", 0) > 7 * DAY):
        count = len(names)
        return (f"{count} security update{'s are' if count > 1 else ' is'} ready",
                "Open Updates in the Start menu when it suits you.")
    if not names and now - max(last_update, state.get("told_at", 0)) > 30 * DAY:
        return ("No update check for a month", "Open Updates in the Start menu to keep this PC safe.")
    return None


def check(now=None, cache=CACHE, get=fetch, have=installed, show=None, is_newer=newer, lists=LISTS):
    now = now or time.time()
    state = load(cache)
    if 0 <= now - state.get("checked", 0) < 20 * 3600:
        return "checked today"
    store = cache / "security.xz"
    data, tag = get(URL.format(release()), state.get("etag", "") if store.exists() else "")
    if data is None:
        data = store.read_bytes()
    else:
        cache.mkdir(mode=0o700, parents=True, exist_ok=True)
        store.write_bytes(data)
    names = waiting(offered(data), have(), is_newer)
    try:
        last = Path(lists).stat().st_mtime
    except OSError:
        last = now
    words = reminder(names, state, now, last)
    if words:
        (show or notify)(*words)
        state.update(told=names, told_at=now)
    state.update(checked=now, etag=tag)
    save(state, cache)
    return f"{len(names)} security updates" + (", reminder shown" if words else "")


def notify(title, text):
    subprocess.run(["/usr/bin/notify-send", "-a", "Updates", "-i", "system-software-update", title, text], timeout=20, check=True)


def main():
    if not system.load_settings()["update_reminder"]:
        return "reminder is off"
    if "boot=live" in Path("/proc/cmdline").read_text().split():
        return "not on the USB stick"
    if boost.state_file().exists():
        return "a game is running"
    if metered():
        return "the connection is metered"
    return check()


if __name__ == "__main__":
    try:
        print(main())
    except (OSError, ValueError, EOFError, lzma.LZMAError, subprocess.SubprocessError) as error:
        print("no check this time:", error)         # offline: the next run tries again
