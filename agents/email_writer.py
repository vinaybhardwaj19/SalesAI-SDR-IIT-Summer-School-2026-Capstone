"""
Agent 4: Email Writer Agent
===========================
OpenAI Agents SDK Agent — Crafts hyper-personalized outreach sequences, PAS copy & A/B testing.
"""

from typing import Dict, Any
import re
from .base import Agent
from tools.email_tool import EmailTool
from models import EmailDraftOutput, OutreachPackageOutput


class EmailWriterAgent(Agent):
    """OpenAI Agents SDK Agent for personalized sales copywriting."""

    SYSTEM_PROMPT = """
You are a World-Class B2B Sales Copywriter (EmailWriterAgent).
Your objective is to craft high-converting cold outreach sequences that achieve 25%+ reply rates from busy C-Suite & VP executives.

Copywriting Principles:
1. Framework: Problem-Agitate-Solve (PAS) or Observation-Value-CTA.
2. Subject Lines: Short (3-6 words), curiosity-inducing, zero spam words. Always provide Option A and Option B for A/B testing.
3. Length: Keep the primary body text under 120 words.
4. Call to Action: Low friction (e.g., "Worth a 15-minute demo this Thursday?").
5. LinkedIn InMail: Also provide a punchy LinkedIn InMail version under 280 characters.

Output Schema:
Return ONLY a valid JSON object matching OutreachPackageOutput:
- primary_email: {recipient, subject, body, personalization_points, cta, variant, claims_used, requires_review, subject_line_a, subject_line_b}
- linkedin_inmail: str
- requires_human_approval: bool
""".strip()

    def __init__(self):
        super().__init__(
            name="EmailWriterAgent",
            role="B2B Hyper-Personalized Outreach Copywriter",
            instructions=self.SYSTEM_PROMPT,
            tools=[EmailTool()],
            output_type=OutreachPackageOutput
        )
        self.email_tool = EmailTool()

    def run(self, input_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        prospect_info = input_context.get("prospect_research", {})
        company_intel = input_context.get("company_intelligence", {})
        qualification = input_context.get("qualification", {})
        
        company = prospect_info.get("company_name") or input_context.get("company_name") or "Unspecified Company"
        contact_name = prospect_info.get("decision_makers", [{}])[0].get("full_name") if prospect_info.get("decision_makers") else input_context.get("contact_name") or "Decision Maker"
        contact_role = prospect_info.get("decision_makers", [{}])[0].get("title") if prospect_info.get("decision_makers") else input_context.get("contact_role") or "Decision Maker"
        recipient_email = input_context.get("contact_email") or "unavailable"

        if runner:
            runner.log_trace(self.name, "AGENT_START", f"Crafting outreach copy for {contact_name} at {company}")

        prompt = f"""
Write a high-converting personalized sales outreach package for:
- Contact: {contact_name} ({contact_role})
- Company: {company}
- Industry: {prospect_info.get('industry', 'B2B Tech')}
- Pain Points: {prospect_info.get('pain_points', [])}
- Buying Signals: {prospect_info.get('buying_signals', [])}
- Sales Stack Gaps: {company_intel.get('pain_points', [])}
- Lead Score: {qualification.get('lead_score', 94)}/100 ({qualification.get('classification', 'HOT')})
- Sender: Vinay Bhardwaj (Account Executive, SalesFlow AI)
"""
        revision_feedback = (input_context.get("revision_feedback") or "").strip()
        if revision_feedback:
            prompt += f"\n- Evaluator Revision Feedback to Incorporate: {revision_feedback}\n"
        schema_sample = """
{
  "primary_email": {
    "recipient": "unavailable",
    "subject": "A question about your sales operations",
    "body": "Hi there,\\n\\nYou mentioned [verified business context]. We help sales teams reduce manual qualification work.\\n\\nWould a short conversation be useful?",
    "personalization_points": ["Only quote verified context supplied in the prospect record"],
    "cta": "Short conversation",
    "variant": "A",
    "claims_used": [],
    "requires_review": true,
    "subject_line_a": "A question about your sales operations",
    "subject_line_b": "Quick question about qualification",
    "estimated_reply_rate": "",
    "approval_status": "PENDING_APPROVAL"
  },
  "linkedin_inmail": "Hi there — based on the verified context in your prospect record, we may be able to reduce manual qualification work. Open to a short conversation?",
  "requires_human_approval": true
}
"""
        outreach_json, provider, model, mode = self.think_and_generate(prompt, schema_sample)

        # Normalize primary email dictionary
        primary = outreach_json.get("primary_email") or outreach_json.get("email") or {}
        if not primary and ("subject_line_a" in outreach_json or "body_text" in outreach_json or "body" in outreach_json):
            primary = dict(outreach_json)

        first_name = contact_name.split()[0] if contact_name else "there"
        possessive_company = f"{company}'" if company.lower().endswith("s") else f"{company}'s"
        subject_a = primary.get("subject_line_a") or primary.get("subject") or f"Scaling {possessive_company} SDR team, {first_name}?"
        subject_b = primary.get("subject_line_b") or f"Quick question on {possessive_company} lead triage"
        subject_a = re.sub(r"s's\b", "s'", subject_a, flags=re.IGNORECASE)
        subject_b = re.sub(r"s's\b", "s'", subject_b, flags=re.IGNORECASE)
        verified_context = (prospect_info.get("pain_points") or company_intel.get("pain_points") or prospect_info.get("growth_signals") or [input_context.get("notes") or "your current sales operations"])[0]
        llm_body = (primary.get("body_text") or primary.get("body") or "").strip()
        if revision_feedback and llm_body and mode == "LIVE_AGENT_EXECUTION":
            body_text = llm_body
        else:
            body_text = f"Hi {first_name},\n\nYou noted: {verified_context}. We help sales teams reduce manual qualification work with human review before outreach."
            if revision_feedback:
                body_text += f"\n\nTailored focus ({revision_feedback[:120]}): Happy to share a brief walkthrough for {company}."
            else:
                body_text += "\n\nWould a short conversation be useful?"
            body_text += "\n\nBest,\nVinay Bhardwaj"
        reply_rate = primary.get("estimated_reply_rate") or ""

        grounded_points = []
        for value in (prospect_info.get("pain_points") or []) + (company_intel.get("pain_points") or []) + (prospect_info.get("growth_signals") or []) + ([input_context.get("notes")] if input_context.get("notes") else []):
            if value and value not in grounded_points:
                grounded_points.append(str(value))
        primary["personalization_points"] = grounded_points[:3]
        primary["claims_used"] = grounded_points[:3]

        primary["recipient"] = recipient_email
        primary["subject"] = subject_a
        primary["subject_line_a"] = subject_a
        primary["subject_line_b"] = subject_b
        primary["body"] = body_text
        primary["body_text"] = body_text
        primary["estimated_reply_rate"] = reply_rate
        primary["approval_status"] = "PENDING_APPROVAL"
        primary["variant"] = "A"
        primary["requires_review"] = True
        primary["revision_applied"] = bool(revision_feedback)

        # Generate branded HTML version via EmailTool
        if runner:
            runner.log_trace(self.name, "TOOL_CALL", "EmailTool.format_branded_html()", metadata={"tool": "EmailTool"})
        body_html = self.email_tool.format_branded_html(body_text, contact_name)
        primary["body_html"] = body_html
        outreach_json["primary_email"] = primary

        # Save to database
        self.db.save_outreach_email({
            "prospect_id": f"PROS-{company.lower().replace(' ', '-')}",
            "subject_line_a": subject_a,
            "subject_line_b": subject_b,
            "recipient_email": recipient_email,
            "body_text": body_text,
            "body_html": body_html,
            "call_to_action": primary.get("cta", "15-minute demo this Thursday"),
            "approval_status": "PENDING_APPROVAL"
        })

        if runner:
            runner.log_trace(self.name, "AGENT_COMPLETE", f"Outreach package created (Subject A: '{subject_a}') via {provider} ({mode})")

        return {
            "status": "SUCCESS",
            "agent": self.name,
            "outreach_package": outreach_json,
            "provider": provider,
            "model": model,
            "mode": mode
        }
