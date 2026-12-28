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
