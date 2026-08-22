"""
Agent 5: Meeting Coordinator Agent
==================================
OpenAI Agents SDK Agent — Calculates calendar slot availability & designs custom discovery agendas.
"""

from typing import Dict, Any
from .base import Agent
from tools.calendar_tool import CalendarTool
from models import MeetingPlanOutput


class MeetingCoordinatorAgent(Agent):
    """OpenAI Agents SDK Agent for meeting coordination and calendar booking."""

    SYSTEM_PROMPT = """
You are an Executive Meeting Coordinator (MeetingCoordinatorAgent).
Your objective is to design a high-converting discovery meeting strategy for qualified prospects:
1. Determine appropriate duration (15 min intro, 30 min discovery + demo, 45 min deep dive).
2. Formulate 3 specific agenda bullets addressing the prospect's operational pain points.
3. Suggest 3 optimal meeting slots across upcoming business days.
4. Prepare meeting invitations and video conference links.

Output Schema:
Return ONLY a valid JSON object matching MeetingPlanOutput:
- meeting_required (bool)
- duration_minutes (int)
- suggested_slots (list of objects with slot_id, start_time, end_time, duration_minutes, platform)
- agenda (list of 3 agenda bullets)
- meeting_reason (string)
- attendees (list of attendees)
- calendar_action (string)
- requires_confirmation (bool)
""".strip()

    def __init__(self):
        super().__init__(
            name="MeetingCoordinatorAgent",
            role="Meeting Strategy & Calendar Scheduling Specialist",
            instructions=self.SYSTEM_PROMPT,
            tools=[CalendarTool()],
            output_type=MeetingPlanOutput
        )
        self.cal_tool = CalendarTool()

    def run(self, input_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        prospect_info = input_context.get("prospect_research", {})
        qualification = input_context.get("qualification", {})
        company = prospect_info.get("company_name") or input_context.get("company_name") or "Unspecified Company"
        contact_name = input_context.get("contact_name") or "Decision Maker"

        if runner:
            runner.log_trace(self.name, "TOOL_CALL", "CalendarTool.get_suggested_slots(count=3)", metadata={"tool": "CalendarTool"})

        # 1. Execute Real Calendar Tool
        available_slots = self.cal_tool.get_suggested_slots(count=3, duration_minutes=30)

        if runner:
            runner.log_trace(self.name, "TOOL_RESULT", f"Calculated {len(available_slots)} upcoming business discovery slots")

        # 2. LLM Synthesis
        prompt = f"""
Design a discovery meeting plan for:
- Prospect: {contact_name} ({company})
- Pain Points: {prospect_info.get('pain_points', [])}
- Lead Score: {qualification.get('lead_score', 94)}/100
- Available Calendar Slots: {available_slots}
"""
        schema_sample = """
{
  "meeting_required": true,
  "duration_minutes": 30,
  "agenda": [
    "Review the prospect's current lead routing bottlenecks and manual workload",
    "Live demonstration of automated BANT scoring & human-in-the-loop approval gates",
    "Discuss seamless CRM integration and calculate estimated Q4 pipeline ROI"
  ],
  "meeting_reason": "Explore automating BANT lead scoring & cutting SDR response times by 90%.",
  "attendees": ["Priya Sharma", "Vinay Bhardwaj"],
  "calendar_action": "PROPOSED_SLOTS_RESERVED",
  "requires_confirmation": true
}
"""
        plan_json, provider, model, mode = self.think_and_generate(prompt, schema_sample)
        plan_json["suggested_slots"] = available_slots

        # Save to database
        self.db.save_meeting({
            "prospect_id": f"PROS-{company.lower().replace(' ', '-')}",
            "title": f"SalesFlow AI Demo x {company}",
            "scheduled_start": available_slots[0]["start_time"] if available_slots else None,
            "scheduled_end": available_slots[0]["end_time"] if available_slots else None,
            "duration_minutes": plan_json.get("duration_minutes", 30),
            "platform": "Google Meet",
            "meeting_link": "https://meet.google.com/sdr-salesflow-demo",
            "status": "PROPOSED",
            "agenda_topics": plan_json.get("agenda", [])
        })

        if runner:
            runner.log_trace(self.name, "AGENT_COMPLETE", f"Meeting plan & {len(available_slots)} slots generated via {provider} ({mode})")

        return {
            "status": "SUCCESS",
            "agent": self.name,
            "meeting_plan": plan_json,
            "provider": provider,
            "model": model,
            "mode": mode
        }
