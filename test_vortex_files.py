"""Unit tests and GTK 4 UI smoke tests for Vortex Files."""
from collections import namedtuple
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
import unittest
import xml.etree.ElementTree as ET

import vortex_files
from vortex_files import drives, fsops, icons, places, recents, storage, style, tags, trash

FakeStatVFS = namedtuple("FakeStatVFS", "f_frsize f_bsize f_blocks f_bfree f_bavail")

SAMPLE_MOUNTINFO = r"""29 1 259:2 / / rw,relatime - btrfs /dev/nvme0n1p2 rw,ssd,subvol=/@
30 29 259:2 /@home /home rw,relatime - btrfs /dev/nvme0n1p2 rw,ssd,subvol=/@home
31 29 259:1 / /boot/efi rw,relatime - vfat /dev/nvme0n1p1 rw
32 29 0:26 / /proc rw,nosuid - proc proc rw
45 29 8:17 / /media/vortex/GAMES\040SSD rw,relatime - ext4 /dev/sdb1 rw
46 29 8:33 / /media/vortex/USB_STICK rw,relatime - exfat /dev/sdc1 rw
"""


class ArchitectureAndIdentity(unittest.TestCase):
    def test_core_modules_do_not_require_gtk(self):
        for mod_name in ("places", "fsops", "drives", "recents", "tags", "trash", "storage", "icons", "style"):
            mod = getattr(vortex_files, mod_name)
            self.assertNotIn("gi.repository", Path(mod.__file__).read_text(encoding="utf-8"))

    def test_no_gtk_application_portal_leak_and_no_permanent_delete(self):
        pkg_dir = Path(vortex_files.__file__).parent
        for path in pkg_dir.glob("*.py"):
            code = path.read_text(encoding="utf-8")
            self.assertNotIn("Gtk.Application(", code, path.name)
            self.assertNotIn("Gtk.ApplicationWindow", code, path.name)
            self.assertNotIn("shutil.rmtree", code, path.name)
        for safe_name in ("fsops.py", "ui.py"):
            code = (pkg_dir / safe_name).read_text(encoding="utf-8")
            self.assertNotIn("os.remove(", code)
            self.assertNotIn("os.unlink(", code)
            self.assertNotIn(".unlink(", code)

    def test_all_svgs_are_valid_xml_with_vortex_identity(self):
        samples = [icons.logo_svg(64), icons.play_badge_svg(28)]
        for color in places.COLORS:
            samples.append(icons.folder_svg(color, "games", 64))
        for glyph in icons.GLYPHS:
            samples.append(icons.glyph_svg(glyph, "red", 16))
        for kind in ("system", "home", "disk", "usb", "optical", "network"):
            samples.append(icons.drive_svg(kind, 64))
        for kind in icons.KIND_COLORS:
            samples.append(icons.file_svg(kind, 64))
        for tag_name in tags.TAGS:
            samples.append(icons.tag_dot_svg(tag_name, 12))
        for svg in samples:
            root = ET.fromstring(svg)
            self.assertTrue(root.tag.endswith("svg"))
            lowered = svg.lower()
            for forbidden in ("apple", "microsoft", "windows logo", "finder.png"):
                self.assertNotIn(forbidden, lowered)
        # System drive carries the 3-arm Vortex spiral mark
        self.assertIn("rotate(120 32 32)", icons.drive_svg("system", 64))
        self.assertIn("rotate(240 32 32)", icons.logo_svg(64))

    def test_red_glass_contrast_stays_readable(self):
        for fore in (style.TEXT, style.DIM, style.ACCENT, style.GOOD, style.WARN):
            self.assertGreaterEqual(style.contrast_ratio(fore, "#12090C"), 4.5, fore)
            self.assertGreaterEqual(style.contrast_ratio(fore, "#241116"), 4.5, fore)


class PlacesAndConfig(unittest.TestCase):
    def test_user_dirs_and_sidebar_sections(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            xdg = 'XDG_DOCUMENTS_DIR="$HOME/Docs"\nXDG_MUSIC_DIR="$HOME"\n'
            dirs = places.user_dirs(home, text=xdg)
            self.assertEqual(dirs["DOCUMENTS"], home / "Docs")
            # Disabled folder ($HOME) falls back cleanly to ~/Music
            self.assertEqual(dirs["MUSIC"], home / "Music")

            favs = [p.name for p in places.favorites(home, dirs)]
            self.assertEqual(favs, ["Recents", "Desktop", "Downloads", "Documents",
                                    "Pictures", "Music", "Videos", "Games"])
            libs = [p.name for p in places.libraries(home, None, dirs)]
            self.assertEqual(libs, ["AI Models", "Captures", "Streaming"])
            locs = [p.name for p in places.locations()]
            self.assertIn("This PC", locs)
            self.assertIn("Network", locs)

    def test_cloud_never_fakes_entries(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            self.assertEqual(places.cloud(home, mounts=()), [])
            (home / "Nextcloud").mkdir()
            found = places.cloud(home, mounts=["/run/user/1000/gvfs/google-drive: host=gmail.com,user=savi"])
            names = [p.name for p in found]
            self.assertIn("Nextcloud", names)
            self.assertTrue(any(n.startswith("Drive (savi)") for n in names))

    def test_config_roundtrip_and_sanitization(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            places.save_config(home, {"view": "columns", "preview": True, "chrome": "traffic", "show_hidden": True})
            cfg = places.load_config(home)
            self.assertEqual(cfg["view"], "columns")
            self.assertTrue(cfg["preview"])
            self.assertEqual(cfg["chrome"], "traffic")
            # Corrupt values sanitize to safe defaults
            places.config_path(home).write_text('{"view": "bogus", "chrome": "invalid"}', encoding="utf-8")
            clean = places.load_config(home)
            self.assertEqual(clean["view"], "icons")
            self.assertEqual(clean["chrome"], "both")


class FilesystemAndNavigation(unittest.TestCase):
    def test_history_breadcrumbs_and_parent(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            docs = home / "Documents" / "Specs"
            docs.mkdir(parents=True)

            hist = fsops.History(places.THIS_PC)
            self.assertFalse(hist.can_back)
            hist.visit(str(home / "Documents"))
            hist.visit(str(docs))
            self.assertTrue(hist.can_back)
            self.assertEqual(hist.back(), str(home / "Documents"))
            self.assertTrue(hist.can_forward)
            self.assertEqual(hist.forward(), str(docs))

            crumbs = fsops.breadcrumbs(str(docs), home)
            self.assertEqual([c[0] for c in crumbs], ["This PC", "Home", "Documents", "Specs"])
            self.assertEqual(fsops.parent(places.RECENTS, home), places.THIS_PC)
            self.assertIsNone(fsops.parent(places.THIS_PC, home))

    def test_create_rename_paste_sort_and_search(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            f1 = Path(fsops.new_folder(root, "Projects"))
            f2 = Path(fsops.new_folder(root, "Projects"))
            self.assertEqual(f1.name, "Projects")
            self.assertEqual(f2.name, "Projects (2)")

            txt = Path(fsops.new_text_file(root, "readme.txt"))
            txt.write_text("Vortex red glass", encoding="utf-8")
            (root / ".hidden").write_text("secret", encoding="utf-8")

            visible = fsops.list_dir(root, show_hidden=False)
            self.assertEqual({e.name for e in visible}, {"Projects", "Projects (2)", "readme.txt"})
            all_items = fsops.list_dir(root, show_hidden=True)
            self.assertIn(".hidden", {e.name for e in all_items})

            ordered = fsops.sort_entries(visible, key="size", reverse=True, folders_first=True)
            self.assertTrue(ordered[0].is_dir)
            self.assertEqual(ordered[-1].name, "readme.txt")

            renamed = fsops.rename(txt, "notes.txt")
            self.assertTrue(Path(renamed).is_file())
            with self.assertRaises(ValueError):
                fsops.rename(renamed, "bad/name")

            # Copy into Projects, then duplicate in same folder without overwriting
            copied = fsops.paste([renamed], f1, mode="copy")
            self.assertTrue(Path(copied[0][1]).is_file())
            dup = fsops.paste([copied[0][1]], f1, mode="copy")
            self.assertTrue(dup[0][1].endswith("notes (2).txt"))

            # Cannot copy a folder into itself
            sub = Path(fsops.new_folder(f1, "child"))
            with self.assertRaises(ValueError):
                fsops.paste([f1], sub, mode="copy")

            hits = fsops.search(root, "NOTES")
            self.assertEqual(len(hits), 3)
            self.assertEqual(fsops.read_text_preview(renamed), "Vortex red glass")


class DrivesRecentsTagsAndTrash(unittest.TestCase):
    def test_mountinfo_real_linux_volumes_no_drive_letters(self):
        mounts = drives.parse_mountinfo(SAMPLE_MOUNTINFO)
        stats = {
            "/": FakeStatVFS(4096, 4096, 50_000_000, 30_000_000, 28_000_000),
            "/media/vortex/GAMES SSD": FakeStatVFS(4096, 4096, 100_000_000, 20_000_000, 18_000_000),
            "/media/vortex/USB_STICK": FakeStatVFS(4096, 4096, 8_000_000, 400_000, 300_000),
        }
        vols = drives.volumes(
            mounts=mounts,
            statvfs=lambda p: stats[p],
            label_map={},
            removable=lambda src: src.endswith("sdc1"),
            home="/home/vortex",
        )
        # Btrfs / and /home share /dev/nvme0n1p2 -> deduplicated into 1 system drive; /boot/efi & /proc hidden
        self.assertEqual([v.kind for v in vols], ["system", "usb", "usb"])
        self.assertEqual(vols[0].name, "Vortex system")
        self.assertEqual(vols[1].name, "GAMES SSD")
        self.assertTrue(vols[2].nearly_full)
        for v in vols:
            self.assertNotRegex(v.name, r"^[A-Z]:")

    def test_recents_tags_and_safe_trash_restore(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            docs = home / "Documents"
            docs.mkdir()
            target = docs / "report.md"
            target.write_text("# Build report", encoding="utf-8")

            recents.add_recent_xbel(home, target, now=1_760_000_000)
            found = recents.recent_files(home)
            self.assertEqual([e.name for e in found], ["report.md"])

            store = tags.TagStore.for_home(home)
            self.assertTrue(store.toggle(target, "Red"))
            self.assertTrue(store.toggle(target, "Blue"))
            self.assertEqual(store.get(target), ["Red", "Blue"])
            self.assertEqual(store.tagged("Red"), [str(target)])

            # Rename updates tag path
            moved = fsops.rename(target, "final-report.md")
            store.moved(target, moved)
            self.assertEqual(store.get(moved), ["Red", "Blue"])

            # Move to Trash preserves file inside Trash/files + writes .trashinfo, then restores cleanly
            item = trash.move_to_trash(moved, home=home, data_home=home / ".local/share")
            self.assertFalse(Path(moved).exists())
            self.assertTrue(Path(item.trashed).is_file())

            trashed_list = trash.list_trash(home=home, data_home=home / ".local/share")
            self.assertEqual(len(trashed_list), 1)
            self.assertEqual(Path(trashed_list[0].original).name, "final-report.md")

            # Put a conflicting file at the original path: restore must NOT overwrite it
            Path(moved).write_text("newer", encoding="utf-8")
            restored = trash.restore(trashed_list[0])
            self.assertTrue(restored.endswith("final-report (2).md"))
            self.assertEqual(Path(restored).read_text(encoding="utf-8"), "# Build report")
            self.assertEqual(Path(moved).read_text(encoding="utf-8"), "newer")


class StorageMeasurement(unittest.TestCase):
    def test_storage_categories_obs_captures_games_and_honest_notes(self):
        with TemporaryDirectory() as td:
            home = Path(td)
            sys_usr = home / "_fake_usr"
            for folder in (
                sys_usr,
                home / ".local/share/vortex/ai",
                home / "Games/Neverball",
                home / "Games/OpenTTD",
                home / "Videos",
                home / "Pictures",
                home / "Documents",
            ):
                folder.mkdir(parents=True, exist_ok=True)

            (sys_usr / "lib.so").write_bytes(b"s" * 40_000)
            (home / ".local/share/vortex/ai/model.bin").write_bytes(b"a" * 60_000)
            (home / "Games/Neverball/data.pak").write_bytes(b"g" * 50_000)
            (home / "Games/OpenTTD/baseset.tar").write_bytes(b"t" * 20_000)
            # OBS timestamped capture inside Videos -> counted as Streaming captures
            (home / "Videos/2026-12-30 18-40-02.mkv").write_bytes(b"c" * 30_000)
            (home / "Videos/trailer.mp4").write_bytes(b"m" * 25_000)
            (home / "Documents/spec.pdf").write_bytes(b"d" * 15_000)
            (home / "loose.txt").write_bytes(b"l" * 4_000)

            roots = storage.plan(
                home,
                games=storage.game_dirs(home, library=lambda _h: []),
                system_roots=(str(sys_usr),),
            )
            sizes, unreadable = storage.measure_roots(roots)
            self.assertEqual(unreadable, [])
            self.assertGreater(sizes[("ai", None)], 0)
            self.assertGreater(sizes[("games", "Neverball")], sizes[("games", "OpenTTD")])
            self.assertGreater(sizes[("captures", None)], 0)
            self.assertGreater(sizes[("media", None)], 0)
            self.assertGreater(sizes[("documents", None)], 0)
            self.assertGreater(sizes[("other", "loose")], 0)

            vol = {
                "name": "Vortex system",
                "point": "/",
                "kind": "system",
                "fstype": "btrfs",
                "total": 1_000_000,
                "used": 450_000,
                "free": 550_000,
            }
            rep = storage.build_report(vol, sizes, unreadable=["/root"], measured_at=time.time())
            by_key = {r["key"]: r for r in rep["rows"]}
            self.assertEqual(
                list(by_key),
                ["system", "snapshots", "ai", "games", "captures", "media", "documents", "other", "free"],
            )
            # Btrfs snapshots say Not measured honestly rather than faking a number
            self.assertIsNone(by_key["snapshots"]["size"])
            self.assertIn("not measured", by_key["snapshots"]["note"].lower())
            # Games lists individual titles sorted by size
            self.assertEqual([c["name"] for c in by_key["games"]["children"]], ["Neverball", "OpenTTD"])
            # Unreadable folder explained honestly in Everything else
            self.assertIn("couldn't be read", by_key["other"]["note"])

            segs = storage.segments(rep)
            self.assertGreaterEqual(len(segs), 3)
            self.assertLessEqual(sum(f for _, _, f in segs), 1.0001)

            storage.save_cache(home, rep)
            cached = storage.load_cache(home, "/")
            self.assertEqual(cached["volume"]["name"], "Vortex system")
            self.assertTrue(storage.updated_text(rep["measured_at"]).startswith("Updated "))


def _can_run_gtk4_display():
    if not vortex_files.gtk_available():
        return False
    import gi
    gi.require_version("Gtk", "4.0")
    from gi.repository import Gtk
    return bool(Gtk.init_check())


@unittest.skipUnless(_can_run_gtk4_display(), "GTK 4 display not available")
class Gtk4UISmoke(unittest.TestCase):
    def _pump(self):
        from gi.repository import GLib
        ctx = GLib.MainContext.default()
        while ctx.pending():
            ctx.iteration(False)

    def test_files_window_views_navigation_confirm_trash_and_storage_page(self):
        from vortex_files import storage_ui, ui

        with TemporaryDirectory() as td:
            home = Path(td)
            for name in ("Desktop", "Downloads", "Documents", "Pictures", "Music", "Videos", "Games"):
                (home / name).mkdir()
            doc = home / "Documents/guide.txt"
            doc.write_text("Welcome to Vortex Files", encoding="utf-8")
            (home / "Documents/Subfolder").mkdir()
            (home / "Games/Neverball").mkdir()
            (home / "Games/Neverball/level.sol").write_bytes(b"x" * 8192)

            fake_vol = drives.Volume("Vortex system", "/", "/dev/nvme0n1p2", "btrfs",
                                     128_000_000_000, 84_000_000_000, 44_000_000_000, "system")
            win = ui.FilesWindow(home=home, volumes_fn=lambda: [fake_vol])
            win.present()
            self._pump()

            # Default home pane is This PC with 3 seeded tabs (This PC, Documents, Games)
            self.assertEqual(win.location, places.THIS_PC)
            self.assertEqual(len(win.tabs), 3)

            # Navigate to Documents, switch through Icon, List, Column views & Preview pane
            win.navigate(str(home / "Documents"))
            self._pump()
            self.assertEqual({e.name for e in win.current_entries}, {"Subfolder", "guide.txt"})

            for mode in ("list", "columns", "icons"):
                win.set_view(mode)
                self._pump()
                self.assertEqual(win.config["view"], mode)

            win.select_paths([str(doc)])
            win.toggle_preview()
            self._pump()
            self.assertTrue(win.preview_box.get_visible())

            # Tagging and filtering by tag
            win.toggle_tag_on_selected("Red")
            win.navigate(places.TAG_PREFIX + "Red")
            self._pump()
            self.assertEqual([e.name for e in win.current_entries], ["guide.txt"])

            # Back returns to Documents; Delete/Trash opens confirmation dialog first (never deletes immediately)
            win.go_back()
            win.select_paths([str(doc)])
            dlg = win.request_trash_selected()
            self._pump()
            self.assertIsNotNone(dlg)
            self.assertTrue(doc.exists(), "File must still exist before user confirms Trash dialog")

            dlg.confirm_button.emit("clicked")
            self._pump()
            self.assertFalse(doc.exists())

            # Visit Trash in sidebar and restore the trashed file
            win.navigate(places.TRASH)
            self._pump()
            self.assertEqual(len(win.trash_items), 1)
            win.select_paths([win.trash_items[0].trashed])
            win.restore_selected_trash()
            self._pump()
            self.assertTrue(doc.exists())

            # Open linked Storage page synchronously and verify all 9 Vortex category rows
            st_win = storage_ui.StorageWindow(
                volume=fake_vol,
                volumes=[fake_vol],
                home=home,
                mounts=[],
                synchronous=True,
                system_roots=(),
            )
            st_win.present()
            self._pump()
            self.assertIsNotNone(st_win.report)
            row_names = [r["name"] for r in st_win.report["rows"]]
            self.assertEqual(
                row_names,
                ["Vortex system", "Snapshots", "AI models", "Games", "Streaming captures",
                 "Media", "Documents", "Everything else", "Free space"],
            )

            st_win.close()
            win.close()
            self._pump()


if __name__ == "__main__":
    unittest.main()
