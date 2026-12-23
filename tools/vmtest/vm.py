#!/usr/bin/python3
"""Boot a Vortex image in QEMU/KVM with a root shell on the serial port.

    vm = VM("name", mem=4096, iso="dev.iso", kernel="vmlinuz", initrd="initrd")
    vm.shell("systemctl is-system-running")
    vm.shot("desktop")          # PNG in the output folder
    vm.key("ctrl", "alt", "t"); vm.type("text"); vm.click(x, y)

The debug shell exists only because of kernel options given here (or added to
an installed test disk); images never contain it.
"""
import base64
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vmrun import QMP, press, shot, type_text  # noqa: E402

DEBUG = "console=tty0 systemd.debug-shell=1 systemd.default_debug_tty=ttyS0"
LIVE = ("boot=live components live-config.nocomponents=sudo live-config.nottyautologin "
        "live-config.hostname=vortex live-config.user-fullname=Vortex live-config.user-default-groups=audio,video,plugdev,netdev,render,input,gamemode zswap.enabled=0 quiet ")
OVMF = "/usr/share/OVMF/"


class VM:
    def __init__(self, name, mem=4096, iso=None, kernel=None, initrd=None, disks=(), uefi=False,
                 append="", out="/work/results", cpus=2, secure=False, extra=()):
        self.dir = Path(out) / name
        self.dir.mkdir(parents=True, exist_ok=True)
        self.sock = str(self.dir / "s")
        qmp = str(self.dir / "q")
        for path in (self.sock, qmp):
            Path(path).unlink(missing_ok=True)
        cmd = ["qemu-system-x86_64", "-enable-kvm", "-cpu", "host", "-smp", str(cpus), "-m", str(mem),
               "-display", "none", "-vga", "none", "-device", "VGA,xres=1280,yres=800,vgamem_mb=32", "-qmp", f"unix:{qmp},server,nowait",
               "-serial", f"unix:{self.sock},server,nowait", "-nic", "user,model=virtio-net-pci",
               "-audiodev", "none,id=snd", "-device", "intel-hda", "-device", "hda-duplex,audiodev=snd",
               "-device", "qemu-xhci", "-device", "usb-tablet", "-device", "virtio-balloon-pci,id=balloon0", *extra]
        if uefi:
            vars_file = self.dir / "vars.fd"
            kind = ".ms" if secure else ""
            if not vars_file.exists():
                shutil.copy(f"{OVMF}OVMF_VARS_4M{kind}.fd", vars_file)
            cmd += ["-machine", "q35,smm=on"] if secure else ["-machine", "q35"]
            if secure:
                cmd += ["-global", "driver=cfi.pflash01,property=secure,value=on"]
            code = f"{OVMF}OVMF_CODE_4M{'.secboot' if secure else ''}.fd"
            cmd += ["-drive", f"if=pflash,format=raw,readonly=on,file={code}",
                    "-drive", f"if=pflash,format=raw,file={vars_file}"]
        if iso:
            cmd += ["-drive", f"file={iso},media=cdrom,readonly=on"]
        for disk in disks:
            cmd += ["-drive", f"file={disk},format=qcow2,if=virtio,cache=unsafe"]
        if kernel:
            cmd += ["-kernel", kernel, "-initrd", initrd, "-append", f"{LIVE} {DEBUG} {append}"]
        self.process = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(self.dir / "qemu.log", "w"))
        self.qmp = QMP(qmp)
        self.serial = None
        self.started = time.time()
        self.disk_boot = not kernel

    def _connect(self):
        self.serial = socket.socket(socket.AF_UNIX)
        self.serial.connect(self.sock)
        self.serial.settimeout(0.3)

    def _read(self, until, timeout):
        data, end = "", time.time() + timeout
        while time.time() < end:
            try:
                data += self.serial.recv(65536).decode(errors="replace")
            except (TimeoutError, socket.timeout):
                pass
            if re.search(until, data):
                return data
        self.serial.sendall(b"\x03")        # interrupt a stuck command
        raise TimeoutError(f"no answer in {timeout} s: {data[-300:]!r}")

    def wait_shell(self, timeout=120):
        if self.serial is None:
            self._connect()
        end = time.time() + timeout
        # Typing into the firmware or GRUB would open their menus.
        if self.disk_boot:
            time.sleep(max(0, min(20 - (time.time() - self.started), timeout - 4)))
        while time.time() < end:
            self.serial.sendall(b"\nstty -echo; PS1=; echo vm-$((40+2))-ready\n")
            try:
                self._read("vm-42-ready", 3)
                time.sleep(0.3)
                try:
                    while self.serial.recv(65536):
                        pass
                except (TimeoutError, socket.timeout):
                    pass
                return round(time.time() - self.started, 1)
            except TimeoutError:
                continue
        raise TimeoutError("no serial shell")

    def shell(self, command, timeout=30):
        """Run as root; returns (exit code, output)."""
        code = base64.b64encode(command.encode()).decode()
        # The tty line limit is 4096 bytes: send long scripts in pieces.
        self.serial.sendall(b": > /run/vm.b64\n")
        for i in range(0, len(code), 900):
            self.serial.sendall(f"printf %s '{code[i:i + 900]}' >> /run/vm.b64\n".encode())
            time.sleep(0.02)
        self.serial.sendall(b"echo BEG''IN; base64 -d /run/vm.b64 > /run/vm.sh; bash /run/vm.sh </dev/null 2>&1; echo EN''D:$?:\n")
        text = self._read(r"END:\d+:", timeout)
        body = text[text.index("BEGIN") + 5:] if "BEGIN" in text else text
        match = re.search(r"END:(\d+):", body)
        return int(match[1]), body[:match.start()].replace("\r", "").strip()

    def user(self, command, timeout=30, name="user"):
        """Run in the desktop user's graphical session."""
        env = ("DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/1000 DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/1000/bus "
               "XAUTHORITY=$(ls /home/*/.Xauthority /run/lightdm/*/xauthority 2>/dev/null | head -1)")
        name = "$(id -nu 1000)" if name == "user" else name
        quoted = command.replace("'", "'\\''")
        return self.shell(f"cd /home/$(id -nu 1000); su {name} -s /bin/bash -c 'export {env}; {quoted}'", timeout)

    def desktop(self, timeout=100):
        """Wait until the window manager runs. Returns seconds since power-on."""
        end = time.time() + timeout
        while time.time() < end:
            if self.shell("pgrep -x icewm >/dev/null && ! pgrep -f vortex-session >/dev/null")[0] == 0:
                return round(time.time() - self.started, 1)
            time.sleep(1)
        raise TimeoutError("no desktop")

    def shot(self, name):
        return shot(self.qmp, str(self.dir), name)

    def key(self, *keys):
        press(self.qmp, *keys)

    def type(self, text):
        type_text(self.qmp, text)

    def click(self, x, y, width=1280, height=800):
        move = [{"type": "abs", "data": {"axis": a, "value": int(v * 32767 / s)}}
                for a, v, s in (("x", x, width), ("y", y, height))]
        self.qmp.cmd("input-send-event", events=move)
        time.sleep(0.12)
        for down in (True, False):
            self.qmp.cmd("input-send-event", events=[{"type": "btn", "data": {"down": down, "button": "left"}}])
            time.sleep(0.08)

    def idle_ram(self):
        """MemTotal - MemAvailable in MiB, read from outside the guest."""
        path = "/machine/peripheral/balloon0"
        self.qmp.cmd("qom-set", path=path, property="guest-stats-polling-interval", value=1)
        time.sleep(3)
        stats = self.qmp.cmd("qom-get", path=path, property="guest-stats")["stats"]
        return round((stats["stat-total-memory"] - stats["stat-available-memory"]) / 2**20, 1)

    def push(self, repo):
        """Copy the repository's image files into the running guest."""
        import http.server
        import io
        import tarfile
        import threading
        repo, buffer = Path(repo), io.BytesIO()
        with tarfile.open(fileobj=buffer, mode="w:gz") as tar:
            def add(path, name):
                info = tar.gettarinfo(path, name)
                info.uid = info.gid = 0
                info.uname = info.gname = "root"
                run = name.startswith(("usr/local/", "etc/grub.d/")) or name.endswith("icewm/startup")
                info.mode = 0o755 if run else 0o644
                with open(path, "rb") as handle:
                    tar.addfile(info, handle)
            for path in sorted((repo / "rootfs").rglob("*")):
                if path.is_file():
                    add(path, str(path.relative_to(repo / "rootfs")))
            for path in repo.glob("vortex*.py"):
                add(path, "usr/local/lib/vortex/" + path.name)
        data = buffer.getvalue()

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *_):
                pass
        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        fetch = ("python3 -c \"import urllib.request as u; open('/run/push.tgz','wb').write(u.urlopen("
                 f"'http://10.0.2.2:{server.server_port}/').read())\" && tar -C / --no-same-owner -xzf /run/push.tgz"
                 " && systemctl daemon-reload")
        try:
            return self.shell(fetch, 40)
        finally:
            server.shutdown()

    def off(self, clean=True):
        try:
            if clean and self.serial:
                self.serial.sendall(b"systemctl poweroff\n")
                self.process.wait(timeout=40)
                return
        except (OSError, subprocess.TimeoutExpired):
            pass
        self.process.kill()
        self.process.wait()
