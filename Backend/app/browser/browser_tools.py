"""Action catalog and schema helpers for supported Chrome Extension commands."""

from typing import Any, Dict, Set

# Actions that require explicit user confirmation before execution
SENSITIVE_ACTIONS: Set[str] = {
    "send_message",
    "submit_form",
    "delete_item",
    "purchase",
}

# Supported primitive browser actions understood by Chrome-Extension/background.js
SUPPORTED_ACTIONS: Set[str] = {
    "list_tabs",
    "open_tab",
    "switch_tab",
    "navigate",
    "inspect_dom",
    "click",
    "type",
    "press_key",
    "scroll",
    "wait",
    "capture_screenshot",
}


def is_sensitive_step(step: Dict[str, Any]) -> bool:
    """Determine if a planned step requires explicit user approval."""
    if step.get("requires_approval"):
        return True
    action = str(step.get("action", "")).lower()
    if action in SENSITIVE_ACTIONS:
        return True

    # Also guard pressing Enter inside messaging/form contexts when flagged
    description = str(step.get("description", "")).lower()
    sensitive_keywords = ("send message", "submit", "delete", "checkout", "pay ", "purchase")
    return any(keyword in description for keyword in sensitive_keywords)
