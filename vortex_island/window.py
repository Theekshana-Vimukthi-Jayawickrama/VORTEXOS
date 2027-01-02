"""GTK4 top-center floating window, X11/Layer-Shell integration, and gesture controllers."""
import ctypes
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Callable, List, Optional, Tuple
import warnings

import cairo
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")
from gi.repository import Gdk, GLib, Gtk  # noqa: E402

try:
    gi.require_version("Gtk4LayerShell", "1.0")
    from gi.repository import Gtk4LayerShell  # type: ignore
except (ValueError, ImportError):
    Gtk4LayerShell = None

try:
    gi.require_version("GdkX11", "4.0")
    from gi.repository import GdkX11  # type: ignore
except (ValueError, ImportError):
    GdkX11 = None

from .activities import Activity, ActivityKind  # noqa: E402
from .animation import GEOMETRY_PRESETS, SpringMorph, is_reduced_motion, redraw_region  # noqa: E402
from .ipc import IslandServer
from .mpris import MprisProducer  # noqa: E402
from .render import IslandRenderer  # noqa: E402
from .state import IslandController, IslandSettings, IslandState  # noqa: E402
from .style import ISLAND_CSS, is_on_battery  # noqa: E402

CANVAS_WIDTH = 536
CANVAS_HEIGHT = 248
TOP_MARGIN = 6



def rounded_rect_strips(x, y, w, h, radius=None):
    """Approximate a rounded rectangle as horizontal strips for XShape.

    Without a compositor (VM / software rendering, where picom is
    deliberately not started) an alpha window renders its transparent
    canvas black. Clipping the window bounding shape to the pill makes
    everything outside the pill truly absent on every X11 setup, and is
    harmless when picom is compositing on a real GPU.
    """
    x, y, w, h = int(x), int(y), int(w), int(h)
    if w <= 0 or h <= 0:
        return []
    r = int(min(h // 2, w // 2) if radius is None else max(0, min(radius, h // 2, w // 2)))
    if r <= 1:
        return [(x, y, w, h)]
    strips = []
    step = 1  # 1px strips: smoothest 1-bit curve the fallback can draw
    for dy in range(0, r, step):
        # inset from circle equation at strip centre
        cy = dy + step / 2.0
        inset = int(round(r - (r * r - (r - cy) ** 2) ** 0.5))
        strips.append((x + inset, y + dy, max(1, w - 2 * inset), min(step, r - dy)))
        strips.append((x + inset, y + h - dy - min(step, r - dy),
                       max(1, w - 2 * inset), min(step, r - dy)))
    strips.append((x, y + r, w, h - 2 * r))
    return strips


class _XRectangle(ctypes.Structure):
    _fields_ = [("x", ctypes.c_short), ("y", ctypes.c_short),
                ("width", ctypes.c_ushort), ("height", ctypes.c_ushort)]

class _XWMHints(ctypes.Structure):
    _fields_ = [
        ("flags", ctypes.c_long),
        ("input", ctypes.c_int),
        ("initial_state", ctypes.c_int),
        ("icon_pixmap", ctypes.c_ulong),
        ("icon_window", ctypes.c_ulong),
        ("icon_x", ctypes.c_int),
        ("icon_y", ctypes.c_int),
        ("icon_mask", ctypes.c_ulong),
        ("window_group", ctypes.c_ulong),
    ]


class _X11Bridge:
    """Direct libX11 bridge for GTK4 top-center positioning, always-on-top, and no-focus hints."""

    def __init__(self) -> None:
        self.lib = None
        self.xext = None
        try:
            lib = ctypes.cdll.LoadLibrary("libX11.so.6")
            lib.XOpenDisplay.argtypes = [ctypes.c_char_p]
            lib.XOpenDisplay.restype = ctypes.c_void_p
            lib.XCloseDisplay.argtypes = [ctypes.c_void_p]
            lib.XInternAtom.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_int]
            lib.XInternAtom.restype = ctypes.c_ulong
            lib.XMoveWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int, ctypes.c_int]
            lib.XRaiseWindow.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
            lib.XChangeProperty.argtypes = [
                ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int,
            ]
            lib.XSetWMHints.argtypes = [ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(_XWMHints)]
            lib.XFlush.argtypes = [ctypes.c_void_p]
            self.lib = lib
            try:
                xext = ctypes.cdll.LoadLibrary("libXext.so.6")
                xext.XShapeCombineRectangles.argtypes = [
                    ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                    ctypes.c_int, ctypes.c_int, ctypes.POINTER(_XRectangle),
                    ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ]
                xext.XShapeCombineRectangles.restype = None
                xext.XShapeCombineMask.argtypes = [
                    ctypes.c_void_p, ctypes.c_ulong, ctypes.c_int,
                    ctypes.c_int, ctypes.c_int, ctypes.c_ulong, ctypes.c_int,
                ]
                xext.XShapeCombineMask.restype = None
                self.xext = xext
            except OSError:
                self.xext = None
        except OSError:
            self.lib = None
        self._dpy: Optional[int] = None

    def _display(self) -> Optional[int]:
        if self.lib is None:
            return None
        if self._dpy is None:
            dpy_name = os.environ.get("DISPLAY")
            self._dpy = self.lib.XOpenDisplay(dpy_name.encode() if dpy_name else None)
        return self._dpy

    def configure_window(self, xid: int, x: int, y: int, accept_focus: bool = False) -> None:
        dpy = self._display()
        if not dpy or not xid:
            return
        lib = self.lib
        xa_atom = 4
        xa_cardinal = 6
        prop_replace = 0

        # Window type DOCK keeps IceWM / X11 WMs borderless, above normal apps, and blurred by picom.
        wm_type = lib.XInternAtom(dpy, b"_NET_WM_WINDOW_TYPE", 0)
        type_dock = lib.XInternAtom(dpy, b"_NET_WM_WINDOW_TYPE_DOCK", 0)
        atoms_type = (ctypes.c_ulong * 1)(type_dock)
        lib.XChangeProperty(dpy, xid, wm_type, xa_atom, 32, prop_replace, atoms_type, 1)

        wm_state = lib.XInternAtom(dpy, b"_NET_WM_STATE", 0)
        state_atoms = (ctypes.c_ulong * 4)(
            lib.XInternAtom(dpy, b"_NET_WM_STATE_ABOVE", 0),
            lib.XInternAtom(dpy, b"_NET_WM_STATE_STICKY", 0),
            lib.XInternAtom(dpy, b"_NET_WM_STATE_SKIP_TASKBAR", 0),
            lib.XInternAtom(dpy, b"_NET_WM_STATE_SKIP_PAGER", 0),
        )
        lib.XChangeProperty(dpy, xid, wm_state, xa_atom, 32, prop_replace, state_atoms, 4)

        # Blur region is set per-frame to the pill rect (set_blur_region);
        # a whole-window request would blur the transparent canvas too.

        # Never steal focus from games / active windows when compact.
        hints = _XWMHints()
        hints.flags = 1  # InputHint
        hints.input = 1 if accept_focus else 0
        lib.XSetWMHints(dpy, xid, ctypes.byref(hints))

        lib.XMoveWindow(dpy, xid, int(x), int(y))
        lib.XRaiseWindow(dpy, xid)
        lib.XFlush(dpy)

    def shape_window(self, xid: int, rects) -> None:
        """Clip window bounding shape to rects (pill only, no black canvas)."""
        dpy = self._display()
        if not dpy or not xid or self.xext is None:
            return
        strips = []
        for (rx, ry, rw, rh) in rects:
            strips.extend(rounded_rect_strips(rx, ry, rw, rh))
        if not strips:
            strips = [(0, 0, 1, 1)]
        arr = (_XRectangle * len(strips))(
            *[_XRectangle(int(a), int(b), int(c), int(d)) for a, b, c, d in strips]
        )
        # ShapeBounding=0, ShapeSet=0, ordering Unsorted=0 (strips overlap/interleave)
        self.xext.XShapeCombineRectangles(dpy, xid, 0, 0, 0, arr, len(strips), 0, 0)
        self.lib.XFlush(dpy)

    def clear_shape(self, xid: int) -> None:
        """Remove the bounding shape: compositor alpha draws the AA edge."""
        dpy = self._display()
        if not dpy or not xid or self.xext is None:
            return
        # ShapeBounding=0, mask None=0, ShapeSet=0
        self.xext.XShapeCombineMask(dpy, xid, 0, 0, 0, 0, 0)
        self.lib.XFlush(dpy)

    def set_blur_region(self, xid: int, rects) -> None:
        """Ask the compositor to blur only behind the pill rects."""
        dpy = self._display()
        if not dpy or not xid:
            return
        flat = []
        for (rx, ry, rw, rh) in rects:
            flat.extend([int(rx), int(ry), int(rw), int(rh)])
        if not flat:
            return
        atom = self.lib.XInternAtom(dpy, b"_KDE_NET_WM_BLUR_BEHIND_REGION", 0)
        arr = (ctypes.c_ulong * len(flat))(*flat)
        self.lib.XChangeProperty(dpy, xid, atom, 6, 32, 0, arr, len(flat))
        self.lib.XFlush(dpy)

    def move_top_center(self, xid: int, x: int, y: int) -> None:
        dpy = self._display()
        if not dpy or not xid:
            return
        self.lib.XMoveWindow(dpy, xid, int(x), int(y))
        self.lib.XRaiseWindow(dpy, xid)
        self.lib.XFlush(dpy)

    def close(self) -> None:
        if self.lib is not None and self._dpy:
            try:
                self.lib.XCloseDisplay(self._dpy)
            except OSError:
                pass
            self._dpy = None


def default_open_app(activity: Activity) -> None:
    """Launch the owning Vortex window or app command for an expanded activity."""
    repo_shell = Path(__file__).resolve().parent.parent / "vortex_shell.py"
    sys_shell = Path("/usr/local/lib/vortex/vortex_shell.py")
    shell_script = sys_shell if sys_shell.is_file() else repo_shell

    argv: List[str] = list(activity.app_cmd)
    if not argv:
        if activity.kind == ActivityKind.TRAINING:
            argv = [sys.executable, str(shell_script), "modes", "ai"]
        elif activity.kind == ActivityKind.STREAMING:
            argv = [sys.executable, str(shell_script), "modes"]
        elif activity.kind == ActivityKind.TRANSFER:
            argv = ["/usr/bin/pcmanfm"]
        elif activity.kind == ActivityKind.SYSTEM:
            page = "network" if activity.subkind in ("network", "vpn") else "power"
            argv = [sys.executable, str(shell_script), "settings", page]
        elif activity.kind == ActivityKind.NOTIFICATION:
            argv = [sys.executable, str(shell_script), "quick"]
        elif activity.kind == ActivityKind.MUSIC:
            argv = ["/usr/bin/vlc"]
        else:
            argv = [sys.executable, str(shell_script), "start"]

    try:
        subprocess.Popen(
            argv,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def install_island_css() -> None:
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    if hasattr(provider, "load_from_bytes"):
        provider.load_from_bytes(GLib.Bytes.new(ISLAND_CSS))
    else:
        provider.load_from_data(ISLAND_CSS)
    Gtk.StyleContext.add_provider_for_display(
        display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 10
    )


class IslandWindow(Gtk.Window):
    """Top-center floating Liquid-Glass pill window for VORTEXOS.

    Plain Gtk.Window so xdg-desktop-portal is not started.
    """

    def __init__(
        self,
        controller: Optional[IslandController] = None,
        server: Optional[IslandServer] = None,
        backdrop: Optional[cairo.ImageSurface] = None,
        on_close: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__(title="Vortex Island")
        install_island_css()
        self.add_css_class("vortex-island")
        self.set_decorated(False)
        self.set_resizable(False)
        self.set_focusable(True)
        self.set_default_size(CANVAS_WIDTH, CANVAS_HEIGHT)

        self._on_close = on_close
        self._x11 = _X11Bridge()
        self._using_layer_shell = False
        self._window_origin: Tuple[int, int] = (0, TOP_MARGIN)

        # Layer-shell on Wayland compositors if supported; otherwise X11/GTK4 fallback.
        if Gtk4LayerShell is not None:
            try:
                if Gtk4LayerShell.is_supported():
                    Gtk4LayerShell.init_for_window(self)
                    Gtk4LayerShell.set_namespace(self, "vortex-island")
                    Gtk4LayerShell.set_layer(self, Gtk4LayerShell.Layer.OVERLAY)
                    Gtk4LayerShell.set_anchor(self, Gtk4LayerShell.Edge.TOP, True)
                    Gtk4LayerShell.set_margin(self, Gtk4LayerShell.Edge.TOP, TOP_MARGIN)
                    Gtk4LayerShell.set_keyboard_mode(self, Gtk4LayerShell.KeyboardMode.NONE)
                    self._using_layer_shell = True
            except Exception:
                self._using_layer_shell = False

        self.controller = controller or IslandController(on_open_app=default_open_app)
        if self.controller.on_open_app is None:
            self.controller.on_open_app = default_open_app
        prev_action = self.controller.on_action
        def _on_action(activity, action_id, _prev=prev_action):
            # Real MPRIS players get real transport commands.
            if activity is not None and str(activity.id).startswith("mpris-"):
                self.mpris.control(str(activity.id), action_id)
            if _prev is not None:
                _prev(activity, action_id)
        self.controller.on_action = _on_action
        prev_change = self.controller.on_change
        self.controller.on_change = lambda ctrl: (
            prev_change(ctrl) if prev_change else None,
            self._on_controller_change(),
        )

        reduced = is_reduced_motion(self.controller.settings.reduced_motion)
        gtk_settings = Gtk.Settings.get_default()
        if gtk_settings is not None and not gtk_settings.get_property("gtk-enable-animations"):
            reduced = True
        self.morph = SpringMorph(reduced_motion=reduced)
        self.renderer = IslandRenderer()
        if backdrop is not None:
            self.renderer.set_backdrop(backdrop)

        self.server = server
        self._io_watch_id: int = 0
        self._tick_id: int = 0
        self._last_frame_us: int = 0
        self._wave_phase: float = 0.0
        self._deadline_timer_id: int = 0
        self._clock_timer_id: int = 0
        self._menu_popover: Optional[Gtk.Popover] = None
        self._drag_active: bool = False
        self._drag_consumed: bool = False
        self._last_shape = None
        self._last_preset = None
        self._mpris_timer_id: int = 0
        self.mpris = MprisProducer(self.controller)

        # Drawing surface
        self.area = Gtk.DrawingArea()
        self.area.set_content_width(CANVAS_WIDTH)
        self.area.set_content_height(CANVAS_HEIGHT)
        self.area.set_draw_func(self._on_draw)
        self.set_child(self.area)

        self._attach_controllers()
        self.connect("realize", self._on_realize)
        self.connect(" unrealize" if False else "unrealize", self._on_unrealize)
        self.connect("close-request", self._on_close_request)

        if self.server is not None:
            self._io_watch_id = GLib.io_add_watch(
                self.server.fileno(),
                GLib.IOCondition.IN,
                self._on_socket_ready,
            )

        self._sync_morph_targets(immediate=True)
        self._schedule_clock_minute_tick()
        if os.environ.get("VORTEX_ISLAND_NO_MPRIS") != "1" and self.mpris.available:
            self._mpris_timer_id = GLib.timeout_add(1000, self._on_mpris_poll)

    # --- GTK4 event controllers ---------------------------------------------
    def _attach_controllers(self) -> None:
        motion = Gtk.EventControllerMotion()
        motion.connect("enter", self._on_pointer_move)
        motion.connect("motion", self._on_pointer_move)
        motion.connect("leave", self._on_pointer_leave)
        self.area.add_controller(motion)

        click = Gtk.GestureClick()
        click.set_button(1)
        click.connect("released", self._on_left_click)
        self.area.add_controller(click)

        right_click = Gtk.GestureClick()
        right_click.set_button(3)
        right_click.connect("pressed", self._on_context_trigger)
        self.area.add_controller(right_click)

        long_press = Gtk.GestureLongPress()
        long_press.connect("pressed", self._on_long_press)
        self.area.add_controller(long_press)

        drag = Gtk.GestureDrag()
        drag.connect("drag-begin", self._on_drag_begin)
        drag.connect("drag-update", self._on_drag_update)
        drag.connect("drag-end", self._on_drag_end)
        self.area.add_controller(drag)

        key_ctrl = Gtk.EventControllerKey()
        key_ctrl.connect("key-pressed", self._on_key_pressed)
        self.add_controller(key_ctrl)

    def _on_pointer_move(self, _ctrl: Gtk.EventControllerMotion, x: float, y: float) -> None:
        hit = self.renderer.hit_test(x, y)
        inside = hit is not None
        new_hover_hit = (hit.kind, hit.target_id) if hit else None
        if new_hover_hit != self.renderer.hovered_hit:
            self.renderer.hovered_hit = new_hover_hit
            self.area.queue_draw()
        self.controller.set_hover(inside)

    def _on_pointer_leave(self, _ctrl: Gtk.EventControllerMotion) -> None:
        self.renderer.hovered_hit = None
        self.controller.set_hover(False)
        self.area.queue_draw()

    def _on_left_click(self, _gesture: Gtk.GestureClick, _n_press: int, x: float, y: float) -> None:
        if self._drag_consumed:
            self._drag_consumed = False
            return
        hit = self.renderer.hit_test(x, y)
        if hit is None:
            if self.controller.state == IslandState.EXPANDED:
                self.controller.collapse()
            return

        if hit.kind == "satellite":
            self.controller.promote(hit.target_id, expand=True)
            return
        if hit.kind == "collapse":
            self.controller.collapse()
            return
        if hit.kind == "action":
            self.controller.trigger_action(hit.target_id)
            return
        if hit.kind == "promote":
            self.controller.promote(hit.target_id, expand=True)
            return
        if hit.kind == "open_app":
            if self.controller.primary is not None:
                self.controller.open_primary_app()
            else:
                default_open_app(Activity(id="idle", kind=ActivityKind.TRAINING if hit.target_id == "modes" else ActivityKind.SYSTEM))
                self.controller.collapse()
            return
        if hit.kind == "main":
            if self.controller.state == IslandState.EXPANDED:
                self.controller.open_primary_app()
            else:
                self.controller.expand()

    def _on_context_trigger(self, _gesture: Gtk.GestureClick, _n_press: int, x: float, y: float) -> None:
        if self.renderer.hit_test(x, y) is not None:
            self._show_quick_actions_menu(x, y)

    def _on_long_press(self, _gesture: Gtk.GestureLongPress, x: float, y: float) -> None:
        if self.renderer.hit_test(x, y) is not None:
            self._drag_consumed = True
            self._show_quick_actions_menu(x, y)

    def _on_drag_begin(self, _gesture: Gtk.GestureDrag, start_x: float, start_y: float) -> None:
        self._drag_active = self.renderer.hit_test(start_x, start_y) is not None
        self._drag_consumed = False

    def _on_drag_update(self, _gesture: Gtk.GestureDrag, dx: float, dy: float) -> None:
        if not self._drag_active:
            return
        if abs(dx) > 6.0 or abs(dy) > 6.0:
            self._drag_consumed = True
            self.morph.set_drag(dx, dy, immediate=True)
            self.area.queue_draw()

    def _on_drag_end(self, _gesture: Gtk.GestureDrag, dx: float, dy: float) -> None:
        if not self._drag_active:
            return
        self._drag_active = False
        self.morph.release_drag()
        # Drag-down or horizontal swipe dismisses activity / collapses island.
        if dy >= 32.0 or abs(dx) >= 48.0:
            self._drag_consumed = True
            self.controller.dismiss()
        self._ensure_tick_running()
        self.area.queue_draw()

    def _on_key_pressed(
        self,
        _ctrl: Gtk.EventControllerKey,
        keyval: int,
        _keycode: int,
        state: Gdk.ModifierType,
    ) -> bool:
        if keyval == Gdk.KEY_Escape:
            if self.controller.state == IslandState.EXPANDED:
                self.controller.collapse()
                return True
            return False

        # Configurable toggle shortcut (default <Control><Shift>i)
        ok, accel_key, accel_mods = Gtk.accelerator_parse(self.controller.settings.shortcut)
        if ok and accel_key:
            relevant = state & Gtk.accelerator_get_default_mod_mask()
            if Gdk.keyval_to_lower(keyval) == Gdk.keyval_to_lower(accel_key) and relevant == accel_mods:
                self.controller.toggle_expand()
                return True
        return False

    # --- Quick actions context menu -----------------------------------------
    def _show_quick_actions_menu(self, x: float, y: float) -> None:
        if self._menu_popover is not None:
            self._menu_popover.popdown()
            self._menu_popover.unparent()
            self._menu_popover = None

        pop = Gtk.Popover()
        pop.add_css_class("vortex-island-menu")
        pop.set_has_arrow(False)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 1, 1
        pop.set_pointing_to(rect)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
        primary = self.controller.primary

        def add_item(text: str, cb: Callable[[], None], danger: bool = False) -> None:
            btn = Gtk.Button(label=text)
            btn.set_halign(Gtk.Align.FILL)
            if danger:
                btn.add_css_class("danger")
            btn.connect("clicked", lambda *_: (pop.popdown(), cb()))
            box.append(btn)

        head = Gtk.Label(label=primary.title if (primary and primary.title) else "Vortex Island", xalign=0.0)
        head.add_css_class("menu-head")
        box.append(head)

        if primary is not None:
            for act_id, lbl in primary.quick_actions():
                add_item(lbl, lambda aid=act_id: self.controller.trigger_action(aid))
            add_item("Open Application", lambda: self.controller.open_primary_app())

        if self.controller.secondary is not None:
            sec = self.controller.secondary
            add_item(f"Switch to {sec.title or sec.kind.value.title()}", lambda: self.controller.promote(sec.id, expand=True))

        if self.controller.state == IslandState.EXPANDED:
            add_item("Collapse (Esc)", lambda: self.controller.collapse())
        else:
            add_item("Expand Island", lambda: self.controller.expand())
            if primary is not None:
                add_item("Minimal Dot Mode", lambda: self.controller.minimize())

        if primary is not None:
            add_item("Dismiss Activity", lambda: self.controller.dismiss(primary.id), danger=True)

        pop.set_child(box)
        pop.set_parent(self.area)
        self._menu_popover = pop
        pop.popup()

    # --- Geometry, spring tick, and input region ----------------------------
    def _preset_for_state(self) -> Tuple[str, Optional[float]]:
        st = self.controller.state
        if st == IslandState.HIDDEN:
            return "hidden", None
        if st == IslandState.EXPANDED:
            return ("expanded_multi" if self.controller.secondary is not None else "expanded"), None
        if st == IslandState.MINIMAL:
            if self.controller.secondary is not None:
                return "minimal_dual", None
            return "minimal_only", None
        if self.controller.primary is None:
            return "idle", None
        return "compact", None

    def _sync_morph_targets(self, immediate: bool = False) -> None:
        preset, w_override = self._preset_for_state()
        preset_changed = preset != self._last_preset
        self._last_preset = preset
        self.morph.configure_for(
            preset,
            hovered=self.controller.hovered,
            width_override=w_override,
            immediate=immediate,
        )
        if immediate:
            self.morph.snap()
        self._update_keyboard_and_focus_mode()
        self._ensure_tick_running()
        self._reschedule_deadline_timer()
        # Full-canvas damage on any preset change (expand/collapse):
        # partial damage left expanded pill unpainted under picom.
        self.area.queue_draw()
        if preset_changed:
            GLib.timeout_add(650, self._settle_redraw)

    def _on_controller_change(self) -> None:
        if self.server is not None:
            self.server.sync_state_file()
        self._sync_morph_targets(immediate=False)

    def _needs_waveform_animation(self) -> bool:
        top = self.controller.primary
        if top is None or top.kind != ActivityKind.MUSIC:
            return False
        if self.morph.reduced_motion or self.controller.state == IslandState.HIDDEN:
            return False
        playing = bool(top.metadata.get("playing", not top.paused))
        if not playing:
            return False
        # Battery-aware: on battery, animate waveform only while hovered or expanded (~0 idle CPU).
        if is_on_battery() and not (self.controller.hovered or self.controller.state == IslandState.EXPANDED):
            return False
        return True

    def _ensure_tick_running(self) -> None:
        want = self.morph.is_animating or self._needs_waveform_animation()
        if want and self._tick_id == 0:
            self._last_frame_us = 0
            self._tick_id = self.area.add_tick_callback(self._on_frame_tick)

    def _on_frame_tick(self, _widget: Gtk.Widget, frame_clock: Gdk.FrameClock) -> bool:
        now_us = frame_clock.get_frame_time()
        dt = ((now_us - self._last_frame_us) / 1_000_000.0) if self._last_frame_us else (1.0 / 60.0)
        self._last_frame_us = now_us
        dt = max(0.001, min(0.050, dt))

        still_morphing = self.morph.step(dt)
        want_wave = self._needs_waveform_animation()
        if want_wave:
            self._wave_phase += dt
        # Morphing frames damage the full canvas (expanded area must
        # repaint under picom use-damage); waveform-only frames keep
        # the cheap pill neighbourhood.
        region = redraw_region(still_morphing, self.renderer.pill_bounds)
        if region is None:
            self.area.queue_draw()
        else:
            self.area.queue_draw_area(*region)

        if not still_morphing and not want_wave:
            self._update_input_region()
            self._tick_id = 0
            self._last_frame_us = 0
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    def _settle_redraw(self) -> bool:
        # One full repaint after the spring settles, whatever damage
        # tracking did during the morph.
        self.area.queue_draw()
        self._update_input_region()
        return GLib.SOURCE_REMOVE

    def _on_mpris_poll(self) -> bool:
        try:
            self.mpris.poll()
        except Exception:
            pass
        return GLib.SOURCE_CONTINUE

    def _on_draw(self, _area: Gtk.DrawingArea, ctx: cairo.Context, width: int, height: int) -> None:
        # Clear surface to transparent RGBA first
        ctx.save()
        ctx.set_operator(cairo.OPERATOR_SOURCE)
        ctx.set_source_rgba(0.0, 0.0, 0.0, 0.0)
        ctx.paint()
        ctx.restore()

        self.renderer.draw(
            ctx,
            width,
            height,
            self.controller,
            self.morph.values(),
            window_origin=self._window_origin,
            wave_phase=self._wave_phase,
        )
        self._update_input_region()

    def _update_input_region(self) -> None:
        surface = self.get_surface()
        if surface is None:
            return
        px, py, pw, ph = self.renderer.pill_bounds
        region = cairo.Region()
        if pw > 0 and ph > 0:
            region.union(cairo.RectangleInt(max(0, px - 4), max(0, py - 4), pw + 8, ph + 8))
        if self.renderer.sat_bounds is not None:
            sx, sy, sw, sh = self.renderer.sat_bounds
            region.union(cairo.RectangleInt(max(0, sx - 4), max(0, sy - 4), sw + 8, sh + 8))
        try:
            surface.set_input_region(region)
        except Exception:
            pass
        # Liquid glass edge: with a compositor, alpha antialiases the rim
        # and the background reads through the pill, so no window shape.
        # Without one, clip the bounding shape to the pill exactly (no
        # glow margin: that margin rendered as the black fringe).
        rects = []
        if pw > 0 and ph > 0:
            rects.append((max(0, px), max(0, py), pw, ph))
        if self.renderer.sat_bounds is not None:
            sx, sy, sw, sh = self.renderer.sat_bounds
            rects.append((max(0, sx), max(0, sy), sw, sh))
        display = Gdk.Display.get_default()
        composited = bool(display is not None and display.is_composited())
        key = (composited, tuple(rects))
        if key != self._last_shape and GdkX11 is not None and isinstance(surface, GdkX11.X11Surface):
            self._last_shape = key
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                xid = surface.get_xid()
            if composited:
                self._x11.clear_shape(xid)
                self._x11.set_blur_region(xid, rects)
            else:
                self._x11.shape_window(xid, rects)

    def _compute_top_center_position(self) -> Tuple[int, int]:
        display = Gdk.Display.get_default()
        if display is not None:
            monitors = display.get_monitors()
            if monitors.get_n_items() > 0:
                mon = monitors.get_item(0)
                geo = mon.get_geometry()
                x = geo.x + (geo.width - CANVAS_WIDTH) // 2
                y = geo.y + TOP_MARGIN
                return x, y
        return (1280 - CANVAS_WIDTH) // 2, TOP_MARGIN

    def _update_keyboard_and_focus_mode(self) -> None:
        expanded = self.controller.state == IslandState.EXPANDED
        if self._using_layer_shell and Gtk4LayerShell is not None:
            mode = Gtk4LayerShell.KeyboardMode.ON_DEMAND if expanded else Gtk4LayerShell.KeyboardMode.NONE
            try:
                Gtk4LayerShell.set_keyboard_mode(self, mode)
            except Exception:
                pass
            return
        surface = self.get_surface()
        if GdkX11 is not None and surface is not None and isinstance(surface, GdkX11.X11Surface):
            x, y = self._compute_top_center_position()
            self._window_origin = (x, y)
            with warnings.catch_warnings():
                warnings.simplefilter("ignore", DeprecationWarning)
                xid = surface.get_xid()
            self._x11.configure_window(xid, x, y, accept_focus=expanded)

    def _on_realize(self, *_args) -> None:
        x, y = self._compute_top_center_position()
        self._window_origin = (x, y)
        self._update_keyboard_and_focus_mode()
        self._update_input_region()

    def _on_unrealize(self, *_args) -> None:
        if self._tick_id:
            self.area.remove_tick_callback(self._tick_id)
            self._tick_id = 0

    def _on_socket_ready(self, _fd: int, _cond: GLib.IOCondition) -> bool:
        if self.server is not None:
            self.server.accept_pending()
        return GLib.SOURCE_CONTINUE

    def _reschedule_deadline_timer(self) -> None:
        if self._deadline_timer_id:
            GLib.source_remove(self._deadline_timer_id)
            self._deadline_timer_id = 0
        wait_s = self.controller.next_deadline_seconds()
        if wait_s is not None:
            ms = max(60, int(wait_s * 1000))
            self._deadline_timer_id = GLib.timeout_add(ms, self._on_deadline_tick)

    def _on_deadline_tick(self) -> bool:
        self._deadline_timer_id = 0
        self.controller.tick()
        self._reschedule_deadline_timer()
        self.area.queue_draw()
        return GLib.SOURCE_REMOVE

    def _schedule_clock_minute_tick(self) -> None:
        # Align wakeup strictly to the next minute boundary (~0 idle CPU, 1 wakeup/min when resting).
        rem = 60 - (int(time.time()) % 60)
        self._clock_timer_id = GLib.timeout_add_seconds(max(1, rem), self._on_clock_minute)

    def _on_clock_minute(self) -> bool:
        self._clock_timer_id = 0
        if self.controller.primary is None or self.controller.state == IslandState.EXPANDED:
            self.area.queue_draw()
        self._schedule_clock_minute_tick()
        return GLib.SOURCE_REMOVE

    def _on_close_request(self, *_args) -> bool:
        if self._io_watch_id:
            GLib.source_remove(self._io_watch_id)
            self._io_watch_id = 0
        if self._deadline_timer_id:
            GLib.source_remove(self._deadline_timer_id)
            self._deadline_timer_id = 0
        if self._clock_timer_id:
            GLib.source_remove(self._clock_timer_id)
            self._clock_timer_id = 0
        if self._mpris_timer_id:
            GLib.source_remove(self._mpris_timer_id)
            self._mpris_timer_id = 0
        if self._menu_popover is not None:
            self._menu_popover.unparent()
            self._menu_popover = None
        self._x11.close()
        if self._on_close is not None:
            self._on_close()
        return False


def run_island(
    socket_path: Optional[os.PathLike] = None,
    settings: Optional[IslandSettings] = None,
    initial_activities: Optional[List[dict]] = None,
    initial_expanded: bool = False,
) -> int:
    """Start the Vortex Island floating GTK4 pill and local JSON event server."""
    Gtk.init()
    loop = GLib.MainLoop()
    controller = IslandController(settings=settings, on_open_app=default_open_app)
    server = IslandServer(controller, socket_path=socket_path, on_quit=loop.quit)
    try:
        server.start()
    except OSError as exc:
        print(f"vortex-island: {exc}", file=sys.stderr)
        return 1

    for item in initial_activities or ():
        controller.post(item)
    if initial_expanded:
        controller.expand()

    window = IslandWindow(controller=controller, server=server, on_close=loop.quit)
    window.present()
    try:
        loop.run()
    except KeyboardInterrupt:
        pass
    finally:
        server.close()
    return 0
