"""Real now-playing producer: MPRIS players (VLC etc.) via playerctl.

Polls `playerctl -a metadata` once a second from the Island window's
GLib loop and feeds the activity API, so a real song drives the pill:
compact title + waveform, expanded title/artist/progress/controls.
Graceful when playerctl or any player is absent (poll is a no-op).
Pure parsing/payload helpers are headless-testable; the runner is
injectable for tests.
"""
import shutil
import subprocess
from typing import Any, Callable, Dict, List, Optional

# Tab-separated so titles with spaces/punctuation survive parsing.
METADATA_FORMAT = (
    "{{playerName}}\t{{status}}\t{{title}}\t{{artist}}\t{{album}}"
    "\t{{mpris:length}}\t{{xesam:url}}"
)

_CONTROL_COMMANDS = {
    "play_pause": "play-pause",
    "next": "next",
    "prev": "previous",
    "previous": "previous",
    "play": "play",
    "pause": "pause",
    "stop": "stop",
}


def parse_metadata(text: str) -> List[Dict[str, Any]]:
    """Parse `playerctl -a metadata --format METADATA_FORMAT` output."""
    players: List[Dict[str, Any]] = []
    for line in (text or "").splitlines():
        parts = line.split("\t")
        if len(parts) < 3 or not parts[0].strip():
            continue
        parts += [""] * (7 - len(parts))
        name, status, title, artist, album, length_raw, url = [p.strip() for p in parts[:7]]
        try:
            length_us = float(length_raw) if length_raw else 0.0
        except ValueError:
            length_us = 0.0
        players.append({
            "player": name,
            "status": status or "Stopped",
            "title": title,
            "artist": artist,
            "album": album,
            # mpris:length is microseconds.
            "duration_s": length_us / 1_000_000.0 if length_us > 0 else 0.0,
            "url": url,
        })
    return players


def activity_payload(player: Dict[str, Any], position_s: float = 0.0) -> Dict[str, Any]:
    """Island activity payload for one MPRIS player snapshot."""
    duration = float(player.get("duration_s") or 0.0)
    position = max(0.0, float(position_s or 0.0))
    playing = str(player.get("status", "")).lower() == "playing"
    title = player.get("title") or "Unknown track"
    subtitle = player.get("artist") or player.get("album") or player.get("player") or ""
    return {
        "id": f"mpris-{player.get('player', 'player')}",
        "kind": "music",
        "title": title,
        "subtitle": subtitle,
        "progress": (min(1.0, position / duration) if duration > 0 else 0.0),
        "paused": not playing,
        "metadata": {
            "playing": playing,
            "artist": player.get("artist", ""),
            "album": player.get("album", ""),
            "position_s": position,
            "elapsed_s": position,
            "duration_s": duration,
            "source": "mpris",
            "player": player.get("player", ""),
            "url": player.get("url", ""),
        },
    }


def _default_runner(argv: List[str]) -> str:
    try:
        out = subprocess.run(argv, capture_output=True, text=True, timeout=2.0)
    except (OSError, subprocess.SubprocessError):
        return ""
    return out.stdout if out.returncode == 0 else ""


class MprisProducer:
    """Poll MPRIS players and keep Island music activities in sync."""

    def __init__(
        self,
        controller: Any,
        runner: Optional[Callable[[List[str]], str]] = None,
        playerctl: str = "playerctl",
    ) -> None:
        self.controller = controller
        self.runner = runner or _default_runner
        self.playerctl = playerctl
        self._seen_ids: set = set()

    @property
    def available(self) -> bool:
        return shutil.which(self.playerctl) is not None

    def _position_s(self, player: str) -> float:
        raw = self.runner([self.playerctl, "-p", player, "position"]).strip()
        try:
            return max(0.0, float(raw))
        except ValueError:
            return 0.0

    def poll(self) -> bool:
        """One sync pass. Returns True if any activity changed."""
        text = self.runner(
            [self.playerctl, "-a", "metadata", "--format", METADATA_FORMAT]
        )
        current_ids = set()
        changed = False
        for player in parse_metadata(text):
            status = str(player["status"]).lower()
            if status == "stopped" and not player["title"]:
                continue
            payload = activity_payload(player, self._position_s(player["player"]))
            current_ids.add(payload["id"])
            existing = next(
                (a for a in self.controller.activities if a.id == payload["id"]), None
            )
            if existing is None:
                self.controller.post(payload)
                changed = True
            else:
                old = existing.to_dict()
                self.controller.update(payload["id"], payload)
                if old.get("title") != payload["title"] or abs(
                    float(old.get("progress") or 0.0) - payload["progress"]
                ) > 0.001 or bool(old.get("paused")) != payload["paused"]:
                    changed = True
        for stale_id in self._seen_ids - current_ids:
            self.controller.end(stale_id)
            changed = True
        self._seen_ids = current_ids
        return changed

    def control(self, activity_id: str, action_id: str) -> bool:
        """Forward an Island control (play_pause/next/prev) to the player."""
        command = _CONTROL_COMMANDS.get(action_id)
        if command is None or not activity_id.startswith("mpris-"):
            return False
        player = activity_id[len("mpris-"):]
        self.runner([self.playerctl, "-p", player, command])
        return True
