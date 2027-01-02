"""Vortex Island — top-center liquid-glass live activity pill for VORTEXOS.

Headless state machine, priority queue, spring physics, and local JSON event API
are importable without a display server. GTK4 window modules load on demand.
"""
from .activities import (
     KIND_ALIASES,
    Activity,
    ActivityKind,
    Priority,
    default_priority_for,
    format_duration,
    make_activity,
)
from .animation import SpringChannel, SpringConfig, SpringMorph, is_reduced_motion
from .ipc import (
    IslandClient,
    IslandServer,
    end_activity,
    post_activity,
    runtime_dir,
    runtime_socket_path,
    runtime_state_path,
    send_event,
    update_activity,
)
from .state import IslandController, IslandSettings, IslandState

__version__ = "0.9.0"

__all__ = [
    "__version__",
    "Activity",
    "ActivityKind",
    "KIND_ALIASES",
    "Priority",
    "default_priority_for",
    "format_duration",
    "make_activity",
    "IslandState",
    "IslandSettings",
    "IslandController",
    "SpringConfig",
    "SpringChannel",
    "SpringMorph",
    "is_reduced_motion",
    "IslandClient",
    "IslandServer",
    "runtime_dir",
    "runtime_socket_path",
    "runtime_state_path",
    "send_event",
    "post_activity",
    "update_activity",
    "end_activity",
    "IslandWindow",
    "run_island",
]


def __getattr__(name):
    if name in ("IslandWindow", "run_island"):
        from . import window
        return getattr(window, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
