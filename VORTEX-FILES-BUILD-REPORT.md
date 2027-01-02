# Vortex Files — Build Report

## Summary
Built **Vortex Files** (`vortex_files/`), the Windows 7 × macOS Finder file manager and real-measurement **Storage** page for Vortex OS (`0.8.2`, `HEAD 5d46c1b`), implementing `VORTEX-FILES-DESIGN.md` in Python + GTK 4 with Vortex's red-glass aesthetic and spiral identity.

- **Headless core vs GTK 4 UI**: Core modules (`places`, `fsops`, `drives`, `recents`, `tags`, `trash`, `storage`, `icons`, `style`) have zero GTK/display imports and run headlessly.
- **No portal memory leak**: Uses plain `Gtk.Window` + `GLib.MainLoop` (no `Gtk.Application` / `Gtk.ApplicationWindow`), matching Vortex OS's low-memory window discipline.
- **Safe delete**: Delete always opens a confirmation dialog and moves items to freedesktop.org Trash (`trash.move_to_trash`), with restore support in `Trash` — never permanent delete.
- **Own identity & real Linux volumes**: Custom SVG glass folders, drive icons, file icons, coloured tag dots, and Vortex 3-arm spiral mark. Volumes come from `/proc/self/mountinfo` + `os.statvfs` with no fake drive letters.

## Files Created & Modified

| Path | Lines | Purpose |
| --- | ---: | --- |
| `vortex_files/__init__.py` | 31 | Package metadata & `gtk_available()` guard |
| `vortex_files/__main__.py` | 49 | CLI entry point (`python3 -m vortex_files [PATH...] \| --storage [MOUNT]`) |
| `vortex_files/places.py` | 202 | Favorites, Libraries (`AI Models`, `Captures`, `Streaming`), real Cloud check, XDG dirs, config |
| `vortex_files/fsops.py` | 343 | Directory listing, sorting, breadcrumbs, history, create/rename/copy/move, recursive search |
| `vortex_files/drives.py` | 223 | `/proc/self/mountinfo` parser, Btrfs subvolume dedup, `statvfs` usage, network/GVFS mounts |
| `vortex_files/recents.py` | 150 | `recently-used.xbel` reader/writer, folder fallback, freedesktop thumbnail lookup |
| `vortex_files/tags.py` | 85 | Finder-style 7-colour tag persistence (`~/.local/share/vortex/tags.json`) |
| `vortex_files/trash.py` | 165 | freedesktop.org Trash (`~/.local/share/Trash` & per-mount `.Trash-UID`) + non-clobbering restore |
| `vortex_files/storage.py` | 284 | Real block-walk (`st_blocks`) + `statvfs` measurement, per-title Games, OBS capture rule, cache |
| `vortex_files/icons.py` | 183 | Vortex SVG icon generator (spiral logo, coloured glass folders, drives, files, play badge, glyphs) |
| `vortex_files/style.py` | 136 | GTK 4 red-glass stylesheet & WCAG contrast ratio helper |
| `vortex_files/ui.py` | 1,831 | GTK 4 file manager window (traffic lights + Win7 controls, tabs, breadcrumb/search pills, command bar, sidebar, grouped This PC home, icon/list/column views, preview pane, confirm-to-Trash dialog, status bar) |
| `vortex_files/storage_ui.py` | 486 | GTK 4 Settings > Storage window (settings sidebar, drive header + badge, segmented Cairo bar, all 9 Vortex category rows, expandable Games & Everything else, honest unmeasured notes) |
| `test_vortex_files.py` | 422 | Unit tests for all headless core modules + GTK 4 UI smoke test (`FilesWindow` & `StorageWindow`) |
| `packages.list` | +4 | Added `gir1.2-gtk-4.0` and `librsvg2-common` (for minbase `--no-install-recommends` SVG loading); preserved `pcmanfm` fallback |
| `vortex-files-proof.png` | binary | Xvfb GTK 4.18 rendered proof screenshot of the `This PC` Home pane |

## Tests Run & Results
- **Vortex Files suite under Xvfb + GTK 4.18 (Debian 13 trixie WSL)**:
  - `xvfb-run -a python3 -B -m unittest -v test_vortex_files` -> **13 tests, 0 failures, 0 errors (`OK`)**
- **Full Vortex OS repository test suite (Debian 13 trixie WSL + Xvfb)**:
  - `xvfb-run -a python3 -B -m unittest` -> **301 tests, 0 failures, 0 errors (`OK`)**
- **Headless Windows Python (no `gi` / no display)**:
  - `python -B -m unittest -v test_vortex_files` -> **13 tests ran, 12 passed, 1 UI test skipped cleanly (`OK (skipped=1)`)**

## How to Launch
```sh
# Open Vortex Files on the This PC Home pane (with Documents & Games tabs when present)
python3 -m vortex_files

# Open specific folder(s) in tabs
python3 -m vortex_files ~/Documents ~/Downloads

# Open the Storage breakdown page directly
python3 -m vortex_files --storage
python3 -m vortex_files --storage /
```

## Known Gaps / Next Steps
1. **ISO image installation hook**: `build.sh` currently installs top-level `vortex*.py` modules and keeps `pcmanfm` as the default taskbar/desktop file manager. When ready to ship on the ISO alongside `pcmanfm`, copy `vortex_files/` into `/usr/local/lib/vortex/vortex_files`, add a `/usr/local/bin/vortex-files` launcher + `.desktop` entry, and keep `pcmanfm` intact as fallback.
2. **Thumbnail generation**: `recents.thumbnail_path` displays existing `~/.cache/thumbnails` and scales local images directly; generating persistent video frame stills via `ffmpeg`/`gstreamer` on background open can be added in a future slice.
3. **Btrfs snapshot exclusive size**: Without Btrfs quotas enabled (`btrfs quota enable`), exclusive snapshot sizes cannot be read unprivileged; the Storage page explicitly reports this honestly instead of estimating.
