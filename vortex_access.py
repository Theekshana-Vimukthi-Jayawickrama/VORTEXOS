#!/usr/bin/python3
"""Accessibility: bigger text, high contrast and the screen reader. Nothing of it runs while it is off.

  vortex_access.py reader      turn the screen reader on or off (Super+Alt+S)
"""
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import vortex_system as system  # noqa: E402

READER = "vortex-screen-reader.service"
START, END = "/* Vortex high contrast: start */", "/* Vortex high contrast: end */"
# For every GTK 3 program, after the Vortex colours in the same file.
CONTRAST = """
* { text-shadow: none; }
window, dialog, .background, notebook, toolbar, menubar, headerbar, .titlebar, statusbar {
  background-color: #000000; background-image: none; color: #FFFFFF; }
label, .dim-label { color: inherit; opacity: 1; }
.view, iconview, treeview.view, textview text, entry { background-color: #000000; color: #FFFFFF; }
entry, button, menu, .menu, .context-menu, scrolledwindow, frame > border { border: 1px solid #FFFFFF; }
button { background-color: #000000; background-image: none; color: #FFFFFF; }
button:hover, button:checked, menuitem:hover, .view:selected, iconview:selected, treeview.view:selected,
textview text selection, entry selection, row:selected { background-color: #FFE600; background-image: none; color: #000000; }
button:hover label, button:checked label, menuitem:hover label, row:selected label { color: #000000; }
*:focus { outline: 2px solid #FFE600; }
scrollbar slider { background-color: #FFFFFF; }
"""


def resources(size):
    """X settings that GTK, Qt, IceWM and the browsers follow. 100 is the normal size."""
    return f"Xft.dpi: {round(96 * size / 100)}\nXcursor.size: {round(24 * size / 100)}\n"


def text_size(size, config=None):
    """Keep the size for the next login (Xsession.d/35vortex-text reads the file) and use it now."""
    path = (config or system.CONFIG.parent) / "xresources"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(resources(size))
    system.run(["/usr/bin/xrdb", "-nocpp", "-merge", str(path)])
    if size == 100:
        path.unlink()                       # nothing to do at login
    system.run(["/usr/bin/pkill", "-x", "-u", str(system.os.getuid()), "dunst"])    # starts again when needed
    system.run(["/usr/bin/icewm", "--restart"])


def with_contrast(css, on):
    """The user's gtk.css with our block added or taken out; the rest stays as it is."""
    before, found, rest = css.partition(START)
    if found:
        _, closed, after = rest.partition(END)
        css = before.rstrip("\n") + ("\n" if before.strip() else "") + (after.lstrip("\n") if closed else "")
    return css.rstrip("\n") + f"\n{START}{CONTRAST}{END}\n" if on else css


def contrast(on, path=None):
    path = path or Path.home() / ".config/gtk-3.0/gtk.css"
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    new = with_contrast(old, on)
    if new != old:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_suffix(".vortex")
        temp.write_text(new, encoding="utf-8")
        temp.replace(path)


def reader(on):
    """Programs that are already open may need to be opened again to be read."""
    return system.run(["/usr/bin/systemctl", "--user", "start" if on else "stop", READER], 40)[0] == 0


def main(argv):
    if argv[1:] != ["reader"]:
        print(__doc__.strip())
        return 2
    on = subprocess.run(["/usr/bin/systemctl", "--user", "--quiet", "is-active", READER], check=False).returncode != 0
    worked = reader(on)
    system.save_settings({"screen_reader": on and worked})
    return 0 if worked else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
