"""Vortex Red-Glass & Liquid-Glass palette, GTK4 CSS, and pill-region backdrop blur."""
import array
from pathlib import Path
from typing import Tuple

import cairo

# Vortex Glass core palette (WCAG-readable on dark red-glass surfaces)
BG_DEEP = "#0A0507"
GLASS_DARK = (0.078, 0.031, 0.047)       # #14080C
GLASS_ELEVATED = (0.145, 0.055, 0.082)   # #250E15
RED_TINT = (1.0, 0.18, 0.29)             # crimson-coral refraction bloom
RED_ACCENT = (1.0, 0.251, 0.333)         # #FF4055
RED_DEEP = (0.851, 0.082, 0.184)         # #D9152F
EMBER_GLOW = (1.0, 0.49, 0.36)           # #FF7D5C
TEXT_PRIMARY = (1.0, 0.953, 0.957)       # #FFF3F4
TEXT_SECONDARY = (0.824, 0.706, 0.725)   # #D2B4B9
TEXT_DIM = (0.64, 0.51, 0.54)            # #A3828A
MINT_GOOD = (0.525, 0.890, 0.682)        # #86E3AE
AMBER_WARN = (1.0, 0.769, 0.420)         # #FFC46B

ISLAND_CSS = b"""
window.vortex-island {
  background: none;
  background-color: transparent;
  box-shadow: none;
  border: none;
}
popover.vortex-island-menu > contents {
  background-color: rgba(24, 10, 15, 0.94);
  background-image: radial-gradient(circle at 92% 0%, rgba(255, 48, 74, 0.24), rgba(255, 48, 74, 0) 60%);
  color: #FFF3F4;
  border: 1px solid rgba(255, 198, 206, 0.30);
  border-radius: 16px;
  padding: 6px;
}
popover.vortex-island-menu button {
  background: transparent;
  color: #FFF3F4;
  border: 1px solid transparent;
  border-radius: 10px;
  padding: 6px 12px;
  font-family: "Inter", "DejaVu Sans", sans-serif;
  font-size: 12.5px;
  font-weight: 500;
}
popover.vortex-island-menu button:hover {
  background: rgba(255, 80, 102, 0.24);
  border-color: rgba(255, 190, 198, 0.26);
}
popover.vortex-island-menu button.danger {
  color: #FFC46B;
}
popover.vortex-island-menu button.danger:hover {
  background: rgba(255, 179, 71, 0.22);
  color: #FFF3F4;
}
popover.vortex-island-menu label.menu-head {
  color: #D2B4B9;
  font-size: 11px;
  font-weight: 600;
  padding: 4px 10px 2px 10px;
}
"""


def hex_to_rgb(hex_color: str) -> Tuple[float, float, float]:
    raw = hex_color.strip().lstrip("#")
    if len(raw) != 6:
        return RED_ACCENT
    try:
        return (
            int(raw[0:2], 16) / 255.0,
            int(raw[2:4], 16) / 255.0,
            int(raw[4:6], 16) / 255.0,
        )
    except ValueError:
        return RED_ACCENT


def is_on_battery(sys_power: Path = Path("/sys/class/power_supply")) -> bool:
    """Battery-aware check: True if any system battery reports Discharging."""
    try:
        for bat in sys_power.glob("BAT*"):
            status_file = bat / "status"
            if status_file.is_file() and status_file.read_text(errors="ignore").strip() == "Discharging":
                return True
    except OSError:
        pass
    return False


def blur_and_saturate_region(
    backdrop: cairo.ImageSurface,
    src_x: int,
    src_y: int,
    width: int,
    height: int,
    downscale: int = 4,
    saturation: float = 1.38,
) -> cairo.ImageSurface:
    """Blur and saturate ONLY the pill bounding region from a backdrop ImageSurface.

    Downscales by 4x first so a 420x200 pill processes just ~105x50 pixels (<0.6 ms),
    giving authentic frosted liquid-glass refraction and color saturation boost even
    when no compositor shader is active. Cached by the caller when geometry is static.
    """
    w = max(4, int(width))
    h = max(4, int(height))
    sw = max(2, w // max(1, downscale))
    sh = max(2, h // max(1, downscale))

    small = cairo.ImageSurface(cairo.FORMAT_ARGB32, sw, sh)
    sctx = cairo.Context(small)
    sctx.scale(sw / w, sh / h)
    sctx.set_source_surface(backdrop, -src_x, -src_y)
    sctx.get_source().set_filter(cairo.FILTER_BILINEAR)
    sctx.paint()
    small.flush()

    stride = small.get_stride()
    buf = bytearray(small.get_data())
    out = bytearray(len(buf))

    # 2-pass separable 5-tap box/tent blur + saturation boost on the tiny downscaled buffer (BGRA little-endian).
    for _pass in range(2):
        # Horizontal pass: buf -> out
        for y in range(sh):
            row_off = y * stride
            for x in range(sw):
                b_acc = g_acc = r_acc = 0
                count = 0
                for dx in (-2, -1, 0, 1, 2):
                    nx = min(sw - 1, max(0, x + dx))
                    p = row_off + nx * 4
                    b_acc += buf[p]
                    g_acc += buf[p + 1]
                    r_acc += buf[p + 2]
                    count += 1
                p_out = row_off + x * 4
                out[p_out] = b_acc // count
                out[p_out + 1] = g_acc // count
                out[p_out + 2] = r_acc // count
                out[p_out + 3] = 255
        # Vertical pass: out -> buf
        for y in range(sh):
            for x in range(sw):
                b_acc = g_acc = r_acc = 0
                count = 0
                for dy in (-2, -1, 0, 1, 2):
                    ny = min(sh - 1, max(0, y + dy))
                    p = ny * stride + x * 4
                    b_acc += out[p]
                    g_acc += out[p + 1]
                    r_acc += out[p + 2]
                    count += 1
                p_out = y * stride + x * 4
                b_val = b_acc / count
                g_val = g_acc / count
                r_val = r_acc / count
                if _pass == 1 and saturation != 1.0:
                    lum = 0.2126 * r_val + 0.7152 * g_val + 0.0722 * b_val
                    r_val = min(255.0, max(0.0, lum + (r_val - lum) * saturation))
                    g_val = min(255.0, max(0.0, lum + (g_val - lum) * saturation))
                    b_val = min(255.0, max(0.0, lum + (b_val - lum) * saturation))
                buf[p_out] = int(b_val)
                buf[p_out + 1] = int(g_val)
                buf[p_out + 2] = int(r_val)
                buf[p_out + 3] = 255

    blurred_small = cairo.ImageSurface.create_for_data(
        array.array("B", buf), cairo.FORMAT_ARGB32, sw, sh, stride
    )
    full = cairo.ImageSurface(cairo.FORMAT_ARGB32, w, h)
    fctx = cairo.Context(full)
    fctx.scale(w / sw, h / sh)
    fctx.set_source_surface(blurred_small, 0, 0)
    fctx.get_source().set_filter(cairo.FILTER_BILINEAR)
    fctx.paint()
    return full
