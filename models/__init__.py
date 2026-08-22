"""
Pydantic v2 Structured Data Models for SalesAI SDR Multi-Agent System
====================================================================
Compliant with OpenAI Agents SDK & Course Notebook Schemas.
"""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field, field_validator


# ==============================================================================
# 1. PROSPECT & RESEARCH MODELS
# ==============================================================================

class BuyingSignal(BaseModel):
    signal_type: str = Field(description="FUNDING, HIRING, EXPANSION, TECH_ADOPTION, LEADERSHIP_CHANGE")
    description: str
    relevance_score: int = Field(default=8, ge=1, le=10)
    source: str = "Web Intelligence"


class ContactProfile(BaseModel):
    full_name: str
    title: str
    seniority_level: str = "VP / Director"
    decision_authority: str = "HIGH"
    personality_style: str = "Analytical / ROI-Focused"
    likely_kpis: List[str] = Field(default_factory=lambda: ["Pipeline Velocity", "Quota Attainment"])


class ProspectResearchOutput(BaseModel):
    """Structured output contract for Prospect Research Agent."""
    company_name: str
    website: str
    industry: str
    company_size: str = "50-200"
    location: str = "San Francisco, CA / Bengaluru, India"
    business_model: str = "B2B SaaS / Enterprise"
    products: List[str] = Field(default_factory=list)
    pain_points: List[str] = Field(default_factory=list)
    growth_signals: List[str] = Field(default_factory=list)
    buying_signals: List[BuyingSignal] = Field(default_factory=list)
    decision_makers: List[ContactProfile] = Field(default_factory=list)
    evidence: List[str] = Field(default_factory=list)
    research_confidence: float = Field(default=0.92, ge=0.0, le=1.0)


# ==============================================================================
# 2. COMPANY INTELLIGENCE MODELS
# ==============================================================================

class CompanyIntelligenceOutput(BaseModel):
    """Structured output contract for Company Intelligence Agent."""
    company_name: str
    industry: str
    employee_range: str = "80-150 employees"
    estimated_scale: str = "$10M - $20M ARR"
    technology_signals: List[str] = Field(default_factory=lambda: ["Salesforce", "PostgreSQL", "Google Workspace", "Segment", "Slack"])
    business_signals: List[str] = Field(default_factory=list)
    icp_fit: str = "High / Tier-1 Target"
    pain_points: List[str] = Field(default_factory=list)
    growth_signals: List[str] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    confidence: float = Field(default=0.90, ge=0.0, le=1.0)


# ==============================================================================
# 3. LEAD QUALIFICATION & BANT MODELS
# ==============================================================================

class BANTScore(BaseModel):
    budget_score: int = Field(default=24, ge=0, le=25)
    authority_score: int = Field(default=24, ge=0, le=25)
    need_score: int = Field(default=23, ge=0, le=25)
    timeline_score: int = Field(default=23, ge=0, le=25)
    budget_reasoning: str = ""
    authority_reasoning: str = ""
    need_reasoning: str = ""
    timeline_reasoning: str = ""


class LeadQualificationOutput(BaseModel):
    """Structured output contract for Lead Qualification Agent."""
    lead_score: int = Field(ge=0, le=100)
    classification: str = Field(description="HOT, WARM, COLD, NURTURE")
    budget_score: int = Field(default=24, ge=0, le=25)
    authority_score: int = Field(default=24, ge=0, le=25)
    need_score: int = Field(default=23, ge=0, le=25)
    timeline_score: int = Field(default=23, ge=0, le=25)
    company_fit_score: int = Field(default=95, ge=0, le=100)
    deal_probability_pct: int = Field(default=85, ge=0, le=100)
    estimated_deal_size: str = "$24,000 - $48,000 ARR"
    buying_signals: List[str] = Field(default_factory=list)
    risk_flags: List[str] = Field(default_factory=list)
    bant_breakdown: Optional[BANTScore] = None
    reasoning_summary: str = ""
    recommended_action: str = "HUMAN_APPROVAL_PROPOSAL"
    requires_human_approval: bool = True

    @field_validator("lead_score")
    @classmethod
    def validate_score(cls, v: int) -> int:
        if v < 0 or v > 100:
            raise ValueError("Lead score must be between 0 and 100")
        return v


# ==============================================================================
# 4. OUTREACH & EMAIL MODELS
# ==============================================================================

class EmailDraftOutput(BaseModel):
    """Structured output contract for Email Writer Agent."""
    recipient: str
    subject: str
    body: str
    personalization_points: List[str] = Field(default_factory=list)
    cta: str = "Worth a 15-minute demo this Thursday?"
    variant: str = "A"
    claims_used: List[str] = Field(default_factory=list)
    requires_review: bool = True
    subject_line_a: Optional[str] = None
    subject_line_b: Optional[str] = None
    body_html: Optional[str] = None
    estimated_reply_rate: Optional[str] = "24-28%"
    approval_status: str = "PENDING_APPROVAL"


class OutreachEvaluationOutput(BaseModel):
    """Structured output contract for Outreach Evaluator / Reflection Agent."""
    verdict: str = Field(description="PASS, MINOR_ISSUE, MAJOR_ISSUE, UNSAFE")
    score: int = Field(ge=0, le=100)
    personalization_check: bool = True
    cta_check: bool = True
    length_check: bool = True
    tone_check: bool = True
    feedback: str = ""
    action: str = "PROCEED_TO_HUMAN_APPROVAL"


class OutreachPackageOutput(BaseModel):
    primary_email: EmailDraftOutput
    evaluation: Optional[OutreachEvaluationOutput] = None
    linkedin_inmail: Optional[str] = None
    requires_human_approval: bool = True


# ==============================================================================
# 5. MEETING COORDINATOR MODELS
# ==============================================================================

class MeetingSlot(BaseModel):
    slot_id: str
    start_time: str
    end_time: str
    duration_minutes: int = 30
    platform: str = "Google Meet"


class MeetingPlanOutput(BaseModel):
    """Structured output contract for Meeting Coordinator Agent."""
    meeting_required: bool = True
    duration_minutes: int = 30
    suggested_slots: List[MeetingSlot] = Field(default_factory=list)
    agenda: List[str] = Field(default_factory=list)
    meeting_reason: str = ""
    attendees: List[str] = Field(default_factory=list)
    calendar_action: str = "PROPOSED_SLOTS_RESERVED"
    requires_confirmation: bool = True
    meeting_platform: str = "Google Meet"


# ==============================================================================
# 6. CRM MANAGER & EXECUTIVE REPORT MODELS
# ==============================================================================

class CRMRecordOutput(BaseModel):
    """Structured output contract for CRM Manager Agent."""
    lead_id: str
    company: str
    contact: str
    score: int
    classification: str
    stage: str
    deal_size: str
    approval_status: str
    last_interaction: str
    next_action: str
    updated_at: str
    company_name: Optional[str] = None
    contact_name: Optional[str] = None
    lead_score: Optional[int] = None
    lead_temperature: Optional[str] = None
    pipeline_stage: Optional[str] = None
    deal_size_estimate: Optional[str] = None


class SalesSummaryReport(BaseModel):
    """Master Synthesis Contract returned by SDROrchestratorAgent."""
    report_id: str
    session_id: str
    generated_at: str
    target_company: str
    target_contact: str
    workflow_execution_time_sec: float
    executive_verdict: str
    prospect_research: ProspectResearchOutput
    company_intelligence: CompanyIntelligenceOutput
    qualification: LeadQualificationOutput
    outreach_package: OutreachPackageOutput
    meeting_plan: MeetingPlanOutput
    crm_record: CRMRecordOutput
    pipeline_metrics: Dict[str, Any]
    handoff_trace: List[Dict[str, Any]]
    execution_trace: List[Dict[str, Any]]
    requires_human_approval: bool
    ai_provider: str
    execution_mode: str
    model_name: str


# Legacy aliases for full backward compatibility
ProspectInput = BaseModel
LeadClassification = str
ActionRecommendation = str
