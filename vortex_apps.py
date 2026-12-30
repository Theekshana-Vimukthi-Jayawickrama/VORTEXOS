#!/usr/bin/python3
"""Find any app: Debian's own list on this PC and, when the user asks, Flathub.

Used by the Software window (as the user) and by vortex_admin.py (as root), which
checks every name again. Nothing here installs or changes anything.
"""
import json
import re
import subprocess
from pathlib import Path

APT_CACHE = "/usr/bin/apt-cache"
LISTS = Path("/var/lib/apt/lists")
ADDED = Path("/var/lib/vortex/apps.json")          # Debian apps installed with this search
FLATHUB_SEARCH = "https://flathub.org/api/v2/search"
DEBIAN_NAME = re.compile(r"[a-z0-9][a-z0-9+.-]{1,80}")
FLATHUB_NAME = re.compile(r"[A-Za-z_][\w-]*(\.[\w-]+){2,8}", re.ASCII)
LIMIT = 40

# A program with windows shows it in its tags or in what it needs.
TAGGED = re.compile(r"interface::(graphical|x11|3d)|uitoolkit::(gtk|qt|sdl|wxwidgets|fltk|tk)")
TOOLKIT = re.compile(r"\b(libgtk-?[234]|libgtkmm-|libadwaita-1-0|gir1\.2-gtk-[34]|gir1\.2-adw|libqt[56]widgets|libqt[56]quick|"
                     r"libqt[56]gui|libkf[56]|libsdl[12]|libsdl2|libwxgtk|libwxbase|libfltk|libglfw|liballegro|python3-tk|python3-pyq|"
                     r"python3-pyside|python3-wxgtk|default-jre\b|libgl1\b)")
NOT_AN_APP = re.compile(r"^(lib|gir1|fonts?-|task-|python3?-|r-cran|golang-|node-|ruby-|qml|plasma-|kde-|xserver-|linux-|firmware-)|"
                        r"-(dev|doc|docs|data|common|dbg|dbgsym|plugins?|l10n|examples|headless|setup|server|daemon|theme|themes|icons?)$|-plugin-")
SECTIONS = {"libs", "libdevel", "oldlibs", "doc", "debug", "kernel", "introspection", "localization", "metapackages", "tasks",
            "fonts", "python", "perl", "ruby", "rust", "golang", "haskell", "javascript", "php", "ocaml", "lisp", "httpd",
            "database", "shells", "cli-mono"}
# Login screens and window managers would replace Vortex's own.
REPLACES = re.compile(r"x-display-manager|x-window-manager|x-session-manager|x11::(window|display)-manager")
LOGIN_SCREENS = {"gdm3", "sddm", "lightdm", "xdm", "wdm", "lxdm", "slim", "nodm", "greetd", "ly"}


def records(text):
    """apt-cache show -> [{field: value}], the newest version of each package."""
    found = {}
    for block in text.split("\n\n"):
        fields, key = {}, None
        for line in block.splitlines():
            if line[:1] in (" ", "\t"):
                if key == "Tag":
                    fields[key] += line
            elif ":" in line:
                key, _, value = line.partition(":")
                fields[key] = value.strip()
        if fields.get("Package"):
            found.setdefault(fields["Package"], fields)
    return found


def replaces(record):
    """True for a login screen, window manager or desktop session: Vortex has its own."""
    return bool(REPLACES.search(record.get("Tag", "") + " " + record.get("Provides", "")))


def is_app(record):
    """True for a program with windows that does not replace a part of the desktop."""
    name, tags = record.get("Package", ""), record.get("Tag", "")
    if not DEBIAN_NAME.fullmatch(name) or NOT_AN_APP.search(name) or record.get("Essential") == "yes":
        return False
    if record.get("Section", "").split("/")[-1] in SECTIONS or replaces(record):
        return False
    if re.search(r"command[- ]line", record.get("Description-en", record.get("Description", "")), re.IGNORECASE):
        return False
    if re.search(r"role::(shared-lib|devel-lib|plugin|documentation|app-data|metapackage)", tags) and "role::program" not in tags:
        return False
    return bool(TAGGED.search(tags) or TOOLKIT.search(record.get("Depends", "")))


def rank(record, words):
    """Smaller is better: the name itself, then its beginning, then the summary."""
    name, summary = record["Package"], record.get("Description-en", record.get("Description", "")).casefold()
    return (name != "-".join(words) and name != "".join(words), not name.startswith(words[0]), " ".join(words) not in summary,
            not any(w in name for w in words), not all(w in summary for w in words), len(name), name)


def have_list(lists=LISTS):
    """False until the app list was downloaded for the first time."""
    return any(Path(lists).glob("*_Packages*"))


def cache(args):
    done = subprocess.run([APT_CACHE, *args], capture_output=True, text=True, errors="replace", timeout=60,
                          env={"LANG": "C.UTF-8", "PATH": "/usr/bin:/bin"})
    return done.stdout


def debian(query, ask=cache):
    """Apps from Debian's list on this PC; no network."""
    words = re.findall(r"[\w+.-]+", query.casefold())[:6]
    if not words or not any(len(w) > 1 for w in words):
        return []
    names = [line.split(" - ")[0] for line in ask(["search", "--", *(re.escape(w) for w in words)]).splitlines()]
    names = [n for n in names if DEBIAN_NAME.fullmatch(n) and not NOT_AN_APP.search(n)]
    names.sort(key=lambda n: (n != "-".join(words), not n.startswith(words[0]), not any(w in n for w in words)))
    if not names:
        return []
    found = [r for r in records(ask(["show", "--no-all-versions", "--", *names[:400]])).values() if is_app(r)]
    found.sort(key=lambda r: rank(r, words))
    return [{"id": "debian:" + r["Package"], "name": title(r["Package"]), "from": "Debian",
             "summary": sentence(r.get("Description-en", r.get("Description", "")))} for r in found[:LIMIT]]


def title(name):
    return " ".join(w[:1].upper() + w[1:] for w in name.split("-"))


def sentence(text):
    text = " ".join(str(text).split())[:160]
    return text[:1].upper() + text[1:]


def fetch(url, data):
    import urllib.request                # slow to load, and only this needs it
    request = urllib.request.Request(url, data=json.dumps(data).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "VortexOS"})
    with urllib.request.urlopen(request, timeout=15) as answer:
        return json.loads(answer.read(4_000_000))


def flathub(query, get=fetch):
    """Apps from flathub.org. Sends only the words the user typed."""
    found = []
    for hit in get(FLATHUB_SEARCH, {"query": query[:80]}).get("hits", []):
        name = str(hit.get("app_id", ""))
        if (FLATHUB_NAME.fullmatch(name) and "x86_64" in (hit.get("arches") or ["x86_64"])
                and hit.get("type", "desktop-application") in ("desktop-application", "desktop")):
            found.append({"id": "flathub:" + name, "name": str(hit.get("name") or name)[:60], "from": "Flathub",
                          "summary": sentence(hit.get("summary") or ""), "free": bool(hit.get("is_free_license", True)),
                          "verified": bool(hit.get("verification_verified"))})
    return found[:LIMIT]


def added(path=ADDED):
    """Debian packages the user installed with the search."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return [n for n in data if isinstance(n, str) and DEBIAN_NAME.fullmatch(n)] if isinstance(data, list) else []
    except (OSError, ValueError):
        return []
