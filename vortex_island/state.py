"""Headless state machine, priority queue, and preemption controller for Vortex Island."""
from dataclasses import dataclass
from enum import Enum
import time
from typing import Any, Callable, Dict, List, Optional, Tuple

from .activities import Activity, ActivityKind, Priority, make_activity


class IslandState(str, Enum):
    """Visual layout states of Vortex Island.

    - COMPACT: Resting top-center pill (spiral mark / clock or single primary activity).
    - MINIMAL: Dual-element layout (main compact pill + detached minimal satellite dot
      for a concurrent secondary activity, or explicitly minimized pill).
    - EXPANDED: Full interactive live-activity card (+ concurrent secondary strip).
    - HIDDEN: Auto-hidden during a fullscreen game when no urgent activity is active.
    """

    COMPACT = "compact"
    MINIMAL = "minimal"
    EXPANDED = "expanded"
    HIDDEN = "hidden"


@dataclass
class IslandSettings:
    """Runtime preferences for Vortex Island."""

    fullscreen_autohide: bool = True
    auto_expand_urgent: bool = False
    shortcut: str = "<Control><Shift>i"
    reduced_motion: Optional[bool] = None


class IslandController:
    """Deterministic state machine & priority queue for Vortex Island live activities."""

    def __init__(
        self,
        settings: Optional[IslandSettings] = None,
        on_change: Optional[Callable[["IslandController"], None]] = None,
        on_open_app: Optional[Callable[[Activity], None]] = None,
        on_action: Optional[Callable[[Activity, str], None]] = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.settings = settings or IslandSettings()
        self.on_change = on_change
        self.on_open_app = on_open_app
        self.on_action = on_action
        self._clock = clock

        self._activities: Dict[str, Activity] = {}
        self._order: Dict[str, int] = {}
        self._seq: int = 0
        self._promoted_id: Optional[str] = None
        self._preempted_id: Optional[str] = None
        self._expanded: bool = False
        self._forced_minimal: bool = False
        self._fullscreen_game: bool = False
        self._hovered: bool = False
        self._collapse_deadline: Optional[float] = None
        self._collapse_for_id: Optional[str] = None

    # --- read-only properties ------------------------------------------------
    @property
    def hovered(self) -> bool:
        return self._hovered

    @property
    def fullscreen_game(self) -> bool:
        return self._fullscreen_game

    @property
    def activities(self) -> List[Activity]:
        """Return all active items sorted in effective priority order."""
        return sorted(self._activities.values(), key=self._sort_key)

    @property
    def primary(self) -> Optional[Activity]:
        ordered = self.activities
        return ordered[0] if ordered else None

    @property
    def secondary(self) -> Optional[Activity]:
        ordered = self.activities
        return ordered[1] if len(ordered) >= 2 else None

    @property
    def queued(self) -> List[Activity]:
        ordered = self.activities
        return ordered[1:] if len(ordered) >= 2 else []

    @property
    def state(self) -> IslandState:
        top = self.primary
        if self._fullscreen_game and self.settings.fullscreen_autohide:
            if top is None or not top.is_urgent:
                return IslandState.HIDDEN
        if self._expanded:
            return IslandState.EXPANDED
        if self._forced_minimal or len(self._activities) >= 2:
            return IslandState.MINIMAL
        return IslandState.COMPACT

    def _sort_key(self, item: Activity) -> Tuple[int, int, int, int]:
        # 1) Urgent always beats non-urgent.
        urgent_tier = 1 if item.is_urgent else 0
        # 2) Preempting urgent activity sits at front; user-promoted non-urgent sits ahead of non-urgent peers.
        preempt_tier = 1 if (item.id == self._preempted_id and item.is_urgent) else 0
        promote_tier = 1 if (item.id == self._promoted_id and not item.is_urgent) else 0
        # 3) Priority value, then insertion order (FIFO stability for equal priority).
        return (
            -urgent_tier,
            -preempt_tier,
            -promote_tier,
            -int(item.priority),
            self._order.get(item.id, 0),
        )

    # --- lifecycle & queue mutations ----------------------------------------
    def post(self, activity_or_dict: Any, now: Optional[float] = None) -> Activity:
        """Insert or replace an activity; urgent activities preempt immediately."""
        stamp = self._clock() if now is None else float(now)
        previous_primary = self.primary

        if isinstance(activity_or_dict, Activity):
            activity = activity_or_dict
            activity.updated_at = stamp
        else:
            existing = self._activities.get(str(activity_or_dict.get("id", "")))
            if existing is not None and "kind" not in activity_or_dict:
                existing.update(activity_or_dict, now=stamp)
                self._notify()
                return existing
            activity = make_activity(activity_or_dict, now=stamp)

        is_new = activity.id not in self._order
        if is_new:
            self._seq += 1
            self._order[activity.id] = self._seq
        self._activities[activity.id] = activity
        self._forced_minimal = False

        # Urgent preemption: steals primary slot immediately (even over promoted or expanded lower priority).
        if activity.is_urgent:
            self._preempted_id = activity.id
            if self.settings.auto_expand_urgent:
                self._expanded = True
            elif self._expanded and previous_primary and not previous_primary.is_urgent and previous_primary.id != activity.id:
                # Keep expanded or switch cleanly so the urgent call/recording is front-and-center.
                pass
        elif activity.kind == ActivityKind.NOTIFICATION and is_new:
            # Brief notification peek if no urgent activity is active.
            if previous_primary is None or not previous_primary.is_urgent:
                self._promoted_id = activity.id

        if activity.auto_collapse_s is not None and activity.auto_collapse_s > 0:
            self._collapse_deadline = stamp + activity.auto_collapse_s
            self._collapse_for_id = activity.id

        self._notify()
        return activity

    def update(self, activity_id: str, changes: Dict[str, Any], now: Optional[float] = None) -> Optional[Activity]:
        """Apply partial updates to an existing activity without disrupting queue order."""
        stamp = self._clock() if now is None else float(now)
        item = self._activities.get(activity_id)
        if item is None:
            return None
        was_urgent = item.is_urgent
        item.update(changes, now=stamp)
        if item.is_urgent and not was_urgent:
            self._preempted_id = item.id
        self._notify()
        return item

    def end(self, activity_id: str) -> Optional[Activity]:
        """End and remove an activity by ID, restoring any preempted activity."""
        removed = self._activities.pop(activity_id, None)
        self._order.pop(activity_id, None)
        if removed is None:
            return None
        if self._promoted_id == activity_id:
            self._promoted_id = None
        if self._preempted_id == activity_id:
            self._preempted_id = None
        if self._collapse_for_id == activity_id:
            self._collapse_deadline = None
            self._collapse_for_id = None
        if not self._activities:
            self._expanded = False
            self._forced_minimal = False
        self._notify()
        return removed

    def clear(self) -> None:
        """Remove all activities and return to resting compact state."""
        if not self._activities and not self._expanded and not self._forced_minimal:
            return
        self._activities.clear()
        self._order.clear()
        self._promoted_id = None
        self._preempted_id = None
        self._collapse_deadline = None
        self._collapse_for_id = None
        self._expanded = False
        self._forced_minimal = False
        self._notify()

    # --- interaction transitions --------------------------------------------
    def set_hover(self, hovered: bool) -> None:
        hovered = bool(hovered)
        if self._hovered != hovered:
            self._hovered = hovered
            self._notify()

    def expand(self) -> IslandState:
        if self.state == IslandState.HIDDEN:
            return IslandState.HIDDEN
        self._forced_minimal = False
        if not self._expanded:
            self._expanded = True
            self._notify()
        return self.state

    def collapse(self) -> IslandState:
        """Collapse from EXPANDED (e.g. Esc key) to COMPACT or MINIMAL."""
        if self._expanded or self._forced_minimal:
            self._expanded = False
            self._forced_minimal = False
            self._notify()
        return self.state

    def minimize(self) -> IslandState:
        """Explicitly collapse into minimal satellite-dot mode."""
        self._expanded = False
        self._forced_minimal = True
        self._notify()
        return self.state

    def toggle_expand(self) -> IslandState:
        """Configurable keyboard shortcut action: toggle compact/minimal <-> expanded."""
        if self._expanded:
            return self.collapse()
        return self.expand()

    def promote(self, activity_id: str, expand: bool = False) -> Optional[Activity]:
        """Promote a queued/satellite activity to primary (unless blocked by urgent)."""
        target = self._activities.get(activity_id)
        if target is None:
            return None
        if target.is_urgent:
            self._preempted_id = target.id
        else:
            self._promoted_id = target.id
        self._forced_minimal = False
        if expand:
            self._expanded = True
        self._notify()
        return self.primary

    def cycle_secondary(self) -> Optional[Activity]:
        """Swap primary and secondary activities (e.g., clicking satellite dot)."""
        sec = self.secondary
        if sec is None:
            return self.primary
        return self.promote(sec.id, expand=self._expanded)

    def dismiss(self, activity_id: Optional[str] = None) -> Optional[Activity]:
        """Drag-down / swipe dismiss action.

        If expanded with no activities, collapses. Otherwise dismisses target (default primary)
        and collapses back to compact/minimal.
        """
        target_id = activity_id or (self.primary.id if self.primary else None)
        if target_id is None:
            self.collapse()
            return None
        self._expanded = False
        self._forced_minimal = False
        return self.end(target_id)

    def open_primary_app(self) -> Optional[Activity]:
        """Handle click inside expanded view: invoke open-app callback and collapse."""
        top = self.primary
        if top is not None and self.on_open_app is not None:
            self.on_open_app(top)
        self._expanded = False
        self._notify()
        return top

    def trigger_action(self, action_id: str, activity_id: Optional[str] = None, now: Optional[float] = None) -> bool:
        """Execute a quick action on an activity (default primary)."""
        target = self._activities.get(activity_id) if activity_id else self.primary
        if target is None:
            return False
        if action_id in ("open", "open_folder", "open_log", "open_obs", "open_settings"):
            if self.on_action is not None:
                self.on_action(target, action_id)
            if self.on_open_app is not None:
                self.on_open_app(target)
            self._expanded = False
            self._notify()
            return True
        keep = target.apply_action(action_id, now=now)
        if self.on_action is not None:
            self.on_action(target, action_id)
        if not keep:
            self.end(target.id)
        else:
            self._notify()
        return keep

    def set_fullscreen_game(self, active: bool) -> IslandState:
        """Update fullscreen game state; auto-hides island unless primary is urgent."""
        active = bool(active)
        if self._fullscreen_game != active:
            self._fullscreen_game = active
            if active and self.settings.fullscreen_autohide and (self.primary is None or not self.primary.is_urgent):
                self._expanded = False
            self._notify()
        return self.state

    def needs_timer_tick(self) -> bool:
        """True only when an active countdown/TTL needs periodic ticking (~0 CPU when False)."""
        if self._collapse_deadline is not None:
            return True
        for item in self._activities.values():
            if item.ttl_s is not None:
                return True
            if item.kind == ActivityKind.TIMER and not item.paused:
                return True
        return False

    def next_deadline_seconds(self, now: Optional[float] = None) -> Optional[float]:
        """Return seconds until next scheduled state change, or None when completely idle."""
        stamp = self._clock() if now is None else float(now)
        waits: List[float] = []
        if self._collapse_deadline is not None:
            waits.append(max(0.05, self._collapse_deadline - stamp))
        for item in self._activities.values():
            if item.ttl_s is not None:
                waits.append(max(0.05, (item.created_at + item.ttl_s) - stamp))
            if item.kind == ActivityKind.TIMER and not item.paused:
                waits.append(1.0)
        return min(waits) if waits else None

    def tick(self, now: Optional[float] = None) -> bool:
        """Advance time-dependent expiries and active timers. Returns True if anything changed."""
        stamp = self._clock() if now is None else float(now)
        changed = False

        # 1. TTL expirations.
        expired_ids = [
            item.id
            for item in list(self._activities.values())
            if item.ttl_s is not None and (stamp - item.created_at) >= item.ttl_s
        ]
        for eid in expired_ids:
            self._activities.pop(eid, None)
            self._order.pop(eid, None)
            if self._promoted_id == eid:
                self._promoted_id = None
            if self._preempted_id == eid:
                self._preempted_id = None
            changed = True

        # 2. Auto-collapse notifications (demote/dismiss transient notification after peek).
        if self._collapse_deadline is not None and stamp >= self._collapse_deadline:
            cid = self._collapse_for_id
            self._collapse_deadline = None
            self._collapse_for_id = None
            item = self._activities.get(cid or "")
            if item is not None and item.kind == ActivityKind.NOTIFICATION:
                self._activities.pop(item.id, None)
                self._order.pop(item.id, None)
                if self._promoted_id == item.id:
                    self._promoted_id = None
                if not self._activities:
                    self._expanded = False
                changed = True
            elif self._expanded:
                self._expanded = False
                changed = True

        # 3. Live timer countdown / stopwatch progression when managed locally.
        for item in list(self._activities.values()):
            if item.kind == ActivityKind.TIMER and not item.paused and item.metadata.get("auto_tick", False):
                dt = max(0.0, stamp - item.updated_at)
                if dt >= 0.25:
                    mode = str(item.metadata.get("mode", item.subkind or "countdown"))
                    if mode == "stopwatch":
                        item.metadata["elapsed_s"] = float(item.metadata.get("elapsed_s", 0.0)) + dt
                    else:
                        rem = max(0.0, float(item.metadata.get("remaining_s", 0.0)) - dt)
                        item.metadata["remaining_s"] = rem
                        tot = float(item.metadata.get("total_s", 0.0) or 0.0)
                        if tot > 0:
                            item.progress = max(0.0, min(1.0, 1.0 - rem / tot))
                    item.updated_at = stamp
                    changed = True

        if changed:
            if not self._activities:
                self._expanded = False
            self._notify()
        return changed

    def snapshot(self) -> Dict[str, Any]:
        """Serializable status snapshot for IPC queries and tests."""
        return {
            "ok": True,
            "state": self.state.value,
            "hovered": self._hovered,
            "fullscreen_game": self._fullscreen_game,
            "count": len(self._activities),
            "primary": self.primary.to_dict() if self.primary else None,
            "secondary": self.secondary.to_dict() if self.secondary else None,
            "activities": [a.to_dict() for a in self.activities],
        }

    def _notify(self) -> None:
        if self.on_change is not None:
            self.on_change(self)
