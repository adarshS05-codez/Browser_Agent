"""Evaluates whether an executed browser step succeeded."""

from typing import Any, Dict


def evaluate_step_result(
    step: Dict[str, Any],
    result: Dict[str, Any],
) -> Dict[str, Any]:
    """Verify action outcome and classify whether recovery or continuation is needed."""
    if result.get("rejected_by_user"):
        return {
            "status": "aborted",
            "reason": result.get("error", "User declined the action."),
        }

    if result.get("success") is True:
        return {
            "status": "success",
            "reason": "Step completed successfully.",
        }

    return {
        "status": "incomplete",
        "reason": result.get("error")
        or f"Action '{step.get('action')}' did not report success.",
    }
