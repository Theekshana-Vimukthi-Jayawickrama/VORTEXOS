"""Run with xvfb-run -a python3 -B smoke.py as a regular Linux user."""
import tkinter as tk
from unittest.mock import patch
import vortex


def check(root):
    root.update()
    def children(widget):
        for item in widget.winfo_children():
            yield item
            yield from children(item)
    buttons = {w.cget("text"): w for w in children(root) if isinstance(w, tk.Button)}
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
    print(vortex.report())
    root.destroy()
    print("UI smoke test passed")


with patch.object(tk.Tk, "mainloop", check), patch("vortex.obs_running", return_value=False):
    vortex.main()
