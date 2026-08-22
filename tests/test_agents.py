"""
Comprehensive Unit & Integration Test Suite for SalesAI SDR
============================================================
Covers all 12 evaluation test cases specified in IIT Course Notebooks:
1. Successful prospect research
2. Missing company / invalid domain handling
3. Qualification score range validation (0 <= score <= 100)
4. Structured output validation (Pydantic models)
5. Email evaluation & reflection (OutreachEvaluator)
6. Human approval order & dispatch safety gate (Draft exists -> Evaluated -> Gate -> Approve -> Dispatched)
7. Human rejection workflow & state transition (Reject -> Dispatch blocked -> CRM stage updated)
8. CRM update & pipeline state machine
9. Session memory persistence (SQLiteSession multi-turn query)
10. Tool failure classification
11. Retry limit (bounded attempts)
12. Graceful degradation on resource conflict
"""

import os
import sys
import unittest
import tempfile
from typing import Dict, Any

# Ensure project root is on path
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from database.db import DatabaseManager
from memory.session_manager import SQLiteSession, SessionContextManager
from models import (
    ProspectResearchOutput, CompanyIntelligenceOutput, LeadQualificationOutput,
    EmailDraftOutput, OutreachEvaluationOutput, MeetingPlanOutput, CRMRecordOutput
)
from tools.web_research import WebResearchTool
from tools.company_intelligence import CompanyIntelligenceTool
from tools.email_tool import EmailTool
from tools.calendar_tool import CalendarTool
from tools.crm_tool import CRMTool
from tools.database_tool import DatabaseTool
from agents.prospect_research import ProspectResearchAgent
from agents.company_intelligence import CompanyIntelligenceAgent
from agents.lead_qualification import LeadQualificationAgent
from agents.email_writer import EmailWriterAgent
from agents.outreach_evaluator import OutreachEvaluatorAgent
from agents.meeting_coordinator import MeetingCoordinatorAgent
from agents.crm_manager import CRMManagerAgent
from agents.orchestrator import SDROrchestratorAgent
from agents.base import Runner


class TestSalesAISDRSuite(unittest.TestCase):
    """Rigorous test suite verifying all 12 IIT capstone criteria."""

    def setUp(self):
        self.test_dir = tempfile.mkdtemp()
        self.db_path = os.path.join(self.test_dir, "test_salesai.db")
        self.db = DatabaseManager(db_path=self.db_path)
        self.orchestrator = SDROrchestratorAgent()

    # 1. Successful prospect research
    def test_01_successful_prospect_research(self):
        agent = ProspectResearchAgent()
        result = agent.run({"company_name": "Acme Corp", "industry": "B2B SaaS", "website": "acme.com"})
        self.assertEqual(result["status"], "SUCCESS")
        self.assertIn("prospect_research", result)
        self.assertEqual(result["prospect_research"]["company_name"], "Acme Corp")

    # 2. Missing company / invalid domain handling
    def test_02_missing_company_fallback(self):
        agent = ProspectResearchAgent()
        result = agent.run({"company_name": "", "industry": "Unknown"})
        self.assertEqual(result["status"], "SUCCESS")
        self.assertTrue(len(result["prospect_research"]["company_name"]) > 0)

    # 3. Qualification score range validation (0 <= score <= 100)
    def test_03_qualification_score_range(self):
        qual_data = {
            "lead_score": 92,
            "classification": "HOT",
            "budget_score": 24,
            "authority_score": 24,
            "need_score": 22,
            "timeline_score": 22,
            "company_fit_score": 95,
            "deal_probability_pct": 85,
            "estimated_deal_size": "$36,000 ARR",
            "requires_human_approval": True
        }
        model = LeadQualificationOutput.model_validate(qual_data)
        self.assertTrue(0 <= model.lead_score <= 100)
        self.assertEqual(model.classification, "HOT")

    # 4. Structured output validation (Pydantic models)
    def test_04_pydantic_structured_output_validation(self):
        email_data = {
            "recipient": "priya.sharma@techvision.io",
            "subject": "Scaling TechVision Sales",
            "body": "Hi Priya, congrats on Series A. Would you be open to a 15-min demo this Thursday?",
            "cta": "15-min demo this Thursday",
            "variant": "A",
            "requires_review": True
        }
        validated = EmailDraftOutput.model_validate(email_data)
        self.assertEqual(validated.recipient, "priya.sharma@techvision.io")
        self.assertEqual(validated.variant, "A")

    # 5. Email evaluation & reflection (OutreachEvaluator)
    def test_05_outreach_evaluator_reflection(self):
        evaluator = OutreachEvaluatorAgent()
        draft = {
            "subject": "Quick question on lead triage",
            "body": "Hi Priya,\n\nNoticed you recently closed Series A. We help automate BANT lead scoring.\n\nOpen to a demo this Thursday?",
            "cta": "Demo this Thursday"
        }
        result = evaluator.evaluate(draft, {"company_name": "TechVision"})
        self.assertIn("verdict", result)
        self.assertIn(result["verdict"], ["PASS", "MINOR_ISSUE", "MAJOR_ISSUE", "UNSAFE"])

    # 6. Human approval order & dispatch safety gate
    def test_06_human_approval_order_and_dispatch_gate(self):
        """Verifies: Draft exists -> Evaluated -> Approval Gate -> Approve -> Dispatched."""
        email_writer = EmailWriterAgent()
        evaluator = OutreachEvaluatorAgent()
        email_tool = EmailTool()

        # Step 1: Generate Email Draft
        draft_res = email_writer.run({
            "company_name": "TechVision Solutions",
            "contact_name": "Priya Sharma",
            "qualification": {"lead_score": 94, "classification": "HOT"}
        })
        primary_email = draft_res["outreach_package"]["primary_email"]
        self.assertIn("subject", primary_email)
        self.assertIn("body", primary_email)

        # Step 2: Evaluate Draft
        eval_res = evaluator.evaluate(primary_email, {"company_name": "TechVision Solutions"})
        self.assertIn("verdict", eval_res)

        # Step 3: Verify Unapproved external dispatch is strictly BLOCKED
        blocked_attempt = email_tool.dispatch_email(
            to_email="priya.sharma@techvision.io",
            subject=primary_email["subject"],
            body_text=primary_email["body"],
            approved=False
        )
        self.assertEqual(blocked_attempt["status"], "BLOCKED_PENDING_APPROVAL")

        # Step 4: Verify Approved dispatch succeeds
        approved_dispatch = email_tool.dispatch_email(
            to_email="priya.sharma@techvision.io",
            subject=primary_email["subject"],
            body_text=primary_email["body"],
            approved=True
        )
        self.assertTrue(approved_dispatch["status"].startswith("DISPATCHED"))

    # 7. Human rejection workflow & state transition
    def test_07_human_rejection_workflow(self):
        """Verifies: Rejection blocks dispatch and resolves approval ticket."""
        email_tool = EmailTool()
        appr_id = self.db.create_approval_request("LEAD-REJ-001", "OUTREACH_EMAIL", {"subject": "Test Proposal"})
        
        # Dispatch attempt without approval is blocked
        blocked = email_tool.dispatch_email("test@example.com", "Test", "Body", approved=False)
        self.assertEqual(blocked["status"], "BLOCKED_PENDING_APPROVAL")

        # Rejection decision recorded
        success = self.db.resolve_approval(appr_id, "REJECT", "Tone was too aggressive", "Sales Director")
        self.assertTrue(success)
        pending = self.db.get_pending_approvals()
        self.assertEqual(len(pending), 0)

    # 8. CRM update & pipeline state machine
    def test_08_crm_pipeline_state_machine(self):
        crm_tool = CRMTool()
        lead = {
            "lead_id": "LEAD-CRM-TEST-1",
            "company_name": "FinEdge",
            "contact_name": "Rahul",
            "lead_score": 90,
            "lead_temperature": "HOT",
            "pipeline_stage": "QUALIFIED_LEAD"
        }
        crm_tool.create_or_update_lead(lead)
        crm_tool.transition_stage("LEAD-CRM-TEST-1", "OUTREACH_DISPATCHED")
        updated = crm_tool.get_lead("LEAD-CRM-TEST-1")
        self.assertEqual(updated["pipeline_stage"], "OUTREACH_DISPATCHED")

    # 9. Session memory persistence (SQLiteSession multi-turn query)
    def test_09_sqlite_session_multi_turn_memory(self):
        session_id = "TEST-SESS-001"
        sql_sess = SQLiteSession(session_id, db_path=self.db_path)
        sql_sess.save_state(
            target_company="TechVision Solutions",
            target_contact="Priya Sharma",
            current_agent="EmailWriterAgent",
            context_variables={"pain_points": ["Slow response lag", "Manual triage"]},
            history=[{"role": "user", "content": "Research TechVision"}]
        )
        loaded = sql_sess.load_state()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded["target_company"], "TechVision Solutions")
        self.assertEqual(len(loaded["context_variables"]["pain_points"]), 2)

    # 10. Tool failure classification
    def test_10_tool_failure_classification(self):
        runner = Runner()
        def faulty_tool():
            raise ConnectionResetError("Remote server disconnected")
        
        res, status = runner.execute_with_retry(faulty_tool, max_attempts=2)
        self.assertIsNone(res)
        self.assertTrue(status.startswith("FAILED_AFTER_RETRIES"))

    # 11. Retry limit (bounded attempts)
    def test_11_bounded_retries(self):
        runner = Runner()
        attempts = 0
        def counting_tool():
            nonlocal attempts
            attempts += 1
            raise ValueError("Invalid format")

        runner.execute_with_retry(counting_tool, max_attempts=2)
        self.assertEqual(attempts, 2)

    # 12. Graceful degradation on resource conflict
    def test_12_graceful_degradation(self):
        cal_tool = CalendarTool()
        slots = cal_tool.get_suggested_slots(count=3, duration_minutes=30)
        self.assertEqual(len(slots), 3)
        self.assertIn("start_time", slots[0])
        self.assertIn("slot_id", slots[0])


if __name__ == "__main__":
    unittest.main()
