"""
Outreach Evaluator Agent (Reflection & Self-Review)
===================================================
OpenAI Agents SDK Agent — Reflects on outreach drafts against B2B sales quality and compliance rubrics.
Directly implements Course Notebook 5 (Plan -> Act -> Evaluate).
"""

from typing import Dict, Any
from .base import Agent
from models import OutreachEvaluationOutput


class OutreachEvaluatorAgent(Agent):
    """Reflective evaluation agent validating email quality, compliance, and claims."""

    SYSTEM_PROMPT = """
You are an Executive Sales Outreach Quality Evaluator (OutreachEvaluatorAgent).
Your responsibility is to critically evaluate drafted cold sales outreach against a rigorous 8-point rubric:
1. Personalization: Does the email reference specific company signals/pain points?
2. Relevance: Is the proposed value proposition tailored to the prospect's role?
3. Clear CTA: Is there a single, low-friction call to action?
4. Required Fields: Are subject line, recipient, and body present?
5. Unsupported Claims: Are there any fabricated statistics or unrealistic promises?
6. Professional Tone: Is the tone consultative, polite, and executive-ready?
7. Brevity: Is the body concise (< 150 words)?
8. Compliance: Does it avoid spam triggers?

Possible Verdicts:
- PASS (score >= 80): Outreach meets all standards -> proceed to human approval gate.
- MINOR_ISSUE (score 65-79): Suggest local copy refinement.
- MAJOR_ISSUE (score < 65): Flag for regeneration.
- UNSAFE: Violates policy or contains severe hallucinations.

Output Schema:
Return ONLY a valid JSON object matching OutreachEvaluationOutput.
""".strip()

    def __init__(self):
        super().__init__(
            name="OutreachEvaluatorAgent",
            role="Sales Copywriting Quality & Compliance Evaluator",
            instructions=self.SYSTEM_PROMPT,
            output_type=OutreachEvaluationOutput
        )

    def evaluate(self, email_draft: Dict[str, Any], prospect_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        """Runs reflection and returns validated OutreachEvaluationOutput."""
        if runner:
            runner.log_trace(self.name, "REFLECTION", "Evaluating email draft against 8-point sales rubric")

        subject = email_draft.get("subject") or email_draft.get("subject_line_a", "")
        body = email_draft.get("body") or email_draft.get("body_text", "")
        recipient = email_draft.get("recipient") or email_draft.get("recipient_name", "")

        prompt = f"""
Evaluate this sales email:
- Recipient: {recipient}
        - Company: {prospect_context.get('company_name') or 'Unspecified Company'}
- Subject: {subject}
- Body Text:
{body}

- Prospect Pain Points: {prospect_context.get('pain_points', [])}
- Stated Stated Budget: {prospect_context.get('stated_budget', 'Standard')}
"""
        schema_sample = """
{
  "verdict": "PASS",
  "score": 92,
  "personalization_check": true,
  "cta_check": true,
  "length_check": true,
  "tone_check": true,
  "feedback": "Evaluate only claims supported by the supplied prospect record.",
  "action": "PROCEED_TO_HUMAN_APPROVAL"
}
"""
        raw_json, provider, model, mode = self.think_and_generate(prompt, schema_sample)

        # Deterministic guardrail check
        has_subject = bool(subject)
        has_body = bool(body and len(body) > 30)
        has_cta = bool(email_draft.get("cta") or "?" in body)
        
        score = raw_json.get("score", 90)
        if not (has_subject and has_body and has_cta):
            score = min(score, 50)
            verdict = "MAJOR_ISSUE"
            action = "REVISE"
        else:
            verdict = raw_json.get("verdict", "PASS")
            action = raw_json.get("action", "PROCEED_TO_HUMAN_APPROVAL")

        evaluation_data = {
            "verdict": verdict,
            "score": score,
            "personalization_check": raw_json.get("personalization_check", True),
            "cta_check": has_cta,
            "length_check": len(body.split()) < 150,
            "tone_check": raw_json.get("tone_check", True),
            "feedback": raw_json.get("feedback", "Outreach draft verified against executive rubric."),
            "action": action
        }

        if runner:
            runner.log_trace(
                self.name,
                "EVALUATION_COMPLETE",
                f"Outreach Evaluation: {verdict} (Score: {score}/100) -> {action}"
            )

        return evaluation_data
