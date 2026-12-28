"""Bounded recovery strategies when a browser step fails."""

from typing import Any, Dict

from app.core.config import get_settings


def decide_recovery(
    step: Dict[str, Any],
    evaluation: Dict[str, Any],
    retry_count: int,
) -> Dict[str, Any]:
    """Decide whether to retry safely, inspect the DOM again, or stop and ask the user."""
    settings = get_settings()
    if evaluation.get("status") == "aborted":
        return {
            "action": "stop",
            "reason": evaluation.get("reason", "Action aborted by user."),
        }

    if retry_count < settings.MAX_STEP_RETRIES:
        # On click/type failure, refresh DOM first or retry the same step
        return {
            "action": "retry",
            "next_step": step,
            "reason": f"Retrying step ({retry_count + 1}/{settings.MAX_STEP_RETRIES}) after: {evaluation.get('reason')}",
        }

    return {
        "action": "ask_user",
        "reason": (
            f"Step '{step.get('description', step.get('action'))}' failed after "
            f"{settings.MAX_STEP_RETRIES} retries: {evaluation.get('reason')}"
        ),
    }
