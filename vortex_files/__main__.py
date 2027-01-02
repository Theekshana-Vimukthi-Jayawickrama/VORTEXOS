"""Entry point for Vortex Files: python3 -m vortex_files [PATH...] | --storage [MOUNT]."""
import argparse
import sys

from . import VERSION, gtk_available


def build_parser():
    parser = argparse.ArgumentParser(
        prog="vortex-files",
        description="Vortex Files — Windows 7 x Finder file manager and storage breakdown for Vortex OS.",
    )
    parser.add_argument("paths", nargs="*", help="Folders or vortex: locations to open in tabs.")
    parser.add_argument("--storage", nargs="?", const="/", default=None, metavar="MOUNT",
                        help="Open the Storage page directly (optionally for MOUNT).")
    parser.add_argument("--version", action="version", version=f"Vortex Files {VERSION}")
    return parser


def main(argv=None):
    args = build_parser().parse_args(sys.argv[1:] if argv is None else argv)
    if not gtk_available():
        print("Vortex Files requires GTK 4 (python3-gi + gir1.2-gtk-4.0) and an active display.", file=sys.stderr)
        return 1

    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import GLib, Gtk

    if not Gtk.init_check():
        print("Vortex Files could not open a display (set DISPLAY or WAYLAND_DISPLAY).", file=sys.stderr)
        return 1

    from . import drives, storage_ui, ui

    loop = GLib.MainLoop()
    if args.storage is not None:
        vols = drives.volumes()
        chosen = next((v for v in vols if v.point == args.storage), vols[0] if vols else None)
        win = storage_ui.StorageWindow(volume=chosen, volumes=vols, loop=loop)
    else:
        win = ui.FilesWindow(initial_locations=args.paths or None, loop=loop)
    win.present()
    loop.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
