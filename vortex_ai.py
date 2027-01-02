#!/usr/bin/python3
"""AI Mode: train models on this PC.

  vortex-ai status                 what this PC can use and what is running
  vortex-ai setup                  download PyTorch into its own folder (asks nothing)
  vortex-ai train [FILE.py ARGS…]  run a training program; without a file, a short built-in test
  vortex-ai pause | resume | stop | log

Training runs in its own group (vortex-training.slice): the PC does not go to
sleep, other apps come first when the processor is busy, and starting a game
pauses the training until the game ends. A paused training keeps its graphics memory.
Nothing runs in the background when no training is running.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_boost as boost  # noqa: E402

UNIT, SLICE = boost.TRAINING_JOB, boost.TRAINING
SYSTEMCTL = "/usr/bin/systemctl"
INDEX = "https://download.pytorch.org/whl/"
SAMPLE = "/usr/local/lib/vortex/vortex_ai_sample.py"
# What to download: (words, MB to download, MB on disk), rounded up.
BUILDS = {"cu126": ("NVIDIA graphics card (CUDA)", 3000, 7500), "cu128": ("NVIDIA graphics card (CUDA)", 3500, 8500),
          "rocm7.2": ("AMD graphics card (ROCm)", 5500, 19000), "cpu": ("processor only", 300, 1200)}


def folder(home=None):
    path = Path(home or Path.home()) / ".local/share/vortex/ai"
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    return path


def build_for(devices):
    """Which PyTorch fits: devices = [(vendor, device id, driver)] of the graphics cards."""
    for vendor, device, driver in devices:
        if vendor == "0x10de" and driver == "nvidia":
            number = int(device, 16)
            return "cu128" if 0x2B80 <= number < 0x3000 else "cu126"     # RTX 50 needs the newer one
    for vendor, device, driver in devices:
        if vendor == "0x1002" and driver == "amdgpu" and int(device, 16) in range(0x73A0, 0x7600):
            return "rocm7.2"                   # Radeon RX 6000 and newer
    return "cpu"


def devices(root="/"):
    found = []
    for dev in sorted((Path(root) / "sys/bus/pci/devices").glob("*")):
        if boost._read(dev / "class").startswith("0x03"):
            link = dev / "driver"
            found.append((boost._read(dev / "vendor"), boost._read(dev / "device", "0x0"),
                          link.resolve().name if link.exists() else ""))
    return found


def advice(found):
    """A sentence when a graphics card is there but cannot be used yet."""
    if any(v == "0x10de" and d != "nvidia" for v, _, d in found):
        return "Your NVIDIA card needs NVIDIA's driver first. Install it in Drivers, restart, then set up AI Mode."
    return ""


def python(home=None):
    return folder(home) / "env/bin/python"


def installed(home=None):
    """{"build", "version"} of a finished setup, or None."""
    try:
        done = json.loads((folder(home) / "setup.json").read_text())
    except (OSError, ValueError):
        return None
    return done if python(home).exists() else None


def setup(home=None, run=subprocess.run, build=None):
    build = build or build_for(devices())
    words, _, disk = BUILDS[build]
    base = folder(home)
    lock = open(base / "lock", "w")            # held until this program ends
    try:
        import fcntl
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except ImportError:                        # Windows, only for the tests
        pass
    except OSError:
        raise ValueError("The setup is already running.") from None
    if shutil.disk_usage(base).free < (disk * 1.6 + 2000) * 2**20:
        raise ValueError(f"This needs about {round(disk * 1.6 / 1000 + 2)} GB of free space.")
    env, done = base / "env", base / "setup.json"
    done.unlink(missing_ok=True)
    shutil.rmtree(env, ignore_errors=True)
    print(f"Setting up PyTorch for the {words}…", flush=True)
    # Large packages are unpacked next to their target, not in /tmp, which may be memory.
    temp = base / "tmp"
    shutil.rmtree(temp, ignore_errors=True)
    temp.mkdir()
    surroundings = dict(os.environ, TMPDIR=str(temp), PIP_NO_CACHE_DIR="1", PIP_DISABLE_PIP_VERSION_CHECK="1")
    try:
        for argv in (["/usr/bin/python3", "-m", "venv", str(env)],
                     [str(env / "bin/python"), "-m", "pip", "install", "--progress-bar", "off", "--only-binary", ":all:",
                      "torch", "torchvision", "numpy", "--index-url", INDEX + build]):
            if run(argv, env=surroundings).returncode:
                raise ValueError("The download did not finish. Check the internet connection and try again.")
        code = "import torch; print(torch.__version__); print(torch.cuda.is_available())"
        test = run([str(env / "bin/python"), "-c", code], capture_output=True, text=True, env=surroundings)
        lines = test.stdout.split()
        if test.returncode or len(lines) != 2:
            raise ValueError("PyTorch was downloaded but does not start:\n" + test.stderr[-400:])
    except ValueError:
        shutil.rmtree(env, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    result = {"build": build, "version": lines[0], "gpu": lines[1] == "True"}
    done.write_text(json.dumps(result))
    return result


def remove(home=None):
    if state()["active"]:
        raise ValueError("Stop the training first.")
    shutil.rmtree(folder(home) / "env", ignore_errors=True)
    (folder(home) / "setup.json").unlink(missing_ok=True)


def log_file(home=None):
    return folder(home) / "training.log"


def train_command(script, args=(), home=None):
    """The training as its own unit: it survives closing the window and is easy to stop."""
    script = Path(script).resolve(strict=True)
    if script.suffix != ".py":
        raise ValueError("Choose a Python program (.py).")
    if not installed(home):
        raise ValueError("Set up AI Mode first.")
    work = folder(home) if str(script) == str(Path(SAMPLE).resolve()) else script.parent
    log = log_file(home)
    return ["/usr/bin/systemd-run", "--user", "--quiet", "--collect", f"--unit={UNIT}", f"--slice={SLICE}",
            "-p", f"WorkingDirectory={work}", "-p", f"StandardOutput=append:{log}", "-p", f"StandardError=append:{log}",
            "-p", "OOMScoreAdjust=600", "-p", "TimeoutStopSec=30", "-p", "KillSignal=SIGINT",
            "-E", "PYTHONUNBUFFERED=1", "--",
            "/usr/bin/systemd-inhibit", "--what=sleep:idle", "--who=Vortex AI Mode", "--why=Training is running",
            str(python(home)), str(script), *args]


def train(script=SAMPLE, args=(), home=None, run=boost._run):
    if state(run)["active"]:
        raise ValueError("A training is already running.")
    if boost.state_file().exists():
        raise ValueError("A game is running or Gaming Mode is kept on. Start the training after it.")
    argv = train_command(script, args, home)
    resume(run)                                # nothing can start in a paused group
    log_file(home).write_text(f"{Path(script).name} started {time.strftime('%d %b %Y %H:%M')}\n")
    if run(argv, 20)[0] != 0:
        raise ValueError("The training could not be started.")


def state(run=boost._run):
    code, text = run([SYSTEMCTL, "--user", "show", UNIT, "-p", "ActiveState,FreezerState,ActiveEnterTimestampMonotonic"])
    values = dict(line.split("=", 1) for line in text.splitlines() if "=" in line) if code == 0 else {}
    active = values.get("ActiveState") in ("active", "activating", "deactivating")
    started = int(values.get("ActiveEnterTimestampMonotonic") or 0) / 1e6
    frozen = run([SYSTEMCTL, "--user", "show", SLICE, "-p", "FreezerState"])[1].partition("=")[2] if active else ""
    return {"active": active, "paused": active and frozen not in ("", "running"),
            "seconds": int(time.monotonic() - started) if active and started else 0}


def glance(run=boost._run, root="/sys/fs/cgroup"):
    """state() for a window that asks often: starts no program while there is no training."""
    uid = os.getuid()
    manager = Path(root) / f"user.slice/user-{uid}.slice/user@{uid}.service"
    if manager.is_dir() and not (manager / "vortex.slice" / SLICE / UNIT).exists():
        return {"active": False, "paused": False, "seconds": 0}
    return state(run)


def pause(run=boost._run):
    """Freeze the training. Returns True if it is paused now because of this call."""
    now = state(run)
    return now["active"] and not now["paused"] and run([SYSTEMCTL, "--user", "freeze", SLICE], 15)[0] == 0


def resume(run=boost._run):
    return run([SYSTEMCTL, "--user", "thaw", SLICE], 15)[0] == 0


def stop(run=boost._run):
    if state(run)["paused"]:
        resume(run)                            # a frozen program cannot react to stop
    run([SYSTEMCTL, "--user", "stop", UNIT], 40)


def last_lines(count=200, home=None):
    try:
        with log_file(home).open("rb") as file:
            file.seek(max(0, file.seek(0, 2) - 65536))
            text = file.read().decode(errors="replace")
    except OSError:
        return ""
    # Progress bars redraw one line with \r: keep only its last state.
    lines = [re.sub(r"\x1b\[[0-9;]*[A-Za-z]", "", line.rstrip("\r").rsplit("\r", 1)[-1]) for line in text.split("\n")]
    return "\n".join(lines[-count:]).strip()


def gpu_now(run=boost._run):
    """Load, memory and temperature of an NVIDIA or AMD card, read once."""
    code, text = run(["/usr/bin/nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                      "--format=csv,noheader,nounits"], 4)
    if code == 0 and text.count(",") >= 3:
        load, used, total, heat = [v.strip() for v in text.splitlines()[0].split(",")]
        return f"Graphics card {load}% · {used} of {total} MB · {heat} °C"
    for card in Path("/sys/class/drm").glob("card[0-9]/device"):
        load, used, total = (boost._read(card / n) for n in ("gpu_busy_percent", "mem_info_vram_used", "mem_info_vram_total"))
        if load.isdigit() and used.isdigit() and total.isdigit():
            return f"Graphics card {load}% · {int(used) // 2**20} of {int(total) // 2**20} MB"
    return ""


def main(argv):
    action, rest = (argv[1] if len(argv) > 1 else ""), argv[2:]
    if action == "status":
        done, now = installed(), state()
        print("PyTorch:", f"{done['version']}, " + ("graphics card" if done["gpu"] else "processor") if done
              else f"not set up; would use the {BUILDS[build_for(devices())][0]}")
        print("Training:", "paused" if now["paused"] else "running" if now["active"] else "none")
        print(advice(devices()) or gpu_now() or "No graphics card for AI found.")
    elif action == "setup":
        print("Ready:", setup()["version"])
    elif action == "train":
        train(*([rest[0], rest[1:]] if rest else []))
        print("Started. See it with: vortex-ai log")
    elif action in ("pause", "resume", "stop"):
        {"pause": pause, "resume": resume, "stop": stop}[action]()
    elif action == "log":
        print(last_lines())
    else:
        print(__doc__.strip())
        return 2
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv))
    except (ValueError, OSError) as error:
        sys.exit(str(error))
