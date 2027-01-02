"""60fps damped spring morph physics for Vortex Island geometry transitions.

Pure Python math so animations can be verified headlessly; integrates with
GTK4's GdkFrameClock tick callback and halts completely once settled (~0 CPU).
"""
from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Dict, Optional


@dataclass(frozen=True)
class SpringConfig:
    """Damped harmonic oscillator tuning parameters."""

    stiffness: float = 340.0
    damping: float = 27.0
    mass: float = 1.0
    rest_delta: float = 0.15
    rest_speed: float = 0.6


LIQUID_SPRING = SpringConfig(stiffness=330.0, damping=26.5, mass=1.0)
SNAPPY_SPRING = SpringConfig(stiffness=460.0, damping=34.0, mass=1.0)


def is_reduced_motion(explicit: Optional[bool] = None, settings_path: Optional[Path] = None) -> bool:
    """Check whether animations should snap immediately instead of springing."""
    if explicit is not None:
        return bool(explicit)
    env = os.environ.get("VORTEX_REDUCED_MOTION", "").strip().lower()
    if env in ("1", "true", "yes", "on"):
        return True
    if env in ("0", "false", "no", "off"):
        return False
    cfg_path = settings_path or (
        Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config")) / "vortex/settings.json"
    )
    try:
        data = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            if data.get("reduced_motion") is True:
                return True
            if data.get("effects") == "off":
                return True
    except (OSError, ValueError):
        pass
    return False


class SpringChannel:
    """Single scalar value driven by a semi-implicit Euler / sub-stepped damped spring."""

    __slots__ = ("value", "target", "velocity", "config")

    def __init__(self, initial: float, config: SpringConfig = LIQUID_SPRING) -> None:
        self.value = float(initial)
        self.target = float(initial)
        self.velocity = 0.0
        self.config = config

    def set_target(self, target: float, immediate: bool = False) -> None:
        target = float(target)
        self.target = target
        if immediate:
            self.value = target
            self.velocity = 0.0

    @property
    def at_rest(self) -> bool:
        return (
            abs(self.target - self.value) <= self.config.rest_delta
            and abs(self.velocity) <= self.config.rest_speed
        )

    def step(self, dt: float) -> float:
        """Advance spring by dt seconds (clamped and sub-stepped for numerical stability)."""
        if self.at_rest:
            self.value = self.target
            self.velocity = 0.0
            return self.value
        dt = max(0.0, min(0.064, float(dt)))
        if dt == 0.0:
            return self.value
        # Sub-step at <= 4ms so high stiffness never diverges even on a dropped frame.
        steps = max(1, int(dt / 0.004) + 1)
        h = dt / steps
        k = self.config.stiffness
        c = self.config.damping
        inv_m = 1.0 / max(0.01, self.config.mass)
        pos = self.value
        vel = self.velocity
        tgt = self.target
        for _ in range(steps):
            force = -k * (pos - tgt) - c * vel
            vel += (force * inv_m) * h
            pos += vel * h
        self.value = pos
        self.velocity = vel
        if self.at_rest:
            self.value = tgt
            self.velocity = 0.0
        return self.value


# Target layout dimensions (logical px) for each Island visual configuration.
GEOMETRY_PRESETS: Dict[str, Dict[str, float]] = {
    "idle": {
        "width": 168.0,
        "height": 34.0,
        "radius": 17.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 0.0,
        "opacity": 1.0,
    },
    "compact": {
        "width": 236.0,
        "height": 36.0,
        "radius": 18.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 0.0,
        "opacity": 1.0,
    },
    "minimal_only": {
        "width": 48.0,
        "height": 34.0,
        "radius": 17.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 0.0,
        "opacity": 1.0,
    },
    "minimal_dual": {
        "width": 224.0,
        "height": 36.0,
        "radius": 18.0,
        "sat_size": 36.0,
        "sat_gap": 10.0,
        "sat_alpha": 1.0,
        "expand_mix": 0.0,
        "opacity": 1.0,
    },
    "expanded": {
        "width": 420.0,
        "height": 162.0,
        "radius": 28.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 1.0,
        "opacity": 1.0,
    },
    "expanded_multi": {
        "width": 488.0,
        "height": 210.0,
        "radius": 28.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 1.0,
        "opacity": 1.0,
    },
    "hidden": {
        "width": 120.0,
        "height": 12.0,
        "radius": 6.0,
        "sat_size": 0.0,
        "sat_gap": 0.0,
        "sat_alpha": 0.0,
        "expand_mix": 0.0,
        "opacity": 0.0,
    },
}


def redraw_region(morphing, pill_bounds):
    """Damage region for a frame: None = full canvas.

    While the pill morphs (expand/collapse) the whole canvas must be
    damaged. Damaging only the previous pill bounds + margin left the
    expanded area unpainted under picom use-damage (guest proof 2 Jan:
    state=expanded, pill stayed compact on screen). Waveform-only
    frames keep the cheap neighbourhood region.
    """
    if morphing:
        return None
    px, py, pw, ph = pill_bounds
    if pw > 0 and ph > 0:
        return (max(0, px - 24), max(0, py - 16), pw + 96, ph + 48)
    return None


class SpringMorph:
    """Multi-channel spring rig morphing Vortex Island smoothly across states."""

    def __init__(self, reduced_motion: bool = False) -> None:
        self.reduced_motion = bool(reduced_motion)
        base = GEOMETRY_PRESETS["idle"]
        self.channels: Dict[str, SpringChannel] = {
            "width": SpringChannel(base["width"], LIQUID_SPRING),
            "height": SpringChannel(base["height"], LIQUID_SPRING),
            "radius": SpringChannel(base["radius"], LIQUID_SPRING),
            "sat_size": SpringChannel(base["sat_size"], LIQUID_SPRING),
            "sat_gap": SpringChannel(base["sat_gap"], LIQUID_SPRING),
            "sat_alpha": SpringChannel(base["sat_alpha"], SNAPPY_SPRING),
            "expand_mix": SpringChannel(base["expand_mix"], SNAPPY_SPRING),
            "opacity": SpringChannel(base["opacity"], SNAPPY_SPRING),
            "hover": SpringChannel(0.0, SNAPPY_SPRING),
            "drag_x": SpringChannel(0.0, SNAPPY_SPRING),
            "drag_y": SpringChannel(0.0, SNAPPY_SPRING),
        }

    def configure_for(
        self,
        preset_name: str,
        hovered: bool = False,
        width_override: Optional[float] = None,
        height_override: Optional[float] = None,
        immediate: Optional[bool] = None,
    ) -> None:
        preset = GEOMETRY_PRESETS.get(preset_name, GEOMETRY_PRESETS["compact"])
        snap = self.reduced_motion if immediate is None else bool(immediate)
        w = float(width_override if width_override is not None else preset["width"])
        h = float(height_override if height_override is not None else preset["height"])
        if hovered and preset_name in ("idle", "compact", "minimal_dual", "minimal_only"):
            w += 12.0
            h += 3.0
        self.channels["width"].set_target(w, immediate=snap)
        self.channels["height"].set_target(h, immediate=snap)
        self.channels["radius"].set_target(
            min(h * 0.5, preset["radius"] + (1.5 if hovered and preset["expand_mix"] < 0.5 else 0.0)),
            immediate=snap,
        )
        for key in ("sat_size", "sat_gap", "sat_alpha", "expand_mix", "opacity"):
            self.channels[key].set_target(preset[key], immediate=snap)
        self.channels["hover"].set_target(1.0 if hovered else 0.0, immediate=snap)

    def set_drag(self, dx: float, dy: float, immediate: bool = True) -> None:
        # Elastic resistance curve so dragging feels tactile and liquid.
        damp_x = max(-64.0, min(64.0, dx * 0.55))
        damp_y = max(-24.0, min(72.0, dy * 0.6))
        snap = True if immediate else self.reduced_motion
        self.channels["drag_x"].set_target(damp_x, immediate=snap)
        self.channels["drag_y"].set_target(damp_y, immediate=snap)

    def release_drag(self) -> None:
        self.channels["drag_x"].set_target(0.0, immediate=self.reduced_motion)
        self.channels["drag_y"].set_target(0.0, immediate=self.reduced_motion)

    @property
    def is_animating(self) -> bool:
        return any(not ch.at_rest for ch in self.channels.values())

    def step(self, dt: float) -> bool:
        """Advance all channels by dt seconds. Returns True while still moving."""
        if self.reduced_motion:
            self.snap()
            return False
        for ch in self.channels.values():
            ch.step(dt)
        return self.is_animating

    def snap(self) -> None:
        for ch in self.channels.values():
            ch.value = ch.target
            ch.velocity = 0.0

    def values(self) -> Dict[str, float]:
        return {name: ch.value for name, ch in self.channels.items()}
