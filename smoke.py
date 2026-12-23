"""Run with xvfb-run -a python3 -B smoke.py as a regular Linux user."""
import os
import tkinter as tk
from tempfile import TemporaryDirectory
from unittest.mock import patch
import vortex
import vortex_ui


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
    buttons = {w.cget("text"): w for w in children(root)
               if isinstance(w, tk.Button) or getattr(w, "is_glass_button", False)}
    boxes = {w.cget("text") for w in children(root) if isinstance(w, tk.Checkbutton)}
    assert "Close Vortex Play while a game runs (frees memory)" in boxes
    assert "Wi-Fi & network" in buttons
    assert "GAMING" in buttons and "GAME STREAMING" in buttons
    for name in ("Neverball", "Neverputt", "Chromium B.S.U.", "OpenTTD",
                 "GOG · Minigalaxy", "Wine · 32/64-bit EXE…", "Restore saves"):
        assert name in buttons, name
    assert "AI MODEL TRAINING" not in buttons  # not exposed until it works
    assert buttons["GAMING"].cget("selected") is True
    print("Window:", root.winfo_width(), root.winfo_height())
    assert root.winfo_width() <= 1024 and root.winfo_height() <= 768
    with patch("tkinter.filedialog.askopenfilename", return_value=""), patch("vortex.start") as launch:
        buttons["Wine · 32/64-bit EXE…"].invoke()
        launch.assert_not_called()
    top_menu = root.nametowidget(root.cget("menu"))
    chooser = root.nametowidget(top_menu.entrycget("Language", "menu"))
    for lang in (1, 2, 0):
        chooser.invoke(lang)
        root.update()
        assert buttons["System check"].cget("text") == vortex.translated("System check", lang)
    with patch("vortex.subprocess.Popen") as launch:
        buttons["Driver Manager"].invoke()
        launch.assert_called_once_with(["/usr/local/lib/vortex/vortex_drivers.py"])
    obs = buttons["OBS Studio"]
    assert obs.cget("state") == "disabled"
    buttons["GAME STREAMING"].invoke()
    assert obs.cget("state") == "normal"
    assert buttons["GAME STREAMING"].cget("selected") is True
    assert buttons["GAMING"].cget("selected") is False
    with patch("vortex.obs_running", return_value=True), patch("tkinter.messagebox.showinfo") as dialog:
        buttons["GAMING"].invoke()
        dialog.assert_called_once()
        assert obs.cget("state") == "normal"
    buttons["GAMING"].invoke()
    assert obs.cget("state") == "disabled"
    with patch("tkinter.messagebox.showinfo") as dialog:
        buttons["System check"].invoke()
        text = dialog.call_args.args[1]
    assert text.startswith("Your PC: "), text
    print(text)
    # Library picker: fake one Steam game, cancel once, then launch.
    import vortex_launch
    import vortex_library
    entry = vortex_library.GameEntry(title="Fake Game", source="steam",
                                     app_id="570")
    spec = vortex_launch.LaunchSpec(
        title="Fake Game", source="steam",
        argv=["/usr/games/steam", "-applaunch", "570"])
    tools_menu = root.nametowidget(top_menu.entrycget("Game tools", "menu"))
    library_index = next(
        i for i in range(tools_menu.index("end") + 1)
        if tools_menu.entrycget(i, "label") == "My game library…")
    with patch("vortex_library.scan_library", return_value=[entry]):
        tools_menu.invoke(library_index)
    root.update()
    picker = next(w for w in children(root) if isinstance(w, tk.Listbox))
    assert picker.get(0) == "Fake Game  ·  steam", picker.get(0)
    launch_button = next(w for w in children(root)
                         if isinstance(w, tk.Button)
                         and w.cget("text") == "Launch")
    with patch("vortex.library_launch_spec", return_value=spec), \
            patch("tkinter.messagebox.askyesno", return_value=False), \
            patch("vortex.subprocess.Popen") as popen:
        launch_button.invoke()
        popen.assert_not_called()  # user cancelled: nothing launched
    with patch("vortex.library_launch_spec", return_value=spec), \
            patch("tkinter.messagebox.askyesno", return_value=True), \
            patch("vortex.subprocess.Popen") as popen:
        launch_button.invoke()
        assert popen.call_args.args[0] == spec.argv, popen.call_args
    root.update()
    assert not [w for w in children(root) if isinstance(w, tk.Listbox)]
    print(f"Launcher resident memory (VmRSS) under Xvfb: {rss_mib():.1f} MiB")
    root.destroy()
    print("UI smoke test passed")


with TemporaryDirectory() as cache:
    os.environ["XDG_CACHE_HOME"] = cache
    with patch.object(tk.Tk, "mainloop", check), patch("vortex.obs_running", return_value=False):
        vortex.main()
