"""Compiled LangGraph workflow for the AI Browser Agent."""

from langgraph.graph import END, START, StateGraph

from app.agents.nodes import (
    browser_agent_node,
    evaluator_node,
    executor_node,
    recovery_node,
    research_agent_node,
    response_node,
    supervisor_node,
)
from app.agents.router import (
    route_after_browser_plan,
    route_after_evaluation,
    route_after_recovery,
    route_from_supervisor,
)
from app.agents.state import AgentState


def build_agent_graph():
    """Construct and compile the LangGraph StateGraph."""
    graph = StateGraph(AgentState)

    graph.add_node("supervisor", supervisor_node)
    graph.add_node("browser_agent", browser_agent_node)
    graph.add_node("research_agent", research_agent_node)
    graph.add_node("executor", executor_node)
    graph.add_node("evaluator", evaluator_node)
    graph.add_node("recovery", recovery_node)
    graph.add_node("response", response_node)

    graph.add_edge(START, "supervisor")
    graph.add_conditional_edges(
        "supervisor",
        route_from_supervisor,
        {
            "browser_agent": "browser_agent",
            "research_agent": "research_agent",
            "response": "response",
        },
    )
    graph.add_conditional_edges(
        "browser_agent",
        route_after_browser_plan,
        {
            "executor": "executor",
            "response": "response",
        },
    )
    graph.add_edge("research_agent", "response")
    graph.add_edge("executor", "evaluator")
    graph.add_conditional_edges(
        "evaluator",
        route_after_evaluation,
        {
            "executor": "executor",
            "browser_agent": "browser_agent",
            "recovery": "recovery",
            "response": "response",
        },
    )
    graph.add_conditional_edges(
        "recovery",
        route_after_recovery,
        {
            "executor": "executor",
            "response": "response",
        },
    )
    graph.add_edge("response", END)

    return graph.compile()


agent_graph = build_agent_graph()
