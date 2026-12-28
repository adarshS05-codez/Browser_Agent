"""Unit tests for core backend utilities, Neon URL parsing, evaluator, and FastAPI app."""

from fastapi.testclient import TestClient

from app.browser.browser_tools import is_sensitive_step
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
