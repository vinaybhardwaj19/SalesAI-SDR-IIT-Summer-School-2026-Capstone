# Agent Handoff Protocols & Branching Specifications
## SalesAI SDR — Multi-Agent Communication Architecture

---

## 1. Explicit Agent Handoff Protocol

Each agent-to-agent transition in SalesAI SDR follows a strict typed handoff protocol managed by the `SessionContextManager` and audited in SQLite:

```
[SDROrchestratorAgent]
       │
       ▼ (Handoff 1: Target Context)
[ProspectResearchAgent] ──> Fetches Web News & Contact Persona
       │
       ▼ (Handoff 2: Research Dossier)
[CompanyIntelligenceAgent] ──> Analyzes Tech Stack & Gaps
       │
       ▼ (Handoff 3: Full Firmographic Intel)
[LeadQualificationAgent] ──> Quantitative BANT Score (0-100)
       │
       ├── (Branch A: Score < 50) ──> [Disqualify & Nurture]
       │
       └── (Branch B: Score >= 50) ──> [EmailWriterAgent]
                                              │
                                              ▼ (Handoff 4: Outreach Package)
                                       [MeetingCoordinatorAgent]
                                              │
                                              ▼ (Handoff 5: Meeting Plan)
                                       [CRMManagerAgent]
                                              │
                                              ▼ (Handoff 6: CRM State)
                                       [Executive Sales Report]
```

---

## 2. Dynamic Branching Logic

### Branch 1: High-Value / Hot Lead (`lead_score >= 80`)
* **Trigger**: BANT Score >= 80 or Tier-1 ARR ($25k+).
* **Action**: Flags `requires_human_approval = True`. Creates a pending approval ticket in the database.
* **Safety Gate**: Pauses automatic email dispatch and presents `APPROVE / REJECT / EDIT` controls to the sales manager.

### Branch 2: Medium Quality Lead (`50 <= lead_score < 80`)
* **Trigger**: Standard BANT alignment with moderate buying signals.
* **Action**: Generates standard 5-touch email cadence and queues slots without blocking.

### Branch 3: Low Quality / Unqualified Lead (`lead_score < 50`)
* **Trigger**: Missing budget or lack of decision-making authority.
* **Action**: Bypasses active outreach; moves lead directly to `NURTURE` stage in CRM table.

---

## 3. Persistent Memory & State Recovery

The `SessionContextManager` retains:
1. **Target Metadata**: Company name, contact, industry, budget.
2. **Step Outputs**: Structured JSON outputs from all prior agents.
3. **Handoff History**: Array of `{from_agent, to_agent, timestamp, summary}`.
4. **Chat History**: Multi-turn rolling conversational buffer for consultative coaching and roleplay.
