"""GTK 4 user interface for Vortex Files (Windows 7 x macOS Finder mix).

Uses plain Gtk.Window + GLib.MainLoop rather than Gtk.Application so closing
the window leaves zero portal or audio helper processes behind in memory.
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
import subprocess
import threading

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from . import VERSION, drives, fsops, icons, places, recents, style, tags, trash  # noqa: E402

_CSS_INSTALLED = set()
_SVG_CACHE = {}
OPEN_WINDOWS = []


def install_css():
    display = Gdk.Display.get_default()
    if display is None or id(display) in _CSS_INSTALLED:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(style.CSS)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
    settings = Gtk.Settings.get_for_display(display)
    if settings:
        settings.set_property("gtk-application-prefer-dark-theme", True)
    _CSS_INSTALLED.add(id(display))


def svg_texture(svg_text):
    tex = _SVG_CACHE.get(svg_text)
    if tex is not None:
        return tex
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.write(svg_text.encode("utf-8"))
    loader.close()
    tex = Gdk.Texture.new_for_pixbuf(loader.get_pixbuf())
    if len(_SVG_CACHE) < 512:
        _SVG_CACHE[svg_text] = tex
    return tex


def svg_image(svg_text, size):
    img = Gtk.Image.new_from_paintable(svg_texture(svg_text))
    img.set_pixel_size(size)
    return img


def glyph_icon(name, color=style.TEXT, size=16):
    return svg_image(icons.glyph_svg(name, color, size), size)


def add_classes(widget, *names):
    for name in names:
        if name:
            widget.add_css_class(name)
    return widget


def make_label(text, *classes, xalign=0.0, wrap=False, ellipsize=None, max_chars=0):
    lbl = Gtk.Label(label=text, xalign=xalign)
    if wrap:
        lbl.set_wrap(True)
        lbl.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    if ellipsize is not None:
        lbl.set_ellipsize(ellipsize)
    if max_chars:
        lbl.set_max_width_chars(max_chars)
    return add_classes(lbl, *classes)


def clear_box(box):
    child = box.get_first_child()
    while child is not None:
        nxt = child.get_next_sibling()
        box.remove(child)
        child = nxt


def tag_dots_widget(tag_names, size=10):
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
    row.set_halign(Gtk.Align.CENTER)
    for name in tag_names[:5]:
        row.append(svg_image(icons.tag_dot_svg(name, size), size))
    return row


def entry_visual(entry, home, dirs, config, size=56):
    """Icon or cached/image thumbnail for an Entry, with video play badge overlay."""
    if entry.is_dir:
        glyph, color = places.folder_style(entry.path, home, dirs, config)
        return svg_image(icons.folder_svg(color, glyph, size), size)
    thumb = recents.thumbnail_path(entry.path, home)
    source = thumb or (entry.path if entry.kind == "image" and 0 < entry.size < 8_000_000 else None)
    widget = None
    if source:
        try:
            pb = GdkPixbuf.Pixbuf.new_from_file_at_scale(source, size, size, True)
            pic = Gtk.Image.new_from_paintable(Gdk.Texture.new_for_pixbuf(pb))
            pic.set_pixel_size(size)
            frame = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "vf-thumb")
            frame.set_halign(Gtk.Align.CENTER)
            frame.set_valign(Gtk.Align.CENTER)
            frame.append(pic)
            widget = frame
        except GLib.Error:
            widget = None
    if widget is None:
        widget = svg_image(icons.file_svg(entry.kind, size), size)
    if entry.kind == "video":
        overlay = Gtk.Overlay()
        overlay.set_child(widget)
        badge = svg_image(icons.play_badge_svg(max(18, size // 2)), max(18, size // 2))
        badge.set_halign(Gtk.Align.CENTER)
        badge.set_valign(Gtk.Align.CENTER)
        overlay.add_overlay(badge)
        return overlay
    return widget


def register_window(win, loop=None):
    OPEN_WINDOWS.append(win)

    def _on_close(_w):
        if win in OPEN_WINDOWS:
            OPEN_WINDOWS.remove(win)
        if not OPEN_WINDOWS and loop is not None and loop.is_running():
            loop.quit()
        return False

    win.connect("close-request", _on_close)


@dataclass
class TabState:
    history: fsops.History
    selected: list = field(default_factory=list)
    search_query: str = ""
    search_origin: str = ""


class FilesWindow(Gtk.Window):
    """Main Vortex Files window: Win7 command bar & drive bars x Finder sidebar, tabs & columns."""

    def __init__(self, initial_locations=None, home=None, loop=None, mounts=None, volumes_fn=None):
        super().__init__(title="Vortex Files")
        install_css()
        self.loop = loop
        self.home = Path(home or Path.home())
        self.config = places.load_config(self.home)
        self.dirs = places.user_dirs(self.home)
        self.tag_store = tags.TagStore.for_home(self.home)
        self._explicit_mounts = mounts
        self._volumes_fn = volumes_fn
        self.clipboard_items = None      # ("copy" | "move", [paths])
        self.collapsed_groups = set()
        self.editing_path = False
        self.current_entries = []
        self.trash_items = []
        self._syncing_sidebar = False
        self._syncing_search = False
        self.last_dialog = None

        self.set_decorated(False)
        self.set_default_size(1220, 780)
        add_classes(self, "vortex-files")
        self.connect("notify::maximized", self._on_maximized)
        register_window(self, loop)

        if initial_locations:
            seeds = [self._normalize_location(loc) for loc in initial_locations]
        else:
            seeds = [places.THIS_PC]
            for extra in (self.dirs["DOCUMENTS"], self.home / "Games"):
                if Path(extra).is_dir():
                    seeds.append(str(extra))
        self.tabs = [TabState(fsops.History(loc)) for loc in seeds]
        self.active_tab = 0

        root = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "vf-frame")
        root.set_hexpand(True)
        root.set_vexpand(True)
        self.set_child(root)

        root.append(self._build_titlebar())
        root.append(self._build_toolbar())
        root.append(self._build_commandbar())

        body = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        body.set_hexpand(True)
        body.set_vexpand(True)
        body.set_position(220)
        body.set_shrink_start_child(False)
        body.set_resize_start_child(False)
        body.set_start_child(self._build_sidebar())

        right_split = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        right_split.set_hexpand(True)
        right_split.set_vexpand(True)
        self.main_host = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL), "vf-main")
        self.main_host.set_hexpand(True)
        self.main_host.set_vexpand(True)
        right_split.append(self.main_host)

        self.preview_box = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), "vf-preview")
        self.preview_box.set_size_request(265, -1)
        self.preview_box.set_visible(bool(self.config.get("preview")))
        right_split.append(self.preview_box)

        body.set_end_child(right_split)
        root.append(body)
        root.append(self._build_statusbar())

        keys = Gtk.EventControllerKey()
        keys.connect("key-pressed", self._on_key)
        self.add_controller(keys)

        self._apply_chrome_mode()
        self.refresh()

    # --- Properties & helpers ---

    @property
    def tab(self):
        return self.tabs[self.active_tab]

    @property
    def location(self):
        return self.tab.history.current

    def _normalize_location(self, loc):
        text = str(loc).strip()
        if places.is_virtual(text):
            return text
        return str(Path(text).expanduser().resolve())

    def _mounts(self):
        return drives.read_mounts() if self._explicit_mounts is None else self._explicit_mounts

    def _volumes(self):
        if self._volumes_fn is not None:
            return self._volumes_fn()
        return drives.volumes(self._mounts(), home=self.home)

    def _save_prefs(self):
        try:
            places.save_config(self.home, self.config)
        except OSError:
            pass

    def _on_maximized(self, *_args):
        if self.is_maximized():
            self.add_css_class("maximized")
        else:
            self.remove_css_class("maximized")

    def _toggle_maximize(self, *_args):
        if self.is_maximized():
            self.unmaximize()
        else:
            self.maximize()

    # --- Chrome: Titlebar, Toolbar, Command bar, Sidebar, Status bar ---

    def _build_titlebar(self):
        handle = Gtk.WindowHandle()
        bar = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8), "vf-titlebar")
        handle.set_child(bar)

        # Left: Finder traffic-light dots
        self.traffic_box = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2), "vf-traffic")
        self.traffic_box.set_valign(Gtk.Align.CENTER)
        for cls, tip, cb in (
            ("close", "Close window", lambda *_: self.close()),
            ("minimize", "Minimise", lambda *_: self.minimize()),
            ("maximize", "Maximise", self._toggle_maximize),
        ):
            btn = add_classes(Gtk.Button(), cls)
            btn.set_tooltip_text(tip)
            btn.connect("clicked", cb)
            self.traffic_box.append(btn)
        bar.append(self.traffic_box)

        # Vortex spiral mark
        brand = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        brand.set_valign(Gtk.Align.CENTER)
        brand.set_margin_start(4)
        brand.set_margin_end(4)
        brand.append(svg_image(icons.logo_svg(20), 20))
        bar.append(brand)

        # Tabs strip + "+" button right after the last tab
        tabs_scroll = Gtk.ScrolledWindow()
        tabs_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        tabs_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.tabs_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.tabs_box.set_valign(Gtk.Align.END)
        tabs_row.append(self.tabs_box)

        add_tab_btn = add_classes(Gtk.Button(), "flat")
        add_tab_btn.set_tooltip_text("New tab (Ctrl+T)")
        add_tab_btn.set_valign(Gtk.Align.CENTER)
        add_tab_btn.set_child(glyph_icon("plus", style.TEXT, 14))
        add_tab_btn.connect("clicked", lambda *_: self.new_tab())
        tabs_row.append(add_tab_btn)
        tabs_scroll.set_child(tabs_row)
        tabs_scroll.set_hexpand(True)
        bar.append(tabs_scroll)

        # Right: Win7 minimise / maximise / close buttons
        self.wincontrols_box = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2), "vf-wincontrols")
        self.wincontrols_box.set_valign(Gtk.Align.CENTER)
        for glyph, cls, tip, cb in (
            ("minimize", "minimize", "Minimise", lambda *_: self.minimize()),
            ("maximize", "maximize", "Maximise", self._toggle_maximize),
            ("close", "close", "Close", lambda *_: self.close()),
        ):
            btn = add_classes(Gtk.Button(), cls)
            btn.set_tooltip_text(tip)
            btn.set_child(glyph_icon(glyph, style.TEXT, 13))
            btn.connect("clicked", cb)
            self.wincontrols_box.append(btn)
        bar.append(self.wincontrols_box)
        return handle

    def _apply_chrome_mode(self):
        mode = self.config.get("chrome", "both")
        self.traffic_box.set_visible(mode in ("both", "traffic"))
        self.wincontrols_box.set_visible(mode in ("both", "windows"))

    def _rebuild_tabs(self):
        clear_box(self.tabs_box)
        for idx, tab in enumerate(self.tabs):
            loc = tab.history.current
            title = places.title_for(loc, self.home)
            pill = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4),
                               "vf-tab", "active" if idx == self.active_tab else "")
            open_btn = add_classes(Gtk.Button(), "tab-label")
            inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            if loc == places.THIS_PC:
                inner.append(svg_image(icons.logo_svg(14), 14))
            elif places.is_virtual(loc):
                inner.append(glyph_icon("clock" if loc == places.RECENTS else "folder", "red", 14))
            else:
                _, color = places.folder_style(loc, self.home, self.dirs, self.config)
                inner.append(glyph_icon("folder", color, 14))
            inner.append(make_label(title, ellipsize=Pango.EllipsizeMode.END, max_chars=18))
            open_btn.set_child(inner)
            open_btn.connect("clicked", lambda _b, i=idx: self.switch_tab(i))
            pill.append(open_btn)
            if len(self.tabs) > 1:
                close_btn = Gtk.Button()
                close_btn.set_tooltip_text("Close tab")
                close_btn.set_child(glyph_icon("close", style.DIM, 11))
                close_btn.connect("clicked", lambda _b, i=idx: self.close_tab(i))
                pill.append(close_btn)
            self.tabs_box.append(pill)

    def _build_toolbar(self):
        row = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8), "vf-toolbar")

        nav = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.back_btn = Gtk.Button()
        self.back_btn.set_tooltip_text("Back (Alt+Left)")
        self.back_btn.set_child(glyph_icon("back", style.TEXT, 16))
        self.back_btn.connect("clicked", lambda *_: self.go_back())

        self.forward_btn = Gtk.Button()
        self.forward_btn.set_tooltip_text("Forward (Alt+Right)")
        self.forward_btn.set_child(glyph_icon("forward", style.TEXT, 16))
        self.forward_btn.connect("clicked", lambda *_: self.go_forward())

        self.up_btn = Gtk.Button()
        self.up_btn.set_tooltip_text("Up one level (Alt+Up)")
        self.up_btn.set_child(glyph_icon("up", style.TEXT, 16))
        self.up_btn.connect("clicked", lambda *_: self.go_up())

        nav.append(self.back_btn)
        nav.append(self.forward_btn)
        nav.append(self.up_btn)
        row.append(nav)

        # Centre breadcrumb pill + inline editable path entry
        self.pill_box = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4), "vf-pill")
        self.pill_box.set_hexpand(True)
        self.crumbs_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=2)
        self.crumbs_box.set_hexpand(True)
        self.pill_box.append(self.crumbs_box)

        self.path_entry = Gtk.Entry()
        self.path_entry.set_hexpand(True)
        self.path_entry.set_visible(False)
        self.path_entry.connect("activate", self._on_path_activate)
        self.pill_box.append(self.path_entry)

        self.edit_path_btn = add_classes(Gtk.Button(), "crumb")
        self.edit_path_btn.set_tooltip_text("Type a path (Ctrl+L)")
        self.edit_path_btn.set_child(glyph_icon("code", style.DIM, 13))
        self.edit_path_btn.connect("clicked", lambda *_: self.toggle_path_entry())
        self.pill_box.append(self.edit_path_btn)
        row.append(self.pill_box)

        # Right search pill ("Search Vortex")
        self.search_entry = Gtk.SearchEntry()
        self.search_entry.set_placeholder_text("Search Vortex")
        self.search_entry.set_size_request(230, -1)
        self.search_entry.connect("activate", self._on_search_changed)
        self.search_entry.connect("search-changed", self._on_search_changed)
        row.append(self.search_entry)
        return row

    def _rebuild_breadcrumbs(self):
        clear_box(self.crumbs_box)
        loc = self.location
        lead = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        lead.set_margin_start(6)
        lead.set_margin_end(2)
        lead.set_valign(Gtk.Align.CENTER)
        if loc == places.THIS_PC:
            lead.append(svg_image(icons.logo_svg(16), 16))
        elif places.is_virtual(loc):
            lead.append(glyph_icon("search" if loc.startswith(places.SEARCH_PREFIX) else "tag", "red", 15))
        else:
            _, color = places.folder_style(loc, self.home, self.dirs, self.config)
            lead.append(glyph_icon("folder", color, 15))
        self.crumbs_box.append(lead)

        crumbs = fsops.breadcrumbs(loc, self.home)
        if len(crumbs) > 6:
            crumbs = [crumbs[0], ("…", crumbs[-5][1]), *crumbs[-4:]]
        for idx, (label, target) in enumerate(crumbs):
            if idx > 0:
                self.crumbs_box.append(make_label("›", "chevron"))
            btn = add_classes(Gtk.Button(label=label), "crumb")
            btn.connect("clicked", lambda _b, t=target: self.navigate(t))
            self.crumbs_box.append(btn)

        self.crumbs_box.set_visible(not self.editing_path)
        self.path_entry.set_visible(self.editing_path)
        if not self.editing_path:
            self.path_entry.set_text("" if places.is_virtual(loc) else loc)

    def toggle_path_entry(self, force=None):
        self.editing_path = (not self.editing_path) if force is None else bool(force)
        self._rebuild_breadcrumbs()
        if self.editing_path:
            loc = self.location
            self.path_entry.set_text(str(self.home) if places.is_virtual(loc) else loc)
            self.path_entry.grab_focus()
            self.path_entry.select_region(0, -1)

    def _on_path_activate(self, entry):
        raw = entry.get_text().strip()
        self.editing_path = False
        if not raw:
            self._rebuild_breadcrumbs()
            return
        if places.is_virtual(raw):
            self.navigate(raw)
            return
        candidate = Path(raw).expanduser()
        if candidate.is_dir():
            self.navigate(str(candidate.resolve()))
        elif candidate.exists():
            self.navigate(str(candidate.parent.resolve()))
            self.select_paths([str(candidate.resolve())])
        else:
            self._show_banner(f"Folder not found: {raw}")
            self._rebuild_breadcrumbs()

    def _on_search_changed(self, entry):
        if self._syncing_search:
            return
        query = entry.get_text().strip()
        loc = self.location
        if not query:
            if loc.startswith(places.SEARCH_PREFIX):
                origin = self.tab.search_origin or places.THIS_PC
                self.tab.search_query = ""
                self.navigate(origin)
            return
        if not loc.startswith(places.SEARCH_PREFIX):
            self.tab.search_origin = loc
        self.tab.search_query = query
        target = places.SEARCH_PREFIX + query
        if self.location == target:
            self.refresh()
        else:
            self.navigate(target)

    def _menu_button(self, label_text, glyph_name, builder_fn):
        mb = Gtk.MenuButton()
        box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        if glyph_name:
            box.append(glyph_icon(glyph_name, style.TEXT, 15))
        if label_text:
            box.append(Gtk.Label(label=label_text))
        if label_text:
            box.append(glyph_icon("chevron-down", style.DIM, 12))
        mb.set_child(box)
        pop = Gtk.Popover()
        mb.set_popover(pop)
        pop.connect("show", lambda p: p.set_child(builder_fn(p)))
        return mb

    def _popover_item(self, popover, text, callback, glyph=None, color=style.TEXT, enabled=True):
        btn = Gtk.Button()
        btn.set_sensitive(enabled)
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        if glyph:
            row.append(glyph_icon(glyph, color, 14))
        row.append(make_label(text, xalign=0.0))
        btn.set_child(row)
        btn.connect("clicked", lambda _b: (popover.popdown(), callback()))
        return btn

    def _build_commandbar(self):
        bar = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6), "vf-commandbar")

        bar.append(self._menu_button("Organize", "organize", self._build_organize_menu))
        self.new_menu_btn = self._menu_button("New", "plus", self._build_new_menu)
        bar.append(self.new_menu_btn)

        bar.append(Gtk.Separator(orientation=Gtk.Orientation.VERTICAL))

        self.cut_btn = self._cmd_button("Cut", "cut", "Cut selected (Ctrl+X)", lambda: self.clip_selection("move"))
        self.copy_btn = self._cmd_button("Copy", "copy", "Copy selected (Ctrl+C)", lambda: self.clip_selection("copy"))
        self.paste_btn = self._cmd_button("Paste", "paste", "Paste here (Ctrl+V)", self.paste_here)
        bar.append(self.cut_btn)
        bar.append(self.copy_btn)
        bar.append(self.paste_btn)

        self.tags_menu_btn = self._menu_button("Tag", "tag", self._build_tags_menu)
        bar.append(self.tags_menu_btn)

        self.trash_btn = self._cmd_button("Move to Trash", "trash", "Move selected items to Trash (Delete)",
                                          self.request_trash_selected)
        bar.append(self.trash_btn)

        self.restore_btn = self._cmd_button("Restore", "restore", "Put selected Trash item back",
                                            self.restore_selected_trash)
        self.restore_btn.set_visible(False)
        bar.append(self.restore_btn)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        bar.append(spacer)

        bar.append(self._menu_button("Sort", "sort", self._build_sort_menu))
        bar.append(self._menu_button("View", "grid", self._build_view_menu))
        bar.append(self._menu_button("", "more", self._build_more_menu))
        return bar

    def _cmd_button(self, text, glyph, tooltip, callback):
        btn = Gtk.Button()
        btn.set_tooltip_text(tooltip)
        inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=5)
        inner.append(glyph_icon(glyph, style.TEXT, 15))
        inner.append(Gtk.Label(label=text))
        btn.set_child(inner)
        btn.connect("clicked", lambda *_: callback())
        return btn

    def _build_organize_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        has_sel = bool(self.tab.selected)
        in_dir = not places.is_virtual(self.location)
        box.append(self._popover_item(pop, "Select All", self.select_all, "grid", enabled=bool(self.current_entries)))
        box.append(self._popover_item(pop, "Rename…", self.request_rename_selected, "text",
                                      enabled=len(self.tab.selected) == 1 and in_dir))
        box.append(self._popover_item(pop, "Move to Trash…", self.request_trash_selected, "trash", "red",
                                      enabled=has_sel and self.location != places.TRASH))
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        p_label = "Hide Preview Pane" if self.config.get("preview") else "Show Preview Pane"
        box.append(self._popover_item(pop, p_label, self.toggle_preview, "preview"))
        h_label = "Hide Hidden Files" if self.config.get("show_hidden") else "Show Hidden Files"
        box.append(self._popover_item(pop, h_label, self.toggle_hidden, "folder"))
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        for mode, label in (("both", "Chrome: Traffic + Windows"),
                            ("traffic", "Chrome: Traffic Lights Only"),
                            ("windows", "Chrome: Windows Controls Only")):
            prefix = "• " if self.config.get("chrome") == mode else "   "
            box.append(self._popover_item(pop, prefix + label, lambda m=mode: self.set_chrome(m)))
        return box

    def _build_new_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        in_dir = not places.is_virtual(self.location) and os.path.isdir(self.location)
        box.append(self._popover_item(pop, "New Folder…", self.request_new_folder, "folder", "red", enabled=in_dir))
        box.append(self._popover_item(pop, "New Text File…", self.request_new_text_file, "text", "blue", enabled=in_dir))
        box.append(self._popover_item(pop, "New Tab", self.new_tab, "plus"))
        return box

    def _build_tags_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        selected = list(self.tab.selected)
        if not selected:
            box.append(make_label("Select a file or folder to tag", "dim"))
            return box
        active = set(self.tag_store.get(selected[0]))
        for name, color in tags.TAGS.items():
            mark = "✓ " if name in active else "   "
            btn = Gtk.Button()
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row.append(svg_image(icons.tag_dot_svg(name, 12), 12))
            row.append(make_label(mark + name))
            btn.set_child(row)
            btn.connect("clicked", lambda _b, t=name: (pop.popdown(), self.toggle_tag_on_selected(t)))
            box.append(btn)
        return box

    def _build_sort_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        labels = {"name": "Name", "modified": "Date modified", "size": "Size", "kind": "Kind"}
        for key, text in labels.items():
            mark = "• " if self.config.get("sort") == key else "   "
            box.append(self._popover_item(pop, mark + text, lambda k=key: self.set_sort(k)))
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        rev = bool(self.config.get("sort_reverse"))
        box.append(self._popover_item(pop, ("• " if not rev else "   ") + "Ascending",
                                      lambda: self.set_sort(self.config["sort"], False)))
        box.append(self._popover_item(pop, ("• " if rev else "   ") + "Descending",
                                      lambda: self.set_sort(self.config["sort"], True)))
        return box

    def _build_view_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for key, text, glyph in (("icons", "Icon Grid", "grid"),
                                 ("list", "List / Details", "list"),
                                 ("columns", "Column View", "columns")):
            mark = "• " if self.config.get("view") == key else "   "
            box.append(self._popover_item(pop, mark + text, lambda k=key: self.set_view(k), glyph))
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        p_mark = "✓ " if self.config.get("preview") else "   "
        box.append(self._popover_item(pop, p_mark + "Preview Pane", self.toggle_preview, "preview"))
        h_mark = "✓ " if self.config.get("show_hidden") else "   "
        box.append(self._popover_item(pop, h_mark + "Show Hidden Files", self.toggle_hidden, "folder"))
        return box

    def _build_more_menu(self, pop):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.append(self._popover_item(pop, "Storage Page…", lambda: self.open_storage(), "storage", "red"))
        in_dir = not places.is_virtual(self.location) and os.path.isdir(self.location)
        box.append(self._popover_item(pop, "Open in Terminal", self.open_terminal_here, "terminal", enabled=in_dir))
        box.append(self._popover_item(pop, "Refresh", self.refresh, "restore"))
        box.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))
        box.append(self._popover_item(pop, "About Vortex Files", self.show_about, "vortex"))
        return box

    def _build_sidebar(self):
        scroll = add_classes(Gtk.ScrolledWindow(), "vf-sidebar")
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_size_request(215, -1)
        self.sidebar_list = Gtk.ListBox()
        self.sidebar_list.set_selection_mode(Gtk.SelectionMode.SINGLE)
        self.sidebar_list.connect("row-selected", self._on_sidebar_row)
        scroll.set_child(self.sidebar_list)
        self._populate_sidebar()
        return scroll

    def _populate_sidebar(self):
        child = self.sidebar_list.get_first_child()
        while child is not None:
            nxt = child.get_next_sibling()
            self.sidebar_list.remove(child)
            child = nxt
        self._sidebar_rows = []

        def add_section(title):
            row = add_classes(Gtk.ListBoxRow(), "section")
            row.set_selectable(False)
            row.set_activatable(False)
            row.set_child(make_label(title.upper(), "vf-section-title"))
            self.sidebar_list.append(row)

        def add_place(name, location, glyph, color):
            row = Gtk.ListBoxRow()
            row._vf_location = location
            box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            if glyph == "vortex":
                box.append(svg_image(icons.logo_svg(17), 17))
            elif glyph == "tag-dot":
                box.append(svg_image(icons.tag_dot_svg(color, 12), 12))
            else:
                box.append(glyph_icon(glyph, color, 16))
            box.append(make_label(name, ellipsize=Pango.EllipsizeMode.END))
            row.set_child(box)
            self.sidebar_list.append(row)
            self._sidebar_rows.append((location, row))

        add_section("Favorites")
        for p in places.favorites(self.home, self.dirs):
            add_place(p.name, p.location, p.glyph, p.color)

        cloud_items = places.cloud(self.home, drives.gvfs_mounts())
        if cloud_items:
            add_section("Cloud")
            for p in cloud_items:
                add_place(p.name, p.location, p.glyph, p.color)

        add_section("Libraries")
        for p in places.libraries(self.home, self.config, self.dirs):
            add_place(p.name, p.location, p.glyph, p.color)

        add_section("Locations")
        for p in places.locations():
            add_place(p.name, p.location, p.glyph, p.color)

        add_section("Tags")
        for tag_name in tags.TAGS:
            add_place(tag_name, places.TAG_PREFIX + tag_name, "tag-dot", tag_name)

    def _sync_sidebar_selection(self):
        self._syncing_sidebar = True
        try:
            loc = self.location
            matched = None
            for row_loc, row in self._sidebar_rows:
                if row_loc == loc:
                    matched = row
                    break
            if matched is not None:
                self.sidebar_list.select_row(matched)
            else:
                self.sidebar_list.unselect_all()
        finally:
            self._syncing_sidebar = False

    def _on_sidebar_row(self, _listbox, row):
        if self._syncing_sidebar or row is None:
            return
        loc = getattr(row, "_vf_location", None)
        if loc:
            self.navigate(loc)

    def _build_statusbar(self):
        bar = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10), "vf-statusbar")
        bar.append(svg_image(icons.logo_svg(14), 14))
        self.status_label = make_label("Ready", xalign=0.0, ellipsize=Pango.EllipsizeMode.END)
        self.status_label.set_hexpand(True)
        bar.append(self.status_label)

        self.banner_label = make_label("", "warn")
        bar.append(self.banner_label)

        self.view_buttons = {}
        switcher = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        for key, glyph, tip in (("icons", "grid", "Icon grid view"),
                                ("list", "list", "List / details view"),
                                ("columns", "columns", "Finder column view")):
            btn = add_classes(Gtk.Button(), "flat")
            btn.set_tooltip_text(tip)
            btn.set_child(glyph_icon(glyph, style.TEXT, 14))
            btn.connect("clicked", lambda _b, k=key: self.set_view(k))
            switcher.append(btn)
            self.view_buttons[key] = btn

        self.preview_toggle_btn = add_classes(Gtk.Button(), "flat")
        self.preview_toggle_btn.set_tooltip_text("Toggle preview pane")
        self.preview_toggle_btn.set_child(glyph_icon("preview", style.TEXT, 14))
        self.preview_toggle_btn.connect("clicked", lambda *_: self.toggle_preview())
        switcher.append(self.preview_toggle_btn)
        bar.append(switcher)
        return bar

    def _show_banner(self, message):
        self.banner_label.set_text(message)
        if message:
            GLib.timeout_add(4500, lambda: (self.banner_label.set_text(""), False)[1])

    # --- Navigation & Tabs ---

    def navigate(self, location):
        location = self._normalize_location(location) if not places.is_virtual(location) else location
        self.editing_path = False
        self.tab.history.visit(location)
        self.tab.selected.clear()
        if not location.startswith(places.SEARCH_PREFIX):
            self._syncing_search = True
            self.search_entry.set_text("")
            self._syncing_search = False
        self.refresh()

    def go_back(self):
        if self.tab.history.back() is not None:
            self.tab.selected.clear()
            self.refresh()

    def go_forward(self):
        if self.tab.history.forward() is not None:
            self.tab.selected.clear()
            self.refresh()

    def go_up(self):
        up = fsops.parent(self.location, self.home)
        if up is not None:
            self.navigate(up)

    def new_tab(self, location=places.THIS_PC):
        self.tabs.append(TabState(fsops.History(location)))
        self.active_tab = len(self.tabs) - 1
        self.refresh()

    def switch_tab(self, index):
        if 0 <= index < len(self.tabs):
            self.active_tab = index
            self.editing_path = False
            self._syncing_search = True
            self.search_entry.set_text(self.tab.search_query if self.location.startswith(places.SEARCH_PREFIX) else "")
            self._syncing_search = False
            self.refresh()

    def close_tab(self, index):
        if len(self.tabs) <= 1:
            return
        self.tabs.pop(index)
        if self.active_tab >= len(self.tabs):
            self.active_tab = len(self.tabs) - 1
        self.refresh()

    def set_view(self, mode):
        if mode in ("icons", "list", "columns"):
            self.config["view"] = mode
            self._save_prefs()
            self.refresh()

    def set_sort(self, key, reverse=None):
        if key in fsops.SORT_KEYS:
            if reverse is None and self.config.get("sort") == key:
                reverse = not self.config.get("sort_reverse")
            self.config["sort"] = key
            self.config["sort_reverse"] = bool(reverse)
            self._save_prefs()
            self.refresh()

    def toggle_preview(self):
        self.config["preview"] = not self.config.get("preview")
        self.preview_box.set_visible(bool(self.config["preview"]))
        self._save_prefs()
        self._update_preview()
        self._sync_action_sensitivity()

    def toggle_hidden(self):
        self.config["show_hidden"] = not self.config.get("show_hidden")
        self._save_prefs()
        self.refresh()

    def set_chrome(self, mode):
        self.config["chrome"] = mode
        self._save_prefs()
        self._apply_chrome_mode()

    # --- Main Pane Rendering ---

    def refresh(self):
        loc = self.location
        title = places.title_for(loc, self.home)
        self.set_title(f"{title} — Vortex Files")
        self.search_entry.set_placeholder_text("Search Vortex" if loc == places.THIS_PC else f"Search {title}")

        self._rebuild_tabs()
        self._rebuild_breadcrumbs()
        self._sync_sidebar_selection()

        clear_box(self.main_host)
        self.current_entries = []
        self.trash_items = []

        if loc == places.THIS_PC:
            self._render_this_pc()
        elif loc == places.TRASH:
            self._render_trash()
        elif loc == places.NETWORK:
            self._render_network()
        elif loc == places.RECENTS:
            fallback = [self.dirs[k] for k in ("DOCUMENTS", "DOWNLOAD", "PICTURES", "VIDEOS", "MUSIC", "DESKTOP")]
            entries = recents.recent_files(self.home, limit=48, fallback_folders=fallback)
            self._render_entries(entries, empty_text="No recent files yet.")
        elif loc.startswith(places.TAG_PREFIX):
            tag_name = loc[len(places.TAG_PREFIX):]
            entries = [e for p in self.tag_store.tagged(tag_name) if (e := fsops.entry_for(p)) is not None]
            self._render_entries(entries, empty_text=f"No items tagged {tag_name}.")
        elif loc.startswith(places.SEARCH_PREFIX):
            query = loc[len(places.SEARCH_PREFIX):]
            origin = self.tab.search_origin
            root = origin if (origin and not places.is_virtual(origin) and os.path.isdir(origin)) else str(self.home)
            entries = fsops.search(root, query, show_hidden=self.config.get("show_hidden", False))
            self._render_entries(entries, empty_text=f"No matches for “{query}”.")
        else:
            self._render_directory(loc)

        self._sync_action_sensitivity()
        self._update_status()
        self._update_preview()

    def _render_this_pc(self):
        scroll = Gtk.ScrolledWindow()
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        outer.set_margin_top(10)
        outer.set_margin_bottom(16)
        scroll.set_child(outer)

        # 1. Folders group
        folder_places = places.home_folders(self.home, self.dirs)
        folders_flow = Gtk.FlowBox()
        folders_flow.set_max_children_per_line(8)
        folders_flow.set_min_children_per_line(3)
        folders_flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
        folders_flow.set_column_spacing(6)
        folders_flow.set_row_spacing(8)
        folders_flow.set_homogeneous(True)
        for place in folder_places:
            card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            card.set_size_request(94, 84)
            card.set_halign(Gtk.Align.CENTER)
            card.set_margin_top(6)
            card.set_margin_bottom(6)
            card.append(svg_image(icons.folder_svg(place.color, place.glyph, 54), 54))
            card.append(make_label(place.name, "vf-item-label", xalign=0.5,
                                   ellipsize=Pango.EllipsizeMode.END, max_chars=14))
            child = Gtk.FlowBoxChild()
            child._vf_path = place.location
            child.set_child(card)
            self._attach_activate_clicks(child, place.location, is_dir=True)
            folders_flow.append(child)
        outer.append(self._collapsible_group("folders", f"Folders ({len(folder_places)})", folders_flow))

        # 2. Devices and drives group (real Linux volumes + capacity bar + X free of Y + Storage link)
        vols = self._volumes()
        drives_flow = Gtk.FlowBox()
        drives_flow.set_max_children_per_line(3)
        drives_flow.set_min_children_per_line(1)
        drives_flow.set_selection_mode(Gtk.SelectionMode.NONE)
        drives_flow.set_column_spacing(14)
        drives_flow.set_row_spacing(12)
        for vol in vols:
            drives_flow.append(self._build_drive_card(vol))
        outer.append(self._collapsible_group("drives", f"Devices and drives ({len(vols)})", drives_flow))

        # 3. Recent files group
        fallback = [self.dirs[k] for k in ("DOCUMENTS", "DOWNLOAD", "PICTURES", "VIDEOS", "MUSIC", "DESKTOP")]
        recent_items = recents.recent_files(self.home, limit=12, fallback_folders=fallback)
        if recent_items:
            rec_flow = Gtk.FlowBox()
            rec_flow.set_max_children_per_line(6)
            rec_flow.set_min_children_per_line(2)
            rec_flow.set_selection_mode(Gtk.SelectionMode.SINGLE)
            rec_flow.set_column_spacing(12)
            rec_flow.set_row_spacing(10)
            for entry in recent_items:
                card = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4), "vf-recent")
                card.set_size_request(128, 108)
                card.append(entry_visual(entry, self.home, self.dirs, self.config, 52))
                card.append(make_label(entry.name, "vf-item-label", xalign=0.5,
                                       ellipsize=Pango.EllipsizeMode.MIDDLE, max_chars=17))
                card.append(make_label(fsops.format_date(entry.mtime), "dim", xalign=0.5))
                child = Gtk.FlowBoxChild()
                child._vf_entry = entry
                child.set_child(card)
                self._attach_activate_clicks(child, entry.path, is_dir=False, entry=entry)
                rec_flow.append(child)
            rec_widget = rec_flow
        else:
            rec_widget = make_label("Files you open will appear here.", "dim")
            rec_widget.set_margin_start(8)
        outer.append(self._collapsible_group("recents", f"Recent files ({len(recent_items)})", rec_widget))

        self.current_entries = [
            fsops.Entry(p.name, p.location, True, kind="folder") for p in folder_places
        ] + recent_items
        self.main_host.append(scroll)

    def _collapsible_group(self, key, title, content_widget):
        group = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "vf-group")
        hdr = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        collapsed = key in self.collapsed_groups
        toggle_btn = add_classes(Gtk.Button(), "flat")
        btn_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        chev = glyph_icon("chevron" if collapsed else "chevron-down", style.ACCENT, 14)
        btn_inner.append(chev)
        btn_inner.append(make_label(title, "vf-group-title"))
        toggle_btn.set_child(btn_inner)
        hdr.append(toggle_btn)
        line = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        line.set_hexpand(True)
        line.set_valign(Gtk.Align.CENTER)
        hdr.append(line)
        group.append(hdr)
        content_widget.set_visible(not collapsed)
        group.append(content_widget)

        def _toggle(*_a):
            if key in self.collapsed_groups:
                self.collapsed_groups.remove(key)
            else:
                self.collapsed_groups.add(key)
            self.refresh()

        toggle_btn.connect("clicked", _toggle)
        return group

    def _build_drive_card(self, vol):
        card = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12), "vf-drive")
        card.set_size_request(310, -1)
        card.append(svg_image(icons.drive_svg(vol.kind, 48), 48))

        info = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        info.set_hexpand(True)

        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        open_btn = add_classes(Gtk.Button(), "flat")
        open_btn.set_tooltip_text(f"Open {vol.point}")
        title_lbl = make_label(vol.name, "name", ellipsize=Pango.EllipsizeMode.END, max_chars=22)
        open_btn.set_child(title_lbl)
        open_btn.connect("clicked", lambda _b, p=vol.point: self.navigate(p))
        top.append(open_btn)

        mount_tag = make_label(vol.point, "dim", ellipsize=Pango.EllipsizeMode.MIDDLE, max_chars=14)
        mount_tag.set_hexpand(True)
        top.append(mount_tag)

        storage_btn = add_classes(Gtk.Button(), "flat")
        storage_btn.set_tooltip_text("Inspect storage breakdown")
        st_inner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        st_inner.append(glyph_icon("storage", style.ACCENT, 13))
        st_inner.append(make_label("Storage", "accent"))
        storage_btn.set_child(st_inner)
        storage_btn.connect("clicked", lambda _b, v=vol: self.open_storage(v))
        top.append(storage_btn)
        info.append(top)

        bar = Gtk.LevelBar.new_for_interval(0.0, 1.0)
        bar.set_value(max(0.0, min(1.0, vol.fraction_used)))
        if vol.nearly_full:
            bar.add_offset_value("full", 1.0)
        info.append(bar)

        cap = f"{fsops.human_size(vol.free)} free of {fsops.human_size(vol.total)}  ·  {vol.fstype}"
        info.append(make_label(cap, "warn" if vol.nearly_full else "dim"))
        card.append(info)

        click = Gtk.GestureClick()
        click.connect("pressed", lambda _g, n_press, _x, _y, p=vol.point: self.navigate(p) if n_press == 2 else None)
        card.add_controller(click)
        return card

    def _render_directory(self, path):
        if not os.path.exists(path):
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
            box.set_valign(Gtk.Align.CENTER)
            box.set_halign(Gtk.Align.CENTER)
            box.set_vexpand(True)
            box.append(svg_image(icons.folder_svg("red", "folder", 64), 64))
            box.append(make_label(f"“{os.path.basename(path) or path}” does not exist yet.", "vf-empty", xalign=0.5))
            create_btn = add_classes(Gtk.Button(label="Create Folder"), "suggested")
            create_btn.set_halign(Gtk.Align.CENTER)
            create_btn.connect("clicked", lambda *_: self._create_missing_dir(path))
            box.append(create_btn)
            self.main_host.append(box)
            return
        try:
            entries = fsops.list_dir(path, show_hidden=self.config.get("show_hidden", False))
        except OSError as err:
            err_lbl = make_label(f"Couldn't open folder: {err.strerror or err}", "vf-error", xalign=0.5)
            err_lbl.set_vexpand(True)
            err_lbl.set_valign(Gtk.Align.CENTER)
            self.main_host.append(err_lbl)
            return
        entries = fsops.sort_entries(entries, self.config.get("sort", "name"),
                                     bool(self.config.get("sort_reverse")))
        if self.config.get("view") == "columns":
            self.current_entries = entries
            self._render_columns_view(path, entries)
        else:
            self._render_entries(entries, empty_text="This folder is empty.")

    def _create_missing_dir(self, path):
        try:
            Path(path).mkdir(parents=True, exist_ok=True)
            self.refresh()
        except OSError as err:
            self._show_banner(str(err.strerror or err))

    def _render_entries(self, entries, empty_text="No items."):
        self.current_entries = list(entries)
        if not entries:
            empty = make_label(empty_text, "vf-empty", xalign=0.5)
            empty.set_vexpand(True)
            empty.set_valign(Gtk.Align.CENTER)
            self.main_host.append(empty)
            return
        if self.config.get("view") == "list":
            self._render_list_view(entries)
        else:
            self._render_icon_grid(entries)

    def _render_icon_grid(self, entries):
        scroll = Gtk.ScrolledWindow()
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        flow = Gtk.FlowBox()
        flow.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        flow.set_valign(Gtk.Align.START)          # a tile is as high as its picture, not as the window
        flow.set_max_children_per_line(9)
        flow.set_min_children_per_line(2)
        flow.set_column_spacing(10)
        flow.set_row_spacing(10)
        flow.set_margin_top(12)
        flow.set_margin_bottom(12)
        flow.set_margin_start(14)
        flow.set_margin_end(14)
        self._active_flow = flow

        for entry in entries:
            tile = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
            tile.set_size_request(108, 102)
            tile.set_margin_top(6)
            tile.set_margin_bottom(4)
            tile.append(entry_visual(entry, self.home, self.dirs, self.config, 54))
            item_tags = self.tag_store.get(entry.path)
            if item_tags:
                tile.append(tag_dots_widget(item_tags, 9))
            lbl = make_label(entry.name, "vf-item-label", xalign=0.5, wrap=True,
                             ellipsize=Pango.EllipsizeMode.MIDDLE, max_chars=15)
            lbl.set_lines(2)
            lbl.set_justify(Gtk.Justification.CENTER)
            tile.append(lbl)

            child = Gtk.FlowBoxChild()
            child._vf_entry = entry
            child.set_child(tile)
            self._attach_activate_clicks(child, entry.path, entry.is_dir, entry)
            flow.append(child)
            if entry.path in self.tab.selected:
                flow.select_child(child)

        flow.connect("selected-children-changed", self._on_flow_selection)
        scroll.set_child(flow)
        self.main_host.append(scroll)

    def _on_flow_selection(self, flow):
        self.tab.selected = [c._vf_entry.path for c in flow.get_selected_children() if hasattr(c, "_vf_entry")]
        self._sync_action_sensitivity()
        self._update_status()
        self._update_preview()

    def _render_list_view(self, entries):
        hdr = add_classes(Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10), "vf-details-header")
        for key, title, expand, width in (
            ("name", "NAME", True, -1),
            ("modified", "DATE MODIFIED", False, 145),
            ("kind", "KIND", False, 110),
            ("size", "SIZE", False, 95),
        ):
            arrow = (" ▲" if not self.config.get("sort_reverse") else " ▼") if self.config.get("sort") == key else ""
            btn = add_classes(Gtk.Button(label=title + arrow), "flat")
            btn.set_hexpand(expand)
            if width > 0:
                btn.set_size_request(width, -1)
            btn.connect("clicked", lambda _b, k=key: self.set_sort(k))
            hdr.append(btn)
        self.main_host.append(hdr)

        scroll = Gtk.ScrolledWindow()
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        listbox = add_classes(Gtk.ListBox(), "vf-details")
        listbox.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        self._active_listbox = listbox

        for entry in entries:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row_box.append(entry_visual(entry, self.home, self.dirs, self.config, 22))
            name_lbl = make_label(entry.name, ellipsize=Pango.EllipsizeMode.MIDDLE)
            name_lbl.set_hexpand(True)
            row_box.append(name_lbl)

            item_tags = self.tag_store.get(entry.path)
            if item_tags:
                row_box.append(tag_dots_widget(item_tags, 10))

            mod_lbl = make_label(fsops.format_date(entry.mtime), "dim")
            mod_lbl.set_size_request(145, -1)
            row_box.append(mod_lbl)

            kind_lbl = make_label(entry.kind_name, "dim")
            kind_lbl.set_size_request(110, -1)
            row_box.append(kind_lbl)

            size_text = "—" if entry.is_dir else fsops.human_size(entry.size)
            size_lbl = make_label(size_text, "dim", xalign=1.0)
            size_lbl.set_size_request(95, -1)
            row_box.append(size_lbl)

            row = Gtk.ListBoxRow()
            row._vf_entry = entry
            row.set_child(row_box)
            self._attach_activate_clicks(row, entry.path, entry.is_dir, entry)
            listbox.append(row)
            if entry.path in self.tab.selected:
                listbox.select_row(row)

        listbox.connect("selected-rows-changed", self._on_list_selection)
        scroll.set_child(listbox)
        self.main_host.append(scroll)

    def _on_list_selection(self, listbox):
        self.tab.selected = [r._vf_entry.path for r in listbox.get_selected_rows() if hasattr(r, "_vf_entry")]
        self._sync_action_sensitivity()
        self._update_status()
        self._update_preview()

    def _render_columns_view(self, path, current_entries):
        """Finder Miller columns: ancestor chain -> current folder -> selected subfolder."""
        hscroll = Gtk.ScrolledWindow()
        hscroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        hscroll.set_hexpand(True)
        hscroll.set_vexpand(True)
        strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        hscroll.set_child(strip)

        cur = Path(path)
        try:
            rel_parts = cur.relative_to(self.home).parts
            chain = [self.home]
            for part in rel_parts:
                chain.append(chain[-1] / part)
        except ValueError:
            anchor = Path(cur.anchor or "/")
            chain = [anchor]
            for part in cur.relative_to(anchor).parts:
                chain.append(chain[-1] / part)
        chain = chain[-4:]

        for idx, col_dir in enumerate(chain):
            is_last = idx == len(chain) - 1
            active_child = str(chain[idx + 1]) if not is_last else (self.tab.selected[0] if self.tab.selected else None)
            try:
                items = current_entries if is_last else fsops.sort_entries(
                    fsops.list_dir(col_dir, show_hidden=self.config.get("show_hidden", False)),
                    self.config.get("sort", "name"), bool(self.config.get("sort_reverse")),
                )
            except OSError:
                items = []
            strip.append(self._build_miller_column(items, active_child, is_current=is_last))

        # If selected item in current column is a directory, preview its children in one extra column!
        if self.tab.selected and len(self.tab.selected) == 1 and os.path.isdir(self.tab.selected[0]):
            try:
                sub_items = fsops.sort_entries(
                    fsops.list_dir(self.tab.selected[0], show_hidden=self.config.get("show_hidden", False)),
                    self.config.get("sort", "name"), bool(self.config.get("sort_reverse")),
                )
            except OSError:
                sub_items = []
            strip.append(self._build_miller_column(sub_items, None, is_current=False, child_column=True))

        self.main_host.append(hscroll)

    def _build_miller_column(self, entries, highlighted_path, is_current=False, child_column=False):
        col_scroll = add_classes(Gtk.ScrolledWindow(), "vf-column")
        col_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        col_scroll.set_vexpand(True)
        col_scroll.set_size_request(235, -1)
        lb = Gtk.ListBox()
        lb.set_selection_mode(Gtk.SelectionMode.SINGLE)

        for entry in entries:
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            row_box.append(entry_visual(entry, self.home, self.dirs, self.config, 18))
            lbl = make_label(entry.name, ellipsize=Pango.EllipsizeMode.END)
            lbl.set_hexpand(True)
            row_box.append(lbl)
            item_tags = self.tag_store.get(entry.path)
            if item_tags:
                row_box.append(tag_dots_widget(item_tags, 8))
            if entry.is_dir:
                row_box.append(glyph_icon("chevron", style.DIM, 12))
            row = Gtk.ListBoxRow()
            row._vf_entry = entry
            row.set_child(row_box)
            self._attach_activate_clicks(row, entry.path, entry.is_dir, entry)
            lb.append(row)
            if highlighted_path and entry.path == highlighted_path:
                lb.select_row(row)

        def _on_pick(_lb, row):
            if row is None or not hasattr(row, "_vf_entry"):
                return
            picked = row._vf_entry
            if is_current:
                if self.tab.selected != [picked.path]:
                    self.tab.selected = [picked.path]
                    self.refresh()
            elif child_column:
                if picked.is_dir:
                    self.navigate(picked.path)
                else:
                    self.navigate(str(Path(picked.path).parent))
                    self.select_paths([picked.path])
            else:
                if picked.is_dir and picked.path != highlighted_path:
                    self.navigate(picked.path)

        lb.connect("row-selected", _on_pick)
        col_scroll.set_child(lb)
        return col_scroll

    def _render_trash(self):
        self.trash_items = trash.list_trash(self.home)
        top = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        top.set_margin_top(10)
        top.set_margin_start(16)
        top.set_margin_end(16)
        top.append(glyph_icon("trash", "gray", 18))
        top.append(make_label("Trash — items moved here are never deleted automatically.", "dim"))
        self.main_host.append(top)

        if not self.trash_items:
            empty = make_label("Trash is empty.", "vf-empty", xalign=0.5)
            empty.set_vexpand(True)
            empty.set_valign(Gtk.Align.CENTER)
            self.main_host.append(empty)
            return

        scroll = Gtk.ScrolledWindow()
        scroll.set_hexpand(True)
        scroll.set_vexpand(True)
        lb = add_classes(Gtk.ListBox(), "vf-details")
        lb.set_selection_mode(Gtk.SelectionMode.MULTIPLE)
        for item in self.trash_items:
            entry = fsops.entry_for(item.trashed) or fsops.Entry(item.name, item.trashed, False)
            row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row_box.append(entry_visual(entry, self.home, self.dirs, self.config, 22))
            name_lbl = make_label(Path(item.original).name, ellipsize=Pango.EllipsizeMode.MIDDLE)
            name_lbl.set_size_request(210, -1)
            row_box.append(name_lbl)
            orig_lbl = make_label(item.original, "dim", ellipsize=Pango.EllipsizeMode.MIDDLE)
            orig_lbl.set_hexpand(True)
            row_box.append(orig_lbl)
            row_box.append(make_label(fsops.format_date(item.deleted), "dim"))
            restore_one = Gtk.Button(label="Restore")
            restore_one.connect("clicked", lambda _b, it=item: self._do_restore([it]))
            row_box.append(restore_one)
            row = Gtk.ListBoxRow()
            row._vf_trash = item
            row.set_child(row_box)
            lb.append(row)
            self.current_entries.append(entry)

        def _sel(_lb):
            self.tab.selected = [r._vf_trash.trashed for r in lb.get_selected_rows() if hasattr(r, "_vf_trash")]
            self._sync_action_sensitivity()
            self._update_status()

        lb.connect("selected-rows-changed", _sel)
        scroll.set_child(lb)
        self.main_host.append(scroll)

    def _render_network(self):
        shares = drives.network_places(self._mounts())
        if not shares:
            box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
            box.set_valign(Gtk.Align.CENTER)
            box.set_halign(Gtk.Align.CENTER)
            box.set_vexpand(True)
            box.append(glyph_icon("network", "blue", 44))
            box.append(make_label("No network shares are mounted right now.", "vf-empty", xalign=0.5))
            box.append(make_label("Mounted SMB, NFS and SFTP shares appear here automatically.", "dim", xalign=0.5))
            self.main_host.append(box)
            return
        flow = Gtk.FlowBox()
        flow.set_margin_top(14)
        flow.set_margin_start(16)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        for source, point in shares:
            btn = Gtk.Button()
            row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
            row.append(svg_image(icons.drive_svg("network", 42), 42))
            col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
            col.append(make_label(source))
            col.append(make_label(point, "dim"))
            row.append(col)
            btn.set_child(row)
            btn.connect("clicked", lambda _b, p=point: self.navigate(p))
            flow.append(btn)
        self.main_host.append(flow)

    def _attach_activate_clicks(self, widget, path, is_dir, entry=None):
        click = Gtk.GestureClick()

        def _pressed(_gesture, n_press, _x, _y):
            if n_press == 1 and self.location == places.THIS_PC and entry is not None:
                self.tab.selected = [path]
                self._sync_action_sensitivity()
                self._update_status()
                self._update_preview()
            elif n_press == 2:
                self.activate_path(path, is_dir)

        click.connect("pressed", _pressed)
        widget.add_controller(click)

    def activate_path(self, path, is_dir=None):
        if is_dir is None:
            is_dir = os.path.isdir(path)
        if is_dir:
            self.navigate(path)
            return
        recents.add_recent_xbel(self.home, path)
        try:
            subprocess.Popen(["/usr/bin/xdg-open", path],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            self._show_banner(f"Recorded open: {os.path.basename(path)}")

    # --- Preview, Status, Actions & Safe Trash Dialogs ---

    def _update_preview(self):
        if not self.config.get("preview"):
            return
        clear_box(self.preview_box)
        target_path = self.tab.selected[0] if self.tab.selected else (
            None if places.is_virtual(self.location) else self.location
        )
        entry = fsops.entry_for(target_path) if target_path else None
        if entry is None:
            self.preview_box.append(svg_image(icons.logo_svg(64), 64))
            self.preview_box.append(make_label(places.title_for(self.location, self.home), "name", xalign=0.5))
            self.preview_box.append(make_label("Select an item to inspect its details, tags and text preview.",
                                               "dim", xalign=0.5, wrap=True))
            return

        visual = entry_visual(entry, self.home, self.dirs, self.config, 88)
        visual.set_halign(Gtk.Align.CENTER)
        self.preview_box.append(visual)
        self.preview_box.append(make_label(entry.name, "name", xalign=0.5, wrap=True))
        self.preview_box.append(make_label(entry.kind_name, "dim", xalign=0.5))

        facts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        if entry.is_dir:
            cnt = fsops.folder_count(entry.path)
            size_line = f"{cnt} items" if cnt is not None else "Folder"
        else:
            size_line = fsops.human_size(entry.size)
        for k, v in (("Size", size_line),
                     ("Modified", fsops.format_date(entry.mtime)),
                     ("Location", os.path.dirname(entry.path) or "/")):
            line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            line.append(make_label(k + ":", "dim"))
            line.append(make_label(v, ellipsize=Pango.EllipsizeMode.MIDDLE))
            facts.append(line)
        self.preview_box.append(facts)

        # Interactive tag dots right in the preview pane
        tag_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        tag_row.set_halign(Gtk.Align.CENTER)
        cur_tags = set(self.tag_store.get(entry.path))
        for tag_name in tags.TAGS:
            b = add_classes(Gtk.Button(), "flat", "toggled" if tag_name in cur_tags else "")
            b.set_tooltip_text(f"Tag: {tag_name}")
            b.set_child(svg_image(icons.tag_dot_svg(tag_name, 12), 12))
            b.connect("clicked", lambda _b, p=entry.path, t=tag_name: (self.tag_store.toggle(p, t), self.refresh()))
            tag_row.append(b)
        self.preview_box.append(tag_row)

        if not entry.is_dir and entry.size > 0:
            snippet = fsops.read_text_preview(entry.path, limit=1200)
            if snippet:
                sc = Gtk.ScrolledWindow()
                sc.set_vexpand(True)
                sc.set_min_content_height(110)
                sc.set_child(make_label(snippet.strip()[:900], "mono", wrap=True))
                self.preview_box.append(sc)

        open_btn = add_classes(Gtk.Button(label="Open"), "suggested")
        open_btn.connect("clicked", lambda _b, p=entry.path, d=entry.is_dir: self.activate_path(p, d))
        self.preview_box.append(open_btn)

    def _update_status(self):
        selected_entries = [e for e in self.current_entries if e.path in set(self.tab.selected)]
        free = None
        probe = self.home if places.is_virtual(self.location) else self.location
        try:
            _, free, _ = drives.usage(probe if os.path.exists(probe) else self.home)
        except OSError:
            free = None
        self.status_label.set_text(fsops.status_text(len(self.current_entries), selected_entries, free))

        cur_view = self.config.get("view", "icons")
        for key, btn in self.view_buttons.items():
            if key == cur_view:
                btn.add_css_class("toggled")
            else:
                btn.remove_css_class("toggled")
        if self.config.get("preview"):
            self.preview_toggle_btn.add_css_class("toggled")
        else:
            self.preview_toggle_btn.remove_css_class("toggled")

    def _sync_action_sensitivity(self):
        loc = self.location
        in_dir = not places.is_virtual(loc) and os.path.isdir(loc)
        in_trash = loc == places.TRASH
        has_sel = bool(self.tab.selected)

        self.back_btn.set_sensitive(self.tab.history.can_back)
        self.forward_btn.set_sensitive(self.tab.history.can_forward)
        self.up_btn.set_sensitive(fsops.parent(loc, self.home) is not None)

        self.new_menu_btn.set_sensitive(in_dir)
        self.cut_btn.set_sensitive(has_sel and not in_trash)
        self.copy_btn.set_sensitive(has_sel and not in_trash)
        self.paste_btn.set_sensitive(bool(self.clipboard_items) and in_dir)
        self.tags_menu_btn.set_sensitive(has_sel and not in_trash)
        self.trash_btn.set_visible(not in_trash)
        self.trash_btn.set_sensitive(has_sel and not in_trash and loc != places.THIS_PC)
        self.restore_btn.set_visible(in_trash)
        self.restore_btn.set_sensitive(has_sel and in_trash)

    def select_paths(self, paths):
        self.tab.selected = list(paths)
        self.refresh()

    def select_all(self):
        self.select_paths([e.path for e in self.current_entries])

    def clip_selection(self, mode):
        if not self.tab.selected:
            return
        self.clipboard_items = (mode, list(self.tab.selected))
        verb = "Cut" if mode == "move" else "Copied"
        self._show_banner(f"{verb} {len(self.tab.selected)} item(s)")
        self._sync_action_sensitivity()

    def paste_here(self):
        if not self.clipboard_items or places.is_virtual(self.location):
            return
        if getattr(self, "pasting", False):
            self._show_banner("Still copying. Please wait.")
            return
        mode, sources = self.clipboard_items
        destination = self.location
        self.pasting = True
        self.banner_label.set_text("Moving…" if mode == "move" else "Copying…")    # stays until it is done

        def work():
            try:
                result = fsops.paste(sources, destination, mode=mode)
            except (OSError, ValueError) as err:
                result = err
            GLib.idle_add(self._pasted, mode, destination, result)

        # Not a daemon thread: closing the window lets a copy finish instead of cutting it off.
        threading.Thread(target=work).start()

    def _pasted(self, mode, destination, done):
        self.pasting = False
        if isinstance(done, Exception):
            self._show_banner(str(getattr(done, "strerror", None) or done))
            self.refresh()
            return
        self._show_banner("Done")
        if mode == "move":
            for old, new in done:
                self.tag_store.moved(old, new)
            self.clipboard_items = None
        if self.location == destination:
            self.tab.selected = [new for _, new in done]
        self.refresh()

    def toggle_tag_on_selected(self, tag_name):
        for path in self.tab.selected:
            self.tag_store.toggle(path, tag_name)
        self.refresh()

    def request_new_folder(self):
        if places.is_virtual(self.location):
            return
        suggested = fsops.unique_name(self.location, "New folder")
        self._prompt_text("New Folder", suggested, "Create", lambda name: self._do_create(name, is_dir=True))

    def request_new_text_file(self):
        if places.is_virtual(self.location):
            return
        suggested = fsops.unique_name(self.location, "New text file.txt")
        self._prompt_text("New Text File", suggested, "Create", lambda name: self._do_create(name, is_dir=False))

    def _do_create(self, name, is_dir=True):
        if not fsops.valid_name(name):
            self._show_banner("Invalid name.")
            return
        try:
            created = fsops.new_folder(self.location, name) if is_dir else fsops.new_text_file(self.location, name)
            self.tab.selected = [created]
            self.refresh()
        except OSError as err:
            self._show_banner(str(err.strerror or err))

    def request_rename_selected(self):
        if len(self.tab.selected) != 1 or places.is_virtual(self.location):
            return
        target = self.tab.selected[0]
        self._prompt_text("Rename", os.path.basename(target), "Rename", lambda new_name: self._do_rename(target, new_name))

    def _do_rename(self, target, new_name):
        try:
            renamed = fsops.rename(target, new_name)
            self.tag_store.moved(target, renamed)
            self.tab.selected = [renamed]
            self.refresh()
        except (OSError, ValueError) as err:
            self._show_banner(str(err))

    def request_trash_selected(self):
        """Always shows a confirmation dialog; never deletes permanently."""
        targets = [p for p in self.tab.selected if os.path.lexists(p)]
        if not targets or self.location in (places.TRASH, places.THIS_PC):
            return None
        return self.confirm_trash_dialog(targets)

    def confirm_trash_dialog(self, targets):
        dlg = Gtk.Window(title="Move to Trash", transient_for=self, modal=True)
        dlg.set_default_size(420, -1)
        dlg.set_resizable(False)
        box = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12), "vf-dialog")
        dlg.set_child(box)

        head = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        head.append(glyph_icon("trash", "red", 28))
        names = ", ".join(f"“{os.path.basename(p)}”" for p in targets[:3])
        if len(targets) > 3:
            names += f" and {len(targets) - 3} more"
        title = f"Move {names} to the Trash?"
        col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        col.append(make_label(title, wrap=True))
        col.append(make_label("Items in the Trash are never deleted permanently by default — you can restore them "
                              "from the Trash section in the sidebar.", "dim", wrap=True))
        head.append(col)
        box.append(head)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)
        cancel_btn = Gtk.Button(label="Cancel")
        confirm_btn = add_classes(Gtk.Button(label="Move to Trash"), "suggested")
        cancel_btn.connect("clicked", lambda *_: dlg.close())

        def _confirm(*_a):
            dlg.close()
            self._execute_trash(targets)

        confirm_btn.connect("clicked", _confirm)
        btns.append(cancel_btn)
        btns.append(confirm_btn)
        box.append(btns)

        dlg.cancel_button = cancel_btn
        dlg.confirm_button = confirm_btn
        self.last_dialog = dlg
        dlg.present()
        return dlg

    def _execute_trash(self, targets):
        errors = []
        for path in targets:
            try:
                item = trash.move_to_trash(path, home=self.home)
                self.tag_store.forget(item.original)
            except OSError as err:
                errors.append(str(err))
        self.tab.selected.clear()
        self.refresh()
        if errors:
            self._show_banner(errors[0])

    def restore_selected_trash(self):
        chosen = set(self.tab.selected)
        items = [it for it in self.trash_items if it.trashed in chosen]
        if items:
            self._do_restore(items)

    def _do_restore(self, items):
        for item in items:
            try:
                trash.restore(item)
            except OSError as err:
                self._show_banner(str(err.strerror or err))
        self.tab.selected.clear()
        self.refresh()

    def _prompt_text(self, title, initial, action_label, on_submit):
        dlg = Gtk.Window(title=title, transient_for=self, modal=True)
        dlg.set_default_size(360, -1)
        dlg.set_resizable(False)
        box = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10), "vf-dialog")
        dlg.set_child(box)
        box.append(make_label(title, "vf-group-title"))
        entry = Gtk.Entry()
        entry.set_text(initial)
        box.append(entry)

        btns = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        btns.set_halign(Gtk.Align.END)
        cancel = Gtk.Button(label="Cancel")
        ok = add_classes(Gtk.Button(label=action_label), "suggested")
        cancel.connect("clicked", lambda *_: dlg.close())

        def _submit(*_a):
            val = entry.get_text().strip()
            dlg.close()
            if val:
                on_submit(val)

        ok.connect("clicked", _submit)
        entry.connect("activate", _submit)
        btns.append(cancel)
        btns.append(ok)
        box.append(btns)
        dlg.entry = entry
        dlg.confirm_button = ok
        self.last_dialog = dlg
        dlg.present()
        entry.grab_focus()
        stem, _ = fsops.split_ext(initial)
        entry.select_region(0, len(stem))
        return dlg

    def open_storage(self, volume=None):
        from . import storage_ui
        vols = self._volumes()
        chosen = volume or (vols[0] if vols else None)
        win = storage_ui.StorageWindow(
            volume=chosen,
            volumes=vols,
            home=self.home,
            mounts=self._mounts(),
            loop=self.loop,
            on_open_folder=lambda folder: (self.navigate(folder), self.present()),
        )
        win.present()
        return win

    def open_terminal_here(self):
        if places.is_virtual(self.location) or not os.path.isdir(self.location):
            return
        for term in ("/usr/bin/xterm", "/usr/bin/x-terminal-emulator"):
            if os.path.isfile(term):
                try:
                    subprocess.Popen([term], cwd=self.location)
                    return
                except OSError:
                    pass
        self._show_banner("No terminal emulator found.")

    def show_about(self):
        dlg = Gtk.Window(title="About Vortex Files", transient_for=self, modal=True)
        dlg.set_default_size(360, -1)
        dlg.set_resizable(False)
        box = add_classes(Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8), "vf-dialog")
        box.set_halign(Gtk.Align.FILL)
        dlg.set_child(box)
        logo = svg_image(icons.logo_svg(56), 56)
        logo.set_halign(Gtk.Align.CENTER)
        box.append(logo)
        box.append(make_label(f"Vortex Files {VERSION}", "vf-group-title", xalign=0.5))
        box.append(make_label("Windows 7 × Finder file manager for Vortex OS.\n"
                              "Red-glass chrome, real Linux volumes, safe Trash.",
                              "dim", xalign=0.5, wrap=True))
        ok = add_classes(Gtk.Button(label="Close"), "suggested")
        ok.set_halign(Gtk.Align.END)
        ok.connect("clicked", lambda *_: dlg.close())
        box.append(ok)
        self.last_dialog = dlg
        dlg.present()
        return dlg

    def _on_key(self, _controller, keyval, _keycode, state):
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        alt = bool(state & Gdk.ModifierType.ALT_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        focus = self.get_focus()
        in_entry = isinstance(focus, Gtk.Text) or isinstance(focus, Gtk.Entry) or isinstance(focus, Gtk.SearchEntry)

        if keyval == Gdk.KEY_Escape and self.editing_path:
            self.toggle_path_entry(False)
            return True
        if ctrl and keyval in (Gdk.KEY_l, Gdk.KEY_L):
            self.toggle_path_entry(True)
            return True
        if ctrl and keyval in (Gdk.KEY_f, Gdk.KEY_F):
            self.search_entry.grab_focus()
            return True
        if ctrl and keyval in (Gdk.KEY_t, Gdk.KEY_T):
            self.new_tab()
            return True
        if ctrl and keyval in (Gdk.KEY_w, Gdk.KEY_W):
            if len(self.tabs) > 1:
                self.close_tab(self.active_tab)
            else:
                self.close()
            return True
        if ctrl and keyval in (Gdk.KEY_h, Gdk.KEY_H):
            self.toggle_hidden()
            return True
        if ctrl and shift and keyval in (Gdk.KEY_n, Gdk.KEY_N):
            self.request_new_folder()
            return True
        if in_entry:
            return False
        if alt and keyval == Gdk.KEY_Left:
            self.go_back()
            return True
        if alt and keyval == Gdk.KEY_Right:
            self.go_forward()
            return True
        if alt and keyval == Gdk.KEY_Up:
            self.go_up()
            return True
        if ctrl and keyval in (Gdk.KEY_c, Gdk.KEY_C):
            self.clip_selection("copy")
            return True
        if ctrl and keyval in (Gdk.KEY_x, Gdk.KEY_X):
            self.clip_selection("move")
            return True
        if ctrl and keyval in (Gdk.KEY_v, Gdk.KEY_V):
            self.paste_here()
            return True
        if ctrl and keyval in (Gdk.KEY_a, Gdk.KEY_A):
            self.select_all()
            return True
        if keyval == Gdk.KEY_F2:
            self.request_rename_selected()
            return True
        if keyval == Gdk.KEY_F5 or (ctrl and keyval in (Gdk.KEY_r, Gdk.KEY_R)):
            self.refresh()
            return True
        if keyval == Gdk.KEY_Delete:
            self.request_trash_selected()
            return True
        return False
