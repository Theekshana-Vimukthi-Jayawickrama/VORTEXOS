#!/usr/bin/python3
"""Switch between Vortex's modes. The window for it is vortex_mode_ui.py.

  vortex-mode                                 show the mode
  vortex-mode general|gaming|streaming|ai     switch

Gaming Mode still comes and goes by itself with a game. Choosing it here keeps it on: GameMode
looks after a small sleeping program (vortex-mode.service) as if it were a game. So every
setting is put back in the same way as after a game, even if something crashes.
The choice lasts until the next one, or until you log out. No app is ever closed.
"""
import fcntl
import json
import os
import subprocess
import sys
import time

import vortex_ai as ai
import vortex_boost as boost

UNIT = "vortex-mode.service"
NAMES = {"general": "General use", "gaming": "Gaming", "streaming": "Gaming + Streaming", "ai": "AI training"}
KEEPS_GAMING = ("gaming", "streaming")
GAMEMODE = "com.feralinteractive.GameMode"


def mode_file():
    return boost.state_file().with_name("vortex-mode.json")


def load():
    """What was chosen. "effects": the switcher stopped the desktop effects and owes them back."""
    try:
        saved = json.loads(mode_file().read_text())
    except (OSError, ValueError):
        saved = {}
    saved = saved if isinstance(saved, dict) else {}
    mode = saved.get("mode")
    return {"mode": mode if mode in NAMES else "general", "effects": saved.get("effects") is True}


def _write(path, data):
    new = path.with_suffix(".new")
    new.write_text(json.dumps(data))
    new.replace(path)


def save(mode, effects):
    if mode == "general" and not effects:
        mode_file().unlink(missing_ok=True)
    else:
        _write(mode_file(), {"mode": mode, "effects": effects})


def kept(run=boost._run):
    return run([boost.SYSTEMCTL, "--user", "is-active", "--quiet", UNIT])[0] == 0


def games(run=boost._run):
    """How many programs GameMode looks after, ours included."""
    code, text = run(["/usr/bin/busctl", "--user", "--timeout=5", "get-property", GAMEMODE, "/com/feralinteractive/GameMode",
                      GAMEMODE, "ClientCount"])
    return int(text.split()[1]) if code == 0 and text.startswith("i ") else 0


def status(run=boost._run):
    mode = load()["mode"]
    if mode in KEEPS_GAMING and not kept(run):
        mode = "general"                       # it ended in another way
    on = boost.state_file().exists()
    game = on and (mode not in KEEPS_GAMING or games(run) > 1)
    training = ai.glance(run)
    return {"mode": mode, "active": "gaming" if game and mode == "general" else mode, "game": game,
            "training": training["active"], "paused": training["paused"]}


def _effects_after_game(value):
    """Say whether Gaming Mode starts the effects again when it ends. Returns what was planned before."""
    try:
        state = json.loads(boost.state_file().read_text())
        before = bool(state.get("effects"))
        if before != value:
            _write(boost.state_file(), dict(state, effects=value))
        return before
    except (OSError, ValueError, AttributeError):
        return False


def _until(ready, seconds):
    end = time.monotonic() + seconds
    while not ready():
        if time.monotonic() > end:
            return False
        time.sleep(0.1)
    return True


def switch(mode, run=boost._run, popen=subprocess.Popen, seconds=30):
    if mode not in NAMES:
        raise ValueError("Choose one of: " + ", ".join(NAMES))
    gaming_on = lambda: boost.state_file().exists()
    with open(mode_file().with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        owed = load()["effects"]
        if mode in KEEPS_GAMING:
            if not kept(run) and (run([boost.SYSTEMCTL, "--user", "start", UNIT], seconds + 10)[0] != 0
                                  or not _until(gaming_on, seconds)):
                run([boost.SYSTEMCTL, "--user", "stop", UNIT], seconds + 10)
                raise ValueError("Gaming Mode could not be turned on. Nothing was changed.")
            if owed:                           # Gaming Mode gives them back now
                _effects_after_game(True)
            save(mode, False)
            return
        if mode == "ai" and _effects_after_game(False):
            owed = True                        # they stay off after Gaming Mode
        save(mode, owed)
        if kept(run):
            run([boost.SYSTEMCTL, "--user", "stop", UNIT], seconds + 10)
            if not _until(lambda: not gaming_on() or games(run) > 0, seconds):
                raise ValueError("Gaming Mode did not end. Log out and in again.")
        if mode == "ai":
            if boost.own_pids("picom"):
                run([boost.EFFECTS, "stop"], 15)
                save(mode, True)
        elif owed:
            if gaming_on():                    # a game is running: after it
                _effects_after_game(True)
            else:
                popen([boost.EFFECTS, "start"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                      stderr=subprocess.DEVNULL, start_new_session=True)
            save(mode, False)


def forget(run=boost._run):
    """At login: a choice does not outlive the session it was made in."""
    if mode_file().exists():
        run([boost.SYSTEMCTL, "--user", "stop", UNIT], 40)
        mode_file().unlink(missing_ok=True)


def main(argv):
    if argv[1:] in ([], ["status"]):
        now = status()
        print("Mode:", NAMES[now["active"]] + (" (until the game ends)" if now["active"] != now["mode"] else ""))
        print("Game:", "running" if now["game"] else "none")
        print("AI training:", "paused" if now["paused"] else "running" if now["training"] else "none")
    elif len(argv) == 2 and argv[1] in NAMES:
        switch(argv[1])
        print("Mode:", NAMES[argv[1]])
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    if os.geteuid() == 0:
        sys.exit("Run this as a normal user.")
    try:
        sys.exit(main(sys.argv))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
