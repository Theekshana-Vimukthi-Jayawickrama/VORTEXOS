#!/usr/bin/python3
"""Write the original Vortex icon theme as small SVG files.

  python3 tools/make-icons.py ROOTFS_DIR

App icons are rounded glass tiles in three finishes, folders share one shape,
and button symbols are flat. Every other icon comes from Papirus. The results
are committed, so a normal build does not need this script.
"""
import sys
from pathlib import Path

# Symbols on a 64x64 grid. F: filled, S: drawn as a line, C: cut out of the filled part.
F, S, C = ('fill="{ink}"', 'fill="none" stroke="{ink}" stroke-width="{w}" stroke-linecap="round" stroke-linejoin="round"',
           'fill="{cut}"')


def p(d, style=S):
    return f'<path d="{d}" {style}/>'


def dot(x, y, r, style=F):
    return f'<circle cx="{x}" cy="{y}" r="{r}" {style}/>'


def rect(x, y, w, h, r, style=F):
    return f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{r}" {style}/>'


GEAR = "".join(f'<rect x="28.6" y="12.6" width="6.8" height="10" rx="2.4" transform="rotate({a} 32 32)" {F}/>'
               for a in range(0, 360, 45)) + dot(32, 32, 14) + dot(32, 32, 5.6, C)
SPEAKER = p("M15 27h7l9-8v26l-9-8h-7z", F) + p("M37.500 26.500a8 8 0 0 1 0 11") + p("M42.500 21.500a15 15 0 0 1 0 21")
WIFI = p("M14 27a26 26 0 0 1 36 0") + p("M20.500 34a16.500 16.500 0 0 1 23 0") + dot(32, 43, 4)
GLYPHS = {
    "gamepad": p("M22 21h20c8 0 11.500 8 12.500 17.500.6 6-6.500 8-10 3.500l-3.500-4.500H23L19.500 42c-3.500 4.500-10.600 2.500-10-3.500C10.500 29 "
                 "14 21 22 21z", F) + p("M22.500 25.500v8M18.500 29.500h8", S.replace("{ink}", "{cut}").replace("{w}", "3"))
               + dot(39.5, 32, 2.2, C) + dot(44, 27.5, 2.2, C),
    "files": p("M13 20a4 4 0 0 1 4-4h9l5 5h16a4 4 0 0 1 4 4v3H13zM13 31h38v13a4 4 0 0 1-4 4H17a4 4 0 0 1-4-4z", F),
    "globe": dot(32, 32, 17, S) + p("M15 32h34M32 15c-10 10-10 24 0 34M32 15c10 10 10 24 0 34"),
    "gear": GEAR,
    "bag": p("M18 25h28l2 22a3 3 0 0 1-3 3H19a3 3 0 0 1-3-3z", F) + p("M24.500 25v-3a7.500 7.500 0 0 1 15 0v3")
           + p("M32 30v12M27 37.500l5 5 5-5", S.replace("{ink}", "{cut}").replace("{w}", "3")),
    "refresh": p("M47 28a16 16 0 0 0-29-4.500M17 36a16 16 0 0 0 29 4.500") + p("M18 14.500v9.500h9.500M46 49.500V40h-9.500"),
    "pulse": p("M12 34h8l5-14 8 26 6-17 3 5h10"),
    "chip": rect(20, 20, 24, 24, 5) + rect(27, 27, 10, 10, 2, C)
            + p("M26 13.500v5M32 13.500v5M38 13.500v5M26 45.500v5M32 45.500v5M38 45.500v5M13.500 26h5M13.500 32h5M13.500 38h5M45.500 26h5M45.500 32h5M45.500 38h5"),
    "live": dot(32, 32, 6.5) + p("M22 22a14 14 0 0 0 0 20M42 22a14 14 0 0 1 0 20M15 15.500a24 24 0 0 0 0 33M49 15.500a24 24 0 0 1 0 33"),
    "picture": rect(13, 17, 38, 30, 5) + dot(23, 26, 3.4, C) + p("M16 43.500l10.500-10 6 5.500 6-7.500 9.500 12z", C),
    "calculator": rect(18, 12, 28, 40, 6) + rect(23, 17, 18, 8, 2, C) + "".join(
        dot(x, y, 2.3, C) for x in (25, 32, 39) for y in (32, 38.5, 45)),
    "download": p("M32 14v22M23 28l9 9 9-9M16 44v2.500a4 4 0 0 0 4 4h24a4 4 0 0 0 4-4V44"),
    "text": rect(17, 12, 30, 40, 5) + p("M24 22h16M24 29h16M24 36h16M24 43h9", S.replace("{ink}", "{cut}").replace("{w}", "3")),
    "terminal": p("M17 22l10 10-10 10M33 43h14"),
    "archive": rect(14, 15, 36, 11, 3) + p("M17 29h30v17a4 4 0 0 1-4 4H21a4 4 0 0 1-4-4z", F)
               + p("M27 36h10", S.replace("{ink}", "{cut}").replace("{w}", "3.4")),
    "network": WIFI,
    "sound": SPEAKER,
    "bluetooth": p("M21 23l21 18-10 9V14l10 9-21 18"),
    "display": rect(12, 15, 40, 27, 5) + rect(16, 19, 32, 19, 2, C) + p("M25 49h14M32 42v6"),
    "clock": dot(32, 32, 17, S) + p("M32 21v11l8 5"),
    "battery": rect(11, 22, 38, 20, 6, S) + rect(16, 27, 20, 10, 2.5) + p("M54 29v6"),
    "undo": p("M17 25h20a11.500 11.500 0 0 1 0 23H24M25.500 15.500L16 25l9.500 9.500"),
    "palette": p("M32 14a18 18 0 1 0 0 36c4 0 4.500-3 3-5.500-2-3.500 0-6.500 4-6.500h5c4 0 6-3 6-7C50 21 42 14 32 14z", F)
               + dot(23, 28, 2.8, C) + dot(30, 21.5, 2.8, C) + dot(39.5, 23.5, 2.8, C) + dot(23, 37.5, 2.8, C),
    "computer": rect(15, 16, 34, 24, 4) + rect(19, 20, 26, 16, 1.5, C) + p("M11.500 46.500h41"),
    "person": dot(32, 24, 8.5) + p("M15 49c1-10 8-14.500 17-14.500S48 39 49 49c-5 3-29 3-34 0z", F),
    "keys": dot(24, 32, 9, S) + p("M33 32h18v7M43 32v5"),
    "ball": dot(32, 32, 17) + p("M18.500 25c9 5 18 5 27 0M32 15.500c-6 10-6 23 0 33", S.replace("{ink}", "{cut}").replace("{w}", "3")),
    "flag": p("M23 50V15l22 8-22 9") + p("M16 50h16"),
    "train": rect(19, 13, 26, 29, 7) + rect(23.5, 18, 17, 10, 2, C) + dot(26, 35, 2.4, C) + dot(38, 35, 2.4, C) + p("M24 44l-5 7M40 44l5 7"),
    "rocket": p("M32 11c8 6 11 14 9 25H23c-2-11 1-19 9-25z", F) + dot(32, 25, 4, C) + p("M22 32l-6 9 7-1M42 32l6 9-7-1M32 41v9"),
    "access": dot(32, 17, 4.5) + p("M17 26l11 3v8l-5 13M47 26l-11 3v8l5 13M28 29h8M28 37h8"),
    "drive": rect(14, 31, 36, 18, 5) + dot(42, 40, 2.6, C) + p("M32 12v13M25 19l7 7 7-7"),
    # flat symbols for buttons
    "lock": rect(17, 29, 30, 22, 6) + p("M23 29v-6a9 9 0 0 1 18 0v6"),
    "moon": p("M39 13a19.500 19.500 0 1 0 13 26A16.500 16.500 0 0 1 39 13z", F),
    "power": p("M32 12v18M43.500 19a17 17 0 1 1-23 0"),
    "play": p("M21 14.500c0-2 2-3 3.800-2L48 29.500c1.700 1.200 1.700 3.800 0 5L24.800 51.500c-1.800 1-3.800 0-3.800-2z", F),
    "back": p("M38 15L21 32l17 17"),
    "bell-off": p("M32 12a12 12 0 0 1 12 12c0 9 1.500 12 5 16H15c3.500-4 5-7 5-16a12 12 0 0 1 12-12zM26.500 45h11a5.500 5.500 0 0 1-11 0z", F)
                + p("M13 13l38 38", S.replace("{ink}", "{cut}").replace("{w}", "10")) + p("M14 14l36 36"),
    "sun": dot(32, 32, 9) + p("M32 12v4M32 48v4M12 32h4M48 32h4M18 18l2.800 2.800M43.200 43.200L46 46M46 18l-2.800 2.800M20.800 43.200L18 46"),
    "modes": rect(14, 14, 16, 16, 5) + "".join(rect(x, y, 13, 13, 4, S) for x, y in ((35.5, 15.5), (15.5, 35.5), (35.5, 35.5))),
    "gauge": p("M14 43a20 20 0 1 1 36 0") + p("M32 37l8-11") + dot(32, 38, 4),
}

FINISH = {   # top, bottom, glow in the lower half, symbol, cut-outs
    "red": ("#FF5A64", "#B50D2C", "#FF8A5C", "#FFFFFF", "#D42240"),
    "dark": ("#4A3A40", "#170D11", "#FF2F48", "url(#i)", "#2A1C21"),
    "white": ("#FFFFFF", "#E3D3D6", "#FFB3BC", "url(#i)", "#F6ECEE"),
}
APPS = {   # symbol, finish, icon names
    "applications-games": ("gamepad", "red", "input-gaming jstest-gtk"),
    "system-file-manager": ("files", "white", ""),
    "web-browser": ("globe", "white", "internet-web-browser"),
    "preferences-system": ("gear", "dark", "applications-system preferences-desktop"),
    "vortex-drivers": ("chip", "dark", ""),
    "system-software-install": ("bag", "red", "applications-other"),
    "system-software-update": ("refresh", "white", ""),
    "utilities-system-monitor": ("pulse", "dark", ""),
    "applications-multimedia": ("live", "red", ""),
    "org.xfce.ristretto": ("picture", "white", "image-viewer multimedia-photo-viewer"),
    "galculator": ("calculator", "dark", "accessories-calculator"),
    "uget-icon": ("download", "red", ""),
    "org.xfce.mousepad": ("text", "white", "accessories-text-editor"),
    "utilities-terminal": ("terminal", "dark", "mini.xterm"),
    "xarchiver": ("archive", "red", ""),
    "network-wireless": ("network", "white", "preferences-system-network nm-device-wireless"),
    "multimedia-volume-control": ("sound", "red", "audio-volume-high"),
    "bluetooth": ("bluetooth", "dark", "blueman"),
    "video-display": ("display", "dark", "display preferences-desktop-display"),
    "preferences-system-time": ("clock", "white", ""),
    "battery": ("battery", "dark", ""),
    "preferences-desktop-accessibility": ("access", "red", ""),
    "vortex-modes": ("modes", "dark", ""),
    "vortex-backup": ("drive", "white", ""),
    "vortex-recovery": ("undo", "red", ""),
    "preferences-desktop-theme": ("palette", "red", "preferences-color"),
    "computer": ("computer", "white", ""),
    "preferences-system-notifications": ("gauge", "dark", ""),
    "avatar-default": ("person", "red", ""),
    "dialog-password": ("keys", "dark", ""),
    "neverball": ("ball", "red", ""),
    "neverputt": ("flag", "white", ""),
    "openttd": ("train", "red", ""),
    "chromium-bsu": ("rocket", "dark", ""),
}
SYMBOLS = {"system-lock-screen": "lock", "system-suspend": "moon", "system-reboot": "refresh", "system-shutdown": "power",
           "media-playback-start": "play", "go-previous": "back", "notifications-disabled": "bell-off",
           "display-brightness": "sun", "vortex-overlay": "gauge", "vortex-volume": "sound", "vortex-wifi": "network",
           "vortex-glass": "palette"}
FOLDERS = {"folder": "", "user-home": "", "inode-directory": "", "folder-documents": "text", "folder-download": "download",
           "folder-music": "sound", "folder-pictures": "picture", "folder-videos": "play", "user-desktop": "display",
           "folder-games": "gamepad"}
INK = ('<linearGradient id="i" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#FF6B72"/>'
       '<stop offset="1" stop-color="#D3122F"/></linearGradient>')


def draw(glyph, ink, cut, width=4):
    return GLYPHS[glyph].replace("{ink}", ink).replace("{cut}", cut).replace("{w}", str(width)).replace(".500", ".5")


def svg(body, defs=""):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" viewBox="0 0 64 64">'
            + (f"<defs>{defs}</defs>" if defs else "") + body + "</svg>\n")


def tile(glyph, finish):
    top, bottom, glow, ink, cut = FINISH[finish]
    edge = "#FFFFFF"
    # This kind of gradient gradient also colours straight lines, which have no height.
    defs = (f'<linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{top}"/><stop offset="1" stop-color="{bottom}"/>'
            f'</linearGradient><radialGradient id="g" cx=".5" cy="1.050" r=".7"><stop stop-color="{glow}" stop-opacity=".55"/>'
            f'<stop offset="1" stop-color="{glow}" stop-opacity="0"/></radialGradient>'
            '<linearGradient id="h" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#FFF" stop-opacity=".34"/>'
            '<stop offset="1" stop-color="#FFF" stop-opacity=".04"/></linearGradient>'
            + INK.replace('x1="0" y1="0" x2="0" y2="1"', 'gradientUnits="userSpaceOnUse" x1="0" y1="14" x2="0" y2="50"'))
    shape = "M32 3C52.500 3 61 11.500 61 32S52.500 61 32 61 3 52.500 3 32 11.500 3 32 3z".replace(".500", ".5")
    return svg(f'<path d="{shape}" fill="url(#t)"/><path d="{shape}" fill="url(#g)"/>'
               '<path d="M32 3C52.5 3 61 11.500 61 32 50 25 14 25 3 32 3 11.500 11.500 3 32 3z" fill="url(#h)"/>'.replace(".500", ".5")
               + f'<path d="{shape}" fill="none" stroke="{edge}" stroke-opacity=".28" stroke-width="1.2"/>'
               + f'<g transform="translate(3.8 3.8) scale(.88)">{draw(glyph, ink, cut)}</g>', defs.replace("1.050", "1.05"))


def folder(glyph):
    defs = ('<linearGradient id="t" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#FF6570"/><stop offset="1" stop-color="#C0112E"/>'
            '</linearGradient>')
    body = ('<path d="M6 17a6 6 0 0 1 6-6h12c2 0 3.500 1 4.500 2.500L31 17h21a6 6 0 0 1 6 6v8H6z" fill="#8E0D22"/>'
            '<rect x="6" y="22" width="52" height="32" rx="6" fill="url(#t)"/>'
            '<path d="M7 28.500a6 6 0 0 1 6-6h38a6 6 0 0 1 6 6" fill="none" stroke="#FFF" stroke-opacity=".45" stroke-width="1.2"/>')
    if glyph:
        body += f'<g transform="translate(19.200 25.200) scale(.4)" opacity=".92">{draw(glyph, "#FFFFFF", "#D42240", 5)}</g>'
    return svg(body.replace(".500", ".5").replace(".200", ".2"), defs)


def main(root):
    base = Path(root) / "usr/share/icons/Vortex"
    groups = {"apps": {}, "places": {name: folder(glyph) for name, glyph in FOLDERS.items()},
              "actions": {name: svg(draw(glyph, "#FFF3F4", "#3A1A22", 5)) for name, glyph in SYMBOLS.items()}}
    for name, (glyph, finish, others) in APPS.items():
        for same in [name, *others.split()]:
            groups["apps"][same] = tile(glyph, finish)
    names = []
    for group, icons in groups.items():
        # A size folder, not "scalable": IceWM only looks in those.
        place = base / "48x48" / group
        place.mkdir(parents=True, exist_ok=True)
        for old in place.glob("*.svg"):
            old.unlink()
        for name, text in icons.items():
            (place / f"{name}.svg").write_text(text, encoding="utf-8", newline="\n")
        names.append(f"48x48/{group}")
    kinds = {"apps": "Applications", "places": "Places", "actions": "Actions"}
    text = ("[Icon Theme]\nName=Vortex\nComment=Red glass icons made for Vortex OS\n"
            f"Inherits=Papirus-Dark,hicolor\nExample=applications-games\nDirectories={','.join(names)}\n")
    for name in names:
        text += f"\n[{name}]\nSize=48\nMinSize=8\nMaxSize=512\nType=Scalable\nContext={kinds[name.split('/')[1]]}\n"
    (base / "index.theme").write_text(text, encoding="utf-8", newline="\n")
    print(sum(map(len, groups.values())), "icons")


if __name__ == "__main__":
    main(sys.argv[1])
