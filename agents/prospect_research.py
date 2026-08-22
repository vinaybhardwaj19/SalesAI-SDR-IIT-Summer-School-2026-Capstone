"""
Agent 1: Prospect Research Agent
=================================
OpenAI Agents SDK Agent — Specializes in decision maker intelligence, web signals & buying hooks.
"""

from typing import Dict, Any, Tuple
from .base import Agent
from tools.web_research import WebResearchTool
from models import ProspectResearchOutput, ContactProfile, BuyingSignal


class ProspectResearchAgent(Agent):
    """OpenAI Agents SDK Agent for executive & prospect profiling."""

    SYSTEM_PROMPT = """
You are an elite B2B Sales Development Researcher (ProspectResearchAgent).
Your objective is to analyze a target prospect, perform web intelligence research, extract operational pain points, and discover buying triggers.

Output Schema:
Return ONLY a valid JSON object matching ProspectResearchOutput:
- company_name, website, industry, company_size, estimated_revenue, location
- products (list of core offerings)
- business_model (2 concise sentences)
- pain_points (3 specific operational friction points)
- growth_signals (2 growth signals)
- buying_signals (list of objects with signal_type, description, relevance_score [1-10], source)
- decision_makers (list of objects with full_name, title, seniority_level, decision_authority, personality_style, likely_kpis)
- evidence (list of observed public signals)
""".strip()

    def __init__(self):
        super().__init__(
            name="ProspectResearchAgent",
            role="Executive & Prospect Profiling Specialist",
            instructions=self.SYSTEM_PROMPT,
            tools=[WebResearchTool()],
            output_type=ProspectResearchOutput
        )
        self.web_tool = WebResearchTool()

    def run(self, input_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        company = input_context.get("company_name") or "Unspecified Company"
        contact = input_context.get("contact_name") or "Decision Maker"
        role = input_context.get("contact_role") or "Decision Maker"
        industry = input_context.get("industry", "B2B SaaS")
        website = input_context.get("website") or "unavailable"
        notes = input_context.get("notes", "")

        if runner:
            runner.log_trace(self.name, "TOOL_CALL", f"WebResearchTool.search_company_news('{company}')", metadata={"tool": "WebResearchTool"})

        # 1. Execute Real Web Research Tool
        web_signals = self.web_tool.run(company, website)

        if runner:
            runner.log_trace(self.name, "TOOL_RESULT", f"Web research retrieved {len(web_signals.get('recent_signals', []))} buying signals for {company}")

        # 2. LLM Synthesis
        prompt = f"""
Perform comprehensive sales research for:
- Company: {company}
- Contact Name: {contact}
- Role: {role}
- Industry: {industry}
- Website: {website}
- Context Notes: {notes}

Web Research Signals:
{web_signals}
"""
        schema_sample = """
{
  "company_name": "...",
  "website": "...",
  "industry": "...",
  "company_size": "50-200",
  "location": "San Francisco, CA / Bengaluru, India",
  "business_model": "B2B SaaS / Enterprise Automation",
  "products": ["Sales Pipeline Automation", "AI Lead Scoring Engine"],
  "pain_points": [
    "High manual data entry burden on sales reps (>4 hrs daily)",
    "Slow lead response times (>4 hours) leading to 35% pipeline drop-off",
    "Inconsistent BANT qualification across expanding rep headcount"
  ],
  "growth_signals": ["Recently raised Series A growth round", "Actively expanding SDR headcount"],
  "buying_signals": [
    {"signal_type": "FUNDING", "description": "Recently raised Series A growth round", "relevance_score": 9, "source": "Public Filing"},
    {"signal_type": "HIRING", "description": "Actively expanding SDR and Account Executive team", "relevance_score": 8, "source": "Web Research"}
  ],
  "decision_makers": [
    {
      "full_name": "...",
      "title": "...",
      "seniority_level": "VP / Director",
      "decision_authority": "HIGH",
      "personality_style": "Analytical / ROI-Focused",
      "likely_kpis": ["Pipeline Velocity", "Rep Quota Attainment", "CAC Payback"]
    }
  ],
  "evidence": ["Series A funding press release", "Public job postings for 30+ SDR reps"]
}
"""
        raw_json, provider, model, mode = self.think_and_generate(prompt, schema_sample)

        # Normalize and guarantee schema presence
        raw_json["company_name"] = company
        raw_json["website"] = website
        raw_json["industry"] = raw_json.get("industry") or industry or "B2B SaaS"
        raw_json.setdefault("business_model", f"{company} is a high-growth {industry} provider expanding commercial operations.")
        raw_json.setdefault("company_size", "50-200 employees")
        raw_json.setdefault("pain_points", [
            "Manual lead research and CRM data entry consuming 60% of rep time",
            "Delayed inbound response lag costing qualified enterprise deals",
            "Inconsistent BANT qualification across expanding sales teams"
        ])
        raw_json.setdefault("growth_signals", [notes] if notes else ["No verified public growth signal provided"])
        raw_json.setdefault("buying_signals", [])

        # Save to database
        self.db.save_prospect({
            "id": f"PROS-{company.lower().replace(' ', '-')}",
            "company_name": company,
            "contact_name": contact,
            "contact_role": role,
            "industry": industry,
            "website": website,
            "company_size": raw_json.get("company_size", "50-200"),
            "business_summary": raw_json.get("business_model", ""),
            "potential_pain_points": raw_json.get("pain_points", []),
            "buying_signals": raw_json.get("buying_signals", [])
        })

        if runner:
            runner.log_trace(self.name, "AGENT_COMPLETE", f"Prospect dossier synthesized via {provider} ({mode})")

        return {
            "status": "SUCCESS",
            "agent": self.name,
            "prospect_research": raw_json,
            "provider": provider,
            "model": model,
            "mode": mode
        }
