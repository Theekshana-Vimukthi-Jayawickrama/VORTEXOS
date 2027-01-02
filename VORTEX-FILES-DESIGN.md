# Vortex Files — design spec (Win7 × Finder mix)

Source: Savi reference images 30 Dec 2026 (WinMac OS concept renders).
Rule: layout/UX inspired-by; own icons, own names, no Apple/Microsoft
logos or trade dress copied. Vortex red-glass identity over the mix.
Vortex already has its own logo (spiral mark, Savi confirmed 30 Dec 2026)
— use it for This PC / system entries / About.

## Window chrome
- Traffic-light dots left (Finder) + minimise/maximise/close right (Win7).
  Pick ONE set in final build if both reads cluttered — reference shows both.
- Tabs in titlebar: This PC / Documents / Games / + (Finder tabs, Win11 style).
- Rounded window corners, soft shadow, glass titlebar (Aero × macOS vibrancy).

## Toolbar row
- Back / Forward / Up arrows left.
- Breadcrumb pill address bar centre (chevrons, folder icon, editable path).
- Search pill right ("Search This PC" -> "Search Vortex").
- Second row (Win7 command bar): Organize, New, cut/copy/paste/share/delete
  icons, Sort, View, overflow. Flat icons, generous spacing (Finder air).

## Sidebar (Finder structure, Win7 content)
- Favorites: Recents, Desktop, Downloads, Documents, Pictures, Music,
  Videos, Games (colored glyphs per item).
- Cloud section: iCloud/OneDrive in reference -> Vortex: Drive / Nextcloud /
  none until accounts exist; do not fake cloud entries.
- This PC (selected, blue pill), Network.
- Vortex additions: AI Models, Captures, Streaming libraries.

## Main pane (This PC home)
- Grouped sections with collapse chevrons: Folders / Devices and drives /
  Recent files (Win7 grouping, Finder whitespace).
- Folders: large colored folder icons (blue/green/pink/purple/yellow per
  type), label under.
- Devices and drives: drive icon + name + capacity bar + "X free of Y"
  (Win7 signature). Linux mounts, no fake C:/D: letters; show real volumes.
- Recent files: thumbnail cards (video still + play badge, doc icons,
  photo thumbs).

## Views
- Icon grid (default), list/details, column view (Finder), gallery/preview
  pane right. Sort + View menus in command bar.
- Tags: colored dots (Finder), sidebar Tags section.
- Status bar bottom (Win7): item count, selected size, free space.

## Desktop context (images 2-3, beyond file manager)
- macOS menu bar top (app menus, clock, control centre panel right:
  Wi-Fi/Bluetooth/brightness/volume/Focus).
- Start menu: Win7 two-column glass (image 3) vs Win11 pinned grid
  (image 2) — Savi to pick; dock/taskbar hybrid bottom, centered icons,
  Recycle Bin right, system tray + clock.
- Settings app: macOS System Settings layout (sidebar + General pane).

## Storage page (Savi reference 30 Dec 2026, Mina OS Settings)
Well-detailed storage page in Vortex Settings, linked from Files > This PC
drive rows. Dark settings sidebar (Network/General/Storage/Accessibility/
Appearance/Desktop & Dock/Displays/Wallpaper/Notifications/Sound/Focus/
Privacy & Security/Apps/Keyboard/Mouse), traffic lights, search.
- Drive header: name + badge ("Main drive for Vortex"), used/free/total line,
  "Updated HH:MM" timestamp.
- Segmented colour bar proportional to categories.
- Category rows: colour dot, name, size right-aligned. Reference rows:
  OS disk, snapshots, AI models, individual games by title, files not in a
  folder, everything else (expandable, honest note when folders can't be
  measured), free space.
- Vortex categories: Vortex system, Snapshots, AI models, Games (per title),
  Streaming captures, Media, Documents, Everything else, Free space.
- Real measurement only (du/statvfs), cached with timestamp; never fake sizes.

## Build route decision (Savi tap pending)
1. Custom Vortex Files app — full spec above, native differentiator.
2. Skin PCManFM (current FM) — theme/icons/layout only; no tabs/column/
   tags/grouped home. Interim look only.
