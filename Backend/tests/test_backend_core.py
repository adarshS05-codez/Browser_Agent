"""Unit tests for core backend utilities, Neon URL parsing, evaluator, and FastAPI app."""

import asyncio

import pytest
from fastapi.testclient import TestClient

from app.agents.nodes import response_node
from app.agents.specialists.browser_agent import PlanningError, _validate_steps, plan_browser_steps
from app.browser.browser_tools import is_sensitive_step
from app.browser.tab_manager import TabManager
from app.core.config import get_settings
from app.database.database import _prepare_neon_async_url
from app.evaluator.evaluator import evaluate_step_result
from app.evaluator.recovery import decide_recovery
from app.main import app


def test_health_endpoint():
    """FastAPI app boots cleanly and responds on /health."""
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_neon_url_normalization():
    """Neon postgresql:// URLs with sslmode=require normalize cleanly for asyncpg."""
    raw = "postgresql://user:pass@ep-cool-sky.us-east-2.aws.neon.tech/neondb?sslmode=require&channel_binding=require"
    clean_url, connect_args = _prepare_neon_async_url(raw)
    assert clean_url.startswith("postgresql+asyncpg://")
    assert "sslmode" not in clean_url
    assert "channel_binding" not in clean_url
    assert connect_args.get("ssl") == "require"


def test_sensitive_action_guard():
    """Sensitive actions trigger explicit user approval."""
    assert is_sensitive_step({"action": "send_message", "description": "Send WhatsApp"})
    assert is_sensitive_step({"action": "click", "description": "Submit payment form"})
    assert not is_sensitive_step({"action": "open_tab", "description": "Open Google"})


def test_evaluator_and_recovery_bounds():
    """Evaluator classifies failures and recovery bounds retries."""
    eval_fail = evaluate_step_result({"action": "click"}, {"success": False, "error": "Missing"})
    assert eval_fail["status"] == "incomplete"

    retry_decision = decide_recovery({"action": "click"}, eval_fail, retry_count=0)
    assert retry_decision["action"] == "retry"

    stop_decision = decide_recovery({"action": "click"}, eval_fail, retry_count=5)
    assert stop_decision["action"] == "ask_user"


def test_planner_rejects_missing_api_key_and_invalid_steps(monkeypatch):
    """Missing GROQ_API_KEY and invalid actions raise PlanningError instead of dummy plans."""
    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "")
    with pytest.raises(PlanningError):
        asyncio.run(plan_browser_steps("open google", [], {}))

    with pytest.raises(PlanningError):
        _validate_steps([], max_steps=10)

    with pytest.raises(PlanningError):
        _validate_steps([{"action": "hack_browser", "params": {}}], max_steps=10)


def test_response_node_never_fakes_success_on_empty_actions():
    """Browser route with zero successful actions must return status='failed'."""
    out = asyncio.run(response_node({"task_id": 99, "action_logs": [], "status": "executing"}))
    assert out["status"] == "failed"


def test_tab_manager_clears_stale_active_tab():
    """Closing the active tab clears the stale active_tab_id."""
    tm = TabManager()
    tm.update_tabs(1, [{"id": 10, "title": "A", "url": "https://a.com", "active": True}])
    assert tm.get_active_tab_id(1) == 10
    tm.update_tabs(1, [{"id": 20, "title": "B", "url": "https://b.com", "active": True}])
    assert tm.get_active_tab_id(1) == 20


def test_langgraph_pipeline_retries_and_fails_honestly(monkeypatch):
    """Full LangGraph run retries bounded times on extension error and ends as failed."""
    from app.agents.graph import agent_graph
    from app.core.websocket_manager import ws_manager
    import app.agents.nodes as nodes_mod

    monkeypatch.setattr(ws_manager, "is_extension_connected", lambda _uid: True)
    monkeypatch.setattr(ws_manager, "is_extension_outdated", lambda _uid: False)

    async def fake_send_to_ui(_uid, _payload):
        return None

    monkeypatch.setattr(ws_manager, "send_to_ui", fake_send_to_ui)

    async def fake_refresh_tabs(_uid):
        from app.schemas.browser_schema import TabInfo
        return [TabInfo(id=42, title="Two Sum - LeetCode", url="https://leetcode.com/problems/two-sum/", active=True)]

    monkeypatch.setattr(nodes_mod.extension_service, "refresh_tabs", fake_refresh_tabs)

    async def fake_plan(**_kwargs):
        return [
            {
                "action": "type",
                "tab_id": 42,
                "params": {"selector": ".monaco-editor", "text": "class Solution {};", "clear": True},
                "description": "Write C++ code",
                "requires_approval": False,
            }
        ]

    monkeypatch.setattr(nodes_mod, "plan_browser_steps", fake_plan)

    calls = {"count": 0}

    async def fake_send_cmd(**_kwargs):
        calls["count"] += 1
        return {"success": False, "error": "Monaco verification failed"}

    monkeypatch.setattr(nodes_mod.extension_service, "send_command", fake_send_cmd)

    result = asyncio.run(
        agent_graph.ainvoke(
            {"user_id": 1, "task_id": 101, "command_text": "write code on leetcode", "target_tab_id": 42}
        )
    )
    assert calls["count"] == 3  # 1 initial + 2 retries
    assert result["status"] == "needs_user_help"
    assert "failed after 2 retries" in result["final_response"]


def test_outdated_extension_fails_explicitly(monkeypatch):
    """Browser agent rejects legacy/unreloaded Chrome Extensions instead of faking success."""
    from app.core.websocket_manager import ws_manager
    import app.agents.nodes as nodes_mod

    monkeypatch.setattr(ws_manager, "is_extension_connected", lambda _uid: True)
    monkeypatch.setattr(ws_manager, "is_extension_outdated", lambda _uid: True)
    monkeypatch.setattr(ws_manager, "get_extension_version", lambda _uid: None)

    result = asyncio.run(
        nodes_mod.browser_agent_node(
            {"user_id": 1, "task_id": 102, "command_text": "open google", "tabs": []}
        )
    )
    assert result["status"] == "failed"
    assert "Reload" in result["final_response"]


def test_stale_extension_disconnect_does_not_drop_new_socket():
    """Old WebSocket closing must not wipe a newly reconnected extension socket."""
    from app.core.websocket_manager import WebSocketManager

    class DummyWS:
        def __init__(self):
            self.accepted = False

        async def accept(self):
            self.accepted = True

        async def close(self, code=1000):
            return None

    async def run():
        mgr = WebSocketManager()
        old_ws = DummyWS()
        new_ws = DummyWS()
        await mgr.connect_extension(7, old_ws)
        await mgr.connect_extension(7, new_ws)
        await mgr.set_extension_meta(
            7,
            "1.2.0",
            ["debugger", "verify_editor_text", "monaco_multi_strategy", "debug_telemetry"],
        )
        assert not mgr.is_extension_outdated(7)
        removed = await mgr.disconnect_extension(7, websocket=old_ws)
        assert removed is False
        assert mgr.is_extension_connected(7) is True
        assert mgr.get_extension_version(7) == "1.2.0"

    asyncio.run(run())


def test_submit_route_and_verdict_reporting():
    """inspect_dom after Submit routes to response and includes the DOM verdict."""
    from app.agents.router import route_after_evaluation

    steps = [
        {"action": "click", "description": "Click the Submit button"},
        {"action": "wait", "params": {"ms": 3000}, "description": "Wait for result"},
        {"action": "inspect_dom", "description": "Read submission result"},
    ]
    next_node = route_after_evaluation(
        {
            "evaluation": {"status": "success"},
            "current_step_index": 3,
            "plan_steps": steps,
            "replan_count": 1,
        }
    )
    assert next_node == "response"

    out = asyncio.run(
        response_node(
            {
                "task_id": 103,
                "status": "executing",
                "action_logs": [
                    {"action": "click", "description": "Click the Submit button", "success": True}
                ],
                "dom_snapshot": {"text": "Accepted\nRuntime: 0 ms"},
            }
        )
    )
    assert out["status"] == "completed"
    assert "Accepted" in out["final_response"]
