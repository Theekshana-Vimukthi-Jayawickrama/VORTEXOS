#!/usr/bin/python3
"""The Mode Switcher: four large buttons. Opened by "vortex-shell switch".

It looks once when it opens and ends when it closes, so nothing stays in memory. The switching
itself is in vortex_mode.py, the tools for streaming and AI are in vortex_modes_ui.py.
"""
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk  # noqa: E402

import vortex_mode as modes  # noqa: E402
import vortex_shell as shell  # noqa: E402
import vortex_stream as stream  # noqa: E402
from vortex_shell import ask, box, button, in_background, label, message, panel_box, set_text  # noqa: E402

CHOICES = {
    "general": ("computer", "Everything as usual. Gaming Mode still turns on by itself with a game."),
    "gaming": ("applications-games", "Full speed stays on, effects and notifications off. Opens your games. Uses more power."),
    "streaming": ("applications-multimedia", "Like Gaming, and opens OBS to stream or record."),
    "ai": ("vortex-drivers", "Effects off, so that training gets more of the graphics card. Opens the training tools."),
}


def open_tools(mode):
    if mode == "gaming":
        shell.shell("games")
    elif mode == "streaming" and not modes.boost.own_pids("obs"):
        stream.open_obs()
    elif mode == "ai":
        shell.shell("modes")


class Switcher(shell.Window):
    def __init__(self, app):
        super().__init__(app, "Mode Switcher", 660, 10, popup=True)
        self.now, self.cards, self.closed = None, {}, False
        outer, panel = panel_box(14, 20)
        panel.add(label("Mode Switcher", "title"))
        grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, row_spacing=10, column_spacing=10)
        for index, (mode, (icon, text)) in enumerate(CHOICES.items()):
            card = Gtk.Button()
            inner, words = box(False, 12), box(True, 3)
            picture = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.DND)
            picture.set_pixel_size(44)
            picture.set_valign(Gtk.Align.START)
            about, state = label(text, "dim", wrap=True), label("", "head", wrap=True)
            for item in (about, state):
                item.set_max_width_chars(28)
            words.add(label(f"{index + 1}  {modes.NAMES[mode]}", "head"))
            words.add(about)
            words.pack_end(state, False, False, 0)
            inner.add(picture)
            inner.pack_start(words, True, True, 0)
            card.add(inner)
            card.get_accessible().set_name(modes.NAMES[mode])
            card.get_accessible().set_description(text)
            card.connect("clicked", lambda _b, m=mode: self.choose(m))
            grid.attach(card, index % 2, index // 2, 1, 1)
            self.cards[mode] = (card, state)
        self.grid = grid
        panel.add(grid)
        foot = box(False, 10)
        self.words = label("Your apps stay open in every mode.", "dim", wrap=True)
        foot.pack_start(self.words, True, True, 0)
        foot.add(button("Tools and details", lambda: (shell.shell("modes"), self.close())))
        panel.add(foot)
        self.add(outer)
        self.connect("destroy", lambda *_: setattr(self, "closed", True))
        self.connect("size-allocate", self.centre)
        self.refresh()

    def centre(self, _widget, size):
        """Its height follows the text size, so the place is known only now."""
        place = (self.area.x + (self.area.width - size.width) // 2, self.area.y + (self.area.height - size.height) // 2)
        if place != getattr(self, "place", None):
            self.place = place
            self.move(*place)

    def refresh(self):
        in_background(modes.status, self.show_state)

    def show_state(self, now):
        if self.closed:
            return
        if isinstance(now, Exception):
            set_text(self.words, str(now))
            return
        self.now = now
        for mode, (card, state) in self.cards.items():
            style, active = card.get_style_context(), mode == now["active"]
            (style.add_class if active else style.remove_class)("suggested")
            words = "On now" if active else ""
            if active and mode != now["mode"]:
                words = "On until your game ends"
            elif mode == "ai" and now["training"]:
                words = ("On now · " if active else "") + ("Training is paused" if now["paused"] else "Training is running")
            set_text(state, words)
            if active:
                card.grab_focus()
        if now["game"] and now["mode"] != "general":
            set_text(self.words, "A game is running. Gaming Mode stays on until it ends.")

    def _key(self, widget, event):
        number = Gdk.keyval_to_unicode(event.keyval) - ord("1")
        if 0 <= number < len(CHOICES):
            self.choose(list(CHOICES)[number])
            return True
        return super()._key(widget, event)

    def choose(self, mode):
        if getattr(self, "busy", False) or not self.now:
            return
        if mode == self.now["mode"]:
            self.finish(mode)
            return
        self.busy = True                       # a question or the change of effects must not close the window
        if mode in modes.KEEPS_GAMING and self.now["training"] and not self.now["paused"] and not ask(
                self, "Pause the AI training?", "Gaming comes first. The training keeps its memory and continues by "
                "itself when you leave this mode."):
            self.busy = False
            return
        self.grid.set_sensitive(False)
        set_text(self.words, f"Switching to {modes.NAMES[mode]}…")
        self.app.hold()                        # finish the change even if this window is closed

        def done(result):
            self.busy = False
            if isinstance(result, Exception):
                message(None if self.closed else self, "The mode was not changed", str(result), Gtk.MessageType.ERROR)
            if not self.closed:
                self.grid.set_sensitive(True)
                self.refresh()
            if not isinstance(result, Exception):
                self.finish(mode)
            self.app.release()
        in_background(lambda: modes.switch(mode), done)

    def finish(self, mode):
        try:
            open_tools(mode)
        except (ValueError, OSError) as error:
            message(None if self.closed else self, modes.NAMES[mode], str(error), Gtk.MessageType.ERROR)
        if self.closed:
            return
        if mode == "general":
            set_text(self.words, "General use is on.")
        else:
            self.close()
