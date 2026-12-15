"""
FastAPI REST API Routes for SalesAI SDR
=======================================
Exposes endpoints for pipeline execution, multi-turn memory query, approvals, lead management, and live chat.
"""

import json
import logging
import os
from typing import Dict, Any, Optional, Literal
from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field

from agents.orchestrator import SDROrchestratorAgent
from agents.base import call_llm, get_active_llm_config, get_last_llm_telemetry, parse_json_safely
from core.llm_router import get_router_status
from core.security import extract_client_ip, llm_rate_limiter, require_api_key
from database.db import get_db
from tools.email_tool import EmailTool
from tools.calendar_tool import CalendarTool

logger = logging.getLogger("salesai.api")

app = FastAPI(
    title="SalesAI SDR — Multi-Agent System API",
    description="Backend API for IIT Summer School '26 Capstone Project (Vinay Bhardwaj)",
    version="2.0.0"
)

_raw_origins = os.getenv(
    "ALLOWED_ORIGINS",
    "http://localhost:8000,http://127.0.0.1:8000,http://localhost:7860,http://127.0.0.1:7860",
)
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_credentials=("*" not in _allowed_origins),
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-API-Key"],
)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if os.getenv("ALLOW_IFRAME_EMBED") == "1" or os.getenv("SPACE_ID"):
        response.headers["Content-Security-Policy"] = "frame-ancestors 'self' https://huggingface.co https://*.hf.space"
    else:
        response.headers["X-Frame-Options"] = "DENY"
    return response


orchestrator = SDROrchestratorAgent()
db = get_db()
email_tool = EmailTool()
cal_tool = CalendarTool()


class PipelineRunRequest(BaseModel):
    company_name: str = Field(..., min_length=1, max_length=200)
    contact_name: Optional[str] = Field("Priya Sharma", max_length=150)
    contact_role: Optional[str] = Field("VP of Sales", max_length=150)
    contact_email: Optional[str] = Field(None, max_length=200)
    industry: Optional[str] = Field("B2B SaaS", max_length=150)
    website: Optional[str] = Field(None, max_length=300)
    stated_budget: Optional[str] = Field("$2,500 - $5,000 / month", max_length=150)
    notes: Optional[str] = Field("Raised $8M Series A; expanding SDR team from 10 to 40 reps.", max_length=2000)
    session_id: Optional[str] = Field(None, max_length=100)


class SessionQueryRequest(BaseModel):
    session_id: str = Field(..., min_length=1, max_length=100)
    query: str = Field(..., min_length=1, max_length=2000)


class ApprovalDecisionRequest(BaseModel):
    decision: Literal["APPROVE", "REJECT", "EDIT"]
    comments: Optional[str] = Field("", max_length=1000)
    reviewer: Optional[str] = Field("Sales Director", max_length=150)


class ChatMessageRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    mode: Optional[Literal["chat", "roleplay"]] = "chat"
    lead_context: Optional[Dict[str, Any]] = None


def _enforce_llm_rate_limit(request: Request) -> None:
    llm_rate_limiter.check(extract_client_ip(request))


@app.get("/")
def get_root():
    frontend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "index.html")
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path)
    return {"message": "SalesAI SDR Backend API is online.", "docs": "/docs"}


@app.get("/health")
def health_check():
    """Container and load-balancer liveness probe."""
    return {"status": "ok", "version": "2.0.0", "router": get_router_status()}


@app.get("/api/status")
def get_system_status():
    """Returns active AI model, router status, and last LLM telemetry."""
    provider, model, mode, reason = get_active_llm_config()
    return {
        "ai_provider": provider,
        "model": model,
        "execution_mode": mode,
        "reason": reason,
        "agents_count": 7,
        "tools_count": 6,
        "router": get_router_status(),
        "last_telemetry": get_last_llm_telemetry(),
    }


@app.post("/api/run-pipeline", dependencies=[Depends(require_api_key), Depends(_enforce_llm_rate_limit)])
def run_pipeline(req: PipelineRunRequest):
    """Executes the full SDR swarm workflow with parallel research, reflection, and telemetry."""
    try:
        report = orchestrator.run_full_pipeline(req.model_dump(), session_id=req.session_id)
        return {"success": True, "data": report}
    except HTTPException:
        raise
    except Exception as exc:
        logger.exception("Pipeline execution failed: %s", exc)
        raise HTTPException(status_code=500, detail="Pipeline execution failed. Check server logs for details.")


@app.post("/api/run-pipeline/stream", dependencies=[Depends(require_api_key), Depends(_enforce_llm_rate_limit)])
def stream_pipeline(req: PipelineRunRequest):
    """Stream real-time agent trace events and the final report via Server-Sent Events (SSE)."""
    payload = req.model_dump()

    def sse_generator():
        try:
            for item in orchestrator.run_full_pipeline_stream(payload, session_id=req.session_id):
                ev_name = item.get("event", "trace")
                data_json = json.dumps(item.get("data", {}), default=str)
                yield f"event: {ev_name}\ndata: {data_json}\n\n"
        except Exception as exc:
            logger.exception("SSE stream failed: %s", exc)
            err_json = json.dumps({"message": "Pipeline stream interrupted."})
            yield f"event: error\ndata: {err_json}\n\n"

    return StreamingResponse(
        sse_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/session-query", dependencies=[Depends(require_api_key), Depends(_enforce_llm_rate_limit)])
def query_session_memory(req: SessionQueryRequest):
    """Answers questions based on persistent SQLiteSession memory without re-running research."""
    return orchestrator.answer_session_query(req.session_id, req.query)


@app.get("/api/leads", dependencies=[Depends(require_api_key)])
def list_leads():
    """Returns all leads in CRM table."""
    return {"leads": db.get_all_leads()}


@app.get("/api/approvals", dependencies=[Depends(require_api_key)])
def get_pending_approvals():
    """Returns pending human approval tickets."""
    return {"pending_approvals": db.get_pending_approvals()}


@app.post("/api/approvals/{request_id}/decision", dependencies=[Depends(require_api_key)])
def resolve_approval(request_id: str, req: ApprovalDecisionRequest):
    """Handles Human-in-the-Loop APPROVE, REJECT, or EDIT actions with real database state changes."""
    dispatch_result = None
    ticket = next((x for x in db.get_pending_approvals() if x["id"] == request_id), None)
    if not ticket:
        raise HTTPException(status_code=404, detail="Approval request not found")
    payload = ticket.get("payload", {})
    success = db.resolve_approval(request_id, req.decision, req.comments or "", req.reviewer or "Sales Director")
    if not success:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if req.decision == "APPROVE":
        dispatch_result = email_tool.dispatch_email(
            to_email=payload.get("recipient_email") or payload.get("contact_email") or "unavailable",
            subject=payload.get("email_subject", "Approved SalesFlow AI Proposal"),
            body_text=payload.get("email_body", ""),
            approved=True
        )
        db.log_audit("HumanReviewer", "APPROVAL_GRANTED", "SUCCESS", f"Ticket {request_id} approved. Dispatch result: {dispatch_result.get('status')}")

        leads = [l for l in db.get_all_leads() if l["lead_id"] == ticket["lead_id"]]
        if leads:
            lead = leads[0]
            lead["pipeline_stage"] = "OUTREACH_DISPATCHED"
            lead["approval_status"] = "APPROVED"
            lead["next_action"] = "Await prospect response / follow-up touch 2"
            db.upsert_crm_lead(lead)

    elif req.decision == "REJECT":
        db.log_audit("HumanReviewer", "APPROVAL_REJECTED", "REJECTED", f"Ticket {request_id} rejected with comments: {req.comments}")
        leads = [l for l in db.get_all_leads() if l["lead_id"] == ticket["lead_id"]]
        if leads:
            lead = leads[0]
            lead["pipeline_stage"] = "REVISION_REQUIRED"
            lead["approval_status"] = "REJECTED"
            db.upsert_crm_lead(lead)

    return {
        "success": True,
        "request_id": request_id,
        "decision": req.decision,
        "dispatch_status": dispatch_result
    }


@app.get("/api/metrics", dependencies=[Depends(require_api_key)])
def get_metrics():
    """Returns pipeline metrics and KPI summary."""
    return db.get_pipeline_metrics()


@app.get("/api/audit-logs", dependencies=[Depends(require_api_key)])
def get_audit_logs():
    """Returns full agent execution audit trail."""
    return {"logs": db.get_audit_logs()}


@app.post("/api/chat", dependencies=[Depends(require_api_key), Depends(_enforce_llm_rate_limit)])
def handle_chat(req: ChatMessageRequest):
    """Interactive objection coach and live pitch roleplay."""
    if req.mode == "roleplay":
        system_prompt = """
You are a skeptical, time-pressured VP of Sales with 12 years of enterprise experience.
A sales rep is pitching you. Respond realistically, challenge their assumptions, and provide a brief coaching tip at the end.
Return JSON:
{
  "prospect_response": "Your in-character objection or response as a busy VP of Sales",
  "coaching_tip": "One actionable tactical tip for the rep on how to handle this objection"
}
"""
    else:
        system_prompt = """
You are an expert B2B Sales Coach & Objection Rebuttal Engine.
Provide a consultative, structured objection response using the Feel-Felt-Found or Boomerang framework.
Return JSON:
{
  "response": "Your structured consultative rebuttal and follow-up question"
}
"""
    raw, provider, model, mode = call_llm(req.message, system_prompt=system_prompt, temperature=0.3, json_mode=True)
    data = parse_json_safely(raw)
    data["provider"] = provider
    data["model"] = model
    data["mode"] = mode
    data["telemetry"] = get_last_llm_telemetry()
    return data
