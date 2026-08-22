"""
Persistent Database Tool
========================
Provides structured database query, storage, and audit logging services.
"""

from typing import Dict, Any, List, Optional
from database.db import get_db


class DatabaseTool:
    """Agent tool wrapper around persistent SQLite database manager."""

    def __init__(self):
        self.db = get_db()

    def store_prospect_research(self, data: Dict[str, Any]) -> str:
        return self.db.save_prospect(data)

    def store_qualification_record(self, data: Dict[str, Any]) -> str:
        return self.db.save_qualification(data)

    def store_email_draft(self, data: Dict[str, Any]) -> str:
        return self.db.save_outreach_email(data)

    def store_meeting_booking(self, data: Dict[str, Any]) -> str:
        return self.db.save_meeting(data)

    def log_agent_interaction(self, agent_name: str, action_type: str, status: str, details: str, lead_id: Optional[str] = None, metadata: Optional[Dict] = None):
        self.db.log_audit(agent_name, action_type, status, details, lead_id=lead_id, metadata=metadata)

    def fetch_audit_trace(self, lead_id: Optional[str] = None) -> List[Dict[str, Any]]:
        return self.db.get_audit_logs(lead_id)

    def fetch_pending_approvals(self) -> List[Dict[str, Any]]:
        return self.db.get_pending_approvals()

    def submit_approval_decision(self, req_id: str, status: str, comments: str = "") -> bool:
        return self.db.resolve_approval(req_id, status, comments)
