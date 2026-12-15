"""
Master SDR Orchestrator Agent & Multi-Agent Swarm Coordinator
=============================================================
OpenAI Agents SDK Swarm Coordinator — Implements Plan -> Act -> Evaluate loop,
explicit typed handoff chains, reflection, multi-turn memory, and human approval order.
"""

import contextvars
import queue
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from typing import Dict, Any, List, Optional, Callable, Generator
from datetime import datetime

from .base import (
    Agent,
    Runner,
    get_active_llm_config,
    call_llm,
    begin_telemetry_capture,
    consume_telemetry_capture,
)
from .prospect_research import ProspectResearchAgent
from .company_intelligence import CompanyIntelligenceAgent
from .lead_qualification import LeadQualificationAgent
from .email_writer import EmailWriterAgent
from .outreach_evaluator import OutreachEvaluatorAgent
from .meeting_coordinator import MeetingCoordinatorAgent
from .crm_manager import CRMManagerAgent
from memory.session_manager import get_session_manager, SQLiteSession
from models import SalesSummaryReport


class SDROrchestratorAgent(Agent):
    """Chief AI SDR Orchestrator coordinating specialized agents, handoffs, reflection, and memory."""

    SYSTEM_PROMPT = """
You are the Chief Sales Development Orchestrator (SDROrchestratorAgent).
Your responsibility is to manage the end-to-end cognitive sales pipeline:
1. Deconstruct sales goals into atomic tasks (Plan -> Act -> Evaluate).
2. Ensure strict agent-to-agent delegation, typed data contracts, and tool execution.
3. Coordinate reflective evaluation of drafted sales copy.
4. Enforce human approval safety gates for HOT leads BEFORE external email dispatch.
5. Coordinate meeting availability and synchronize relational CRM state.
""".strip()

    def __init__(self):
        super().__init__(
            name="SDROrchestratorAgent",
            role="Chief AI SDR Swarm Coordinator",
            instructions=self.SYSTEM_PROMPT
        )
        self.session_mgr = get_session_manager()

        # Initialize the specialized worker agents
        self.prospect_agent = ProspectResearchAgent()
        self.company_agent = CompanyIntelligenceAgent()
        self.qual_agent = LeadQualificationAgent()
        self.email_agent = EmailWriterAgent()
        self.evaluator_agent = OutreachEvaluatorAgent()
        self.meeting_agent = MeetingCoordinatorAgent()
        self.crm_agent = CRMManagerAgent()

        # Setup explicit OpenAI Agents SDK handoff chain
        self.handoffs = [self.prospect_agent]
        self.prospect_agent.handoffs = [self.company_agent]
        self.company_agent.handoffs = [self.qual_agent]
        self.qual_agent.handoffs = [self.email_agent]
        self.email_agent.handoffs = [self.evaluator_agent]
        self.evaluator_agent.handoffs = [self.meeting_agent]
        self.meeting_agent.handoffs = [self.crm_agent]

    def run_full_pipeline(
        self,
        prospect_input: Dict[str, Any],
        session_id: Optional[str] = None,
        on_event: Optional[Callable[[Dict[str, Any]], None]] = None,
    ) -> Dict[str, Any]:
        """
        Executes the complete SDR swarm workflow with parallel research,
        reflection revision loop, live SSE event emission, and telemetry:
        [ProspectResearchAgent || CompanyIntelligenceAgent] -> LeadQualificationAgent ->
        EmailWriterAgent <-> OutreachEvaluatorAgent -> [HUMAN APPROVAL GATE] ->
        MeetingCoordinatorAgent -> CRMManagerAgent.
        """
        start_time = time.time()
        session_id = session_id or f"SESS-{uuid.uuid4().hex[:12].upper()}"
        telemetry_token = begin_telemetry_capture()
        runner = Runner(on_event=on_event)

        try:
            # 1. Initialize persistent session context
            self.session_mgr.create_session(session_id, prospect_input)
            company = prospect_input.get("company_name") or "Unspecified Company"
            contact = prospect_input.get("contact_name") or "Decision Maker"

            provider, model, mode, reason = get_active_llm_config()
            runner.log_trace(
                self.name,
                "SWARM_INIT",
                f"Initialized SDR swarm for {contact} @ {company}. Active Provider: {provider} ({model}) | Mode: {mode}"
            )

            # ----------------------------------------------------------------------
            # STEP 1 & 2: Parallel Research Fan-Out (ProspectResearch || CompanyIntel)
            # ----------------------------------------------------------------------
            runner.log_trace(
                self.name,
                "HANDOFF",
                f"Parallel fan-out to {self.prospect_agent.name} and {self.company_agent.name}",
                metadata={"from": self.name, "to": [self.prospect_agent.name, self.company_agent.name], "parallel": True}
            )
            self.session_mgr.record_handoff(session_id, self.name, self.prospect_agent.name, f"Parallel research for {company}")
            self.session_mgr.record_handoff(session_id, self.prospect_agent.name, self.company_agent.name, f"Parallel firmographics for {company}")

            ctx_prospect = contextvars.copy_context()
            ctx_company = contextvars.copy_context()
            with ThreadPoolExecutor(max_workers=2) as pool:
                fut_prospect = pool.submit(ctx_prospect.run, self.prospect_agent.run, prospect_input, runner)
                fut_company = pool.submit(ctx_company.run, self.company_agent.run, prospect_input, runner)
                res_out = fut_prospect.result()
                ci_out = fut_company.result()

            prospect_research = res_out.get("prospect_research", {})
            company_intel = ci_out.get("company_intelligence", {})
            self.session_mgr.update_agent_output(session_id, "research", prospect_research)
            self.session_mgr.update_agent_output(session_id, "company_intel", company_intel)

            # ----------------------------------------------------------------------
            # STEP 3: Handoff -> Lead Qualification Agent
            # ----------------------------------------------------------------------
            runner.log_trace(
                self.company_agent.name,
                "HANDOFF",
                f"Delegating firmographics to {self.qual_agent.name} for BANT matrix evaluation",
                metadata={"from": self.company_agent.name, "to": self.qual_agent.name}
            )
            self.session_mgr.record_handoff(session_id, self.company_agent.name, self.qual_agent.name, "Passing context for BANT scoring")

            qual_input = {
                **prospect_input,
                "prospect_research": prospect_research,
                "company_intelligence": company_intel
            }
            qual_out = self.qual_agent.run(qual_input, runner=runner)
            qualification = qual_out.get("qualification", {})
            requires_approval = qual_out.get("requires_human_approval", False)
            self.session_mgr.update_agent_output(session_id, "qualification", qualification)

            # ----------------------------------------------------------------------
            # STEP 4: Branching & Outreach Drafting + Reflection Revision Loop
            # ----------------------------------------------------------------------
            lead_score = qualification.get("lead_score", 94)
            classification = qualification.get("classification", "HOT")

            if lead_score < 50:
                runner.log_trace(self.name, "BRANCH_DISQUALIFY", f"Lead scored {lead_score}/100 -> Routed to Nurture Archive")
                outreach_package = {}
                meeting_plan = {}
            else:
                meeting_plan = {}
                runner.log_trace(
                    self.qual_agent.name,
                    "HANDOFF",
                    f"Lead qualified ({lead_score}/100 - {classification}). Delegating to {self.email_agent.name}",
                    metadata={"from": self.qual_agent.name, "to": self.email_agent.name}
                )
                self.session_mgr.record_handoff(session_id, self.qual_agent.name, self.email_agent.name, "Generating personalized outreach package")

                email_input = {
                    **prospect_input,
                    "prospect_research": prospect_research,
                    "company_intelligence": company_intel,
                    "qualification": qualification
                }
                email_out = self.email_agent.run(email_input, runner=runner)
                outreach_package = email_out.get("outreach_package", {})

                # Reflection Evaluation + Bounded Revision Loop (up to 1 revision pass)
                runner.log_trace(
                    self.email_agent.name,
                    "HANDOFF",
                    f"Draft generated. Delegating to {self.evaluator_agent.name} for reflective evaluation",
                    metadata={"from": self.email_agent.name, "to": self.evaluator_agent.name}
                )
                self.session_mgr.record_handoff(session_id, self.email_agent.name, self.evaluator_agent.name, "Evaluating outreach quality against 8-point rubric")

                primary_email = outreach_package.get("primary_email", {})
                eval_result = self.evaluator_agent.evaluate(primary_email, prospect_input, runner=runner)
                revisions = 0
                if eval_result.get("verdict") in ("MINOR_ISSUE", "MAJOR_ISSUE") or eval_result.get("action") == "REVISE":
                    revisions = 1
                    feedback = eval_result.get("feedback", "Strengthen personalization and executive CTA.")
                    runner.log_trace(
                        self.evaluator_agent.name,
                        "REFLECTION_REVISION",
                        f"Evaluator flagged {eval_result.get('verdict')} (score={eval_result.get('score')}). Running bounded revision pass.",
                        metadata={"feedback": feedback}
                    )
                    revised_input = {**email_input, "revision_feedback": feedback}
                    email_out = self.email_agent.run(revised_input, runner=runner)
                    outreach_package = email_out.get("outreach_package", {})
                    primary_email = outreach_package.get("primary_email", {})
                    eval_result = self.evaluator_agent.evaluate(primary_email, prospect_input, runner=runner)

                outreach_package["evaluation"] = eval_result
                outreach_package["reflection_revisions"] = revisions
                self.session_mgr.update_agent_output(session_id, "outreach", outreach_package)

                # STEP 7: Human Approval Gate
                if requires_approval:
                    runner.log_trace(
                        "HumanApprovalGate",
                        "APPROVAL_GATE",
                        f"Lead scored {lead_score}/100 (HOT). Email draft & evaluation verified. Held in PENDING_APPROVAL state for Human Review before external dispatch."
                    )
                    runner.log_trace(
                        "HumanApprovalGate",
                        "WAITING_FOR_APPROVAL",
                        "Execution paused: meeting coordination and any external dispatch require approval."
                    )
                else:
                    runner.log_trace(
                        self.evaluator_agent.name, "HANDOFF",
                        f"Delegating outreach context to {self.meeting_agent.name} for discovery scheduling",
                        metadata={"from": self.evaluator_agent.name, "to": self.meeting_agent.name}
                    )
                    self.session_mgr.record_handoff(session_id, self.evaluator_agent.name, self.meeting_agent.name, "Calculating calendar discovery slots")
                    meet_input = {**prospect_input, "prospect_research": prospect_research, "qualification": qualification, "outreach_package": outreach_package}
                    meet_out = self.meeting_agent.run(meet_input, runner=runner)
                    meeting_plan = meet_out.get("meeting_plan", {})
                    self.session_mgr.update_agent_output(session_id, "meeting", meeting_plan)

            # STEP 9: Handoff -> CRM Manager Agent
            prev_agent = "HumanApprovalGate" if (lead_score >= 50 and requires_approval) else (self.meeting_agent.name if lead_score >= 50 else self.qual_agent.name)
            runner.log_trace(
                prev_agent,
                "HANDOFF",
                f"Delegating state updates to {self.crm_agent.name}",
                metadata={"from": prev_agent, "to": self.crm_agent.name}
            )
            self.session_mgr.record_handoff(session_id, prev_agent, self.crm_agent.name, "Persisting CRM master records and audit trails")

            crm_input = {
                **prospect_input,
                "prospect_research": prospect_research,
                "company_intelligence": company_intel,
                "qualification": qualification,
                "outreach_package": outreach_package,
                "meeting_plan": meeting_plan
            }
            crm_out = self.crm_agent.run(crm_input, runner=runner)
            crm_record = crm_out.get("crm_record", {})
            pipeline_metrics = crm_out.get("pipeline_metrics", {})
            self.session_mgr.update_agent_output(session_id, "crm", crm_record)

            # STEP 10: Final Synthesis & Executive Report
            execution_time = round(time.time() - start_time, 2)
            runner.log_trace(
                self.name,
                "SWARM_COMPLETE",
                f"All specialized agents completed execution in {execution_time}s. Provider: {provider} ({mode})"
            )
            telemetry = consume_telemetry_capture(telemetry_token)

            report = {
                "report_id": f"REP-{uuid.uuid4().hex[:12].upper()}",
                "session_id": session_id,
                "generated_at": datetime.now().isoformat(),
                "target_company": company,
                "target_contact": contact,
                "workflow_execution_time_sec": execution_time,
                "executive_verdict": f"Lead Scored {lead_score}/100 ({classification}). {'Human Approval Gate Triggered (Draft Ready).' if requires_approval else 'Outreach Queued.'}",
                "prospect_research": prospect_research,
                "company_intelligence": company_intel,
                "qualification": qualification,
                "outreach_package": outreach_package,
                "meeting_plan": meeting_plan,
                "crm_record": crm_record,
                "pipeline_metrics": pipeline_metrics,
                "handoff_trace": self.session_mgr.get_session(session_id).get("handoff_trace", []),
                "execution_trace": runner.execution_trace,
                "requires_human_approval": requires_approval,
                "ai_provider": provider,
                "model_name": model,
                "execution_mode": mode,
                "llm_telemetry": telemetry,
            }

            return report
        except Exception:
            consume_telemetry_capture(telemetry_token)
            raise

    def run_full_pipeline_stream(
        self,
        prospect_input: Dict[str, Any],
        session_id: Optional[str] = None,
    ) -> Generator[Dict[str, Any], None, None]:
        """Execute run_full_pipeline in a worker thread and yield live trace + completion events for SSE."""
        event_queue: queue.Queue[Optional[Dict[str, Any]]] = queue.Queue()

        def emit_trace(ev: Dict[str, Any]) -> None:
            event_queue.put({"event": "trace", "data": ev})

        def worker() -> None:
            try:
                report = self.run_full_pipeline(prospect_input, session_id=session_id, on_event=emit_trace)
                event_queue.put({"event": "complete", "data": report})
            except Exception as exc:
                event_queue.put({"event": "error", "data": {"message": str(exc)}})
            finally:
                event_queue.put(None)

        t = threading.Thread(target=worker, daemon=True)
        t.start()

        while True:
            item = event_queue.get()
            if item is None:
                break
            yield item

    def answer_session_query(self, session_id: str, query: str) -> Dict[str, Any]:
        """
        Demonstrates Multi-Turn Memory (Course Notebook 6, Part 21 & 35):
        Retrieves prior session state from SQLite and answers questions without re-running entire research.
        """
        session_data = self.session_mgr.get_session(session_id)
        if not session_data:
            sql_sess = SQLiteSession(session_id)
            persisted = sql_sess.load_state()
            if persisted:
                session_data = persisted["context_variables"]

        if not session_data:
            return {
                "success": False,
                "response": f"No active session found for session ID '{session_id}'. Please run initial prospect research first."
            }

        company = session_data.get("target_company", "the prospect")
        research = session_data.get("research_data") or {}
        qual = session_data.get("qualification_data") or {}
        outreach = session_data.get("outreach_data") or {}

        system_prompt = f"""
You are the SalesAI SDR Memory Assistant. You have access to persistent session memory from prior research:
- Company: {company}
- Contact: {session_data.get('target_contact')}
- Research Findings: {research}
- Qualification/BANT: {qual}
- Outreach Package: {outreach}

Answer the user's question accurately using only the verified session memory above.
"""
        response_text, provider, model, mode = call_llm(query, system_prompt=system_prompt)
        if mode == "DEMO_FALLBACK_MODE" and "pain" in query.lower():
            pains = research.get("pain_points") or research.get("potential_pain_points") or []
            if pains:
                response_text = f"From the saved SQLiteSession research for {company}: " + "; ".join(str(p) for p in pains)
        return {
            "success": True,
            "session_id": session_id,
            "target_company": company,
            "response": response_text,
            "provider": provider,
            "model": model,
            "execution_mode": mode
        }
