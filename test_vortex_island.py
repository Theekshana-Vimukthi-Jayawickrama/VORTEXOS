"""Tests for Vortex Island: state machine, priority/preemption, lifecycle, IPC, spring physics, and rendering."""
import json
import os
from pathlib import Path
import socket
from tempfile import TemporaryDirectory
import unittest

import cairo

import vortex_island as vi
from vortex_island.activities import ActivityKind, Priority, format_duration, make_activity
from vortex_island.animation import SpringMorph, is_reduced_motion
from vortex_island.demo import demo_activities
from vortex_island.ipc import IslandClient, IslandServer, handle_message
from vortex_island.render import IslandRenderer
from vortex_island.state import IslandController, IslandSettings, IslandState
from vortex_island.style import blur_and_saturate_region

ROOT = Path(__file__).resolve().parent


class BrandAndHygieneTests(unittest.TestCase):
    def test_no_competitor_strings_crlf_or_portal_triggers(self):
        forbidden_terms = (
            "apple",
            "iphone",
            "dynamic island",
            "sf symbol",
            "airdrop",
            "airpods",
            "facetime",
            "siri",
        )
        package_files = sorted((ROOT / "vortex_island").glob("*.py"))
        self.assertGreaterEqual(len(package_files), 8)
        for path in package_files:
            raw = path.read_bytes()
            self.assertNotIn(b"\r", raw, f"CRLF found in {path.name}")
            text = raw.decode("utf-8")
            lowered = text.lower()
            for term in forbidden_terms:
                self.assertNotIn(term, lowered, f"Forbidden string {term!r} in {path.name}")
            self.assertNotIn("Gtk.Application(", text, path.name)
            self.assertNotIn("Gtk.ApplicationWindow", text, path.name)


class StateMachineAndQueueTests(unittest.TestCase):
    def setUp(self):
        self.now = 100.0
        self.opened = []
        self.actions = []
        self.changes = 0
        self.ctrl = IslandController(
            on_change=lambda _c: setattr(self, "changes", self.changes + 1),
            on_open_app=lambda act: self.opened.append(act.id),
            on_action=lambda act, aid: self.actions.append((act.id, aid)),
            clock=lambda: self.now,
        )

    def test_resting_compact_to_minimal_dual_and_expanded(self):
        self.assertEqual(self.ctrl.state, IslandState.COMPACT)
        self.assertIsNone(self.ctrl.primary)
        self.assertFalse(self.ctrl.needs_timer_tick())

        self.ctrl.post({"id": "m1", "kind": "music", "title": "Crimson Horizon", "artist": "Vortex"})
        self.assertEqual(self.ctrl.state, IslandState.COMPACT)
        self.assertEqual(self.ctrl.primary.id, "m1")
        self.assertIsNone(self.ctrl.secondary)

        # Second concurrent live activity transitions unexpanded state to MINIMAL (main pill + satellite dot).
        self.ctrl.post({
            "id": "ai1",
            "kind": "training",
            "title": "Vortex-7B-LoRA",
            "step": 900,
            "total_steps": 1800,
            "gpu_percent": 82,
        })
        self.assertEqual(self.ctrl.state, IslandState.MINIMAL)
        self.assertEqual(self.ctrl.primary.id, "m1")
        self.assertEqual(self.ctrl.secondary.id, "ai1")
        self.assertAlmostEqual(self.ctrl.secondary.progress, 0.5)

        # Expand and collapse (Esc behavior)
        self.assertEqual(self.ctrl.expand(), IslandState.EXPANDED)
        self.assertEqual(self.ctrl.collapse(), IslandState.MINIMAL)
        self.assertEqual(self.ctrl.toggle_expand(), IslandState.EXPANDED)
        self.assertEqual(self.ctrl.toggle_expand(), IslandState.MINIMAL)

        # Ending secondary returns cleanly to single-pill COMPACT.
        self.ctrl.end("ai1")
        self.assertEqual(self.ctrl.state, IslandState.COMPACT)

        # Explicit minimal satellite-dot mode even with 1 activity.
        self.assertEqual(self.ctrl.minimize(), IslandState.MINIMAL)
        self.assertEqual(self.ctrl.collapse(), IslandState.COMPACT)

    def test_urgent_preemption_and_restoration(self):
        self.ctrl.post({"id": "music", "kind": "music", "title": "Track A"})
        self.ctrl.post({"id": "train", "kind": "training", "title": "Model B", "step": 10, "total_steps": 100})
        self.ctrl.promote("train")
        self.assertEqual(self.ctrl.primary.id, "train")

        # Urgent incoming voice call preempts even a user-promoted activity.
        call = self.ctrl.post({"id": "call:1", "kind": "call", "caller": "Studio Link", "state": "ringing"})
        self.assertTrue(call.is_urgent)
        self.assertGreaterEqual(call.priority, int(Priority.URGENT))
        self.assertEqual(self.ctrl.primary.id, "call:1")
        self.assertEqual(self.ctrl.secondary.id, "train")

        # Answering keeps call active; hanging up ends it and restores promoted training!
        self.assertTrue(self.ctrl.trigger_action("answer"))
        self.assertEqual(self.ctrl.primary.metadata["state"], "active")
        self.assertFalse(self.ctrl.trigger_action("hangup"))
        self.assertEqual(self.ctrl.primary.id, "train")
        self.assertEqual(self.ctrl.secondary.id, "music")

    def test_screen_recording_is_urgent_and_overrides_fullscreen_autohide(self):
        self.ctrl.post({"id": "music", "kind": "music", "title": "Track A"})
        self.ctrl.expand()
        self.assertEqual(self.ctrl.set_fullscreen_game(True), IslandState.HIDDEN)

        # Urgent screen recording breaks through fullscreen game auto-hide.
        rec = self.ctrl.post({"id": "sys:rec", "kind": "recording", "title": "Screen Recording", "subtitle": "00:45"})
        self.assertTrue(rec.is_urgent)
        self.assertEqual(self.ctrl.primary.id, "sys:rec")
        self.assertNotEqual(self.ctrl.state, IslandState.HIDDEN)

        # Stopping recording hides island again while game remains fullscreen.
        self.ctrl.trigger_action("stop_recording")
        self.assertEqual(self.ctrl.state, IslandState.HIDDEN)
        self.assertEqual(self.ctrl.set_fullscreen_game(False), IslandState.COMPACT)

    def test_all_eight_activity_categories_and_lifecycle_callbacks(self):
        samples = [
            {"id": "a1", "kind": "music", "track": "Neon Pulse", "artist": "Vortex", "elapsed_s": 30, "duration_s": 120},
            {"id": "a2", "kind": "timer", "title": " Tea ", "remaining_s": 90, "total_s": 180, "auto_tick": True},
            {"id": "a3", "kind": "download", "title": "debian.iso", "progress": 0.64, "speed_text": "140 MB/s"},
            {"id": "a4", "kind": "training", "model_name": "Vortex-3B", "step": 250, "total_steps": 1000, "gpu_percent": 75},
            {"id": "a5", "kind": "streaming", "title": "1080p60", "viewers": 412, "bitrate_kbps": 6000, "dropped_frames": 0},
            {"id": "a6", "kind": "charging", "title": "Charging", "level_percent": 88},
            {"id": "a7", "kind": "notification", "app_name": "Files", "title": "Copy complete", "auto_collapse_s": 4.0},
            {"id": "a8", "kind": "call", "caller": "Squad", "state": "active", "duration_s": 65},
        ]
        for item in samples:
            act = make_activity(item, now=self.now)
            self.assertTrue(act.quick_actions())
            left, _right = act.compact_summary()
            self.assertTrue(left)
            self.ctrl.post(act, now=self.now)

        self.assertEqual(len(self.ctrl.activities), 8)
        self.assertEqual(self.ctrl.primary.id, "a8")  # Call is urgent

        # Click inside expanded card triggers open-app callback and collapses.
        self.ctrl.expand()
        self.ctrl.open_primary_app()
        self.assertEqual(self.opened, ["a8"])
        self.assertNotEqual(self.ctrl.state, IslandState.EXPANDED)

        # Swipe/drag dismiss removes primary activity.
        dismissed = self.ctrl.dismiss()
        self.assertEqual(dismissed.id, "a8")
        self.assertNotIn("a8", [a.id for a in self.ctrl.activities])

        # Advance clock past notification auto_collapse_s (4.0s) and verify timer auto_tick.
        self.assertTrue(self.ctrl.needs_timer_tick())
        self.now += 5.0
        self.assertTrue(self.ctrl.tick(now=self.now))
        ids_left = {a.id for a in self.ctrl.activities}
        self.assertNotIn("a7", ids_left)  # Notification auto-expired
        timer_act = next(a for a in self.ctrl.activities if a.id == "a2")
        self.assertAlmostEqual(timer_act.metadata["remaining_s"], 85.0)

        self.ctrl.clear()
        self.assertEqual(self.ctrl.state, IslandState.COMPACT)
        self.assertFalse(self.ctrl.needs_timer_tick())

    def test_fifo_stability_on_in_place_updates(self):
        self.ctrl.post({"id": "dl1", "kind": "download", "title": "First", "progress": 0.1})
        self.ctrl.post({"id": "dl2", "kind": "file_copy", "title": "Second", "progress": 0.2})
        self.assertEqual([a.id for a in self.ctrl.activities], ["dl1", "dl2"])
        self.ctrl.update("dl2", {"progress": 0.85, "speed_text": "210 MB/s"})
        self.assertEqual([a.id for a in self.ctrl.activities], ["dl1", "dl2"])
        self.assertAlmostEqual(self.ctrl.secondary.progress, 0.85)


class SpringPhysicsTests(unittest.TestCase):
    def test_60fps_spring_convergence_and_zero_idle_rest(self):
        morph = SpringMorph(reduced_motion=False)
        morph.configure_for("expanded_multi", hovered=False)
        self.assertTrue(morph.is_animating)

        frames = 0
        while morph.step(1.0 / 60.0) and frames < 240:
            frames += 1
        self.assertLess(frames, 120, "Spring should settle smoothly within ~1.5s at 60fps")
        self.assertFalse(morph.is_animating)
        vals = morph.values()
        self.assertAlmostEqual(vals["width"], 488.0, places=1)
        self.assertAlmostEqual(vals["height"], 210.0, places=1)

    def test_reduced_motion_snaps_immediately(self):
        with TemporaryDirectory() as tmp:
            cfg = Path(tmp) / "settings.json"
            cfg.write_text(json.dumps({"effects": "off"}), encoding="utf-8")
            self.assertTrue(is_reduced_motion(settings_path=cfg))

        morph = SpringMorph(reduced_motion=True)
        morph.configure_for("minimal_dual", hovered=True)
        self.assertFalse(morph.is_animating)
        self.assertEqual(morph.values()["sat_size"], 36.0)

    def test_hover_grow_and_drag_elasticity(self):
        morph = SpringMorph(reduced_motion=True)
        morph.configure_for("compact", hovered=False)
        base_w = morph.values()["width"]
        morph.configure_for("compact", hovered=True)
        self.assertGreater(morph.values()["width"], base_w)

        morph.set_drag(30.0, 40.0, immediate=True)
        self.assertGreater(morph.values()["drag_y"], 10.0)
        morph.release_drag()
        self.assertEqual(morph.values()["drag_y"], 0.0)


@unittest.skipUnless(hasattr(socket, "AF_UNIX"), "AF_UNIX required")
class LocalJsonEventApiTests(unittest.TestCase):
    def test_unix_socket_server_and_client_lifecycle(self):
        with TemporaryDirectory() as tmp:
            sock_path = Path(tmp) / "island.sock"
            stopped = []
            ctrl = IslandController()
            server = IslandServer(ctrl, socket_path=sock_path, on_quit=lambda: stopped.append(True))
            server.start()
            try:
                client = IslandClient(socket_path=sock_path)

                # Send non-blocking requests by pairing client socket or threaded/selector helper
                import threading

                def call(fn):
                    box = {}
                    t = threading.Thread(target=lambda: box.setdefault("res", fn()))
                    t.start()
                    for _ in range(50):
                        if server.poll_once(timeout=0.02):
                            break
                    t.join(timeout=2.0)
                    return box["res"]

                self.assertTrue(call(client.ping)["ok"])
                for act in demo_activities():
                    res = call(lambda a=act: client.post(a))
                    self.assertTrue(res["ok"])

                status = call(client.status)
                self.assertEqual(status["count"], 3)
                self.assertEqual(status["state"], "minimal")
                self.assertEqual(status["primary"]["id"], "demo:music")
                self.assertEqual(status["secondary"]["id"], "demo:training")

                # Update training telemetry over IPC
                upd = call(lambda: client.update("demo:training", step=2100, gpu_percent=85))
                self.assertEqual(upd["activity"]["metadata"]["gpu_percent"], 85)

                # Toggle expand via shortcut IPC command
                toggled = call(client.toggle)
                self.assertEqual(toggled["state"], "expanded")

                # Verify runtime state snapshot JSON written cleanly
                snap_disk = json.loads(server.state_path.read_text(encoding="utf-8"))
                self.assertEqual(snap_disk["state"], "expanded")

                # End activities and stop server
                call(lambda: client.end("demo:music"))
                call(lambda: client.send({"op": "stop"}))
                self.assertEqual(stopped, [True])
            finally:
                server.close()

    def test_handle_message_error_handling(self):
        ctrl = IslandController()
        self.assertFalse(handle_message(ctrl, {"op": "unknown_cmd"})["ok"])
        self.assertFalse(handle_message(ctrl, {"op": "update"})["ok"])


class CairoRendererHeadlessTests(unittest.TestCase):
    def test_renders_compact_minimal_and_expanded_music_plus_training(self):
        ctrl = IslandController()
        renderer = IslandRenderer()

        # Synthetic crimson-ember wallpaper backdrop to verify pill-region blur + saturation
        backdrop = cairo.ImageSurface(cairo.FORMAT_ARGB32, 900, 320)
        bctx = cairo.Context(backdrop)
        grad = cairo.LinearGradient(0, 0, 900, 320)
        grad.add_color_stop_rgb(0.0, 0.25, 0.04, 0.08)
        grad.add_color_stop_rgb(1.0, 0.06, 0.02, 0.03)
        bctx.set_source(grad)
        bctx.paint()
        blurred = blur_and_saturate_region(backdrop, 200, 8, 240, 40)
        self.assertEqual((blurred.get_width(), blurred.get_height()), (240, 40))
        renderer.set_backdrop(backdrop)

        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 500, 248)
        ctx = cairo.Context(surface)
        morph = SpringMorph(reduced_motion=True)

        # 1) Idle compact
        morph.configure_for("idle")
        renderer.draw(ctx, 500, 248, ctrl, morph.values(), window_origin=(200, 6), clock_text="14:30")
        self.assertIsNotNone(renderer.hit_test(250, 24))

        # 2) Dual minimal (Music pill + AI Training satellite dot)
        for act in demo_activities():
            ctrl.post(act)
        morph.configure_for("minimal_dual")
        renderer.draw(ctx, 500, 248, ctrl, morph.values(), window_origin=(200, 6))
        self.assertIsNotNone(renderer.sat_bounds)
        sx, sy, sw, sh = renderer.sat_bounds
        sat_hit = renderer.hit_test(sx + sw * 0.5, sy + sh * 0.5)
        self.assertEqual(sat_hit.kind, "satellite")
        self.assertEqual(sat_hit.target_id, "demo:training")

        # 3) Expanded Music + concurrent AI Training strip + Timer chip
        ctrl.expand()
        morph.configure_for("expanded_multi")
        ctx.set_operator(cairo.OPERATOR_CLEAR)
        ctx.paint()
        ctx.set_operator(cairo.OPERATOR_OVER)
        renderer.draw(ctx, 500, 248, ctrl, morph.values(), window_origin=(200, 6))
        surface.flush()

        # Verify transparent corners outside the pill and opaque/translucent glass inside
        data = surface.get_data()
        stride = surface.get_stride()
        self.assertEqual(data[0 * stride + 0 * 4 + 3], 0, "Top-left corner outside pill must be transparent")
        center_alpha = data[90 * stride + 250 * 4 + 3]
        self.assertGreater(center_alpha, 150, "Expanded glass interior must render visible pixels")

        hit_kinds = {h.kind for h in renderer.hits}
        for expected in ("main", "collapse", "action", "promote", "open_app"):
            self.assertIn(expected, hit_kinds)

    def test_duration_formatting(self):
        self.assertEqual(format_duration(0), "00:00")
        self.assertEqual(format_duration(125), "02:05")
        self.assertEqual(format_duration(3725), "1:02:05")
        self.assertEqual(vi.__version__, "0.9.0")


class Gtk4WindowSmokeTests(unittest.TestCase):
    def test_gtk4_island_window_realizes_when_display_available(self):
        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            self.skipTest("No X11/Wayland display in environment")
        import gi
        gi.require_version("Gtk", "4.0")
        from gi.repository import GLib, Gtk

        if not Gtk.init_check():
            self.skipTest("GTK4 display initialization unavailable")

        ctrl = IslandController()
        for act in demo_activities():
            ctrl.post(act)
        win = vi.IslandWindow(controller=ctrl)
        win.present()
        ctx = GLib.MainContext.default()
        for _ in range(12):
            ctx.iteration(False)
        self.assertEqual(ctrl.state, IslandState.MINIMAL)
        ctrl.expand()
        for _ in range(12):
            ctx.iteration(False)
        self.assertEqual(ctrl.state, IslandState.EXPANDED)
        win.close()
        for _ in range(6):
            ctx.iteration(False)


if __name__ == "__main__":
    unittest.main()


class IslandShapeTests(unittest.TestCase):
    """Black-rectangle regression: window shape must clip to the pill."""

    def test_strips_cover_centre_exclude_corners(self):
        import importlib.util
        # Import helper without GTK: exec only the pure function block.
        src = (ROOT / "vortex_island" / "window.py").read_text()
        start = src.index("def rounded_rect_strips")
        end = src.index("class _XRectangle")
        ns = {}
        exec(src[start:end], ns)
        strips = ns["rounded_rect_strips"](100, 10, 220, 44)
        def inside(px, py):
            return any(x <= px < x + w and y <= py < y + h for x, y, w, h in strips)
        self.assertTrue(inside(210, 32))    # centre
        self.assertTrue(inside(105, 32))    # left edge middle
        self.assertFalse(inside(100, 10))   # corner cut
        self.assertFalse(inside(319, 53))   # corner cut
        self.assertFalse(inside(50, 32))    # outside canvas pill

    def test_window_shapes_bounding_region(self):
        src = (ROOT / "vortex_island" / "window.py").read_text()
        self.assertIn("XShapeCombineRectangles", src)
        self.assertIn("shape_window", src)

    def test_compositor_alpha_no_black_fringe(self):
        # Liquid glass: composited = alpha AA edge, no 1-bit shape; the
        # no-compositor fallback clips to the pill exactly, no glow margin.
        src = (ROOT / "vortex_island" / "window.py").read_text()
        self.assertIn("is_composited", src)
        self.assertIn("clear_shape", src)
        self.assertIn("XShapeCombineMask", src)
        self.assertNotIn("px - 6", src)
        render = (ROOT / "vortex_island" / "render.py").read_text()
        self.assertIn("base_alpha = (0.10", render)  # clear glass, bg reads through


class ExpandedMorphDamageTests(unittest.TestCase):
    """Regression 2 Jan: state=expanded but pill stayed compact on screen
    under picom use-damage because morph frames damaged only the old
    pill bounds + margin."""

    def test_morphing_frames_damage_full_canvas(self):
        from vortex_island.animation import redraw_region
        self.assertIsNone(redraw_region(True, (150, 10, 236, 36)))
        self.assertIsNotNone(redraw_region(False, (150, 10, 236, 36)))
        self.assertIsNone(redraw_region(False, (0, 0, 0, 0)))

    def test_expand_morph_reaches_expanded_geometry(self):
        morph = SpringMorph()
        morph.configure_for("compact", immediate=True)
        morph.configure_for("expanded_multi")
        for _ in range(240):
            if not morph.step(1.0 / 60.0):
                break
        vals = morph.values()
        self.assertGreater(vals["height"], 200.0)
        self.assertGreater(vals["width"], 470.0)
        self.assertGreater(vals["expand_mix"], 0.99)

    def test_window_full_redraw_on_preset_change(self):
        src = (ROOT / "vortex_island" / "window.py").read_text()
        self.assertIn("redraw_region(still_morphing", src)
        self.assertIn("_settle_redraw", src)


class MprisProducerTests(unittest.TestCase):
    def _runner_factory(self, snapshots):
        calls = []
        state = {"i": 0}
        def runner(argv):
            calls.append(list(argv))
            if "metadata" in argv:
                snap = snapshots[min(state["i"], len(snapshots) - 1)]
                state["i"] += 1
                return snap[0]
            if "position" in argv:
                snap = snapshots[min(state["i"] - 1, len(snapshots) - 1)]
                return snap[1]
            return ""
        return runner, calls

    def test_parse_and_payload(self):
        from vortex_island.mpris import activity_payload, parse_metadata
        players = parse_metadata(
            "vlc\tPlaying\tCrimson Horizon\tVortex Synth Ensemble\tAlbum\t238000000\tfile:///tmp/song.mp3\n"
        )
        self.assertEqual(len(players), 1)
        self.assertEqual(players[0]["duration_s"], 238.0)
        payload = activity_payload(players[0], position_s=59.5)
        self.assertEqual(payload["id"], "mpris-vlc")
        self.assertEqual(payload["kind"], "music")
        self.assertAlmostEqual(payload["progress"], 0.25, places=3)
        self.assertFalse(payload["paused"])
        self.assertEqual(payload["metadata"]["elapsed_s"], 59.5)

    def test_poll_posts_updates_and_ends(self):
        from vortex_island.mpris import MprisProducer
        line = "vlc\tPlaying\tReal Song\tReal Artist\t\t120000000\tfile:///tmp/real.wav\n"
        runner, _calls = self._runner_factory([(line, "10.0"), (line, "11.0"), ("", "")])
        ctrl = IslandController()
        producer = MprisProducer(ctrl, runner=runner)
        self.assertTrue(producer.poll())
        self.assertEqual(ctrl.primary.title, "Real Song")
        self.assertAlmostEqual(ctrl.primary.progress, 10.0 / 120.0, places=4)
        producer.poll()
        self.assertAlmostEqual(ctrl.primary.progress, 11.0 / 120.0, places=4)
        producer.poll()  # player gone -> activity ends
        self.assertIsNone(ctrl.primary)

    def test_control_forwards_transport(self):
        from vortex_island.mpris import MprisProducer
        runner, calls = self._runner_factory([("", "")])
        producer = MprisProducer(IslandController(), runner=runner)
        self.assertTrue(producer.control("mpris-vlc", "play_pause"))
        self.assertIn(["playerctl", "-p", "vlc", "play-pause"], calls)
        self.assertFalse(producer.control("demo-music", "play_pause"))

    def test_playerctl_in_packages(self):
        pkgs = (ROOT / "packages.list").read_text().splitlines()
        self.assertIn("playerctl", [p.strip() for p in pkgs])
