"""Browser Agent specialist that converts user intent into concrete browser steps."""

import json
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import BROWSER_AGENT_PROMPT
from app.browser.browser_tools import SUPPORTED_ACTIONS
from app.browser.dom_tools import summarize_dom_snapshot
from app.core.config import get_settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class PlanningError(RuntimeError):
    """Raised when the LLM planner cannot produce a valid action plan."""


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


def _validate_steps(raw_steps: Any, max_steps: int) -> List[Dict[str, Any]]:
    """Validate that every planned step has a supported action and dict params."""
    if not isinstance(raw_steps, list) or not raw_steps:
        raise PlanningError("LLM returned an empty or invalid 'steps' list.")

    validated: List[Dict[str, Any]] = []
    for idx, item in enumerate(raw_steps[:max_steps]):
        if not isinstance(item, dict):
            raise PlanningError(f"Planned step {idx} is not a JSON object.")
        action = str(item.get("action", "")).strip()
        if action not in SUPPORTED_ACTIONS:
            raise PlanningError(f"Planned step {idx} uses unsupported action '{action}'.")
        params = item.get("params")
        if params is None:
            params = {}
        if not isinstance(params, dict):
            raise PlanningError(f"Planned step {idx} has invalid params.")
        validated.append(
            {
                "action": action,
                "tab_id": item.get("tab_id"),
                "params": params,
                "description": str(item.get("description") or action),
                "requires_approval": bool(item.get("requires_approval", False)),
            }
        )
    return validated


async def plan_browser_steps(
    command_text: str,
    tabs: List[Dict[str, Any]],
    dom_snapshot: Dict[str, Any],
    action_logs: List[Dict[str, Any]] | None = None,
    task_id: int | None = None,
) -> List[Dict[str, Any]]:
    """Use Groq LLM to generate a validated, bounded list of browser actions."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        raise PlanningError(
            "GROQ_API_KEY is missing. Set a valid GROQ_API_KEY in Backend/.env."
        )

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
    except json.JSONDecodeError as exc:
        logger.error("task_id=%s Browser agent returned invalid JSON: %s", task_id, exc)
        raise PlanningError(f"Planner returned invalid JSON: {exc}") from exc
    except Exception as exc:
        logger.error("task_id=%s Browser agent LLM invocation failed: %s", task_id, exc)
        raise PlanningError(f"Planner LLM request failed: {exc}") from exc

    steps = _validate_steps(parsed.get("steps"), settings.MAX_AGENT_STEPS)
    logger.info(
        "task_id=%s Browser agent planned %d steps: %s",
        task_id,
        len(steps),
        [s["action"] for s in steps],
    )
    return steps
