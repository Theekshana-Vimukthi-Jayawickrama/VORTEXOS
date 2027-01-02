"""Vortex Files: the Vortex OS file manager and storage page.

Layout follows VORTEX-FILES-DESIGN.md (Windows 7 command bar and drive bars,
Finder sidebar, tabs and column view), drawn in Vortex's own red-glass look
with Vortex's own icons.

Core modules never import GTK, so they run and are tested without a display:
  places   sidebar places, user folders, Vortex libraries, settings file
  fsops    folder listing, sorting, breadcrumbs, history, new/rename/paste, search
  drives   real Linux volumes from /proc/self/mountinfo + statvfs
  recents  recently used files (GTK's recently-used.xbel) and thumbnail cache
  tags     coloured tags (Finder style dots)
  trash    freedesktop.org Trash: delete always means "move to Trash"
  storage  storage page measurement (du-style walk + statvfs, cached)
  icons    Vortex's own SVG icons (folders, drives, files, spiral logo)
The GTK 4 windows live in ui.py and storage_ui.py and are imported only when a
window opens:  python3 -m vortex_files [PATH...] | --storage [MOUNT]
"""
VERSION = "0.1.0"


def gtk_available():
    """True when GTK 4 can be imported (python3-gi + gir1.2-gtk-4.0)."""
    try:
        import gi
        gi.require_version("Gtk", "4.0")
        gi.require_version("Gdk", "4.0")
        from gi.repository import Gtk  # noqa: F401
    except (ImportError, ValueError, AttributeError):
        return False
    return True
