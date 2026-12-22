# Runs inside the Vortex guest as the live user (exec'd from a one-line
# python3 command typed into xterm). Collects facts and functional test
# results, then POSTs them to the host harness. Test-only code: not in the ISO.
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
import wave
import struct
import math

HOST = "http://10.0.2.2:8000"
R = {"errors": []}
sys.path.insert(0, "/usr/local/lib/vortex")


def run(cmd, timeout=20):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return {"rc": p.returncode, "out": p.stdout[-6000:], "err": p.stderr[-1500:]}
    except Exception as e:
        return {"rc": None, "out": "", "err": repr(e)}


def shot(name):
    try:
        urllib.request.urlopen(f"{HOST}/shot/{name}", timeout=20).read()
    except Exception as e:
        R["errors"].append(f"shot {name}: {e!r}")


def meminfo():
    out = {}
    for line in open("/proc/meminfo"):
        k, v = line.split(":")
        out[k] = int(v.split()[0])
    return out


def processes():
    rows = []
    for pid in os.listdir("/proc"):
        if not pid.isdigit():
            continue
        try:
            status = open(f"/proc/{pid}/status").read()
            fields = dict(l.split(":", 1) for l in status.splitlines() if ":" in l)
            rss = int(fields.get("VmRSS", "0 kB").split()[0])
            uid = int(fields["Uid"].split()[0])
            comm = fields["Name"].strip()
            cg = open(f"/proc/{pid}/cgroup").read().strip().split("::")[-1]
            pss = None
            try:
                for l in open(f"/proc/{pid}/smaps_rollup"):
                    if l.startswith("Pss:"):
                        pss = int(l.split()[1])
            except OSError:
                pass
            adj = open(f"/proc/{pid}/oom_score_adj").read().strip()
            rows.append({"pid": int(pid), "comm": comm, "uid": uid, "rss_kib": rss, "pss_kib": pss,
                         "oom_adj": int(adj), "cgroup": cg})
        except Exception:
            continue
    rows.sort(key=lambda r: -r["rss_kib"])
    return rows


def unit_prop(unit, prop, user=True):
    cmd = ["systemctl"] + (["--user"] if user else []) + ["show", unit, "-p", prop, "--value"]
    return run(cmd)["out"].strip()


def step(name, fn):
    try:
        R[name] = fn()
    except Exception as e:
        R[name] = {"exception": repr(e)}


# 1. Snapshot first, before this script starts anything else.
R["meminfo_at_diag_start"] = meminfo()
R["processes"] = processes()
R["self_comm_note"] = "includes xterm, bash and this python3 process"

step("system_running", lambda: run(["systemctl", "list-units", "--type=service", "--state=running", "--no-legend", "--plain", "--no-pager"])["out"])
step("user_running", lambda: run(["systemctl", "--user", "list-units", "--type=service", "--state=running", "--no-legend", "--plain", "--no-pager"])["out"])
step("failed_units", lambda: run(["systemctl", "--failed", "--no-legend", "--plain", "--no-pager"])["out"])
step("user_failed_units", lambda: run(["systemctl", "--user", "--failed", "--no-legend", "--plain", "--no-pager"])["out"])
step("checks", lambda: {
    "id": run(["id"])["out"].strip(),
    "kernel": open("/proc/sys/kernel/osrelease").read().strip(),
    "cmdline": open("/proc/cmdline").read().strip(),
    "swappiness": open("/proc/sys/vm/swappiness").read().strip(),
    "page_cluster": open("/proc/sys/vm/page-cluster").read().strip(),
    "watermark_scale_factor": open("/proc/sys/vm/watermark_scale_factor").read().strip(),
    "lru_gen": open("/sys/kernel/mm/lru_gen/enabled").read().strip(),
    "lru_gen_min_ttl": open("/sys/kernel/mm/lru_gen/min_ttl_ms").read().strip(),
    "zswap": open("/sys/module/zswap/parameters/enabled").read().strip() if os.path.exists("/sys/module/zswap/parameters/enabled") else "n/a",
    "swaps": open("/proc/swaps").read(),
    "zramctl": run(["zramctl"])["out"],
    "active": run(["systemctl", "is-active", "nftables", "earlyoom", "NetworkManager", "lightdm", "bluetooth", "systemd-timesyncd", "vortex-firefox-lowram"])["out"].split(),
    "lowram_unit": run(["systemctl", "show", "vortex-firefox-lowram", "-p", "ConditionResult", "-p", "ActiveState", "-p", "Result"])["out"],
    "firefox_policy_is_lowram": open("/etc/firefox-esr/policies.json").read() == open("/usr/share/vortex/firefox/policies-lowram.json").read(),
    "apparmor": open("/sys/module/apparmor/parameters/enabled").read().strip(),
    "pipewire_before_audio": run(["systemctl", "--user", "is-active", "pipewire.service"])["out"].strip(),
    "user_slice_memlow": unit_prop("user.slice", "MemoryLow", user=False),
    "game_slice": {p: unit_prop("vortex-game.slice", p) for p in ("MemoryLow", "CPUWeight")},
    "earlyoom_cmd": open([f"/proc/{p['pid']}/cmdline" for p in R["processes"] if p["comm"] == "earlyoom"][0]).read().replace("\0", " ") if any(p["comm"] == "earlyoom" for p in R["processes"]) else "not running",
    "journal_usage": run(["journalctl", "--user", "--disk-usage"])["out"].strip(),
    "run_tmpfs": run(["df", "-k", "/run", "/run/live/overlay", "/tmp"])["out"],
    "vulkaninfo": run(["vulkaninfo", "--summary"], timeout=30)["out"][-1500:],
    "nm_applet_running": any(p["comm"] == "nm-applet" for p in R["processes"]),
    "thp": open("/sys/kernel/mm/transparent_hugepage/enabled").read().strip(),
    "min_free_kbytes": open("/proc/sys/vm/min_free_kbytes").read().strip(),
    "zoneinfo": run(["grep", "-E", "^Node|pages free|^ +(min|low|high) |managed|protection", "/proc/zoneinfo"])["out"],
    "launcher_running": any("vortex" in p["comm"] for p in R["processes"]),
})


def profile():
    import vortex_hw
    res = vortex_hw.detect()
    return {"profile": res["profile"], "summary": vortex_hw.summary(res)}


step("profile", profile)


def network():
    out = {"nmcli": run(["nmcli", "-t", "-f", "DEVICE,TYPE,STATE,CONNECTION", "device"])["out"],
           "general": run(["nmcli", "-t", "general"])["out"]}
    try:
        out["dns"] = socket.getaddrinfo("deb.debian.org", 443)[0][4][0]
    except Exception as e:
        out["dns"] = repr(e)
    try:
        out["http_host"] = urllib.request.urlopen(f"{HOST}/ping", timeout=10).read().decode()
    except Exception as e:
        out["http_host"] = repr(e)
    try:
        out["https_internet"] = urllib.request.urlopen("https://deb.debian.org/debian/", timeout=20).status
    except Exception as e:
        out["https_internet"] = repr(e)
    return out


step("network", network)


def audio():
    out = {"pipewire_before": run(["systemctl", "--user", "is-active", "pipewire.service"])["out"].strip()}
    path = "/tmp/vortex-tone.wav"
    with wave.open(path, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000)
        w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 48000))) for i in range(48000)))
    t0 = time.time()
    while time.time() - t0 < 15:
        if run(["wpctl", "inspect", "@DEFAULT_AUDIO_SINK@"])["rc"] == 0:
            break
        time.sleep(0.3)
    out["sink_ready_after_s"] = round(time.time() - t0, 1)
    out["pw_play"] = run(["pw-play", path], timeout=20)
    out["pipewire_after"] = run(["systemctl", "--user", "is-active", "pipewire.service", "wireplumber.service"])["out"].split()
    out["wpctl_status"] = run(["wpctl", "status"])["out"][:3000]
    out["volume_key_cmd"] = run(["/usr/bin/wpctl", "set-volume", "-l", "1.0", "@DEFAULT_AUDIO_SINK@", "5%+"])
    out["volume"] = run(["wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])["out"].strip()
    out["audio_processes"] = [{k: p[k] for k in ("comm", "rss_kib", "pss_kib")} for p in processes()
                              if p["comm"] in ("pipewire", "pipewire-pulse", "wireplumber")]
    return out


step("audio", audio)


def usb():
    devs = []
    base = "/sys/bus/usb/devices"
    for d in sorted(os.listdir(base)):
        p = os.path.join(base, d, "product")
        if os.path.exists(p):
            devs.append(open(p).read().strip())
    out = {"usb_devices": devs, "lsblk": run(["lsblk", "-o", "NAME,TRAN,RM,SIZE,FSTYPE,LABEL,MOUNTPOINTS"])["out"],
           "udisksctl": run(["udisksctl", "status"])}
    return out


step("usb", usb)


def gaming_mode():
    import vortex
    env = dict(os.environ)
    out = {"user_manager": vortex.user_manager_available(),
           "bg_weight_before": unit_prop("vortex-background.slice", "CPUWeight")}
    args = vortex.command("Neverball", False, os.access("/usr/games/gamemoderun", os.X_OK), False)
    h = vortex.start("Neverball", args, env, out["user_manager"])
    out["handle"] = type(h).__name__
    time.sleep(12)
    shot("04-neverball")
    out["running"] = h.poll() is None
    out["bg_weight_during"] = unit_prop("vortex-background.slice", "CPUWeight")
    out["game_unit_slice"] = unit_prop(vortex.unit_name("Neverball"), "Slice")
    out["gamemoded"] = run(["gamemoded", "-s"])["out"].strip()
    game = [p for p in processes() if p["comm"] == "neverball"]
    out["game_process"] = game[:1]
    out["mem_during_game"] = meminfo()
    run(["systemctl", "--user", "stop", vortex.unit_name("Neverball")])
    time.sleep(3)
    out["running_after_stop"] = h.poll() is None
    out["bg_weight_after"] = unit_prop("vortex-background.slice", "CPUWeight")
    return out


step("gaming_mode", gaming_mode)


def apps():
    import vortex
    env = dict(os.environ)
    out = {}
    for name, comm, wait in (("Browser", "firefox-esr", 25), ("Music & video", "vlc", 10)):
        before = meminfo()["MemAvailable"]
        vortex.start(name, vortex.APPS[name], env, vortex.user_manager_available())
        time.sleep(wait)
        procs = [p for p in processes() if p["comm"] in (comm, "Isolated Web Co", "Web Content", "WebExtensions",
                                                         "RDD Process", "Socket Process", "Privileged Cont", "Utility Process", "forkserver")]
        out[name] = {"processes": [{k: p[k] for k in ("comm", "rss_kib", "pss_kib", "oom_adj", "cgroup")} for p in procs],
                     "mem_available_drop_kib": before - meminfo()["MemAvailable"]}
        shot("05-" + comm)
        run(["pkill", "-x", comm])
        time.sleep(4)
    subprocess.Popen(["/usr/bin/choom", "-n", "900", "--", "/usr/bin/systemd-run", "--user", "--quiet",
                          "--collect", "--scope", "--slice=vortex-background.slice", "--", "/usr/bin/pcmanfm"])
    time.sleep(6)
    out["pcmanfm"] = [{k: q[k] for k in ("comm", "rss_kib", "oom_adj", "cgroup")} for q in processes() if q["comm"] == "pcmanfm"]
    shot("06-pcmanfm")
    run(["pkill", "-x", "pcmanfm"])
    return out


step("apps", apps)
R["meminfo_at_end"] = meminfo()
body = json.dumps(R).encode()
urllib.request.urlopen(urllib.request.Request(f"{HOST}/result", data=body, method="POST"), timeout=30).read()
print("Vortex diagnostics sent")
