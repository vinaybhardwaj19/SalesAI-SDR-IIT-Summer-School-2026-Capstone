"""Security, LLM Router, SSE Streaming, and API Hardening Tests."""
import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from api.routes import app
from agents.orchestrator import SDROrchestratorAgent
from core.llm_router import get_router_status, route_llm_call
from core.security import (
    SlidingWindowRateLimiter,
    require_api_key,
    validate_public_http_url,
)
from tools.email_tool import EmailTool
from tools.web_research import WebResearchTool


def _fake_request(headers=None):
    raw_headers = [(k.lower().encode(), v.encode()) for k, v in (headers or {}).items()]
    return Request({"type": "http", "headers": raw_headers, "client": ("1.2.3.4", 12345)})


@pytest.mark.parametrize(
    "bad_url",
    [
        "http://127.0.0.1:8000/api/leads",
        "http://localhost/admin",
        "http://169.254.169.254/latest/meta-data/",
        "file:///etc/passwd",
        "ftp://example.com/data",
    ],
)
def test_ssrf_blocks_non_public_urls(bad_url):
    with pytest.raises(ValueError):
        validate_public_http_url(bad_url)


def test_web_research_tool_blocks_internal_url():
    tool = WebResearchTool()
    meta = tool.extract_website_metadata("http://127.0.0.1:8000/api/leads")
    assert meta["status"] == "BLOCKED_UNSAFE_URL"


def test_rate_limiter_enforces_429():
    limiter = SlidingWindowRateLimiter(max_requests=2, window_sec=60)
    limiter.check("203.0.113.10")
    limiter.check("203.0.113.10")
    with pytest.raises(HTTPException) as exc:
        limiter.check("203.0.113.10")
    assert exc.value.status_code == 429
    assert "Retry-After" in exc.value.headers


def test_api_key_enforced_when_configured(monkeypatch):
    monkeypatch.setenv("SALESAI_API_KEY", "super-secret-demo-key")
    with pytest.raises(HTTPException) as exc:
        require_api_key(_fake_request())
    assert exc.value.status_code == 401

    require_api_key(_fake_request({"X-API-Key": "super-secret-demo-key"}))
    require_api_key(_fake_request({"Authorization": "Bearer super-secret-demo-key"}))


def test_llm_router_falls_back_cleanly_without_keys(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    res = route_llm_call("Test prompt", json_mode=True)
    assert res.provider == "LocalEngine"
    assert res.execution_mode == "DEMO_FALLBACK_MODE"
    assert res.latency_ms >= 0
    assert res.tokens_estimate >= 1
    assert isinstance(res.fallback_chain, list)


def test_router_status_never_uses_deprecated_llama_model():
    status = get_router_status()
    assert status["models"]["groq_standard"] == "llama-3.3-70b-versatile"
    assert status["models"]["gemini_standard"] == "gemini-2.5-flash"


def test_email_tool_html_escapes_script_payload():
    tool = EmailTool()
    rendered = tool.format_branded_html("Hi <script>alert(1)</script>", "Ada", sender_name="<b>Rep</b>")
    assert "<script>" not in rendered
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in rendered


def test_api_health_and_auth_routes(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    monkeypatch.setenv("SALESAI_API_KEY", "ci-test-secret")
    client = TestClient(app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json()["status"] == "ok"

    r_unauth = client.get("/api/leads")
    assert r_unauth.status_code == 401

    r_auth = client.get("/api/leads", headers={"X-API-Key": "ci-test-secret"})
    assert r_auth.status_code == 200
    assert "leads" in r_auth.json()


def test_orchestrator_parallel_telemetry_and_sse_stream(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    orch = SDROrchestratorAgent()
    events = list(
        orch.run_full_pipeline_stream(
            {
                "company_name": "Acme Cloud",
                "contact_name": "Ada Lovelace",
                "contact_role": "VP Sales",
                "industry": "B2B SaaS",
                "stated_budget": "$5,000/month",
                "notes": "Scaling SDR team cleanly.",
            }
        )
    )
    event_types = [e["event"] for e in events]
    assert "trace" in event_types
    assert event_types[-1] == "complete"
    report = events[-1]["data"]
    assert "llm_telemetry" in report
    assert report["llm_telemetry"]["total_calls"] >= 1
    assert report["session_id"].startswith("SESS-")
    assert report["report_id"].startswith("REP-")


def test_parse_deal_value_usd_and_pipeline_metrics_sum(tmp_path):
    from database.db import DatabaseManager, _parse_deal_value_usd

    assert _parse_deal_value_usd("$15k-$35k") == 25000
    assert _parse_deal_value_usd("$120k") == 120000
    assert _parse_deal_value_usd("$1.2M") == 1200000
    assert _parse_deal_value_usd("") == 0

    db_file = tmp_path / "metrics_test.db"
    mgr = DatabaseManager(db_path=str(db_file))
    mgr.upsert_crm_lead({
        "lead_id": "L-1",
        "company_name": "Alpha",
        "contact_name": "A",
        "lead_score": 90,
        "lead_temperature": "HOT",
        "pipeline_stage": "QUALIFIED",
        "deal_size_estimate": "$15k-$35k",
    })
    mgr.upsert_crm_lead({
        "lead_id": "L-2",
        "company_name": "Beta",
        "contact_name": "B",
        "lead_score": 70,
        "lead_temperature": "WARM",
        "pipeline_stage": "QUALIFIED",
        "deal_size_estimate": "$120k",
    })
    metrics = mgr.get_pipeline_metrics()
    assert metrics["total_leads"] == 2
    assert metrics["total_pipeline_value_estimate"] == "$145,000"


def test_email_writer_incorporates_revision_feedback(monkeypatch):
    monkeypatch.setenv("MODEL_PROVIDER", "local")
    from agents.email_writer import EmailWriterAgent

    writer = EmailWriterAgent()
    out = writer.run({
        "company_name": "Orbit Health",
        "contact_name": "Meera Nair",
        "qualification": {"lead_score": 88, "classification": "HOT"},
        "revision_feedback": "Emphasize HIPAA compliance ROI",
    })
    primary = out["outreach_package"]["primary_email"]
    assert primary["revision_applied"] is True
    assert "Emphasize HIPAA compliance ROI" in primary["body_text"]
