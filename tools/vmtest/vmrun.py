#!/usr/bin/python3
"""Boot the Vortex ISO in QEMU/KVM, measure idle RAM without touching the
guest, then optionally run in-guest diagnostics.

Idle RAM = MemTotal - MemAvailable as reported by the guest kernel through
the virtio balloon statistics (no login, no process started in the guest).
"""
import argparse
import http.server
import json
import os
import shutil
import socket
import subprocess
import threading
import time

BG = bytes((16, 22, 34))  # #101622, the Vortex desktop background


class QMP:
    def __init__(self, path):
        for _ in range(900):
            try:
                self.sock = socket.socket(socket.AF_UNIX)
                self.sock.connect(path)
                break
            except OSError:
                self.sock.close()
                time.sleep(0.1)
        else:
            raise TimeoutError(f"QEMU monitor unavailable: {path}")
        self.file = self.sock.makefile("rw")
        self.lock = threading.Lock()
        self.file.readline()
        self.cmd("qmp_capabilities")

    def cmd(self, name, **args):
        with self.lock:
            self.file.write(json.dumps({"execute": name, "arguments": args}) + "\n")
            self.file.flush()
            while True:
                reply = json.loads(self.file.readline())
                if "event" in reply:
                    continue
                if "error" in reply:
                    raise RuntimeError(f"{name}: {reply['error']}")
                return reply.get("return")


def bg_fraction(path):
    with open(path, "rb") as handle:
        data = handle.read()
    # P6\n<w> <h>\n255\n
    parts = data.split(b"\n", 3)
    width, height = map(int, parts[1].split())
    pixels = parts[3]
    total = width * height
    step = 7  # sample every 7th pixel
    hits = sum(1 for i in range(0, total, step) if pixels[i * 3:i * 3 + 3] == BG)
    return hits / (total / step)


def lit_fraction(path):
    """Share of sampled pixels that are not black."""
    with open(path, "rb") as handle:
        data = handle.read()
    parts = data.split(b"\n", 3)
    width, height = map(int, parts[1].split())
    pixels = parts[3]
    total = width * height
    hits = sum(1 for i in range(0, total, 7) if pixels[i * 3:i * 3 + 3] != b"\0\0\0")
    return hits / (total / 7)


def shot(qmp, outdir, name):
    ppm = os.path.join(outdir, name + ".ppm")
    qmp.cmd("screendump", filename=ppm)
    time.sleep(0.5)
    png = ppm[:-4] + ".png"
    subprocess.run(["python3", "/work/vm/ppm2png.py", ppm, png], check=False)
    return png


KEYS = {" ": "spc", "-": "minus", "=": "equal", ".": "dot", ",": "comma", "/": "slash",
        ";": "semicolon", "'": "apostrophe", "[": "bracket_left", "]": "bracket_right",
        "\\": "backslash", "`": "grave_accent"}
SHIFTED = {"_": "minus", "+": "equal", ">": "dot", "<": "comma", "?": "slash", ":": "semicolon",
           '"': "apostrophe", "{": "bracket_left", "}": "bracket_right", "|": "backslash",
           "~": "grave_accent", "!": "1", "@": "2", "#": "3", "$": "4", "%": "5", "^": "6",
           "&": "7", "*": "8", "(": "9", ")": "0"}


def type_text(qmp, text):
    for ch in text:
        if ch.isalpha() or ch.isdigit():
            keys = ["shift", ch.lower()] if ch.isupper() else [ch]
        elif ch in KEYS:
            keys = [KEYS[ch]]
        else:
            keys = ["shift", SHIFTED[ch]]
        qmp.cmd("send-key", keys=[{"type": "qcode", "data": k} for k in keys])
        time.sleep(0.03)


def press(qmp, *keys):
    qmp.cmd("send-key", keys=[{"type": "qcode", "data": k} for k in keys])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--iso", required=True)
    ap.add_argument("--mem", type=int, required=True)
    ap.add_argument("--firmware", choices=("bios", "uefi"), default="bios")
    ap.add_argument("--label", required=True)
    ap.add_argument("--idle", type=int, default=300)
    ap.add_argument("--diag", action="store_true")
    ap.add_argument("--usb", help="raw disk image to attach as USB stick")
    ap.add_argument("--cpu", default="host")
    ap.add_argument("--out", default="/work/results")
    ap.add_argument("--script", default="/work/vm/guest_diag.py")
    ap.add_argument("--audio", default="hda", choices=("hda", "ac97"))
    ap.add_argument("--entry", type=int, default=0, help="boot menu entry index (0 = default)")
    ap.add_argument("--append", default="", help="extra kernel options typed at the BIOS boot menu")
    args = ap.parse_args()
    outdir = os.path.join(args.out, args.label)
    os.makedirs(outdir, exist_ok=True)
    qmp_path = f"/tmp/qmp-{args.label}.sock"
    if os.path.exists(qmp_path):
        os.unlink(qmp_path)
    cmd = ["qemu-system-x86_64", "-enable-kvm", "-cpu", args.cpu, "-smp", "2", "-m", str(args.mem),
           "-cdrom", args.iso, "-boot", "d", "-display", "none", "-vga", "std",
           "-device", "virtio-balloon-pci,id=balloon0",
           "-qmp", f"unix:{qmp_path},server,nowait",
           "-nic", "user,model=virtio-net-pci",
           "-audiodev", "none,id=snd",
           "-device", "qemu-xhci,id=xhci", "-device", "usb-tablet",
           "-rtc", "base=utc"]
    cmd += (["-device", "intel-hda", "-device", "hda-duplex,audiodev=snd"] if args.audio == "hda"
            else ["-device", "AC97,audiodev=snd"])
    if args.firmware == "uefi":
        vars_copy = f"/tmp/vars-{args.label}.fd"
        shutil.copy("/usr/share/OVMF/OVMF_VARS_4M.fd", vars_copy)
        cmd += ["-drive", "if=pflash,format=raw,readonly=on,file=/usr/share/OVMF/OVMF_CODE_4M.fd",
                "-drive", f"if=pflash,format=raw,file={vars_copy}"]
    if args.usb:
        cmd += ["-drive", f"if=none,id=stick,format=raw,file={args.usb}",
                "-device", "usb-storage,bus=xhci.0,drive=stick"]
    result = {"label": args.label, "mem_mib": args.mem, "firmware": args.firmware, "cpu": args.cpu}
    start = time.time()
    proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(os.path.join(outdir, "qemu.log"), "w"))
    try:
        qmp = QMP(qmp_path)
    except Exception:
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=30)
        raise
    # Boot menu: wait until something is drawn (OVMF is slower than SeaBIOS),
    # let the menu settle, then press Enter on the default entry.
    menu = os.path.join(outdir, "menu.ppm")
    for _ in range(60):
        time.sleep(1)
        try:
            qmp.cmd("screendump", filename=menu)
            time.sleep(0.2)
            if lit_fraction(menu) > 0.01:
                break
        except Exception:
            pass
    # OVMF draws its logo before GRUB; give UEFI time to reach the GRUB menu.
    time.sleep(15 if args.firmware == "uefi" else 3)
    result["menu_seen_s"] = round(time.time() - start, 1)
    shot(qmp, outdir, "00-bootmenu")
    for _ in range(args.entry):
        press(qmp, "down")
        time.sleep(0.5)
    result["entry"] = args.entry
    if args.append:
        press(qmp, "tab")
        time.sleep(1)
        type_text(qmp, " " + args.append)
        result["append"] = args.append
    press(qmp, "ret")
    desktop = None
    while time.time() - start < 900:
        time.sleep(3)
        ppm = os.path.join(outdir, "poll.ppm")
        try:
            qmp.cmd("screendump", filename=ppm)
            time.sleep(0.3)
            if bg_fraction(ppm) > 0.4:
                desktop = time.time()
                break
        except Exception:
            pass
    if not desktop:
        shot(qmp, outdir, "99-no-desktop")
        result["error"] = "desktop not detected within 900 s"
        print(json.dumps(result))
        qmp.cmd("quit")
        return
    result["boot_to_desktop_s"] = round(desktop - start, 1)
    time.sleep(5)
    shot(qmp, outdir, "01-desktop")
    qmp.cmd("qom-set", path="/machine/peripheral/balloon0", property="guest-stats-polling-interval", value=2)
    remaining = args.idle - (time.time() - desktop)
    time.sleep(max(0, remaining))
    time.sleep(3)  # let one fresh stats sample arrive
    stats = qmp.cmd("qom-get", path="/machine/peripheral/balloon0", property="guest-stats")
    s = stats["stats"]
    result["idle_after_desktop_s"] = round(time.time() - desktop, 1)
    result["mem_total_mib"] = round(s["stat-total-memory"] / 2**20, 1)
    result["mem_available_mib"] = round(s["stat-available-memory"] / 2**20, 1)
    result["mem_free_mib"] = round(s["stat-free-memory"] / 2**20, 1)
    result["disk_caches_mib"] = round(s["stat-disk-caches"] / 2**20, 1)
    result["used_mib"] = round(result["mem_total_mib"] - result["mem_available_mib"], 1)
    result["used_mb"] = round(result["used_mib"] * 1.048576, 1)
    result["swap_in_pages"] = s.get("stat-swap-in")
    shot(qmp, outdir, "02-idle-reading")
    if args.diag:
        result["diag"] = run_diag(qmp, outdir, args.script)
    with open(os.path.join(outdir, "result.json"), "w") as handle:
        json.dump(result, handle, indent=1)
    print(json.dumps({k: v for k, v in result.items() if k != "diag"}))
    qmp.cmd("quit")
    proc.wait(timeout=30)


def run_diag(qmp, outdir, script):
    box = {}
    done = threading.Event()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/d.py":
                body = open(script, "rb").read()
            elif self.path.startswith("/shot/"):
                shot(qmp, outdir, self.path.split("/")[-1])
                body = b"ok"
            else:
                body = b"pong"
            self.send_response(200)
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            data = self.rfile.read(int(self.headers["Content-Length"]))
            box.update(json.loads(data))
            self.send_response(200)
            self.end_headers()
            done.set()

    server = http.server.ThreadingHTTPServer(("0.0.0.0", 8000), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    line = "python3 -c \"import urllib.request as u;exec(u.urlopen('http://10.0.2.2:8000/d.py').read())\""
    box["attempts"] = 0
    for attempt in range(1, 4):
        box["attempts"] = attempt
        before = os.path.join(outdir, "pre.ppm")
        qmp.cmd("screendump", filename=before)
        time.sleep(0.5)
        base = bg_fraction(before)
        press(qmp, "ctrl", "alt", "t")
        opened = False
        for _ in range(10):
            time.sleep(2)
            qmp.cmd("screendump", filename=before)
            time.sleep(0.3)
            if bg_fraction(before) < base - 0.03:
                opened = True
                break
        shot(qmp, outdir, f"03-terminal-{attempt}")
        if not opened:
            time.sleep(3)
            continue
        time.sleep(2)
        type_text(qmp, line)
        press(qmp, "ret")
        if done.wait(600):
            break
    if not done.is_set():
        shot(qmp, outdir, "98-diag-timeout")
        box["error"] = "diagnostics did not report back"
    server.shutdown()
    with open(os.path.join(outdir, "diag.json"), "w") as handle:
        json.dump(box, handle, indent=1)
    return box


if __name__ == "__main__":
    main()
