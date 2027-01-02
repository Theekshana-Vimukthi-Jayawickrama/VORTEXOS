"""GTK 4 stylesheet: Vortex red glass over the Win7 x Finder layout.

Text colours are the same readable pairs the Vortex shell uses (test_config
checks their contrast on #241116).
"""
TEXT = "#FFF3F4"
DIM = "#D2B4B9"
ACCENT = "#FF6B78"
GOOD = "#86E3AE"
WARN = "#FFC46B"
BASE = "#12090C"

CSS = """
* { font-family: "Inter", "DejaVu Sans", sans-serif; }
window.vortex-files { background-color: #12090C; color: #FFF3F4; border-radius: 14px;
  background-image: radial-gradient(circle at 88% 0%, rgba(255,36,62,.24), rgba(255,36,62,0) 58%),
    radial-gradient(circle at 0% 100%, rgba(150,10,36,.20), rgba(150,10,36,0) 52%); }
window.vortex-files.maximized { border-radius: 0; }
.vf-frame { border: 1px solid rgba(255,190,198,.22); border-radius: 14px; }
window.vortex-files.maximized .vf-frame { border-radius: 0; border-width: 0; }
.vf-dialog { background-color: #1A0D11; color: #FFF3F4; border: 1px solid rgba(255,190,198,.28);
  border-radius: 14px; padding: 16px; }
.vf-titlebar { padding: 6px 10px 2px 10px; min-height: 38px;
  background-image: linear-gradient(to bottom, rgba(255,120,136,.22), rgba(255,64,85,.06));
  border-bottom: 1px solid rgba(255,190,198,.10); }
.vf-traffic button { min-width: 13px; min-height: 13px; padding: 0; margin: 0 3px; border-radius: 99px;
  border: 1px solid rgba(0,0,0,.35); box-shadow: inset 0 1px rgba(255,255,255,.35); }
.vf-traffic button.close { background: #FF5F57; }
.vf-traffic button.minimize { background: #FFBD2E; }
.vf-traffic button.maximize { background: #28C840; }
.vf-traffic button:hover { filter: brightness(1.15); }
.vf-wincontrols button { min-width: 40px; min-height: 24px; padding: 0; border-radius: 6px;
  background: transparent; border: none; color: #FFF3F4; }
.vf-wincontrols button:hover { background: rgba(255,190,198,.16); }
.vf-wincontrols button.close:hover { background: #E5203A; color: #FFFFFF; }
.vf-tab { background: transparent; border: 1px solid transparent; border-radius: 10px 10px 0 0;
  padding: 3px 4px 3px 10px; margin: 0 2px; color: #D2B4B9; }
.vf-tab.active { background: rgba(255,205,212,.13); border-color: rgba(255,190,198,.20);
  border-bottom-color: transparent; color: #FFF3F4; }
.vf-tab button { background: transparent; border: none; padding: 0 4px; min-height: 18px; min-width: 18px;
  color: #D2B4B9; border-radius: 6px; }
.vf-tab button:hover { background: rgba(255,150,162,.26); color: #FFF3F4; }
.vf-tab .tab-label { padding: 2px 4px; }
.vf-toolbar { padding: 6px 10px; }
.vf-commandbar { padding: 4px 10px; border-top: 1px solid rgba(255,190,198,.08);
  border-bottom: 1px solid rgba(255,190,198,.10);
  background-image: linear-gradient(to bottom, rgba(255,205,212,.07), rgba(255,170,180,.02)); }
button, menubutton > button { background: rgba(255,190,198,.10); color: #FFF3F4; border: 1px solid rgba(255,190,198,.16);
  border-radius: 9px; padding: 4px 10px; box-shadow: none; text-shadow: none; }
button:hover, menubutton > button:hover { background: rgba(255,150,162,.24); }
button:disabled { color: #9A7A80; background: rgba(255,190,198,.04); }
button.flat, .vf-commandbar button, .vf-commandbar menubutton > button { background: transparent; border-color: transparent; }
.vf-commandbar button:hover, .vf-commandbar menubutton > button:hover, button.flat:hover {
  background: rgba(255,150,162,.20); border-color: rgba(255,190,198,.18); }
button.suggested { background: linear-gradient(to bottom, #E5203A, #C20F2A); color: #FFFFFF; border-color: #FF5A68; }
button.toggled, button:checked { background: rgba(229,32,58,.55); color: #FFFFFF; border-color: rgba(255,107,120,.7); }
.vf-pill { background: rgba(8,3,5,.55); border: 1px solid rgba(255,190,198,.22); border-radius: 99px;
  padding: 1px 6px; min-height: 30px; }
.vf-pill button.crumb { background: transparent; border: none; padding: 2px 6px; border-radius: 99px; }
.vf-pill button.crumb:hover { background: rgba(255,150,162,.22); }
.vf-pill .chevron { color: #9A7A80; }
.vf-pill entry, .vf-pill text { background: transparent; border: none; box-shadow: none; color: #FFF3F4; }
entry, searchentry { background: rgba(8,3,5,.55); color: #FFF3F4; border: 1px solid rgba(255,190,198,.22);
  border-radius: 99px; padding: 4px 12px; min-height: 30px; box-shadow: none; }
entry:focus-within, searchentry:focus-within { border-color: #FF6B78; }
.vf-sidebar { background-color: rgba(6,2,3,.45); border-right: 1px solid rgba(255,190,198,.10); }
.vf-sidebar list { background: transparent; }
.vf-sidebar row { padding: 4px 10px; margin: 1px 8px; border-radius: 8px; color: #FFF3F4; }
.vf-sidebar row:hover { background: rgba(255,120,136,.14); }
.vf-sidebar row:selected { background: linear-gradient(to bottom, rgba(229,32,58,.78), rgba(194,15,42,.78));
  color: #FFFFFF; }
.vf-sidebar row.section { padding: 12px 12px 2px 14px; background: transparent; }
.vf-section-title { color: #D2B4B9; font-size: 11px; font-weight: 700; letter-spacing: 1px; }
.vf-main { background-color: rgba(255,205,212,.025); }
.vf-group-title { font-weight: 700; font-size: 13px; color: #FFF3F4; }
.vf-group { margin: 6px 18px; }
flowbox, flowboxchild { background: transparent; }
flowboxchild { border-radius: 12px; padding: 4px; }
flowboxchild:hover { background: rgba(255,120,136,.12); }
flowboxchild:selected { background: rgba(229,32,58,.42); }
.vf-item-label { color: #FFF3F4; font-size: 12px; }
.vf-drive { padding: 8px 10px; border-radius: 12px; min-width: 250px;
  background-image: linear-gradient(to bottom, rgba(255,205,212,.09), rgba(255,170,180,.04));
  border: 1px solid rgba(255,190,198,.13); }
.vf-drive .name { font-weight: 600; }
.dim { color: #D2B4B9; font-size: 12px; }
.accent { color: #FF6B78; }
.good { color: #86E3AE; }
.warn { color: #FFC46B; }
levelbar trough { background: rgba(255,190,198,.16); border-radius: 4px; min-height: 7px; border: none; padding: 0; }
levelbar block.filled { background: linear-gradient(to right, #FF6B78, #E5203A); border-radius: 4px; }
levelbar block.filled.full, levelbar block.vortex-full { background: #FFB347; }
levelbar block.empty { background: transparent; }
.vf-recent { padding: 6px; border-radius: 12px; }
.vf-thumb { border-radius: 10px; background-color: rgba(255,205,212,.06); }
list { background: transparent; }
list.vf-details row { padding: 3px 12px; border-radius: 8px; margin: 0 8px; }
list.vf-details row:hover { background: rgba(255,120,136,.12); }
list.vf-details row:selected { background: rgba(229,32,58,.45); }
.vf-details-header { padding: 4px 20px; color: #D2B4B9; font-size: 11px; font-weight: 700;
  border-bottom: 1px solid rgba(255,190,198,.10); }
.vf-column { border-right: 1px solid rgba(255,190,198,.10); min-width: 220px; }
.vf-column row { padding: 3px 10px; border-radius: 7px; margin: 0 6px; }
.vf-column row:selected { background: rgba(229,32,58,.55); }
.vf-preview { background-color: rgba(6,2,3,.35); border-left: 1px solid rgba(255,190,198,.10); padding: 16px; }
.vf-preview .name { font-weight: 700; font-size: 15px; }
.vf-preview .mono { font-family: "DejaVu Sans Mono", monospace; font-size: 11px; color: #FBE9EB; }
.vf-statusbar { padding: 4px 14px; color: #D2B4B9; font-size: 12px; border-top: 1px solid rgba(255,190,198,.10);
  background-color: rgba(6,2,3,.35); }
.vf-empty { color: #D2B4B9; font-size: 14px; }
.vf-error { color: #FFC46B; }
expander title { color: #FFF3F4; }
popover contents, popover > arrow { background-color: #241116; color: #FFF3F4; border: 1px solid rgba(255,190,198,.24); }
popover button { background: transparent; border-color: transparent; }
popover button:hover { background: rgba(255,120,136,.20); }
scrolledwindow, viewport { background: transparent; }
/* Storage page (Settings > Storage) */
.st-sidebar { background-color: #0C0507; border-right: 1px solid rgba(255,190,198,.10); }
.st-sidebar row { padding: 6px 12px; margin: 1px 8px; border-radius: 8px; }
.st-sidebar row:selected { background: linear-gradient(to bottom, rgba(229,32,58,.78), rgba(194,15,42,.78)); }
.st-card { background-image: linear-gradient(to bottom, rgba(255,205,212,.09), rgba(255,170,180,.04));
  border: 1px solid rgba(255,190,198,.14); border-radius: 14px; padding: 16px; }
.st-title { font-size: 22px; font-weight: 700; }
.st-badge { background: rgba(229,32,58,.30); color: #FFF3F4; border: 1px solid rgba(255,107,120,.55);
  border-radius: 99px; padding: 1px 9px; font-size: 11px; font-weight: 600; }
.st-row { padding: 7px 4px; border-bottom: 1px solid rgba(255,190,198,.07); }
.st-size { font-weight: 600; }
"""


def contrast_ratio(fore, back):
    def lum(color):
        channels = [int(color[i:i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in channels]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]
    a, b = sorted((lum(fore), lum(back)), reverse=True)
    return (a + 0.05) / (b + 0.05)
