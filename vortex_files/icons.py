"""Vortex's own icons as SVG text: glass folders, drives, file pages and the spiral logo.

Drawn here (not copied from any other system) so they always match the red
glass look; the UI turns them into textures, tests check they are valid XML.
"""
from .places import COLORS
from .tags import TAGS

# 24x24 stroke glyphs (round caps), used in the sidebar and on folder fronts.
GLYPHS = {
    "clock": '<circle cx="12" cy="12" r="8"/><path d="M12 7.5V12l3 2"/>',
    "desktop": '<rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20h7M12 16.5V20"/>',
    "download": '<path d="M12 4v11M7 10.5l5 5 5-5M5 20h14"/>',
    "document": '<path d="M7 3h7l4 4v14H7zM14 3v4h4M9.5 12h5M9.5 16h5"/>',
    "picture": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M3.5 17l5-5 4 4 3-3 5 5"/>'
               '<circle cx="16" cy="9" r="1.4"/>',
    "music": '<path d="M9 17.5V6l10-2v11.5"/><circle cx="7" cy="17.5" r="2"/><circle cx="17" cy="15.5" r="2"/>',
    "video": '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10.5l5-3v9l-5-3"/>',
    "games": '<path d="M7.5 8.5h9a4.5 4.5 0 0 1 4.4 5.3l-.4 2a2.6 2.6 0 0 1-4.6 1.1L14.4 15H9.6l-1.5 1.9a2.6 2.6 0 0 1'
             '-4.6-1.1l-.4-2A4.5 4.5 0 0 1 7.5 8.5zM8 10.8v3.4M6.3 12.5h3.4M15.5 11.5h.01M17.5 13.5h.01"/>',
    "ai": '<rect x="6" y="6" width="12" height="12" rx="2.5"/><path d="M9 3v3M15 3v3M9 18v3M15 18v3M3 9h3M3 15h3'
          'M18 9h3M18 15h3M10 14.5l2-5 2 5M10.7 13h2.6"/>',
    "capture": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="3.2" fill="currentColor"/>',
    "stream": '<path d="M5 13a7 7 0 0 1 14 0M8.2 13a3.8 3.8 0 0 1 7.6 0M12 15v5"/><circle cx="12" cy="13.5" r="1.3"/>',
    "network": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3.2 3.2 3.2 14.8 0 18M12 3c-3.2 3.2-3.2 14.8 0 18"/>',
    "trash": '<path d="M4 7h16M9.5 7V4.5h5V7M6 7l1 13h10l1-13M10 11v5.5M14 11v5.5"/>',
    "home": '<path d="M3.5 11L12 4l8.5 7M5.5 9.5V20h13V9.5M10 20v-5.5h4V20"/>',
    "cloud": '<path d="M7 18h10.5a4 4 0 0 0 .4-8 6 6 0 0 0-11.5 1.5A3.3 3.3 0 0 0 7 18z"/>',
    "folder": '<path d="M3 7.5A2 2 0 0 1 5 5.5h4l2 2h8a2 2 0 0 1 2 2V18a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z"/>',
    "drive": '<rect x="3" y="7" width="18" height="10" rx="2.5"/><path d="M16.5 12h.01"/>',
    "usb": '<path d="M9 3h6v5H9zM7 8h10v10.5a2.5 2.5 0 0 1-2.5 2.5h-5A2.5 2.5 0 0 1 7 18.5z"/>',
    "tag": '<circle cx="12" cy="12" r="5" fill="currentColor"/>',
    "archive": '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M12 4v3M12 9v2M12 13v2"/>',
    "code": '<path d="M9 8l-4 4 4 4M15 8l4 4-4 4"/>',
    "text": '<path d="M6 6h12M6 10h12M6 14h12M6 18h8"/>',
    "program": '<rect x="4" y="5" width="16" height="14" rx="2"/><path d="M4 9h16M8 13l2 2-2 2M12 17h4"/>',
    "disk-image": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="2.2"/>',
    "file": '<path d="M7 3h7l4 4v14H7zM14 3v4h4"/>',
    "link": '<path d="M10 14l4-4M8.5 11.5l-2 2a3 3 0 0 0 4 4l2-2M15.5 12.5l2-2a3 3 0 0 0-4-4l-2 2"/>',
    # Window, toolbar and command bar glyphs.
    "back": '<path d="M15 5l-7 7 7 7"/>',
    "forward": '<path d="M9 5l7 7-7 7"/>',
    "up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "chevron": '<path d="M10 7l5 5-5 5"/>',
    "chevron-down": '<path d="M7 10l5 5 5-5"/>',
    "cut": '<circle cx="6.5" cy="17.5" r="2.5"/><circle cx="17.5" cy="17.5" r="2.5"/>'
           '<path d="M8.3 15.7L18 4M15.7 15.7L6 4"/>',
    "copy": '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8'
            'a2 2 0 0 0 2 2h2"/>',
    "paste": '<rect x="5" y="5" width="14" height="16" rx="2"/><path d="M9 5V3.5h6V5M9 11h6M9 15h4"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "more": '<circle cx="6" cy="12" r="1.3" fill="currentColor"/><circle cx="12" cy="12" r="1.3" '
            'fill="currentColor"/><circle cx="18" cy="12" r="1.3" fill="currentColor"/>',
    "close": '<path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/>',
    "minimize": '<path d="M6 12.5h12"/>',
    "maximize": '<rect x="6" y="6" width="12" height="12" rx="1.5"/>',
    "grid": '<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/>'
            '<rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
    "list": '<path d="M9 6h11M9 12h11M9 18h11"/><circle cx="4.5" cy="6" r="1" fill="currentColor"/>'
            '<circle cx="4.5" cy="12" r="1" fill="currentColor"/><circle cx="4.5" cy="18" r="1" fill="currentColor"/>',
    "columns": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M9 5v14M15 5v14"/>',
    "preview": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M14 5v14M16.5 9h2M16.5 12h2"/>',
    "sort": '<path d="M7 4v16M4 17l3 3 3-3M13 6h7M13 12h5M13 18h3"/>',
    "search": '<circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/>',
    "restore": '<path d="M4 12a8 8 0 1 0 2.4-5.7M4 4.5v4h4"/>',
    "organize": '<path d="M4 7h16M4 12h16M4 17h10"/>',
    "terminal": '<rect x="3" y="5" width="18" height="14" rx="2"/><path d="M7 10l3 2-3 2M12 15h5"/>',
    "info": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6"/><circle cx="12" cy="7.6" r=".9" fill="currentColor"/>',
    "storage": '<rect x="3" y="9" width="18" height="6" rx="3"/><path d="M3.5 12h8"/>',
    "audio": None, "image": None,  # aliases filled below
}
GLYPHS["audio"] = GLYPHS["music"]
GLYPHS["image"] = GLYPHS["picture"]
KIND_COLORS = {"image": "pink", "video": "purple", "audio": "orange", "document": "blue", "text": "gray",
               "code": "teal", "archive": "yellow", "disk-image": "gray", "program": "green", "link": "gray",
               "file": "gray"}

SPIRAL = ('<g fill="none" stroke="url(#va)" stroke-width="5.4" stroke-linecap="round">'
          '<path d="M32 24.5c9-6.5 19.5 0 18 11.5"/>'
          '<path d="M32 24.5c9-6.5 19.5 0 18 11.5" transform="rotate(120 32 32)"/>'
          '<path d="M32 24.5c9-6.5 19.5 0 18 11.5" transform="rotate(240 32 32)"/></g>'
          '<circle cx="32" cy="32" r="4.6" fill="#FFF3F4"/>')
SPIRAL_GRADIENT = ('<linearGradient id="va" gradientUnits="userSpaceOnUse" x1="14" y1="12" x2="50" y2="52">'
                   '<stop stop-color="#FF7A6B"/><stop offset="1" stop-color="#E0102F"/></linearGradient>')


def _svg(size, body, defs="", view=64):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 {view} {view}">'
            f'<defs>{defs}</defs>{body}</svg>')


def glyph_svg(name, color="red", size=16):
    """A coloured sidebar glyph. color: a palette name or '#RRGGBB'."""
    if name == "vortex":
        return logo_svg(size)
    stroke = COLORS[color][0] if color in COLORS else color
    shape = (GLYPHS.get(name) or GLYPHS["file"]).replace("currentColor", stroke)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 24 24">'
            f'<g fill="none" stroke="{stroke}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">'
            f'{shape}</g></svg>')


def logo_svg(size=64):
    """The Vortex spiral mark (same drawing as rootfs/usr/share/icons/hicolor/scalable/apps/vortex.svg)."""
    defs = ('<linearGradient id="vt" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3A2026"/>'
            '<stop offset="1" stop-color="#0D0608"/></linearGradient>'
            '<radialGradient id="vg"><stop stop-color="#FF2F48" stop-opacity=".75"/>'
            '<stop offset="1" stop-color="#FF2F48" stop-opacity="0"/></radialGradient>' + SPIRAL_GRADIENT)
    body = ('<path d="M32 3C52.5 3 61 11.5 61 32S52.5 61 32 61 3 52.5 3 32 11.5 3 32 3z" fill="url(#vt)" '
            'stroke="#FFF" stroke-opacity=".28" stroke-width="1.2"/><circle cx="32" cy="32" r="27" fill="url(#vg)"/>'
            + SPIRAL)
    return _svg(size, body, defs)


def folder_svg(color="red", glyph=None, size=64):
    """Glass folder: darker back flap, gradient front, soft top shine, optional white glyph."""
    light, dark = COLORS.get(color, COLORS["red"])
    defs = (f'<linearGradient id="ff" x1="0" y1="0" x2="0" y2="1"><stop stop-color="{light}"/>'
            f'<stop offset="1" stop-color="{dark}"/></linearGradient>'
            '<linearGradient id="fs" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#FFF" stop-opacity=".55"/>'
            '<stop offset="1" stop-color="#FFF" stop-opacity="0"/></linearGradient>')
    body = (f'<path d="M6 14a4 4 0 0 1 4-4h13l5 5h26a4 4 0 0 1 4 4v29H6z" fill="{dark}"/>'
            '<path d="M5 22a4 4 0 0 1 4-4h46a4 4 0 0 1 4 4v28a5 5 0 0 1-5 5H10a5 5 0 0 1-5-5z" fill="url(#ff)" '
            'stroke="#FFF" stroke-opacity=".35" stroke-width="1"/>'
            '<path d="M9 19.5h46a3 3 0 0 1 3 3v6H6v-6a3 3 0 0 1 3-3z" fill="url(#fs)"/>')
    if glyph and GLYPHS.get(glyph):
        body += (f'<g transform="translate(20 25) scale(1)" fill="none" stroke="#FFF" stroke-opacity=".92" '
                 'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
                 + GLYPHS[glyph].replace("currentColor", "#FFF") + '</g>')
    return _svg(size, body, defs)


def drive_svg(kind="disk", size=64):
    """Drive slab for Devices and drives; the system drive carries the Vortex spiral."""
    defs = ('<linearGradient id="dg" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#5A4248"/>'
            '<stop offset="1" stop-color="#1C1115"/></linearGradient>' + SPIRAL_GRADIENT)
    if kind == "usb":
        body = ('<path d="M24 6h16v14H24z" fill="#C8B8BC"/><path d="M28 10h3v4h-3zM33 10h3v4h-3z" fill="#4A3A3F"/>'
                '<rect x="18" y="20" width="28" height="38" rx="6" fill="url(#dg)" stroke="#FFF" stroke-opacity=".3"/>'
                '<circle cx="32" cy="48" r="3" fill="#FF4D5E"/>')
    elif kind == "optical":
        body = ('<circle cx="32" cy="32" r="26" fill="url(#dg)" stroke="#FFF" stroke-opacity=".3"/>'
                '<circle cx="32" cy="32" r="17" fill="none" stroke="#FF6B78" stroke-opacity=".5" stroke-width="6"/>'
                '<circle cx="32" cy="32" r="5" fill="#12090C"/>')
    else:
        body = ('<rect x="5" y="18" width="54" height="30" rx="7" fill="url(#dg)" stroke="#FFF" stroke-opacity=".3"/>'
                '<path d="M9 21h46" stroke="#FFF" stroke-opacity=".25" stroke-width="2" stroke-linecap="round"/>'
                '<circle cx="50" cy="40" r="2.6" fill="#4CD787"/>')
        if kind == "system":
            body += f'<g transform="translate(6 17) scale(.5)">{SPIRAL}</g>'
        elif kind == "network":
            body += ('<g transform="translate(9 21) scale(1)" fill="none" stroke="#6FB2FF" stroke-width="1.8" '
                     f'stroke-linecap="round">{GLYPHS["network"]}</g>')
        elif kind == "home":
            body += ('<g transform="translate(9 21)" fill="none" stroke="#FF8A96" stroke-width="1.8" '
                     f'stroke-linecap="round" stroke-linejoin="round">{GLYPHS["home"]}</g>')
    return _svg(size, body, defs)


def file_svg(kind="file", size=64):
    """A page with a folded corner and a coloured glyph for the kind of file."""
    light, dark = COLORS[KIND_COLORS.get(kind, "gray")]
    defs = ('<linearGradient id="pg" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#FFF7F8"/>'
            '<stop offset="1" stop-color="#E9D9DC"/></linearGradient>')
    body = ('<path d="M14 4h25l13 13v39a4 4 0 0 1-4 4H14a4 4 0 0 1-4-4V8a4 4 0 0 1 4-4z" fill="url(#pg)" '
            'stroke="#000" stroke-opacity=".18"/><path d="M39 4v9a4 4 0 0 0 4 4h9" fill="#D7C3C7"/>'
            f'<g transform="translate(19 26) scale(1.1)" fill="none" stroke="{dark}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round">'
            + (GLYPHS.get(kind) or GLYPHS["file"]).replace("currentColor", dark) + '</g>'
            f'<path d="M14 56h34" stroke="{light}" stroke-width="3" stroke-linecap="round"/>')
    return _svg(size, body, defs)


def play_badge_svg(size=28):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 28 28">'
            '<circle cx="14" cy="14" r="13" fill="#12090C" fill-opacity=".72" stroke="#FFF" stroke-opacity=".6"/>'
            '<path d="M11 8.5v11l9-5.5z" fill="#FFF"/></svg>')


def tag_dot_svg(tag, size=12):
    color = TAGS.get(tag, tag)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" viewBox="0 0 12 12">'
            f'<circle cx="6" cy="6" r="5" fill="{color}" stroke="#FFF" stroke-opacity=".5"/></svg>')
