#!/usr/bin/python3
"""The Backup window. Opened by "vortex-shell backup". The copying itself is in vortex_backup.py."""
import os
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import gi
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import vortex_backup as backup  # noqa: E402
import vortex_shell as shell  # noqa: E402
import vortex_system as system  # noqa: E402
from vortex_shell import ask, box, button, in_background, label, message, scroller, set_text  # noqa: E402


def size(value):
    return GLib.format_size(value)


class Backup(shell.Window):
    def __init__(self, app):
        super().__init__(app, "Backup", 720, 560)
        self.settings, self.found, self.folder = system.load_settings(), [], None
        self.process, self.stopped = None, False
        root = box(True, 12, margin=24)
        root.add(label("Backup", "title"))
        root.add(label("Copies your documents, pictures, downloads and other files to a USB drive. What you change or delete "
                       "later stays on the drive too, in the folder “older”.", "dim", wrap=True))
        self.body = box(True, 12)
        card = box(True, 10, "card")
        row = box(False, 8)
        row.pack_start(label("Where", "head"), True, True, 0)
        row.add(button("Look again", self.look))
        row.add(button("Other folder…", self.pick))
        card.add(row)
        self.where = Gtk.ComboBoxText()
        self.where.get_accessible().set_name("Backup drive")
        self.where.connect("changed", lambda *_: self.chosen())
        card.add(self.where)
        self.state = label("", "dim", wrap=True)
        card.add(self.state)
        self.body.add(card)
        card = box(False, 14, "card")
        words = box(True, 3)
        words.add(label("Also copy app settings and saved games", "head"))
        words.add(label("They lie in hidden folders and include the browser's logins, so keep the drive in a safe place. "
                        "Installed games are never copied: they can be downloaded again.", "dim", wrap=True))
        card.pack_start(words, True, True, 0)
        self.all = Gtk.Switch(active=self.settings["backup_settings"], valign=Gtk.Align.CENTER)
        self.all.get_accessible().set_name("Also copy app settings and saved games")
        self.all.connect("notify::active", lambda w, _p: system.save_settings({"backup_settings": w.get_active()}))
        card.add(self.all)
        self.body.add(card)
        row = box(False, 8)
        self.start = button("Back up now", self.back_up, "suggested")
        self.back = button("Bring files back", self.restore)
        self.out = button("Remove drive safely", self.eject)
        for item in (self.start, self.back, self.out):
            row.add(item)
        self.body.add(row)
        root.add(self.body)
        self.run_area = box(True, 8, "card")
        self.now = label("", wrap=True)
        self.bar = Gtk.ProgressBar()
        self.run_area.add(self.now)
        self.run_area.add(self.bar)
        self.run_area.add(button("Stop", self.stop))
        self.run_area.show_all()
        self.run_area.hide()
        self.run_area.set_no_show_all(True)
        root.add(self.run_area)
        self.add(scroller(root))
        self.connect("delete-event", self.closing)
        self.look()

    # --- choosing a place
    def look(self):
        in_background(lambda: backup.drives(system.run), self.list)

    def list(self, found):
        before = self.where.get_active_id()
        self.found = found if isinstance(found, list) else []
        self.where.remove_all()
        for drive in self.found:
            self.where.append(drive["path"], f"{drive['name']} · {size(drive['size'])}")
        if self.folder:
            self.where.append("folder", str(self.folder))
        if not (before and self.where.set_active_id(before)):         # stay on the drive that was chosen
            self.where.set_active(0)
        self.chosen()

    def pick(self):
        chooser = Gtk.FileChooserNative.new("Where should the backup go?", self, Gtk.FileChooserAction.SELECT_FOLDER, "Use", "Cancel")
        if chooser.run() == Gtk.ResponseType.ACCEPT:
            self.folder = Path(chooser.get_filename())
            self.list(self.found)
            self.where.set_active_id("folder")

    def drive(self):
        return next((d for d in self.found if d["path"] == self.where.get_active_id()), None)

    def chosen(self):
        drive, ready = self.drive(), self.where.get_active_id() is not None
        for item in (self.start, self.back):
            item.set_sensitive(ready)
        self.out.set_sensitive(bool(drive and drive["mount"]))
        if not ready:
            set_text(self.state, "Connect a USB drive, then press “Look again”. Nothing on the drive is erased.")
            return
        top = Path(drive["mount"]) if drive and drive["mount"] else None if drive else self.folder
        if top is None:
            set_text(self.state, "Vortex opens this drive when you start.")
            return
        last = backup.info(top)
        room = os.statvfs(top)
        text = f"{size(room.f_bavail * room.f_frsize)} free. "
        set_text(self.state, text + (time.strftime("Last backup: %d %B %Y, %H:%M", time.localtime(last["time"])) if last
                                     else "No finished backup of yours here yet."))

    def open(self):
        """Background part: (folder, is it a Linux file system)."""
        drive = self.drive()
        top = backup.check_place(backup.mount(drive, system.run) if drive else self.folder)
        return top, backup.file_system(top, system.run) in backup.UNIX

    # --- the two jobs
    def back_up(self):
        everything = self.all.get_active()

        def prepare():
            top, unix = self.open()
            last = backup.info(top)
            other = bool(last) and last.get("id") != backup.own_id()
            (backup.place(top) / "files").mkdir(parents=True, exist_ok=True)
            command = backup.backup_command(top, everything, unix)
            room = os.statvfs(top)
            return top, command, other, backup.need(command, system.run), room.f_bavail * room.f_frsize

        def ready(result):
            if self.failed(result):
                return
            top, command, other, bytes_needed, free = result
            if other and not ask(self, "This backup is from another installation",
                                 "If you want those files on this PC, press No and then “Bring files back” first. If you go on, files "
                                 "that are not on this PC move to the folder “older” on the drive."):
                self.idle()
                return
            if bytes_needed > free - 50_000_000:
                self.idle()
                message(self, "Not enough space", f"{size(bytes_needed)} are needed, {size(free)} are free on the drive. Nothing was copied.")
                return
            self.copy(command, top, lambda: backup.finish(top), "Backup finished", "Your files are on the drive. "
                      "Press “Remove drive safely” before you unplug it.")
        self.busy("Looking for what is new…")
        in_background(prepare, ready)

    def restore(self):
        def prepare():
            top, unix = self.open()
            if not (backup.place(top) / "files").is_dir():
                raise backup.BackupError(f"There is no backup for the user “{Path.home().name}” in this place.")
            command = backup.restore_command(top, unix)
            room = os.statvfs(Path.home())
            return command, backup.need(command, system.run), room.f_bavail * room.f_frsize

        def ready(result):
            if self.failed(result):
                return
            command, bytes_needed, free = result
            if bytes_needed > free - 500_000_000:
                self.idle()
                message(self, "Not enough space", f"{size(bytes_needed)} are needed, {size(free)} are free on this PC. Nothing was copied.")
            elif not bytes_needed:
                self.idle()
                message(self, "Nothing is missing", "Every file of the backup is on this PC.")
            elif ask(self, f"Bring back {size(bytes_needed)}?", "Only files that are missing on this PC are copied. Files you "
                     "have now stay as they are. Close other apps first."):
                self.copy(command, Path.home(), lambda: None, "Files are back", "Everything that was missing was copied.")
            else:
                self.idle()
        self.busy("Looking for what is missing…")
        in_background(prepare, ready)

    def failed(self, result):
        if not isinstance(result, Exception):
            return False
        self.idle()
        message(self, "That did not work", str(result), Gtk.MessageType.ERROR)
        return True

    def busy(self, text):
        self.body.set_sensitive(False)
        self.stopped = False
        set_text(self.now, text)
        self.bar.set_fraction(0)
        self.run_area.show()

    def idle(self):
        self.process = None
        self.body.set_sensitive(True)
        self.run_area.hide()
        self.look()

    def copy(self, command, top, finish, title, text):
        errors = []

        def show(done):
            self.bar.set_fraction(done / 100)
            set_text(self.now, f"Copying… {done}%")
            return False

        def work():
            if self.stopped:
                return -1
            # Errors go to their own file: in one stream they would land in the middle of a progress line.
            with tempfile.TemporaryFile("w+", encoding="utf-8", errors="replace") as problems:
                self.process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=problems, text=True,
                                                errors="replace", start_new_session=True, env={**os.environ, "LC_ALL": "C.UTF-8"})
                last = None
                for line in self.process.stdout:
                    done = backup.percent(line)
                    if done is not None and done != last:
                        last = done
                        GLib.idle_add(show, done)
                code = self.process.wait()
                problems.seek(0)
                errors.extend(problems.read().splitlines())
            if code in (0, 23, 24) and not self.stopped:
                GLib.idle_add(set_text, self.now, "Writing the last files to the drive…")
                backup.flush(top)
                finish()
                backup.flush(top)
            return code

        def done(code):
            if self.failed(code):
                return
            problem = None if self.stopped else backup.result(code, errors)
            self.idle()
            if self.stopped:
                message(self, "Stopped", "What was already copied stays. The next run goes on from there.")
            elif problem:
                message(self, "Not everything was copied", problem, Gtk.MessageType.WARNING)
            else:
                message(self, title, text)
        in_background(work, done)

    def stop(self):
        self.stopped = True
        if self.process and self.process.poll() is None:
            os.killpg(self.process.pid, signal.SIGTERM)

    def closing(self, *_):
        if self.run_area.get_visible():
            message(self, "Still copying", "Press Stop first, or wait until it is finished.")
            return True
        return False

    def eject(self):
        drive = self.drive()
        self.busy("Closing the drive…")

        def done(result):
            self.idle()
            message(self, *(("You can unplug it now", "Everything is written.") if result is True else
                            ("The drive is still in use", "Close the files and windows that use it and try again.")))
        in_background(lambda: backup.eject(drive, system.run), done)
