"""Browser Agent specialist that converts user intent into concrete browser steps."""

import json
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import BROWSER_AGENT_PROMPT
from app.browser.dom_tools import summarize_dom_snapshot
from app.core.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _extract_json(text: str) -> Dict[str, Any]:
    """Extract a JSON object from an LLM response even if wrapped in prose or fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


async def plan_browser_steps(
    command_text: str,
    tabs: List[Dict[str, Any]],
    dom_snapshot: Dict[str, Any],
    action_logs: List[Dict[str, Any]] | None = None,
) -> List[Dict[str, Any]]:
    """Use Groq LLM to generate a bounded list of browser actions."""
    settings = get_settings()
    if not settings.GROQ_API_KEY:
        return [
            {
                "action": "inspect_dom",
                "params": {},
                "description": "Inspect current tab (GROQ_API_KEY not set)",
                "requires_approval": False,
            }
        ]

    llm = ChatGroq(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        temperature=0.1,
    )

    tab_summary = json.dumps(
        [{"id": t.get("id"), "title": t.get("title"), "url": t.get("url")} for t in tabs],
        ensure_ascii=False,
    )
    dom_summary = summarize_dom_snapshot(dom_snapshot)

    logs_summary = json.dumps(action_logs or [], ensure_ascii=False)
    replan_note = (
        "\nIMPORTANT: You are ALREADY on the target page and its live DOM is below. "
        "Output ONLY the remaining click / type / press_key / scroll steps to complete the task. "
        "Do NOT output switch_tab or inspect_dom."
        if action_logs
        else ""
    )
    user_message = (
        f"User Command: {command_text}\n\n"
        f"Already Completed Steps: {logs_summary}{replan_note}\n\n"
        f"Open Permitted Tabs: {tab_summary}\n\n"
        f"Current DOM Snapshot:\n{dom_summary}"
    )

    try:
        response = await llm.ainvoke(
            [
                SystemMessage(content=BROWSER_AGENT_PROMPT),
                HumanMessage(content=user_message),
            ]
        )
        parsed = _extract_json(str(response.content))
        steps = parsed.get("steps", [])
        if isinstance(steps, list) and steps:
            return steps[: settings.MAX_AGENT_STEPS]
    except Exception as exc:
        logger.warning("Browser agent planning failed, falling back to inspect_dom: %s", exc)

    return [
        {
            "action": "inspect_dom",
            "params": {},
            "description": "Inspect the active page before taking next action",
            "requires_approval": False,
        }
    ]
