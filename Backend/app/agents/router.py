"""Conditional routing functions for the LangGraph state machine."""

from app.agents.state import AgentState


def route_from_supervisor(state: AgentState) -> str:
    """Route from Supervisor to Browser Agent, Research Agent, or direct Response."""
    route = state.get("route", "browser")
    if route == "research":
        return "research_agent"
    if route == "direct_reply":
        return "response"
    return "browser_agent"


def route_after_browser_plan(state: AgentState) -> str:
    """Proceed to Executor if steps exist, otherwise jump to Response."""
    if state.get("plan_steps"):
        return "executor"
    return "response"


def route_after_evaluation(state: AgentState) -> str:
    """Advance to next step, re-plan after inspect_dom, finish at Response, or enter Recovery."""
    evaluation = state.get("evaluation", {})
    if evaluation.get("status") != "success":
        return "recovery"

    idx = state.get("current_step_index", 0)
    steps = state.get("plan_steps", [])
    if idx < len(steps):
        return "executor"

    # If the final step was inspect_dom right after a Submit click, go straight
    # to response so it can report the fresh verdict without a redundant replan.
    last_step = steps[idx - 1] if idx > 0 and idx - 1 < len(steps) else {}
    submitted_in_plan = any(
        s.get("action") == "click" and "submit" in str(s.get("description", "")).lower()
        for s in steps
    )
    if last_step.get("action") == "inspect_dom":
        if submitted_in_plan:
            return "response"
        if state.get("replan_count", 0) < 3:
            return "browser_agent"
    return "response"


def route_after_recovery(state: AgentState) -> str:
    """Retry Executor if recovery chose retry, otherwise finish at Response."""
    if state.get("status") == "retrying":
        return "executor"
    return "response"
