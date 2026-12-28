"""Dispatches validated browser actions to the Chrome Extension."""

from typing import Any, Dict

from app.browser.browser_tools import SUPPORTED_ACTIONS
from app.services.extension_service import extension_service


async def dispatch_browser_action(
    user_id: int,
    step: Dict[str, Any],
) -> Dict[str, Any]:
    """Validate and send a single planned browser step to the extension."""
    action = str(step.get("action", "")).strip()
    if action not in SUPPORTED_ACTIONS:
        return {
            "success": False,
            "error": f"Unsupported browser action '{action}'.",
        }

    params = dict(step.get("params") or {})
    tab_id = step.get("tab_id")

    try:
        result = await extension_service.send_command(
            user_id=user_id,
            action=action,
            params=params,
            tab_id=tab_id,
        )
        return result
    except Exception as exc:
        return {
            "success": False,
            "error": str(exc),
        }
