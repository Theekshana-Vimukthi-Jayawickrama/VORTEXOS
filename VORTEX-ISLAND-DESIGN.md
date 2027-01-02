# Vortex Island — design spec (Dynamic Island for VORTEXOS)

Owner order 30 Dec 2026: Dynamic Island, same functions as Apple,
liquid glass, transparent. Build tool: Antigravity, Gemini Carbon Medium,
on laptop. Layout/UX inspired-by; own name/icons, Vortex spiral + red
glass identity, no Apple assets/trade dress.

## Form
- Top-center floating pill, always on top, liquid glass: transparent,
  backdrop blur + saturation, specular edge highlight, subtle red-glass
  tint. Resting: compact pill (spiral mark / clock / active glyph).
- Spring morph animation between states: compact -> expanded -> minimal
  (two activities: main pill + satellite dot). Animation is the feature;
  60fps, no jank, respects reduced-motion setting.

## Live activities (Apple parity + Vortex)
- Music: artwork thumb + waveform bars; expanded: track, artist,
  play/pause/skip, progress.
- Calls / voice: caller, duration, answer/decline (when call stack exists).
- Timer / stopwatch: countdown ring, pause/cancel on expand.
- Downloads + file copy: progress ring/bar, speed, ETA.
- Notifications: app glyph + title, auto-collapse, click opens app.
- AI training (Vortex): model name, step/epoch, GPU slice %, ETA.
- Streaming (Vortex): live badge, viewers, bitrate, dropped frames.
- System: charging/battery, USB mounted/ejected, network/VPN state,
  screen recording indicator.
- Priority queue: one primary activity, others queue/minimal dot;
  urgent (call, recording) preempts.

## Interaction
- Hover: slight grow + hint. Click: expand. Click expanded: open app.
- Long-press/right-click: quick actions menu. Drag down / swipe: dismiss.
- Keyboard: configurable shortcut toggles expand; Esc collapses.
- Never steals focus from game/fullscreen; auto-hide in fullscreen game
  except urgent, per user setting.

## Tech
- Python + GTK4, layer-shell if compositor supports, else always-on-top
  undecorated window; integrates with vortex_shell. Event API: local
  socket/DBus-style JSON so apps (Files copy, training, streaming) post
  activities. Demo harness posting fake activities for proof.
- Performance budget: idle ~0 CPU, blur only pill region, battery-aware.
- Tests: state machine (compact/expanded/minimal, priority, preempt),
  activity lifecycle, headless where possible.
- Proof: Xvfb/WSLg screenshot compact + expanded music + training states;
  live open on laptop for Savi test like Vortex Files.
- Branch: vortex-island off latest main (latest-first check mandatory).
  Local commit only until Savi says push. PCManFM/shell defaults unchanged.
