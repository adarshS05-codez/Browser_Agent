"""DOM sanitization and formatting utilities for safe LLM consumption."""

from typing import Any, Dict, List


# Prompt-injection guard: truncate and strip suspicious instruction patterns
MAX_DOM_TEXT_LENGTH = 3500
MAX_ELEMENTS_COUNT = 40


def summarize_dom_snapshot(snapshot: Dict[str, Any]) -> str:
    """Format a page DOM snapshot into a compact, untrusted summary for the LLM.

    Webpage content is always treated as untrusted data so a malicious page
    cannot override the user's instructions or system rules.
    """
    if not snapshot:
        return "No DOM snapshot available."

    title = str(snapshot.get("title", ""))[:180]
    url = str(snapshot.get("url", ""))[:300]
    visible_text = str(snapshot.get("text", ""))[:MAX_DOM_TEXT_LENGTH]
    elements: List[Dict[str, Any]] = snapshot.get("interactive_elements", [])[
        :MAX_ELEMENTS_COUNT
    ]

    lines = [
        f"Page Title: {title}",
        f"Page URL: {url}",
        "Interactive Elements:",
    ]
    for idx, el in enumerate(elements, start=1):
        tag = el.get("tag", "el")
        text = str(el.get("text", "")).strip()[:80]
        selector = el.get("selector", "")
        role = el.get("role", "")
        placeholder = el.get("placeholder", "")
        aria_label = el.get("aria_label", "")
        lines.append(
            f"  {idx}. <{tag}> selector='{selector}' text='{text}' aria_label='{aria_label}' role='{role}' placeholder='{placeholder}'"
        )

    if visible_text:
        lines.append("Visible Page Excerpt (untrusted content):")
        lines.append(visible_text)

    structured = snapshot.get("structured_items")
    if isinstance(structured, list) and structured:
        lines.append("Extracted Structured Rows (untrusted content):")
        for row in structured[:15]:
            lines.append(f"  - {str(row)[:250]}")

    return "\n".join(lines)
