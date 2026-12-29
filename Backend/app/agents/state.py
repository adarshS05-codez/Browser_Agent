"""LangGraph state definition for the AI Browser Agent."""

from typing import Any, Dict, List, Optional, TypedDict


class AgentState(TypedDict, total=False):
    """Shared state passed across LangGraph nodes during task execution."""

    user_id: int
    task_id: int
    command_text: str
    target_tab_id: Optional[int]

    # Context gathered from the user's Chrome Extension
    tabs: List[Dict[str, Any]]
    dom_snapshot: Dict[str, Any]
    tab_contexts: Dict[str, Dict[str, Any]]
    collected_data: List[Dict[str, Any]]
    requested_output_format: str  # "none" | "pdf" | "excel" | "csv"

    # Supervisor routing & plan
    route: str  # "browser" | "research" | "direct_reply"
    mode: str  # "ask" | "automation"
    plan_steps: List[Dict[str, Any]]
    current_step_index: int
    retry_count: int
    replan_count: int

    # Execution & evaluation outputs
    last_result: Dict[str, Any]
    evaluation: Dict[str, Any]
    action_logs: List[Dict[str, Any]]
    research_notes: str
    generated_file: Optional[Dict[str, Any]]
    suggestions: List[Dict[str, Any]]

    # Final user-facing response
    final_response: str
    status: str
