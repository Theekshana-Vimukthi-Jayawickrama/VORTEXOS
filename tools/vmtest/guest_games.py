"""Run inside a disposable Vortex guest through vmrun.py --diag --script."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import traceback
import urllib.request

sys.path.insert(0, "/usr/local/lib/vortex")
import vortex

host = "http://10.0.2.2:8000"
report = {"version": vortex.VERSION, "games": {}, "wine": {}}


def run(*cmd, timeout=25):
    p = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=timeout)
    return {"rc": p.returncode, "out": p.stdout.strip()[-800:], "err": p.stderr.strip()[-800:]}


def shot(title):
    urllib.request.urlopen(host + "/shot/" + title, timeout=30).read()


def unit(*args):
    return run("/usr/bin/systemctl", "--user", *args, timeout=125)


try:
    report["thp"] = Path("/sys/kernel/mm/transparent_hugepage/enabled").read_text().strip()
    report["memory_service"] = run("systemctl", "show", "vortex-compact-memory.service",
                                   "-p", "Result", "-p", "ConditionResult")
    report["free"] = run("df", "-h", "/home")
    report["multiarch"] = run("dpkg", "--print-foreign-architectures")
    report["audio"] = vortex.audio_ready()
    report["db"] = vortex.compatibility_db("/tmp", "Guest probe", "Native", "Test")
    for title in vortex.GAMES:
        if title == "Windows game":
            continue
        unit_name = vortex.unit_name(title)
        game = report["games"][title] = {}
        try:
            handle = vortex.start(title, vortex.command(title, False, True),
                                  dict(os.environ), user_manager=True)
            time.sleep(12)
            game["running"] = handle.poll() is None
            game["unit"] = unit("show", unit_name, "-p", "ActiveState", "-p", "Slice")
            shot(unit_name.split(".")[0])
            game["log"] = run("journalctl", "--user", "-u", unit_name, "-n", "8", "--no-pager")
        except Exception:
            game["error"] = traceback.format_exc()
        finally:
            unit("stop", unit_name)
            time.sleep(2)
    report["gog"] = run("dpkg-query", "-W", "minigalaxy", "dxvk-wine32:i386", "dxvk-wine64")
    report["wine"]["version"] = run("/usr/bin/wine", "--version")
    report["wine"]["init"] = run("/usr/bin/wine", "wineboot", "-i", timeout=150)
    report["wine"]["space"] = run("df", "-h", "/home")
    prefix = Path.home() / ".wine" / "drive_c" / "windows"
    for bits, directory in ((64, "system32"), (32, "syswow64")):
        exe = vortex.windows_game(prefix / directory / "cmd.exe")
        marker = "vortex-probe-" + str(bits)
        result = run("/usr/bin/wine", exe, "/c", "echo", marker, timeout=60)
        result["passed"] = marker in result["out"] and result["rc"] == 0
        report["wine"][str(bits)] = result
    title = "Windows game"
    for bits, exe in reversed(vortex.WINE_DEMOS.items()):
        args = vortex.command(title, False, False) + [vortex.windows_game(exe)]
        handle = vortex.start(title, args, dict(os.environ), True)
        time.sleep(15)
        report["wine"]["game" + bits] = unit("show", vortex.unit_name(title),
                                               "-p", "ActiveState", "-p", "Slice")
        shot("wine-game-" + bits)
        report["wine"]["close" + bits] = run("/usr/bin/wine", "taskkill", "/IM", "winemine.exe")
        for _ in range(20):
            if handle.poll() is not None:
                break
            time.sleep(1)
        if handle.poll() is None:
            report["wine"]["stop" + bits] = unit("stop", vortex.unit_name(title))
        time.sleep(3)
except Exception:
    report["exception"] = traceback.format_exc()
finally:
    body = json.dumps(report).encode()
    urllib.request.urlopen(urllib.request.Request(host + "/result", data=body, method="POST"),
                           timeout=30).read()
