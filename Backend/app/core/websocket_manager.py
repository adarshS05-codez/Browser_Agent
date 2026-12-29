"""WebSocket connection manager for React UI clients and Chrome Extensions."""

import asyncio
import json
from typing import Any, Dict, List, Optional

from fastapi import WebSocket

from app.utils.logger import get_logger

logger = get_logger(__name__)


REQUIRED_EXTENSION_CAPABILITIES = {
    "debugger",
    "verify_editor_text",
    "monaco_multi_strategy",
    "debug_telemetry",
    "side_panel",
    "extract_data",
}


class WebSocketManager:
    """Tracks per-user UI and Chrome Extension WebSocket connections."""

    def __init__(self) -> None:
        # UI sockets: user_id -> list of active WebSocket connections
        self._ui_connections: Dict[int, List[WebSocket]] = {}
        # Extension socket: user_id -> single active WebSocket connection
        self._extension_connections: Dict[int, WebSocket] = {}
        # Extension handshake metadata: user_id -> {"version": str, "capabilities": set[str]}
        self._extension_meta: Dict[int, Dict[str, Any]] = {}
        # Pending request-response futures for extension commands: request_id -> (user_id, Future)
        self._pending_requests: Dict[str, tuple[int, asyncio.Future]] = {}

    async def connect_ui(self, user_id: int, websocket: WebSocket) -> None:
        """Accept and register a frontend UI WebSocket connection."""
        await websocket.accept()
        self._ui_connections.setdefault(user_id, []).append(websocket)
        logger.info("UI WebSocket connected for user_id=%s", user_id)

    def disconnect_ui(self, user_id: int, websocket: WebSocket) -> None:
        """Remove a closed frontend UI WebSocket connection."""
        connections = self._ui_connections.get(user_id, [])
        if websocket in connections:
            connections.remove(websocket)
        if not connections and user_id in self._ui_connections:
            del self._ui_connections[user_id]
        logger.info("UI WebSocket disconnected for user_id=%s", user_id)

    async def connect_extension(self, user_id: int, websocket: WebSocket) -> None:
        """Accept and register a Chrome Extension WebSocket connection."""
        await websocket.accept()
        previous = self._extension_connections.get(user_id)
        self._extension_connections[user_id] = websocket
        # Reset metadata until the newly connected socket sends extension_hello
        self._extension_meta[user_id] = {"version": None, "capabilities": set()}
        if previous is not None and previous is not websocket:
            try:
                await previous.close(code=1000)
            except Exception:
                pass
        logger.info("Chrome Extension connected for user_id=%s", user_id)
        await self.send_to_ui(
            user_id,
            {
                "type": "extension_status",
                "connected": True,
                "extension_version": None,
                "extension_outdated": True,
            },
        )

    async def set_extension_meta(
        self, user_id: int, version: Optional[str], capabilities: List[str]
    ) -> None:
        """Record handshake version and capabilities reported by the extension."""
        cap_set = {str(c) for c in capabilities}
        self._extension_meta[user_id] = {
            "version": str(version) if version else None,
            "capabilities": cap_set,
        }
        outdated = self.is_extension_outdated(user_id)
        logger.info(
            "Chrome Extension hello user_id=%s version=%s outdated=%s capabilities=%s",
            user_id,
            version,
            outdated,
            sorted(cap_set),
        )
        await self.send_to_ui(
            user_id,
            {
                "type": "extension_status",
                "connected": True,
                "extension_version": version,
                "extension_outdated": outdated,
            },
        )

    def get_extension_version(self, user_id: int) -> Optional[str]:
        """Return the connected extension's reported version, or None if legacy."""
        return self._extension_meta.get(user_id, {}).get("version")

    def is_extension_outdated(self, user_id: int) -> bool:
        """Return True when the connected extension is missing required capabilities."""
        meta = self._extension_meta.get(user_id)
        if not meta:
            return True
        caps = meta.get("capabilities", set())
        return not REQUIRED_EXTENSION_CAPABILITIES.issubset(caps)

    async def disconnect_extension(
        self, user_id: int, websocket: Optional[WebSocket] = None
    ) -> bool:
        """Remove a Chrome Extension connection only if it is still the active socket.

        Returns True when the active connection was actually removed (so callers
        avoid clearing tab state belonging to a newer reconnected socket).
        """
        current = self._extension_connections.get(user_id)
        if websocket is not None and current is not websocket:
            logger.info(
                "Ignoring stale Chrome Extension disconnect for user_id=%s", user_id
            )
            return False

        self._extension_connections.pop(user_id, None)
        self._extension_meta.pop(user_id, None)
        # Fail any in-flight commands for this user immediately instead of waiting for timeout
        for req_id, (req_user_id, future) in list(self._pending_requests.items()):
            if req_user_id == user_id and not future.done():
                future.set_exception(ConnectionError("Chrome Extension disconnected."))
                self._pending_requests.pop(req_id, None)

        logger.info("Chrome Extension disconnected for user_id=%s", user_id)
        await self.send_to_ui(
            user_id,
            {
                "type": "extension_status",
                "connected": False,
                "extension_version": None,
                "extension_outdated": False,
            },
        )
        return True

    def is_extension_connected(self, user_id: int) -> bool:
        """Return True if the user's Chrome Extension is currently connected."""
        return user_id in self._extension_connections

    async def send_to_ui(self, user_id: int, payload: Dict[str, Any]) -> None:
        """Broadcast a JSON event to all active UI tabs for a user."""
        connections = list(self._ui_connections.get(user_id, []))
        if not connections:
            return

        message = json.dumps(payload, default=str)
        stale: List[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_text(message)
            except Exception:
                stale.append(ws)

        for ws in stale:
            self.disconnect_ui(user_id, ws)

    async def send_extension_command(
        self,
        user_id: int,
        request_id: str,
        command: Dict[str, Any],
        timeout: float = 20.0,
    ) -> Dict[str, Any]:
        """Send a command to the user's Chrome Extension and await its response."""
        ws = self._extension_connections.get(user_id)
        if not ws:
            raise ConnectionError("Chrome Extension is not connected.")

        loop = asyncio.get_running_loop()
        future: asyncio.Future = loop.create_future()
        self._pending_requests[request_id] = (user_id, future)

        envelope = {"request_id": request_id, **command}
        try:
            await ws.send_text(json.dumps(envelope, default=str))
            return await asyncio.wait_for(future, timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise TimeoutError(
                f"Extension command '{command.get('action')}' (request_id={request_id}) timed out after {timeout}s."
            ) from exc
        finally:
            self._pending_requests.pop(request_id, None)

    def resolve_extension_response(
        self, request_id: str, result: Dict[str, Any]
    ) -> bool:
        """Resolve a pending extension command future when a response arrives."""
        entry = self._pending_requests.get(request_id)
        if entry:
            _user_id, future = entry
            if not future.done():
                future.set_result(result)
                return True
        return False

    def get_pending_request_ids(self) -> List[str]:
        """Return active request IDs (useful for diagnostics)."""
        return list(self._pending_requests.keys())


ws_manager = WebSocketManager()
