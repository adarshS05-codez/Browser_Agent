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
    """Risk-based guard: safe actions pass; only send/delete/submit/purchase prompt."""
    # High-risk actions must require approval
    assert is_sensitive_step({"action": "send_message", "description": "Send WhatsApp"})
    assert is_sensitive_step({"action": "click", "params": {"text": "Send"}, "description": "Send email"})
    assert is_sensitive_step({"action": "click", "params": {"text": "Submit"}, "description": "Submit form"})
    assert is_sensitive_step({"action": "click", "params": {"text": "Delete"}, "description": "Delete email"})
    assert is_sensitive_step({"action": "click", "params": {"text": "Pay Now"}, "description": "Complete payment"})

    # Safe actions (open, switch, search, read, draft, fill forms, type) must NOT prompt
    assert not is_sensitive_step({"action": "open_tab", "description": "Open Google"})
    assert not is_sensitive_step({"action": "click", "params": {"text": "Compose"}, "description": "Open Compose email draft"})
    assert not is_sensitive_step({"action": "type", "params": {"text": "hello"}, "description": "Write email body"})
    assert not is_sensitive_step({"action": "extract_data", "description": "Collect data from tab"})


def test_on_demand_export_generation(tmp_path, monkeypatch):
    """Files are only generated when explicitly requested (PDF/Excel/CSV)."""
    import app.services.export_service as export_mod

    monkeypatch.setattr(export_mod, "GENERATED_FILES_DIR", tmp_path)

    assert export_mod.detect_requested_output_format("Summarize my Gmail inbox") == "none"
    assert export_mod.detect_requested_output_format("Collect jobs and create a PDF report") == "pdf"
    assert export_mod.detect_requested_output_format("Compare prices in an Excel sheet") == "excel"
    assert export_mod.detect_requested_output_format("Export these emails to csv") == "csv"

    assert export_mod.generate_report_file("none", "T", "S", [], 1, 1) is None

    pdf_meta = export_mod.generate_report_file(
        "pdf",
        "Job Report",
        "Found 2 roles.",
        [{"Company": "Acme", "Role": "SWE"}],
        user_id=1,
        task_id=50,
    )
    assert pdf_meta["format"] == "pdf"
    assert (tmp_path / pdf_meta["filename"]).exists()

    xlsx_meta = export_mod.generate_report_file(
        "excel",
        "Comparison",
        "Compared 2 products.",
        [{"Site": "Amazon", "Price": "999"}],
        user_id=1,
        task_id=51,
    )
    assert xlsx_meta["format"] == "excel"
    assert (tmp_path / xlsx_meta["filename"]).exists()

    # Regression: 15 rows with 37 distinct heterogeneous keys & long text must NOT crash ReportLab
    noisy_items = []
    for i in range(15):
        row = {
            "Sender": f"recruiter{i}@sprinklr.com",
            "Subject": f"Sprinklr Role #{i} " + ("details " * 25),
            "Date": f"Jul {i + 1}",
            f"extra_key_{i * 2}": "val_a",
            f"extra_key_{i * 2 + 1}": "val_b",
        }
        noisy_items.append(row)

    wide_pdf = export_mod.generate_report_file(
        "pdf",
        "Sprinklr Emails",
        "Found 15 Sprinklr emails.",
        noisy_items,
        user_id=1,
        task_id=52,
    )
    assert wide_pdf["format"] == "pdf"
    assert (tmp_path / wide_pdf["filename"]).exists()
    assert wide_pdf["size_bytes"] > 500


def test_multi_tab_research_orchestration(monkeypatch):
    """Research node inspects multiple matching tabs and creates Excel only if asked."""
    import app.agents.nodes as nodes_mod
    from app.core.websocket_manager import ws_manager
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ws_manager, "is_extension_connected", lambda _uid: True)

    async def fake_ui(_uid, _payload):
        return None

    monkeypatch.setattr(ws_manager, "send_to_ui", fake_ui)

    inspected_tabs = []

    async def fake_send_cmd(user_id, action, tab_id=None, params=None):
        inspected_tabs.append(tab_id)
        return {
            "success": True,
            "dom": {
                "title": f"Tab {tab_id}",
                "url": f"https://example.com/{tab_id}",
                "text": f"Sample content {tab_id}",
                "structured_items": [{"Item": f"Product {tab_id}", "Price": "$10"}],
            },
        }

    monkeypatch.setattr(nodes_mod.extension_service, "send_command", fake_send_cmd)

    async def fake_analyze(command_text, tab_snapshots):
        return {
            "title": "Amazon vs Flipkart",
            "summary": f"Compared {len(tab_snapshots)} tabs.",
            "items": [{"Tab": "Amazon", "Price": "100"}, {"Tab": "Flipkart", "Price": "95"}],
        }

    monkeypatch.setattr(nodes_mod, "analyze_multi_tab_content", fake_analyze)

    tabs = [
        {"id": 1, "title": "Amazon Laptop", "url": "https://amazon.in/laptop", "active": False},
        {"id": 2, "title": "Flipkart Laptop", "url": "https://flipkart.com/laptop", "active": True},
        {"id": 3, "title": "Pukku AI", "url": "http://localhost:5173/agent", "active": False},
    ]

    # Without file request -> no generated_file
    out_text = asyncio.run(
        nodes_mod.research_agent_node(
            {
                "user_id": 1,
                "task_id": 200,
                "command_text": "compare amazon and flipkart tabs",
                "tabs": tabs,
                "requested_output_format": "none",
            }
        )
    )
    assert inspected_tabs == [1, 2]
    assert out_text["status"] == "completed"
    assert out_text["generated_file"] is None
    assert "Compared 2 tabs" in out_text["final_response"]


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

    calls = {"type": 0, "hide_cursor": 0}

    async def fake_send_cmd(**kwargs):
        action = kwargs.get("action", "type")
        calls[action] = calls.get(action, 0) + 1
        return {"success": False, "error": "Monaco verification failed"}

    monkeypatch.setattr(nodes_mod.extension_service, "send_command", fake_send_cmd)

    result = asyncio.run(
        agent_graph.ainvoke(
            {"user_id": 1, "task_id": 101, "command_text": "write code on leetcode", "target_tab_id": 42}
        )
    )
    assert calls["type"] == 3  # 1 initial + 2 retries
    assert calls["hide_cursor"] == 1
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
            "1.3.0",
            ["debugger", "verify_editor_text", "monaco_multi_strategy", "debug_telemetry", "side_panel", "extract_data"],
        )
        assert not mgr.is_extension_outdated(7)
        removed = await mgr.disconnect_extension(7, websocket=old_ws)
        assert removed is False
        assert mgr.is_extension_connected(7) is True
        assert mgr.get_extension_version(7) == "1.3.0"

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


def test_active_task_controller_pause_modify_stop():
    """ActiveTaskController supports pause, resume, mid-task modify, and stop."""
    from app.services.task_control import ActiveTaskController

    ctrl = ActiveTaskController()
    ctrl.register(task_id=501, user_id=9)

    # Wrong user cannot control another user's task
    assert ctrl.pause(501, user_id=1) is False
    assert ctrl.pause(501, user_id=9) is True
    assert ctrl.resume(501, user_id=9) is True

    assert ctrl.queue_modification(501, user_id=9, instruction="Also include startups") is True
    assert ctrl.pop_modification(501) == "Also include startups"
    assert ctrl.pop_modification(501) is None

    assert ctrl.stop(501, user_id=9) is True
    assert ctrl.is_stopped(501) is True
    ctrl.unregister(501)
    assert ctrl.get(501) is None


def test_search_ask_mode_does_not_touch_chrome_tabs(monkeypatch):
    """Informational questions route to mode='ask' without calling refresh_tabs."""
    import app.agents.nodes as nodes_mod
    from app.core.config import get_settings
    from app.core.websocket_manager import ws_manager

    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    monkeypatch.setattr(ws_manager, "is_extension_connected", lambda _uid: True)

    called = {"refresh": 0}

    async def fake_refresh(_uid):
        called["refresh"] += 1
        return []

    monkeypatch.setattr(nodes_mod.extension_service, "refresh_tabs", fake_refresh)

    class FakeResp:
        content = '{"route": "direct_reply", "reasoning": "general knowledge", "direct_reply_text": "Decorators wrap functions in Python."}'

    class FakeLLM:
        def __init__(self, **_kw):
            pass

        async def ainvoke(self, _msgs):
            return FakeResp()

    monkeypatch.setattr(nodes_mod, "ChatGroq", FakeLLM)

    out = asyncio.run(
        nodes_mod.supervisor_node(
            {"user_id": 1, "task_id": 502, "command_text": "Python mein decorators kya hote hain?"}
        )
    )
    assert out["route"] == "direct_reply"
    assert out["mode"] == "ask"
    assert called["refresh"] == 0
    assert "Decorators" in out["final_response"]


def test_signup_strong_password_validation():
    """SignupRequest enforces >=8 chars and at least one numeric digit."""
    from pydantic import ValidationError
    from app.schemas.auth_schema import SignupRequest

    # Too short
    with pytest.raises(ValidationError):
        SignupRequest(full_name="Test User", email="test@example.com", password="abc12")

    # Missing digit
    with pytest.raises(ValidationError):
        SignupRequest(full_name="Test User", email="test@example.com", password="onlyletters")

    # Valid strong password
    req = SignupRequest(full_name="Test User", email="test@example.com", password="px#Qszxza1")
    assert req.password == "px#Qszxza1"


def test_search_filter_never_prompts_and_stop_cancels_approval(monkeypatch):
    """Search/filter clicks never ask approval, and stop cancels pending approvals."""
    from types import SimpleNamespace
    from app.core.websocket_manager import ws_manager
    from app.executor.approval_manager import ApprovalManager
    from app.services.task_service import TaskService

    assert not is_sensitive_step(
        {
            "action": "click",
            "params": {"text": "Submit search"},
            "description": "Search companies on site",
            "requires_approval": True,
        }
    )

    mgr = ApprovalManager()
    monkeypatch.setattr(ws_manager, "send_to_ui", lambda _uid, _p: asyncio.sleep(0))

    async def run_cancel():
        wait_task = asyncio.create_task(
            mgr.request_approval(user_id=1, task_id=88, step={"description": "Send"})
        )
        await asyncio.sleep(0.02)
        assert mgr.cancel_for_task(88) == 1
        decision = await wait_task
        assert decision["approved"] is False
        assert "stopped" in decision["note"].lower()

    asyncio.run(run_cancel())

    # Orphaned DB task stop succeeds cleanly even when not live in active_task_controller
    svc = TaskService()
    fake_task = SimpleNamespace(id=45, user_id=1, status="queued", final_response=None)

    async def fake_set_status(_db, _uid, _tid, new_status, final_response=None):
        fake_task.status = new_status
        fake_task.final_response = final_response
        return fake_task

    monkeypatch.setattr(svc, "_set_task_status_in_db", fake_set_status)
    res = asyncio.run(svc.stop_task(db=None, user_id=1, task_id=45))
    assert res == {"ok": True, "task_id": 45, "status": "aborted"}
    assert fake_task.status == "aborted"


def test_response_node_synthesizes_info_for_general_queries(monkeypatch):
    """Browser queries asking for information synthesize extracted page content instead of only step count."""
    import app.agents.nodes as nodes_mod
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")

    async def fake_analyze(command_text, tab_snapshots):
        return {
            "title": "YC Startups",
            "summary": "Found 2 fresher AI roles at YC startups.",
            "items": [{"Company": "Acme AI", "Role": "New Grad SWE"}],
        }

    monkeypatch.setattr(nodes_mod, "analyze_multi_tab_content", fake_analyze)
    monkeypatch.setattr(nodes_mod, "generate_contextual_suggestions", lambda **_kw: asyncio.sleep(0, result=[]))

    out = asyncio.run(
        response_node(
            {
                "task_id": 77,
                "user_id": 1,
                "mode": "automation",
                "status": "executing",
                "command_text": "open yc startups and give me fresher jobs on ai",
                "requested_output_format": "none",
                "action_logs": [
                    {"action": "open_tab", "description": "Open YC", "success": True},
                    {"action": "extract_data", "description": "Extract listings", "success": True},
                ],
                "dom_snapshot": {"title": "YC Jobs", "url": "https://ycombinator.com/jobs", "text": "Acme AI New Grad"},
            }
        )
    )
    assert out["status"] == "completed"
    assert "Found 2 fresher AI roles" in out["final_response"]
    assert len(out["collected_data"]) == 1


def test_create_and_start_task_broadcasts_and_prunes(monkeypatch):
    """create_and_start_task creates the task, broadcasts task_status via send_to_ui, and schedules pipeline."""
    from datetime import datetime, timezone
    from types import SimpleNamespace
    from app.core.websocket_manager import ws_manager
    from app.schemas.task_schema import TaskCreateRequest
    from app.services.task_service import TaskService

    sent = []

    async def fake_send_to_ui(uid, payload):
        sent.append((uid, payload))

    monkeypatch.setattr(ws_manager, "send_to_ui", fake_send_to_ui)

    svc = TaskService()

    async def fake_pipeline(**_kwargs):
        return None

    monkeypatch.setattr(svc, "_run_task_pipeline", fake_pipeline)

    class FakeResult:
        def all(self):
            return [(1,)]

    class FakeDB:
        def __init__(self):
            self.added = None

        def add(self, obj):
            obj.id = 99
            obj.plan_steps = []
            obj.action_logs = []
            now = datetime.now(timezone.utc)
            obj.created_at = now
            obj.updated_at = now
            self.added = obj

        async def flush(self):
            return None

        async def refresh(self, _obj):
            return None

        async def execute(self, _stmt):
            return FakeResult()

        async def commit(self):
            return None

    res = asyncio.run(
        svc.create_and_start_task(
            db=FakeDB(),
            user_id=1,
            payload=TaskCreateRequest(command_text="open google", input_mode="text"),
        )
    )
    assert res.id == 99
    assert sent and sent[0][1]["type"] == "task_status"
    assert sent[0][1]["status"] == "queued"


def test_resilient_json_extraction_and_planner_retry(monkeypatch):
    """extract_json_object handles trailing commas/multiple blocks; planner retries and hides raw parser errors."""
    import app.agents.specialists.browser_agent as planner_mod
    from app.utils.json_utils import extract_json_object

    # Multiple blocks + trailing comma + markdown prose
    messy = 'Sure! ```json\n{"steps": [{"action": "open_tab", "params": {"url": "https://ycombinator.com",},}],}\n``` Extra: {"ignored": 1}'
    parsed = extract_json_object(messy)
    assert parsed["steps"][0]["action"] == "open_tab"

    # Planner recovers on 2nd attempt after broken JSON on 1st attempt
    settings = get_settings()
    monkeypatch.setattr(settings, "GROQ_API_KEY", "test-key")
    attempts = {"count": 0}

    class FakeResp:
        def __init__(self, content):
            self.content = content

    class FlakyLLM:
        def __init__(self, **_kw):
            pass

        async def ainvoke(self, _msgs):
            attempts["count"] += 1
            if attempts["count"] == 1:
                return FakeResp('{"steps": [invalid json here')
            return FakeResp('{"steps": [{"action": "open_tab", "params": {"url": "https://workatastartup.com"}, "description": "Open YC"}]}')

    monkeypatch.setattr(planner_mod, "ChatGroq", FlakyLLM)
    steps = asyncio.run(
        plan_browser_steps("open yc startups", [], {}, task_id=300)
    )
    assert attempts["count"] == 2
    assert steps[0]["action"] == "open_tab"

    # If all retries produce invalid JSON, PlanningError message must NOT expose raw JSON line/col details
    class BrokenLLM:
        def __init__(self, **_kw):
            pass

        async def ainvoke(self, _msgs):
            return FakeResp("not valid json at all")

    monkeypatch.setattr(planner_mod, "ChatGroq", BrokenLLM)
    with pytest.raises(PlanningError) as exc_info:
        asyncio.run(plan_browser_steps("open yc startups", [], {}, task_id=301))
    assert "Expecting" not in str(exc_info.value)
    assert "line " not in str(exc_info.value)
