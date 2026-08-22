# SalesAI — Autonomous Multi-Agent AI Sales Development Representative (SDR)
### IIT Summer School 2026 · AI Tools & Automation Track · Capstone Project 1
**Candidate / Author**: Vinay Bhardwaj  
**Technology Stack**: OpenAI Agents SDK Architecture · FastAPI · Python 3.12 · SQLite · Glassmorphic Web Dashboard

---

## 1. Project Title & Problem Statement
In modern B2B commercial sales, Sales Development Representatives (SDRs) spend over **65% of their working hours** manually searching company data, digging through news for buying triggers, validating BANT criteria, drafting cold emails, and logging entries into CRMs. This causes high lead response latency ($>4$ hours) and inconsistent lead qualification.

**SalesAI SDR** is an enterprise-grade multi-agent autonomous system built using the **OpenAI Agents SDK Architecture** and principles taught across **IIT Course Notebooks 1–6**. It automates end-to-end prospect research, firmographics, quantitative BANT scoring, hyper-personalized email copywriting, calendar booking, and CRM state machines with strict Human-in-the-Loop (HITL) governance.

---

## 2. Six Specialized AI Agents & Responsibilities

```mermaid
graph TD
    User([User / Prospect Intake]) --> Orch[SDROrchestratorAgent]
    Orch --> A1[1. ProspectResearchAgent]
    A1 -->|Handoff 1| A2[2. CompanyIntelligenceAgent]
    A2 -->|Handoff 2| A3[3. LeadQualificationAgent]
    
    A3 -->|BANT >= 80 HOT| Gate[Human Approval Gate]
    A3 -->|Handoff 3| A4[4. EmailWriterAgent]
    A4 -->|Reflection Loop| Eval[OutreachEvaluatorAgent]
    Eval -->|Handoff 4| A5[5. MeetingCoordinatorAgent]
    A5 -->|Handoff 5| A6[6. CRMManagerAgent]
    A6 --> DB[(SQLite Database: salesai.db)]
```

1. **`ProspectResearchAgent`** (`agents/prospect_research.py`): Performs web research, extracts operational pain points, and identifies buying signals (`ProspectResearchOutput`).
2. **`CompanyIntelligenceAgent`** (`agents/company_intelligence.py`): Detects technology stack footprints (Salesforce, HubSpot, Postgres, Slack) and analyzes ARR scale (`CompanyIntelligenceOutput`).
3. **`LeadQualificationAgent`** (`agents/lead_qualification.py`): Computes quantitative BANT score (Budget 0-25, Authority 0-25, Need 0-25, Timeline 0-25 $\rightarrow$ Total 0-100) and triggers human approval for HOT leads ($\ge 80$) (`LeadQualificationOutput`).
4. **`EmailWriterAgent`** (`agents/email_writer.py`): Generates Problem-Agitate-Solve (PAS) outreach sequences, A/B subject lines, and LinkedIn InMails (`OutreachPackageOutput`).
5. **`OutreachEvaluatorAgent`** (`agents/outreach_evaluator.py`): Reflects on and scores drafted copy against an 8-point executive rubric before human review (`OutreachEvaluationOutput`).
6. **`MeetingCoordinatorAgent`** (`agents/meeting_coordinator.py`): Calculates upcoming business discovery slots and generates Google Meet links (`MeetingPlanOutput`).
7. **`CRMManagerAgent`** (`agents/crm_manager.py`): Upserts relational lead state and manages pipeline stage machines in SQLite (`CRMRecordOutput`).

---

## 3. Six Real Tools & Capabilities

1. **`WebResearchTool`** (`tools/web_research.py`): Live company news and buying signal scraper.
2. **`CompanyIntelligenceTool`** (`tools/company_intelligence.py`): Tech stack and firmographic analyzer.
3. **`EmailTool`** (`tools/email_tool.py`): Branded responsive HTML formatter with human approval safety checks.
4. **`CalendarTool`** (`tools/calendar_tool.py`): Business slot availability engine and Google Meet generator.
5. **`CRMTool`** (`tools/crm_tool.py`): Relational lead lifecycle state machine.
6. **`DatabaseTool`** (`tools/database_tool.py`): SQLite persistence and audit trail driver.

---

## 4. Multi-Turn Session Memory (`SQLiteSession`)
Following **Course Notebook 6**, long-term memory is persisted across multiple user turns:
* **Run 1**: System executes 6-agent research for `TechVision Solutions` and saves state to `SQLiteSession("session_user_001")`.
* **Run 2**: User asks *"What were the main pain points we found?"* $\rightarrow$ The agent queries `SQLiteSession` from `salesai.db` and answers from verified memory without re-running web scraping.

---

## 5. Human-in-the-Loop (HITL) Safety Gate
* Leads scoring $\ge 80$ (HOT) trigger `requires_human_approval = True`.
* The dashboard displays an interactive amber approval banner with **`APPROVE`**, **`REJECT`**, and **`EDIT`** actions.
* External email dispatch is paused until human manager clearance.

---

## 6. How to Run Locally

### Prerequisites
* Python 3.10+ (tested on Python 3.12)
* Dependencies in `requirements.txt`: `fastapi`, `uvicorn`, `pydantic`, `openai`, `google-genai`, `groq`

### Installation
```bash
git clone <repo_url>
cd salesai-sdr
pip install -r requirements.txt
cp .env.example .env
```

### Launch Options

#### 1. Web Dashboard & REST API (Recommended)
```bash
python main.py
```
Open **[http://127.0.0.1:8000](http://127.0.0.1:8000)** in your browser.

#### 2. Run All 4 Demonstration Scenarios
```bash
python main.py --demo
```
Executes:
1. Normal 6-agent swarm flow (Plan $\rightarrow$ Act $\rightarrow$ Evaluate).
2. Multi-turn memory query (`SQLiteSession`).
3. Controlled failure recovery & graceful degradation.
4. Human approval gate state transition.

#### 3. Run Automated Unit & Integration Tests (12/12 Passing)
```bash
python main.py --test
```

#### 4. Interactive Terminal Mode
```bash
python main.py --cli
```

---

## 7. IIT Capstone Requirements Mapping

| Requirement | Implementation Evidence | Status |
|---|---|:---:|
| 5+ Specialized AI Agents | 6 Agents (`Prospect`, `Company`, `Qualify`, `Email`, `Evaluator`, `Meeting`, `CRM`) | **[PASS]** |
| 5+ Tools / APIs | 6 Tools (`Web`, `Company`, `Email`, `Calendar`, `CRM`, `Database`) | **[PASS]** |
| Real Agent Handoffs | Typed delegation loop in `Runner` and `SDROrchestratorAgent` | **[PASS]** |
| Persistent Memory | `SQLiteSession` in `memory/session_manager.py` | **[PASS]** |
| Structured Outputs | Validated Pydantic v2 schemas across all data contracts | **[PASS]** |
| Human Approval (HITL) | Safety gate for leads $\ge 80$ before external dispatch | **[PASS]** |
| Error Handling & Retries | Bounded retries (max 2), failure classification & graceful degradation | **[PASS]** |
| Complete Source Code | Modular codebase in `salesai-sdr/` | **[PASS]** |
| Architecture Docs | Complete documentation in `docs/` folder | **[PASS]** |
| Test Suite | 12/12 passing unit & integration tests (`main.py --test`) | **[PASS]** |