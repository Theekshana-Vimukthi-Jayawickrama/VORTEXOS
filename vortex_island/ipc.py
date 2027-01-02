"""Local JSON event API for Vortex Island (Unix domain socket + runtime snapshot).

Apps post, update, and end live activities via newline-delimited JSON messages
over a non-blocking AF_UNIX socket in the user's runtime directory. No polling
threads are used: idle CPU is 0%.
"""
import errno
import json
import os
from pathlib import Path
import selectors
import socket
import tempfile
from typing import Any, Callable, Dict, List, Optional

from .state import IslandController


def runtime_dir() -> Path:
    """Return a user-private runtime directory for Vortex Island IPC."""
    override = os.environ.get("VORTEX_ISLAND_RUNTIME_DIR")
    if override:
        base = Path(override)
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        return base
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg:
        candidate = Path(xdg) / "vortex-island"
        try:
            candidate.mkdir(mode=0o700, parents=True, exist_ok=True)
            return candidate
        except OSError:
            pass
    uid = os.getuid() if hasattr(os, "getuid") else 0
    fallback = Path(tempfile.gettempdir()) / f"vortex-island-{uid}"
    fallback.mkdir(mode=0o700, parents=True, exist_ok=True)
    return fallback


def runtime_socket_path(custom_path: Optional[os.PathLike] = None) -> Path:
    if custom_path is not None:
        return Path(custom_path)
    env_sock = os.environ.get("VORTEX_ISLAND_SOCKET")
    if env_sock:
        return Path(env_sock)
    return runtime_dir() / "island.sock"


def runtime_state_path(socket_path: Optional[os.PathLike] = None) -> Path:
    sock = runtime_socket_path(socket_path)
    return sock.with_suffix(".state.json")


def handle_message(
    controller: IslandController,
    message: Dict[str, Any],
    on_quit: Optional[Callable[[], None]] = None,
) -> Dict[str, Any]:
    """Dispatch a single decoded JSON command against an IslandController."""
    if not isinstance(message, dict):
        return {"ok": False, "error": "Message must be a JSON object"}
    op = str(message.get("op") or message.get("cmd") or "").strip().lower()

    if op in ("ping", "status", "get"):
        return controller.snapshot()

    if op == "post":
        payload = message.get("activity") if isinstance(message.get("activity"), dict) else {
            k: v for k, v in message.items() if k not in ("op", "cmd")
        }
        activity = controller.post(payload)
        return {"ok": True, "state": controller.state.value, "activity": activity.to_dict()}

    if op == "update":
        act_id = str(message.get("id") or "")
        if not act_id:
            return {"ok": False, "error": "Missing activity id"}
        changes = message.get("changes") if isinstance(message.get("changes"), dict) else {
            k: v for k, v in message.items() if k not in ("op", "cmd", "id")
        }
        updated = controller.update(act_id, changes)
        if updated is None:
            return {"ok": False, "error": f"Unknown activity: {act_id}"}
        return {"ok": True, "state": controller.state.value, "activity": updated.to_dict()}

    if op in ("end", "remove"):
        act_id = str(message.get("id") or "")
        removed = controller.end(act_id)
        return {"ok": removed is not None, "state": controller.state.value, "id": act_id}

    if op == "clear":
        controller.clear()
        return {"ok": True, "state": controller.state.value}

    if op == "action":
        action_id = str(message.get("action") or "")
        act_id = message.get("id")
        kept = controller.trigger_action(action_id, str(act_id) if act_id else None)
        return {"ok": True, "kept": kept, "state": controller.state.value}

    if op == "promote":
        act_id = str(message.get("id") or "")
        expand = bool(message.get("expand", False))
        top = controller.promote(act_id, expand=expand)
        return {"ok": top is not None, "state": controller.state.value}

    if op == "state":
        action = str(message.get("action") or "toggle").strip().lower()
        if action == "toggle":
            controller.toggle_expand()
        elif action == "expand":
            controller.expand()
        elif action == "collapse":
            controller.collapse()
        elif action == "minimal":
            controller.minimize()
        elif action == "dismiss":
            controller.dismiss(message.get("id"))
        else:
            return {"ok": False, "error": f"Unknown state action: {action}"}
        return {"ok": True, "state": controller.state.value}

    if op == "fullscreen":
        controller.set_fullscreen_game(bool(message.get("active", False)))
        return {"ok": True, "state": controller.state.value}

    if op in ("quit", "stop"):
        if on_quit is not None:
            on_quit()
        return {"ok": True, "stopping": True}

    return {"ok": False, "error": f"Unknown op: {op!r}"}


class IslandServer:
    """Non-blocking Unix domain socket JSON server.

    Can be driven either by GLib.io_add_watch(server.fileno(), ...) inside GTK4
    or by server.poll_once() in headless unit tests (zero background threads).
    """

    def __init__(
        self,
        controller: IslandController,
        socket_path: Optional[os.PathLike] = None,
        on_quit: Optional[Callable[[], None]] = None,
        write_state_file: bool = True,
    ) -> None:
        self.controller = controller
        self.socket_path = runtime_socket_path(socket_path)
        self.state_path = runtime_state_path(self.socket_path)
        self.on_quit = on_quit
        self.write_state_file = write_state_file
        self._sock: Optional[socket.socket] = None
        self._selector: Optional[selectors.BaseSelector] = None
        self._buffers: Dict[socket.socket, bytes] = {}

    def start(self) -> Path:
        if not hasattr(socket, "AF_UNIX"):
            raise RuntimeError("AF_UNIX sockets require POSIX/Linux (run inside WSL Debian or VORTEXOS)")
        self.socket_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if self.socket_path.exists():
            # Probe whether an existing instance is alive before unlinking stale socket.
            if self._is_live_socket(self.socket_path):
                raise OSError(errno.EADDRINUSE, f"Vortex Island already listening at {self.socket_path}")
            try:
                self.socket_path.unlink()
            except OSError:
                pass

        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.setblocking(False)
        sock.bind(str(self.socket_path))
        try:
            os.chmod(self.socket_path, 0o600)
        except OSError:
            pass
        sock.listen(16)
        self._sock = sock
        sel = selectors.DefaultSelector()
        sel.register(sock, selectors.EVENT_READ, data="accept")
        self._selector = sel
        self.sync_state_file()
        return self.socket_path

    @staticmethod
    def _is_live_socket(path: Path) -> bool:
        probe = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        probe.settimeout(0.25)
        try:
            probe.connect(str(path))
            probe.sendall(b'{"op":"ping"}\n')
            reply = probe.recv(4096)
            return b'"ok"' in reply
        except OSError:
            return False
        finally:
            try:
                probe.close()
            except OSError:
                pass

    def fileno(self) -> int:
        if self._sock is None:
            raise RuntimeError("Server not started")
        return self._sock.fileno()

    def sync_state_file(self) -> None:
        if not self.write_state_file:
            return
        try:
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.controller.snapshot(), indent=1), encoding="utf-8")
            os.replace(tmp, self.state_path)
        except OSError:
            pass

    def accept_pending(self) -> int:
        """Accept and service pending client connections without blocking."""
        if self._sock is None:
            return 0
        handled = 0
        while True:
            try:
                conn, _ = self._sock.accept()
            except BlockingIOError:
                break
            except OSError:
                break
            conn.settimeout(0.2)
            handled += self._service_client_sync(conn)
        if handled:
            self.sync_state_file()
        return handled

    def poll_once(self, timeout: float = 0.0) -> int:
        """Service ready socket events via selector (ideal for headless tests)."""
        if self._selector is None:
            return 0
        events = self._selector.select(timeout=timeout)
        count = 0
        for key, _mask in events:
            if key.data == "accept":
                count += self.accept_pending()
        return count

    def _service_client_sync(self, conn: socket.socket) -> int:
        count = 0
        data = b""
        try:
            while len(data) < 65536:
                chunk = conn.recv(8192)
                if not chunk:
                    break
                data += chunk
                if b"\n" in chunk:
                    break
            responses: List[bytes] = []
            for raw_line in data.splitlines():
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line.decode("utf-8", errors="replace"))
                    reply = handle_message(self.controller, msg, on_quit=self.on_quit)
                except ValueError as exc:
                    reply = {"ok": False, "error": f"Invalid JSON: {exc}"}
                responses.append(json.dumps(reply).encode("utf-8") + b"\n")
                count += 1
            if responses:
                conn.sendall(b"".join(responses))
        except OSError:
            pass
        finally:
            try:
                conn.close()
            except OSError:
                pass
        return count

    def close(self) -> None:
        if self._selector is not None:
            try:
                self._selector.close()
            except OSError:
                pass
            self._selector = None
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        for path in (self.socket_path, self.state_path):
            try:
                path.unlink(missing_ok=True)
            except OSError:
                pass


class IslandClient:
    """Thin JSON event client for posting live activities to Vortex Island."""

    def __init__(self, socket_path: Optional[os.PathLike] = None, timeout: float = 1.0) -> None:
        self.socket_path = runtime_socket_path(socket_path)
        self.timeout = timeout

    def send(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        raw = (json.dumps(payload) + "\n").encode("utf-8")
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        try:
            sock.connect(str(self.socket_path))
            sock.sendall(raw)
            buf = b""
            while b"\n" not in buf and len(buf) < 65536:
                chunk = sock.recv(8192)
                if not chunk:
                    break
                buf += chunk
        finally:
            sock.close()
        line = buf.splitlines()[0] if buf else b"{}"
        return json.loads(line.decode("utf-8", errors="replace"))

    def ping(self) -> Dict[str, Any]:
        return self.send({"op": "ping"})

    def status(self) -> Dict[str, Any]:
        return self.send({"op": "status"})

    def post(self, activity: Dict[str, Any]) -> Dict[str, Any]:
        return self.send({"op": "post", "activity": activity})

    def update(self, activity_id: str, **changes: Any) -> Dict[str, Any]:
        return self.send({"op": "update", "id": activity_id, "changes": changes})

    def end(self, activity_id: str) -> Dict[str, Any]:
        return self.send({"op": "end", "id": activity_id})

    def toggle(self) -> Dict[str, Any]:
        return self.send({"op": "state", "action": "toggle"})

    def collapse(self) -> Dict[str, Any]:
        return self.send({"op": "state", "action": "collapse"})


def send_event(payload: Dict[str, Any], socket_path: Optional[os.PathLike] = None) -> Dict[str, Any]:
    return IslandClient(socket_path=socket_path).send(payload)


def post_activity(activity: Dict[str, Any], socket_path: Optional[os.PathLike] = None) -> Dict[str, Any]:
    return IslandClient(socket_path=socket_path).post(activity)


def update_activity(activity_id: str, socket_path: Optional[os.PathLike] = None, **changes: Any) -> Dict[str, Any]:
    return IslandClient(socket_path=socket_path).update(activity_id, **changes)


def end_activity(activity_id: str, socket_path: Optional[os.PathLike] = None) -> Dict[str, Any]:
    return IslandClient(socket_path=socket_path).end(activity_id)
