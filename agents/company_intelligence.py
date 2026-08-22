"""
Agent 2: Company Intelligence Agent
===================================
OpenAI Agents SDK Agent — Analyzes firmographics, tech stack footprints & sales stack gaps.
"""

from typing import Dict, Any
from .base import Agent
from tools.company_intelligence import CompanyIntelligenceTool
from models import CompanyIntelligenceOutput


class CompanyIntelligenceAgent(Agent):
    """OpenAI Agents SDK Agent for firmographics & tech stack detection."""

    SYSTEM_PROMPT = """
You are a Senior B2B Market Intelligence Specialist (CompanyIntelligenceAgent).
Your objective is to evaluate firmographic maturity, detect technological stack footprints, and identify where the company's current sales stack is bottlenecking growth.

Output Schema:
Return ONLY a valid JSON object matching CompanyIntelligenceOutput:
- company_name, industry, employee_range, estimated_scale
- technology_signals (list of CRM, analytics, communications tools)
- business_signals (list of 2 business scaling triggers)
- icp_fit ("High / Tier-1 Target", "Moderate", "Low")
- pain_points (list of 2 specific sales automation gaps)
- growth_signals (list of 2 growth signals)
- risk_flags (list of any risk flags)
- confidence (0.0 to 1.0)
""".strip()

    def __init__(self):
        super().__init__(
            name="CompanyIntelligenceAgent",
            role="Firmographic & Tech Stack Intelligence Specialist",
            instructions=self.SYSTEM_PROMPT,
            tools=[CompanyIntelligenceTool()],
            output_type=CompanyIntelligenceOutput
        )
        self.ci_tool = CompanyIntelligenceTool()

    def run(self, input_context: Dict[str, Any], runner=None) -> Dict[str, Any]:
        prospect_data = input_context.get("prospect_research", {})
        company = prospect_data.get("company_name") or input_context.get("company_name") or "Unspecified Company"
        industry = prospect_data.get("industry") or input_context.get("industry", "B2B SaaS")
        website = prospect_data.get("website") or input_context.get("website", "")

        if runner:
            runner.log_trace(self.name, "TOOL_CALL", f"CompanyIntelligenceTool.run('{company}', '{industry}')", metadata={"tool": "CompanyIntelligenceTool"})

        # 1. Execute Real Company Intelligence Tool
        firmographics = self.ci_tool.run(company, industry, website)

        if runner:
            runner.log_trace(self.name, "TOOL_RESULT", f"Detected tech stack: {', '.join(firmographics.get('tech_stack', []))}")

        # 2. LLM Synthesis
        prompt = f"""
Deepen the company firmographic profile for:
- Company: {company}
- Industry: {industry}
- Research Findings: {prospect_data}
- Firmographic Footprint: {firmographics}
"""
        schema_sample = """
{
  "company_name": "...",
  "industry": "...",
  "employee_range": "80-150 employees",
  "estimated_scale": "$8M - $15M ARR",
  "technology_signals": ["Salesforce", "PostgreSQL", "Google Workspace", "Segment", "Slack"],
  "business_signals": ["Series A growth expansion", "Rapid sales hiring"],
  "icp_fit": "High / Tier-1 Target",
  "pain_points": [
    "High manual data entry burden on SDRs causing 4+ hour lead response lag",
    "Lack of automated BANT qualification leading to disqualified demo bookings"
  ],
  "growth_signals": ["Expanding SDR team by 300%"],
  "risk_flags": [],
  "confidence": 0.92
}
"""
        raw_json, provider, model, mode = self.think_and_generate(prompt, schema_sample)

        raw_json["company_name"] = company
        raw_json["industry"] = industry
        raw_json.setdefault("technology_signals", firmographics.get("tech_stack", ["Salesforce", "PostgreSQL", "Google Workspace", "Slack"]))
        raw_json.setdefault("icp_fit", "High / Tier-1 Target")
        raw_json.setdefault("pain_points", [
            "Manual lead research burden on SDRs causing 4+ hour response delay",
            "Lack of real-time BANT qualification leading to low demo show rates"
        ])
        raw_json.setdefault("growth_signals", ["No verified public growth signal provided"])
        raw_json.setdefault("risk_flags", [])

        if runner:
            runner.log_trace(self.name, "AGENT_COMPLETE", f"Firmographics and tech stack synthesized via {provider} ({mode})")

        return {
            "status": "SUCCESS",
            "agent": self.name,
            "company_intelligence": raw_json,
            "provider": provider,
            "model": model,
            "mode": mode
        }
