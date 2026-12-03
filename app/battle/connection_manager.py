"""WebSocket ConnectionManager and Origin validation for 1v1 Typing Battle."""

from __future__ import annotations

from urllib.parse import urlparse
from fastapi import WebSocket


def is_valid_ws_origin(
    origin: str | None,
    host_header: str | None,
    base_url: str,
    env: str = "development",
) -> bool:
    """
    Validate the WebSocket Origin header against BASE_URL (and localhost/127.0.0.1
    equivalents in non-production environments).
    """
    parsed_base = urlparse(base_url.strip())
    base_scheme = parsed_base.scheme.lower() or "http"
    base_netloc = parsed_base.netloc.lower()

    if not origin:
        # Non-browser clients (e.g. FastAPI TestClient) may omit Origin on testserver/localhost.
        host_only = (host_header or "").split(":")[0].lower()
        return env != "production" and host_only in ("", "testserver", "localhost", "127.0.0.1")

    parsed_origin = urlparse(origin.strip())
    origin_scheme = parsed_origin.scheme.lower()
    origin_netloc = parsed_origin.netloc.lower()
    if not origin_scheme or not origin_netloc:
        return False

    if origin_scheme == base_scheme and origin_netloc == base_netloc:
        return True

    # Allow matching the request's own Host header when scheme matches BASE_URL (or ws/http).
    if host_header and origin_netloc == host_header.lower():
        if env != "production" or origin_scheme == base_scheme:
            return True

    # In development, treat localhost and 127.0.0.1 on the same port as equivalent.
    if env != "production":
        base_host = (parsed_base.hostname or "").lower()
        orig_host = (parsed_origin.hostname or "").lower()
        if base_host in ("localhost", "127.0.0.1") and orig_host in ("localhost", "127.0.0.1"):
            if parsed_base.port == parsed_origin.port and origin_scheme == base_scheme:
                return True

    return False


class ConnectionManager:
    """Tracks active WebSocket connections per battle room (one active room per connection)."""

    def __init__(self) -> None:
        self._rooms: dict[str, dict[str, WebSocket]] = {}
        self._ws_index: dict[int, tuple[str, str]] = {}

    def has_active_room(self, websocket: WebSocket) -> bool:
        """Return True if this WebSocket connection is already bound to a room."""
        return id(websocket) in self._ws_index

    def get_binding(self, websocket: WebSocket) -> tuple[str, str] | None:
        """Return (room_code, slot_id) for this WebSocket if registered."""
        return self._ws_index.get(id(websocket))

    def register(self, room_code: str, slot_id: str, websocket: WebSocket) -> None:
        """Bind a WebSocket connection to a room slot (replacing any stale socket in that slot)."""
        ws_id = id(websocket)
        if ws_id in self._ws_index:
            raise ValueError("Connection is already in an active room.")
        room_conns = self._rooms.setdefault(room_code, {})
        room_conns[slot_id] = websocket
        self._ws_index[ws_id] = (room_code, slot_id)

    def unregister(self, websocket: WebSocket) -> tuple[str, str] | None:
        """Remove a WebSocket connection and return its previous (room_code, slot_id)."""
        ws_id = id(websocket)
        binding = self._ws_index.pop(ws_id, None)
        if binding is None:
            return None
        room_code, slot_id = binding
        room_conns = self._rooms.get(room_code)
        if room_conns and room_conns.get(slot_id) is websocket:
            room_conns.pop(slot_id, None)
            if not room_conns:
                self._rooms.pop(room_code, None)
        return binding

    async def send_to_slot(self, room_code: str, slot_id: str, payload: dict) -> bool:
        """Send a JSON payload to a specific player slot. Returns True on success."""
        ws = self._rooms.get(room_code, {}).get(slot_id)
        if ws is None:
            return False
        try:
            await ws.send_json(payload)
            return True
        except Exception:
            return False

    async def broadcast_room(self, room_code: str, payload: dict) -> None:
        """Broadcast a JSON payload to all connected sockets in a room."""
        room_conns = dict(self._rooms.get(room_code, {}))
        for slot_id, ws in room_conns.items():
            try:
                await ws.send_json(payload)
            except Exception:
                pass
