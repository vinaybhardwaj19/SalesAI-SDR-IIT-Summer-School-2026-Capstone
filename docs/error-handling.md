# Error Handling, Bounded Retries & Graceful Degradation
## SalesAI SDR — Fault Tolerance & Observability (Course Notebook 5)
**Candidate / Author**: Vinay Bhardwaj

---

## 1. Failure Classification

Course Notebook 5 defines failure taxonomy. SalesAI SDR categorizes runtime failures into:

| Failure Type | Example Trigger | Recovery Policy |
|---|---|---|
| **TRANSIENT** | Network timeout / rate limit on WebResearch | Bounded retry (max 2 attempts) with backoff |
| **INPUT_ERROR** | Missing company name or invalid domain | Default schema repair with bounded fallback |
| **RESOURCE_CONFLICT** | Calendar slot booked or API unavailable | Graceful degradation: flag meeting as `PENDING_MANUAL_HOLD` |
| **QUALITY_FAILURE** | Email fails OutreachEvaluator rubric | Reflection trigger: local copy revision |
| **PERMISSION_ERROR** | Unapproved outreach dispatch | Block external call $\rightarrow$ trigger Human Approval Gate |

---

## 2. Bounded Retries

In alignment with **Part 19 of the Master Instruction**, the system prohibits infinite retry loops:
```python
def execute_with_retry(self, tool_func, args=(), max_attempts=2):
    attempt = 1
    while attempt <= max_attempts:
        try:
            return tool_func(*args), "SUCCESS"
        except Exception as e:
            attempt += 1
            if attempt > max_attempts:
                return None, f"FAILED_AFTER_RETRIES: {str(e)}"
```

---

## 3. Graceful Degradation

If external dispatch or scheduling fails:
* **Completed Work is Preserved**: Prospect research, BANT score, and drafted copy remain saved in SQLite.
* **Honest Audit**: The system never fakes a successful booking or email dispatch when a tool fails.
