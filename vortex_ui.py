"""Vortex Glass theme for the launcher.

Static, pre-rendered-looking "fake glass": layered colours, a thin
silver-blue border and a soft top-edge highlight, drawn once on a Tk
Canvas when a widget is created, resized or changes state.

Resource rules (low-end PCs first):
- no live blur and no compositor requirement;
- no image assets are loaded (the push route is text-only anyway);
- no timers, no animation, no continuous redraw -- redraw happens only
  on Configure / state / focus / hover events;
- solid-colour fallback: if Canvas drawing fails, plain styled Tk
  buttons with the same palette are used instead.

Only the standard library is used. Importing this module does not need
a display; widgets are created only when the helpers are called.
"""

try:
    import tkinter as tk
    from tkinter import font as tkfont
except Exception:  # pragma: no cover - tkinter is in the ISO package list
    tk = None
    tkfont = None

# Vortex Glass palette.
BACKGROUND = "#080E19"
SURFACE = "#172638"        # glass surface
ELEVATED = "#203448"       # raised glass (hover / selected fill)
BORDER = "#38556B"         # thin silver-blue border
HIGHLIGHT = "#668499"      # soft top-edge highlight
ACCENT = "#69EBC6"         # mint accent (active mode / focus)
TEXT = "#F1F6FF"           # primary text
TEXT_SECONDARY = "#A4B7CB"  # secondary text

THEME = {
    "background": BACKGROUND,
    "surface": SURFACE,
    "elevated": ELEVATED,
    "border": BORDER,
    "highlight": HIGHLIGHT,
    "accent": ACCENT,
    "text": TEXT,
    "text_secondary": TEXT_SECONDARY,
}

FONT = ("DejaVu Sans", 11)
CORNER_RADIUS = 10
BUTTON_HEIGHT = 34


def _rgb(colour):
    colour = colour.lstrip("#")
    return tuple(int(colour[i:i + 2], 16) for i in (0, 2, 4))


def blend_hex(first, second, fraction):
    """Mix two #RRGGBB colours; fraction 0 returns first, 1 returns second."""
    fraction = min(1.0, max(0.0, fraction))
    mixed = [round(a + (b - a) * fraction) for a, b in zip(_rgb(first), _rgb(second))]
    return "#%02X%02X%02X" % tuple(mixed)


def relative_luminance(colour):
    """WCAG relative luminance of a #RRGGBB colour."""
    def channel(value):
        value /= 255.0
        return value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4
    red, green, blue = (channel(v) for v in _rgb(colour))
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast_ratio(first, second):
    """WCAG contrast ratio between two #RRGGBB colours (>= 1.0)."""
    high, low = sorted((relative_luminance(first), relative_luminance(second)),
                       reverse=True)
    return (high + 0.05) / (low + 0.05)


def rounded_rectangle_points(x1, y1, x2, y2, radius):
    """Polygon points for a rounded rectangle (for Canvas smooth polygons)."""
    radius = max(0, min(radius, (x2 - x1) / 2, (y2 - y1) / 2))
    return [
        x1 + radius, y1, x2 - radius, y1, x2, y1, x2, y1 + radius,
        x2, y2 - radius, x2, y2, x2 - radius, y2, x1 + radius, y2,
        x1, y2, x1, y2 - radius, x1, y1 + radius, x1, y1,
    ]


def button_style(selected=False, state="normal", hover=False, pressed=False,
                 focused=False):
    """Colours for one glass button state. Pure function, no Tk needed."""
    if state == "disabled":
        return {"fill": blend_hex(SURFACE, BACKGROUND, 0.45), "border": BORDER,
                "text": TEXT_SECONDARY, "border_width": 1, "highlight": BORDER}
    fill = ELEVATED if (selected or hover or pressed) else SURFACE
    if pressed:
        fill = blend_hex(ELEVATED, ACCENT, 0.18)
    border = ACCENT if (selected or focused) else BORDER
    return {"fill": fill, "border": border,
            "text": ACCENT if selected else TEXT,
            "border_width": 2 if (selected or focused) else 1,
            "highlight": HIGHLIGHT}


def draw_glass_shape(canvas, width, height, style, radius=CORNER_RADIUS):
    """Draw one static glass shape: fill, top gradient bands, highlight.

    Drawn once per state/size change. There is deliberately no blur:
    the "glass" look is colour layering only.
    """
    canvas.delete("glass")
    if width < 8 or height < 8:
        return
    points = rounded_rectangle_points(1, 1, width - 2, height - 2, radius)
    canvas.create_polygon(points, smooth=True, fill=style["fill"],
                          outline=style["border"], width=style["border_width"],
                          tags="glass")
    # Soft top-edge gradient: a few static bands fading into the fill.
    inset = radius + 2
    for index, fraction in enumerate((0.55, 0.35, 0.18)):
        y = 3 + index * 2
        canvas.create_line(inset, y, width - inset, y,
                           fill=blend_hex(style["fill"], style["highlight"], fraction),
                           width=1, tags="glass")


class GlassButton(tk.Canvas if tk is not None else object):
    """Rounded glass-style button drawn on a Canvas.

    Keeps the small part of the tk.Button API the launcher and smoke
    test use: cget("text"/"state"), config(text=..., state=...,
    selected=...), and invoke(). Keyboard: Tab focus is visible
    (mint border), Return and Space activate.
    """

    is_glass_button = True

    def __init__(self, parent, text="", command=None, font=FONT, **kwargs):
        if tk is None:
            raise RuntimeError("tkinter is not available")
        self._text = text
        self._command = command
        self._font = font
        self._state = kwargs.pop("state", "normal")
        self._selected = bool(kwargs.pop("selected", False))
        self._hover = self._pressed = self._focused = False
        width = self._text_width(parent) + 36
        super().__init__(parent, width=width, height=BUTTON_HEIGHT,
                         bg=BACKGROUND, highlightthickness=0, bd=0,
                         takefocus=1 if self._state != "disabled" else 0,
                         **kwargs)
        self.bind("<Configure>", lambda _event: self._draw())
        self.bind("<Enter>", lambda _event: self._set_hover(True))
        self.bind("<Leave>", lambda _event: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._press)
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda _event: self._set_focus(True))
        self.bind("<FocusOut>", lambda _event: self._set_focus(False))
        self.bind("<Return>", lambda _event: self.invoke())
        self.bind("<space>", lambda _event: self.invoke())
        self._draw()

    def _text_width(self, parent):
        try:
            return tkfont.Font(root=parent, font=self._font).measure(self._text)
        except Exception:
            return max(60, len(self._text) * 8)

    def _draw(self):
        try:
            width, height = self.winfo_width(), self.winfo_height()
            if width <= 1 or height <= 1:
                width, height = int(self.cget("width")), int(self.cget("height"))
            style = button_style(self._selected, self._state, self._hover,
                                 self._pressed, self._focused)
            draw_glass_shape(self, width, height, style)
            self.delete("label")
            self.create_text(width / 2, height / 2, text=self._text,
                             fill=style["text"], font=self._font, tags="label")
        except Exception:
            # Solid-colour fallback: keep the widget usable even if a
            # Canvas drawing call fails on an unusual Tk build.
            try:
                super().config(bg=SURFACE)
            except Exception:
                pass

    def _set_hover(self, value):
        if self._state != "disabled":
            self._hover = value
            self._draw()

    def _set_focus(self, value):
        self._focused = value
        self._draw()

    def _press(self, _event):
        if self._state != "disabled":
            self.focus_set()
            self._pressed = True
            self._draw()

    def _release(self, event):
        was_pressed, self._pressed = self._pressed, False
        self._draw()
        if (was_pressed and self._state != "disabled"
                and 0 <= event.x < self.winfo_width()
                and 0 <= event.y < self.winfo_height()):
            self.invoke()

    def invoke(self):
        if self._state != "disabled" and self._command is not None:
            return self._command()
        return None

    def cget(self, key):
        if key == "text":
            return self._text
        if key == "state":
            return self._state
        if key == "selected":
            return self._selected
        return super().cget(key)

    def config(self, **kwargs):
        if "text" in kwargs:
            self._text = kwargs.pop("text")
        if "state" in kwargs:
            self._state = kwargs.pop("state")
            super().config(takefocus=0 if self._state == "disabled" else 1)
        if "selected" in kwargs:
            self._selected = bool(kwargs.pop("selected"))
        if "command" in kwargs:
            self._command = kwargs.pop("command")
        # Legacy colour options from the old flat theme map onto glass
        # states instead of breaking callers.
        kwargs.pop("bg", None)
        kwargs.pop("fg", None)
        if kwargs:
            super().config(**kwargs)
        self._draw()

    configure = config


def _fallback_button(parent, text, command, font):
    """Plain styled tk.Button with the glass palette (solid colours)."""
    return tk.Button(parent, text=text, command=command, font=font,
                     bg=SURFACE, fg=TEXT, activebackground=ELEVATED,
                     activeforeground=ACCENT, disabledforeground=TEXT_SECONDARY,
                     relief="flat", bd=0, padx=16, pady=5,
                     highlightthickness=1, highlightbackground=BORDER,
                     highlightcolor=ACCENT, takefocus=1)


def glass_button(parent, text, command, font=FONT, button_factory=None,
                 fallback_factory=None):
    """Create a glass button, falling back to a solid Tk button on failure."""
    factory = button_factory or GlassButton
    try:
        return factory(parent, text=text, command=command, font=font)
    except Exception:
        fallback = fallback_factory or _fallback_button
        return fallback(parent, text, command, font)


def glass_panel(parent, **kwargs):
    """A glass surface frame: surface colour with a thin silver border."""
    kwargs.setdefault("bg", SURFACE)
    kwargs.setdefault("highlightthickness", 1)
    kwargs.setdefault("highlightbackground", BORDER)
    kwargs.setdefault("highlightcolor", BORDER)
    kwargs.setdefault("bd", 0)
    return tk.Frame(parent, **kwargs)


def style_menu(menu):
    menu.config(bg=SURFACE, fg=TEXT, activebackground=ELEVATED,
                activeforeground=ACCENT, bd=0, relief="flat")
    return menu


def style_checkbutton(widget):
    widget.config(bg=BACKGROUND, fg=TEXT, selectcolor=ELEVATED,
                  activebackground=BACKGROUND, activeforeground=ACCENT,
                  highlightthickness=1, highlightbackground=BACKGROUND,
                  highlightcolor=ACCENT, takefocus=1)
    return widget
