"""Browser Agent specialist that converts user intent into concrete browser steps."""

import json
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import BROWSER_AGENT_PROMPT, DYNAMIC_MODIFY_PROMPT, SUGGESTIONS_PROMPT
from app.browser.browser_tools import SUPPORTED_ACTIONS
from app.browser.dom_tools import summarize_dom_snapshot
from app.core.config import get_settings
from app.utils.json_utils import extract_json_object
from app.utils.logger import get_logger

logger = get_logger(__name__)


class PlanningError(RuntimeError):
    """Raised when the LLM planner cannot produce a valid action plan."""


def _create_json_llm(api_key: str, model: str, temperature: float) -> ChatGroq:
    """Create a ChatGroq client configured for JSON output."""
    return ChatGroq(
        api_key=api_key,
        model=model,
        temperature=temperature,
        model_kwargs={"response_format": {"type": "json_object"}},
    )


def _extract_json(text: str) -> Dict[str, Any]:
    """Extract a JSON object from an LLM response safely."""
    return extract_json_object(text)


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


async def _invoke_json_with_retry(
    api_key: str,
    model: str,
    system_prompt: str,
    user_message: str,
    task_id: int | None,
    label: str,
) -> Dict[str, Any]:
    """Invoke Groq in JSON mode, falling back or retrying cleanly if formatting drifts."""
    last_exc: Exception | None = None
    attempts = [
        (_create_json_llm(api_key, model, 0.1), user_message),
        (
            _create_json_llm(api_key, model, 0.0),
            user_message
            + "\n\nCRITICAL: Return ONE strictly valid JSON object only. No markdown, no comments, no trailing commas.",
        ),
        (
            ChatGroq(api_key=api_key, model=model, temperature=0.0),
            user_message
            + "\n\nCRITICAL: Return ONE strictly valid JSON object only.",
        ),
    ]

    for idx, (llm, prompt_body) in enumerate(attempts, start=1):
        try:
            response = await llm.ainvoke(
                [
                    SystemMessage(content=system_prompt),
                    HumanMessage(content=prompt_body),
                ]
            )
            return _extract_json(str(response.content))
        except Exception as exc:
            last_exc = exc
            logger.warning(
                "task_id=%s %s JSON attempt %d failed: %s",
                task_id,
                label,
                idx,
                exc,
            )

    logger.error("task_id=%s %s failed after retries: %s", task_id, label, last_exc)
    raise PlanningError(
        "Could not plan browser steps cleanly right now. Please try again."
    ) from last_exc


async def plan_browser_steps(
    command_text: str,
    tabs: List[Dict[str, Any]],
    dom_snapshot: Dict[str, Any],
    action_logs: List[Dict[str, Any]] | None = None,
    tab_contexts: Dict[str, Dict[str, Any]] | None = None,
    task_id: int | None = None,
) -> List[Dict[str, Any]]:
    """Use Groq LLM to generate a validated, bounded list of browser actions."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        raise PlanningError(
            "Assistant configuration is incomplete. Please contact support or check settings."
        )

    tab_summary = json.dumps(
        [{"id": t.get("id"), "title": t.get("title"), "url": t.get("url")} for t in tabs],
        ensure_ascii=False,
    )
    dom_summary = summarize_dom_snapshot(dom_snapshot)

    context_summaries: List[str] = []
    for tid, ctx in (tab_contexts or {}).items():
        if not ctx:
            continue
        context_summaries.append(
            f"[Tab {tid}: {ctx.get('title', '')[:60]} ({ctx.get('url', '')[:80]})]\n"
            f"{str(ctx.get('text', ''))[:900]}"
        )
    collected_context_block = (
        "\n\nCollected Tab Contexts:\n" + "\n---\n".join(context_summaries)
        if context_summaries
        else ""
    )

    logs_summary = json.dumps(action_logs or [], ensure_ascii=False)
    replan_note = (
        "\nIMPORTANT: You are ALREADY on the target page and its live DOM is below. "
        "Output ONLY the remaining click / type / press_key / scroll / switch_tab / extract_data steps to complete the task. "
        "Do NOT repeat already completed switch_tab or inspect_dom calls on the same tab."
        if action_logs
        else ""
    )
    user_message = (
        f"User Command: {command_text}\n\n"
        f"Already Completed Steps: {logs_summary}{replan_note}\n\n"
        f"Open Permitted Tabs: {tab_summary}\n\n"
        f"Current DOM Snapshot:\n{dom_summary}"
        f"{collected_context_block}"
    )

    parsed = await _invoke_json_with_retry(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        system_prompt=BROWSER_AGENT_PROMPT,
        user_message=user_message,
        task_id=task_id,
        label="BrowserPlanner",
    )

    try:
        steps = _validate_steps(parsed.get("steps"), settings.MAX_AGENT_STEPS)
    except PlanningError as exc:
        logger.error("task_id=%s Planned steps validation failed: %s", task_id, exc)
        raise PlanningError(
            "Could not build a safe browser plan for that instruction. Please rephrase slightly and try again."
        ) from exc

    logger.info(
        "task_id=%s Browser agent planned %d steps: %s",
        task_id,
        len(steps),
        [s["action"] for s in steps],
    )
    return steps


async def modify_remaining_steps(
    original_command: str,
    new_instruction: str,
    completed_logs: List[Dict[str, Any]],
    pending_steps: List[Dict[str, Any]],
    tabs: List[Dict[str, Any]],
    dom_snapshot: Dict[str, Any],
    task_id: int | None = None,
) -> Dict[str, Any]:
    """Dynamically adapt remaining browser steps when the user modifies instructions mid-run."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        raise PlanningError("Assistant configuration is incomplete.")

    prompt = (
        f"Original Goal: {original_command}\n"
        f"New Mid-Task Instruction: {new_instruction}\n\n"
        f"Completed Steps (keep these, do not repeat unnecessarily): {json.dumps(completed_logs, ensure_ascii=False)}\n"
        f"Previously Pending Steps: {json.dumps(pending_steps, ensure_ascii=False)}\n"
        f"Open Tabs: {json.dumps([{'id': t.get('id'), 'title': t.get('title'), 'url': t.get('url')} for t in tabs], ensure_ascii=False)}\n"
        f"Current DOM:\n{summarize_dom_snapshot(dom_snapshot)}"
    )
    parsed = await _invoke_json_with_retry(
        api_key=settings.GROQ_API_KEY,
        model=settings.GROQ_MODEL,
        system_prompt=DYNAMIC_MODIFY_PROMPT,
        user_message=prompt,
        task_id=task_id,
        label="DynamicModifier",
    )
    change_type = str(parsed.get("change_type", "additive"))
    raw_remaining = parsed.get("remaining_steps") or []
    validated = _validate_steps(raw_remaining, settings.MAX_AGENT_STEPS) if raw_remaining else []
    logger.info(
        "task_id=%s Dynamic modification type=%s remaining_steps=%d",
        task_id,
        change_type,
        len(validated),
    )
    return {
        "change_type": change_type,
        "summary": str(parsed.get("summary") or "Updated remaining steps."),
        "remaining_steps": validated,
    }


async def generate_contextual_suggestions(
    command_text: str,
    final_response: str,
    mode: str = "automation",
) -> List[Dict[str, str]]:
    """Generate 2-3 categorized, context-aware follow-up suggestions."""
    settings = get_settings()
    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        return []

    llm = _create_json_llm(settings.GROQ_API_KEY, settings.GROQ_MODEL, 0.4)
    prompt = (
        f"Mode: {mode}\n"
        f"User Command: {command_text}\n"
        f"Assistant Outcome: {final_response[:500]}"
    )
    try:
        resp = await llm.ainvoke(
            [
                SystemMessage(content=SUGGESTIONS_PROMPT),
                HumanMessage(content=prompt),
            ]
        )
        parsed = _extract_json(str(resp.content))
        items = parsed.get("suggestions", [])
        clean: List[Dict[str, str]] = []
        for item in items[:4]:
            if isinstance(item, dict) and item.get("title") and item.get("command"):
                clean.append(
                    {
                        "category": str(item.get("category") or "NEXT STEP").upper()[:24],
                        "title": str(item["title"])[:64],
                        "subtitle": str(item.get("subtitle") or "")[:64],
                        "command": str(item["command"])[:220],
                    }
                )
        return clean
    except Exception as exc:
        logger.debug("Contextual suggestions skipped: %s", exc)
        return []
