"""Demo harness for Vortex Island posting fake Music, AI Training, and Timer activities."""
import argparse
import os
from pathlib import Path
import subprocess
import sys
import time
from typing import Any, Dict, List, Optional

from .ipc import IslandClient, runtime_socket_path


def sample_music_activity() -> Dict[str, Any]:
    return {
        "id": "demo:music",
        "kind": "music",
        "title": "Crimson Horizon",
        "subtitle": "Vortex Synth Ensemble",
        "album": "Liquid Red · 24-bit",
        "playing": True,
        "elapsed_s": 104,
        "duration_s": 238,
        "progress": 104 / 238,
        "cover_primary": "#FF3B56",
        "cover_secondary": "#2A0814",
        "waveform": [0.44, 0.92, 0.64, 0.98, 0.54, 0.78],
    }


def sample_training_activity() -> Dict[str, Any]:
    return {
        "id": "demo:training",
        "kind": "training",
        "title": "Vortex-7B-LoRA",
        "subtitle": "Epoch 2/4 · Fine-tuning adapter",
        "epoch": 2,
        "total_epochs": 4,
        "step": 1840,
        "total_steps": 3000,
        "gpu_percent": 78,
        "loss": 0.412,
        "eta_s": 860,
        "eta_text": "14m 20s",
    }


def sample_timer_activity() -> Dict[str, Any]:
    return {
        "id": "demo:timer",
        "kind": "timer",
        "subkind": "countdown",
        "title": "Focus Sprint",
        "remaining_s": 258,
        "total_s": 600,
        "auto_tick": True,
        # Lower priority than music in the demo so Music + AI Training showcase primary + satellite,
        # while Timer remains queued and promotable.
        "priority": 48,
    }


def demo_activities() -> List[Dict[str, Any]]:
    return [
        sample_music_activity(),
        sample_training_activity(),
        sample_timer_activity(),
    ]


def ensure_island_running(socket_path: Optional[Path] = None, wait_s: float = 4.0) -> IslandClient:
    sock = runtime_socket_path(socket_path)
    client = IslandClient(socket_path=sock)
    try:
        if client.ping().get("ok"):
            return client
    except OSError:
        pass

    env = dict(os.environ)
    env["VORTEX_ISLAND_SOCKET"] = str(sock)
    repo_root = str(Path(__file__).resolve().parent.parent)
    subprocess.Popen(
        [sys.executable, "-m", "vortex_island", "start", "--socket", str(sock)],
        cwd=repo_root,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        try:
            if client.ping().get("ok"):
                return client
        except OSError:
            time.sleep(0.08)
    raise RuntimeError(f"Vortex Island did not start on socket {sock}")


def run_demo(
    socket_path: Optional[Path] = None,
    steps: int = 8,
    interval: float = 0.6,
    expand_after: int = 3,
    cleanup: bool = False,
    autostart: bool = True,
) -> Dict[str, Any]:
    """Post fake Music + AI Training + Timer activities and stream live telemetry updates."""
    client = ensure_island_running(socket_path) if autostart else IslandClient(socket_path=socket_path)

    for act in demo_activities():
        client.post(act)

    elapsed = 104
    train_step = 1840
    remaining = 258
    for idx in range(max(0, steps)):
        if expand_after >= 0 and idx == expand_after:
            client.send({"op": "state", "action": "expand"})
        time.sleep(interval)
        elapsed = min(238, elapsed + 2)
        train_step = min(3000, train_step + 15)
        remaining = max(0, remaining - 2)
        gpu = 76 + ((idx * 3) % 9)
        eta_s = max(60, 860 - idx * 14)
        client.update(
            "demo:music",
            elapsed_s=elapsed,
            progress=elapsed / 238,
            waveform=[
                round(0.35 + ((idx * 17 + b * 23) % 60) / 100.0, 2)
                for b in range(6)
            ],
        )
        client.update(
            "demo:training",
            step=train_step,
            gpu_percent=gpu,
            loss=round(max(0.18, 0.412 - idx * 0.006), 3),
            eta_s=eta_s,
            eta_text=f"{eta_s // 60}m {eta_s % 60:02d}s",
        )
        client.update(
            "demo:timer",
            remaining_s=remaining,
            progress=1.0 - (remaining / 600.0),
        )

    status = client.status()
    if cleanup:
        for act_id in ("demo:music", "demo:training", "demo:timer"):
            client.end(act_id)
        client.collapse()
    return status


def capture_proof_screenshots(
    compact_path: Path,
    expanded_path: Path,
    viewport_size: tuple = (920, 310),
) -> None:
    """Render live GTK4 IslandWindow states via IPC under Xvfb/WSLg and save PNG proofs."""
    import tempfile
    import threading
    import cairo
    import gi

    gi.require_version("Gtk", "4.0")
    gi.require_version("Gdk", "4.0")
    gi.require_version("Gsk", "4.0")
    gi.require_version("Graphene", "1.0")
    from gi.repository import Gdk, GLib, Graphene, Gtk

    from .ipc import IslandServer
    from .render import draw_vortex_spiral
    from .state import IslandController
    from .window import CANVAS_HEIGHT, CANVAS_WIDTH, TOP_MARGIN, IslandWindow

    Gtk.init()
    vw, vh = viewport_size

    # Build rich VORTEXOS red-spiral desktop backdrop (uses repo wallpaper cropped/scaled + luminous spiral detail
    # directly behind the top-center pill so liquid-glass refraction, blur, and saturation are unmistakable).
    backdrop = cairo.ImageSurface(cairo.FORMAT_ARGB32, vw, vh)
    bctx = cairo.Context(backdrop)
    bg = cairo.LinearGradient(0, 0, vw, vh)
    bg.add_color_stop_rgb(0.0, 0.16, 0.032, 0.058)
    bg.add_color_stop_rgb(0.50, 0.065, 0.018, 0.032)
    bg.add_color_stop_rgb(1.0, 0.12, 0.024, 0.044)
    bctx.set_source(bg)
    bctx.paint()

    # Luminous crimson-coral desktop light ribbons behind top-center pill to showcase glass blur + saturation
    for gx, gy, gr, col, al in (
        (vw * 0.44, 38.0, 190.0, (0.96, 0.16, 0.30), 0.46),
        (vw * 0.60, 118.0, 220.0, (1.0, 0.42, 0.28), 0.30),
        (vw * 0.28, 175.0, 210.0, (0.72, 0.06, 0.22), 0.32),
    ):
        rad = cairo.RadialGradient(gx, gy, 4.0, gx, gy, gr)
        rad.add_color_stop_rgba(0.0, *col, al)
        rad.add_color_stop_rgba(0.55, *col, al * 0.38)
        rad.add_color_stop_rgba(1.0, *col, 0.0)
        bctx.set_source(rad)
        bctx.paint()

    draw_vortex_spiral(bctx, vw * 0.54, 126.0, 168.0, phase=0.35)

    win_x = (vw - CANVAS_WIDTH) // 2
    win_y = TOP_MARGIN

    with tempfile.TemporaryDirectory() as tmp:
        sock_path = Path(tmp) / "proof.sock"
        ctrl = IslandController()
        server = IslandServer(ctrl, socket_path=sock_path)
        server.start()
        win = IslandWindow(controller=ctrl, server=server, backdrop=backdrop)
        win._window_origin = (win_x, win_y)
        win.present()

        main_ctx = GLib.MainContext.default()
        client = IslandClient(socket_path=sock_path)

        def pump(frames: int = 24, dt_sleep: float = 0.006) -> None:
            for _ in range(frames):
                while main_ctx.pending():
                    main_ctx.iteration(False)
                if win.morph.is_animating:
                    win.morph.step(1.0 / 60.0)
                    win.area.queue_draw()
                time.sleep(dt_sleep)
            win.morph.snap()
            win._wave_phase = 0.65
            win.area.queue_draw()
            for _ in range(10):
                while main_ctx.pending():
                    main_ctx.iteration(False)

        def ipc_send(payload: Dict[str, Any]) -> Dict[str, Any]:
            out: Dict[str, Any] = {}
            th = threading.Thread(target=lambda: out.setdefault("reply", client.send(payload)))
            th.start()
            deadline = time.monotonic() + 2.0
            while th.is_alive() and time.monotonic() < deadline:
                main_ctx.iteration(False)
                server.accept_pending()
                time.sleep(0.005)
            th.join(timeout=1.0)
            return out.get("reply", {})

        def snapshot_gtk4_to_png(dest: Path) -> None:
            win._window_origin = (win_x, win_y)
            paintable = Gtk.WidgetPaintable.new(win.area)
            gtk_snap = Gtk.Snapshot.new()
            paintable.snapshot(gtk_snap, CANVAS_WIDTH, CANVAS_HEIGHT)
            node = gtk_snap.to_node()

            frame = cairo.ImageSurface(cairo.FORMAT_ARGB32, vw, vh)
            fctx = cairo.Context(frame)
            fctx.set_source_surface(backdrop, 0, 0)
            fctx.paint()

            if node is not None and win.get_native() is not None and win.get_native().get_renderer() is not None:
                renderer = win.get_native().get_renderer()
                rect = Graphene.Rect()
                rect.init(0, 0, CANVAS_WIDTH, CANVAS_HEIGHT)
                texture = renderer.render_texture(node, rect)
                with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tf:
                    tex_png = Path(tf.name)
                try:
                    texture.save_to_png(str(tex_png))
                    pill_surf = cairo.ImageSurface.create_from_png(str(tex_png))
                    fctx.set_source_surface(pill_surf, win_x, win_y)
                    fctx.paint()
                finally:
                    tex_png.unlink(missing_ok=True)
            else:
                fctx.save()
                fctx.translate(win_x, win_y)
                win.renderer.draw(
                    fctx,
                    CANVAS_WIDTH,
                    CANVAS_HEIGHT,
                    win.controller,
                    win.morph.values(),
                    window_origin=(win_x, win_y),
                    wave_phase=win._wave_phase,
                )
                fctx.restore()

            dest.parent.mkdir(parents=True, exist_ok=True)
            frame.write_to_png(str(dest))

        try:
            # Post live Music + AI Training + Timer over the real Unix-socket JSON API
            for act in demo_activities():
                ipc_send({"op": "post", "activity": act})
            pump(frames=36)
            snapshot_gtk4_to_png(compact_path)

            # Expand over IPC so Music is expanded + AI Training & Timer are visible
            ipc_send({"op": "state", "action": "expand"})
            pump(frames=42)
            snapshot_gtk4_to_png(expanded_path)
        finally:
            win.close()
            pump(frames=4)
            server.close()


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Post demo live activities to Vortex Island.")
    parser.add_argument("--socket", type=Path, default=None, help="Unix socket path override")
    parser.add_argument("--steps", type=int, default=6, help="Number of live telemetry updates to stream")
    parser.add_argument("--interval", type=float, default=0.5, help="Seconds between updates")
    parser.add_argument("--seed-only", action="store_true", help="Post activities immediately without stepping")
    parser.add_argument("--expanded", action="store_true", help="Leave island in expanded state")
    parser.add_argument("--cleanup", action="store_true", help="End demo activities when finished")
    parser.add_argument("--screenshots", action="store_true", help="Render GTK4 compact + expanded PNG proof files")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parent.parent, help="Output folder for PNG proofs")
    args = parser.parse_args(argv)

    if args.screenshots:
        compact_out = args.out_dir / "vortex-island-compact.png"
        expanded_out = args.out_dir / "vortex-island-expanded.png"
        capture_proof_screenshots(compact_out, expanded_out)
        print(f"Wrote {compact_out} and {expanded_out}")
        return 0

    status = run_demo(
        socket_path=args.socket,
        steps=0 if args.seed_only else args.steps,
        interval=args.interval,
        expand_after=0 if args.expanded else (2 if not args.seed_only else -1),
        cleanup=args.cleanup,
    )
    if args.expanded:
        IslandClient(socket_path=args.socket).send({"op": "state", "action": "expand"})
        status = IslandClient(socket_path=args.socket).status()
    print(f"Vortex Island demo active: state={status.get('state')} count={status.get('count')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
