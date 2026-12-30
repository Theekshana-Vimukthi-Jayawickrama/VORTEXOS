#!/usr/bin/python3 -I
"""Vortex system changes that need administrator rights. Run through pkexec.

Only the actions listed in ACTIONS exist. "install" and "remove" take an id from
the read-only catalogue. "app-install" takes "debian:NAME" or "flathub:ID": the
name must look like one, a Debian one must be a program with windows in Debian's
signed list, and nothing installed may be removed or replaced for it. No path,
option or shell text gets through. Progress lines go to stdout.
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, "/usr/local/lib/vortex")
import vortex_apps as apps  # noqa: E402
import vortex_recovery as recovery  # noqa: E402

CATALOG = Path("/usr/share/vortex/software.json")
FLATHUB = "https://dl.flathub.org/repo/flathub.flatpakrepo"
APT = ["/usr/bin/apt-get", "-o", "Acquire::Retries=3", "-o", "DPkg::Lock::Timeout=60",
       "-o", "Dpkg::Options::=--force-confold"]
ENV = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LANG": "C.UTF-8", "HOME": "/root",
       "DEBIAN_FRONTEND": "noninteractive", "APT_LISTCHANGES_FRONTEND": "none"}
ACTIONS = {"install": 1, "remove": 1, "app-install": 1, "app-remove": 1, "refresh": 0, "update": 0, "snapshot": 0,
           "snapshots": 0, "snapshot-delete": 1, "restore": 1}


# Software makers with their own signed package source. Chrome replaces this file
# with an identical one and keeps it up to date, so "Updates" covers it.
SOURCES = {"google-chrome": Path("/etc/apt/sources.list.d/google-chrome.sources")}
SHIPPED = Path("/usr/share/vortex")


class AdminError(Exception):
    pass


def is_live(cmdline=None):
    text = Path("/proc/cmdline").read_text() if cmdline is None else cmdline
    return "boot=live" in text.split()


def catalog(path=CATALOG):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    items = {}
    for item in data["software"]:
        good = (re.fullmatch(r"[a-z0-9-]{2,40}", item["id"])
                and item["kind"] in ("apt", "flatpak")
                and item.get("source") in (None, *SOURCES)
                and item["targets"]
                and all(re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9.+:_-]*", t) for t in item["targets"]))
        if not good:
            raise AdminError(f"Bad catalogue entry: {item.get('id')}")
        items[item["id"]] = item
    return items


def describe(argv):
    """What the user reads in the progress area."""
    if "flatpak" in argv[0]:
        words = {"remote-add": "Preparing Flathub", "install": "Downloading and installing",
                 "uninstall": "Removing", "update": "Updating apps"}
    else:
        words = {"update": "Looking for the newest versions", "install": "Downloading and installing",
                 "remove": "Removing", "dist-upgrade": "Downloading and installing updates",
                 "autoremove": "Removing parts that are no longer needed", "clean": "Cleaning up"}
    return next((text + "…" for word, text in words.items() if word in argv), "Working…")


def execute(argv):
    print(describe(argv), flush=True)
    if subprocess.run(argv, env=ENV, stdin=subprocess.DEVNULL).returncode:
        raise AdminError("The last step failed. Nothing else was changed.")


def upgradable(text):
    """Parse `apt-get -s dist-upgrade` into [{package, version, security}]."""
    found = []
    for line in text.splitlines():
        match = re.match(r"Inst (\S+)(?: \[[^\]]*\])? \((\S+) ([^)]*)\)", line)
        if match:
            found.append({"package": match[1], "version": match[2],
                          "security": "security" in match[3].lower()})
    return found


def safety_point(comment):
    """Restore point before a risky change. False if this PC cannot make one."""
    if not recovery.root_device():
        print("No restore point: this installation does not use Btrfs.", flush=True)
        return False
    with recovery.Volume() as volume:
        name = recovery.create(volume, comment, auto=True)
    print("Restore point created:", name, flush=True)
    return True


def update_grub():
    if os.access("/usr/sbin/update-grub", os.X_OK):
        subprocess.run(["/usr/sbin/update-grub"], env=ENV, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)


def flatpak_ready(run=execute):
    run(["/usr/bin/flatpak", "remote-add", "--system", "--if-not-exists", "flathub", FLATHUB])


def simulate(name):
    """What apt would do: (packages to install, packages to remove)."""
    done = subprocess.run(APT + ["-s", "install", "--no-install-recommends", name], env=ENV, capture_output=True, text=True)
    if done.returncode:
        raise AdminError("Debian cannot install this app here. Nothing was changed.")
    return re.findall(r"^Inst (\S+)", done.stdout, re.M), re.findall(r"^Remv (\S+)", done.stdout, re.M)


def note(name, present, path=apps.ADDED):
    """Remember which Debian apps the user added: only those can be removed again."""
    names = [n for n in apps.added(path) if n != name] + ([name] if present else [])
    path.parent.mkdir(parents=True, exist_ok=True)
    new = path.with_suffix(".new")
    new.write_text(json.dumps(names), encoding="utf-8")
    new.chmod(0o644)
    new.replace(path)


def any_app(install, argument, run, ask=apps.cache, plan=simulate, path=apps.ADDED):
    source, _, name = str(argument).partition(":")
    if source == "flathub" and apps.FLATHUB_NAME.fullmatch(name):
        if install:
            flatpak_ready(run)
            run(["/usr/bin/flatpak", "install", "--system", "--noninteractive", "-y", "flathub", name])
        else:
            run(["/usr/bin/flatpak", "uninstall", "--system", "--noninteractive", "-y", name])
            run(["/usr/bin/flatpak", "uninstall", "--system", "--noninteractive", "-y", "--unused"])
    elif source == "debian" and apps.DEBIAN_NAME.fullmatch(name) and install:
        run(APT + ["update"])
        record = apps.records(ask(["show", "--no-all-versions", "--", name])).get(name)
        if not record or not apps.is_app(record):
            raise AdminError("This is not an app from Debian's list.")
        new, gone = plan(name)
        names = {n.split(":")[0] for n in new}
        parts = apps.records(ask(["show", "--no-all-versions", "--", *sorted(names)])).values() if names else ()
        if gone or apps.LOGIN_SCREENS & names or any(apps.replaces(p) for p in parts):
            raise AdminError("This app would replace a part of Vortex OS. Nothing was changed.")
        run(APT + ["-y", "--no-remove", "install", "--no-install-recommends", name])
        run(APT + ["clean"])
        if new:                          # something that was already here is not the user's to remove
            note(name, True, path)
    elif source == "debian" and name in apps.added(path):
        run(APT + ["-y", "remove", name])
        note(name, False, path)
    else:
        raise AdminError("Unknown software.")


def act(action, argument=None, run=execute, items=None, live=None):
    if is_live() if live is None else live:
        if action not in ("snapshots",):
            raise AdminError("Install Vortex OS to a disk first. The live system resets at reboot.")
    if action in ("install", "remove"):
        items = catalog() if items is None else items
        if argument not in items:
            raise AdminError("Unknown software.")
        item = items[argument]
        if item["kind"] == "flatpak":
            if action == "install":
                flatpak_ready()
                run(["/usr/bin/flatpak", "install", "--system", "--noninteractive", "-y",
                     "flathub", *item["targets"]])
            else:
                run(["/usr/bin/flatpak", "uninstall", "--system", "--noninteractive", "-y",
                     *item["targets"]])
        elif action == "install":
            source = item.get("source")
            if source and SOURCES[source].exists():
                source = None             # its package keeps this file up to date
            if source:
                shutil.copyfile(SHIPPED / f"{source}.sources", SOURCES[source])
            try:
                run(APT + ["update"])
                run(APT + ["-y", "--no-remove", "install", "--no-install-recommends", *item["targets"]])
            except AdminError:
                if source:            # do not leave a source behind for software that is not there
                    SOURCES[source].unlink(missing_ok=True)
                raise
        else:
            run(APT + ["-y", "remove", *item["targets"][:1]])
            if item.get("source"):
                SOURCES[item["source"]].unlink(missing_ok=True)
    elif action in ("app-install", "app-remove"):
        any_app(action == "app-install", argument, run)
    elif action == "refresh":
        run(APT + ["-qq", "update"])
        done = subprocess.run(APT + ["-s", "dist-upgrade"], env=ENV, capture_output=True, text=True)
        print("JSON " + json.dumps(upgradable(done.stdout)), flush=True)
    elif action == "update":
        run(APT + ["-qq", "update"])
        safety_point("Before system update")
        run(APT + ["-y", "dist-upgrade"])
        run(APT + ["-y", "autoremove", "--purge"])
        run(APT + ["clean"])
        if os.access("/usr/bin/flatpak", os.X_OK):
            subprocess.run(["/usr/bin/flatpak", "update", "--system", "--noninteractive", "-y"], env=ENV)
        update_grub()
        print("Update finished.", flush=True)
    elif action == "snapshots":
        if not recovery.root_device():
            print("JSON null")
            return
        with recovery.Volume() as volume:
            print("JSON " + json.dumps(recovery.listing(volume)))
    else:
        with recovery.Volume() as volume:
            if action == "snapshot":
                print("Restore point created:", recovery.create(volume, "Made by you"))
            elif action == "snapshot-delete":
                recovery.delete(volume, argument, (recovery.root_device() or ("", ""))[1])
                print("Restore point deleted.")
            elif action == "restore":
                recovery.restore(volume, argument)
                print("Restored. Restart now to use it. Your personal files were not changed.")
        update_grub()


def main(argv):
    if len(argv) < 2 or argv[1] not in ACTIONS or len(argv) != 2 + ACTIONS[argv[1]]:
        raise AdminError("Unsupported action.")
    if os.geteuid() != 0:
        raise AdminError("Administrator rights are required.")
    act(argv[1], argv[2] if len(argv) > 2 else None)


if __name__ == "__main__":
    try:
        main(sys.argv)
    except (AdminError, recovery.RecoveryError, OSError, ValueError, KeyError,
            subprocess.SubprocessError) as error:
        sys.exit(str(error))
