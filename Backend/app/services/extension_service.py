"""Service layer for communicating with the user's Chrome Extension."""

import uuid
from typing import Any, Dict, List, Optional

from app.browser.tab_manager import tab_manager
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.schemas.browser_schema import TabInfo
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ExtensionService:
    """Coordinates commands and tab state with the connected Chrome Extension."""

    async def get_status(self, user_id: int) -> Dict[str, Any]:
        """Return extension connection state, version metadata, and known tabs."""
        connected = ws_manager.is_extension_connected(user_id)
        tabs = tab_manager.get_tabs(user_id) if connected else []
        return {
            "connected": connected,
            "tabs": tabs,
            "active_tab_id": tab_manager.get_active_tab_id(user_id) if connected else None,
            "extension_version": ws_manager.get_extension_version(user_id) if connected else None,
            "extension_outdated": ws_manager.is_extension_outdated(user_id) if connected else False,
        }

    async def refresh_tabs(self, user_id: int) -> List[TabInfo]:
        """Ask the Chrome Extension for its current list of permitted tabs."""
        result = await self.send_command(user_id, action="list_tabs", params={})
        raw_tabs = result.get("tabs", [])
        tabs = tab_manager.update_tabs(user_id, raw_tabs)
        await ws_manager.send_to_ui(
            user_id,
            {
                "type": "tabs_updated",
                "tabs": [tab.model_dump() for tab in tabs],
                "active_tab_id": tab_manager.get_active_tab_id(user_id),
            },
        )
        return tabs

    async def send_command(
        self,
        user_id: int,
        action: str,
        params: Optional[Dict[str, Any]] = None,
        tab_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Dispatch a browser command over WebSocket and return the extension response."""
        settings = get_settings()
        request_id = str(uuid.uuid4())
        # Don't bind a stale tab_id for global tab discovery or new tab creation
        if action in {"list_tabs", "open_tab"}:
            target_tab_id = None
        else:
            target_tab_id = tab_id or tab_manager.get_active_tab_id(user_id)

        command = {
            "action": action,
            "tab_id": target_tab_id,
            "params": params or {},
        }
        logger.info(
            "Dispatching extension command user_id=%s request_id=%s action=%s tab_id=%s",
            user_id,
            request_id,
            action,
            target_tab_id,
        )
        result = await ws_manager.send_extension_command(
            user_id=user_id,
            request_id=request_id,
            command=command,
            timeout=float(settings.ACTION_TIMEOUT_SECONDS),
        )

        # Update cached tabs or active tab if returned by the extension
        if "tabs" in result and isinstance(result["tabs"], list):
            tab_manager.update_tabs(user_id, result["tabs"])
        if "active_tab_id" in result and result["active_tab_id"] is not None:
            tab_manager.set_active_tab(user_id, int(result["active_tab_id"]))

        # Stream screenshot preview to the React workspace when available
        if result.get("screenshot"):
            await ws_manager.send_to_ui(
                user_id,
                {
                    "type": "browser_preview",
                    "screenshot": result["screenshot"],
                    "url": result.get("url", ""),
                    "title": result.get("title", ""),
                },
            )
        return result


extension_service = ExtensionService()
