"""Authenticated WebSocket gateway for the Chrome Extension."""

import json

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from app.browser.tab_manager import tab_manager
from app.core.security import decode_access_token
from app.core.websocket_manager import ws_manager
from app.utils.logger import get_logger

logger = get_logger(__name__)
router = APIRouter(prefix="/api/extension", tags=["Chrome Extension"])


@router.websocket("/ws")
async def extension_websocket(
    websocket: WebSocket,
    token: str = Query(...),
) -> None:
    """Maintain a per-user WebSocket channel between FastAPI and Chrome Extension."""
    try:
        claims = decode_access_token(token)
        user_id = int(claims["sub"])
    except Exception:
        await websocket.close(code=1008)
        return

    await ws_manager.connect_extension(user_id=user_id, websocket=websocket)
    try:
        while True:
            raw_message = await websocket.receive_text()
            data = json.loads(raw_message)

            # Handle responses to pending backend-initiated commands
            request_id = data.get("request_id")
            if request_id and ws_manager.resolve_extension_response(request_id, data):
                continue

            # Handle unsolicited events pushed by extension
            event_type = data.get("type")
            if event_type == "extension_hello":
                await ws_manager.set_extension_meta(
                    user_id=user_id,
                    version=data.get("version"),
                    capabilities=data.get("capabilities") or [],
                )
            elif event_type == "ping":
                await websocket.send_text(json.dumps({"type": "pong"}))
            elif event_type == "tabs_snapshot" and isinstance(data.get("tabs"), list):
                tabs = tab_manager.update_tabs(user_id, data["tabs"])
                await ws_manager.send_to_ui(
                    user_id,
                    {
                        "type": "tabs_updated",
                        "tabs": [t.model_dump() for t in tabs],
                        "active_tab_id": tab_manager.get_active_tab_id(user_id),
                    },
                )
            elif event_type == "browser_preview" and data.get("screenshot"):
                await ws_manager.send_to_ui(user_id, data)
    except WebSocketDisconnect:
        if await ws_manager.disconnect_extension(user_id, websocket=websocket):
            tab_manager.clear_user(user_id)
    except Exception as exc:
        logger.exception("Extension WebSocket error for user_id=%s: %s", user_id, exc)
        if await ws_manager.disconnect_extension(user_id, websocket=websocket):
            tab_manager.clear_user(user_id)
