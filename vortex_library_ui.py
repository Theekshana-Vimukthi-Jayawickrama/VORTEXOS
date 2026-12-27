#!/usr/bin/python3
"""The Games window: one place for Steam, Epic, GOG, Lutris and your own games.

Opened by "vortex-shell games [KEY [problem]]". It closes itself when a game
starts, so it uses no memory while you play. Logic lives in vortex_games.py.
"""
import collections
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

import vortex_exe  # noqa: E402
import vortex_games as core  # noqa: E402
import vortex_profiles as profiles  # noqa: E402
import vortex_shell as shell  # noqa: E402
from vortex_shell import ask, box, button, css, in_background, label, message, scroller, spawn  # noqa: E402

COVER = (150, 200)
FILTERS = (("all", "All"), ("steam", "Steam"), ("epic", "Epic"), ("gog", "GOG"), ("lutris", "Lutris"),
           ("own", "Added by you"), ("native", "Included"))
RUNNERS = [("auto", "Automatic"), ("proton", "Proton"), ("wine", "Built-in Wine")]
GRAPHICS = [("auto", "Automatic"), ("dxvk", "Vulkan (DXVK)"), ("wined3d", "OpenGL (older cards)")]
LIMITS = [(None, "No limit"), (30, "30 FPS"), (40, "40 FPS"), (60, "60 FPS"), (90, "90 FPS"),
          (120, "120 FPS"), (144, "144 FPS"), (165, "165 FPS")]
DESKTOPS = [(None, "Game decides"), ("640x480", "640 × 480"), ("800x600", "800 × 600"),
            ("1024x768", "1024 × 768"), ("1280x720", "1280 × 720"), ("1920x1080", "1920 × 1080")]


def picture(game, width, height):
    """Cover art, else the game's icon on a plain tile."""
    frame = css(Gtk.Box(halign=Gtk.Align.CENTER), "cover")
    frame.set_size_request(width, height)
    image = Gtk.Image()
    try:
        if game["cover"]:
            image.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(game["cover"], width, height, True))
        elif game["icon"].startswith("/"):
            size = min(width, height) // 2
            image.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_scale(game["icon"], size, size, True))
        else:
            image.set_from_icon_name(game["icon"] or "applications-games", Gtk.IconSize.DIALOG)
            image.set_pixel_size(min(width, height) // 2)
    except GLib.Error:
        image.set_from_icon_name("applications-games", Gtk.IconSize.DIALOG)
        image.set_pixel_size(min(width, height) // 2)
    frame.pack_start(image, True, True, 0)
    return frame


class Games(shell.Window):
    def __init__(self, app, key="", problem=""):
        super().__init__(app, "Games", 1010, 680)
        self.games, self.filter, self.key, self.problem = [], "all", key, problem
        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=120)
        self.add(self.stack)
        self.stack.add_named(self.grid_page(), "grid")
        self.detail = box(True, 14, margin=22)
        self.stack.add_named(scroller(self.detail), "detail")
        self.working = box(True, 12, margin=40)
        self.stack.add_named(self.working, "work")
        self.reload()

    def go(self, key, problem=""):
        """A game ended with a problem, or a program was opened, while this window is open."""
        if self.stack.get_visible_child_name() == "work":      # a download is running; do not disturb it
            return
        self.key, self.problem = key, problem
        self.reload()

    # --- all games ---
    def grid_page(self):
        page = box(True, 12, margin=20)
        head = box(False, 10)
        head.pack_start(label("Games", "title"), True, True, 0)
        self.search = Gtk.SearchEntry(placeholder_text="Search your games")
        self.search.connect("search-changed", lambda *_: self.fill())
        self.search.connect("activate", lambda *_: self.shown and self.open(self.shown[0]))
        head.add(self.search)
        head.add(button("Add a game", self.add_menu, "suggested"))
        page.add(head)
        self.hero = box(False, 18, "hero")
        page.add(self.hero)
        self.tabs = box(False, 6)
        page.add(self.tabs)
        self.flow = Gtk.FlowBox(selection_mode=Gtk.SelectionMode.NONE, homogeneous=True, min_children_per_line=3,
                                max_children_per_line=9, row_spacing=8, column_spacing=8, valign=Gtk.Align.START)
        self.empty = box(True, 10, "card")
        body = box(True, 14)
        body.add(self.flow)
        body.add(self.empty)
        page.pack_start(scroller(body), True, True, 0)
        stores = box(False, 8)
        stores.add(label("Stores", "head"))
        for title, item, argv in (("Steam", "steam", [core.STEAM]),
                                  ("Epic, GOG, Amazon (Heroic)", core.HEROIC, [core.FLATPAK, "run", core.HEROIC]),
                                  ("More (Lutris)", core.LUTRIS, [core.FLATPAK, "run", core.LUTRIS]),
                                  ("GOG (Minigalaxy)", "minigalaxy", ["/usr/games/minigalaxy"])):
            stores.add(button(title, lambda i=item, a=argv: self.store(i, a)))
        page.add(stores)
        return page

    def store(self, item, argv):
        if "." in item and shell.system.run([core.FLATPAK, "info", item])[0] != 0:
            if ask(self, "Not installed yet", "This store is free and comes from the Software window. Open it now?"):
                shell.shell("software")
            return
        spawn(argv)
        self.close()

    def reload(self):
        def done(result):
            if isinstance(result, Exception):
                message(self, "Games", str(result), Gtk.MessageType.ERROR)
                return
            self.games = result
            self.fill()
            if self.key.startswith("/"):            # a Windows program opened from Files
                path, self.key = self.key, ""
                known = next((g for g in self.games if g["source"] == "own" and g["path"] == path), None)
                self.open(known) if known else self.add_path(path)
            wanted = next((g for g in self.games if g["key"] == self.key), None)
            if wanted:
                self.open(wanted)
        in_background(core.games, done)

    def fill(self):
        for old in self.hero.get_children() + self.tabs.get_children() + self.flow.get_children() + self.empty.get_children():
            old.destroy()
        present = {g["source"] for g in self.games}
        for key, title in FILTERS:
            if key == "all" or key in present:
                item = button(title, lambda k=key: self.choose(k), *(["suggested"] if key == self.filter else []))
                self.tabs.add(item)
        self.shown = [g for g in self.games if self.filter in ("all", g["source"])
                      and shell.system.matches(self.search.get_text(), g["title"], core.SOURCE_NAMES[g["source"]])]
        last = next((g for g in self.games if g["played"].get("last") and not g["missing"]), None)
        if last:                                         # the list starts with the game played last
            self.hero.add(picture(last, 64, 84))
            words = box(True, 3)
            words.set_valign(Gtk.Align.CENTER)
            words.add(label("Continue playing", "dim"))
            words.add(label(last["title"], "title"))
            words.add(label(core.played_text(last["played"]), "dim"))
            self.hero.pack_start(words, True, True, 0)
            play = button("Play", lambda: (self.open(last), self.play()))
            play.set_valign(Gtk.Align.CENTER)
            self.hero.add(play)
        for game in self.shown[:400]:
            self.flow.add(self.tile(game))
        if not present - {"native"}:
            self.empty.add(label("Bring in your games", "head"))
            self.empty.add(label("Sign in to a store below, or press Add a game to use a game that is already on a "
                                 "drive or a setup file you own. Vortex finds what it needs.", "dim", wrap=True))
        self.stack.get_child_by_name("grid").show_all()
        self.hero.set_visible(bool(last) and not self.search.get_text())
        self.empty.set_visible(bool(self.empty.get_children()))

    def choose(self, key):
        self.filter = key
        self.fill()

    def tile(self, game):
        item = Gtk.Button()
        inner = box(True, 5)
        inner.add(picture(game, *COVER))
        title = label(game["title"], "head", x=0.5)
        title.set_ellipsize(Pango.EllipsizeMode.END)
        title.set_max_width_chars(17)
        inner.add(title)
        inner.add(label("Files not found" if game["missing"] else core.SOURCE_NAMES[game["source"]],
                        "warn" if game["missing"] else "dim", x=0.5))
        item.add(inner)
        item.set_tooltip_text(game["title"])
        item.connect("clicked", lambda *_: self.open(game))
        return css(item, "tile")

    # --- one game ---
    def open(self, game):
        for old in self.detail.get_children():
            old.destroy()
        self.game = game
        self.detail.add(button("Back", self.back, icon="go-previous"))
        self.detail.get_children()[0].set_halign(Gtk.Align.START)
        top = box(False, 22)
        top.add(picture(game, 180, 240))
        words = box(True, 8)
        words.add(label(game["title"], "title", wrap=True))
        words.add(label(core.SOURCE_NAMES[game["source"]] + " · " + core.played_text(game["played"]), "dim"))
        if core.facts_text(game["facts"]):
            words.add(label(core.facts_text(game["facts"]), "dim"))
        if game["size"]:
            words.add(label(f"{game['size'] / 1024**3:.1f} GB on disk", "dim"))
        if self.problem and game["key"] == self.key:
            words.add(label(self.problem if self.problem != "failed" else "The game closed right after starting. "
                            "Try Proton or another graphics setting below, or read the log.", "warn", wrap=True))
        for line in vortex_exe.advice(game["facts"]):
            words.add(label(line, "warn", wrap=True))
        actions = box(False, 8)
        self.play_button = button("Play", self.play, "suggested", icon="media-playback-start")
        self.play_button.set_sensitive(not game["missing"])
        actions.add(self.play_button)
        if core.update_command(game):
            actions.add(button("Updates", lambda: spawn(core.update_command(game))))
        folder = game["path"] if Path(game["path"]).is_dir() else str(Path(game["path"]).parent)
        if game["source"] != "native" and Path(folder).is_dir():
            actions.add(button("Open folder", lambda: spawn(["/usr/bin/pcmanfm", folder])))
        if core.log_path(game["key"]).is_file():
            actions.add(button("Log", lambda: spawn(["/usr/bin/mousepad", str(core.log_path(game["key"]))])))
        words.add(actions)
        top.pack_start(words, True, True, 0)
        self.detail.add(top)
        if game["source"] == "own":
            self.own_settings(game)
        elif game["source"] == "steam":
            self.detail.add(self.row("Settings", "Proton version and launch options are in Steam.", button(
                "Open", lambda: spawn([core.STEAM, f"steam://gameproperties/{game['app_id']}"]))))
            self.detail.add(self.row("Remove", "Steam asks before it deletes anything.", button(
                "Remove", lambda: spawn([core.STEAM, f"steam://uninstall/{game['app_id']}"]), "danger")))
        self.detail.show_all()
        self.stack.show_all()
        self.stack.set_visible_child_name("detail")
        self.play_button.grab_focus()

    def back(self):
        self.key = self.problem = ""
        self.stack.set_visible_child_name("grid")
        self.reload()

    @staticmethod
    def row(title, text, control):
        card = box(False, 14, "card")
        words = box(True, 2)
        words.add(label(title, "head"))
        words.add(label(text, "dim", wrap=True))
        card.pack_start(words, True, True, 0)
        control.set_valign(Gtk.Align.CENTER)
        card.add(control)
        return card

    def picker(self, name, choices, profile):
        item = Gtk.ComboBoxText()
        values = [value for value, _title in choices]
        for _value, title in choices:
            item.append_text(title)
        current = profile.settings[name]
        if current not in values:               # set by hand in the settings file: show it, keep it
            values.append(current)
            item.append_text(str(current))
        item.set_active(values.index(current))
        item.connect("changed", lambda c: profiles.save_settings(profile, {name: values[c.get_active()]}))
        return item

    def own_settings(self, game):
        try:
            profile = core.own_profile(game["app_id"])
        except ValueError as error:
            self.detail.add(label(str(error), "warn"))
            return
        if game["kind"] == "windows":
            self.detail.add(self.row("Runs with", "Automatic picks Proton when it is downloaded and your graphics card "
                                     "supports it, else the built-in Wine.", self.picker("runner", RUNNERS, profile)))
            self.detail.add(self.row("Graphics", "Change this only if the picture is wrong or the game does not start.",
                                     self.picker("renderer", GRAPHICS, profile)))
            self.detail.add(self.row("Fixed screen size", "Helps old games that show a black or tiny picture.",
                                     self.picker("virtual_desktop", DESKTOPS, profile)))
        self.detail.add(self.row("Frame limit", "A limit your PC can always hold feels smoother and runs cooler.",
                                 self.picker("fps_cap", LIMITS, profile)))
        overlay = Gtk.Switch(active=profile.settings["overlay"])
        overlay.connect("notify::active", lambda s, _p: profiles.save_settings(profile, {"overlay": s.get_active()}))
        self.detail.add(self.row("Show FPS and temperatures", "Appears on top of the game.", overlay))
        options = Gtk.Entry(text=shell.shlex_join(profile.settings["args"]), placeholder_text="none", width_chars=22)

        def save(*_):
            try:
                profiles.save_settings(profile, {"args": shell.shlex_split(options.get_text())})
                css(options).get_style_context().remove_class("warn")
            except ValueError:                  # an open quote while typing
                css(options, "warn")
        options.connect("changed", save)
        self.detail.add(self.row("Start options", "Extra words the game understands, like -windowed.", options))
        if game["kind"] == "windows":
            self.detail.add(self.row("Back up saves", "Puts this game's Windows user folder in a ZIP file in "
                                     "Documents.", button("Back up", lambda: self.backup(profile))))
        self.detail.add(self.row("Remove from library", "The game's files and saves stay on the drive.",
                                 button("Remove", lambda: self.remove(game), "danger")))

    def backup(self, profile):
        def work():
            import vortex
            done = []
            for name in ("proton/drive_c/users", "prefix/drive_c/users"):
                folder = profile.directory / name
                if folder.is_dir():
                    target = Path(GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or Path.home())
                    target.mkdir(exist_ok=True)
                    file = target / f"{profile.slug}-{name.split('/')[0]}-{time.strftime('%Y%m%d-%H%M%S')}.zip"
                    done.append(f"{file.name} ({vortex.backup(folder, file)} files)")
            if not done:
                raise ValueError("Play the game once first. There are no saves yet.")
            return "\n".join(done)
        in_background(work, lambda r: message(self, "Back up saves", str(r)))

    def remove(self, game):
        if ask(self, f"Remove {game['title']} from the library?", "Nothing is deleted from the drive."):
            core.remove_game(game["key"])
            self.back()

    # --- starting ---
    def play(self):
        game = self.game
        if game["source"] != "own" or game["kind"] == "linux":
            self.launch(game)
            return
        self.play_button.set_sensitive(False)

        def work():
            return core.capability_report(), core.proton_dir()

        def ready(result):
            self.play_button.set_sensitive(True)
            report, proton = (None, None) if isinstance(result, Exception) else result
            profile = core.own_profile(game["app_id"])
            runner, reason = core.runner_for(game["facts"], profile.settings, proton, core.has_vulkan(report))
            fresh = profile.settings["runner"] == "auto" and core.has_vulkan(report) and not proton \
                and not profile.prefix.joinpath("system.reg").is_file()
            if runner == "setup-proton" or fresh:
                if ask(self, "Download Proton?", (reason if runner == "setup-proton" else "Proton runs far more games "
                       "than the built-in Wine.") + f" It is about {core.PROTON_MB} MB, once for all games."):
                    self.run_work("Getting Proton", ["/usr/local/bin/vortex-play", "--setup-proton"], {},
                                  lambda: (self.open(game), self.play()))
                    return
                if runner == "setup-proton":
                    return
                runner = "wine"
            parts = core.missing_parts(game, runner)
            if parts and ask(self, "Add missing parts?", f"{game['title']} uses " + ", ".join(p["name"] for p in parts)
                             + ". They are downloaded from their makers, mostly Microsoft, whose licence terms apply. "
                             "Without them the game may not start."):
                verbs = [p["verb"] for p in parts]
                argv, env = core.parts_command(profile, verbs, runner, proton, game["facts"].get("steam_id", ""))
                self.run_work("Adding missing parts", argv, env, lambda: self.parts_done(game, verbs))
                return
            self.launch(game)
        in_background(work, ready)

    def parts_done(self, game, verbs):
        state = core.load_state()
        own = state["own"][game["app_id"]]
        own["parts"] = game["parts"] = sorted({*own.get("parts", []), *verbs})
        core.save_state(state)
        self.launch(game)

    def launch(self, game):
        done = subprocess.run(core.unit_command(game["key"]), capture_output=True, text=True)
        if done.returncode:
            busy = "already" in done.stderr
            message(self, "Already running" if busy else "Could not start", f"{game['title']} is still open."
                    if busy else done.stderr.strip()[-300:])
            return
        self.close()

    def run_work(self, title, argv, env, then, cwd=None):
        """Show a long step with its messages; go on when it worked."""
        for old in self.working.get_children():
            old.destroy()
        spinner, line = Gtk.Spinner(), label("Starting…", "dim", wrap=True, x=0.5)
        spinner.set_size_request(44, 44)
        for item in (spinner, label(title, "title", x=0.5), line,
                     label("This can take several minutes. Keep this window open.", "dim", x=0.5)):
            self.working.add(item)
        self.stopped, self.unit = False, f"vortex-work-{int(time.time())}"
        stop = button("Stop", lambda: self.stop_work(stop))
        stop.set_halign(Gtk.Align.CENTER)
        self.working.add(stop)
        self.working.show_all()
        spinner.start()
        self.stack.set_visible_child_name("work")
        self.set_deletable(False)

        def work():
            # A scope of its own: Stop also ends everything that an installer started.
            process = subprocess.Popen(["/usr/bin/systemd-run", "--user", "--scope", "--quiet", "--collect",
                                        f"--unit={self.unit}", "-p", "TimeoutStopSec=5", "--", *argv], env=dict(os.environ, **env), stdin=subprocess.DEVNULL, cwd=cwd,
                                       stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
            tail = collections.deque(maxlen=4)

            def read():
                for text in process.stdout:
                    text = re.sub(r"\x1b\[[0-9;]*m", "", text).strip()
                    if text:
                        tail.append(text)
                        GLib.idle_add(lambda t=text: (line.set_text(t[:160]), False)[1])
            reader = threading.Thread(target=read, daemon=True)
            reader.start()
            code = process.wait()       # not the end of its output: a web page it opened may stay open
            reader.join(2)
            return code, "\n".join(tail)

        def done(result):
            self.set_deletable(True)
            spinner.stop()
            code, tail = (1, str(result)) if isinstance(result, Exception) else result
            if self.stopped:
                self.stack.set_visible_child_name("grid")
            elif code:
                message(self, "That did not work", tail[-600:] or f"Code {code}", Gtk.MessageType.ERROR)
                self.stack.set_visible_child_name("grid")
            else:
                then()
        in_background(work, done)

    def stop_work(self, control):
        if ask(self, "Stop now?", "What is unfinished has to be started again."):
            self.stopped = True
            control.set_sensitive(False)
            in_background(lambda: subprocess.run(["/usr/bin/systemctl", "--user", "stop", self.unit + ".scope"]),
                          lambda _r: None)

    # --- adding ---
    def add_menu(self):
        dialog = Gtk.Dialog(title="Add a game", transient_for=self, modal=True)
        css(dialog, "vortex")
        area = box(True, 10, margin=18)
        for title, text, action in (
                ("Find games in a folder", "A game folder copied from another PC or drive.", self.add_folder),
                ("Run a setup file", "An offline installer you own, for example from GOG or a disc.", self.add_setup),
                ("Choose one program", "The game's own .exe, .sh or .AppImage file.", self.add_program)):
            area.add(self.row(title, text, button("Choose", lambda a=action: (dialog.destroy(), a()))))
        dialog.get_content_area().add(area)
        dialog.show_all()

    def choose_path(self, title, folder=False, patterns=()):
        kind = Gtk.FileChooserAction.SELECT_FOLDER if folder else Gtk.FileChooserAction.OPEN
        dialog = Gtk.FileChooserDialog(title=title, transient_for=self, action=kind)
        css(dialog, "vortex")
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Choose", Gtk.ResponseType.OK)
        if patterns:
            kinds = Gtk.FileFilter()
            kinds.set_name("Games")
            for pattern in patterns:
                kinds.add_pattern(pattern)
            dialog.add_filter(kinds)
        answer = dialog.get_filename() if dialog.run() == Gtk.ResponseType.OK else None
        dialog.destroy()
        return answer

    def add_folder(self):
        folder = self.choose_path("Choose the game's folder", folder=True)
        if folder:
            in_background(lambda: vortex_exe.candidates(folder), lambda r: self.pick(r, Path(folder).name))

    def add_program(self):
        path = self.choose_path("Choose the game", patterns=(
            "*.exe", "*.EXE", "*.sh", "*.AppImage", "*.appimage", "*.x86_64", "*.x86"))
        if path:
            self.add_path(path)

    def add_path(self, path):
        try:
            if path.lower().endswith(".msi"):
                self.install(path)
                return
            if path.lower().endswith(".exe") and vortex_exe.inspect(path)["installer"]:
                if ask(self, "Is this a setup file?", "It looks like an installer. Run it and add the game it "
                       "installs?"):
                    self.install(path)
                    return
        except (OSError, ValueError) as error:
            message(self, "Cannot add this file", str(error), Gtk.MessageType.ERROR)
            return
        name = Path(path).stem
        if re.fullmatch(r"(?i)(game|start|launcher|play|main|run|bin|win64|x64|.*shipping)", name):
            name = vortex_exe.game_root(path).name
        self.confirm(path, name)

    def pick(self, found, suggested):
        """Let the user confirm which program is the game."""
        if isinstance(found, Exception) or not found:
            message(self, "No game found", str(found) if isinstance(found, Exception) else
                    "There is no Windows game in this folder. For a Linux game use Choose one program.")
            return
        if len(found) == 1:
            self.confirm(found[0], suggested)
            return
        dialog = Gtk.Dialog(title="Which one is the game?", transient_for=self, modal=True)
        css(dialog, "vortex")
        area = box(True, 6, margin=18)
        area.add(label("Vortex found several programs. The first is the most likely.", "dim"))
        for path in found[:8]:
            item = button(Path(path).name, lambda p=path: (dialog.destroy(), self.confirm(p, suggested)))
            item.set_tooltip_text(path)
            area.add(item)
        dialog.get_content_area().add(area)
        dialog.show_all()

    def confirm(self, path, suggested):
        dialog = Gtk.Dialog(title="Add this game", transient_for=self, modal=True)
        css(dialog, "vortex")
        dialog.add_buttons("Cancel", Gtk.ResponseType.CANCEL, "Add", Gtk.ResponseType.OK)
        dialog.set_default_response(Gtk.ResponseType.OK)
        area = box(True, 10, margin=18)
        name = Gtk.Entry(text=re.sub(r"[_]+", " ", suggested).strip()[:100], activates_default=True, width_chars=36)
        area.add(label("Name", "head"))
        area.add(name)
        area.add(label(Path(path).name + " · Only add games you trust: Windows programs can read your files.", "dim",
                       wrap=True))
        dialog.get_content_area().add(area)
        dialog.show_all()
        answer, title = dialog.run(), name.get_text()
        dialog.destroy()
        if answer != Gtk.ResponseType.OK:
            return

        def done(result):
            if isinstance(result, Exception):
                message(self, "Cannot add this game", str(result), Gtk.MessageType.ERROR)
                return
            self.key = result
            self.reload()
        in_background(lambda: core.add_game(title, path), done)

    def add_setup(self):
        path = self.choose_path("Choose the setup file", patterns=("*.exe", "*.EXE", "*.msi", "*.MSI"))
        if path:
            self.install(path)

    def install(self, path):
        """Run an installer in a new private Windows folder, then find the game."""
        try:
            command = core.installer_command(path)
            title = re.sub(r"(?i)(^|[ _.-])(setup|install(er)?|x64|x86|win(32|64)?|v?\d+(\.\d+)+.*|\(.*\))(?=$|[ _.-])",
                           " ", Path(path).stem)
            title = re.sub(r"[ _.-]+", " ", title).strip().title() or "New game"
            profile = profiles.ensure_profile(core.data_dir(), title)
        except (OSError, ValueError) as error:
            message(self, "Cannot run this file", str(error), Gtk.MessageType.ERROR)
            return
        if not ask(self, f"Install {profile.title}?", "The installer opens next. Keep the suggested folder, and "
                   "close the game if it starts by itself. Only run installers you trust."):
            return
        # The game stays in the Windows folder it is installed in, so choose what this PC can run.
        proton = core.proton_dir() if core.has_vulkan(core.capability_report()) else None
        if proton:
            home, env = profile.directory / "proton", core.proton_env(profile.directory / "proton", "", proton)
            home.mkdir(mode=0o700, exist_ok=True)
            argv = [core.UMU, *command]
        else:
            home, env = profile.prefix, {"WINEPREFIX": str(profile.prefix), "WINEDEBUG": "-all"}
            argv = ["/bin/sh", "-c", 'wine "$@"; code=$?; wineserver -w; exit $code', "sh", *command]
        profiles.save_settings(profile, {"runner": "proton" if proton else "wine"})

        def found():
            self.stack.set_visible_child_name("grid")
            drive, games = home / "drive_c", []
            folders = sorted(drive.iterdir()) if drive.is_dir() else []
            # "Install for me only" ends up in the Windows user folder.
            for name in folders + sorted(drive.glob("users/*/AppData/Local/Programs")):
                if name.is_dir() and name.name.lower() not in ("windows", "users", "programdata"):
                    games += [p for p in vortex_exe.candidates(name) if not re.search(
                        r"/(Internet Explorer|Windows [^/]+|Common Files)/", p)]
            root = vortex_exe.game_root(games[0]).name if games else ""
            self.pick(games, profile.title if root.lower().startswith("program files") else root or profile.title)
        self.run_work(f"Installing {profile.title}", argv, env, found, cwd=str(Path(path).parent))


if __name__ == "__main__":
    print(json.dumps(core.games(), indent=1), file=sys.stdout)
