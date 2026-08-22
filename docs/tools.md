# Tools & Capabilities Documentation
## SalesAI SDR — OpenAI Agents SDK Capstone
**Candidate / Author**: Vinay Bhardwaj

---

## Overview

In alignment with **Course Notebook 4 (Anatomy of a Modern AI Agent — Part 1)**, tools are bounded capabilities exposed to autonomous agents. The model has the *capability to propose* an action, but the runtime controls the *permission to execute*.

---

## The 6 Genuine Tools

### 1. `WebResearchTool` (`tools/web_research.py`)
* **Purpose**: Performs executive profiling and queries live web signals (funding news, headcount growth, press releases).
* **Inputs**:
  * `company_name: str`
  * `website: str`
* **Output**: Structured dictionary containing `recent_signals`, `domain_authority`, `news_headlines`, and `verified_sources`.
* **Assigned Agent**: `ProspectResearchAgent`.

### 2. `CompanyIntelligenceTool` (`tools/company_intelligence.py`)
* **Purpose**: Inspects technology stack footprints and evaluates firmographic maturity.
* **Detected Technologies**: Salesforce, HubSpot, PostgreSQL, Google Workspace, Segment, Slack, Datadog.
* **Output**: Firmographic dictionary with `tech_stack`, `employee_tier`, `arr_estimate`, and `automation_readiness`.
* **Assigned Agent**: `CompanyIntelligenceAgent`.

### 3. `EmailTool` (`tools/email_tool.py`)
* **Purpose**: Formats branded, responsive HTML sales proposals and enforces safety approval gates before external dispatch.
* **Safety Gate**: Rejects any live dispatch if `approved=False` or if a HOT lead has not been cleared by a human manager.
* **Output**: Email formatting metadata and dispatch audit ID.
* **Assigned Agent**: `EmailWriterAgent`.

### 4. `CalendarTool` (`tools/calendar_tool.py`)
* **Purpose**: Computes business day discovery slots (10:00 AM – 5:00 PM) avoiding weekends and generates Google Meet video links.
* **Inputs**: `count: int`, `duration_minutes: int`.
* **Output**: List of `MeetingSlot` objects with ISO timestamps and platform URLs.
* **Assigned Agent**: `MeetingCoordinatorAgent`.

### 5. `CRMTool` (`tools/crm_tool.py`)
* **Purpose**: Manages relational sales lifecycle states (`QUALIFIED_LEAD` $\rightarrow$ `OUTREACH_PENDING_APPROVAL` $\rightarrow$ `OUTREACH_DISPATCHED` $\rightarrow$ `MEETING_SCHEDULED`).
* **Operations**: `create_or_update_lead`, `get_lead`, `transition_stage`, `get_pipeline_snapshot`.
* **Assigned Agent**: `CRMManagerAgent`.

### 6. `DatabaseTool` (`tools/database_tool.py`)
* **Purpose**: Persistent SQLite database driver providing ACID-compliant CRUD operations across 7 tables.
* **Tables**: `prospects`, `qualifications`, `outreach_emails`, `meetings`, `crm_leads`, `sessions`, `audit_logs`, `approval_requests`.
* **Assigned Agent**: `CRMManagerAgent` & `SDROrchestratorAgent`.
