# Memory & Context Architecture
## SalesAI SDR — Multi-Turn & Long-Term Memory (Course Notebook 6)
**Candidate / Author**: Vinay Bhardwaj

---

## 1. Multi-Turn Session Memory (`SQLiteSession`)

Course Notebook 6 introduces `SQLiteSession` for long-term multi-turn memory. SalesAI SDR implements `SQLiteSession` in `memory/session_manager.py` backed by SQLite (`salesai.db`).

### Schema (`sessions` Table)
```sql
CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    target_company TEXT,
    target_contact TEXT,
    current_agent TEXT,
    context_variables_json TEXT,
    history_json TEXT,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

### Demonstrable Multi-Turn Flow
* **Run 1 (Initial Research)**: Target "TechVision Solutions" is researched, BANT qualified (Score: 94/100), and outreach is generated. Complete findings are saved to `SQLiteSession("DEMO-SESS-TECHVISION-101")`.
* **Run 2 (Memory Query)**: A subsequent user prompt *"What were the main pain points we found?"* passes `session_id="DEMO-SESS-TECHVISION-101"`. The agent queries `SQLiteSession`, extracts the exact pain points, and returns them without repeating web research or LLM re-computation.

---

## 2. Context Separation (Course Notebook 6)

SalesAI SDR strictly separates:
1. **Model-Visible Context**: User inputs, specialized system instructions, and tool result observations.
2. **Local Application Context (`RunContextWrapper`)**: Database handles, active user credentials, internal audit IDs, and CRM connection parameters that are NOT leaked into prompt tokens.
