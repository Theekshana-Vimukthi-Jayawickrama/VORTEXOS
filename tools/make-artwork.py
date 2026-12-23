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

MINT, BLUE, DEEP = (0.41, 0.92, 0.78), (0.22, 0.52, 0.95), (0.03, 0.055, 0.10)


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
        color = [m * (1 - mix) + b * mix for m, b in zip(MINT, BLUE)]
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
    base.add_color_stop_rgb(0, 0.05, 0.10, 0.19)
    base.add_color_stop_rgb(0.55, *DEEP)
    base.add_color_stop_rgb(1, 0.02, 0.09, 0.11)
    ctx.set_source(base)
    ctx.paint()
    ctx.set_operator(cairo.OPERATOR_ADD)
    x, y, size = width * focus[0], height * focus[1], width * scale
    glow(ctx, x, y, size * 0.95, BLUE, 0.30)
    glow(ctx, width * 0.10, height * 0.98, width * 0.50, (0.10, 0.55, 0.50), 0.26)
    glow(ctx, x, y, size * 0.34, MINT, 0.34)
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


GLYPHS = {   # 10x10 title button symbols
    "close": ["##......##", "###....###", ".###..###.", "..######..", "...####...",
              "...####...", "..######..", ".###..###.", "###....###", "##......##"],
    "maximize": ["##########", "##########", "##......##", "##......##", "##......##",
                 "##......##", "##......##", "##......##", "##########", "##########"],
    "restore": ["..########", "..########", "..##....##", "##########", "##########",
                "##....####", "##....####", "##....##..", "########..", "########.."],
    "minimize": [".........."] * 8 + ["##########", "##########"],
}


def xpm(name, glyph, width, height, back, fore, hover):
    """Two stacked states (normal, pressed), as IceWM expects."""
    rows = []
    left, top = (width - 10) // 2, (height - 10) // 2
    for state in range(2):
        fill = "h" if state else "b"
        for y in range(height):
            line = [fill] * width
            if top <= y < top + 10:
                for x, char in enumerate(glyph[y - top]):
                    if char == "#":
                        line[left + x] = "f"
            rows.append('"' + "".join(line) + '"')
    colors = [f'"b c {back}"', f'"f c {fore}"', f'"h c {hover}"']
    return (f"/* XPM */\nstatic char *{name}[] = {{\n" + f'"{width} {height * 2} 3 1",\n'
            + ",\n".join(colors + rows) + "\n};\n")


def main(root):
    root = Path(root)
    scene(1920, 1080).write_to_png(str(root / "usr/share/vortex/wallpaper.png"))
    brand = root / "etc/calamares/branding/vortex"
    logo(256).write_to_png(str(brand / "logo.png"))
    scene(960, 540, (0.5, 0.48), 0.6).write_to_png(str(brand / "welcome.png"))
    scene(1280, 720, (0.82, 0.44), 0.5).write_to_png(str(root / "usr/share/grub/themes/vortex/background.png"))
    theme = root / "usr/share/icewm/themes/VortexGlass"
    for name, glyph in GLYPHS.items():
        hover = "#C8435A" if name == "close" else "#2A425C"
        for state, back, fore in (("A", "#14233A", "#F1F6FF"), ("I", "#0E1929", "#71849A")):
            (theme / f"{name}{state}.xpm").write_text(xpm(name + state, glyph, 40, 30, back, fore, hover))


if __name__ == "__main__":
    main(sys.argv[1])
