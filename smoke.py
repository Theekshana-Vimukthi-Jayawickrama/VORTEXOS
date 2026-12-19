"""Run with xvfb-run -a python3 -B smoke.py as a regular Linux user."""
import os
import tkinter as tk
from tempfile import TemporaryDirectory
from unittest.mock import patch
import vortex


def rss_mib():
    for line in open("/proc/self/status"):
        if line.startswith("VmRSS:"):
            return int(line.split()[1]) / 1024
    return 0.0


def check(root):
    root.update()
    def children(widget):
        for item in widget.winfo_children():
            yield item
            yield from children(item)
    buttons = {w.cget("text"): w for w in children(root) if isinstance(w, tk.Button)}
    boxes = {w.cget("text") for w in children(root) if isinstance(w, tk.Checkbutton)}
    assert "Close Vortex Play while a game runs (frees memory)" in boxes
    obs = buttons["OBS Studio"]
    assert obs.cget("state") == "disabled"
    buttons["Stream"].invoke()
    assert obs.cget("state") == "normal"
    with patch("vortex.obs_running", return_value=True), patch("tkinter.messagebox.showinfo") as dialog:
        buttons["Non-Stream"].invoke()
        dialog.assert_called_once()
        assert obs.cget("state") == "normal"
    buttons["Non-Stream"].invoke()
    assert obs.cget("state") == "disabled"
    with patch("tkinter.messagebox.showinfo") as dialog:
        buttons["System check"].invoke()
        text = dialog.call_args.args[1]
    assert text.startswith("Your PC: "), text
    print(text)
    print(f"Launcher resident memory (VmRSS) under Xvfb: {rss_mib():.1f} MiB")
    root.destroy()
    print("UI smoke test passed")


with TemporaryDirectory() as cache:
    os.environ["XDG_CACHE_HOME"] = cache
    with patch.object(tk.Tk, "mainloop", check), patch("vortex.obs_running", return_value=False):
        vortex.main()
