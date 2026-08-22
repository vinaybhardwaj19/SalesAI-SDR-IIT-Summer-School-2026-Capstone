# Human-in-the-Loop (HITL) Safety Gate
## SalesAI SDR — Approval Workflows & Guardrails (Course Notebook 2 & 5)
**Candidate / Author**: Vinay Bhardwaj

---

## 1. Safety Gate Rationale

In high-stakes B2B sales automation, fully autonomous outbound communication to enterprise executives carries brand and legal risks. In accordance with Course Notebook 2 (Rational Agents & Bounded Autonomy) and Notebook 5 (Acting vs. Evaluating):
* **Hot Leads ($\ge 80$ BANT Score)** represent deals worth $\$24,000 - \$48,000+$ ARR.
* For these tier-1 targets, the system automatically triggers a **Human Approval Gate**.

---

## 2. Gate State Machine

```mermaid
stateDiagram-v2
    [*] --> LeadQualification
    LeadQualification --> BANT_Evaluation
    
    state BANT_Evaluation <<choice>>
    BANT_Evaluation --> HotLead : Score >= 80
    BANT_Evaluation --> StandardLead : Score < 80

    HotLead --> OutreachDrafting
    OutreachDrafting --> OutreachEvaluation : Reflection Check
    OutreachEvaluation --> ApprovalGate : PENDING_APPROVAL

    state ApprovalGate {
        [*] --> HumanReview
        HumanReview --> Approved : Click APPROVE
        HumanReview --> Rejected : Click REJECT
        HumanReview --> Edited : Click EDIT
    }

    Approved --> EmailToolDispatch : Live Dispatch
    EmailToolDispatch --> CRM_Dispatched : Stage -> OUTREACH_DISPATCHED
    
    Rejected --> CRM_Rejected : Stage -> REVISION_REQUIRED
    Edited --> OutreachDrafting : Update Draft
```

---

## 3. Real Code Enforcement

1. **`LeadQualificationAgent`** flags `requires_human_approval = True`.
2. **`EmailTool.dispatch_email()`** explicitly blocks dispatch if `approved == False`:
   ```python
   if not approved:
       return {"status": "BLOCKED", "reason": "Requires human approval before external dispatch"}
   ```
3. **`db.resolve_approval()`** transitions SQLite state from `PENDING` to `APPROVED` or `REJECTED`.
