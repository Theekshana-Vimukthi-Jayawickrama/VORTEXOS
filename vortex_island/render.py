"""Cairo Liquid-Glass renderer and original Vortex vector iconography for Vortex Island."""
from dataclasses import dataclass
import math
import time
from typing import Dict, List, Optional, Tuple

import cairo

from .activities import Activity, ActivityKind, format_duration
from .state import IslandController, IslandState
from .style import (
    AMBER_WARN,
    EMBER_GLOW,
    GLASS_DARK,
    GLASS_ELEVATED,
    MINT_GOOD,
    RED_ACCENT,
    RED_DEEP,
    RED_TINT,
    TEXT_DIM,
    TEXT_PRIMARY,
    TEXT_SECONDARY,
    blur_and_saturate_region,
    hex_to_rgb,
)


@dataclass
class HitRegion:
    """Interactive hit-test rectangle in window coordinates."""

    kind: str       # "main", "satellite", "action", "promote", "collapse", "open_app"
    target_id: str  # action_id or activity_id
    x: float
    y: float
    w: float
    h: float

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= (self.x + self.w) and self.y <= py <= (self.y + self.h)


def rounded_rect(ctx: cairo.Context, x: float, y: float, w: float, h: float, r: float) -> None:
    r = max(0.0, min(r, w * 0.5, h * 0.5))
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi * 0.5, 0.0)
    ctx.arc(x + w - r, y + h - r, r, 0.0, math.pi * 0.5)
    ctx.arc(x + r, y + h - r, r, math.pi * 0.5, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, math.pi * 1.5)
    ctx.close_path()


def draw_vortex_spiral(ctx: cairo.Context, cx: float, cy: float, radius: float, phase: float = 0.0) -> None:
    """Draw the signature Vortex 7-arm red-ember spiral mark with luminous core."""
    ctx.save()
    arms = 7
    steps = 36
    light = (1.0, 0.42, 0.36)
    dark = (0.86, 0.06, 0.20)
    # Soft crimson ambient halo
    halo = cairo.RadialGradient(cx, cy, 0.0, cx, cy, radius * 1.15)
    halo.add_color_stop_rgba(0.0, 1.0, 0.28, 0.36, 0.42)
    halo.add_color_stop_rgba(0.6, 0.85, 0.06, 0.18, 0.14)
    halo.add_color_stop_rgba(1.0, 0.85, 0.06, 0.18, 0.0)
    ctx.set_source(halo)
    ctx.arc(cx, cy, radius * 1.15, 0.0, 2.0 * math.pi)
    ctx.fill()

    for arm in range(arms):
        mix = arm / max(1, arms - 1)
        col = tuple(light[i] * (1.0 - mix) + dark[i] * mix for i in range(3))
        left: List[Tuple[float, float]] = []
        right: List[Tuple[float, float]] = []
        base_ang = phase + (2.0 * math.pi * arm / arms)
        for step in range(steps + 1):
            t = step / steps
            rad = radius * (0.07 + 0.90 * (t ** 1.48))
            ang = base_ang + 0.64 * 2.0 * math.pi * (1.0 - (1.0 - t) ** 1.38)
            half_w = radius * 0.085 * (0.28 + 0.85 * t) * (1.0 - 0.55 * t)
            ca, sa = math.cos(ang), math.sin(ang)
            left.append((cx + (rad + half_w) * ca, cy + (rad + half_w) * 0.86 * sa))
            right.append((cx + (rad - half_w) * ca, cy + (rad - half_w) * 0.86 * sa))
        ctx.new_path()
        ctx.move_to(*left[0])
        for pt in left[1:] + right[::-1]:
            ctx.line_to(*pt)
        ctx.close_path()
        grad = cairo.RadialGradient(cx, cy, 0.0, cx, cy, radius)
        grad.add_color_stop_rgba(0.0, *col, 0.95)
        grad.add_color_stop_rgba(0.55, *col, 0.78)
        grad.add_color_stop_rgba(1.0, *col, 0.05)
        ctx.set_source(grad)
        ctx.fill()

    core = cairo.RadialGradient(cx, cy, 0.0, cx, cy, radius * 0.28)
    core.add_color_stop_rgba(0.0, 1.0, 0.97, 0.98, 0.98)
    core.add_color_stop_rgba(0.55, 1.0, 0.52, 0.56, 0.55)
    core.add_color_stop_rgba(1.0, 1.0, 0.25, 0.33, 0.0)
    ctx.set_source(core)
    ctx.arc(cx, cy, radius * 0.28, 0.0, 2.0 * math.pi)
    ctx.fill()
    ctx.restore()


def draw_activity_glyph(
    ctx: cairo.Context,
    kind: ActivityKind,
    subkind: str,
    cx: float,
    cy: float,
    size: float,
    color: Tuple[float, float, float] = TEXT_PRIMARY,
) -> None:
    """Draw crisp original Vortex geometric symbols for each activity category."""
    ctx.save()
    s = size * 0.5
    ctx.set_source_rgba(*color, 0.96)
    ctx.set_line_width(max(1.4, size * 0.11))
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)

    if kind == ActivityKind.MUSIC:
        # Geometric beamed double-note
        ctx.move_to(cx - s * 0.32, cy + s * 0.35)
        ctx.line_to(cx - s * 0.32, cy - s * 0.42)
        ctx.line_to(cx + s * 0.44, cy - s * 0.58)
        ctx.line_to(cx + s * 0.44, cy + s * 0.20)
        ctx.stroke()
        ctx.arc(cx - s * 0.48, cy + s * 0.38, s * 0.22, 0.0, 2.0 * math.pi)
        ctx.fill()
        ctx.arc(cx + s * 0.28, cy + s * 0.24, s * 0.22, 0.0, 2.0 * math.pi)
        ctx.fill()

    elif kind == ActivityKind.TRAINING:
        # Neural processor chip + core node
        box = s * 0.52
        rounded_rect(ctx, cx - box, cy - box, box * 2, box * 2, s * 0.18)
        ctx.stroke()
        for offset in (-s * 0.26, s * 0.26):
            ctx.move_to(cx + offset, cy - s * 0.84)
            ctx.line_to(cx + offset, cy - box)
            ctx.move_to(cx + offset, cy + box)
            ctx.line_to(cx + offset, cy + s * 0.84)
            ctx.move_to(cx - s * 0.84, cy + offset)
            ctx.line_to(cx - box, cy + offset)
            ctx.move_to(cx + box, cy + offset)
            ctx.line_to(cx + s * 0.84, cy + offset)
        ctx.stroke()
        ctx.arc(cx, cy, s * 0.20, 0.0, 2.0 * math.pi)
        ctx.fill()

    elif kind == ActivityKind.TIMER:
        ctx.arc(cx, cy + s * 0.06, s * 0.68, 0.0, 2.0 * math.pi)
        ctx.stroke()
        ctx.move_to(cx - s * 0.22, cy - s * 0.82)
        ctx.line_to(cx + s * 0.22, cy - s * 0.82)
        ctx.move_to(cx, cy + s * 0.06)
        ctx.line_to(cx, cy - s * 0.30)
        ctx.move_to(cx, cy + s * 0.06)
        ctx.line_to(cx + s * 0.28, cy + s * 0.22)
        ctx.stroke()

    elif kind == ActivityKind.CALL:
        # Acoustic wave + receiver arc
        ctx.arc(cx - s * 0.15, cy + s * 0.15, s * 0.56, math.pi * 0.15, math.pi * 0.85)
        ctx.stroke()
        ctx.arc(cx + s * 0.15, cy - s * 0.18, s * 0.32, -math.pi * 0.35, math.pi * 0.20)
        ctx.stroke()
        ctx.arc(cx + s * 0.15, cy - s * 0.18, s * 0.58, -math.pi * 0.35, math.pi * 0.20)
        ctx.stroke()

    elif kind == ActivityKind.TRANSFER:
        ctx.move_to(cx, cy - s * 0.68)
        ctx.line_to(cx, cy + s * 0.28)
        ctx.move_to(cx - s * 0.38, cy - s * 0.06)
        ctx.line_to(cx, cy + s * 0.32)
        ctx.line_to(cx + s * 0.38, cy - s * 0.06)
        ctx.move_to(cx - s * 0.56, cy + s * 0.62)
        ctx.line_to(cx + s * 0.56, cy + s * 0.62)
        ctx.stroke()

    elif kind == ActivityKind.STREAMING:
        ctx.arc(cx, cy, s * 0.22, 0.0, 2.0 * math.pi)
        ctx.fill()
        for rad in (s * 0.52, s * 0.82):
            ctx.arc(cx, cy, rad, -math.pi * 0.28, math.pi * 0.28)
            ctx.stroke()
            ctx.arc(cx, cy, rad, math.pi * 0.72, math.pi * 1.28)
            ctx.stroke()

    elif kind == ActivityKind.SYSTEM:
        if subkind in ("charging", "battery", "battery_low", "battery_critical"):
            # Lightning bolt
            ctx.move_to(cx + s * 0.12, cy - s * 0.76)
            ctx.line_to(cx - s * 0.42, cy + s * 0.06)
            ctx.line_to(cx + s * 0.04, cy + s * 0.06)
            ctx.line_to(cx - s * 0.14, cy + s * 0.78)
            ctx.line_to(cx + s * 0.44, cy - s * 0.06)
            ctx.line_to(cx - s * 0.02, cy - s * 0.06)
            ctx.close_path()
            ctx.fill()
        elif subkind in ("recording", "screen_recording"):
            ctx.set_source_rgba(1.0, 0.24, 0.32, 1.0)
            ctx.arc(cx, cy, s * 0.42, 0.0, 2.0 * math.pi)
            ctx.fill()
            ctx.set_source_rgba(1.0, 0.45, 0.52, 0.55)
            ctx.arc(cx, cy, s * 0.72, 0.0, 2.0 * math.pi)
            ctx.stroke()
        elif subkind in ("usb", "usb_mounted", "usb_ejected"):
            rounded_rect(ctx, cx - s * 0.38, cy - s * 0.22, s * 0.76, s * 0.86, s * 0.16)
            ctx.stroke()
            ctx.rectangle(cx - s * 0.24, cy - s * 0.68, s * 0.48, s * 0.44)
            ctx.stroke()
        else:
            # Network / VPN signal arcs
            ctx.arc(cx, cy + s * 0.44, s * 0.16, 0.0, 2.0 * math.pi)
            ctx.fill()
            ctx.arc(cx, cy + s * 0.44, s * 0.48, -math.pi * 0.78, -math.pi * 0.22)
            ctx.stroke()
            ctx.arc(cx, cy + s * 0.44, s * 0.80, -math.pi * 0.78, -math.pi * 0.22)
            ctx.stroke()
    else:
        # Notification bell / chime glyph
        ctx.arc(cx, cy - s * 0.10, s * 0.44, math.pi, 2.0 * math.pi)
        ctx.line_to(cx + s * 0.56, cy + s * 0.38)
        ctx.line_to(cx - s * 0.56, cy + s * 0.38)
        ctx.close_path()
        ctx.stroke()
        ctx.arc(cx, cy + s * 0.58, s * 0.16, 0.0, math.pi)
        ctx.stroke()

    ctx.restore()


def _ellipsize(ctx: cairo.Context, text: str, max_width: float) -> str:
    if not text or max_width <= 8:
        return ""
    if ctx.text_extents(text).width <= max_width:
        return text
    lo, hi = 0, len(text)
    best = "…"
    while lo <= hi:
        mid = (lo + hi) // 2
        candidate = text[:mid].rstrip() + "…"
        if ctx.text_extents(candidate).width <= max_width:
            best = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return best


class IslandRenderer:
    """Renders Vortex Island's liquid-glass material, morph states, and interactive controls."""

    def __init__(self) -> None:
        self.hits: List[HitRegion] = []
        self.hovered_hit: Optional[Tuple[str, str]] = None
        self.pill_bounds: Tuple[int, int, int, int] = (0, 0, 0, 0)
        self.sat_bounds: Optional[Tuple[int, int, int, int]] = None
        self._backdrop_surface: Optional[cairo.ImageSurface] = None
        self._blur_cache_key: Optional[Tuple[int, int, int, int, int]] = None
        self._blur_cache_surface: Optional[cairo.ImageSurface] = None
        self._backdrop_epoch: int = 0

    def set_backdrop(self, surface: Optional[cairo.ImageSurface]) -> None:
        self._backdrop_surface = surface
        self._backdrop_epoch += 1
        self._blur_cache_key = None
        self._blur_cache_surface = None

    def hit_test(self, x: float, y: float) -> Optional[HitRegion]:
        # Check specific inner controls first (reverse draw order), then main/satellite containers.
        for region in reversed(self.hits):
            if region.contains(x, y):
                return region
        return None

    def draw(
        self,
        ctx: cairo.Context,
        canvas_w: int,
        canvas_h: int,
        controller: IslandController,
        geom: Dict[str, float],
        window_origin: Tuple[int, int] = (0, 0),
        wave_phase: float = 0.0,
        clock_text: Optional[str] = None,
    ) -> None:
        self.hits.clear()
        opacity = max(0.0, min(1.0, geom.get("opacity", 1.0)))
        if opacity <= 0.01 or controller.state == IslandState.HIDDEN:
            self.pill_bounds = (0, 0, 0, 0)
            self.sat_bounds = None
            return

        pill_w = max(36.0, geom["width"])
        pill_h = max(24.0, geom["height"])
        radius = max(12.0, min(pill_h * 0.5, geom["radius"]))
        sat_size = geom.get("sat_size", 0.0)
        sat_gap = geom.get("sat_gap", 0.0)
        sat_alpha = max(0.0, min(1.0, geom.get("sat_alpha", 0.0)))
        expand_mix = max(0.0, min(1.0, geom.get("expand_mix", 0.0)))
        hover_mix = max(0.0, min(1.0, geom.get("hover", 0.0)))
        drag_x = geom.get("drag_x", 0.0)
        drag_y = geom.get("drag_y", 0.0)

        total_w = pill_w + ((sat_gap + sat_size) if sat_alpha > 0.04 and sat_size > 4.0 else 0.0)
        pill_x = (canvas_w - total_w) * 0.5 + drag_x
        pill_y = 10.0 + drag_y

        self.pill_bounds = (int(pill_x), int(pill_y), int(math.ceil(pill_w)), int(math.ceil(pill_h)))
        self.hits.append(HitRegion("main", "pill", pill_x, pill_y, pill_w, pill_h))

        # 1. Main liquid-glass capsule
        self._draw_liquid_glass_capsule(
            ctx,
            pill_x,
            pill_y,
            pill_w,
            pill_h,
            radius,
            opacity=opacity,
            hover_mix=hover_mix,
            urgent=bool(controller.primary and controller.primary.is_urgent),
            win_origin=window_origin,
        )

        # 2. Detached minimal satellite dot (when 2+ activities exist in MINIMAL state)
        secondary = controller.secondary
        if sat_alpha > 0.04 and sat_size > 6.0 and secondary is not None:
            sat_x = pill_x + pill_w + sat_gap
            sat_y = pill_y + (pill_h - sat_size) * 0.5
            self.sat_bounds = (int(sat_x), int(sat_y), int(math.ceil(sat_size)), int(math.ceil(sat_size)))
            sat_hovered = self.hovered_hit == ("satellite", secondary.id)
            self._draw_liquid_glass_capsule(
                ctx,
                sat_x,
                sat_y,
                sat_size,
                sat_size,
                sat_size * 0.5,
                opacity=opacity * sat_alpha,
                hover_mix=1.0 if sat_hovered else 0.15,
                urgent=secondary.is_urgent,
                win_origin=window_origin,
            )
            self._draw_satellite_content(ctx, secondary, sat_x, sat_y, sat_size, opacity * sat_alpha)
            self.hits.append(HitRegion("satellite", secondary.id, sat_x, sat_y, sat_size, sat_size))
        else:
            self.sat_bounds = None

        # 3. Inner contents clipped strictly to the main liquid-glass capsule
        ctx.save()
        rounded_rect(ctx, pill_x + 1.0, pill_y + 1.0, pill_w - 2.0, pill_h - 2.0, max(4.0, radius - 1.0))
        ctx.clip()

        primary = controller.primary
        if expand_mix < 0.55:
            compact_alpha = opacity * max(0.0, 1.0 - expand_mix * 1.85)
            if pill_w <= 64.0 and primary is not None:
                # Minimal-only single dot mode
                self._draw_satellite_content(ctx, primary, pill_x, pill_y, min(pill_w, pill_h), compact_alpha)
            elif primary is None:
                self._draw_idle_compact(ctx, pill_x, pill_y, pill_w, pill_h, compact_alpha, hover_mix, clock_text)
            else:
                self._draw_active_compact(ctx, primary, pill_x, pill_y, pill_w, pill_h, compact_alpha, wave_phase)

        if expand_mix > 0.35:
            exp_alpha = opacity * min(1.0, (expand_mix - 0.35) / 0.65)
            self._draw_expanded_deck(
                ctx,
                controller,
                pill_x,
                pill_y,
                pill_w,
                pill_h,
                exp_alpha,
                wave_phase,
                clock_text,
            )
        ctx.restore()

    def _draw_liquid_glass_capsule(
        self,
        ctx: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        r: float,
        opacity: float,
        hover_mix: float,
        urgent: bool,
        win_origin: Tuple[int, int],
    ) -> None:
        ctx.save()
        # No shadow/glow outside the pill: anything painted there becomes a
        # black fringe when no compositor runs. Depth is faked inside the
        # rim instead (inner shadow strokes below).

        # Frosted pill-region blurred & saturated backdrop (when backdrop surface is supplied)
        if self._backdrop_surface is not None:
            bx = max(0, int(win_origin[0] + x))
            by = max(0, int(win_origin[1] + y))
            bw, bh = max(8, int(w)), max(8, int(h))
            cache_key = (self._backdrop_epoch, bx, by, bw, bh)
            if self._blur_cache_key != cache_key or self._blur_cache_surface is None:
                self._blur_cache_surface = blur_and_saturate_region(
                    self._backdrop_surface, bx, by, bw, bh, downscale=4, saturation=1.42
                )
                self._blur_cache_key = cache_key
            ctx.save()
            rounded_rect(ctx, x, y, w, h, r)
            ctx.clip()
            ctx.set_source_surface(self._blur_cache_surface, x, y)
            ctx.paint_with_alpha(0.92 * opacity)
            ctx.restore()

        # Clear liquid glass: background must read through the pill, like
        # the iOS reference. Only a whisper of white/red tint over the
        # compositor-blurred backdrop; content floats opaque inside.
        base_alpha = (0.10 if self._backdrop_surface is not None else 0.16) * opacity
        body = cairo.LinearGradient(x, y, x, y + h)
        elev = 0.05 * hover_mix
        body.add_color_stop_rgba(0.0, 1.0, 0.98, 0.98, base_alpha + 0.10 * opacity + elev)
        body.add_color_stop_rgba(0.45, 1.0, 0.92, 0.94, base_alpha)
        body.add_color_stop_rgba(1.0, 0.92, 0.45, 0.55, base_alpha + 0.08 * opacity)
        rounded_rect(ctx, x, y, w, h, r)
        ctx.set_source(body)
        ctx.fill()

        # Subtle red-glass radial refraction tint (top-right warm crimson + bottom-left deep ruby)
        ctx.save()
        rounded_rect(ctx, x, y, w, h, r)
        ctx.clip()
        bloom_strength = (0.20 if urgent else 0.10) + 0.04 * hover_mix
        bloom = cairo.RadialGradient(x + w * 0.84, y + h * 0.12, 2.0, x + w * 0.84, y + h * 0.12, max(w, h) * 0.78)
        bloom.add_color_stop_rgba(0.0, *RED_TINT, bloom_strength * opacity)
        bloom.add_color_stop_rgba(0.55, *RED_DEEP, bloom_strength * 0.36 * opacity)
        bloom.add_color_stop_rgba(1.0, *RED_DEEP, 0.0)
        ctx.set_source(bloom)
        ctx.paint()

        caustic = cairo.RadialGradient(x + w * 0.14, y + h * 0.92, 1.0, x + w * 0.14, y + h * 0.92, max(w, h) * 0.62)
        caustic.add_color_stop_rgba(0.0, *EMBER_GLOW, (0.13 + 0.04 * hover_mix) * opacity)
        caustic.add_color_stop_rgba(1.0, *RED_DEEP, 0.0)
        ctx.set_source(caustic)
        ctx.paint()

        # Curved top liquid-meniscus glass sheen
        sheen = cairo.LinearGradient(x, y, x, y + h * 0.48)
        sheen.add_color_stop_rgba(0.0, 1.0, 0.97, 0.98, (0.34 + 0.06 * hover_mix) * opacity)
        sheen.add_color_stop_rgba(0.45, 1.0, 0.85, 0.88, 0.05 * opacity)
        sheen.add_color_stop_rgba(1.0, 1.0, 0.80, 0.84, 0.0)
        ctx.rectangle(x, y, w, h * 0.48)
        ctx.set_source(sheen)
        ctx.fill()
        ctx.restore()

        # Inner shadow: soft darkening just inside the lower rim gives the
        # glass thickness the reference shows at its edges.
        for inset, alpha in ((3.2, 0.10), (1.8, 0.14)):
            rounded_rect(ctx, x + inset, y + inset, w - 2 * inset, h - 2 * inset,
                         max(2.0, r - inset))
            ctx.set_source_rgba(0.05, 0.01, 0.03, alpha * opacity)
            ctx.set_line_width(1.6)
            ctx.stroke()

        # Specular rim: bright refractive edge, strongest at corners/edges
        # like the iOS liquid-glass reference, softer mid-span.
        rim = cairo.LinearGradient(x, y, x + w, y + h)
        rim.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, (0.95 + 0.05 * hover_mix) * opacity)
        rim.add_color_stop_rgba(0.28, 1.0, 0.94, 0.96, 0.52 * opacity)
        rim.add_color_stop_rgba(0.52, 1.0, 0.80, 0.86, 0.30 * opacity)
        rim.add_color_stop_rgba(0.76, 1.0, 0.90, 0.94, 0.55 * opacity)
        rim.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.92 * opacity)
        rounded_rect(ctx, x + 0.75, y + 0.75, w - 1.5, h - 1.5, max(2.0, r - 0.75))
        ctx.set_source(rim)
        ctx.set_line_width(1.5)
        ctx.stroke()
        # Second inner catchlight, fakes the refraction bend at the edge.
        rounded_rect(ctx, x + 2.6, y + 2.6, w - 5.2, h - 5.2, max(2.0, r - 2.6))
        ctx.set_source_rgba(1.0, 0.97, 0.98, 0.20 * opacity)
        ctx.set_line_width(1.0)
        ctx.stroke()

        # Inner top-edge specular glint line
        if w > 32.0:
            inset = min(r * 0.82, w * 0.25)
            glint = cairo.LinearGradient(x + inset, y + 1.6, x + w - inset, y + 1.6)
            glint.add_color_stop_rgba(0.0, 1.0, 1.0, 1.0, 0.0)
            glint.add_color_stop_rgba(0.28, 1.0, 0.96, 0.97, 0.46 * opacity)
            glint.add_color_stop_rgba(0.72, 1.0, 0.88, 0.90, 0.34 * opacity)
            glint.add_color_stop_rgba(1.0, 1.0, 1.0, 1.0, 0.0)
            ctx.move_to(x + inset, y + 1.7)
            ctx.line_to(x + w - inset, y + 1.7)
            ctx.set_source(glint)
            ctx.set_line_width(0.9)
            ctx.stroke()

        ctx.restore()

    def _select_font(self, ctx: cairo.Context, bold: bool = False) -> None:
        ctx.select_font_face(
            "Inter",
            cairo.FONT_SLANT_NORMAL,
            cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL,
        )

    def _draw_progress_ring(
        self,
        ctx: cairo.Context,
        cx: float,
        cy: float,
        radius: float,
        progress: Optional[float],
        color: Tuple[float, float, float],
        alpha: float,
        line_w: float = 2.4,
    ) -> None:
        ctx.save()
        ctx.set_line_width(line_w)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.set_source_rgba(1.0, 0.82, 0.85, 0.16 * alpha)
        ctx.arc(cx, cy, radius, 0.0, 2.0 * math.pi)
        ctx.stroke()
        if progress is not None and progress > 0.005:
            start = -math.pi * 0.5
            end = start + 2.0 * math.pi * max(0.03, min(1.0, progress))
            ctx.set_source_rgba(*color, 0.96 * alpha)
            ctx.arc(cx, cy, radius, start, end)
            ctx.stroke()
        ctx.restore()

    def _draw_waveform(
        self,
        ctx: cairo.Context,
        bars: Tuple[float, ...],
        x: float,
        cy: float,
        width: float,
        max_h: float,
        playing: bool,
        phase: float,
        alpha: float,
    ) -> None:
        ctx.save()
        n = len(bars)
        bar_w = max(2.2, min(3.4, (width - (n - 1) * 2.4) / max(1, n)))
        gap = (width - n * bar_w) / max(1, n - 1) if n > 1 else 0.0
        for idx, amp in enumerate(bars):
            if playing:
                mod = 0.62 + 0.38 * math.sin(phase * 4.2 + idx * 1.15)
                val = max(0.18, min(1.0, amp * mod))
            else:
                val = 0.22
            bh = max(3.5, max_h * val)
            bx = x + idx * (bar_w + gap)
            by = cy - bh * 0.5
            grad = cairo.LinearGradient(bx, by, bx, by + bh)
            grad.add_color_stop_rgba(0.0, 1.0, 0.56, 0.48, 0.96 * alpha)
            grad.add_color_stop_rgba(1.0, *RED_ACCENT, 0.92 * alpha)
            rounded_rect(ctx, bx, by, bar_w, bh, bar_w * 0.5)
            ctx.set_source(grad)
            ctx.fill()
        ctx.restore()

    def _draw_satellite_content(
        self,
        ctx: cairo.Context,
        activity: Activity,
        x: float,
        y: float,
        size: float,
        alpha: float,
    ) -> None:
        cx = x + size * 0.5
        cy = y + size * 0.5
        accent = hex_to_rgb(activity.accent_hex)
        if activity.is_urgent:
            accent = RED_ACCENT
        elif activity.kind == ActivityKind.TRAINING:
            accent = EMBER_GLOW
        elif activity.kind == ActivityKind.TIMER:
            accent = AMBER_WARN
        prog = activity.progress if activity.progress is not None else (0.72 if activity.is_urgent else 0.35)
        self._draw_progress_ring(ctx, cx, cy, size * 0.36, prog, accent, alpha, line_w=2.1)
        draw_activity_glyph(ctx, activity.kind, activity.subkind, cx, cy, size * 0.40, accent)

    def _draw_idle_compact(
        self,
        ctx: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
        hover_mix: float,
        clock_text: Optional[str],
    ) -> None:
        cy = y + h * 0.5
        draw_vortex_spiral(ctx, x + 21.0, cy, 10.5)

        now_str = clock_text or time.strftime("%H:%M")
        self._select_font(ctx, bold=True)
        ctx.set_font_size(12.5)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.95 * alpha)
        ext = ctx.text_extents(now_str)
        right_pad = 16.0
        ctx.move_to(x + w - right_pad - ext.width, cy + ext.height * 0.36)
        ctx.show_text(now_str)

        # Center subtle Vortex brand / hover hint
        self._select_font(ctx, bold=False)
        ctx.set_font_size(11.0)
        mid_label = "Expand" if hover_mix > 0.45 else "Vortex"
        ctx.set_source_rgba(*TEXT_SECONDARY, (0.68 + 0.25 * hover_mix) * alpha)
        m_ext = ctx.text_extents(mid_label)
        ctx.move_to(x + 38.0, cy + m_ext.height * 0.35)
        ctx.show_text(_ellipsize(ctx, mid_label, max(20.0, w - 58.0 - ext.width - right_pad)))

    def _draw_active_compact(
        self,
        ctx: cairo.Context,
        activity: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
        wave_phase: float,
    ) -> None:
        cy = y + h * 0.5
        accent = hex_to_rgb(activity.accent_hex)
        left_cx = x + 20.0

        # Left badge: album thumb for music, progress ring + glyph for others
        if activity.kind == ActivityKind.MUSIC:
            self._draw_album_art(ctx, x + 8.0, cy - 11.0, 22.0, 6.0, alpha, activity)
            left_end = x + 36.0
        else:
            if activity.progress is not None:
                self._draw_progress_ring(ctx, left_cx, cy, 10.5, activity.progress, accent, alpha, line_w=2.0)
            else:
                ctx.set_source_rgba(*accent, 0.20 * alpha)
                ctx.arc(left_cx, cy, 10.5, 0.0, 2.0 * math.pi)
                ctx.fill()
            draw_activity_glyph(ctx, activity.kind, activity.subkind, left_cx, cy, 12.0, accent)
            left_end = x + 37.0

        # Right side telemetry / waveform
        left_text, right_text = activity.compact_summary()
        right_reserved = 14.0

        if activity.kind == ActivityKind.MUSIC:
            playing = bool(activity.metadata.get("playing", not activity.paused))
            wf_w = 26.0
            self._draw_waveform(ctx, activity.waveform[:5], x + w - 12.0 - wf_w, cy, wf_w, 15.0, playing, wave_phase, alpha)
            right_reserved = wf_w + 18.0
        elif activity.kind == ActivityKind.STREAMING:
            # Glowing LIVE pill on right
            badge = "LIVE"
            self._select_font(ctx, bold=True)
            ctx.set_font_size(9.5)
            b_ext = ctx.text_extents(badge)
            bw = b_ext.width + 12.0
            bx = x + w - 10.0 - bw
            rounded_rect(ctx, bx, cy - 8.5, bw, 17.0, 8.5)
            ctx.set_source_rgba(*RED_DEEP, 0.88 * alpha)
            ctx.fill()
            ctx.set_source_rgba(1.0, 1.0, 1.0, 0.98 * alpha)
            ctx.move_to(bx + 6.0, cy + b_ext.height * 0.36)
            ctx.show_text(badge)
            right_reserved = bw + 16.0
        elif right_text:
            self._select_font(ctx, bold=True)
            ctx.set_font_size(11.5)
            r_col = MINT_GOOD if (activity.kind == ActivityKind.CALL and activity.metadata.get("state") == "active") else (
                AMBER_WARN if activity.kind == ActivityKind.TIMER else TEXT_SECONDARY
            )
            if activity.kind == ActivityKind.TRAINING:
                r_col = (1.0, 0.62, 0.56)
            ctx.set_source_rgba(*r_col, 0.95 * alpha)
            r_ext = ctx.text_extents(right_text)
            ctx.move_to(x + w - 13.0 - r_ext.width, cy + r_ext.height * 0.36)
            ctx.show_text(right_text)
            right_reserved = r_ext.width + 20.0

        # Primary title text
        self._select_font(ctx, bold=True)
        ctx.set_font_size(12.2)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.96 * alpha)
        avail = max(24.0, (x + w - right_reserved) - left_end)
        shown = _ellipsize(ctx, left_text, avail)
        t_ext = ctx.text_extents(shown)
        ctx.move_to(left_end, cy + max(4.0, t_ext.height * 0.36))
        ctx.show_text(shown)

    def _draw_album_art(
        self,
        ctx: cairo.Context,
        x: float,
        y: float,
        size: float,
        radius: float,
        alpha: float,
        activity: Activity,
    ) -> None:
        ctx.save()
        rounded_rect(ctx, x, y, size, size, radius)
        ctx.clip()
        c1 = hex_to_rgb(str(activity.metadata.get("cover_primary", "#E5203A")))
        c2 = hex_to_rgb(str(activity.metadata.get("cover_secondary", "#2B0B17")))
        grad = cairo.LinearGradient(x, y, x + size, y + size)
        grad.add_color_stop_rgba(0.0, *c1, 0.96 * alpha)
        grad.add_color_stop_rgba(1.0, *c2, 0.98 * alpha)
        ctx.set_source(grad)
        ctx.paint()
        draw_vortex_spiral(ctx, x + size * 0.5, y + size * 0.5, size * 0.38)
        ctx.restore()
        rounded_rect(ctx, x + 0.5, y + 0.5, size - 1.0, size - 1.0, max(2.0, radius - 0.5))
        ctx.set_source_rgba(1.0, 0.90, 0.92, 0.32 * alpha)
        ctx.set_line_width(1.0)
        ctx.stroke()

    def _draw_glass_button(
        self,
        ctx: cairo.Context,
        hit_kind: str,
        target_id: str,
        label: str,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
        primary_accent: bool = False,
        tone: Optional[Tuple[float, float, float]] = None,
    ) -> None:
        hovered = self.hovered_hit == (hit_kind, target_id)
        r = h * 0.46
        rounded_rect(ctx, x, y, w, h, r)
        if primary_accent:
            col = tone or RED_DEEP
            grad = cairo.LinearGradient(x, y, x, y + h)
            lift = 0.08 if hovered else 0.0
            grad.add_color_stop_rgba(0.0, min(1.0, col[0] + 0.12 + lift), min(1.0, col[1] + 0.08 + lift), min(1.0, col[2] + 0.08 + lift), 0.94 * alpha)
            grad.add_color_stop_rgba(1.0, col[0], col[1], col[2], 0.94 * alpha)
            ctx.set_source(grad)
            ctx.fill()
            rounded_rect(ctx, x + 0.5, y + 0.5, w - 1.0, h - 1.0, max(2.0, r - 0.5))
            ctx.set_source_rgba(1.0, 0.85, 0.88, 0.45 * alpha)
            ctx.set_line_width(1.0)
            ctx.stroke()
        else:
            fill_a = (0.24 if hovered else 0.13) * alpha
            ctx.set_source_rgba(1.0, 0.78, 0.82, fill_a)
            ctx.fill()
            rounded_rect(ctx, x + 0.5, y + 0.5, w - 1.0, h - 1.0, max(2.0, r - 0.5))
            ctx.set_source_rgba(1.0, 0.82, 0.85, (0.36 if hovered else 0.20) * alpha)
            ctx.set_line_width(1.0)
            ctx.stroke()

        self._select_font(ctx, bold=True)
        ctx.set_font_size(11.5)
        txt_col = TEXT_PRIMARY if (primary_accent or tone is None) else tone
        ctx.set_source_rgba(*txt_col, 0.97 * alpha)
        ext = ctx.text_extents(label)
        ctx.move_to(x + (w - ext.width) * 0.5 - ext.x_bearing, y + (h + ext.height) * 0.5 - 1.0)
        ctx.show_text(label)
        self.hits.append(HitRegion(hit_kind, target_id, x, y, w, h))

    def _draw_progress_bar(
        self,
        ctx: cairo.Context,
        x: float,
        y: float,
        w: float,
        h: float,
        progress: float,
        alpha: float,
        accent: Tuple[float, float, float] = RED_ACCENT,
        show_knob: bool = True,
    ) -> None:
        progress = max(0.0, min(1.0, progress))
        rounded_rect(ctx, x, y, w, h, h * 0.5)
        ctx.set_source_rgba(1.0, 0.80, 0.84, 0.16 * alpha)
        ctx.fill()
        fill_w = max(h, w * progress) if progress > 0.005 else 0.0
        if fill_w > 0.0:
            grad = cairo.LinearGradient(x, y, x + fill_w, y)
            grad.add_color_stop_rgba(0.0, *RED_DEEP, 0.95 * alpha)
            grad.add_color_stop_rgba(1.0, *accent, 0.98 * alpha)
            rounded_rect(ctx, x, y, fill_w, h, h * 0.5)
            ctx.set_source(grad)
            ctx.fill()
            if show_knob:
                kx = x + fill_w
                ky = y + h * 0.5
                ctx.set_source_rgba(1.0, 0.96, 0.97, 0.98 * alpha)
                ctx.arc(kx, ky, h * 0.85, 0.0, 2.0 * math.pi)
                ctx.fill()

    def _draw_expanded_deck(
        self,
        ctx: cairo.Context,
        controller: IslandController,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
        wave_phase: float,
        clock_text: Optional[str],
    ) -> None:
        primary = controller.primary
        queued = controller.queued
        pad = 16.0
        strip_h = 48.0 if queued else 0.0
        main_h = h - strip_h

        # Subtle collapse button at top-right corner
        col_x, col_y = x + w - 36.0, y + 12.0
        col_hov = self.hovered_hit == ("collapse", "collapse")
        rounded_rect(ctx, col_x, col_y, 22.0, 22.0, 11.0)
        ctx.set_source_rgba(1.0, 0.80, 0.84, (0.24 if col_hov else 0.11) * alpha)
        ctx.fill()
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.92 * alpha)
        ctx.set_line_width(1.6)
        ctx.set_line_cap(cairo.LINE_CAP_ROUND)
        ctx.move_to(col_x + 6.5, col_y + 9.0)
        ctx.line_to(col_x + 11.0, col_y + 13.5)
        ctx.line_to(col_x + 15.5, col_y + 9.0)
        ctx.stroke()
        self.hits.append(HitRegion("collapse", "collapse", col_x, col_y, 22.0, 22.0))

        if primary is None:
            # Idle expanded overview card
            draw_vortex_spiral(ctx, x + 42.0, y + 52.0, 22.0)
            self._select_font(ctx, bold=True)
            ctx.set_font_size(16.0)
            ctx.set_source_rgba(*TEXT_PRIMARY, 0.97 * alpha)
            ctx.move_to(x + 78.0, y + 48.0)
            ctx.show_text("Vortex Island")
            self._select_font(ctx, bold=False)
            ctx.set_font_size(12.0)
            ctx.set_source_rgba(*TEXT_SECONDARY, 0.90 * alpha)
            ctx.move_to(x + 78.0, y + 68.0)
            ctx.show_text((clock_text or time.strftime("%A · %H:%M")) + "  ·  No active tasks")
            self._draw_glass_button(ctx, "open_app", "modes", "AI & Streaming Modes", x + pad, y + main_h - 42.0, 172.0, 28.0, alpha, primary_accent=True)
            self._draw_glass_button(ctx, "open_app", "settings", "Settings", x + pad + 182.0, y + main_h - 42.0, 96.0, 28.0, alpha)
            return

        # Clickable header/body region opens the owning app
        self.hits.append(HitRegion("open_app", primary.id, x + pad, y + 12.0, w - pad * 2 - 28.0, 62.0))

        if primary.kind == ActivityKind.MUSIC:
            self._draw_expanded_music(ctx, primary, x, y, w, main_h, alpha, wave_phase)
        elif primary.kind == ActivityKind.TRAINING:
            self._draw_expanded_training(ctx, primary, x, y, w, main_h, alpha)
        elif primary.kind == ActivityKind.TIMER:
            self._draw_expanded_timer(ctx, primary, x, y, w, main_h, alpha)
        elif primary.kind == ActivityKind.CALL:
            self._draw_expanded_call(ctx, primary, x, y, w, main_h, alpha)
        elif primary.kind == ActivityKind.STREAMING:
            self._draw_expanded_streaming(ctx, primary, x, y, w, main_h, alpha)
        elif primary.kind == ActivityKind.TRANSFER:
            self._draw_expanded_transfer(ctx, primary, x, y, w, main_h, alpha)
        else:
            self._draw_expanded_generic(ctx, primary, x, y, w, main_h, alpha)

        # Concurrent secondary live-activity strip at bottom of expanded card
        if queued:
            self._draw_secondary_strip(ctx, queued, x, y + main_h, w, strip_h, alpha)

    def _draw_expanded_music(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
        wave_phase: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        playing = bool(m.get("playing", not act.paused))
        self._draw_album_art(ctx, x + pad, y + 15.0, 56.0, 13.0, alpha, act)

        # Kicker badge + track + artist
        tx = x + pad + 68.0
        max_tw = w - (tx - x) - 94.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.0)
        ctx.set_source_rgba(*RED_ACCENT, 0.94 * alpha)
        ctx.move_to(tx, y + 27.0)
        ctx.show_text("NOW PLAYING" if playing else "PAUSED")

        self._select_font(ctx, bold=True)
        ctx.set_font_size(15.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 46.0)
        ctx.show_text(_ellipsize(ctx, act.title or str(m.get("track", "Untitled Track")), max_tw))

        self._select_font(ctx, bold=False)
        ctx.set_font_size(12.0)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.92 * alpha)
        artist = act.subtitle or str(m.get("artist", "Vortex Audio"))
        album = str(m.get("album", ""))
        sub_line = f"{artist} · {album}" if album else artist
        ctx.move_to(tx, y + 64.0)
        ctx.show_text(_ellipsize(ctx, sub_line, max_tw + 26.0))

        # Waveform visualizer top-right (left of collapse icon)
        self._draw_waveform(ctx, act.waveform[:6], x + w - 84.0, y + 36.0, 38.0, 22.0, playing, wave_phase, alpha)

        # Progress bar + elapsed / total timestamps
        prog = act.progress if act.progress is not None else 0.42
        dur_s = float(m.get("duration_s", 238))
        el_s = float(m.get("elapsed_s", dur_s * prog))
        bar_y = y + 88.0
        self._select_font(ctx, bold=False)
        ctx.set_font_size(10.8)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.88 * alpha)
        el_txt = format_duration(el_s)
        rem_txt = "-" + format_duration(max(0.0, dur_s - el_s))
        ctx.move_to(x + pad, bar_y + 4.0)
        ctx.show_text(el_txt)
        r_ext = ctx.text_extents(rem_txt)
        ctx.move_to(x + w - pad - r_ext.width, bar_y + 4.0)
        ctx.show_text(rem_txt)

        bx = x + pad + 40.0
        bw = max(60.0, w - pad * 2 - 86.0)
        self._draw_progress_bar(ctx, bx, bar_y - 2.5, bw, 5.0, prog, alpha, RED_ACCENT, show_knob=True)

        # Transport controls row
        btn_y = y + h - 41.0
        cx = x + w * 0.5
        self._draw_glass_button(ctx, "action", "prev", "Prev", cx - 122.0, btn_y, 58.0, 28.0, alpha)
        self._draw_glass_button(
            ctx, "action", "play_pause", "Pause" if playing else "Play",
            cx - 56.0, btn_y - 1.0, 76.0, 30.0, alpha, primary_accent=True,
        )
        self._draw_glass_button(ctx, "action", "next", "Next", cx + 28.0, btn_y, 58.0, 28.0, alpha)
        self._draw_glass_button(ctx, "open_app", act.id, "Open", x + w - pad - 60.0, btn_y, 60.0, 28.0, alpha)

    def _draw_expanded_training(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        prog = act.progress if act.progress is not None else 0.0
        gpu = int(m.get("gpu_percent", 0))

        # Left GPU circular gauge tile
        gx, gy = x + pad + 26.0, y + 43.0
        self._draw_progress_ring(ctx, gx, gy, 23.0, gpu / 100.0 if gpu else prog, EMBER_GLOW, alpha, line_w=3.2)
        draw_activity_glyph(ctx, ActivityKind.TRAINING, "", gx, gy - 4.0, 16.0, EMBER_GLOW)
        self._select_font(ctx, bold=True)
        ctx.set_font_size(9.5)
        g_lbl = f"{gpu}%" if gpu else f"{round(prog * 100)}%"
        ge = ctx.text_extents(g_lbl)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.95 * alpha)
        ctx.move_to(gx - ge.width * 0.5, gy + 15.5)
        ctx.show_text(g_lbl)

        tx = x + pad + 64.0
        max_tw = w - (tx - x) - 48.0
        ctx.set_font_size(10.0)
        ctx.set_source_rgba(*EMBER_GLOW, 0.96 * alpha)
        ctx.move_to(tx, y + 26.0)
        badge = "AI TRAINING · PAUSED" if act.paused else f"VORTEX AI TRAINING · GPU {gpu}%"
        ctx.show_text(badge)

        ctx.set_font_size(15.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 45.0)
        ctx.show_text(_ellipsize(ctx, act.title or str(m.get("model_name", "PyTorch Job")), max_tw))

        self._select_font(ctx, bold=False)
        ctx.set_font_size(11.8)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.92 * alpha)
        epoch = f"Epoch {m['epoch']}/{m.get('total_epochs', '?')}" if "epoch" in m else ""
        step = f"Step {m['step']:,}/{m['total_steps']:,}" if isinstance(m.get("step"), int) and isinstance(m.get("total_steps"), int) else ""
        loss = f"loss {m['loss']:.3f}" if isinstance(m.get("loss"), (int, float)) else ""
        eta = str(m.get("eta_text") or (f"ETA {format_duration(m['eta_s'])}" if isinstance(m.get("eta_s"), (int, float)) else ""))
        detail = " · ".join(part for part in (epoch, step, loss, eta) if part) or act.subtitle
        ctx.move_to(tx, y + 64.0)
        ctx.show_text(_ellipsize(ctx, detail, max_tw + 20.0))

        self._draw_progress_bar(ctx, x + pad, y + 86.0, w - pad * 2, 5.5, prog, alpha, EMBER_GLOW, show_knob=False)

        btn_y = y + h - 41.0
        self._draw_glass_button(
            ctx, "action", "pause_resume", "Resume" if act.paused else "Pause",
            x + pad, btn_y, 82.0, 28.0, alpha, primary_accent=True,
        )
        self._draw_glass_button(ctx, "action", "open_log", "AI Modes", x + pad + 90.0, btn_y, 92.0, 28.0, alpha)
        self._draw_glass_button(ctx, "action", "stop", "Stop", x + w - pad - 68.0, btn_y, 68.0, 28.0, alpha, tone=AMBER_WARN)

    def _draw_expanded_timer(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        rem = float(m.get("remaining_s", m.get("elapsed_s", 0)))
        prog = act.progress if act.progress is not None else 0.5
        cx, cy = x + pad + 27.0, y + 45.0
        self._draw_progress_ring(ctx, cx, cy, 23.0, prog, AMBER_WARN, alpha, line_w=3.2)
        draw_activity_glyph(ctx, ActivityKind.TIMER, act.subkind, cx, cy, 18.0, AMBER_WARN)

        tx = x + pad + 66.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.5)
        ctx.set_source_rgba(*AMBER_WARN, 0.95 * alpha)
        ctx.move_to(tx, y + 28.0)
        ctx.show_text((act.title or "TIMER").upper() + (" · PAUSED" if act.paused else ""))

        ctx.set_font_size(25.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 58.0)
        ctx.show_text(format_duration(rem))

        self._draw_progress_bar(ctx, x + pad, y + 86.0, w - pad * 2, 5.0, prog, alpha, AMBER_WARN, show_knob=False)

        btn_y = y + h - 41.0
        self._draw_glass_button(
            ctx, "action", "pause_resume", "Resume" if act.paused else "Pause",
            x + pad, btn_y, 88.0, 28.0, alpha, primary_accent=True,
        )
        self._draw_glass_button(ctx, "action", "reset", "Reset", x + pad + 96.0, btn_y, 74.0, 28.0, alpha)
        self._draw_glass_button(ctx, "action", "cancel", "Cancel", x + w - pad - 76.0, btn_y, 76.0, 28.0, alpha, tone=AMBER_WARN)

    def _draw_expanded_call(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        state = str(m.get("state", "ringing"))
        tone = MINT_GOOD if state == "active" else RED_ACCENT
        cx, cy = x + pad + 26.0, y + 45.0
        self._draw_progress_ring(ctx, cx, cy, 22.0, 1.0, tone, alpha, line_w=2.4)
        draw_activity_glyph(ctx, ActivityKind.CALL, "", cx, cy, 19.0, tone)

        tx = x + pad + 62.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.5)
        ctx.set_source_rgba(*tone, 0.96 * alpha)
        ctx.move_to(tx, y + 28.0)
        dur = format_duration(float(m.get("duration_s", 0)))
        ctx.show_text("VOICE CALL · " + (dur if state == "active" else "INCOMING"))

        ctx.set_font_size(16.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 49.0)
        ctx.show_text(_ellipsize(ctx, act.title or str(m.get("caller", "Voice Channel")), w - 126.0))

        self._select_font(ctx, bold=False)
        ctx.set_font_size(12.0)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.90 * alpha)
        ctx.move_to(tx, y + 68.0)
        ctx.show_text(_ellipsize(ctx, act.subtitle or "Encrypted audio channel", w - 110.0))

        btn_y = y + h - 43.0
        if state == "ringing":
            self._draw_glass_button(
                ctx, "action", "answer", "Answer",
                x + pad, btn_y, 112.0, 30.0, alpha, primary_accent=True, tone=(0.14, 0.62, 0.36),
            )
            self._draw_glass_button(
                ctx, "action", "decline", "Decline",
                x + pad + 122.0, btn_y, 112.0, 30.0, alpha, primary_accent=True, tone=RED_DEEP,
            )
        else:
            muted = bool(m.get("muted", False))
            self._draw_glass_button(ctx, "action", "mute", "Unmute" if muted else "Mute", x + pad, btn_y, 96.0, 30.0, alpha)
            self._draw_glass_button(
                ctx, "action", "hangup", "End Call",
                x + pad + 106.0, btn_y, 112.0, 30.0, alpha, primary_accent=True, tone=RED_DEEP,
            )

    def _draw_expanded_streaming(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        cx, cy = x + pad + 24.0, y + 42.0
        self._draw_progress_ring(ctx, cx, cy, 21.0, 1.0, RED_ACCENT, alpha, line_w=2.4)
        draw_activity_glyph(ctx, ActivityKind.STREAMING, "", cx, cy, 18.0, RED_ACCENT)

        tx = x + pad + 58.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.5)
        ctx.set_source_rgba(*RED_ACCENT, 0.96 * alpha)
        ctx.move_to(tx, y + 27.0)
        ctx.show_text("LIVE STREAMING · VORTEX OBS")

        ctx.set_font_size(15.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 46.0)
        ctx.show_text(_ellipsize(ctx, act.title or "Vortex Scene · 1080p60", w - 122.0))

        viewers = int(m.get("viewers", 0))
        kbps = int(m.get("bitrate_kbps", 6000))
        dropped = int(m.get("dropped_frames", 0))
        self._select_font(ctx, bold=False)
        ctx.set_font_size(11.8)
        ctx.set_source_rgba(*(MINT_GOOD if dropped == 0 else AMBER_WARN), 0.94 * alpha)
        ctx.move_to(tx, y + 66.0)
        ctx.show_text(f"{viewers:,} viewers  ·  {kbps:,} kbps  ·  {dropped} dropped frames")

        btn_y = y + h - 42.0
        self._draw_glass_button(ctx, "action", "open_obs", "Open OBS", x + pad, btn_y, 102.0, 28.0, alpha, primary_accent=True)
        muted = bool(m.get("muted", False))
        self._draw_glass_button(ctx, "action", "toggle_mute", "Unmute Mic" if muted else "Mute Mic", x + pad + 110.0, btn_y, 98.0, 28.0, alpha)
        self._draw_glass_button(ctx, "action", "stop_stream", "End", x + w - pad - 68.0, btn_y, 68.0, 28.0, alpha, tone=AMBER_WARN)

    def _draw_expanded_transfer(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        m = act.metadata
        prog = act.progress if act.progress is not None else 0.0
        cx, cy = x + pad + 24.0, y + 43.0
        self._draw_progress_ring(ctx, cx, cy, 21.0, prog, RED_ACCENT, alpha, line_w=2.8)
        draw_activity_glyph(ctx, ActivityKind.TRANSFER, act.subkind, cx, cy, 17.0, RED_ACCENT)

        tx = x + pad + 58.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.0)
        ctx.set_source_rgba(*RED_ACCENT, 0.94 * alpha)
        ctx.move_to(tx, y + 26.0)
        kind_lbl = "FILE COPY" if act.subkind == "copy" else "DOWNLOAD"
        ctx.show_text(f"{kind_lbl} · {round(prog * 100)}%")

        ctx.set_font_size(14.5)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 45.0)
        ctx.show_text(_ellipsize(ctx, act.title or "Transferring files…", w - 120.0))

        speed = str(m.get("speed_text", ""))
        eta = str(m.get("eta_text") or (f"ETA {format_duration(m['eta_s'])}" if isinstance(m.get("eta_s"), (int, float)) else ""))
        sub = " · ".join(p for p in (speed, eta, act.subtitle) if p)
        self._select_font(ctx, bold=False)
        ctx.set_font_size(11.8)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.90 * alpha)
        ctx.move_to(tx, y + 64.0)
        ctx.show_text(_ellipsize(ctx, sub, w - 104.0))

        self._draw_progress_bar(ctx, x + pad, y + 86.0, w - pad * 2, 5.0, prog, alpha, RED_ACCENT, show_knob=False)

        btn_y = y + h - 41.0
        self._draw_glass_button(
            ctx, "action", "pause_resume", "Resume" if act.paused else "Pause",
            x + pad, btn_y, 84.0, 28.0, alpha, primary_accent=True,
        )
        self._draw_glass_button(ctx, "action", "open_folder", "Show in Files", x + pad + 92.0, btn_y, 108.0, 28.0, alpha)
        self._draw_glass_button(ctx, "action", "cancel", "Cancel", x + w - pad - 74.0, btn_y, 74.0, 28.0, alpha, tone=AMBER_WARN)

    def _draw_expanded_generic(
        self,
        ctx: cairo.Context,
        act: Activity,
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        pad = 16.0
        accent = hex_to_rgb(act.accent_hex)
        cx, cy = x + pad + 24.0, y + 43.0
        lvl = act.metadata.get("level_percent")
        ring_p = (float(lvl) / 100.0) if isinstance(lvl, (int, float)) else (act.progress if act.progress is not None else 1.0)
        self._draw_progress_ring(ctx, cx, cy, 21.0, ring_p, accent, alpha, line_w=2.6)
        draw_activity_glyph(ctx, act.kind, act.subkind, cx, cy, 17.0, accent)

        tx = x + pad + 58.0
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.0)
        ctx.set_source_rgba(*accent, 0.95 * alpha)
        ctx.move_to(tx, y + 26.0)
        head = (act.metadata.get("app_name") or act.subkind.replace("_", " ") or act.kind.value).upper()
        ctx.show_text(str(head))

        ctx.set_font_size(15.0)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.98 * alpha)
        ctx.move_to(tx, y + 46.0)
        ctx.show_text(_ellipsize(ctx, act.title or "System Event", w - 120.0))

        self._select_font(ctx, bold=False)
        ctx.set_font_size(12.0)
        ctx.set_source_rgba(*TEXT_SECONDARY, 0.90 * alpha)
        ctx.move_to(tx, y + 66.0)
        ctx.show_text(_ellipsize(ctx, act.subtitle or "", w - 96.0))

        if isinstance(lvl, (int, float)) or act.progress is not None:
            self._draw_progress_bar(ctx, x + pad, y + 86.0, w - pad * 2, 5.0, ring_p, alpha, accent, show_knob=False)

        btn_y = y + h - 41.0
        bx = x + pad
        for idx, (act_id, lbl) in enumerate(act.quick_actions()[:3]):
            bw = max(84.0, len(lbl) * 7.2 + 22.0)
            self._draw_glass_button(ctx, "action", act_id, lbl, bx, btn_y, bw, 28.0, alpha, primary_accent=(idx == 0))
            bx += bw + 10.0

    def _draw_secondary_strip(
        self,
        ctx: cairo.Context,
        queued: List[Activity],
        x: float,
        y: float,
        w: float,
        h: float,
        alpha: float,
    ) -> None:
        """Render concurrent live activities (e.g. AI Training + Timer) docked inside expanded view."""
        sec = queued[0]
        pad = 16.0

        # Translucent lower tray wash + specular divider line
        ctx.save()
        ctx.rectangle(x, y, w, h)
        ctx.set_source_rgba(0.05, 0.015, 0.025, 0.36 * alpha)
        ctx.fill()
        div = cairo.LinearGradient(x + pad, y, x + w - pad, y)
        div.add_color_stop_rgba(0.0, 1.0, 0.85, 0.88, 0.05 * alpha)
        div.add_color_stop_rgba(0.5, 1.0, 0.72, 0.78, 0.28 * alpha)
        div.add_color_stop_rgba(1.0, 1.0, 0.85, 0.88, 0.05 * alpha)
        ctx.move_to(x + 12.0, y + 0.5)
        ctx.line_to(x + w - 12.0, y + 0.5)
        ctx.set_source(div)
        ctx.set_line_width(1.0)
        ctx.stroke()
        ctx.restore()

        cy = y + h * 0.5
        accent = EMBER_GLOW if sec.kind == ActivityKind.TRAINING else (
            AMBER_WARN if sec.kind == ActivityKind.TIMER else hex_to_rgb(sec.accent_hex)
        )
        icx = x + pad + 13.0
        self._draw_progress_ring(ctx, icx, cy, 12.5, sec.progress if sec.progress is not None else 0.65, accent, alpha, line_w=2.2)
        draw_activity_glyph(ctx, sec.kind, sec.subkind, icx, cy, 12.5, accent)

        # Build concise rich telemetry line for the secondary live activity
        m = sec.metadata
        if sec.kind == ActivityKind.TRAINING:
            title = sec.title or str(m.get("model_name", "AI Training"))
            parts = []
            if "step" in m and "total_steps" in m:
                parts.append(f"{m['step']:,}/{m['total_steps']:,}")
            elif "epoch" in m:
                parts.append(f"Ep {m['epoch']}")
            if "gpu_percent" in m:
                parts.append(f"GPU {int(m['gpu_percent'])}%")
            if m.get("eta_text"):
                eta_short = str(m["eta_text"]).split()[0] if len(queued) >= 2 else str(m["eta_text"])
                parts.append(f"ETA {eta_short}")
            elif isinstance(m.get("eta_s"), (int, float)):
                parts.append(f"ETA {format_duration(m['eta_s'])}")
            summary = f"{title} · " + " · ".join(parts) if parts else title
        else:
            l_txt, r_txt = sec.compact_summary()
            summary = f"{l_txt}  ·  {r_txt}" if r_txt else l_txt

        # Extra badge if 3+ activities are active (e.g. Timer alongside Music + Training)
        extra_w = 0.0
        if len(queued) >= 2:
            third = queued[1]
            t_l, t_r = third.compact_summary()
            chip = t_r or t_l
            self._select_font(ctx, bold=True)
            ctx.set_font_size(10.2)
            ce = ctx.text_extents(chip)
            cw = ce.width + 26.0
            cx_chip = x + w - pad - 58.0 - cw - 6.0
            rounded_rect(ctx, cx_chip, cy - 10.5, cw, 21.0, 10.5)
            ctx.set_source_rgba(1.0, 0.78, 0.50, 0.16 * alpha)
            ctx.fill()
            draw_activity_glyph(ctx, third.kind, third.subkind, cx_chip + 11.0, cy, 10.5, AMBER_WARN)
            ctx.set_source_rgba(*AMBER_WARN, 0.95 * alpha)
            ctx.move_to(cx_chip + 20.0, cy + ce.height * 0.36)
            ctx.show_text(chip)
            self.hits.append(HitRegion("promote", third.id, cx_chip, cy - 10.5, cw, 21.0))
            extra_w = cw + 10.0

        self._draw_glass_button(ctx, "promote", sec.id, "Focus", x + w - pad - 56.0, cy - 12.0, 56.0, 24.0, alpha)

        tx = x + pad + 34.0
        avail = max(40.0, (x + w - pad - 64.0 - extra_w) - tx)
        self._select_font(ctx, bold=True)
        ctx.set_font_size(10.8)
        ctx.set_source_rgba(*TEXT_PRIMARY, 0.95 * alpha)
        ctx.move_to(tx, cy - 2.0)
        ctx.show_text(_ellipsize(ctx, summary, avail))

        bar_p = sec.progress if sec.progress is not None else 0.5
        self._draw_progress_bar(ctx, tx, cy + 6.0, min(avail, 210.0), 3.5, bar_p, alpha, accent, show_knob=False)
        self.hits.append(HitRegion("promote", sec.id, x + pad, y + 4.0, w - pad * 2 - 64.0 - extra_w, h - 8.0))
