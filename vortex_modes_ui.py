#!/usr/bin/python3
"""The Modes window: what each mode does, and its tools. Opened by "vortex-shell modes".

It only shows and starts things. Switching is in vortex_mode_ui.py, Gaming Mode lives in vortex_boost.py,
Streaming Mode in vortex_stream.py and AI Mode in vortex_ai.py.
"""
import subprocess
import sys
import threading
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

import vortex_ai as ai  # noqa: E402
import vortex_boost as boost  # noqa: E402
import vortex_mode  # noqa: E402
import vortex_shell as shell  # noqa: E402
import vortex_stream as stream  # noqa: E402
from vortex_shell import ask, box, button, in_background, label, message, scroller, set_text  # noqa: E402


def duration(seconds):
    hours, minutes = seconds // 3600, seconds // 60 % 60
    return f"{hours} h {minutes} min" if hours else f"{minutes} min {seconds % 60} s"


class Modes(shell.Window):
    def __init__(self, app, page=""):
        super().__init__(app, "Modes", 860, 640)
        self.busy_with, self.shown = None, None
        root = box(True, 14, margin=26)
        top = box(False, 10)
        top.pack_start(label("Modes", "title"), True, True, 0)
        top.add(button("Switch mode", lambda: shell.shell("switch")))
        root.add(top)
        self.general = self.card(root, "General use", "", True)
        self.general[1].add(button("Find any app", lambda: shell.shell("software"), "suggested"))
        self.general[1].add(button("See what is running", lambda: shell.shell("tasks")))
        self.gaming = self.card(root, "Gaming", "", True)
        self.gaming[1].add(button("Measure a game's speed", self.measure))
        self.streaming = self.card(root, "Streaming and recording", "Checking this PC…")
        self.streaming[1].add(button("Open OBS", lambda: self.obs(False), "suggested"))
        self.streaming[1].add(button("Record", lambda: self.obs(True)))
        self.ai = self.card(root, "AI training", "Checking this PC…")
        self.log = Gtk.TextView(editable=False, cursor_visible=False, monospace=True, left_margin=10, top_margin=8,
                                wrap_mode=Gtk.WrapMode.WORD_CHAR)
        self.log.modify_font(Pango.FontDescription("monospace 9"))
        self.log_area = scroller(self.log, 100)
        self.log_area.set_no_show_all(True)
        root.pack_start(self.log_area, True, True, 0)
        self.add(scroller(root))                # small screens and long training output
        in_background(stream.plan, self.streaming_ready)
        self.cards = ai.devices()              # cannot change while the window is open
        self.refresh()
        self.ticks = 0
        self.timer = GLib.timeout_add_seconds(2, self.tick)        # only while this window is open
        self.connect("destroy", lambda *_: GLib.source_remove(self.timer))

    def go(self, _page=""):
        self.refresh()

    def card(self, root, title, text, beside=False):
        """(text label, row for buttons); beside: the buttons stand next to the text, which saves height"""
        words, row = label(text, "dim", wrap=True), box(False, 8)
        words.set_max_width_chars(60 if beside else 96)
        if beside:
            card, left = box(False, 14, "card"), box(True, 4)
            left.add(label(title, "head"))
            left.add(words)
            row.set_valign(Gtk.Align.CENTER)
            card.pack_start(left, True, True, 0)
            card.add(row)
            root.add(card)
            return words, row
        card = box(True, 8, "card")
        card.add(label(title, "head"))
        card.add(words)
        card.add(row)
        root.add(card)
        return words, row

    def measure(self):
        found = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or str(Path.home())
        folder = Path(found) / "Game speed"
        if ask(self, "Measure the next game?", "Start your game, go to the scene and tap Left Shift + F2. Vortex "
               f"records 60 seconds. Do this three times. The files go to {folder}."):
            self.run(lambda: boost.record_next(folder))

    # --- streaming ---
    def streaming_ready(self, plan):
        if isinstance(plan, Exception):
            self.streaming[0].set_text(str(plan))
            return
        self.streaming[0].set_text(
            f"Best for this PC: {stream.describe(plan)}. OBS opens with your screen, game sound and microphone ready. "
            f"Sign in to Twitch or YouTube inside OBS. Recordings go to {plan['videos']}.")

    def obs(self, record):
        if record and not ask(self, "Record the screen?", "OBS opens and starts recording your screen, sound and "
                              "microphone at once. Stop it in OBS."):
            return

        def done(result):
            if isinstance(result, Exception):
                message(self, "OBS", str(result), Gtk.MessageType.ERROR)
            else:
                self.close()
        in_background(lambda: stream.open_obs(record), done)

    # --- AI ---
    def tick(self):
        """Every 2 seconds while you use this window, every 10 behind another one."""
        self.ticks += 1
        if self.is_active() or self.ticks % 5 == 0:
            self.refresh()
        return True

    def refresh(self):
        def look():
            now = ai.glance()
            return (boost.state_file().exists(), ai.installed(), now, ai.last_lines(), ai.advice(self.cards),
                    ai.build_for(self.cards), ai.gpu_now() if now["active"] else "")

        def show(result):
            if isinstance(result, Exception) or not self.get_visible():
                return
            playing, ready, now, text, advice, build, gpu = result
            set_text(self.general[0], (
                "Your apps stay open, but games come first while Gaming Mode is on." if playing else
                "On now. Use any app. After you close your last app, Vortex also stops the helpers it left behind."))
            set_text(self.gaming[0], (
                "On until you switch to another mode." if vortex_mode.load()["mode"] in vortex_mode.KEEPS_GAMING else
                "On now. It ends by itself with the game." if playing else
                "Turns on by itself when a game starts, and off when it ends. To keep it on, press Switch mode."))
            if self.busy_with:
                return
            if now["active"]:
                words = ("Paused" if now["paused"] else "Training") + f" · {duration(now['seconds'])}" + (f" · {gpu}" if gpu else "")
                if now["paused"] and playing:
                    words += " · continues after your game"
            elif ready:
                words = (f"PyTorch {ready['version']} is ready and uses the "
                         f"{'graphics card' if ready['gpu'] else 'processor'}. Training pauses while you play a game.")
            else:
                name, load, disk = ai.BUILDS[build]
                words = (advice + " " if advice else "") + (
                    f"Train your own models with PyTorch, using the {name}. One download of about "
                    f"{load / 1000:.1f} GB from pytorch.org; it needs about {disk / 1000:.0f} GB on the disk.")
            set_text(self.ai[0], words)
            state = (bool(ready), now["active"], now["paused"])
            if state != self.shown:
                self.shown = state
                self.buttons(*state)
            self.write(text if ready or now["active"] else "")
        in_background(look, show)

    def buttons(self, ready, active, paused):
        row = self.ai[1]
        for old in row.get_children():
            old.destroy()
        if active:
            row.add(button("Continue" if paused else "Pause", lambda: self.run(ai.resume if paused else ai.pause)))
            row.add(button("Stop", self.stop, "danger"))
        elif ready:
            row.add(button("Train a program", self.choose, "suggested"))
            row.add(button("Test this PC", lambda: self.run(ai.train)))
            row.add(button("Remove PyTorch", self.remove))
        else:
            row.add(button("Set up", self.setup, "suggested"))
        row.show_all()

    def write(self, text):
        self.log_area.set_visible(bool(text))
        if text:
            self.log.show()
            buffer = self.log.get_buffer()
            if buffer.get_text(*buffer.get_bounds(), False) != text:
                buffer.set_text(text)
                area = self.log_area.get_vadjustment()          # after the new text has its height
                GLib.timeout_add(80, lambda: (area.set_value(area.get_upper()), False)[1])

    def run(self, work):
        def done(result):
            if isinstance(result, Exception):
                message(self, "That did not work", str(result), Gtk.MessageType.ERROR)
            self.refresh()
        in_background(work, done)

    def stop(self):
        if ask(self, "Stop the training?", "Work since the program last saved is lost."):
            self.run(ai.stop)

    def remove(self):
        if ask(self, "Remove PyTorch?", "Frees the disk space. Your own programs and models stay."):
            self.run(ai.remove)

    def choose(self):
        dialog = Gtk.FileChooserDialog(title="Choose a Python program", transient_for=self, action=Gtk.FileChooserAction.OPEN)
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Train", Gtk.ResponseType.OK)
        only = Gtk.FileFilter()
        only.set_name("Python programs")
        only.add_pattern("*.py")
        dialog.add_filter(only)
        path = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        if path and ask(self, "Start this training?", "The program can read and change your files. Only run programs "
                        "you trust."):
            self.run(lambda: ai.train(path))

    def setup(self):
        name, load, disk = ai.BUILDS[ai.build_for(ai.devices())]
        if shell.live():
            message(self, "Install Vortex OS first", "The USB stick has no room for PyTorch.")
            return
        if not ask(self, "Download PyTorch?", f"About {load / 1000:.1f} GB from pytorch.org, for the {name}. You can keep "
                   "using the PC. Keep this window open until it is done."):
            return
        for old in self.ai[1].get_children():
            old.destroy()
        lines = ["Starting…"]

        def work():
            self.busy_with = subprocess.Popen([sys.executable, ai.__file__, "setup"], stdin=subprocess.DEVNULL,
                                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            for line in self.busy_with.stdout:
                lines.append(line.rstrip())
                GLib.idle_add(lambda: (self.write("\n".join(lines[-60:])), False)[1])
            code = self.busy_with.wait()

            def done():
                self.busy_with, self.shown = None, None
                self.refresh()
                message(self, "AI training", "PyTorch is ready." if code == 0 else lines[-1],
                        Gtk.MessageType.INFO if code == 0 else Gtk.MessageType.ERROR)
                return False
            GLib.idle_add(done)
        self.ai[0].set_text("Downloading. This can take a while.")
        self.busy_with = True
        threading.Thread(target=work, daemon=True).start()
