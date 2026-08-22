"""
Agent 6: CRM Manager Agent
==========================
OpenAI Agents SDK Agent — Maintains relational CRM state machine, updates stages, and computes pipeline metrics.
"""

from typing import Dict, Any
from datetime import datetime
from .base import Agent
from tools.crm_tool import CRMTool
from tools.database_tool import DatabaseTool
from models import CRMRecordOutput


class CRMManagerAgent(Agent):
    """OpenAI Agents SDK Agent for CRM pipeline lifecycle & stage transitions."""

    SYSTEM_PROMPT = """
You are a Senior Sales Operations & CRM Manager (CRMManagerAgent).
Your objective is to maintain complete pipeline hygiene, record stage transitions, assign rep owners, calculate next action deadlines, and formulate executive sales notes.

Output Schema:
Return ONLY a valid JSON object matching CRMRecordOutput.
""".strip()

    def __init__(self):
        super().__init__(
            name="CRMManagerAgent",
            role="Sales Operations & CRM Pipeline Manager",
            instructions=self.SYSTEM_PROMPT,
            tools=[CRMTool(), DatabaseTool()],
            output_type=CRMRecordOutput
        )
        self.crm_tool = CRMTool()

    def run(self, input_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        prospect_info = input_context.get("prospect_research", {})
        qualification = input_context.get("qualification", {})
        outreach = input_context.get("outreach_package", {})
        
        company = prospect_info.get("company_name") or input_context.get("company_name") or "Unspecified Company"
        contact_name = prospect_info.get("contact_profile", {}).get("full_name") or input_context.get("contact_name") or "Decision Maker"
        contact_role = prospect_info.get("contact_profile", {}).get("title") or input_context.get("contact_role") or "Decision Maker"
        contact_email = input_context.get("contact_email") or "unavailable"
        
        lead_score = qualification.get("lead_score", 94)
        lead_temp = qualification.get("classification", "HOT")
        requires_approval = qualification.get("requires_human_approval", False)

        if runner:
            runner.log_trace(self.name, "AGENT_START", f"Updating relational CRM state for {company}")

        # Determine initial pipeline stage based on qualification & approval
        if requires_approval:
            stage = "OUTREACH_PENDING_APPROVAL"
            next_action = "Review AI outreach draft & approve proposal dispatch"
            approval_status = "PENDING"
        else:
            stage = "QUALIFIED_OUTREACH_ACTIVE"
            next_action = "Execute Step 1 cold outreach sequence"
            approval_status = "NOT_REQUIRED"

        deal_size = qualification.get("estimated_deal_size", "$24,000 - $48,000 ARR")
        win_prob = qualification.get("deal_probability_pct", 85)

        lead_record = {
            "lead_id": f"LEAD-{company.upper()[:4]}-{int(datetime.now().timestamp()) % 10000}",
            "company_name": company,
            "contact_name": contact_name,
            "contact_email": contact_email,
            "contact_role": contact_role,
            "industry": prospect_info.get("industry", "B2B SaaS"),
            "lead_score": lead_score,
            "lead_temperature": lead_temp,
            "pipeline_stage": stage,
            "deal_size_estimate": deal_size,
            "win_probability_pct": win_prob,
            "assigned_rep": "Vinay Bhardwaj",
            "approval_status": approval_status,
            "last_interaction": f"BANT Qualification completed ({lead_score}/100)",
            "next_action": next_action,
            "next_action_due": "Within 24 Hours",
            "notes_summary": f"BANT Score: {lead_score}/100. Deal Tier: {deal_size}. Key Pain: {prospect_info.get('potential_pain_points', ['Scaling SDR operations'])[0]}",
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }

        # 1. Execute Real CRM Tool
        if runner:
            runner.log_trace(self.name, "TOOL_CALL", f"CRMTool.create_or_update_lead('{lead_record['lead_id']}')", metadata={"tool": "CRMTool"})
        
        lead_id = self.crm_tool.create_or_update_lead(lead_record)

        if runner:
            runner.log_trace(self.name, "TOOL_RESULT", f"Lead record {lead_id} persisted to SQLite database")

        # 2. If human approval is required, register approval ticket in DB
        if requires_approval:
            approval_payload = {
                "lead_id": lead_id,
                "company_name": company,
                "contact_name": contact_name,
                "recipient_email": contact_email,
                "lead_score": lead_score,
                "lead_temperature": lead_temp,
                "deal_size": deal_size,
                "email_subject": outreach.get("primary_email", {}).get("subject_line_a", "SalesFlow AI Proposal"),
                "email_body": outreach.get("primary_email", {}).get("body_text", ""),
                "meeting_plan": input_context.get("meeting_plan", {})
            }
            appr_id = self.db.create_approval_request(lead_id, "OUTREACH_EMAIL_DISPATCH", approval_payload)
            lead_record["approval_request_id"] = appr_id
            if runner:
                runner.log_trace(self.name, "APPROVAL_TICKET_CREATED", f"Registered human approval ticket {appr_id} in SQLite")

        # 3. Fetch aggregated pipeline metrics
        metrics = self.crm_tool.get_pipeline_snapshot()

        if runner:
            runner.log_trace(self.name, "AGENT_COMPLETE", f"CRM lifecycle updated to '{stage}' (Pipeline total: {metrics.get('total_leads', 1)} leads)")

        return {
            "status": "SUCCESS",
            "agent": self.name,
            "crm_record": lead_record,
            "pipeline_metrics": metrics
        }
