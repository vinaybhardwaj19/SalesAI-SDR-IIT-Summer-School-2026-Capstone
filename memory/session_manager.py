"""
SQLiteSession & Persistent Multi-Turn Session Memory Manager
============================================================
Implements SQLiteSession from Course Notebook 6 for long-term multi-turn memory.
"""

import json
import sqlite3
from typing import Dict, Any, List, Optional
from datetime import datetime
from database.db import get_db, DEFAULT_DB_PATH


class SQLiteSession:
    """
    Persistent Session Context matching OpenAI Agents SDK SQLiteSession pattern.
    Preserves multi-turn conversational memory, prospect research dossiers, and sales progress.
    """

    def __init__(self, session_id: str, db_path: str = DEFAULT_DB_PATH):
        self.session_id = session_id
        self.db_path = db_path
        self._init_session_table()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_session_table(self):
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                target_company TEXT,
                target_contact TEXT,
                current_agent TEXT,
                context_variables_json TEXT,
                history_json TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)
            conn.commit()

    def save_state(self, target_company: str, target_contact: str, current_agent: str, context_variables: Dict[str, Any], history: List[Dict[str, str]]):
        """Persists session state into SQLite."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT OR REPLACE INTO sessions 
            (session_id, target_company, target_contact, current_agent, context_variables_json, history_json, updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                self.session_id,
                target_company,
                target_contact,
                current_agent,
                json.dumps(context_variables, default=str),
                json.dumps(history, default=str),
                datetime.now().isoformat()
            ))
            conn.commit()

    def load_state(self) -> Optional[Dict[str, Any]]:
        """Loads persistent session state from SQLite."""
        with self._get_connection() as conn:
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM sessions WHERE session_id = ?", (self.session_id,))
            row = cursor.fetchone()
            if row:
                return {
                    "session_id": row["session_id"],
                    "target_company": row["target_company"],
                    "target_contact": row["target_contact"],
                    "current_agent": row["current_agent"],
                    "context_variables": json.loads(row["context_variables_json"] or "{}"),
                    "history": json.loads(row["history_json"] or "[]"),
                    "created_at": row["created_at"],
                    "updated_at": row["updated_at"]
                }
        return None


class SessionContextManager:
    """Manages active session context across multi-agent handoffs with persistent SQLite backing."""

    def __init__(self):
        self.active_sessions: Dict[str, Dict[str, Any]] = {}
        self.chat_buffers: Dict[str, List[Dict[str, str]]] = {}
        self.db = get_db()

    def create_session(self, session_id: str, initial_context: Dict[str, Any]) -> Dict[str, Any]:
        """Initializes a new SDR agent session and persists to SQLite."""
        session_data = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "target_company": initial_context.get("company_name", ""),
            "target_contact": initial_context.get("contact_name", ""),
            "current_agent": "SDR_Orchestrator",
            "execution_status": "INITIALIZED",
            "context": initial_context,
            "research_data": None,
            "company_intel": None,
            "qualification_data": None,
            "outreach_data": None,
            "meeting_data": None,
            "crm_data": None,
            "handoff_trace": []
        }
        self.active_sessions[session_id] = session_data
        
        # Persist via SQLiteSession
        sql_sess = SQLiteSession(session_id)
        sql_sess.save_state(
            target_company=session_data["target_company"],
            target_contact=session_data["target_contact"],
            current_agent="SDR_Orchestrator",
            context_variables=session_data,
            history=[]
        )
        return session_data

    def get_session(self, session_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves session state from memory or SQLite fallback."""
        if session_id in self.active_sessions:
            return self.active_sessions[session_id]
        
        # Check SQLite
        sql_sess = SQLiteSession(session_id)
        persisted = sql_sess.load_state()
        if persisted:
            self.active_sessions[session_id] = persisted["context_variables"]
            return self.active_sessions[session_id]
        return None

    def record_handoff(self, session_id: str, from_agent: str, to_agent: str, payload_summary: str):
        """Records an explicit agent-to-agent delegation in memory and audit logs."""
        session = self.get_session(session_id)
        if session:
            handoff_entry = {
                "timestamp": datetime.now().isoformat(),
                "from_agent": from_agent,
                "to_agent": to_agent,
                "summary": payload_summary
            }
            session["handoff_trace"].append(handoff_entry)
            session["current_agent"] = to_agent
            session["updated_at"] = datetime.now().isoformat()

            # Persist to database audit log
            self.db.log_audit(
                agent_name=from_agent,
                action_type="AGENT_HANDOFF",
                status="SUCCESS",
                details=f"Handed off to {to_agent}: {payload_summary}",
                lead_id=session.get("target_company")
            )
            
            # Sync SQLiteSession
            sql_sess = SQLiteSession(session_id)
            sql_sess.save_state(
                target_company=session.get("target_company", ""),
                target_contact=session.get("target_contact", ""),
                current_agent=to_agent,
                context_variables=session,
                history=self.get_chat_history(session_id)
            )

    def update_agent_output(self, session_id: str, agent_type: str, output_data: Dict[str, Any]):
        """Saves structured agent output into the active session context."""
        session = self.get_session(session_id)
        if session:
            key_map = {
                "research": "research_data",
                "company_intel": "company_intel",
                "qualification": "qualification_data",
                "outreach": "outreach_data",
                "meeting": "meeting_data",
                "crm": "crm_data"
            }
            if agent_type in key_map:
                session[key_map[agent_type]] = output_data
            session["updated_at"] = datetime.now().isoformat()

            # Sync SQLiteSession
            sql_sess = SQLiteSession(session_id)
            sql_sess.save_state(
                target_company=session.get("target_company", ""),
                target_contact=session.get("target_contact", ""),
                current_agent=session.get("current_agent", "SDR_Orchestrator"),
                context_variables=session,
                history=self.get_chat_history(session_id)
            )

    def append_chat_message(self, session_id: str, role: str, content: str):
        """Appends a message to the conversational memory buffer (capped at last 12 turns)."""
        if session_id not in self.chat_buffers:
            self.chat_buffers[session_id] = []
        self.chat_buffers[session_id].append({"role": role, "content": content})
        if len(self.chat_buffers[session_id]) > 12:
            self.chat_buffers[session_id] = self.chat_buffers[session_id][-12:]

    def get_chat_history(self, session_id: str) -> List[Dict[str, str]]:
        """Retrieves conversational history."""
        return self.chat_buffers.get(session_id, [])


_session_mgr_instance = None

def get_session_manager() -> SessionContextManager:
    global _session_mgr_instance
    if _session_mgr_instance is None:
        _session_mgr_instance = SessionContextManager()
    return _session_mgr_instance
