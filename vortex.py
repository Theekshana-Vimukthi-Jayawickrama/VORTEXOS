#!/usr/bin/python3
"""Vortex live session controller. No privileged operations."""
import os
import subprocess
from pathlib import Path

APPS = {
    "Neverball": ["/usr/games/neverball"],
    "Browser": ["/usr/bin/firefox-esr"],
    "Music & video": ["/usr/bin/vlc"],
    "OBS Studio": ["/usr/bin/obs"],
}


def obs_running():
    for entry in Path("/proc").glob("[0-9]*/comm"):
        try:
            if entry.stat().st_uid == os.getuid() and entry.read_text().strip() == "obs":
                return True
        except OSError:
            continue
    return False


def command(name, stream, gamemode, overlay=False):
    if name == "OBS Studio" and not stream:
        raise ValueError("Select Stream first.")
    args = APPS[name].copy()
    if name == "Neverball":
        if overlay:
            args.insert(0, "/usr/bin/mangohud")
        if not stream and gamemode:
            args.insert(0, "/usr/games/gamemoderun")
    return args


def read(path, default="unknown"):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def report():
    cpu = next((s.partition(":")[2].strip() for s in read("/proc/cpuinfo").splitlines()
                if s.startswith("model name")), "unknown")
    lines = [cpu, memory()]
    vendors = {"0x1002": "AMD", "0x8086": "Intel", "0x10de": "NVIDIA"}
    for device in Path("/sys/bus/pci/devices").glob("*"):
        if read(device / "class").startswith("0x03"):
            vendor = read(device / "vendor")
            driver = device / "driver"
            lines.append(f"GPU  {vendors.get(vendor, vendor)} {read(device / 'device')} · "
                         + (driver.resolve().name if driver.exists() else "no driver detected"))
    for battery in Path("/sys/class/power_supply").glob("BAT*"):
        lines.append(f"Battery  {read(battery/'capacity')}% · {read(battery/'status')}")
    lines.append("ZRAM swap  " + ("active" if "/dev/zram" in read("/proc/swaps") else "not detected"))
    lines.append("AppArmor kernel flag  " + read("/sys/module/apparmor/parameters/enabled"))
    try:
        result = subprocess.run(["/usr/bin/systemctl", "is-active", "nftables"],
                                capture_output=True, text=True, timeout=2)
        state = result.stdout.strip() or "unknown"
    except (OSError, subprocess.TimeoutExpired):
        state = "unknown"
    lines.append("Firewall service  " + state)
    return "\n".join(lines)


def backup(folder, target):
    from zipfile import ZipFile, ZIP_DEFLATED
    folder = Path(folder).resolve(strict=True)
    target = Path(target).resolve()
    if not folder.is_dir() or target.is_relative_to(folder):
        raise ValueError("Choose a destination outside the save folder.")
    paths = [p for p in folder.rglob("*") if not p.is_symlink() and p.is_file()]
    if not paths:
        raise ValueError("No save files found.")
    with ZipFile(target, "x", compression=ZIP_DEFLATED, compresslevel=1) as archive:
        for path in paths:
            archive.write(path, path.relative_to(folder))
    return len(paths)


def memory():
    data = {line.split(':')[0]: int(line.split()[1])
            for line in Path('/proc/meminfo').read_text().splitlines()
            if line.startswith(('MemAvailable:', 'MemTotal:'))}
    return f"{data['MemAvailable']//1024:,} MiB available  /  {data['MemTotal']//1024:,} MiB"


def main():
    import tkinter as tk
    from tkinter import messagebox, filedialog
    if os.geteuid() == 0:
        raise SystemExit("Open Vortex as a regular desktop user.")
    root = tk.Tk()
    root.title("Vortex  /  Play")
    bg, panel, mint = "#101622", "#223049", "#69ebc6"
    root.configure(bg=bg, padx=26, pady=22)
    root.resizable(False, False)
    stream = obs_running()
    game = studio = None
    def label(text, size=11, color="white"):
        item = tk.Label(root, text=text, fg=color, bg=bg, font=("DejaVu Sans", size))
        item.pack(anchor="w", pady=5)
        return item
    label("V O R T E X    /    0.1    LIVE", 10, mint)
    label("Play session", 23)
    modes = tk.Frame(root, bg=bg)
    modes.pack(fill="x", pady=8)
    def button(parent, title, action):
        return tk.Button(parent, text=title, command=action, bg=panel, fg="white",
                         relief="flat", padx=16, pady=10, font=("DejaVu Sans", 11))
    def active(proc):
        return proc is not None and proc.poll() is None
    def select(value):
        nonlocal stream
        if not value and (active(studio) or obs_running()):
            messagebox.showinfo("OBS is open", "Finish recording or streaming and close OBS first.")
            return
        stream = value
        refresh()
    choices = [button(modes, title, lambda v=v: select(v))
               for v, title in enumerate(["Non-Stream", "Stream"])]
    for item in choices:
        item.pack(side="left", expand=True, fill="x", padx=2)
    note = label("", 10, "#b9cbe3")
    def launch(name):
        nonlocal game, studio
        if name == "OBS Studio" and (active(studio) or obs_running()):
            return
        if name == "Neverball" and active(game):
            return
        args = command(name, stream, os.access('/usr/games/gamemoderun', os.X_OK),
                       overlay.get())
        try:
            options = {}
            if "/usr/bin/mangohud" in args:
                options["env"] = dict(os.environ, MANGOHUD_CONFIG="fps,frametime,cpu_temp,gpu_temp,ram")
            child = subprocess.Popen(args, **options)
        except OSError as err:
            messagebox.showerror("Launch failed", str(err))
            return
        if name == "Neverball":
            game = child
        if name == "OBS Studio":
            studio = child
        root.iconify()
    cards = {}
    for name in APPS:
        cards[name] = button(root, name, lambda name=name: launch(name))
        cards[name].pack(fill="x", pady=3)
    overlay = tk.BooleanVar(value=False)
    tk.Checkbutton(root, text="FPS & temperatures  ·  Neverball", variable=overlay,
                   bg=bg, fg=mint, selectcolor=panel, activebackground=bg,
                   activeforeground=mint).pack(anchor="w", pady=4)
    button(root, "System check", lambda: messagebox.showinfo("System check", report())).pack(fill="x")
    def export():
        if active(game):
            messagebox.showinfo("Save backup", "Close Neverball before exporting saves.")
            return
        folder = filedialog.askdirectory(title="Select only your game save folder")
        if not folder:
            return
        target = filedialog.asksaveasfilename(title="Choose a new file on persistent storage",
                                              defaultextension=".zip", initialfile="saves.zip")
        if target:
            try:
                count = backup(folder, target)
            except (ValueError, OSError) as err:
                messagebox.showerror("Backup failed", str(err))
            else:
                messagebox.showinfo("Backup complete", f"{count} files exported to {target}")
    button(root, "Export saves to ZIP", export).pack(fill="x", pady=3)
    meter = label("", 10, mint)
    label("Live session   •   Local changes disappear on reboot", 9, "#b9cbe3")
    def refresh():
        for index, item in enumerate(choices):
            item.config(bg=mint if index == stream else panel, fg=bg if index == stream else "white")
        note.config(text="OBS available on demand. No automatic broadcast." if stream
                    else "GameMode requested for the next game, if installed.")
        cards["OBS Studio"].config(state="normal" if stream else "disabled")
    def update_panel():
        if not stream and obs_running():
            select(True)
        meter.config(text=memory())
    def poll():
        if root.winfo_viewable():
            update_panel()
        root.after(10000, poll)
    root.bind("<Map>", lambda event: update_panel() if event.widget == root else None)
    refresh()
    poll()
    root.mainloop()


if __name__ == "__main__":
    main()
