# Vortex Island — Build Report (`vortex-island` branch)

Built to `VORTEX-ISLAND-DESIGN.md` off `main` `0.9` (`73e05fc`) for **VORTEXOS** (Debian 13 *trixie* + Python 3.13 + GTK 4.18).

---

## 1. Files & Lines of Code (LOC)

### New Package (`vortex_island/`) & Tests

| File | LOC | Role |
|---|---:|---|
| `vortex_island/__init__.py` | 65 | Public package exports; headless-safe lazy loading of GTK4 window symbols |
| `vortex_island/__main__.py` | 111 | CLI (`start`, `toggle`, `expand`, `collapse`, `minimal`, `dismiss`, `status`, `stop`, `post`, `update`, `end`, `demo`) |
| `vortex_island/activities.py` | 437 | All 8 live activity models (`music`, `call`, `timer`, `transfer`, `notification`, `training`, `streaming`, `system`), priority tiers, quick actions |
| `vortex_island/state.py` | 425 | Headless state machine (`compact`, `minimal`, `expanded`, `hidden`), priority queue, urgent preemption, fullscreen game auto-hide, lifecycle ticking |
| `vortex_island/animation.py` | 258 | 60fps sub-stepped damped spring morph physics (`SpringChannel`, `SpringMorph`), tactile drag elasticity, reduced-motion snap, zero-CPU rest cutoff |
| `vortex_island/ipc.py` | 361 | Non-blocking `AF_UNIX` JSON event server & client (`$XDG_RUNTIME_DIR/vortex-island/island.sock`) + runtime state snapshot JSON |
| `vortex_island/style.py` | 180 | Vortex Red-Glass & Liquid-Glass palette, GTK4 CSS, battery-aware check, 4× downscaled separable pill-region backdrop blur + saturation |
| `vortex_island/render.py` | 1,325 | Cairo liquid-glass capsule shader, specular edge highlight, Vortex 7-arm spiral mark, original vector glyphs, waveform, primary decks & secondary live-activity shelf |
| `vortex_island/window.py` | 707 | Plain `Gtk.Window` (no portal wakeup), `Gtk4LayerShell` with X11 `libX11` dock/above/no-focus/blur fallback, click-through `set_input_region`, hover/click/right-click/long-press/drag/Esc/shortcut controllers |
| `vortex_island/demo.py` | 346 | Demo harness posting live Music + AI Training + Timer activities over Unix-socket IPC, plus Xvfb/WSLg GTK4 proof screenshot capture |
| `test_vortex_island.py` | 383 | 14 unit & GTK4 smoke test suites (headless state machine, preemption, lifecycle, spring convergence, reduced-motion, IPC socket round-trips, Cairo glass render, Xvfb GTK4 window realization) |
| **New Code Total** | **4,598** | **11 new Python files** |

### Modified Existing Files (Minimal Integration Hook)

| File | Diff | Summary |
|---|---:|---|
| `vortex_shell.py` | `+17 / -1` | Added `vortex-shell island [action]` process handoff (`os.execv` into `python3 -m vortex_island` so GTK3 and GTK4 stay cleanly separated), `island()` helper, and an Appearance Settings toggle/stop card; shell defaults unchanged |
| `packages.list` | `+1 / -0` | Added `gir1.2-gtk-4.0` (verified in Debian 13 *trixie*: `4.18.6+ds-2`, pulls `libgtk-4-1`, `gir1.2-pango-1.0`, `gir1.2-graphene-1.0`, `gir1.2-gdkpixbuf-2.0`) |

### Proof Artifacts

- `vortex-island-compact.png` — Live GTK 4.18 render showing the top-center floating liquid-glass compact Music pill (Vortex spiral cover, track title, coral waveform) paired with the detached minimal satellite dot (AI Training neural chip + ember progress ring) refracting the blurred/saturated Vortex spiral backdrop.
- `vortex-island-expanded.png` — Live GTK 4.18 render showing Music expanded (`Crimson Horizon`, `Vortex Synth Ensemble · Liquid Red · 24-bit`, `01:44 / -02:14`, waveform, `Prev` / `Pause` / `Next` / `Open`) with concurrent AI Training (`Vortex-7B-LoRA · 1,840/3,000 · GPU 78% · ETA 14m`) and Timer (`04:18`) visible in the docked lower glass shelf.

---

## 2. Test Results

Executed inside WSL Debian (`wsl -d Debian`, Python 3.13.5, GTK 4.18.6):

1. **Headless Vortex Island suite** (`DISPLAY=` / `WAYLAND_DISPLAY=` unset):
   - `python3 -m unittest test_vortex_island -v` → **13 passed, 1 skipped (GTK4 display check), 0 failures** (`0.13s`).
2. **Xvfb GTK4 Vortex Island suite** (`GDK_BACKEND=x11 xvfb-run -a`):
   - `GDK_BACKEND=x11 xvfb-run -a python3 -m unittest test_vortex_island -v` → **14 passed, 0 skipped, 0 failures** (`0.42s`).
3. **Full VORTEXOS repository test suite**:
   - `python3 -m unittest discover -s . -p 'test_*.py'` → **311 tests passed in 4.27s, 0 failures** (all 297 baseline OS/config/desktop/UI/CRLF/portal tests + 14 Vortex Island tests).

---

## 3. Launch & Usage Commands

### Start Vortex Island (WSLg Laptop or VORTEXOS Desktop)

```bash
# Direct module launch (or via vortex_shell.py hook)
python3 -m vortex_island
# Equivalent shell hook:
python3 vortex_shell.py island
```

### Run the Live Demo Harness (Music + AI Training + Timer)

```bash
# Auto-starts Vortex Island if not running, posts Music + AI Training + Timer, and streams live updates:
python3 -m vortex_island demo

# Seed demo activities immediately and leave expanded for interactive testing:
python3 -m vortex_island demo --seed-only --expanded

# Regenerate Xvfb GTK4 proof screenshots:
GDK_BACKEND=x11 GSK_RENDERER=cairo xvfb-run -a -s "-screen 0 1280x720x24" python3 -m vortex_island demo --screenshots
```

### Keyboard & Window Controls

```bash
# Toggle compact/minimal <-> expanded (bindable to any WM shortcut):
python3 vortex_shell.py island toggle

# Collapse / minimize to satellite dot / stop:
python3 vortex_shell.py island collapse
python3 vortex_shell.py island minimal
python3 vortex_shell.py island stop
```

- **Pointer**: Hover grows the pill with a specular glow hint; left-click expands; left-click on the minimal satellite dot promotes & expands the secondary activity; left-click on the expanded header opens the owning app; right-click or long-press opens the Quick Actions popover; downward drag (`>= 32 px`) or horizontal swipe (`>= 48 px`) dismisses.
- **Keyboard**: `Esc` collapses expanded view; `<Control><Shift>i` (configurable via `--shortcut`) toggles expand.

### Posting Live Activities from Any App (CLI or Python)

```bash
# Post or replace a live activity over the local Unix socket:
python3 -m vortex_island post '{"id":"ai:job","kind":"training","title":"Vortex-7B-LoRA","step":1840,"total_steps":3000,"gpu_percent":78,"eta_text":"14m 20s"}'

# Stream a partial update:
python3 -m vortex_island update ai:job '{"step":1920,"gpu_percent":81}'

# End an activity:
python3 -m vortex_island end ai:job
```

```python
from vortex_island import post_activity, update_activity, end_activity

post_activity({
    "id": "copy:batch1",
    "kind": "file_copy",
    "title": "Copying 24 textures",
    "progress": 0.45,
    "speed_text": "184 MB/s",
    "eta_text": "9s",
})
update_activity("copy:batch1", progress=0.82)
end_activity("copy:batch1")
```

---

## 4. Architecture & Integration Notes

- **Zero Idle CPU Budget**:
  - No background polling threads. Unix domain socket commands wake `GLib.io_add_watch` strictly on incoming client bytes.
  - GTK4 `add_tick_callback` runs at 60fps **only** during active spring morph transitions (or active music waveform playback when on AC power or hovered/expanded) and returns `GLib.SOURCE_REMOVE` the instant spring velocity settles.
  - Resting clock redraws align to `:00` minute boundaries (1 wakeup/min).
  - Reduced-motion (`VORTEX_REDUCED_MOTION=1`, GTK `gtk-enable-animations=False`, or VORTEXOS `~/.config/vortex/settings.json` `"effects": "off"`) bypasses spring frames and snaps immediately.
- **No Portal / Sound Wakeup**:
  - Uses plain `Gtk.Window` + `GLib.MainLoop` (never `Gtk.Application`), matching VORTEXOS 0.8.2 architecture so `xdg-desktop-portal` and PipeWire are never woken unnecessarily.
- **Focus & Compositor Blur Integration**:
  - Uses `Gtk4LayerShell` (`LAYER_OVERLAY`, `KEYBOARD_MODE_NONE`) on Wayland layer-shell compositors, with automatic X11 `libX11` fallback (`_NET_WM_WINDOW_TYPE_DOCK`, `_NET_WM_STATE_ABOVE`, `_NET_WM_STATE_SKIP_TASKBAR`, `WM_HINTS.input = 0` when unexpanded, `_KDE_NET_WM_BLUR_BEHIND_REGION`, and dynamic `Gdk.Surface.set_input_region` click-through mask).
  - Window title/class matches VORTEXOS's existing `/etc/xdg/vortex/picom.conf` rule (`class_g *= 'ortex' { blur-background = true; }`) for hardware dual-kawase blur, with built-in pill-region Cairo blur + saturation when a backdrop surface is supplied.
- **Future ISO Image Hook (When Ready to Enable in `build.sh`)**:
  - Existing files (`build.sh`, `vortex_session.py`, IceWM defaults, PCManFM defaults) were left untouched per constraints. When packaging into the live ISO, add `cp -R "$src/vortex_island" "$base/usr/local/lib/vortex/vortex_island"` in `build.sh` and optionally bind a shortcut to `/usr/local/bin/vortex-shell island toggle` in `/etc/X11/icewm/keys`.
