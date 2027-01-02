#!/usr/bin/python3
"""Vortex desktop: Start menu, quick settings, Settings, Task Manager,
Software, Updates, Backup, Recovery and Welcome. Each window is started on demand
and leaves nothing running when it closes.

  vortex-shell games [game]|start|quick|settings [page]|tasks|software|updates|backup|recovery|welcome|switch|modes|
               island [action]
"""
import json
import os
import signal
import subprocess
import sys
from shlex import join as shlex_join, split as shlex_split  # noqa: F401 (Games window)
from pathlib import Path
from threading import Thread

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402
import vortex_apps as apps  # noqa: E402
import vortex_system as system  # noqa: E402

LIB = "/usr/local/lib/vortex"
ADMIN = [*system.PKEXEC, f"{LIB}/vortex_admin.py"]
EFFECTS = "/usr/local/bin/vortex-effects"
CSS = b"""
* { font-family: "Inter", "DejaVu Sans", sans-serif; }
window, .panel { color: #FFF3F4; }
window.vortex { background-color: #12090C;
  background-image: radial-gradient(circle at 88% 0%, rgba(255,36,62,.26), rgba(255,36,62,0) 58%),
    radial-gradient(circle at 0% 100%, rgba(150,10,36,.22), rgba(150,10,36,0) 52%); }
window.vortex.glass { background-color: rgba(18, 9, 12, 0.72); }
window.popup { background-color: #160B0E; }
window.popup.glass { background-color: transparent; }
window.popup:not(.glass) .panel { border-radius: 0; }
.panel { background-color: #160B0E; border: 1px solid #6B2B36; border-radius: 18px;
  background-image: radial-gradient(circle at 100% 0%, rgba(255,36,62,.24), rgba(255,36,62,0) 62%); }
.glass .panel { background-color: rgba(18,9,12,.70); border: 1px solid rgba(255,190,198,.30); }
.side { background-color: rgba(6,2,3,.36); border-right: 1px solid rgba(255,190,198,.12); }
.card { background-image: linear-gradient(to bottom, rgba(255,205,212,.105), rgba(255,170,180,.055));
  border: 1px solid rgba(255,190,198,.15); border-top-color: rgba(255,215,220,.30); border-radius: 14px; padding: 14px; }
.hero { background-image: radial-gradient(circle at 82% 40%, rgba(255,120,92,.55), rgba(255,120,92,0) 48%),
    linear-gradient(to right, #6E0B1F, #D9152F);
  border: 1px solid rgba(255,215,220,.34); border-radius: 18px; padding: 16px 18px; }
.hero .dim { color: #FFE1E4; }
.hero button { background: #FFFFFF; color: #A60C26; border-color: #FFFFFF; font-weight: 600; }
.hero button:hover { background: #FFE1E4; }
.hero button:focus { border-color: #12090C; }
.cover { background-image: linear-gradient(to bottom, rgba(255,80,96,.30), rgba(40,14,20,.60));
  border: 1px solid rgba(255,190,198,.18); border-radius: 12px; }
.plate { background-image: linear-gradient(to bottom, #4A3A40, #1C1115); border: 1px solid rgba(255,255,255,.22);
  border-radius: 24%; }
/* pt and not px, so that they follow the text size in Settings > Accessibility */
.title { font-size: 16.5pt; font-weight: 700; }
.head { font-size: 10.5pt; font-weight: 600; }
.dim { color: #D2B4B9; font-size: 9pt; }
.accent { color: #FF6B78; }
.warn { color: #FFC46B; }
.good { color: #86E3AE; }
button { background: rgba(255,190,198,.12); color: #FFF3F4; border: 1px solid rgba(255,190,198,.18);
  border-radius: 11px; padding: 7px 15px; box-shadow: none; text-shadow: none;
  transition: background 120ms ease-out, border-color 120ms ease-out; }
button:hover { background: rgba(255,150,162,.26); }
button:focus { border-color: #FF6B78; }
button:disabled { color: #9A7A80; background: rgba(255,190,198,.05); }
button.suggested, button:checked { background: linear-gradient(to bottom, #E5203A, #C20F2A); color: #FFFFFF; border-color: #FF5A68; }
button.suggested:hover { background: linear-gradient(to bottom, #F03049, #D0142F); }
button.suggested:focus, button:checked:focus { border-color: #FFFFFF; }
button.suggested:disabled { background: rgba(255,64,85,.16); color: #9A7A80; border-color: transparent; }
button.suggested .dim { color: #FFE1E4; }
button.danger { color: #FFC46B; }
button.danger:hover { background: #FFB347; color: #2A1200; }
button.tile { background: transparent; border-color: transparent; border-radius: 16px; padding: 9px 5px; }
button.tile:hover, button.tile:focus { background: rgba(255,120,136,.18); border-color: rgba(255,190,198,.28); }
button.row { background: transparent; border-color: transparent; padding: 6px 9px; }
button.row:hover { background: rgba(255,120,136,.18); }
button.row:focus { border-color: rgba(255,107,120,.65); }
button.row:checked { background: rgba(255,64,85,.26); color: #FFFFFF; border-color: transparent; }
entry, combobox button, spinbutton { background: rgba(8,3,5,.52); color: #FFF3F4;
  border: 1px solid rgba(255,190,198,.24); border-radius: 11px; padding: 7px 11px; box-shadow: none; }
entry:focus { border-color: #FF6B78; }
treeview.view, textview, textview text { background-color: rgba(8,3,5,.42); color: #FBE9EB; }
treeview.view:disabled { color: #A5868C; }
treeview.view:selected { background-color: rgba(229,32,58,.62); color: #FFFFFF; }
treeview.view header button { border-radius: 0; background: rgba(255,190,198,.11); border: none; }
scale trough { background: rgba(255,190,198,.22); border-radius: 5px; min-height: 5px; border: none; }
scale highlight { background: #F0304A; border-radius: 5px; }
scale slider { background: #FFF3F4; border-radius: 9px; min-width: 17px; min-height: 17px; margin: -7px; }
scrolledwindow, viewport, list, row { background: transparent; border: none; }
switch { background: rgba(255,190,198,.22); border-radius: 14px; border: none; }
switch:checked { background: #E5203A; }
switch slider { background: #FFF3F4; border-radius: 14px; min-width: 21px; min-height: 21px; border: none; }
menu, .background.csd { background-color: #241116; color: #FFF3F4; }
"""
CONTRAST = b"""
window.vortex, window.vortex.glass, window.popup, window.popup.glass, .panel, .glass .panel, .side, .card, .hero, .cover, .plate,
menu, .background.csd { background-color: #000000; background-image: none; }
.panel, .glass .panel, .side, .card, .hero, .cover, button, .hero button, entry, combobox button, spinbutton { border: 1px solid #FFFFFF; }
window, .panel, .dim, .hero .dim, .accent, .good, .warn { color: #FFFFFF; }
.accent, .warn { font-weight: 700; }
button, .hero button, entry, combobox button, spinbutton, treeview.view, textview, textview text {
  background: #000000; color: #FFFFFF; }
button.suggested { background: #FFFFFF; color: #000000; }
button.suggested .dim { color: #000000; }
button:checked, button.row:checked, button:hover, button.suggested:hover, .hero button:hover, button.danger:hover, button.tile:hover,
button.row:hover, treeview.view:selected { background: #FFE600; color: #000000; }
button:checked label, button:hover label { color: #000000; }
button:disabled, button.suggested:disabled { background: #000000; color: #B8B8B8; border: 1px dashed #B8B8B8; }
button:focus, button.tile:focus, button.row:focus, entry:focus, button.suggested:focus, button:checked:focus,
.hero button:focus { border: 2px solid #FFE600; }
switch, scale trough { background: #000000; border: 1px solid #FFFFFF; }
switch:checked, scale highlight { background: #FFE600; }
switch slider, scale slider { background: #FFFFFF; border: 1px solid #000000; }
"""
contrast_style = None


def text_scale():
    """1.0 is the normal text size."""
    dots = Gtk.Settings.get_default().get_property("gtk-xft-dpi")
    return max(1.0, dots / 1024 / 96) if dots > 0 else 1.0


def set_contrast(on):
    global contrast_style
    screen = Gdk.Screen.get_default()
    if on and contrast_style is None:
        contrast_style = Gtk.CssProvider()
        contrast_style.load_from_data(CONTRAST)
        Gtk.StyleContext.add_provider_for_screen(screen, contrast_style, Gtk.STYLE_PROVIDER_PRIORITY_USER + 2)
    elif not on and contrast_style is not None:
        Gtk.StyleContext.remove_provider_for_screen(screen, contrast_style)
        contrast_style = None


def glass():
    screen = Gdk.Screen.get_default()
    return bool(screen and screen.is_composited() and screen.get_rgba_visual())


def install_css():
    provider = Gtk.CssProvider()
    provider.load_from_data(CSS)
    Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                             Gtk.STYLE_PROVIDER_PRIORITY_USER + 1)
    settings = Gtk.Settings.get_default()
    settings.set_property("gtk-application-prefer-dark-theme", True)
    settings.set_property("gtk-icon-theme-name", "Vortex")
    set_contrast(system.load_settings()["high_contrast"])


def css(widget, *names):
    for name in names:
        widget.get_style_context().add_class(name)
    return widget


def label(text, *classes, wrap=False, x=0.0):
    item = Gtk.Label(label=text, xalign=x)
    if wrap:
        item.set_line_wrap(True)
        item.set_max_width_chars(68)
    return css(item, *classes)


def spoken(control, title):
    """What the screen reader says for a control whose title is a separate label."""
    for item in control.get_children() if isinstance(control, Gtk.Box) else [control]:
        if isinstance(item, Gtk.Button):
            item.get_accessible().set_description(title)       # "Open, button, Updates"
        else:
            item.get_accessible().set_name(title)
    return control


def set_text(item, text):
    """Only when it changed: every set_text() makes GTK lay out and draw the window again."""
    if item.get_text() != text:
        item.set_text(text)


def app_icon(icon, size):
    """An app's icon. One that is not ours gets a glass tile behind it, so that all have one shape."""
    image = Gtk.Image.new_from_gicon(icon, Gtk.IconSize.DND)
    found = Gtk.IconTheme.get_default().lookup_by_gicon(icon, size, Gtk.IconLookupFlags.FORCE_SIZE)
    path = found.get_filename() if found else ""
    if path and ("/icons/Vortex/" in path or path.endswith("/apps/vortex.svg")):
        image.set_pixel_size(size)
        return image
    image.set_pixel_size(round(size * 0.64))
    plate = css(Gtk.Box(halign=Gtk.Align.CENTER, valign=Gtk.Align.CENTER), "plate")
    inset = max(1, round(size * 0.05))                     # our own tiles have a small margin too
    plate.set_size_request(size - 2 * inset, size - 2 * inset)
    for side in ("start", "end", "top", "bottom"):
        getattr(plate, "set_margin_" + side)(inset)
    plate.pack_start(image, True, True, 0)
    return plate


def button(text, action, *classes, icon=None):
    item = Gtk.Button()
    box = Gtk.Box(spacing=8, halign=Gtk.Align.CENTER)
    if icon:
        box.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
    if text:
        box.add(Gtk.Label(label=text))
    item.add(box)
    item.connect("clicked", lambda *_: action())
    if not text and icon:
        item.get_accessible().set_name(icon)
    return css(item, *classes)


def box(vertical=True, spacing=10, *classes, margin=0):
    item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL,
                   spacing=spacing)
    item.set_border_width(margin)
    return css(item, *classes)


def panel_box(spacing, margin):
    """(outer, inner): a glass panel whose colour also covers its margin."""
    outer, inner = box(True, 0, "panel"), box(True, spacing)
    for side in ("start", "end", "top", "bottom"):
        getattr(inner, "set_margin_" + side)(margin)
    outer.pack_start(inner, True, True, 0)
    return outer, inner


def scroller(child, height=-1):
    area = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER, vexpand=True)
    area.set_size_request(-1, height)
    area.add(child)
    return area


def spawn(argv):
    """Start a program that outlives this window."""
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError as error:
        message(None, "Could not open", str(error), Gtk.MessageType.ERROR)
        return False


def shell(*args):
    spawn([sys.executable, str(Path(__file__).resolve()), *args])


def island(*args):
    """Run a Vortex Island command in its own GTK4 process."""
    return spawn(["/usr/local/bin/vortex-island", *args])


def in_background(work, done):
    """Run work() off the GUI thread, then done(result or exception)."""
    def job():
        try:
            result = work()
        except Exception as error:  # shown to the user by done()
            result = error
        GLib.idle_add(lambda: (done(result), False)[1])
    Thread(target=job, daemon=True).start()


def message(parent, title, text, kind=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK):
    dialog = Gtk.MessageDialog(transient_for=parent, modal=True, message_type=kind,
                               buttons=buttons, text=title, secondary_text=text)
    css(dialog, "vortex")
    answer = dialog.run()
    dialog.destroy()
    return answer in (Gtk.ResponseType.OK, Gtk.ResponseType.YES)


def ask(parent, title, text):
    return message(parent, title, text, Gtk.MessageType.QUESTION, Gtk.ButtonsType.YES_NO)


def live():
    return "boot=live" in Path("/proc/cmdline").read_text().split()


class Window(Gtk.Window):
    """Keeps the program running while it is open.

    Not a Gtk.ApplicationWindow: Gtk.Application starts the desktop portal and, through it, the sound
    system at every start. That is about 45 MB which stays after the window closes, for things Vortex's
    windows do not use.
    """
    def __init__(self, app, title, width, height, popup=False):
        super().__init__(title=title)
        self.app = app
        app.hold()
        app.window = self
        self.connect("destroy", self._gone)
        screen = self.get_screen()
        if glass():
            self.set_visual(screen.get_rgba_visual())
            css(self, "glass")
        css(self, "popup" if popup else "vortex")
        area = screen.get_display().get_primary_monitor() or screen.get_display().get_monitor(0)
        self.area = area.get_workarea()
        scale = text_scale()
        width, height = (min(round(w * scale), room - 16) for w, room in ((width, self.area.width), (height, self.area.height)))
        self.set_default_size(width, height)
        self.set_icon_name("vortex")
        self.connect("key-press-event", self._key)
        if popup:
            self.set_decorated(False)
            self.set_skip_taskbar_hint(True)
            self.set_keep_above(True)
            self.set_resizable(False)
            self.set_size_request(width, height)
            self.set_type_hint(Gdk.WindowTypeHint.DIALOG)
            self.had_focus = False
            self.connect("focus-in-event", lambda *_: setattr(self, "had_focus", True))
            self.connect("focus-out-event", lambda *_: self.had_focus and GLib.timeout_add(200, self._left) and None)
        else:
            self.set_position(Gtk.WindowPosition.CENTER)
        self.size = (width, height)
        self.is_popup = popup

    def _gone(self, *_):
        self.app.window = None
        self.app.release()

    def _left(self):
        if not self.is_active() and not getattr(self, "busy", False):
            self.close()
        return False

    def _key(self, _widget, event):
        if event.keyval == Gdk.KEY_Escape and self.is_popup:
            self.close()
            return True
        return False


# --- Start menu -------------------------------------------------------------
PINNED = ["vortex.desktop", "steam.desktop", "google-chrome.desktop", "firefox-esr.desktop", "vortex-files.desktop",
          "vortex-modes.desktop", "vortex-software.desktop", "vortex-settings.desktop", "vortex-tasks.desktop",
          "vlc.desktop", "com.obsproject.Studio.desktop", "vortex-drivers.desktop",
          "vortex-updates.desktop", "openttd.desktop"]


FRIENDLY = {"vortex-files.desktop": "Files", "pcmanfm.desktop": "Files (classic)", "firefox-esr.desktop": "Firefox", "vlc.desktop": "Music and video",
            "org.xfce.ristretto.desktop": "Pictures", "galculator.desktop": "Calculator", "uget-gtk.desktop": "Downloads",
            "jstest-gtk.desktop": "Controller test", "com.obsproject.Studio.desktop": "OBS Studio",
            "vortex-drivers.desktop": "Drivers", "arandr.desktop": "Arrange screens",
            "org.pulseaudio.pavucontrol.desktop": "Sound mixer", "org.xfce.mousepad.desktop": "Text editor",
            "nm-connection-editor.desktop": "Network connections", "blueman-manager.desktop": "Bluetooth",
            "debian-xterm.desktop": "Terminal", "xarchiver.desktop": "Archive manager"}
# Parts of other programs that only confuse in a menu.
HIDDEN = {"debian-uxterm.desktop", "blueman-adapters.desktop", "icewm.desktop", "picom.desktop", "vortex-exe.desktop", "calamares.desktop",
          "pcmanfm-desktop-pref.desktop", "lxpolkit.desktop", "feh.desktop", "yudit.desktop", "org.xfce.mousepad-settings.desktop"}


def app_name(info):
    return FRIENDLY.get(info.get_id(), info.get_display_name())


class StartMenu(Window):
    def __init__(self, app):
        super().__init__(app, "Start", 640, 690, popup=True)
        width, height = self.size
        self.move(self.area.x + 8, self.area.y + self.area.height - height - 8)
        self.apps = sorted((a for a in Gio.AppInfo.get_all() if a.should_show() and a.get_id() not in HIDDEN
                            and (live() or a.get_id() != "vortex-install.desktop")),
                           key=lambda a: app_name(a).casefold())
        outer, panel = panel_box(12, 18)
        self.search = Gtk.SearchEntry(placeholder_text="Search apps and games")
        self.search.connect("search-changed", lambda *_: self.fill())
        self.search.connect("activate", lambda *_: self.first and self.open(self.first))
        panel.add(self.search)
        self.body = box(True, 10)
        panel.pack_start(scroller(self.body), True, True, 0)
        foot = box(False, 8)
        foot.pack_start(label(GLib.get_real_name() if GLib.get_real_name() not in ("", "Unknown")
                              else GLib.get_user_name(), "head"), True, True, 4)
        for icon, tip, action in (
                ("system-lock-screen", "Lock", lambda: spawn(["/usr/bin/dm-tool", "lock"])),
                ("system-suspend", "Sleep", lambda: spawn(["/usr/bin/systemctl", "suspend"])),
                ("system-reboot", "Restart", lambda: self.power("Restart", "reboot")),
                ("system-shutdown", "Shut down", lambda: self.power("Shut down", "poweroff"))):
            item = button("", lambda a=action: (a(), self.close()), "danger" if tip == "Shut down" else "x", icon=icon)
            item.set_tooltip_text(tip)
            foot.add(item)
        panel.add(foot)
        self.add(outer)
        self.first = None
        self.fill()
        self.search.grab_focus()

    def power(self, title, verb):
        self.busy = True
        if ask(self, title + " now?", "Save your work and close your games first."):
            spawn(["/usr/bin/systemctl", verb])

    def beside_training(self, info):
        """Before a heavy app: ask what to do with a running AI training. False: do not open it."""
        import vortex_boost as boost
        if not boost.training():
            return True
        self.busy = True
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, message_type=Gtk.MessageType.WARNING,
                                   text="AI training is running", secondary_text=(
                                       f"{app_name(info)} needs the same graphics card, processor and memory. Both would be "
                                       "slow, and the training can fail when memory runs out.\n\nA paused training "
                                       "continues when you press Continue in Mode Switcher > AI training. It keeps its memory."))
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Open anyway", Gtk.ResponseType.NO,
                           "Pause training and open", Gtk.ResponseType.YES)
        dialog.set_default_response(Gtk.ResponseType.YES)
        css(dialog, "vortex")
        answer = dialog.run()
        dialog.destroy()
        self.busy = False
        if answer == Gtk.ResponseType.YES:
            import vortex_ai as ai
            if not ai.pause() and boost.training():
                message(self, "The training could not be paused", "Pause it in Mode Switcher > AI training, then try again.")
                return False
        return answer in (Gtk.ResponseType.YES, Gtk.ResponseType.NO)

    def open(self, info):
        try:
            argv = system.command_for(info.get_commandline() or "", info.get_categories() or "",
                                      info.get_boolean("Terminal"))
        except ValueError as error:
            message(self, "Could not open", str(error))
            return
        if system.is_heavy(info.get_commandline() or "", info.get_categories() or "") and not self.beside_training(info):
            return
        if "gparted" in " ".join(argv) or "pkexec" in " ".join(argv):
            # approve() waits for the program, so it needs a thread that outlives this window.
            self.app.hold()
            in_background(lambda: system.approve(argv), lambda _r, app=self.app: app.release())
        else:
            spawn(argv)
        self.close()

    def tile(self, info):
        item = Gtk.Button()
        inner = box(True, 6)
        icon = app_icon(info.get_icon() or Gio.ThemedIcon.new("application-x-executable"), 48)
        name = label(app_name(info), x=0.5)
        name.set_ellipsize(Pango.EllipsizeMode.END)
        name.set_max_width_chars(13)
        inner.add(icon)
        inner.add(name)
        item.add(inner)
        item.set_tooltip_text(info.get_description() or app_name(info))
        item.connect("clicked", lambda *_: self.open(info))
        return css(item, "tile")

    def line(self, info):
        item = Gtk.Button()
        inner = box(False, 12)
        icon = app_icon(info.get_icon() or Gio.ThemedIcon.new("application-x-executable"), 30)
        inner.add(icon)
        inner.add(label(app_name(info)))
        item.add(inner)
        item.connect("clicked", lambda *_: self.open(info))
        return css(item, "row")

    def fill(self):
        for old in self.body.get_children():
            old.destroy()
        query = self.search.get_text().strip()
        found = [a for a in self.apps if system.matches(
            query, app_name(a), a.get_display_name(), a.get_description(), a.get_generic_name(),
            " ".join(a.get_keywords()))] if query else self.apps
        self.first = found[0] if query and found else None
        if not query:
            by_id = {a.get_id(): a for a in self.apps}
            hero = box(False, 14, "hero")
            words = box(True, 2)
            words.add(label("Ready to play?", "title"))
            words.add(label("Your whole library, with Gaming Mode on by itself.", "dim"))
            hero.pack_start(words, True, True, 0)
            games = button("Games", lambda: (shell("games"), self.close()), icon=None)
            games.set_valign(Gtk.Align.CENTER)
            hero.add(games)
            self.body.add(hero)
            self.body.add(label("Pinned", "head"))
            grid = Gtk.Grid(column_homogeneous=True, row_spacing=4, column_spacing=4)
            shown = [by_id[i] for i in (system.load_settings()["pinned"] or PINNED) if i in by_id][:12]
            for index, info in enumerate(shown):
                grid.attach(self.tile(info), index % 4, index // 4, 1, 1)
            self.body.add(grid)
            self.body.add(label("All apps", "head"))
        for info in found:
            self.body.add(self.line(info))
        if not found:
            self.body.add(label("Not on this PC yet.", "dim"))
            more = button(f"Look for “{query[:30]}” in Software", lambda: (shell("software", query), self.close()))
            more.set_halign(Gtk.Align.START)
            self.body.add(more)
        self.body.show_all()


# --- quick settings and notifications ---------------------------------------
class Quick(Window):
    def __init__(self, app):
        super().__init__(app, "Quick settings", 390, 580, popup=True)
        width, height = self.size
        self.move(self.area.x + self.area.width - width - 8, self.area.y + self.area.height - height - 8)
        outer, panel = panel_box(12, 18)
        grid = Gtk.Grid(column_homogeneous=True, row_spacing=8, column_spacing=8)
        wifi = system.run(["/usr/bin/nmcli", "radio", "wifi"])[1].strip() == "enabled"
        quiet = system.run(["/usr/bin/dunstctl", "is-paused"])[1].strip() == "true"
        toggles = (
            ("Wi-Fi", "vortex-wifi", wifi, lambda on: system.run(
                ["/usr/bin/nmcli", "radio", "wifi", "on" if on else "off"])),
            ("Do not disturb", "notifications-disabled", quiet, lambda on: system.run(
                ["/usr/bin/dunstctl", "set-paused", "true" if on else "false"])),
            ("Glass effects", "vortex-glass", glass(), self.effects),
            ("Game overlay", "vortex-overlay", system.load_settings()["overlay"],
             lambda on: system.save_settings({"overlay": on})))
        for index, (text, icon, active, action) in enumerate(toggles):
            item = Gtk.ToggleButton(active=active)
            inner = box(False, 8)
            inner.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            inner.add(Gtk.Label(label=text))
            item.add(inner)
            item.connect("toggled", lambda w, a=action: a(w.get_active()))
            grid.attach(item, index % 2, index // 2, 1, 1)
        panel.add(grid)
        panel.add(volume_row())
        backlight = brightness_row()
        if backlight:
            panel.add(backlight)
        head = box(False, 8)
        head.pack_start(label("Notifications", "head"), True, True, 0)
        head.add(button("Clear", self.clear))
        panel.add(head)
        self.list = box(True, 8)
        panel.pack_start(scroller(self.list), True, True, 0)
        foot = box(False, 8)
        foot.pack_start(label(GLib.DateTime.new_now_local().format("%A, %e %B"), "dim"), True, True, 0)
        foot.add(button("Settings", lambda: (shell("settings"), self.close())))
        panel.add(foot)
        self.add(outer)
        self.fill()

    def effects(self, on):
        system.save_settings({"effects": "on" if on else "off"})
        spawn([EFFECTS, "restart"])

    def clear(self):
        system.run(["/usr/bin/dunstctl", "history-clear"])
        self.fill()

    def fill(self):
        for old in self.list.get_children():
            old.destroy()
        items = system.parse_history(system.run(["/usr/bin/dunstctl", "history"])[1])
        for item in items:
            card = box(True, 3, "card")
            card.add(label(item["app"], "dim"))
            card.add(label(item["title"], "head", wrap=True))
            if item["body"]:
                card.add(label(item["body"], wrap=True))
            self.list.add(card)
        if not items:
            self.list.add(label("No notifications", "dim"))
        self.list.show_all()


def slider_row(icon, value, change):
    row = box(False, 10)
    row.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR))
    scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, 100, 2)
    scale.set_draw_value(False)
    scale.set_value(value * 100)
    pending = {"id": 0}
    def apply():
        pending["id"] = 0
        change(scale.get_value() / 100)
        return False
    def changed(*_):
        if not pending["id"]:            # at most ~12 changes a second
            pending["id"] = GLib.timeout_add(80, apply)
    scale.change_handler = scale.connect("value-changed", changed)
    row.pack_start(scale, True, True, 0)
    return row


def volume_row():
    """The sound system starts on first use, so the level may take a moment."""
    import time
    row = slider_row("vortex-volume", 0, lambda v: system.run(
        ["/usr/bin/wpctl", "set-volume", "@DEFAULT_AUDIO_SINK@", f"{v:.2f}"]))
    scale = row.get_children()[1]
    row.set_sensitive(False)
    def work():
        for _ in range(25):
            level, _muted = system.parse_volume(system.run(
                ["/usr/bin/wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@"])[1])
            if level is not None:
                return level
            time.sleep(0.25)
        return None
    def done(level):
        if isinstance(level, float):
            scale.handler_block(scale.change_handler)
            scale.set_value(level * 100)
            scale.handler_unblock(scale.change_handler)
            row.set_sensitive(True)
        else:
            row.set_tooltip_text("No sound output found")
    in_background(work, done)
    return row


def brightness_row():
    code, out = system.run(["/usr/bin/brightnessctl", "-m", "-c", "backlight"])
    parts = out.split(",")
    if code != 0 or len(parts) < 4:
        return None
    return slider_row("display-brightness", float(parts[3].strip("%\n ")) / 100, lambda v: system.run(
        ["/usr/bin/brightnessctl", "-c", "backlight", "set", f"{max(3, round(v * 100))}%"]))


# --- Settings ---------------------------------------------------------------
class Settings(Window):
    PAGES = (("system", "System", "computer"), ("display", "Display", "video-display"),
             ("sound", "Sound", "audio-volume-high"), ("network", "Network", "network-wireless"),
             ("bluetooth", "Bluetooth", "bluetooth"), ("gaming", "Gaming", "applications-games"),
             ("look", "Appearance", "preferences-desktop-theme"), ("region", "Time and language", "preferences-system-time"),
             ("access", "Accessibility", "preferences-desktop-accessibility"),
             ("power", "Power", "battery"), ("care", "Updates and recovery", "system-software-update"))

    def __init__(self, app, page="system"):
        super().__init__(app, "Settings", 940, 620)
        self.settings = system.load_settings()
        root = box(False, 0)
        side_area, side = box(True, 0, "side"), box(True, 3, margin=12)
        side.set_size_request(224, -1)
        side_area.add(side)
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.built, group = set(), None
        self.tabs = {}
        for key, title, icon in self.PAGES:
            tab = Gtk.RadioButton.new_from_widget(group)
            group = group or tab
            tab.set_mode(False)
            inner = box(False, 11)
            inner.add(app_icon(Gio.ThemedIcon.new(icon), 28))
            inner.add(label(title))
            tab.add(inner)
            tab.connect("toggled", lambda w, k=key: w.get_active() and self.show_page(k))
            side.add(css(tab, "row"))
            self.tabs[key] = tab
        root.add(side_area)
        root.pack_start(self.stack, True, True, 0)
        self.add(root)
        self.go(page)

    def go(self, page):
        """Open a page; also called when Settings is started again while it is open."""
        page = page if page in self.tabs else "system"
        self.show_page(page)
        self.tabs[page].set_active(True)
        self.tabs[page].grab_focus()

    def show_page(self, key):
        if key not in self.built:
            title = next(t for k, t, _ in self.PAGES if k == key)
            page = box(True, 14, margin=26)
            page.add(label(title, "title"))
            getattr(self, "page_" + key)(page)
            self.stack.add_named(scroller(page), key)
            self.stack.show_all()
            self.built.add(key)
        self.stack.set_visible_child_name(key)

    def card(self, page, title, text="", control=None):
        card = box(False, 14, "card")
        words = box(True, 3)
        words.add(label(title, "head"))
        if text:
            words.add(label(text, "dim", wrap=True))
        card.pack_start(words, True, True, 0)
        if control:
            control.set_valign(Gtk.Align.CENTER)
            card.add(spoken(control, title))
        page.add(card)
        return card

    def choice(self, options, current, action):
        combo = Gtk.ComboBoxText()
        for key, text in options:
            combo.append(key, text)
        combo.set_active_id(current)
        combo.connect("changed", lambda w: action(w.get_active_id()))
        return combo

    def toggle(self, active, action):
        item = Gtk.Switch(active=active)
        item.connect("notify::active", lambda w, _p: action(w.get_active()))
        return item

    def store(self, **changes):
        self.settings = system.save_settings(changes)

    def page_system(self, page):
        info = label("Checking this PC…", wrap=True)
        card = box(True, 6, "card")
        card.add(info)
        page.add(card)
        def work():
            import vortex
            return vortex.report(vortex.profile())
        in_background(work, lambda r: info.set_text(str(r)))
        self.card(page, "Drivers", "Check your graphics, sound and network.",
                  button("Open", lambda: shell("drivers")))
        self.card(page, "Task Manager", "See what is using the processor and memory.",
                  button("Open", lambda: shell("tasks")))

    def page_display(self, page):
        outputs = system.parse_xrandr(system.run(["/usr/bin/xrandr", "--query"])[1])
        for output in outputs:
            mode, rate = output["current"] or (next(iter(output["modes"]), ""), 60.0)
            row = box(False, 8)
            rates = Gtk.ComboBoxText()
            modes = Gtk.ComboBoxText()
            for name in output["modes"]:
                modes.append(name, name)
            def fill(name, chosen=None, o=output, r=rates):
                r.remove_all()
                for value in sorted(o["modes"].get(name, []), reverse=True):
                    r.append(str(value), f"{value:g} Hz")
                r.set_active_id(str(chosen)) if chosen else r.set_active(0)
            modes.set_active_id(mode)
            fill(mode, rate)
            modes.connect("changed", lambda w, f=fill: f(w.get_active_id()))
            row.add(modes)
            row.add(rates)
            row.add(button("Apply", lambda o=output, m=modes, r=rates: self.apply_display(
                o, m.get_active_id(), r.get_active_id()), "suggested"))
            self.card(page, output["name"] + (" (main)" if output["primary"] else ""),
                      "Resolution and refresh rate. Choose the highest Hz for smoother games.", row)
        if not outputs:
            page.add(label("No display information available.", "dim"))
        self.card(page, "Several screens", "Arrange screens by dragging them.",
                  button("Arrange", lambda: spawn(["/usr/bin/arandr"])))

    def apply_display(self, output, mode, rate):
        if not mode or not rate:
            return
        old = output["current"]
        code, text = system.run(system.display_command(output["name"], mode, rate))
        if code != 0:
            message(self, "This mode did not work", text[-300:], Gtk.MessageType.ERROR)
            return
        dialog = Gtk.MessageDialog(transient_for=self, modal=True, buttons=Gtk.ButtonsType.YES_NO,
                                   text="Keep these display settings?",
                                   secondary_text="Going back in 12 seconds if you do nothing.")
        css(dialog, "vortex")
        timer = GLib.timeout_add_seconds(12, lambda: (dialog.response(Gtk.ResponseType.NO), False)[1])
        keep = dialog.run() == Gtk.ResponseType.YES
        dialog.destroy()
        if keep:
            GLib.source_remove(timer)
            output["current"] = (mode, float(rate))
            self.store(display={**self.settings["display"], output["name"]: [mode, float(rate)]})
        elif old:
            system.run(system.display_command(output["name"], *old))

    def page_sound(self, page):
        card = box(True, 8, "card")
        card.add(label("Volume", "head"))
        card.add(volume_row())
        page.add(card)
        self.card(page, "Speakers, headphones and microphone", "Choose devices and set the volume of each app.",
                  button("Open mixer", lambda: spawn(["/usr/bin/pavucontrol"])))

    def page_network(self, page):
        code, out = system.run(["/usr/bin/nmcli", "-t", "-f", "NAME,TYPE", "connection", "show", "--active"])
        names = [line.split(":")[0] for line in out.splitlines() if ":loopback" not in line]
        self.card(page, "Connected to " + ", ".join(names) if code == 0 and names else "Not connected", "",
                  button("Advanced", lambda: spawn(["/usr/bin/nm-connection-editor"])))
        head = box(False, 8)
        head.pack_start(label("Wi-Fi networks", "head"), True, True, 0)
        nets = box(True, 4)
        def show(result):
            for old in nets.get_children():
                old.destroy()
            found = system.parse_wifi(result[1]) if isinstance(result, tuple) and result[0] == 0 else []
            for net in found:
                row = box(False, 12)
                row.add(label(f"{net['signal']:>3}%", "dim"))
                row.pack_start(label(net["ssid"], *(["good"] if net["active"] else [])), True, True, 0)
                row.add(label("Connected" if net["active"] else "Secured" if net["secure"] else "Open", "dim"))
                item = Gtk.Button()
                item.add(row)
                item.connect("clicked", lambda *_a, n=net: self.join(n, scan))
                nets.add(css(item, "row"))
            if not found:
                nets.add(label("No Wi-Fi networks found. Check that this PC has Wi-Fi and it is on.", "dim"))
            nets.show_all()
        def scan():
            in_background(lambda: system.run(["/usr/bin/nmcli", "-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY",
                                              "device", "wifi", "list", "--rescan", "yes"], 25), show)
        head.add(button("Scan", scan))
        page.add(head)
        page.add(nets)
        scan()

    def join(self, net, refresh):
        if net["active"]:
            return
        in_background(lambda: system.run(["/usr/bin/nmcli", "connection", "up", "id", net["ssid"]], 45),
                      lambda r: refresh() if r[0] == 0 else self.join_new(net, refresh))

    def join_new(self, net, refresh):
        if net["secure"]:
            dialog = Gtk.Dialog(title="Connect to " + net["ssid"], transient_for=self, modal=True)
            css(dialog, "vortex")
            dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Connect", Gtk.ResponseType.OK)
            dialog.set_default_response(Gtk.ResponseType.OK)
            entry = Gtk.Entry(visibility=False, activates_default=True, placeholder_text="Wi-Fi password")
            area = dialog.get_content_area()
            area.set_border_width(16)
            area.add(entry)
            dialog.show_all()
            answer, password = dialog.run(), entry.get_text()
            dialog.destroy()
            if answer != Gtk.ResponseType.OK:
                return
        def work():
            argv = ["/usr/bin/nmcli", "device", "wifi", "connect", net["ssid"]]
            if not net["secure"]:
                return system.run(argv, 60)
            # --ask reads the password from stdin, so it never appears in the process list.
            done = subprocess.run(argv[:1] + ["--ask"] + argv[1:], input=password + "\n", text=True,
                                  capture_output=True, timeout=60)
            return done.returncode, done.stderr
        def done(result):
            if isinstance(result, tuple) and result[0] == 0:
                refresh()
            else:
                message(self, "Could not connect", "Check the password and signal, then try again.")
        in_background(work, done)

    def page_bluetooth(self, page):
        if any(Path("/sys/class/bluetooth").glob("hci*")):
            self.card(page, "Bluetooth devices", "Pair controllers, headphones, keyboards and mice.",
                      button("Open", lambda: spawn(["/usr/bin/blueman-manager"]), "suggested"))
        else:
            page.add(label("No Bluetooth adapter found in this PC.", "dim"))

    def page_gaming(self, page):
        self.card(page, "Gaming Mode", "Turns on by itself when a game starts and off when it ends: full processor "
                  "speed, less work for background apps, no desktop effects, quiet notifications and no Wi-Fi "
                  "power saving. Nothing you have open is closed.", button("Switch mode", lambda: shell("switch")))
        self.card(page, "Show FPS and temperatures", "Adds an overlay to games started from Vortex.",
                  self.toggle(self.settings["overlay"], lambda on: self.store(overlay=on)))
        self.card(page, "Steam games", "Use Gaming Mode for every installed Steam game. Close Steam first. Launch "
                  "options you set yourself are kept.", button("Turn on", self.steam))
        pads = system.controllers()
        self.card(page, "Controllers", ("Connected: " + ", ".join(pads)) if pads else "None connected. Plug one in, or "
                  "pair it on the Bluetooth page. Xbox, PlayStation, Switch and most USB controllers work directly.",
                  button("Test", lambda: spawn(["/usr/bin/jstest-gtk"])))
        self.card(page, "Graphics drivers", "NVIDIA cards need NVIDIA's own driver for full speed.",
                  button("Open", lambda: shell("drivers")))
        report = label("Checking…", wrap=True)
        card = box(True, 6, "card")
        card.add(label("What this PC supports", "head"))
        card.add(report)
        page.add(card)
        def work():
            import vortex_gaming
            return vortex_gaming.format_report(vortex_gaming.scan())
        in_background(work, lambda r: report.set_text(str(r)))

    def steam(self):
        def work():
            import vortex_boost
            import vortex_library
            import vortex_steam
            ids = [g.app_id for g in vortex_library.scan_library() if g.source == "steam"]
            return vortex_steam.enable(Path.home(), ids, vortex_boost.own_pids)
        in_background(work, lambda r: message(self, "Steam", str(r) if isinstance(r, Exception)
                                              else f"Gaming Mode is now on for {r} more game(s)."))

    def page_look(self, page):
        def effects(value):
            self.store(effects=value)
            spawn([EFFECTS, "restart"])
        self.card(page, "Glass effects", "Transparency, blur and animations. Automatic uses them only when this PC's "
                  "graphics card can do it easily. They need a real graphics driver and are always off during games.",
                  self.choice((("auto", "Automatic"), ("on", "On"), ("off", "Off")), self.settings["effects"], effects))
        def wallpaper():
            chooser = Gtk.FileChooserNative.new("Choose a picture", self, Gtk.FileChooserAction.OPEN, "Use", "Cancel")
            pictures = Gtk.FileFilter()
            pictures.set_name("Pictures")
            pictures.add_pixbuf_formats()
            chooser.add_filter(pictures)
            if chooser.run() == Gtk.ResponseType.ACCEPT:
                self.store(wallpaper=chooser.get_filename())
                spawn(["/usr/bin/feh", "--no-fehbg", "--bg-fill", chooser.get_filename()])
        row = box(False, 8)
        row.add(button("Choose picture", wallpaper))
        row.add(button("Vortex", lambda: (self.store(wallpaper=""), spawn(
            ["/usr/bin/feh", "--no-fehbg", "--bg-fill", system.WALLPAPER]))))
        self.card(page, "Wallpaper", "", row)
        island_row = box(False, 8)
        island_row.add(button("Toggle", lambda: island("toggle")))
        island_row.add(button("Stop", lambda: island("stop")))
        self.card(page, "Vortex Island", "Floating top-center glass pill for live music, timers, transfers and AI training.",
                  island_row)

    def page_region(self, page):
        zones = Gtk.EntryCompletion()
        store = Gtk.ListStore(str)
        names = system.run(["/usr/bin/timedatectl", "list-timezones"])[1].split()
        for name in names:
            store.append([name])
        zones.set_model(store)
        zones.set_text_column(0)
        zones.set_match_func(lambda _c, key, it: key in store[it][0].casefold())
        entry = Gtk.Entry(completion=zones, width_chars=22)
        entry.set_text(system.run(["/usr/bin/timedatectl", "show", "-p", "Timezone", "--value"])[1].strip())
        def zone():
            if entry.get_text() not in names:
                message(self, "Unknown time zone", "Type a city, for example Colombo, and pick it from the list.")
                return
            in_background(lambda: system.approve(["/usr/bin/timedatectl", "set-timezone", entry.get_text()]),
                          lambda r: message(self, "Time zone", "Saved." if r[0] == 0 else "Not changed."))
        row = box(False, 8)
        row.add(entry)
        row.add(button("Save", zone))
        self.card(page, "Time zone", GLib.DateTime.new_now_local().format("Now %H:%M, %e %B %Y"), row)
        layouts = (("", "System default"), ("us", "English (US)"), ("gb", "English (UK)"), ("lk", "Sinhala"),
                   ("lk(tam_unicode)", "Tamil (Sri Lanka)"), ("in", "Indian"), ("de", "German"), ("fr", "French"),
                   ("es", "Spanish"), ("pt", "Portuguese"), ("ru", "Russian"), ("ara", "Arabic"))
        def keyboard(value):
            self.store(keyboard=value)
            # English stays available: Alt+Shift switches between the two.
            extra = [] if value in ("", "us") else ["-option", "", "-option", "grp:alt_shift_toggle"]
            system.run(["/usr/bin/setxkbmap", f"us,{value}" if value not in ("", "us") else "us", *extra])
        self.card(page, "Keyboard", "Alt+Shift switches between this layout and English.",
                  self.choice(layouts, self.settings["keyboard"], keyboard))

    def page_access(self, page):
        import vortex_access as access

        def text(value):
            self.store(text_size=int(value))
            in_background(lambda: access.text_size(int(value)), lambda _r: None)
            Gtk.Settings.get_default().set_property("gtk-xft-dpi", round(96 * 1024 * int(value) / 100))

        def contrast(on):
            self.store(high_contrast=on)
            set_contrast(on)
            in_background(lambda: access.contrast(on), lambda _r: spawn([EFFECTS, "restart"]))

        def reader(on):
            self.store(screen_reader=on)
            in_background(lambda: access.reader(on), lambda worked: None if worked is True else message(
                self, "Screen reader", "It could not be changed. Sign out, sign in and try again."))
        self.card(page, "Text size", "Also makes buttons and the mouse pointer bigger. Apps that are open follow when you open "
                  "them again.", self.choice([(str(n), f"{n}%") for n in system.TEXT_SIZES], str(self.settings["text_size"]), text))
        self.card(page, "High contrast", "White on black with clear edges, without glass effects.",
                  self.toggle(self.settings["high_contrast"], contrast))
        self.card(page, "Screen reader", "Reads windows and what you type aloud. Windows key + Alt + S turns it on and off at any "
                  "time. Uses memory only while it is on.", self.toggle(self.settings["screen_reader"], reader))

    def page_power(self, page):
        def screen_off(value):
            self.store(screen_off_minutes=int(value))
            seconds = str(int(value) * 60)
            system.run(["/usr/bin/xset", "s", seconds, "dpms", seconds, seconds, seconds])
        current = str(self.settings["screen_off_minutes"])
        self.card(page, "Turn off the screen after", "", self.choice(
            (("5", "5 minutes"), ("10", "10 minutes"), ("30", "30 minutes"), ("0", "Never")), current, screen_off))
        for battery in sorted(Path("/sys/class/power_supply").glob("BAT*")):
            read = lambda n, b=battery: (b / n).read_text().strip() if (b / n).exists() else "?"  # noqa: E731
            self.card(page, f"Battery {read('capacity')}%", read("status"))

    def page_care(self, page):
        self.card(page, "Updates", "Check for security and driver updates. Updates download only when you say so.",
                  button("Open", lambda: shell("updates"), "suggested"))
        def remind(on):
            self.store(update_reminder=on)
            system.run(["/usr/bin/systemctl", "--user", *(["unmask"] if on else ["mask", "--now"]), "vortex-updates.timer"])
            if on:
                system.run(["/usr/bin/systemctl", "--user", "start", "vortex-updates.timer"])
        self.card(page, "Remind me of security updates", "Looks once a day and shows a message. Reads only Debian's public list of "
                  "fixes (about 330 KB), never during a game or on a metered connection.",
                  self.toggle(self.settings["update_reminder"], remind))
        self.card(page, "Backup", "Copy your own files to a USB drive, or bring them back.",
                  button("Open", lambda: shell("backup")))
        self.card(page, "Restore points", "Go back to how the system was before a change. Your own files are not part of them.",
                  button("Open", lambda: shell("recovery")))
        self.card(page, "Software", "Install or remove apps and game stores.",
                  button("Open", lambda: shell("software")))


# --- Task Manager -----------------------------------------------------------
class Tasks(Window):
    def __init__(self, app):
        super().__init__(app, "Task Manager", 720, 560)
        self.sampler, self.rows = system.Sampler(), {}
        root = box(True, 12, margin=16)
        top = box(False, 12)
        self.cpu, self.ram = label("", "title"), label("", "title")
        for title, value in (("Processor", self.cpu), ("Memory", self.ram)):
            card = box(True, 2, "card")
            card.add(label(title, "dim"))
            card.add(value)
            top.pack_start(card, True, True, 0)
        root.add(top)
        self.store = Gtk.ListStore(str, float, float, int, bool)
        view = Gtk.TreeView(model=self.store, search_column=0)
        for index, (title, form) in enumerate((("Name", None), ("Processor %", "{:.1f}"), ("Memory (MiB)", "{:.0f}"))):
            cell = Gtk.CellRendererText(xalign=0 if index == 0 else 1)
            column = Gtk.TreeViewColumn(title, cell, sensitive=4)
            column.set_sizing(Gtk.TreeViewColumnSizing.FIXED)      # no new layout at every refresh
            column.set_fixed_width((200, 130, 140)[index])
            column.set_expand(index == 0)
            column.set_sort_column_id(index)
            if form:
                column.set_cell_data_func(cell, lambda _c, r, m, i, d: r.set_property(
                    "text", d[1].format(m[i][d[0]])), (index, form))
            else:
                column.add_attribute(cell, "text", 0)
            view.append_column(column)
        view.set_fixed_height_mode(True)
        self.store.set_sort_column_id(2, Gtk.SortType.DESCENDING)
        self.view = view
        root.pack_start(scroller(view), True, True, 0)
        foot = box(False, 8)
        foot.pack_start(label("System programs are grey and cannot be ended here.", "dim"), True, True, 0)
        foot.add(button("End task", self.end, "danger"))
        root.add(foot)
        self.add(root)
        self.refresh()
        self.timer = GLib.timeout_add_seconds(2, self.refresh)
        self.connect("destroy", lambda *_: GLib.source_remove(self.timer))

    def refresh(self):
        rows = {r["pid"]: r for r in self.sampler.sample()}
        for row in list(self.store):
            new = rows.pop(row[3], None)
            if new is None or new["name"] != row[0]:
                self.store.remove(row.iter)
                if new:
                    rows[new["pid"]] = new
            else:
                if abs(new["cpu"] - row[1]) >= 0.05 or abs(new["mib"] - row[2]) >= 0.5:      # as shown
                    self.store.set(row.iter, [1, 2], [new["cpu"], new["mib"]])
                self.rows[new["pid"]] = new
        for pid, new in rows.items():
            self.store.append([new["name"], new["cpu"], new["mib"], pid, system.may_end(new, os.getuid())])
            self.rows[pid] = new
        total, used = self.sampler.memory()
        set_text(self.cpu, f"{self.sampler.cpu}%")
        set_text(self.ram, f"{used:,} of {total:,} MiB")
        return True

    def end(self):
        model, chosen = self.view.get_selection().get_selected()
        if not chosen or not model[chosen][4]:
            message(self, "Task Manager", "Select one of your own programs first.")
            return
        row = self.rows[model[chosen][3]]
        if not ask(self, f"End {row['name']}?", "Unsaved work in it will be lost."):
            return
        self.signal(row, signal.SIGTERM)
        def force():
            if system.same_process(row) and ask(self, f"{row['name']} is not closing",
                                                "Force it to stop?"):
                self.signal(row, signal.SIGKILL)
            return False
        GLib.timeout_add_seconds(5, force)

    def signal(self, row, number):
        if system.same_process(row):
            try:
                os.kill(row["pid"], number)
            except OSError as error:
                message(self, "Task Manager", str(error))


# --- windows that run an administrator action --------------------------------
class AdminWindow(Window):
    """Shared: run one vortex_admin action and show its progress."""

    def progress_area(self):
        self.log = Gtk.TextView(editable=False, cursor_visible=False, wrap_mode=Gtk.WrapMode.WORD_CHAR,
                                left_margin=8, right_margin=8)
        self.log_area = scroller(self.log, 120)
        self.log_area.set_vexpand(False)
        self.log_area.set_no_show_all(True)
        self.spinner = Gtk.Spinner()
        return self.log_area

    def admin(self, args, done, command=ADMIN):
        self.set_deletable(False)
        self.body.set_sensitive(False)
        self.spinner.start()
        self.log_area.set_no_show_all(False)
        self.log_area.show_all()
        self.log.get_buffer().set_text("")
        result = {"json": None, "tail": []}
        def line(text):
            if text.startswith("JSON "):
                result["json"] = json.loads(text[5:])
                return False
            result["tail"] = (result["tail"] + [text])[-6:]
            buffer = self.log.get_buffer()
            buffer.insert(buffer.get_end_iter(), text + "\n")
            self.log.scroll_to_iter(buffer.get_end_iter(), 0, False, 0, 0)
            return False
        def work():
            return system.approve([*command, *args], lambda text: GLib.idle_add(line, text))[0]
        def finish(code):
            self.set_deletable(True)
            self.body.set_sensitive(True)
            self.spinner.stop()
            if code == 0:
                done(result["json"])
            elif code == 126:
                message(self, "Not changed", "Administrator approval was cancelled.")
            elif code == 127:
                message(self, "Not changed", "Vortex could not get administrator approval. Sign out, sign in "
                        "and try again.")
            else:
                message(self, "That did not work", "\n".join(result["tail"][-3:]) or str(code), Gtk.MessageType.ERROR)
        in_background(work, finish)


class Software(AdminWindow):
    """A short list of good choices, and a search through everything Debian and Flathub offer."""

    def __init__(self, app, words=""):
        super().__init__(app, "Software", 860, 620)
        root = box(True, 12, margin=20)
        head = box(False, 10)
        head.pack_start(label("Software", "title"), True, True, 0)
        log = self.progress_area()
        head.add(self.spinner)
        self.search = Gtk.SearchEntry(placeholder_text="Search all apps", width_chars=26)
        self.search.connect("search-changed", lambda *_: self.typed())
        self.search.connect("activate", lambda *_: self.find("debian"))
        head.add(self.search)
        root.add(head)
        if live():
            root.add(label("You are trying Vortex OS from a USB stick. Install it to a disk to add software.", "accent"))
        self.body = box(True, 10)
        root.pack_start(scroller(self.body), True, True, 0)
        root.add(log)
        self.add(root)
        with open("/usr/share/vortex/software.json", encoding="utf-8") as handle:
            self.items = json.load(handle)["software"]
        self.words, self.found, self.looking = "", {}, ""        # source -> apps, or the error to show
        self.have = self.installed()
        self.fill()
        if words:
            self.go(words)
        self.search.grab_focus()

    def go(self, words=""):
        """Opened from the Start menu's search."""
        self.search.set_text(words)
        self.typed()
        if apps.have_list():
            self.find("debian")

    def installed(self):
        """{package or app id: name to show}"""
        apt = system.run(["/usr/bin/dpkg-query", "-W", "-f", "${db:Status-Abbrev}${Package}\n",
                          *[i["targets"][0] for i in self.items if i["kind"] == "apt"], *apps.added()])[1]
        flat = system.run(["/usr/bin/flatpak", "list", "--app", "--columns=application,name"])[1]
        have = {line[3:]: apps.title(line[3:]) for line in apt.splitlines() if line.startswith("ii ")}
        for line in flat.splitlines():
            name, _, words = line.partition("\t")
            if apps.FLATHUB_NAME.fullmatch(name):
                have[name] = words or name
        return have

    def typed(self):
        words = self.search.get_text().strip()
        if words != self.words:          # GTK reports a change a moment later, maybe after the search began
            self.words, self.found, self.looking = words, {}, ""
            self.fill()

    def find(self, source):
        words = self.search.get_text().strip()
        if len(words) < 2 or self.looking:
            return
        if source == "debian" and not apps.have_list():
            if not live() and ask(self, "Get the list of apps?", "Vortex downloads Debian's list once. After that, searching "
                                  "works without the internet."):
                self.admin(["refresh"], lambda _r: self.find(source) if apps.have_list() else None)
            return
        self.looking = source
        self.fill()

        def show(result):
            if self.looking != source or self.search.get_text().strip() != words:
                return                           # the user went on typing
            self.looking = ""
            self.found[source] = "Flathub cannot be reached. Check the internet connection." if (
                isinstance(result, Exception)) else result
            self.fill()
        in_background(lambda: (apps.debian if source == "debian" else apps.flathub)(words), show)

    def card(self, icon, name, summary, present, action):
        card = box(False, 14, "card")
        card.add(app_icon(Gio.ThemedIcon.new(icon), 44))
        words = box(True, 2)
        words.add(label(name, "head"))
        words.add(label(summary, "dim", wrap=True))
        card.pack_start(words, True, True, 0)
        do = button("Remove" if present else "Install", action, *([] if present else ["suggested"]))
        do.set_valign(Gtk.Align.CENTER)
        do.set_sensitive(not live())
        card.add(spoken(do, name))
        self.body.add(card)

    def fill(self):
        for old in self.body.get_children():
            old.destroy()
        query, group = self.search.get_text().strip(), None
        known = {t for i in self.items for t in i["targets"]}
        for item in self.items:
            if not system.matches(query, item["name"], item["summary"], item["group"]):
                continue
            if item["group"] != group:
                group = item["group"]
                self.body.add(label(group, "head"))
            present = item["targets"][0] in self.have
            self.card(item["icon"], item["name"], item["summary"], present, lambda i=item, p=present: self.change(i, p))
        mine = [n for n in [*apps.added(), *(n for n in self.have if apps.FLATHUB_NAME.fullmatch(n))]
                if n in self.have and n not in known and system.matches(query, n, self.have[n])]
        if mine:
            self.body.add(label("Added by you", "head"))
        for name in mine:
            app = {"id": ("debian:" if name in apps.added() else "flathub:") + name, "name": self.have[name]}
            self.card(self.icon(name), app["name"], "Installed on this PC", True, lambda a=app: self.change_app(a, True))
        if len(query) > 1:
            self.more(known | set(mine))
        self.body.show_all()

    def icon(self, name):
        return name if Gtk.IconTheme.get_default().has_icon(name) else "application-x-executable"

    def more(self, shown):
        """The search through everything: first what can still be searched, then what was found."""
        sources = (("debian", "All apps from Debian"), ("flathub", "All apps from Flathub"))
        for source, title in sorted(sources, key=lambda s: s[0] in self.found):
            result = self.found.get(source)
            if result is None:
                row = box(False, 12)
                row.add(button("Search Debian" if source == "debian" else "Search Flathub",
                               lambda s=source: self.find(s), *(["suggested"] if source == "debian" else [])))
                row.add(label("Searching…" if self.looking == source else (
                    "Thousands of apps, checked by Debian. Or press Enter." if source == "debian" else
                    "More and newer apps. Sends these words to flathub.org."), "dim"))
                self.body.add(row)
                continue
            if isinstance(result, list):
                left = [app for app in result if app["id"].partition(":")[2] not in shown]
                if result and not left:
                    continue                     # everything found is already on the list above
                result = left or "Nothing found."
            self.body.add(label(title, "head"))
            if isinstance(result, str):
                self.body.add(label(result, "dim"))
                continue
            for app in result:
                name = app["id"].partition(":")[2]
                self.card(self.icon(name), app["name"], app["summary"], name in self.have,
                          lambda a=app, p=name in self.have: self.change_app(a, p))

    def changed(self, _result=None):
        self.have = self.installed()
        self.fill()

    def change(self, item, present):
        text = "Your files stay on this PC." if present else (
            "This downloads the app and what it needs."
            + (" It comes from Flathub." if item["kind"] == "flatpak" else f" It comes from {item.get('from', 'Debian')}.")
            + (" " + item["terms"] if item.get("terms") else ""))
        if ask(self, f"{'Remove' if present else 'Install'} {item['name']}?", text):
            self.admin(["remove" if present else "install", item["id"]], self.changed)

    def change_app(self, app, present):
        source, _, name = app["id"].partition(":")
        if present and source == "debian" and name not in apps.added():
            message(self, f"{app['name']} belongs to Vortex OS", "It came with the system or with another app, so it stays.")
            return
        text = "Your files stay on this PC." if present else (
            "This downloads the app and what it needs. "
            + ("It comes from Debian." if source == "debian" else
               "It comes from Flathub" + (", from the app's own maker." if app.get("verified") else
                                          ". Flathub has not confirmed that its maker published it."))
            + ("" if app.get("free", True) else " It is not open source and has its maker's own terms."))
        if ask(self, f"{'Remove' if present else 'Install'} {app['name']}?", text):
            self.admin(["app-remove" if present else "app-install", app["id"]], self.changed)


class Updates(AdminWindow):
    def __init__(self, app):
        super().__init__(app, "Updates", 700, 540)
        root = box(True, 12, margin=22)
        head = box(False, 10)
        head.pack_start(label("Updates", "title"), True, True, 0)
        log = self.progress_area()
        head.add(self.spinner)
        root.add(head)
        root.add(label("Vortex makes a restore point before it updates, so you can go back. Nothing is downloaded "
                       "until you press a button.", "dim", wrap=True))
        self.body = box(True, 10)
        actions = box(False, 8)
        actions.add(button("Check for updates", self.check))
        self.go = button("Update now", self.update, "suggested")
        self.go.set_sensitive(False)
        actions.add(self.go)
        self.body.add(actions)
        self.list = box(True, 4)
        self.body.pack_start(scroller(self.list), True, True, 0)
        root.pack_start(self.body, True, True, 0)
        root.add(log)
        self.add(root)
        if live():
            self.body.set_sensitive(False)
            root.add(label("Updates work after you install Vortex OS to a disk.", "accent"))

    def check(self):
        self.admin(["refresh"], self.list_updates)

    def list_updates(self, found):
        for old in self.list.get_children():
            old.destroy()
        found = found or []
        secure = sum(u["security"] for u in found)
        self.list.add(label(f"{len(found)} updates, {secure} of them for security" if found
                            else "This PC is up to date.", "head"))
        for item in sorted(found, key=lambda u: not u["security"]):
            self.list.add(label(f"{item['package']}  {item['version']}" + ("  ·  security" if item["security"] else ""),
                                *(["accent"] if item["security"] else [])))
        self.go.set_sensitive(bool(found))
        self.list.show_all()

    def update(self):
        if ask(self, "Update now?", "Close your games first. Keep the PC on until it finishes."):
            self.admin(["update"], lambda _r: (self.list_updates([]), message(
                self, "Updated", "Restart when it suits you to use the new versions.")))


class Drivers(AdminWindow):
    """What works, what does not, and one button that fixes it."""
    ADMIN = [*system.PKEXEC, f"{LIB}/vortex_drivers.py", "--admin"]

    def __init__(self, app):
        super().__init__(app, "Drivers", 740, 600)
        root = box(True, 12, margin=22)
        head = box(False, 10)
        head.pack_start(label("Drivers", "title"), True, True, 0)
        log = self.progress_area()
        head.add(self.spinner)
        head.add(button("Test this PC", self.test))
        root.add(head)
        self.body = box(True, 10)
        self.advice = box(True, 8, "card")
        self.body.add(self.advice)
        self.list = box(True, 10)
        self.body.pack_start(scroller(self.list), True, True, 0)
        more = Gtk.Expander(label="Something still does not work?")
        extra = box(False, 8, margin=6)
        extra.add(button("Check again", self.scan))
        if not live():
            extra.add(button("Get driver files", lambda: self.change("online", "Get driver files?",
                             "Downloads the newest driver files from Debian for the parts in this PC.")))
            extra.add(button("Try a newer system core", lambda: self.change("newer", "Try a newer system core?",
                             "Helps with very new PCs. Your present one stays in the boot menu under "
                             "Advanced options.")))
        more.add(extra)
        self.body.add(more)
        root.pack_start(self.body, True, True, 0)
        root.add(log)
        self.add(root)
        self.scan()

    def scan(self):
        self.spinner.start()
        def work():
            import vortex_boost
            import vortex_drivers
            installed = vortex_drivers.packages()
            devices = vortex_drivers.scan()
            return ([(d, *vortex_drivers.plain_status(d, installed)) for d in devices],
                    system.graphics_advice(vortex_boost.gpus()))
        in_background(work, self.list_devices)

    def test(self):
        """Check graphics, sound, Wi-Fi and Bluetooth, and show the saved report."""
        self.spinner.start()

        def work():
            import vortex_check
            return vortex_check.save()

        def done(result):
            self.spinner.stop()
            if isinstance(result, Exception):
                message(self, "The test failed", str(result), Gtk.MessageType.ERROR)
            else:
                spawn(["/usr/bin/mousepad", str(result)])
        in_background(work, done)

    def list_devices(self, result):
        self.spinner.stop()
        for area in (self.list, self.advice):
            for old in area.get_children():
                old.destroy()
        if isinstance(result, Exception):
            self.advice.add(label("The hardware check failed: " + str(result), wrap=True))
            self.advice.show_all()
            return
        devices, (needed, advice) = result
        nvidia = needed and "NVIDIA" in advice
        self.advice.add(label("Graphics", "head"))
        self.advice.add(label("NVIDIA's own driver gives full speed. Install Vortex OS to a disk first."
                              if nvidia and live() else advice, "dim", wrap=True))
        if nvidia and not live():
            self.advice.add(button("Install NVIDIA driver", lambda: self.change("nvidia", "Install NVIDIA driver?",
                            "Vortex makes a restore point, downloads the driver (a few hundred MB) and builds it. This takes "
                            "a few minutes. NVIDIA's licence terms apply."), "suggested"))
        if any(d.load for d, _w, _b in devices):
            self.advice.add(button("Turn on missing drivers", lambda: self.admin([], lambda _r: self.scan(),
                            [*system.PKEXEC, f"{LIB}/vortex-probe"]), "suggested"))
        elif not live() and any(words == "Needs a download" for _d, words, _b in devices):
            self.advice.add(button("Download missing drivers", lambda: self.change("online", "Download drivers?",
                            "They come from Debian."), "suggested"))
        for device, words, attention in sorted(devices, key=lambda x: (not x[2], x[0].kind != "Graphics")):
            row = box(False, 10, "row")
            row.set_tooltip_text(f"Driver: {device.driver or 'none'}   ID: {device.ident}")
            text = box(True, 0)
            text.add(label({"Multimedia": "Sound", "Bus controller": "Mainboard"}.get(device.kind, device.kind)))
            name = label(device.name, "dim")
            name.set_ellipsize(3)
            text.add(name)
            row.pack_start(text, True, True, 0)
            row.add(label(words, "good" if not attention else "warn"))
            self.list.add(row)
        self.advice.show_all()
        self.list.show_all()

    def change(self, action, title, text):
        if ask(self, title, text):
            self.admin([action], lambda _r: (self.scan(), ask(self, "Restart now?", "The new driver starts after "
                       "a restart.") and spawn(["/usr/bin/systemctl", "reboot"])), self.ADMIN)


class Recovery(AdminWindow):
    def __init__(self, app):
        super().__init__(app, "Recovery", 700, 520)
        root = box(True, 12, margin=22)
        head = box(False, 10)
        head.pack_start(label("Recovery", "title"), True, True, 0)
        log = self.progress_area()
        head.add(self.spinner)
        root.add(head)
        root.add(label("A restore point saves the system, drivers and installed apps. Your personal files and saves "
                       "are never changed. If the desktop does not start, choose Vortex Recovery in the boot menu "
                       "when the PC turns on.", "dim", wrap=True))
        self.body = box(True, 10)
        self.body.add(button("Create restore point", lambda: self.admin(["snapshot"], lambda _r: self.load())))
        self.list = box(True, 8)
        self.body.pack_start(scroller(self.list), True, True, 0)
        root.pack_start(self.body, True, True, 0)
        root.add(log)
        self.add(root)
        if live():
            self.body.set_sensitive(False)
            self.list.add(label("Available after you install Vortex OS to a disk.", "accent"))
        else:
            self.list.add(button("Show restore points", self.load))

    def load(self):
        self.admin(["snapshots"], self.list_points)

    def list_points(self, points):
        for old in self.list.get_children():
            old.destroy()
        if points is None:
            self.list.add(label("This installation uses a disk format without restore points.", "dim"))
        for point in points or []:
            name = point["name"]
            card = box(False, 8, "card")
            words = box(True, 2)
            words.add(label(f"{name[:4]}-{name[4:6]}-{name[6:8]}  {name[9:11]}:{name[11:13]}", "head"))
            words.add(label(point["comment"] or "Restore point", "dim"))
            card.pack_start(words, True, True, 0)
            card.add(button("Restore", lambda n=name: self.restore(n), "suggested"))
            card.add(button("Delete", lambda n=name: ask(self, "Delete this restore point?", "This cannot be undone.")
                            and self.admin(["snapshot-delete", n], lambda _r: self.load()), "danger"))
            self.list.add(card)
        if points == []:
            self.list.add(label("No restore points yet.", "dim"))
        self.list.show_all()

    def restore(self, name):
        if ask(self, "Restore the system?", "Apps and drivers go back to this point after a restart. "
               "Personal files stay as they are."):
            self.admin(["restore", name], lambda _r: ask(self, "Restart now?", "The restored system starts next.")
                       and spawn(["/usr/bin/systemctl", "reboot"]))


class Welcome(Window):
    def __init__(self, app):
        super().__init__(app, "Welcome to Vortex OS", 720, 500)
        root = box(True, 16, margin=30)
        root.add(label("Welcome to Vortex OS", "title"))
        if live():
            root.add(label("You are running from the USB stick. Your PC has not been changed.", wrap=True))
            choices = (
                ("Try it first", "Play the included games and check your screen, sound and Wi-Fi.", "Play",
                 lambda: shell("games"), ()),
                ("Install Vortex OS", "Next to Windows or on its own disk. Back up your files first.", "Install",
                 lambda: spawn(["/usr/local/bin/vortex-install"]), ("suggested",)),
                ("Check your hardware", "See whether your graphics, sound and network are ready.", "Check",
                 lambda: shell("drivers"), ()))
        else:
            root.add(label("Three quick steps and you are ready to play.", wrap=True))
            import vortex_boost
            needed, advice = system.graphics_advice(vortex_boost.gpus())
            choices = (
                ("1. Graphics driver", advice, "Drivers",
                 lambda: shell("drivers"), ("suggested",) if needed else ()),
                ("2. Your games", "Sign in to your stores, or add games that are already on a drive.", "Games",
                 lambda: shell("games"), ()),
                ("3. Updates", "Get the newest security fixes.", "Updates", lambda: shell("updates"), ()))
        for title, text, action, run, classes in choices:
            card = box(False, 14, "card")
            words = box(True, 3)
            words.add(label(title, "head"))
            words.add(label(text, "dim", wrap=True))
            card.pack_start(words, True, True, 0)
            item = button(action, run, *classes)
            item.set_valign(Gtk.Align.CENTER)
            card.add(item)
            root.add(card)
        root.pack_end(button("Close", self.close), False, False, 0)
        self.add(root)


WINDOWS = {"start": StartMenu, "quick": Quick, "settings": Settings, "tasks": Tasks, "software": Software,
           "updates": Updates, "drivers": Drivers, "recovery": Recovery, "welcome": Welcome}


def opened_since(own, proc="/proc"):
    """True if another Vortex window was asked for after the program with this id started.

    Win+M first opens the Start menu, because Win alone does that. Without this check the slower of the two
    windows would win.
    """
    found = {}
    for folder in Path(proc).glob("[0-9]*"):
        try:
            name, rest = (folder / "stat").read_text().split("(", 1)[1].rsplit(")", 1)
            words = (folder / "cmdline").read_bytes().split(b"\0")
        except (OSError, IndexError, ValueError):
            continue
        if name == "vortex-shell" and b"start" not in words or folder.name == str(own):
            found[folder.name] = int(rest.split()[19])              # when it started
    return any(when >= found[str(own)] for pid, when in found.items() if pid != str(own)) if str(own) in found else False


def main(argv):
    name = argv[1] if len(argv) > 1 else "start"
    if name == "island":
        if os.geteuid() == 0:
            print("Open this as a normal user.", file=sys.stderr)
            return 1
        os.execv("/usr/local/bin/vortex-island", ["vortex-island", *argv[2:]])
    if name == "games":
        import vortex_library_ui      # only this window needs it
        WINDOWS[name] = vortex_library_ui.Games
    elif name == "switch":
        import vortex_mode_ui
        WINDOWS[name] = vortex_mode_ui.Switcher
    elif name == "modes":
        import vortex_modes_ui
        WINDOWS[name] = vortex_modes_ui.Modes
    elif name == "backup":
        import vortex_backup_ui
        WINDOWS[name] = vortex_backup_ui.Backup
    if name not in WINDOWS:
        print(__doc__.strip())
        return 2
    if os.geteuid() == 0:
        print("Open this as a normal user.", file=sys.stderr)
        return 1
    app = Gio.Application(application_id="org.vortex.Shell." + name, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)

    app.window = None

    def started(_app, line):          # also called when it is started again while it is open
        words = line.get_arguments()[1:]
        existing = app.window
        if existing:                  # second click: popups close, windows come forward
            existing.close() if name in ("start", "quick", "switch") else existing.present_with_time(Gdk.CURRENT_TIME)
            if words and hasattr(existing, "go"):
                existing.go(*words)
            return 0
        install_css()
        window = WINDOWS[name](app, *words)
        if name == "start" and opened_since(os.getpid()):
            window.destroy()
            return 0
        window.show_all()
        window.present_with_time(Gdk.CURRENT_TIME)
        return 0
    app.connect("command-line", started)
    code = app.run([argv[0], *argv[2:{"settings": 3, "games": 4, "software": 3}.get(name, 2)]])
    if name != "start":
        spawn(system.TIDY)               # helpers this window needed, such as the password window
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
