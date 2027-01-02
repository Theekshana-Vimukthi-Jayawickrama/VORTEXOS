"""GTK 4 Storage page (Settings > Storage, linked from Vortex Files drive cards).

Displays real statvfs + du-style measurements cached with an "Updated HH:MM"
timestamp, a proportional segmented colour bar, expandable category rows
(including per-title Games and Everything else breakdown), and honest notes
whenever folders or Btrfs snapshots cannot be measured directly.
"""
import math
import os
from pathlib import Path
import subprocess
from threading import Thread

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import GLib, Gtk, Pango  # noqa: E402

from . import drives, fsops, icons, places, storage, style  # noqa: E402
from .ui import add_classes, clear_box, glyph_icon, install_css, make_label, register_window, svg_image  # noqa: E402

SETTINGS_SECTIONS = (
    ("network", "Network", "network", "blue"),
    ("general", "General", "vortex", "red"),
    ("storage", "Storage", "drive", "red"),
    ("accessibility", "Accessibility", "info", "teal"),
    ("appearance", "Appearance", "picture", "pink"),
    ("desktop", "Desktop & Dock", "desktop", "purple"),
    ("displays", "Displays", "desktop", "blue"),
    ("wallpaper", "Wallpaper", "picture", "orange"),
    ("notifications", "Notifications", "clock", "red"),
    ("sound", "Sound", "music", "pink"),
    ("focus", "Focus", "clock", "purple"),
    ("privacy", "Privacy & Security", "info", "green"),
    ("apps", "Apps", "program", "teal"),
    ("keyboard", "Keyboard", "code", "gray"),
    ("mouse", "Mouse", "games", "gray"),
)

SHELL_PAGE_MAP = {
    "network": "network",
    "general": "system",
    "appearance": "look",
    "displays": "display",
    "sound": "sound",
}


def _hex_rgb(color):
    color = color.lstrip("#")
    if len(color) != 6:
        return (0.8, 0.2, 0.3)
    return tuple(int(color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2.0, h / 2.0))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


class StorageWindow(Gtk.Window):
    """Vortex Settings > Storage breakdown window."""

    def __init__(self, volume=None, volumes=None, home=None, mounts=None, loop=None,
                 on_open_folder=None, synchronous=False, system_roots=storage.SYSTEM_ROOTS):
        super().__init__(title="Storage — Vortex Settings")
        install_css()
        self.home = Path(home or Path.home())
        self.dirs = places.user_dirs(self.home)
        self.config = places.load_config(self.home)
        self.mounts = drives.read_mounts() if mounts is None else mounts
        self.volumes = list(volumes) if volumes is not None else drives.volumes(self.mounts, home=self.home)
        self.current_volume = volume or (self.volumes[0] if self.volumes else None)
        self.on_open_folder = on_open_folder
        self.synchronous = synchronous
        self.system_roots = system_roots
        self.report = None
        self.expanded = {"games"}
        self._measuring = False
        self._cancelled = False
        self._syncing_nav = False

        self.set_decorated(False)
        self.set_default_size(980, 680)
        add_classes(self, "vortex-files")
        register_window(self, loop)
        self.connect("close-request", self._on_closing)

        frame = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL), "vf-frame")
        frame.set_hexpand(True)
        frame.set_vexpand(True)
        self.set_child(frame)

        frame.append(self._build_settings_sidebar())
        frame.append(self._build_right_pane())

        if self.current_volume is not None:
            self.select_volume(self.current_volume)

    def _on_closing(self, *_args):
        self._cancelled = True
        return False

    def _build_settings_sidebar(self):
        side = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "st-sidebar")
        side.set_size_request(230, -1)

        # Top draggable handle with traffic lights + Vortex logo
        handle = Gtk.WindowHandle()
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        top.set_margin_top(10)
        top.set_margin_start(12)
        top.set_margin_end(12)
        traffic = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2), "vf-traffic")
        for cls, tip, cb in (
            ("close", "Close", lambda *_: self.close()),
            ("minimize", "Minimise", lambda *_: self.minimize()),
            ("maximize", "Maximise", lambda *_: self.unmaximize() if self.is_maximized() else self.maximize()),
        ):
            b = add_classes(Gtk.Button(), cls)
            b.set_tooltip_text(tip)
            b.connect("clicked", cb)
            traffic.append(b)
        top.append(traffic)
        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        top.append(spacer)
        top.append(svg_image(icons.logo_svg(18), 18))
        handle.set_child(top)
        side.append(handle)

        # Search filter in settings sidebar
        self.side_search = Gtk.SearchEntry()
        self.side_search.set_placeholder_text("Search Settings")
        self.side_search.set_margin_start(10)
        self.side_search.set_margin_end(10)
        self.side_search.connect("search-changed", lambda e: self._populate_settings_nav(e.get_text()))
        side.append(self.side_search)

        scroll = Gtk.ScrolledWindow()
        scroll.set_vexpand(True)
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.nav_list = Gtk.ListBox()
        self.nav_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.nav_list.connect("row-selected", self._on_nav_selected)
        scroll.set_child(self.nav_list)
        side.append(scroll)
        self._populate_settings_nav("")
        return side

    def _populate_settings_nav(self, query):
        self._syncing_nav = True
        try:
            child = self.nav_list.get_first_child()
            while child is not None:
                nxt = child.get_next_sibling()
                self.nav_list.remove(child)
                child = nxt
            q = query.strip().casefold()
            storage_row = None
            for key, title, glyph, color in SETTINGS_SECTIONS:
                if q and q not in title.casefold():
                    continue
                row = Gtk.ListBoxRow()
                row._st_key = key
                box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
                if glyph == "vortex":
                    box.append(svg_image(icons.logo_svg(16), 16))
                else:
                    box.append(glyph_icon(glyph, color, 16))
                box.append(make_label(title))
                row.set_child(box)
                self.nav_list.append(row)
                if key == "storage":
                    storage_row = row
            if storage_row is not None:
                self.nav_list.select_row(storage_row)
        finally:
            self._syncing_nav = False

    def _on_nav_selected(self, _lb, row):
        if self._syncing_nav or row is None:
            return
        key = getattr(row, "_st_key", "storage")
        if key == "storage":
            return
        shell_page = SHELL_PAGE_MAP.get(key)
        if shell_page and os.path.isfile("/usr/local/bin/vortex-shell"):
            try:
                subprocess.Popen(["/usr/local/bin/vortex-shell", "settings", shell_page])
            except OSError:
                pass
        self._populate_settings_nav(self.side_search.get_text())
        self.note_label.set_text(f"Storage is active in Vortex Files (use Vortex Settings for {key.title()}).")

    def _build_right_pane(self):
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        col.set_hexpand(True)
        col.set_vexpand(True)

        # Header handle
        handle = Gtk.WindowHandle()
        hdr = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10), "vf-titlebar")
        hdr.append(make_label("Storage", "st-title"))

        self.drive_pills = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.drive_pills.set_margin_start(12)
        hdr.append(self.drive_pills)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        hdr.append(spacer)

        winbtns = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2), "vf-wincontrols")
        for glyph, cls, cb in (
            ("minimize", "minimize", lambda *_: self.minimize()),
            ("maximize", "maximize", lambda *_: self.unmaximize() if self.is_maximized() else self.maximize()),
            ("close", "close", lambda *_: self.close()),
        ):
            b = add_classes(Gtk.Button(), cls)
            b.set_child(glyph_icon(glyph, style.TEXT, 13))
            b.connect("clicked", cb)
            winbtns.append(b)
        hdr.append(winbtns)
        handle.set_child(hdr)
        col.append(handle)

        scroll = Gtk.ScrolledWindow()
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        self.content_box.set_margin_top(16)
        self.content_box.set_margin_bottom(20)
        self.content_box.set_margin_start(20)
        self.content_box.set_margin_end(20)
        scroll.set_child(self.content_box)
        col.append(scroll)

        foot = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8), "vf-statusbar")
        self.note_label = make_label("Real disk usage via statvfs and directory block walk — never estimated.", "dim")
        self.note_label.set_hexpand(True)
        foot.append(self.note_label)
        col.append(foot)

        self._rebuild_drive_pills()
        return col

    def _rebuild_drive_pills(self):
        clear_box(self.drive_pills)
        if len(self.volumes) <= 1:
            return
        for vol in self.volumes:
            active = self.current_volume and vol.point == self.current_volume.point
            btn = add_classes(Gtk.Button(label=vol.name), "toggled" if active else "flat")
            btn.connect("clicked", lambda _b, v=vol: self.select_volume(v))
            self.drive_pills.append(btn)

    def select_volume(self, volume):
        self.current_volume = volume
        self._rebuild_drive_pills()
        cached = storage.load_cache(self.home, volume.point)
        if cached is not None:
            self.report = cached
            self._render_report()
        else:
            self._render_loading(volume)
            self.remeasure()

    def remeasure(self):
        if self.current_volume is None or self._measuring:
            return
        vol = self.current_volume
        if self.synchronous:
            self.report = storage.measure(vol, home=self.home, mounts=self.mounts, system_roots=self.system_roots)
            self._render_report()
            return

        self._measuring = True
        self.note_label.set_text(f"Measuring {vol.name} ({vol.point})…")
        if self.report is None:
            self._render_loading(vol)

        def _worker():
            try:
                rep = storage.measure(
                    vol,
                    home=self.home,
                    mounts=self.mounts,
                    system_roots=self.system_roots,
                    cancelled=lambda: self._cancelled,
                )
            except storage.Cancelled:
                return
            GLib.idle_add(self._on_measured, rep)

        Thread(target=_worker, daemon=True).start()

    def _on_measured(self, report):
        self._measuring = False
        if self._cancelled:
            return False
        self.report = report
        self.note_label.set_text("Measurement complete.")
        self._render_report()
        return False

    def _render_loading(self, vol):
        clear_box(self.content_box)
        card = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), "st-card")
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        row.append(svg_image(icons.drive_svg(vol.kind, 48), 48))
        spinner = Gtk.Spinner()
        spinner.start()
        row.append(spinner)
        row.append(make_label(f"Measuring real disk usage on {vol.name} ({vol.point})…"))
        card.append(row)
        self.content_box.append(card)

    def _render_report(self):
        clear_box(self.content_box)
        if not self.report:
            return
        rep = self.report
        vol = rep["volume"]

        # 1. Drive Header + Segmented Bar Card
        header_card = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), "st-card")
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        top.append(svg_image(icons.drive_svg(vol.get("kind", "disk"), 52), 52))

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_col.set_hexpand(True)
        name_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        name_row.append(make_label(vol["name"], "vf-group-title"))
        badge_text = "Main drive for Vortex" if vol.get("kind") == "system" or vol.get("point") == "/" else vol.get("point", "")
        if badge_text:
            name_row.append(make_label(badge_text, "st-badge"))
        title_col.append(name_row)

        usage_line = (f"{fsops.human_size(rep['used'])} used  ·  "
                      f"{fsops.human_size(rep['free'])} free of {fsops.human_size(rep['total'])}  "
                      f"({vol.get('fstype', 'linux')})")
        title_col.append(make_label(usage_line, "dim"))
        top.append(title_col)

        stamp_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        stamp_col.set_valign(Gtk.Align.CENTER)
        stamp_col.append(make_label(storage.updated_text(rep["measured_at"]), "dim", xalign=1.0))
        refresh_btn = Gtk.Button(label="Recalculate")
        refresh_btn.connect("clicked", lambda *_: self.remeasure())
        stamp_col.append(refresh_btn)
        top.append(stamp_col)
        header_card.append(top)

        bar_area = Gtk.DrawingArea()
        bar_area.set_content_height(22)
        bar_area.set_hexpand(True)
        segs = storage.segments(rep)
        bar_area.set_draw_func(lambda _area, cr, w, h, s=segs: self._draw_segments(cr, w, h, s))
        header_card.append(bar_area)

        # Compact legend under the segmented bar
        legend = Gtk.FlowBox()
        legend.set_selection_mode(Gtk.SelectionMode.NONE)
        legend.set_max_children_per_line(6)
        legend.set_column_spacing(10)
        legend.set_row_spacing(4)
        for r in rep["rows"]:
            if r["size"]:
                item = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
                item.append(svg_image(icons.tag_dot_svg(r["color"], 10), 10))
                item.append(make_label(r["name"], "dim"))
                legend.append(item)
        header_card.append(legend)
        self.content_box.append(header_card)

        # 2. Category Rows Card
        rows_card = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2), "st-card")
        folder_targets = self._category_folders(vol.get("point", "/"))
        for r in rep["rows"]:
            rows_card.append(self._build_category_row(r, folder_targets.get(r["key"])))
        self.content_box.append(rows_card)

    def _draw_segments(self, cr, width, height, segs):
        if width <= 4 or height <= 4:
            return
        _rounded_rect(cr, 0, 0, width, height, 8)
        cr.set_source_rgb(0.16, 0.09, 0.11)
        cr.fill()

        cr.save()
        _rounded_rect(cr, 0, 0, width, height, 8)
        cr.clip()
        x = 0.0
        gap = 1.5
        for idx, (_key, color, frac) in enumerate(segs):
            seg_w = max(3.0, frac * width)
            if idx == len(segs) - 1 and _key == "free":
                seg_w = max(0.0, width - x)
            r, g, b = _hex_rgb(color)
            cr.set_source_rgb(r, g, b)
            cr.rectangle(x, 0, max(1.0, seg_w - (gap if idx < len(segs) - 1 else 0)), height)
            cr.fill()
            x += seg_w
            if x >= width:
                break
        cr.restore()

    def _category_folders(self, mount_point):
        libs = places.library_paths(self.home, self.config, self.dirs)
        mapping = {
            "system": mount_point,
            "ai": str(libs["ai"]),
            "games": str(self.home / "Games"),
            "captures": str(libs["captures"]),
            "media": str(self.dirs["VIDEOS"]),
            "documents": str(self.dirs["DOCUMENTS"]),
            "other": str(self.home),
        }
        return {k: p for k, p in mapping.items() if os.path.isdir(p)}

    def _build_category_row(self, row_data, target_folder=None):
        outer = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), "st-row")
        line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        line.append(svg_image(icons.tag_dot_svg(row_data["color"], 12), 12))

        children = [c for c in row_data.get("children", []) if c.get("size") is not None]
        has_children = bool(children)
        key = row_data["key"]
        is_open = key in self.expanded

        title_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title_col.set_hexpand(True)
        name_bar = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_bar.append(make_label(row_data["name"]))
        if has_children:
            exp_btn = add_classes(Gtk.Button(), "flat")
            exp_btn.set_tooltip_text("Show breakdown")
            exp_btn.set_child(glyph_icon("chevron-down" if is_open else "chevron", style.DIM, 13))
            exp_btn.connect("clicked", lambda _b, k=key: self._toggle_expand(k))
            name_bar.append(exp_btn)
        title_col.append(name_bar)

        if row_data.get("note"):
            title_col.append(make_label(row_data["note"], "dim", wrap=True))
        line.append(title_col)

        size_val = row_data["size"]
        size_str = "Not measured" if size_val is None else fsops.human_size(size_val)
        line.append(make_label(size_str, "dim" if size_val is None else "st-size", xalign=1.0))

        if target_folder and self.on_open_folder:
            open_btn = add_classes(Gtk.Button(), "flat")
            open_btn.set_tooltip_text(f"Open {target_folder} in Vortex Files")
            open_btn.set_child(glyph_icon("folder", "red", 14))
            open_btn.connect("clicked", lambda _b, f=target_folder: self.on_open_folder(f))
            line.append(open_btn)

        outer.append(line)

        if has_children and is_open:
            sub_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            sub_box.set_margin_start(26)
            sub_box.set_margin_top(4)
            for child in children:
                sub = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
                sub.append(svg_image(icons.tag_dot_svg(child["color"], 8), 8))
                sub_name = make_label(child["name"], "dim", ellipsize=Pango.EllipsizeMode.END)
                sub_name.set_hexpand(True)
                sub.append(sub_name)
                sub.append(make_label(fsops.human_size(child["size"]), "dim", xalign=1.0))
                sub_box.append(sub)
            outer.append(sub_box)
        return outer

    def _toggle_expand(self, key):
        if key in self.expanded:
            self.expanded.remove(key)
        else:
            self.expanded.add(key)
        self._render_report()
