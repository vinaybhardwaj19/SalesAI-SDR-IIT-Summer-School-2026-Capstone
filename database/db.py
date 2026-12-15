"""
SQLite Persistent Relational Database Layer for SalesAI SDR
"""

import os
import json
import re
import sqlite3
import threading
import uuid
from datetime import datetime
from typing import List, Dict, Any, Optional


def _parse_deal_value_usd(deal_str: Any) -> int:
    """Parse deal strings/ranges like '$15k-$35k', '$120k', '$1.2M' into integer USD."""
    text = str(deal_str or "").strip().lower()
    if not text:
        return 0
    multipliers = {"k": 1_000, "m": 1_000_000, "b": 1_000_000_000, "": 1}
    matches = re.findall(r"(?:\$\s*)?(\d+(?:,\d{3})*(?:\.\d+)?)\s*([kmb])?\b", text)
    values: List[float] = []
    for num_str, suffix in matches:
        try:
            num = float(num_str.replace(",", ""))
        except ValueError:
            continue
        values.append(num * multipliers.get(suffix or "", 1))
    if not values:
        return 0
    if len(values) >= 2:
        return int(round((values[0] + values[1]) / 2.0))
    return int(round(values[0]))

DEFAULT_DB_PATH = os.environ.get("SALESAI_DB_PATH") or os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "salesai.db"
)


class DatabaseManager:
    """Manages persistent SQLite operations for leads, research, meetings, and audit trails."""

    def __init__(self, db_path: str = DEFAULT_DB_PATH):
        self.db_path = db_path or DEFAULT_DB_PATH
        parent = os.path.dirname(os.path.abspath(self.db_path))
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._lock = threading.RLock()
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, timeout=30.0, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL;")
        conn.execute("PRAGMA synchronous=NORMAL;")
        conn.execute("PRAGMA foreign_keys=ON;")
        return conn

    def _init_db(self):
        """Initializes tables with proper foreign keys and indexes."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            
            # Prospects table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS prospects (
                id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                contact_name TEXT,
                contact_email TEXT,
                contact_role TEXT,
                industry TEXT,
                website TEXT,
                company_size TEXT,
                business_summary TEXT,
                tech_stack_json TEXT,
                pain_points_json TEXT,
                buying_signals_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # Qualifications table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS qualifications (
                id TEXT PRIMARY KEY,
                prospect_id TEXT NOT NULL,
                lead_score INTEGER NOT NULL,
                classification TEXT NOT NULL,
                company_fit_score INTEGER,
                buying_intent_score INTEGER,
                deal_probability_pct INTEGER,
                estimated_deal_size TEXT,
                budget_signal TEXT,
                timeline TEXT,
                bant_json TEXT,
                reasoning_summary TEXT,
                recommended_action TEXT,
                requires_human_approval INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (prospect_id) REFERENCES prospects (id)
            )
            """)

            # Outreach emails table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS outreach_emails (
                id TEXT PRIMARY KEY,
                prospect_id TEXT NOT NULL,
                subject_a TEXT NOT NULL,
                subject_b TEXT,
                recipient_email TEXT NOT NULL,
                body_text TEXT NOT NULL,
                body_html TEXT,
                call_to_action TEXT,
                touch_type TEXT DEFAULT 'COLD_INTRO',
                approval_status TEXT DEFAULT 'PENDING_APPROVAL',
                sent_at TIMESTAMP,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (prospect_id) REFERENCES prospects (id)
            )
            """)

            # Meetings table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS meetings (
                id TEXT PRIMARY KEY,
                prospect_id TEXT NOT NULL,
                title TEXT NOT NULL,
                scheduled_start TIMESTAMP,
                scheduled_end TIMESTAMP,
                duration_minutes INTEGER DEFAULT 30,
                platform TEXT DEFAULT 'Google Meet',
                meeting_link TEXT,
                status TEXT DEFAULT 'PROPOSED',
                agenda_topics_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (prospect_id) REFERENCES prospects (id)
            )
            """)

            # CRM Lead master records
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS crm_leads (
                lead_id TEXT PRIMARY KEY,
                company_name TEXT NOT NULL,
                contact_name TEXT NOT NULL,
                contact_email TEXT,
                contact_role TEXT,
                industry TEXT,
                lead_score INTEGER NOT NULL,
                lead_temperature TEXT NOT NULL,
                pipeline_stage TEXT NOT NULL,
                deal_size_estimate TEXT,
                win_probability_pct INTEGER,
                assigned_rep TEXT DEFAULT 'Vinay Bhardwaj',
                next_action TEXT,
                next_action_due TEXT,
                notes_summary TEXT,
                approval_status TEXT DEFAULT 'NOT_REQUIRED',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # Audit logs table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS audit_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                log_id TEXT NOT NULL,
                lead_id TEXT,
                agent_name TEXT NOT NULL,
                action_type TEXT NOT NULL,
                status TEXT NOT NULL,
                details TEXT NOT NULL,
                metadata_json TEXT,
                timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

            # Human Approval Requests table
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS approval_requests (
                id TEXT PRIMARY KEY,
                lead_id TEXT NOT NULL,
                item_type TEXT NOT NULL,
                payload_json TEXT NOT NULL,
                status TEXT DEFAULT 'PENDING',
                reviewed_by TEXT,
                reviewed_at TIMESTAMP,
                comments TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

            conn.commit()

    # --------------------------------------------------------------------------
    # CRUD Operations
    # --------------------------------------------------------------------------

    def save_prospect(self, data: Dict[str, Any]) -> str:
        prospect_id = data.get("id") or f"PROS-{int(datetime.now().timestamp())}"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO prospects 
            (id, company_name, contact_name, contact_email, contact_role, industry, website, company_size, business_summary, tech_stack_json, pain_points_json, buying_signals_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                prospect_id,
                data.get("company_name", ""),
                data.get("contact_name", ""),
                data.get("contact_email", ""),
                data.get("contact_role", ""),
                data.get("industry", ""),
                data.get("website", ""),
                data.get("company_size", "50-200"),
                data.get("business_summary", ""),
                json.dumps(data.get("tech_stack", [])),
                json.dumps(data.get("potential_pain_points", [])),
                json.dumps(data.get("buying_signals", []))
            ))
            conn.commit()
        return prospect_id

    def _ensure_prospect_stub(self, cursor: sqlite3.Cursor, prospect_id: str, fallback_company: str = "Enterprise Prospect") -> None:
        if prospect_id:
            cursor.execute(
                "INSERT OR IGNORE INTO prospects (id, company_name) VALUES (?, ?)",
                (prospect_id, fallback_company),
            )

    def save_qualification(self, data: Dict[str, Any]) -> str:
        qual_id = data.get("id") or f"QUAL-{int(datetime.now().timestamp())}-{uuid.uuid4().hex[:6]}"
        prospect_id = data.get("prospect_id", "")
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            self._ensure_prospect_stub(cursor, prospect_id)
            cursor.execute("""
            INSERT OR REPLACE INTO qualifications
            (id, prospect_id, lead_score, classification, company_fit_score, buying_intent_score, deal_probability_pct, estimated_deal_size, budget_signal, timeline, bant_json, reasoning_summary, recommended_action, requires_human_approval)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                qual_id,
                prospect_id,
                data.get("lead_score", 0),
                str(data.get("classification", "WARM")),
                data.get("company_fit_score", 0),
                data.get("buying_intent_score", 0),
                data.get("deal_probability_pct", 0),
                data.get("estimated_deal_size", "$10k-$25k"),
                data.get("budget_signal", "HIGH"),
                data.get("timeline", "SHORT_TERM"),
                json.dumps(data.get("bant_breakdown", {})),
                data.get("reasoning_summary", ""),
                str(data.get("recommended_action", "IMMEDIATE_PERSONALIZED_OUTREACH")),
                1 if data.get("requires_human_approval") else 0
            ))
            conn.commit()
        return qual_id

    def save_outreach_email(self, data: Dict[str, Any]) -> str:
        email_id = data.get("id") or f"EMAIL-{int(datetime.now().timestamp())}-{uuid.uuid4().hex[:6]}"
        prospect_id = data.get("prospect_id", "")
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            self._ensure_prospect_stub(cursor, prospect_id)
            cursor.execute("""
            INSERT OR REPLACE INTO outreach_emails
            (id, prospect_id, subject_a, subject_b, recipient_email, body_text, body_html, call_to_action, touch_type, approval_status)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                email_id,
                prospect_id,
                data.get("subject_line_a", ""),
                data.get("subject_line_b", ""),
                data.get("recipient_email", ""),
                data.get("body_text", ""),
                data.get("body_html", ""),
                data.get("call_to_action", ""),
                data.get("touch_type", "COLD_INTRO"),
                data.get("approval_status", "PENDING_APPROVAL")
            ))
            conn.commit()
        return email_id

    def save_meeting(self, data: Dict[str, Any]) -> str:
        meeting_id = data.get("id") or f"MEET-{int(datetime.now().timestamp())}-{uuid.uuid4().hex[:6]}"
        prospect_id = data.get("prospect_id", "")
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            self._ensure_prospect_stub(cursor, prospect_id)
            cursor.execute("""
            INSERT OR REPLACE INTO meetings
            (id, prospect_id, title, scheduled_start, scheduled_end, duration_minutes, platform, meeting_link, status, agenda_topics_json)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                meeting_id,
                prospect_id,
                data.get("title", "Discovery Call"),
                data.get("scheduled_start"),
                data.get("scheduled_end"),
                data.get("duration_minutes", 30),
                data.get("platform", "Google Meet"),
                data.get("meeting_link", "https://meet.google.com/xyz-sales-demo"),
                data.get("status", "PROPOSED"),
                json.dumps(data.get("agenda_topics", []))
            ))
            conn.commit()
        return meeting_id

    def upsert_crm_lead(self, data: Dict[str, Any]) -> str:
        lead_id = data.get("lead_id") or f"LEAD-{int(datetime.now().timestamp())}"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO crm_leads
            (lead_id, company_name, contact_name, contact_email, contact_role, industry, lead_score, lead_temperature, pipeline_stage, deal_size_estimate, win_probability_pct, assigned_rep, next_action, next_action_due, notes_summary, approval_status, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            """, (
                lead_id,
                data.get("company_name", ""),
                data.get("contact_name", ""),
                data.get("contact_email", ""),
                data.get("contact_role", ""),
                data.get("industry", ""),
                data.get("lead_score", 0),
                str(data.get("lead_temperature", "WARM")),
                str(data.get("pipeline_stage", "QUALIFIED_LEAD")),
                data.get("deal_size_estimate", "$15k-$35k"),
                data.get("win_probability_pct", 50),
                data.get("assigned_rep", "Vinay Bhardwaj"),
                data.get("next_action", "Send intro email"),
                data.get("next_action_due", "Within 24 hours"),
                data.get("notes_summary", ""),
                str(data.get("approval_status", "NOT_REQUIRED"))
            ))
            conn.commit()
        return lead_id

    def log_audit(self, agent_name: str, action_type: str, status: str, details: str, lead_id: Optional[str] = None, metadata: Optional[Dict] = None):
        log_id = f"LOG-{int(datetime.now().timestamp())}-{uuid.uuid4().hex[:6]}"
        with self._lock, self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO audit_logs (log_id, lead_id, agent_name, action_type, status, details, metadata_json)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                log_id,
                lead_id,
                agent_name,
                action_type,
                status,
                details,
                json.dumps(metadata or {})
            ))
            conn.commit()

    def create_approval_request(self, lead_id: str, item_type: str, payload: Dict[str, Any]) -> str:
        req_id = f"APPR-{int(datetime.now().timestamp())}"
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO approval_requests (id, lead_id, item_type, payload_json, status)
            VALUES (?, ?, ?, ?, 'PENDING')
            """, (
                req_id,
                lead_id,
                item_type,
                json.dumps(payload)
            ))
            conn.commit()
        return req_id

    def resolve_approval(self, req_id: str, status: str, comments: str = "", reviewer: str = "Manager") -> bool:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            UPDATE approval_requests
            SET status = ?, comments = ?, reviewed_by = ?, reviewed_at = CURRENT_TIMESTAMP
            WHERE id = ?
            """, (status, comments, reviewer, req_id))
            conn.commit()
            return cursor.rowcount > 0

    def get_all_leads(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM crm_leads ORDER BY updated_at DESC")
            return [dict(row) for row in cursor.fetchall()]

    def get_audit_logs(self, lead_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            if lead_id:
                cursor.execute("SELECT * FROM audit_logs WHERE lead_id = ? ORDER BY id ASC", (lead_id,))
            else:
                cursor.execute("SELECT * FROM audit_logs ORDER BY id DESC LIMIT 50")
            return [dict(row) for row in cursor.fetchall()]

    def get_pending_approvals(self) -> List[Dict[str, Any]]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM approval_requests WHERE status = 'PENDING' ORDER BY created_at DESC")
            rows = cursor.fetchall()
            results = []
            for r in rows:
                item = dict(r)
                item["payload"] = json.loads(item["payload_json"])
                results.append(item)
            return results

    def get_pipeline_metrics(self) -> Dict[str, Any]:
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT COUNT(*) as total, AVG(lead_score) as avg_score FROM crm_leads")
            tot_row = cursor.fetchone()
            total = tot_row["total"] if tot_row else 0
            avg_score = round(tot_row["avg_score"] or 0, 1) if tot_row else 0

            cursor.execute("SELECT lead_temperature, COUNT(*) as cnt FROM crm_leads GROUP BY lead_temperature")
            temp_counts = {r["lead_temperature"]: r["cnt"] for r in cursor.fetchall()}

            cursor.execute("SELECT COUNT(*) as cnt FROM approval_requests WHERE status = 'PENDING'")
            pending_appr = cursor.fetchone()["cnt"]

            cursor.execute("SELECT COUNT(*) as cnt FROM meetings")
            meetings_cnt = cursor.fetchone()["cnt"]

            cursor.execute("SELECT COUNT(*) as cnt FROM outreach_emails WHERE approval_status = 'SENT'")
            emails_sent = cursor.fetchone()["cnt"]

            cursor.execute("SELECT deal_size_estimate FROM crm_leads")
            total_pipeline_usd = sum(
                _parse_deal_value_usd(r["deal_size_estimate"]) for r in cursor.fetchall()
            )

            return {
                "total_leads": total,
                "hot_leads_count": temp_counts.get("HOT", 0),
                "warm_leads_count": temp_counts.get("WARM", 0),
                "cold_leads_count": temp_counts.get("COLD", 0),
                "average_lead_score": avg_score,
                "total_pipeline_value_estimate": f"${total_pipeline_usd:,}",
                "meetings_scheduled_count": meetings_cnt,
                "emails_sent_count": emails_sent,
                "pending_approvals_count": pending_appr
            }


_db_instance = None

def get_db(db_path: str = DEFAULT_DB_PATH) -> DatabaseManager:
    global _db_instance
    if _db_instance is None:
        _db_instance = DatabaseManager(db_path)
    return _db_instance
