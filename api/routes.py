"""
FastAPI REST API Routes for SalesAI SDR
=======================================
Exposes endpoints for pipeline execution, multi-turn memory query, approvals, lead management, and live chat.
"""

import os
from typing import Dict, Any, Optional
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, FileResponse
from pydantic import BaseModel

from agents.orchestrator import SDROrchestratorAgent
from agents.base import call_llm, get_active_llm_config
from database.db import get_db
from tools.email_tool import EmailTool
from tools.calendar_tool import CalendarTool

app = FastAPI(
    title="SalesAI SDR — Multi-Agent System API",
    description="Backend API for IIT Summer School '26 Capstone Project (Vinay Bhardwaj)",
    version="1.0.0"
)

# Enable CORS for local UI access
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

orchestrator = SDROrchestratorAgent()
db = get_db()
email_tool = EmailTool()
cal_tool = CalendarTool()


class PipelineRunRequest(BaseModel):
    company_name: str
    contact_name: Optional[str] = "Priya Sharma"
    contact_role: Optional[str] = "VP of Sales"
    contact_email: Optional[str] = None
    industry: Optional[str] = "B2B SaaS"
    website: Optional[str] = None
    stated_budget: Optional[str] = "$2,500 - $5,000 / month"
    notes: Optional[str] = "Raised $8M Series A; expanding SDR team from 10 to 40 reps."
    session_id: Optional[str] = None


class SessionQueryRequest(BaseModel):
    session_id: str
    query: str


class ApprovalDecisionRequest(BaseModel):
    decision: str  # "APPROVE" | "REJECT" | "EDIT"
    comments: Optional[str] = ""
    reviewer: Optional[str] = "Sales Director"


class ChatMessageRequest(BaseModel):
    message: str
    mode: Optional[str] = "chat"  # "chat" | "roleplay"
    lead_context: Optional[Dict[str, Any]] = None


@app.get("/")
def get_root():
    frontend_path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend", "index.html")
    if os.path.exists(frontend_path):
        return FileResponse(frontend_path)
    return {"message": "SalesAI SDR Backend API is online.", "docs": "/docs"}


@app.get("/api/status")
def get_system_status():
    """Returns the current active AI model, provider, and execution mode."""
    provider, model, mode, reason = get_active_llm_config()
    return {
        "ai_provider": provider,
        "model": model,
        "execution_mode": mode,
        "reason": reason,
        "agents_count": 6,
        "tools_count": 6
    }


@app.post("/api/run-pipeline")
def run_pipeline(req: PipelineRunRequest):
    """Executes the full 6-agent SDR swarm workflow with plan, act, evaluate loop."""
    try:
        report = orchestrator.run_full_pipeline(req.dict(), session_id=req.session_id)
        return {"success": True, "data": report}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/session-query")
def query_session_memory(req: SessionQueryRequest):
    """Answers questions based on persistent SQLiteSession memory without re-running research."""
    result = orchestrator.answer_session_query(req.session_id, req.query)
    return result


@app.get("/api/leads")
def list_leads():
    """Returns all leads in CRM table."""
    return {"leads": db.get_all_leads()}


@app.get("/api/approvals")
def get_pending_approvals():
    """Returns pending human approval tickets."""
    return {"pending_approvals": db.get_pending_approvals()}


@app.post("/api/approvals/{request_id}/decision")
def resolve_approval(request_id: str, req: ApprovalDecisionRequest):
    """Handles Human-in-the-Loop APPROVE, REJECT, or EDIT actions with real database state changes."""
    dispatch_result = None
    ticket = next((x for x in db.get_pending_approvals() if x["id"] == request_id), None)
    if not ticket:
        raise HTTPException(status_code=404, detail="Approval request not found")
    payload = ticket.get("payload", {})
    success = db.resolve_approval(request_id, req.decision, req.comments, req.reviewer)
    if not success:
        raise HTTPException(status_code=404, detail="Approval request not found")
    if req.decision == "APPROVE":
        # Execute approved email dispatch via EmailTool
        dispatch_result = email_tool.dispatch_email(
            to_email=payload.get("recipient_email") or payload.get("contact_email") or "unavailable",
            subject=payload.get("email_subject", "Approved SalesFlow AI Proposal"),
            body_text=payload.get("email_body", ""),
            approved=True
        )
        db.log_audit("HumanReviewer", "APPROVAL_GRANTED", "SUCCESS", f"Ticket {request_id} approved. Dispatch result: {dispatch_result.get('status')}")
        
        # Update CRM Lead Stage to OUTREACH_DISPATCHED
        leads = [l for l in db.get_all_leads() if l["lead_id"] == ticket["lead_id"]]
        if leads:
            lead = leads[0]; lead["pipeline_stage"] = "OUTREACH_DISPATCHED"; lead["approval_status"] = "APPROVED"; lead["next_action"] = "Await prospect response / follow-up touch 2"; db.upsert_crm_lead(lead)

    elif req.decision == "REJECT":
        db.log_audit("HumanReviewer", "APPROVAL_REJECTED", "REJECTED", f"Ticket {request_id} rejected with comments: {req.comments}")
        leads = [l for l in db.get_all_leads() if l["lead_id"] == ticket["lead_id"]]
        if leads:
            lead = leads[0]; lead["pipeline_stage"] = "REVISION_REQUIRED"; lead["approval_status"] = "REJECTED"; db.upsert_crm_lead(lead)

    return {
        "success": True,
        "request_id": request_id,
        "decision": req.decision,
        "dispatch_status": dispatch_result
    }


@app.get("/api/metrics")
def get_metrics():
    """Returns pipeline metrics and KPI summary."""
    return db.get_pipeline_metrics()


@app.get("/api/audit-logs")
def get_audit_logs():
    """Returns full agent execution audit trail."""
    return {"logs": db.get_audit_logs()}


@app.post("/api/chat")
def handle_chat(req: ChatMessageRequest):
    """Interactive objection coach and live pitch roleplay."""
    if req.mode == "roleplay":
        system_prompt = """
You are a skeptical, time-pressured VP of Sales with 12 years of enterprise experience.
A sales rep is pitching you. Respond realistically, challenge their assumptions, and provide a brief coaching tip at the end.
Format:
{
  "prospect_response": "Your in-character objection or response as a busy VP of Sales",
  "coaching_tip": "One actionable tactical tip for the rep on how to handle this objection"
}
"""
    else:
        system_prompt = """
You are an expert B2B Sales Coach & Objection Rebuttal Engine.
Provide a consultative, structured objection response using the Feel-Felt-Found or Boomerang framework.
Format:
{
  "response": "Your structured consultative rebuttal and follow-up question"
}
"""
    raw, provider, model, mode = call_llm(req.message, system_prompt=system_prompt, temperature=0.3)
    from agents.base import parse_json_safely
    data = parse_json_safely(raw)
    data["provider"] = provider
    data["model"] = model
    data["mode"] = mode
    return data
