"""LangGraph node implementations for planning, execution, evaluation, and recovery."""

import json
import re
from typing import Any, Dict, List

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_groq import ChatGroq

from app.agents.prompts import RESPONSE_PROMPT, SUPERVISOR_PROMPT
from app.agents.specialists.browser_agent import (
    PlanningError,
    generate_contextual_suggestions,
    modify_remaining_steps,
    plan_browser_steps,
)
from app.agents.specialists.research_agent import analyze_multi_tab_content
from app.agents.state import AgentState
from app.core.config import get_settings
from app.core.websocket_manager import ws_manager
from app.evaluator.evaluator import evaluate_step_result
from app.evaluator.recovery import decide_recovery
from app.executor.executor import execute_step
from app.services.export_service import (
    detect_requested_output_format,
    generate_report_file,
)
from app.services.extension_service import extension_service
from app.services.task_control import active_task_controller
from app.utils.json_utils import extract_json_object
from app.utils.logger import get_logger

logger = get_logger(__name__)


def _parse_json_safe(text: str) -> Dict[str, Any]:
    """Parse JSON from LLM output safely."""
    return extract_json_object(text)


async def supervisor_node(state: AgentState) -> Dict[str, Any]:
    """Supervisor/Planner node: separates Search/Ask Mode from Browser Automation Mode."""
    settings = get_settings()
    user_id = state["user_id"]
    task_id = state["task_id"]
    command_text = state["command_text"]

    await active_task_controller.wait_if_paused(task_id)
    if active_task_controller.is_stopped(task_id):
        return {
            "route": "direct_reply",
            "mode": "automation",
            "status": "aborted",
            "final_response": "Task stopped.",
        }

    route = "browser"
    direct_reply_text = ""
    requested_format = detect_requested_output_format(command_text)

    # Fast-path only clear browser-action / current-tab commands; let Supervisor LLM classify everything else
    cmd_lower = command_text.strip().lower()
    imperative_starts = ("open ", "switch to ", "go to ", "navigate to ", "scroll ", "click ", "fill ")
    explicit_tab_phrases = (
        "this page", "this tab", "current page", "current tab",
        "open tabs", "all tabs", "across tabs", "compare open",
    )
    explicit_web_apps = ("gmail", "whatsapp", "youtube", "linkedin", "leetcode", "google sheets")
    research_hints = (
        "summarize", "summary", "read this", "what is on", "compare open", "across tabs", "all tabs",
    )
    mutating_hints = ("open ", "click ", "type ", "write ", "send ", "submit", "scroll ", "fill ")
    is_research_only = any(h in cmd_lower for h in research_hints) and not any(
        cmd_lower.startswith(m) or f" {m}" in cmd_lower for m in mutating_hints
    )
    has_browser_intent = (
        is_research_only
        or cmd_lower.startswith(imperative_starts)
        or any(p in cmd_lower for p in explicit_tab_phrases)
        or any(app in cmd_lower for app in explicit_web_apps)
    )

    tabs: List[Dict[str, Any]] = []
    if has_browser_intent and ws_manager.is_extension_connected(user_id):
        try:
            tab_objs = await extension_service.refresh_tabs(user_id)
            tabs = [t.model_dump() for t in tab_objs]
        except Exception as exc:
            logger.warning("Could not refresh tabs for user_id=%s: %s", user_id, exc)

    if is_research_only:
        route = "research"
    elif settings.GROQ_API_KEY and not has_browser_intent:
        llm = ChatGroq(
            api_key=settings.GROQ_API_KEY,
            model=settings.GROQ_MODEL,
            temperature=0.2,
        )
        try:
            resp = await llm.ainvoke(
                [
                    SystemMessage(content=SUPERVISOR_PROMPT),
                    HumanMessage(content=f"Command: {command_text}"),
                ]
            )
            parsed = _parse_json_safe(str(resp.content))
            route = parsed.get("route", "direct_reply")
            direct_reply_text = parsed.get("direct_reply_text", "")
        except Exception as exc:
            logger.warning("Supervisor routing fallback to 'direct_reply': %s", exc)
            route = "direct_reply"

    if active_task_controller.is_stopped(task_id):
        return {
            "route": route,
            "mode": "automation",
            "status": "aborted",
            "final_response": "Task stopped.",
        }

    if route not in {"browser", "research", "direct_reply"}:
        route = "browser"

    # Refresh tabs if LLM promoted an ambiguous command into browser/research
    if route != "direct_reply" and not tabs and ws_manager.is_extension_connected(user_id):
        try:
            tab_objs = await extension_service.refresh_tabs(user_id)
            tabs = [t.model_dump() for t in tab_objs]
        except Exception as exc:
            logger.warning("Could not refresh tabs for user_id=%s: %s", user_id, exc)

    mode = "ask" if route == "direct_reply" else "automation"
    if mode == "automation":
        await ws_manager.send_to_ui(
            user_id,
            {"type": "task_status", "task_id": task_id, "status": "planning", "mode": mode},
        )

    logger.info(
        "task_id=%s Supervisor routed command to route=%s mode=%s output_format=%s (tabs=%d)",
        task_id,
        route,
        mode,
        requested_format,
        len(tabs),
    )

    return {
        "tabs": tabs,
        "route": route,
        "mode": mode,
        "requested_output_format": requested_format,
        "tab_contexts": state.get("tab_contexts") or {},
        "collected_data": state.get("collected_data") or [],
        "final_response": direct_reply_text if route == "direct_reply" else "",
        "current_step_index": 0,
        "retry_count": 0,
        "action_logs": state.get("action_logs", []),
        "status": "completed" if route == "direct_reply" else "planning",
    }


async def browser_agent_node(state: AgentState) -> Dict[str, Any]:
    """Browser Agent node: creates a concrete step-by-step browser action plan."""
    user_id = state["user_id"]
    task_id = state["task_id"]

    await active_task_controller.wait_if_paused(task_id)
    if active_task_controller.is_stopped(task_id):
        return {"plan_steps": [], "status": "aborted", "final_response": "Task stopped."}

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

    if ws_manager.is_extension_outdated(user_id):
        ext_ver = ws_manager.get_extension_version(user_id) or "legacy"
        logger.error(
            "task_id=%s Connected Chrome Extension is outdated (version=%s, expected=%s)",
            task_id,
            ext_ver,
            get_settings().EXPECTED_EXTENSION_VERSION,
        )
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": (
                f"Outdated Pukku Chrome Extension detected (version: {ext_ver}). "
                "Open chrome://extensions and click Reload (↻) on Pukku AI Browser Agent, "
                "then refresh localhost:5173 and retry."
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
            tab_contexts=state.get("tab_contexts", {}),
            task_id=task_id,
        )
    except PlanningError as exc:
        logger.error("task_id=%s Planning failed: %s", task_id, exc)
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": str(exc),
        }

    if active_task_controller.is_stopped(task_id):
        return {"plan_steps": [], "status": "aborted", "final_response": "Task stopped."}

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
        # On re-plan passes, drop redundant switch_tab ONLY if targeting the already-pinned tab
        pinned_tab_id = state.get("target_tab_id")
        while steps:
            first = steps[0]
            action_name = first.get("action")
            first_tab = first.get("tab_id") or (first.get("params") or {}).get("tab_id")
            is_same_tab_switch = action_name == "switch_tab" and (
                not first_tab or first_tab == pinned_tab_id
            )
            if action_name == "inspect_dom" or is_same_tab_switch:
                steps.pop(0)
            else:
                break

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


def _select_target_tabs_for_research(
    command_text: str, tabs: List[Dict[str, Any]], target_tab_id: int | None
) -> List[Dict[str, Any]]:
    """Select one or multiple relevant tabs when orchestrating multi-tab research."""
    if not tabs:
        return []

    cmd = command_text.lower()
    wants_all = any(kw in cmd for kw in ("all tabs", "every tab", "across tabs"))
    if wants_all:
        return [t for t in tabs if "localhost:5173" not in str(t.get("url", ""))][:6]

    # Match tabs explicitly named in the user's command (e.g. "compare amazon and flipkart", "gmail and linkedin")
    matched: List[Dict[str, Any]] = []
    words = [w for w in re.findall(r"[a-z0-9]{3,}", cmd) if w not in {"tab", "tabs", "and", "the", "from", "with", "for", "pdf", "excel", "csv", "compare", "collect", "summarize", "extract"}]
    for tab in tabs:
        haystack = f"{tab.get('title', '')} {tab.get('url', '')}".lower()
        if "localhost:5173" in haystack:
            continue
        if any(word in haystack for word in words):
            matched.append(tab)

    if len(matched) > 1 or (matched and any(kw in cmd for kw in ("compare", "collect", "both", "multiple"))):
        return matched[:6]

    if matched:
        return [matched[0]]

    if target_tab_id:
        for tab in tabs:
            if tab.get("id") == target_tab_id:
                return [tab]

    active = [t for t in tabs if t.get("active") and "localhost:5173" not in str(t.get("url", ""))]
    return active[:1] or tabs[:1]


async def research_agent_node(state: AgentState) -> Dict[str, Any]:
    """Research & Multi-Tab Extraction node: inspects 1 or more tabs and generates reports on demand."""
    user_id = state["user_id"]
    task_id = state.get("task_id")
    settings = get_settings()
    dom_snapshot = state.get("dom_snapshot") or {}
    tabs = state.get("tabs") or []
    requested_format = state.get("requested_output_format", "none")

    if not settings.GROQ_API_KEY or not settings.GROQ_API_KEY.strip():
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": "GROQ_API_KEY is missing. Set a valid GROQ_API_KEY in Backend/.env.",
        }

    if not ws_manager.is_extension_connected(user_id) and not dom_snapshot:
        return {
            "plan_steps": [],
            "status": "failed",
            "final_response": "Chrome Extension is not connected, so I cannot read the active page.",
        }

    snapshots: List[Dict[str, Any]] = []
    tab_contexts = dict(state.get("tab_contexts") or {})
    action_logs = list(state.get("action_logs") or [])

    target_tabs = _select_target_tabs_for_research(
        state["command_text"], tabs, state.get("target_tab_id")
    )

    if target_tabs and ws_manager.is_extension_connected(user_id):
        for idx, tab in enumerate(target_tabs):
            await active_task_controller.wait_if_paused(task_id)
            if active_task_controller.is_stopped(task_id):
                return {
                    "plan_steps": [],
                    "action_logs": action_logs,
                    "status": "aborted",
                    "final_response": "Task stopped.",
                }
            tid = tab["id"]
            step_desc = f"Inspect & extract data from {tab.get('title') or tab.get('url') or f'Tab {tid}'}"
            await ws_manager.send_to_ui(
                user_id,
                {"type": "step_started", "task_id": task_id, "step": {"action": "extract_data", "description": step_desc}},
            )
            try:
                res = await extension_service.send_command(
                    user_id=user_id,
                    action="extract_data",
                    tab_id=tid,
                    params={"focus": len(target_tabs) == 1},
                )
                if res.get("success") and res.get("dom"):
                    snap = res["dom"]
                    snapshots.append(snap)
                    tab_contexts[str(tid)] = snap
                    action_logs.append(
                        {"step_index": idx, "action": "extract_data", "description": step_desc, "success": True, "error": None}
                    )
                else:
                    action_logs.append(
                        {"step_index": idx, "action": "extract_data", "description": step_desc, "success": False, "error": res.get("error")}
                    )
                await ws_manager.send_to_ui(
                    user_id,
                    {"type": "step_finished", "task_id": task_id, "step": {"action": "extract_data", "description": step_desc}, "result": {"success": bool(res.get("success")), "error": res.get("error")}},
                )
            except Exception as exc:
                logger.warning("task_id=%s Multi-tab extract failed for tab_id=%s: %s", task_id, tid, exc)
                action_logs.append(
                    {"step_index": idx, "action": "extract_data", "description": step_desc, "success": False, "error": str(exc)}
                )
    elif dom_snapshot:
        snapshots.append(dom_snapshot)

    if not snapshots:
        return {
            "plan_steps": [],
            "action_logs": action_logs,
            "status": "failed",
            "final_response": "Could not inspect any permitted Chrome tab to extract content.",
        }

    try:
        analysis = await analyze_multi_tab_content(
            command_text=state["command_text"],
            tab_snapshots=snapshots,
        )
    except Exception as exc:
        logger.error("task_id=%s Research agent failed: %s", task_id, exc)
        return {
            "dom_snapshot": snapshots[-1],
            "tab_contexts": tab_contexts,
            "plan_steps": [],
            "action_logs": action_logs,
            "final_response": "I couldn't read the page details clearly. Please refresh the tab and try again.",
            "status": "failed",
        }

    generated_file = None
    summary = analysis["summary"]
    if requested_format != "none":
        generated_file = generate_report_file(
            format_type=requested_format,
            title=analysis["title"],
            summary=summary,
            structured_items=analysis["items"],
            user_id=user_id,
            task_id=task_id or 0,
        )
        if generated_file:
            row_count = generated_file.get("row_count", 0)
            summary = f"Done! Created your {requested_format.upper()} report ({row_count} items) ready to download below."

    logger.info(
        "task_id=%s Research agent completed across %d tab(s), items=%d, file=%s",
        task_id,
        len(snapshots),
        len(analysis["items"]),
        generated_file["filename"] if generated_file else "none",
    )
    return {
        "dom_snapshot": snapshots[-1],
        "tab_contexts": tab_contexts,
        "collected_data": analysis["items"],
        "research_notes": summary,
        "generated_file": generated_file,
        "plan_steps": [],
        "action_logs": action_logs,
        "final_response": summary,
        "status": "completed",
    }


async def executor_node(state: AgentState) -> Dict[str, Any]:
    """Executor node: supports Pause/Stop, mid-task Dynamic Modification, and step execution."""
    user_id = state["user_id"]
    task_id = state["task_id"]
    steps = list(state.get("plan_steps", []))
    idx = state.get("current_step_index", 0)
    logs = list(state.get("action_logs", []))

    # 1. Pause / Stop check before running next step
    await active_task_controller.wait_if_paused(task_id)
    if active_task_controller.is_stopped(task_id):
        return {
            "last_result": {"success": False, "rejected_by_user": True, "error": "Task stopped by user."},
            "status": "aborted",
            "final_response": "Task stopped.",
        }

    # 2. Dynamic Task Modification check (preserve completed steps & update remaining steps)
    mid_instruction = active_task_controller.pop_modification(task_id)
    if mid_instruction:
        try:
            mod = await modify_remaining_steps(
                original_command=state["command_text"],
                new_instruction=mid_instruction,
                completed_logs=logs,
                pending_steps=steps[idx:],
                tabs=state.get("tabs", []),
                dom_snapshot=state.get("dom_snapshot") or {},
                task_id=task_id,
            )
            steps = mod["remaining_steps"]
            idx = 0
            await ws_manager.send_to_ui(
                user_id,
                {
                    "type": "plan_updated",
                    "task_id": task_id,
                    "change_type": mod["change_type"],
                    "summary": mod["summary"],
                    "plan_steps": steps,
                },
            )
            if not steps:
                return {
                    "plan_steps": [],
                    "current_step_index": 0,
                    "last_result": {"success": True},
                    "final_response": mod["summary"],
                    "status": "completed",
                }
        except Exception as exc:
            logger.warning("task_id=%s Dynamic modification failed, continuing existing plan: %s", task_id, exc)

    if idx >= len(steps):
        return {
            "last_result": {"success": True},
            "status": "completed",
        }

    step = dict(steps[idx])
    if not step.get("tab_id") and state.get("target_tab_id"):
        step["tab_id"] = state["target_tab_id"]

    result = await execute_step(
        user_id=user_id,
        task_id=task_id,
        step=step,
    )

    pinned_tab_id = result.get("active_tab_id") or step.get("tab_id") or state.get("target_tab_id")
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
    tab_contexts = dict(state.get("tab_contexts") or {})
    if pinned_tab_id and result.get("dom"):
        tab_contexts[str(pinned_tab_id)] = result["dom"]

    collected_data = list(state.get("collected_data") or [])
    if result.get("dom") and isinstance(result["dom"].get("structured_items"), list):
        for item in result["dom"]["structured_items"][:15]:
            if isinstance(item, dict):
                collected_data.append(
                    {"Tab": result["dom"].get("title", "")[:40], **item}
                )

    return {
        "plan_steps": steps,
        "current_step_index": idx,
        "target_tab_id": pinned_tab_id,
        "last_result": result,
        "action_logs": logs,
        "dom_snapshot": updated_dom,
        "tab_contexts": tab_contexts,
        "collected_data": collected_data,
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
    """Response node: produces concise reply, contextual suggestions, and hides cursor."""
    task_id = state.get("task_id")
    user_id = state.get("user_id")
    mode = state.get("mode", "automation")
    current_status = state.get("status", "completed")

    # Always clean up the visual cursor dot when a browser task ends
    if mode == "automation" and user_id and ws_manager.is_extension_connected(user_id):
        try:
            await extension_service.send_command(
                user_id=user_id,
                action="hide_cursor",
                tab_id=state.get("target_tab_id"),
            )
        except Exception:
            pass

    if current_status in {"failed", "needs_user_help", "aborted"}:
        final_msg = state.get("final_response") or "Task failed during execution."
        logger.warning("task_id=%s Ending with status=%s: %s", task_id, current_status, final_msg)
        return {
            "final_response": final_msg,
            "suggestions": [],
            "status": "failed" if current_status == "failed" else current_status,
        }

    if state.get("final_response"):
        final_msg = state["final_response"]
        suggestions = await generate_contextual_suggestions(
            command_text=state.get("command_text", ""),
            final_response=final_msg,
            mode=mode,
        )
        return {
            "final_response": final_msg,
            "suggestions": suggestions,
            "status": "completed",
        }

    logs = state.get("action_logs", [])
    completed = [log.get("description") or log.get("action") for log in logs if log.get("success")]
    if not completed:
        logger.error("task_id=%s Browser route finished with zero successful actions", task_id)
        return {
            "final_response": "No browser actions were executed successfully.",
            "suggestions": [],
            "status": "failed",
        }

    # If a LeetCode Submit happened, detect the actual submission verdict from DOM
    submitted = any(
        log.get("success") and "submit" in str(log.get("description", "")).lower()
        for log in logs
    )
    dom_text = str((state.get("dom_snapshot") or {}).get("text", ""))
    verdict_note = ""
    if submitted and dom_text:
        for verdict in (
            "Accepted",
            "Wrong Answer",
            "Compile Error",
            "Compilation Error",
            "Runtime Error",
            "Time Limit Exceeded",
            "Memory Limit Exceeded",
        ):
            if verdict.lower() in dom_text.lower():
                verdict_note = f" Submission result: {verdict}."
                break

    summary = f"Task completed ({len(completed)} steps).{verdict_note}".strip()

    collected_items = list(state.get("collected_data") or [])
    snapshots = list((state.get("tab_contexts") or {}).values())
    if not snapshots and state.get("dom_snapshot"):
        snapshots = [state["dom_snapshot"]]

    cmd_lower = str(state.get("command_text", "")).lower()
    did_extract = any(log.get("success") and log.get("action") == "extract_data" for log in logs)
    wants_information = any(
        kw in cmd_lower
        for kw in (
            "find", "give me", "list", "show me", "get ", "check ",
            "search", "tell me", "read", "extract", "collect", "compare", "summarize",
        )
    )

    generated_file = state.get("generated_file")
    requested_format = state.get("requested_output_format", "none")

    # Synthesize actual findings from inspected tabs whenever exporting OR when user asked for info/results
    if snapshots and not verdict_note and (requested_format != "none" or did_extract or wants_information):
        settings = get_settings()
        if settings.GROQ_API_KEY and settings.GROQ_API_KEY.strip():
            try:
                analysis = await analyze_multi_tab_content(
                    command_text=state.get("command_text", ""),
                    tab_snapshots=snapshots,
                )
                if analysis.get("items") and not collected_items:
                    collected_items = analysis["items"]
                if requested_format != "none":
                    generated_file = generate_report_file(
                        format_type=requested_format,
                        title=analysis.get("title") or f"Pukku Task #{task_id or 0}",
                        summary=analysis.get("summary") or summary,
                        structured_items=collected_items or analysis.get("items") or [],
                        user_id=state["user_id"],
                        task_id=task_id or 0,
                    )
                    if generated_file:
                        row_count = generated_file.get("row_count", 0)
                        summary = f"Done! Created your {requested_format.upper()} report ({row_count} items) ready to download below."
                elif analysis.get("summary"):
                    summary = analysis["summary"]
            except Exception as exc:
                logger.warning("task_id=%s Response synthesis fallback: %s", task_id, exc)

    if requested_format != "none" and not generated_file:
        generated_file = generate_report_file(
            format_type=requested_format,
            title=f"Pukku Task #{task_id or 0}",
            summary=summary,
            structured_items=collected_items,
            user_id=state["user_id"],
            task_id=task_id or 0,
        )
        if generated_file:
            row_count = generated_file.get("row_count", 0)
            summary = f"Done! Created your {requested_format.upper()} report ({row_count} items) ready to download below."

    suggestions = await generate_contextual_suggestions(
        command_text=state.get("command_text", ""),
        final_response=summary,
        mode=mode,
    )
    logger.info("task_id=%s Completed successfully (%d actions)%s", task_id, len(completed), verdict_note)
    return {
        "final_response": summary,
        "collected_data": collected_items,
        "generated_file": generated_file,
        "suggestions": suggestions,
        "status": "completed",
    }
