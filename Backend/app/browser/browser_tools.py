"""Action catalog and schema helpers for supported Chrome Extension commands."""

from typing import Any, Dict, Set

# Actions that NEVER require user confirmation (safe read/navigation/drafting/export)
SAFE_ACTIONS: Set[str] = {
    "list_tabs",
    "open_tab",
    "switch_tab",
    "navigate",
    "inspect_dom",
    "extract_data",
    "scroll",
    "wait",
    "hide_cursor",
    "capture_screenshot",
    "type",
}

# Actions that ALWAYS require explicit user approval when named directly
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
    "extract_data",
    "click",
    "type",
    "press_key",
    "scroll",
    "wait",
    "hide_cursor",
    "capture_screenshot",
}


def is_sensitive_step(step: Dict[str, Any]) -> bool:
    """Risk-based approval check: only irreversible/consequential actions require approval.

    Safe actions (search, read, summarize, draft, fill forms, open/switch tabs,
    scroll, generate PDF/Excel) never prompt. Only sending emails/messages,
    deleting items, submitting forms/solutions, or payments/purchases prompt.
    """
    action = str(step.get("action", "")).lower().strip()
    if action in SAFE_ACTIONS:
        return False

    if action in SENSITIVE_ACTIONS:
        return True

    params = step.get("params") or {}
    target_text = " ".join(
        [
            str(step.get("description", "")),
            str(params.get("text", "")),
            str(params.get("selector", "")),
        ]
    ).lower()

    # Never block search, filter, compose, or drafting actions
    if any(
        safe_kw in target_text
        for safe_kw in ("compose", "draft", "search", "filter", "lookup", "find ")
    ):
        return False

    high_risk_keywords = (
        "send ",
        "send\"",
        "send'",
        "submit",
        "delete",
        "remove",
        "trash",
        "checkout",
        "pay ",
        "payment",
        "purchase",
        "buy now",
        "place order",
        "confirm order",
    )
    if target_text.strip() in {"send", "submit", "delete", "pay", "purchase"}:
        return True
    return any(keyword in target_text for keyword in high_risk_keywords)
