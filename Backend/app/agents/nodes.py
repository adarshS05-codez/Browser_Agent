"""LangGraph node implementations for planning, execution, evaluation, and recovery."""

import json
import re
from typing import Any, Dict

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import RESPONSE_PROMPT, SUPERVISOR_PROMPT
from app.agents.specialists.browser_agent import PlanningError, plan_browser_steps
from app.agents.specialists.research_agent import analyze_page_content
from app.agents.state import AgentState
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.evaluator.evaluator import evaluate_step_result
from app.evaluator.recovery import decide_recovery
from app.executor.executor import execute_step
from app.services.extension_service import extension_service
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _parse_json_safe(text: str) -> Dict[str, Any]:
    """Parse JSON from LLM output, stripping optional markdown code fences or prose."""
    cleaned = text.strip()
    match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, re.DOTALL)
    if match:
        cleaned = match.group(1)
    else:
        brace_match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if brace_match:
            cleaned = brace_match.group(0)
    return json.loads(cleaned)


async def supervisor_node(state: AgentState) -> Dict[str, Any]:
    """Supervisor/Planner node: discovers tabs and routes to the right specialist."""
    settings = get_settings()
    user_id = state["user_id"]
    task_id = state["task_id"]
    command_text = state["command_text"]

    tabs = []
    if ws_manager.is_extension_connected(user_id):
        try:
            tab_objs = await extension_service.refresh_tabs(user_id)
            tabs = [t.model_dump() for t in tab_objs]
        except Exception as exc:
            logger.warning("Could not refresh tabs for user_id=%s: %s", user_id, exc)

    await ws_manager.send_to_ui(
        user_id,
        {"type": "task_status", "task_id": task_id, "status": "planning"},
    )

    route = "browser"
    direct_reply_text = ""

    # Fast-path obvious browser action commands without burning an extra LLM round-trip
    cmd_lower = command_text.lower()
    action_hints = (
        "open ", "switch ", "click ", "type ", "write ", "send ", "mail",
        "gmail", "whatsapp", "youtube", "google", "scroll", "tab", "search ",
    )
    is_obvious_browser = any(hint in cmd_lower for hint in action_hints)

    if settings.GROQ_API_KEY and not is_obvious_browser:
        llm = ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            temperature=0.0,
        )
        tab_summary = json.dumps(
            [{"id": t["id"], "title": t["title"], "url": t["url"]} for t in tabs],
            ensure_ascii=False,
        )
        try:
            resp = await llm.ainvoke(
                [
                    SystemMessage(content=SUPERVISOR_PROMPT),
                    HumanMessage(
                        content=f"Command: {command_text}\nOpen Tabs: {tab_summary}"
                    ),
                ]
            )
            parsed = _parse_json_safe(str(resp.content))
            route = parsed.get("route", "browser")
            direct_reply_text = parsed.get("direct_reply_text", "")
        except Exception as exc:
            logger.warning("Supervisor routing fallback to 'browser': %s", exc)

    if route not in {"browser", "research", "direct_reply"}:
        route = "browser"

    logger.info(
        "task_id=%s Supervisor routed command to route=%s (tabs=%d)",
        task_id,
        route,
        len(tabs),
    )

    return {
        "tabs": tabs,
        "route": route,
        "final_response": direct_reply_text if route == "direct_reply" else "",
        "current_step_index": 0,
        "retry_count": 0,
        "action_logs": state.get("action_logs", []),
        "status": "planning",
    }


async def browser_agent_node(state: AgentState) -> Dict[str, Any]:
    """Browser Agent node: creates a concrete step-by-step browser action plan."""
    user_id = state["user_id"]
    task_id = state["task_id"]

    if not ws_manager.is_extension_connected(user_id):
        logger.warning("task_id=%s Chrome Extension not connected for user_id=%s", task_id, user_id)
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": (
                "Your Chrome Extension is not connected. Please open Chrome and "
                "connect the Pukku extension first."
            ),
        }

    dom_snapshot = state.get("dom_snapshot") or {}
    replan_count = state.get("replan_count", 0)
    try:
        steps = await plan_browser_steps(
            command_text=state["command_text"],
            tabs=state.get("tabs", []),
            dom_snapshot=dom_snapshot,
            action_logs=state.get("action_logs", []),
            task_id=task_id,
        )
    except PlanningError as exc:
        logger.error("task_id=%s Planning failed: %s", task_id, exc)
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": str(exc),
        }

    # On the initial pass (replan_count == 0), enforce Observe-before-Act:
    # if the plan switches/opens a tab, stop right after inspect_dom so we
    # re-plan with the real DOM of the target page.
    if replan_count == 0:
        for idx, step in enumerate(steps):
            if step.get("action") in {"switch_tab", "open_tab"} and idx + 1 < len(steps):
                next_step = steps[idx + 1]
                if next_step.get("action") == "inspect_dom":
                    steps = steps[: idx + 2]
                else:
                    steps = steps[: idx + 1] + [
                        {
                            "action": "inspect_dom",
                            "params": {},
                            "description": "Inspect the target page before interacting",
                            "requires_approval": False,
                        }
                    ]
                break
    else:
        # On re-plan passes, drop redundant leading switch_tab/inspect_dom
        while steps and steps[0].get("action") in {"switch_tab", "inspect_dom"}:
            steps.pop(0)

    if not steps:
        logger.error("task_id=%s Browser agent ended up with an empty action plan", task_id)
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": "Could not determine any executable browser steps for this request.",
        }

    await ws_manager.send_to_ui(
        user_id,
        {"type": "plan_created", "task_id": task_id, "plan_steps": steps},
    )

    return {
        "dom_snapshot": dom_snapshot,
        "plan_steps": steps,
        "current_step_index": 0,
        "replan_count": state.get("replan_count", 0) + 1,
        "status": "executing",
    }


async def research_agent_node(state: AgentState) -> Dict[str, Any]:
    """Research Agent node: inspects active tab DOM and answers user's query."""
    user_id = state["user_id"]
    dom_snapshot = state.get("dom_snapshot") or {}

    if not dom_snapshot and ws_manager.is_extension_connected(user_id):
        try:
            res = await extension_service.send_command(
                user_id=user_id,
                action="inspect_dom",
                tab_id=state.get("target_tab_id"),
            )
            dom_snapshot = res.get("dom") or {}
        except Exception as exc:
            logger.warning("Research agent could not inspect DOM: %s", exc)

    notes = await analyze_page_content(
        command_text=state["command_text"],
        dom_snapshot=dom_snapshot,
    )
    return {
        "dom_snapshot": dom_snapshot,
        "research_notes": notes,
        "plan_steps": [],
        "final_response": notes,
        "status": "completed",
    }


async def executor_node(state: AgentState) -> Dict[str, Any]:
    """Executor node: runs the current planned browser step via the extension."""
    steps = state.get("plan_steps", [])
    idx = state.get("current_step_index", 0)

    if idx >= len(steps):
        return {
            "last_result": {"success": True},
            "status": "completed",
        }

    step = dict(steps[idx])
    if not step.get("tab_id") and state.get("target_tab_id"):
        step["tab_id"] = state["target_tab_id"]

    result = await execute_step(
        user_id=state["user_id"],
        task_id=state["task_id"],
        step=step,
    )

    pinned_tab_id = result.get("active_tab_id") or step.get("tab_id") or state.get("target_tab_id")
    logs = list(state.get("action_logs", []))
    logs.append(
        {
            "step_index": idx,
            "action": step.get("action"),
            "description": step.get("description", ""),
            "success": bool(result.get("success")),
            "error": result.get("error"),
            "debug": result.get("debug"),
        }
    )

    updated_dom = result.get("dom") or state.get("dom_snapshot") or {}
    return {
        "target_tab_id": pinned_tab_id,
        "last_result": result,
        "action_logs": logs,
        "dom_snapshot": updated_dom,
    }


async def evaluator_node(state: AgentState) -> Dict[str, Any]:
    """Evaluator node: checks whether the executed step succeeded."""
    steps = state.get("plan_steps", [])
    idx = state.get("current_step_index", 0)
    if idx >= len(steps):
        return {"evaluation": {"status": "success", "reason": "All steps complete."}}

    step = steps[idx]
    evaluation = evaluate_step_result(step=step, result=state.get("last_result", {}))

    if evaluation["status"] == "success":
        return {
            "evaluation": evaluation,
            "current_step_index": idx + 1,
            "retry_count": 0,
        }

    return {"evaluation": evaluation}


async def recovery_node(state: AgentState) -> Dict[str, Any]:
    """Recovery node: decides between bounded retry or asking the user for help."""
    steps = state.get("plan_steps", [])
    idx = state.get("current_step_index", 0)
    step = steps[idx] if idx < len(steps) else {}
    retry_count = state.get("retry_count", 0)

    decision = decide_recovery(
        step=step,
        evaluation=state.get("evaluation", {}),
        retry_count=retry_count,
    )

    if decision["action"] == "retry":
        return {
            "retry_count": retry_count + 1,
            "status": "retrying",
        }

    return {
        "status": "needs_user_help" if decision["action"] == "ask_user" else "aborted",
        "final_response": decision["reason"],
    }


async def response_node(state: AgentState) -> Dict[str, Any]:
    """Response node: produces a concise text + TTS-friendly final answer."""
    task_id = state.get("task_id")
    current_status = state.get("status", "completed")

    if current_status in {"failed", "needs_user_help", "aborted"}:
        final_msg = state.get("final_response") or "Task failed during execution."
        logger.warning("task_id=%s Ending with status=%s: %s", task_id, current_status, final_msg)
        return {
            "final_response": final_msg,
            "status": "failed" if current_status == "failed" else current_status,
        }

    if state.get("final_response"):
        return {
            "final_response": state["final_response"],
            "status": "completed",
        }

    logs = state.get("action_logs", [])
    completed = [log.get("description") or log.get("action") for log in logs if log.get("success")]
    if not completed:
        logger.error("task_id=%s Browser route finished with zero successful actions", task_id)
        return {
            "final_response": "No browser actions were executed successfully.",
            "status": "failed",
        }

    summary = "Done: " + ", ".join(completed[:4]) + "."
    if len(completed) > 4:
        summary = f"Done ({len(completed)} steps completed, ending with {completed[-1]})."
    logger.info("task_id=%s Completed successfully (%d actions)", task_id, len(completed))
    return {
        "final_response": summary,
        "status": "completed",
    }
