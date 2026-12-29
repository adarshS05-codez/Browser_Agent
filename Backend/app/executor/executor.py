"""Executes planned browser steps with safety approval gates, pause/stop checks, and UI streaming."""

from typing import Any, Dict

from app.browser.browser_tools import is_sensitive_step
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.executor.action_dispatcher import dispatch_browser_action
from app.executor.approval_manager import approval_manager
from app.services.task_control import active_task_controller


async def execute_step(
    user_id: int,
    task_id: int,
    step: Dict[str, Any],
) -> Dict[str, Any]:
    """Execute one step, honoring pause/stop signals and user approval gates."""
    await active_task_controller.wait_if_paused(task_id)
    if active_task_controller.is_stopped(task_id):
        return {
            "success": False,
            "rejected_by_user": True,
            "error": "Task stopped by user.",
        }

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
            err_msg = decision.get("note") or "Action rejected by user."
            await ws_manager.send_to_ui(
                user_id,
                {
                    "type": "step_finished",
                    "task_id": task_id,
                    "step": step,
                    "result": {"success": False, "error": err_msg},
                },
            )
            return {
                "success": False,
                "rejected_by_user": True,
                "error": err_msg,
            }

    if active_task_controller.is_stopped(task_id):
        return {
            "success": False,
            "rejected_by_user": True,
            "error": "Task stopped by user.",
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
