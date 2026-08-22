# System Architecture & Technical Specifications
## SalesAI — Autonomous Multi-Agent AI Sales Development Representative (SDR)
**Course**: IIT Summer School 2026 — AI Tools & Automation Capstone  
**Author**: Vinay Bhardwaj  
**Tech Stack**: Python 3.12, Google GenAI SDK (`gemini-2.5-flash`), Groq SDK (Fallback), FastAPI, SQLite, Pydantic v2, Rich UI  

---

## 1. High-Level Multi-Agent Architecture

```mermaid
flowchart TD
    User([User / Prospect Target Intake / API Trigger]) --> Orchestrator[SDROrchestratorAgent\nMaster Coordinator]

    subgraph AgentSwarm["Cognitive Multi-Agent Swarm"]
        direction TB
        A1["🔍 Agent 1: ProspectResearchAgent\n(Contact Profiling, Pain Points, Buying Signals)"]
        A2["🏢 Agent 2: CompanyIntelligenceAgent\n(Firmographics, Tech Stack Footprints, Sales Stack Gaps)"]
        A3["🎯 Agent 3: LeadQualificationAgent\n(Quantitative BANT Matrix 0-100, ICP Fit, Deal Sizing)"]
        A4["✍️ Agent 4: EmailWriterAgent\n(PAS / AIDA Copywriting, A/B Subjects, LinkedIn InMail)"]
        A5["📅 Agent 5: MeetingCoordinatorAgent\n(Calendar Availability, Meeting Agendas, Video Links)"]
        A6["📋 Agent 6: CRMManagerAgent\n(State Machine, Stage Transitions, Pipeline Velocity)"]
    end

    subgraph ToolLayer["Integrated Tool & API Layer"]
        T1[WebResearchTool]
        T2[CompanyIntelligenceTool]
        T3[EmailTool\n+ Safety Gate]
        T4[CalendarTool]
        T5[CRMTool]
        T6[DatabaseTool]
    end

    subgraph Persistence["Persistent Storage & Memory"]
        SQLite[("SQLite Relational DB\n(salesai.db)")]
        MemMgr["SessionContextManager\n(Rolling Context & Handoff Logs)"]
    end

    subgraph DecisionGate["Human-in-the-Loop (HITL) Gate"]
        HITL{"Lead Score >= 80?\n(Hot / High Value)"}
        ApprUI["Manager Approval Action\n[ APPROVE | REJECT | EDIT ]"]
    end

    Orchestrator -->|1. Handoff| A1
    A1 <--> T1
    A1 -->|2. Handoff| A2
    A2 <--> T2
    A2 -->|3. Handoff| A3
    A3 --> HITL
    HITL -->|Yes: Require Gate| ApprUI
    HITL -->|No: Standard Flow| A4
    ApprUI -->|Approved| A4
    A4 <--> T3
    A4 -->|4. Handoff| A5
    A5 <--> T4
    A5 -->|5. Handoff| A6
    A6 <--> T5
    A6 <--> T6

    A1 & A2 & A3 & A4 & A5 & A6 -.-> SQLite
    A1 & A2 & A3 & A4 & A5 & A6 -.-> MemMgr
```

---

## 2. Specialized Agent Roles & Responsibility Matrix

| Agent Name | Core Responsibility | Input Contract | Output Contract | Primary Tools |
|---|---|---|---|---|
| **`ProspectResearchAgent`** | Executive profiling, operational pain point discovery, and buying trigger extraction. | `ProspectInput` | `ProspectResearch` | `WebResearchTool` |
| **`CompanyIntelligenceAgent`** | Firmographic analysis, tech stack footprint detection, and sales stack gap diagnosis. | `ProspectResearch` | `CompanyIntelligence` | `CompanyIntelligenceTool` |
| **`LeadQualificationAgent`** | Quantitative BANT matrix scoring (0-100), ICP alignment, and deal sizing. | Research + Company Intel | `LeadQualification` | Internal Scoring Engine |
| **`EmailWriterAgent`** | Hyper-personalized outreach copywriting (PAS framework, A/B subject lines, HTML + InMail). | Qualification + Pain Points | `OutreachPackage` | `EmailTool` |
| **`MeetingCoordinatorAgent`** | Calendar slot negotiation, tailored discovery agendas, and Google Meet invite generation. | Outreach + Qualification | `MeetingPlan` | `CalendarTool` |
| **`CRMManagerAgent`** | Relational state machine management, stage transitions, and pipeline velocity metrics. | Complete Session State | `CRMRecord` | `CRMTool`, `DatabaseTool` |
| **`SDROrchestratorAgent`** | Master workflow coordinator, typed handoff tracking, and executive report synthesis. | User Objective | `SalesSummaryReport` | All Tools + Memory |

---

## 3. Data Flow & Handoff State Machine

```mermaid
stateDiagram-v2
    [*] --> NEW_INTAKE : User Goal / Prospect Details
    NEW_INTAKE --> IN_RESEARCH : SDROrchestrator -> ProspectResearchAgent
    IN_RESEARCH --> IN_FIRMOGRAPHICS : ProspectResearchAgent -> CompanyIntelligenceAgent
    IN_FIRMOGRAPHICS --> IN_BANT_EVALUATION : CompanyIntelligenceAgent -> LeadQualificationAgent
    
    IN_BANT_EVALUATION --> LOW_SCORE_NURTURE : BANT Score < 50
    IN_BANT_EVALUATION --> HIGH_SCORE_APPROVAL : BANT Score >= 80 (HOT)
    IN_BANT_EVALUATION --> IN_COPYWRITING : 50 <= BANT Score < 80
    
    HIGH_SCORE_APPROVAL --> IN_COPYWRITING : Human Approved
    HIGH_SCORE_APPROVAL --> REVISED_DRAFT : Human Rejected / Edit
    
    IN_COPYWRITING --> IN_SCHEDULING : EmailWriterAgent -> MeetingCoordinatorAgent
    IN_SCHEDULING --> IN_CRM_UPDATE : MeetingCoordinatorAgent -> CRMManagerAgent
    IN_CRM_UPDATE --> EXECUTIVE_REPORT_READY : CRMManagerAgent -> SDROrchestrator
    
    LOW_SCORE_NURTURE --> [*]
    EXECUTIVE_REPORT_READY --> [*]
```

---

## 4. Multi-Provider Failover Architecture

The system utilizes a resilient LLM Gateway inside `agents/base.py`:
1. **Primary Provider**: Google Gemini 2.5 Flash (`google-genai` SDK) -> Sub-1.5s latency, high structural compliance.
2. **Failover Provider**: Groq LLaMA 3.1 70B (`groq` SDK) -> Zero-downtime failover if Gemini encounters rate limits.
3. **Deterministic Local Fallback**: Regex-powered JSON repair ensures zero application crashes even with markdown code fences.
