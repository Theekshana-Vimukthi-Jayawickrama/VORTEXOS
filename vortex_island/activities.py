"""Live activity models and priority definitions for Vortex Island.

Pure Python, standard library only; zero GUI imports.
"""
from dataclasses import dataclass, field
from enum import Enum, IntEnum
import time
from typing import Any, Dict, List, Optional, Tuple


class ActivityKind(str, Enum):
    """Supported live activity categories on Vortex Island."""

    MUSIC = "music"
    CALL = "call"
    TIMER = "timer"
    TRANSFER = "transfer"
    NOTIFICATION = "notification"
    TRAINING = "training"
    STREAMING = "streaming"
    SYSTEM = "system"


KIND_ALIASES: Dict[str, ActivityKind] = {
    "music": ActivityKind.MUSIC,
    "media": ActivityKind.MUSIC,
    "audio": ActivityKind.MUSIC,
    "call": ActivityKind.CALL,
    "voice": ActivityKind.CALL,
    "timer": ActivityKind.TIMER,
    "stopwatch": ActivityKind.TIMER,
    "countdown": ActivityKind.TIMER,
    "transfer": ActivityKind.TRANSFER,
    "download": ActivityKind.TRANSFER,
    "downloads": ActivityKind.TRANSFER,
    "copy": ActivityKind.TRANSFER,
    "file_copy": ActivityKind.TRANSFER,
    "notification": ActivityKind.NOTIFICATION,
    "notify": ActivityKind.NOTIFICATION,
    "alert": ActivityKind.NOTIFICATION,
    "training": ActivityKind.TRAINING,
    "ai": ActivityKind.TRAINING,
    "ai_training": ActivityKind.TRAINING,
    "streaming": ActivityKind.STREAMING,
    "stream": ActivityKind.STREAMING,
    "broadcast": ActivityKind.STREAMING,
    "system": ActivityKind.SYSTEM,
    "charging": ActivityKind.SYSTEM,
    "battery": ActivityKind.SYSTEM,
    "usb": ActivityKind.SYSTEM,
    "network": ActivityKind.SYSTEM,
    "vpn": ActivityKind.SYSTEM,
    "recording": ActivityKind.SYSTEM,
}


class Priority(IntEnum):
    """Priority tiers for activity scheduling and preemption."""

    AMBIENT = 10
    LOW = 25
    NORMAL = 50
    HIGH = 75
    URGENT = 100


URGENT_SYSTEM_SUBKINDS = frozenset({"recording", "screen_recording", "battery_critical"})


def normalize_kind(raw_kind: Any) -> Tuple[ActivityKind, str]:
    """Normalize a string or ActivityKind into (ActivityKind, inferred_subkind)."""
    if isinstance(raw_kind, ActivityKind):
        return raw_kind, ""
    token = str(raw_kind or "notification").strip().lower().replace("-", "_")
    kind = KIND_ALIASES.get(token, ActivityKind.NOTIFICATION)
    inferred_subkind = ""
    if token in ("download", "downloads", "copy", "file_copy"):
        inferred_subkind = "copy" if "copy" in token else "download"
    elif token in ("stopwatch", "countdown"):
        inferred_subkind = token
    elif kind == ActivityKind.SYSTEM and token != "system":
        inferred_subkind = token
    return kind, inferred_subkind


def default_priority_for(kind: ActivityKind, subkind: str = "", urgent: bool = False) -> int:
    """Compute default priority score for an activity category."""
    if urgent:
        return int(Priority.URGENT)
    if kind == ActivityKind.CALL:
        return int(Priority.URGENT)
    if kind == ActivityKind.SYSTEM and subkind in URGENT_SYSTEM_SUBKINDS:
        return int(Priority.URGENT)
    if kind == ActivityKind.TIMER:
        return int(Priority.HIGH)
    if kind == ActivityKind.STREAMING:
        return int(Priority.HIGH)
    if kind == ActivityKind.MUSIC:
        return int(Priority.NORMAL) + 5
    if kind == ActivityKind.TRAINING:
        return int(Priority.NORMAL) + 2
    if kind == ActivityKind.TRANSFER:
        return int(Priority.NORMAL)
    if kind == ActivityKind.NOTIFICATION:
        return int(Priority.LOW) + 15
    return int(Priority.LOW)


def format_duration(seconds: float) -> str:
    """Format seconds into MM:SS or H:MM:SS."""
    total = max(0, int(round(seconds)))
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def _clamp01(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return max(0.0, min(1.0, float(value)))


DEFAULT_WAVEFORM: Tuple[float, ...] = (0.38, 0.82, 0.56, 0.94, 0.48, 0.72)


@dataclass
class Activity:
    """A live activity displayed or queued inside Vortex Island."""

    id: str
    kind: ActivityKind
    title: str = ""
    subtitle: str = ""
    subkind: str = ""
    priority: int = int(Priority.NORMAL)
    urgent: bool = False
    progress: Optional[float] = None
    paused: bool = False
    app_id: str = ""
    app_cmd: List[str] = field(default_factory=list)
    glyph: str = ""
    accent_hex: str = "#FF4055"
    auto_collapse_s: Optional[float] = None
    ttl_s: Optional[float] = None
    created_at: float = field(default_factory=time.monotonic)
    updated_at: float = field(default_factory=time.monotonic)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.kind, ActivityKind):
            kind, inferred = normalize_kind(self.kind)
            self.kind = kind
            if inferred and not self.subkind:
                self.subkind = inferred
        if self.kind == ActivityKind.CALL or (
            self.kind == ActivityKind.SYSTEM and self.subkind in URGENT_SYSTEM_SUBKINDS
        ):
            if "urgent" not in self.metadata.get("_explicit", ()):
                self.urgent = True
        if self.urgent and self.priority < int(Priority.URGENT):
            self.priority = int(Priority.URGENT)
        if self.progress is not None:
            self.progress = _clamp01(self.progress)
        elif self.kind == ActivityKind.TRAINING:
            step = self.metadata.get("step")
            total = self.metadata.get("total_steps")
            if isinstance(step, (int, float)) and isinstance(total, (int, float)) and total > 0:
                self.progress = _clamp01(step / total)
        elif self.kind == ActivityKind.TIMER:
            rem = self.metadata.get("remaining_s")
            tot = self.metadata.get("total_s")
            if isinstance(rem, (int, float)) and isinstance(tot, (int, float)) and tot > 0:
                self.progress = _clamp01(1.0 - (rem / tot))
        elif self.kind == ActivityKind.MUSIC:
            el = self.metadata.get("elapsed_s")
            dur = self.metadata.get("duration_s")
            if isinstance(el, (int, float)) and isinstance(dur, (int, float)) and dur > 0:
                self.progress = _clamp01(el / dur)
        if self.kind == ActivityKind.NOTIFICATION and self.auto_collapse_s is None and self.ttl_s is None:
            self.auto_collapse_s = 5.0

    @property
    def is_urgent(self) -> bool:
        return bool(self.urgent or self.priority >= int(Priority.URGENT))

    @property
    def waveform(self) -> Tuple[float, ...]:
        bars = self.metadata.get("waveform")
        if isinstance(bars, (list, tuple)) and bars:
            return tuple(max(0.08, min(1.0, float(v))) for v in bars[:8])
        return DEFAULT_WAVEFORM

    def quick_actions(self) -> List[Tuple[str, str]]:
        """Return [(action_id, label)] suitable for right-click / quick menu & buttons."""
        if self.kind == ActivityKind.MUSIC:
            playing = bool(self.metadata.get("playing", not self.paused))
            return [
                ("prev", "Previous track"),
                ("play_pause", "Pause" if playing else "Play"),
                ("next", "Next track"),
            ]
        if self.kind == ActivityKind.CALL:
            call_state = str(self.metadata.get("state", "ringing"))
            if call_state == "ringing":
                return [("answer", "Answer"), ("decline", "Decline")]
            muted = bool(self.metadata.get("muted", False))
            return [("mute", "Unmute" if muted else "Mute"), ("hangup", "End call")]
        if self.kind == ActivityKind.TIMER:
            return [
                ("pause_resume", "Resume" if self.paused else "Pause"),
                ("reset", "Reset"),
                ("cancel", "Cancel timer"),
            ]
        if self.kind == ActivityKind.TRANSFER:
            return [
                ("pause_resume", "Resume" if self.paused else "Pause"),
                ("open_folder", "Show in Files"),
                ("cancel", "Cancel"),
            ]
        if self.kind == ActivityKind.TRAINING:
            return [
                ("pause_resume", "Resume training" if self.paused else "Pause training"),
                ("open_log", "Open AI Modes"),
                ("stop", "Stop job"),
            ]
        if self.kind == ActivityKind.STREAMING:
            muted = bool(self.metadata.get("muted", False))
            return [
                ("open_obs", "Open OBS Studio"),
                ("toggle_mute", "Unmute mic" if muted else "Mute mic"),
                ("stop_stream", "End stream"),
            ]
        if self.kind == ActivityKind.SYSTEM:
            if self.subkind in ("usb", "usb_mounted"):
                return [("open_folder", "Open drive"), ("eject", "Safely eject")]
            if self.subkind in ("recording", "screen_recording"):
                return [("stop_recording", "Stop recording")]
            return [("open_settings", "Open Settings")]
        return [("open", "Open app"), ("dismiss", "Dismiss")]

    def apply_action(self, action_id: str, now: Optional[float] = None) -> bool:
        """Apply built-in state mutation for standard actions.

        Returns True if the activity should remain active, False if the action ends it.
        """
        stamp = time.monotonic() if now is None else float(now)
        self.updated_at = stamp
        if action_id in ("dismiss", "cancel", "decline", "hangup", "stop", "stop_stream", "stop_recording", "eject"):
            return False
        if action_id == "play_pause":
            playing = bool(self.metadata.get("playing", not self.paused))
            self.metadata["playing"] = not playing
            self.paused = playing
            return True
        if action_id == "pause_resume":
            self.paused = not self.paused
            if "playing" in self.metadata:
                self.metadata["playing"] = not self.paused
            return True
        if action_id == "answer":
            self.metadata["state"] = "active"
            self.metadata.setdefault("duration_s", 0)
            return True
        if action_id in ("mute", "toggle_mute"):
            self.metadata["muted"] = not bool(self.metadata.get("muted", False))
            return True
        if action_id == "reset" and self.kind == ActivityKind.TIMER:
            tot = self.metadata.get("total_s")
            if isinstance(tot, (int, float)) and tot > 0:
                self.metadata["remaining_s"] = tot
                self.progress = 0.0
            self.paused = False
            return True
        return True

    def update(self, changes: Dict[str, Any], now: Optional[float] = None) -> "Activity":
        """Update fields and metadata in place from a partial dictionary."""
        stamp = time.monotonic() if now is None else float(now)
        top_fields = {
            "title", "subtitle", "subkind", "priority", "urgent",
            "progress", "paused", "app_id", "app_cmd", "glyph",
            "accent_hex", "auto_collapse_s", "ttl_s",
        }
        meta_updates: Dict[str, Any] = {}
        if isinstance(changes.get("metadata"), dict):
            meta_updates.update(changes["metadata"])
        for key, value in changes.items():
            if key in ("id", "kind", "metadata"):
                continue
            if key in top_fields:
                if key == "progress":
                    value = _clamp01(value)
                elif key == "priority":
                    value = int(value)
                elif key == "urgent":
                    value = bool(value)
                setattr(self, key, value)
            else:
                meta_updates[key] = value
        if meta_updates:
            self.metadata.update(meta_updates)
        if self.urgent and self.priority < int(Priority.URGENT):
            self.priority = int(Priority.URGENT)
        if "progress" not in changes:
            if self.kind == ActivityKind.TRAINING:
                step = self.metadata.get("step")
                total = self.metadata.get("total_steps")
                if isinstance(step, (int, float)) and isinstance(total, (int, float)) and total > 0:
                    self.progress = _clamp01(step / total)
            elif self.kind == ActivityKind.TIMER:
                rem = self.metadata.get("remaining_s")
                tot = self.metadata.get("total_s")
                if isinstance(rem, (int, float)) and isinstance(tot, (int, float)) and tot > 0:
                    self.progress = _clamp01(1.0 - (rem / tot))
            elif self.kind == ActivityKind.MUSIC:
                el = self.metadata.get("elapsed_s")
                dur = self.metadata.get("duration_s")
                if isinstance(el, (int, float)) and isinstance(dur, (int, float)) and dur > 0:
                    self.progress = _clamp01(el / dur)
        self.updated_at = stamp
        return self

    def compact_summary(self) -> Tuple[str, str]:
        """Return (left_badge, right_label) for compact pill display."""
        m = self.metadata
        if self.kind == ActivityKind.MUSIC:
            track = self.title or str(m.get("track", "Music"))
            artist = self.subtitle or str(m.get("artist", ""))
            return track, artist
        if self.kind == ActivityKind.CALL:
            dur = m.get("duration_s")
            state = str(m.get("state", "ringing"))
            right = format_duration(dur) if state == "active" and isinstance(dur, (int, float)) else "Incoming"
            return self.title or str(m.get("caller", "Voice call")), right
        if self.kind == ActivityKind.TIMER:
            rem = m.get("remaining_s", m.get("elapsed_s", 0))
            return self.title or "Timer", format_duration(float(rem or 0))
        if self.kind == ActivityKind.TRANSFER:
            pct = f"{round((self.progress or 0.0) * 100)}%"
            return self.title or "Transfer", str(m.get("speed_text", pct))
        if self.kind == ActivityKind.TRAINING:
            gpu = m.get("gpu_percent")
            right = f"GPU {int(gpu)}%" if isinstance(gpu, (int, float)) else (
                f"{round((self.progress or 0.0) * 100)}%"
            )
            return self.title or str(m.get("model_name", "AI Training")), right
        if self.kind == ActivityKind.STREAMING:
            viewers = m.get("viewers")
            right = f"{viewers:,} live" if isinstance(viewers, int) else "LIVE"
            return self.title or "Streaming", right
        if self.kind == ActivityKind.SYSTEM:
            lvl = m.get("level_percent")
            right = f"{int(lvl)}%" if isinstance(lvl, (int, float)) else (self.subtitle or "")
            return self.title or self.subkind.replace("_", " ").title() or "System", right
        return self.title or "Notification", self.subtitle or str(m.get("app_name", ""))

    def to_dict(self) -> Dict[str, Any]:
        clean_meta = {k: v for k, v in self.metadata.items() if not str(k).startswith("_")}
        return {
            "id": self.id,
            "kind": self.kind.value,
            "subkind": self.subkind,
            "title": self.title,
            "subtitle": self.subtitle,
            "priority": self.priority,
            "urgent": self.urgent,
            "progress": self.progress,
            "paused": self.paused,
            "app_id": self.app_id,
            "app_cmd": list(self.app_cmd),
            "glyph": self.glyph,
            "accent_hex": self.accent_hex,
            "auto_collapse_s": self.auto_collapse_s,
            "ttl_s": self.ttl_s,
            "metadata": clean_meta,
        }


def make_activity(payload: Dict[str, Any], now: Optional[float] = None) -> Activity:
    """Construct an Activity from a JSON event payload dictionary."""
    if not isinstance(payload, dict):
        raise ValueError("Activity payload must be a JSON object")
    stamp = time.monotonic() if now is None else float(now)
    kind, inferred_subkind = normalize_kind(payload.get("kind", "notification"))
    subkind = str(payload.get("subkind") or inferred_subkind or "")
    explicit_keys = set(payload.keys())
    urgent = bool(payload["urgent"]) if "urgent" in payload else (
        kind == ActivityKind.CALL or (kind == ActivityKind.SYSTEM and subkind in URGENT_SYSTEM_SUBKINDS)
    )
    priority = int(payload["priority"]) if "priority" in payload else default_priority_for(kind, subkind, urgent)

    activity_id = str(payload.get("id") or f"{kind.value}:{int(stamp * 1000)}")
    title = str(payload.get("title") or payload.get("track") or payload.get("model_name") or payload.get("caller") or "")
    subtitle = str(payload.get("subtitle") or payload.get("artist") or payload.get("body") or payload.get("detail") or "")

    reserved = {
        "id", "kind", "subkind", "title", "subtitle", "priority", "urgent",
        "progress", "paused", "app_id", "app_cmd", "glyph", "accent_hex",
        "auto_collapse_s", "ttl_s", "metadata",
    }
    metadata: Dict[str, Any] = {}
    if isinstance(payload.get("metadata"), dict):
        metadata.update(payload["metadata"])
    for key, value in payload.items():
        if key not in reserved:
            metadata[key] = value
    metadata["_explicit"] = tuple(sorted(explicit_keys))

    if kind == ActivityKind.MUSIC and "playing" not in metadata:
        metadata["playing"] = not bool(payload.get("paused", False))

    raw_cmd = payload.get("app_cmd") or []
    app_cmd = [str(part) for part in raw_cmd] if isinstance(raw_cmd, (list, tuple)) else [str(raw_cmd)]

    progress = payload.get("progress")
    return Activity(
        id=activity_id,
        kind=kind,
        title=title,
        subtitle=subtitle,
        subkind=subkind,
        priority=priority,
        urgent=urgent,
        progress=float(progress) if isinstance(progress, (int, float)) else None,
        paused=bool(payload.get("paused", not metadata.get("playing", True) if kind == ActivityKind.MUSIC else False)),
        app_id=str(payload.get("app_id") or ""),
        app_cmd=app_cmd,
        glyph=str(payload.get("glyph") or ""),
        accent_hex=str(payload.get("accent_hex") or "#FF4055"),
        auto_collapse_s=float(payload["auto_collapse_s"]) if payload.get("auto_collapse_s") is not None else None,
        ttl_s=float(payload["ttl_s"]) if payload.get("ttl_s") is not None else None,
        created_at=stamp,
        updated_at=stamp,
        metadata=metadata,
    )
