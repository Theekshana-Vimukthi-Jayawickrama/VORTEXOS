"""Read-only driver checks plus an offline reprobe in a disposable QEMU guest."""
import json
import subprocess
import time
import traceback
import urllib.request

url = "http://10.0.2.2:8000"
app = "/usr/local/lib/vortex/vortex_drivers.py"
result = {}


def run(*args):
    p = subprocess.run(args, text=True, capture_output=True, timeout=35)
    return {"rc": p.returncode, "stdout": p.stdout, "stderr": p.stderr}


try:
    result["boot"] = run("systemctl", "show", "vortex-drivers.service",
                         "-p", "ExecMainStatus", "-p", "Result", "-p", "ExecMainStartTimestamp")
    inventory = run(app, "--json")
    result["scan"] = json.loads(inventory["stdout"])
    result["alias"] = run("/usr/sbin/modprobe", "--resolve-alias",
                          "pci:v00008086d0000100Esv00001AF4sd00001100bc02sc00i00")
    result["policy"] = run("pkaction", "--action-id", "org.vortex.probe", "--verbose")
    proc = subprocess.Popen([app], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    time.sleep(8)
    result["ui"] = proc.poll() is None
    if not result["ui"]:
        result["error"] = proc.stderr.read().decode()
    urllib.request.urlopen(url + "/shot/04-driver-manager", timeout=30).read()
    result["reprobe"] = run("pkexec", "--disable-internal-agent",
                            "/usr/local/lib/vortex/vortex-probe")
except Exception:
    result["exception"] = traceback.format_exc()
finally:
    urllib.request.urlopen(urllib.request.Request(url + "/result", data=json.dumps(result).encode()),
                           timeout=30).read()
