"""Executes planned browser steps with safety approval gates and UI streaming."""

from typing import Any, Dict

from app.browser.browser_tools import is_sensitive_step
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.executor.action_dispatcher import dispatch_browser_action
from app.executor.approval_manager import approval_manager


async def execute_step(
    user_id: int,
    task_id: int,
    step: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute one step, pausing for user approval only when configured."""
    settings = get_settings()
    await ws_manager.send_to_ui(
        user_id,
        {
            "type": "step_started",
            "task_id": task_id,
            "step": step,
        },
    )

    if settings.REQUIRE_APPROVAL_FOR_SENSITIVE and is_sensitive_step(step):
        decision = await approval_manager.request_approval(
            user_id=user_id,
            task_id=task_id,
            step=step,
        )
        if not decision.get("approved"):
            return {
                "success": False,
                "rejected_by_user": True,
                "error": decision.get("note") or "Action rejected by user.",
            }

    result = await dispatch_browser_action(user_id=user_id, step=step)

    await ws_manager.send_to_ui(
        user_id,
        {
            "type": "step_finished",
            "task_id": task_id,
            "step": step,
            "result": {k: v for k, v in result.items() if k != "screenshot"},
        },
    )
    return result
