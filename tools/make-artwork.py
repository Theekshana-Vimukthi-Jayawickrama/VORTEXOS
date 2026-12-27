#!/usr/bin/python3
"""Draw the original Vortex artwork. Needs python3-cairo.

  python3 tools/make-artwork.py ROOTFS_DIR

Writes the wallpaper, the installer pictures and the IceWM title buttons.
The results are committed, so a normal build does not need this script.
"""
import math
import sys
from pathlib import Path

import cairo

LIGHT, DARK, DEEP = (1.0, 0.36, 0.30), (0.78, 0.03, 0.17), (0.045, 0.015, 0.024)


def glow(ctx, x, y, radius, color, alpha):
    shade = cairo.RadialGradient(x, y, 0, x, y, radius)
    for stop, part in ((0, 1), (0.35, 0.45), (0.7, 0.12), (1, 0)):
        shade.add_color_stop_rgba(stop, *color, alpha * part)
    ctx.set_source(shade)
    ctx.paint()


def swirl(ctx, x, y, size, arms, turns, width, alpha):
    """Spiral arms, each one filled shape that fades out towards the edge."""
    steps = 200
    for arm in range(arms):
        mix = arm / max(1, arms - 1)
        color = [m * (1 - mix) + b * mix for m, b in zip(LIGHT, DARK)]
        left, right = [], []
        for step in range(steps + 1):
            t = step / steps
            radius = size * (0.045 + 0.955 * t ** 1.55)
            angle = 2 * math.pi * arm / arms + turns * 2 * math.pi * (1 - (1 - t) ** 1.4)
            half = width * (0.25 + 0.95 * t)
            for side, sign in ((left, 1), (right, -1)):
                side.append((x + (radius + sign * half) * math.cos(angle),
                             y + (radius + sign * half) * 0.80 * math.sin(angle)))
        ctx.move_to(*left[0])
        for point in left[1:] + right[::-1]:
            ctx.line_to(*point)
        ctx.close_path()
        shade = cairo.RadialGradient(x, y, 0, x, y, size)
        for stop, part in ((0, 0.9), (0.12, 1), (0.45, 0.55), (0.8, 0.12), (1, 0)):
            shade.add_color_stop_rgba(stop, *color, alpha * part)
        ctx.set_source(shade)
        ctx.fill()


def scene(width, height, focus=(0.66, 0.46), scale=0.62):
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    ctx = cairo.Context(surface)
    base = cairo.LinearGradient(0, 0, width, height)
    base.add_color_stop_rgb(0, 0.13, 0.025, 0.045)
    base.add_color_stop_rgb(0.55, *DEEP)
    base.add_color_stop_rgb(1, 0.07, 0.01, 0.02)
    ctx.set_source(base)
    ctx.paint()
    ctx.set_operator(cairo.OPERATOR_ADD)
    x, y, size = width * focus[0], height * focus[1], width * scale
    glow(ctx, x, y, size * 0.95, DARK, 0.30)
    glow(ctx, width * 0.10, height * 0.98, width * 0.50, (0.62, 0.05, 0.10), 0.24)
    glow(ctx, x, y, size * 0.34, LIGHT, 0.34)
    swirl(ctx, x, y, size, 26, 0.85, width / 640, 0.20)
    swirl(ctx, x, y, size * 0.8, 9, 0.85, width / 190, 0.12)
    glow(ctx, x, y, size * 0.075, (1, 1, 1), 0.75)
    return surface


def logo(size):
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    ctx = cairo.Context(surface)
    swirl(ctx, size / 2, size / 2, size * 0.46, 7, 0.62, size / 26, 1.0)
    glow(ctx, size / 2, size / 2, size * 0.13, (1, 1, 1), 1.0)
    return surface


def shaded(width, height, top, bottom, line):
    """A strip of glass: lighter at the top edge, darker below."""
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, width, height)
    ctx = cairo.Context(surface)
    shade = cairo.LinearGradient(0, 0, 0, height)
    shade.add_color_stop_rgb(0, *top)
    shade.add_color_stop_rgb(1, *bottom)
    ctx.set_source(shade)
    ctx.paint()
    ctx.set_source_rgb(*line)
    ctx.rectangle(0, 0, width, 1)
    ctx.fill()
    return surface


ACTIVE = (0.27, 0.10, 0.13), (0.14, 0.065, 0.085), (0.52, 0.20, 0.25)
INACTIVE = (0.12, 0.06, 0.075), (0.085, 0.043, 0.055), (0.20, 0.10, 0.12)
TASKBAR = (0.17, 0.065, 0.085), (0.055, 0.025, 0.034), (0.42, 0.15, 0.19)


def title_button(ctx, name, x, y, fill, ink):
    """A round glass button; the symbol shows what it does without relying on colour."""
    shade = cairo.LinearGradient(0, y - 9, 0, y + 9)
    shade.add_color_stop_rgb(0, *(min(1, c * 1.22 + 0.05) for c in fill))
    shade.add_color_stop_rgb(1, *fill)
    ctx.arc(x, y, 9, 0, 2 * math.pi)
    ctx.set_source(shade)
    ctx.fill()
    ctx.set_source_rgb(*ink)
    ctx.set_line_width(1.6)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if name == "close":
        for dx in (1, -1):
            ctx.move_to(x - 3.2 * dx, y - 3.2)
            ctx.line_to(x + 3.2 * dx, y + 3.2)
    elif name == "minimize":
        ctx.move_to(x - 3.8, y)
        ctx.line_to(x + 3.8, y)
    elif name == "maximize":
        ctx.rectangle(x - 3.5, y - 3.5, 7, 7)
    else:
        ctx.rectangle(x - 4, y - 1.5, 5.5, 5.5)
        ctx.move_to(x - 1, y - 4)
        ctx.line_to(x + 4, y - 4)
        ctx.line_to(x + 4, y + 1)
    ctx.stroke()


def xpm(name, surface):
    """The only picture format every IceWM build reads."""
    surface.flush()
    width, height, stride, data = surface.get_width(), surface.get_height(), surface.get_stride(), surface.get_data()
    letters = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789"
    codes, rows = {}, []
    for y in range(height):
        row = ""
        for x in range(width):
            blue, green, red = data[y * stride + x * 4:y * stride + x * 4 + 3]
            color = f"#{red:02X}{green:02X}{blue:02X}"
            row += codes.setdefault(color, letters[len(codes) // 62] + letters[len(codes) % 62])
        rows.append(f'"{row}"')
    colors = [f'"{code} c {color}"' for color, code in codes.items()]
    return (f"/* XPM */\nstatic char *{name}[] = {{\n" + f'"{width} {height} {len(codes)} 2",\n'
            + ",\n".join(colors + rows) + "\n};\n")


def title_bar(theme):
    for state, look in (("A", ACTIVE), ("I", INACTIVE)):
        for part in "STB":                       # before, behind and after the title
            (theme / f"title{state}{part}.xpm").write_text(xpm(f"title{state}{part}", shaded(4, 30, *look)), newline="\n")
        for name in ("close", "maximize", "restore", "minimize"):
            both = cairo.ImageSurface(cairo.FORMAT_RGB24, 30, 60)      # normal above pressed
            ctx = cairo.Context(both)
            for row in range(2):
                ctx.set_source_surface(shaded(30, 30, *look), 0, 30 * row)
                ctx.paint()
                fill = (0.90, 0.10, 0.20) if name == "close" else (0.40, 0.17, 0.21)
                if state == "I":
                    fill = (0.24, 0.12, 0.145)
                if row:
                    fill = tuple(min(1, c + 0.18) for c in fill)
                title_button(ctx, name, 15, 30 * row + 15, fill, (1, 0.95, 0.96) if state == "A" else (0.62, 0.50, 0.52))
            (theme / f"{name}{state}.xpm").write_text(xpm(name + state, both), newline="\n")


def main(root):
    root = Path(root)
    scene(1920, 1080).write_to_png(str(root / "usr/share/vortex/wallpaper.png"))
    brand = root / "etc/calamares/branding/vortex"
    logo(256).write_to_png(str(brand / "logo.png"))
    scene(960, 540, (0.5, 0.48), 0.6).write_to_png(str(brand / "welcome.png"))
    scene(1280, 720, (0.82, 0.44), 0.5).write_to_png(str(root / "usr/share/grub/themes/vortex/background.png"))
    theme = root / "usr/share/icewm/themes/VortexGlass"
    title_bar(theme)
    (theme / "taskbarbg.xpm").write_text(xpm("taskbarbg", shaded(4, 40, *TASKBAR)), newline="\n")


if __name__ == "__main__":
    main(sys.argv[1])
