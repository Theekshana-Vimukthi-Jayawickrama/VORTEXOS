"""CLI entry point for Vortex Island.

Usage:
  python3 -m vortex_island [start] [--socket PATH] [--shortcut ACCEL] [--reduced-motion]
  python3 -m vortex_island toggle | expand | collapse | minimal | dismiss | status | stop
  python3 -m vortex_island post JSON_OBJECT
  python3 -m vortex_island update ID JSON_CHANGES
  python3 -m vortex_island end ID
  python3 -m vortex_island demo [--steps N] [--seed-only] [--expanded]
"""
import argparse
import json
from pathlib import Path
import sys
from typing import List, Optional

from .ipc import IslandClient, runtime_socket_path
from .state import IslandSettings


def main(argv: Optional[List[str]] = None) -> int:
    args_list = list(sys.argv[1:] if argv is None else argv)
    if args_list and args_list[0] == "demo":
        from .demo import main as demo_main
        return demo_main(args_list[1:])

    parser = argparse.ArgumentParser(prog="vortex-island", description="Vortex Island floating live-activity pill")
    parser.add_argument(
        "command",
        nargs="?",
        default="start",
        choices=("start", "toggle", "expand", "collapse", "minimal", "dismiss", "status", "stop", "clear", "post", "update", "end"),
    )
    parser.add_argument("rest", nargs="*", help="Command arguments (JSON payload or activity ID)")
    parser.add_argument("--socket", type=Path, default=None, help="Custom Unix domain socket path")
    parser.add_argument("--shortcut", default="<Control><Shift>i", help="GTK accelerator to toggle expand")
    parser.add_argument("--reduced-motion", action="store_true", help="Snap transitions without spring animation")
    parser.add_argument("--no-fullscreen-autohide", action="store_true", help="Keep visible over fullscreen games")
    ns = parser.parse_args(args_list)

    sock = runtime_socket_path(ns.socket)
    client = IslandClient(socket_path=sock)

    if ns.command == "start":
        # If already running, toggle expand cleanly instead of failing.
        try:
            if client.ping().get("ok"):
                reply = client.toggle()
                print(json.dumps(reply))
                return 0
        except OSError:
            pass
        from .window import run_island
        settings = IslandSettings(
            fullscreen_autohide=not ns.no_fullscreen_autohide,
            shortcut=ns.shortcut,
            reduced_motion=True if ns.reduced_motion else None,
        )
        return run_island(socket_path=sock, settings=settings)

    # If toggle is requested while not running, start the island automatically.
    if ns.command == "toggle":
        try:
            reply = client.toggle()
            print(json.dumps(reply))
            return 0
        except OSError:
            from .window import run_island
            settings = IslandSettings(
                fullscreen_autohide=not ns.no_fullscreen_autohide,
                shortcut=ns.shortcut,
                reduced_motion=True if ns.reduced_motion else None,
            )
            return run_island(socket_path=sock, settings=settings, initial_expanded=True)

    try:
        if ns.command in ("expand", "collapse", "minimal", "dismiss"):
            reply = client.send({"op": "state", "action": ns.command})
        elif ns.command == "status":
            reply = client.status()
        elif ns.command == "clear":
            reply = client.send({"op": "clear"})
        elif ns.command == "stop":
            reply = client.send({"op": "stop"})
        elif ns.command == "post":
            if not ns.rest:
                print("post requires a JSON object argument", file=sys.stderr)
                return 2
            reply = client.post(json.loads(ns.rest[0]))
        elif ns.command == "update":
            if len(ns.rest) < 2:
                print("update requires ID and JSON object", file=sys.stderr)
                return 2
            reply = client.send({"op": "update", "id": ns.rest[0], "changes": json.loads(ns.rest[1])})
        elif ns.command == "end":
            if not ns.rest:
                print("end requires an activity ID", file=sys.stderr)
                return 2
            reply = client.end(ns.rest[0])
        else:
            return 2
    except (OSError, ValueError) as exc:
        print(f"vortex-island: {exc}", file=sys.stderr)
        return 1

    print(json.dumps(reply))
    return 0 if reply.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
