"""
CRM Lifecycle & Pipeline Management Tool
========================================
Manages CRM leads, lifecycle stages, deal health scores, and pipeline aggregation.
"""

from typing import Dict, Any, List, Optional
from database.db import get_db


class CRMTool:
    """Provides CRM read/write operations and pipeline status management."""

    def __init__(self):
        self.db = get_db()

    def create_or_update_lead(self, lead_data: Dict[str, Any]) -> str:
        """Upserts a lead record into persistent CRM database."""
        return self.db.upsert_crm_lead(lead_data)

    def get_lead(self, lead_id: str) -> Optional[Dict[str, Any]]:
        """Retrieves a single lead by ID from persistent CRM database."""
        leads = self.db.get_all_leads()
        return next((l for l in leads if l["lead_id"] == lead_id), None)

    def transition_stage(self, lead_id: str, new_stage: str, next_action: str = "") -> bool:
        """Moves lead to a new sales pipeline stage."""
        leads = self.db.get_all_leads()
        lead = next((l for l in leads if l["lead_id"] == lead_id), None)
        if not lead:
            return False
        
        lead["pipeline_stage"] = new_stage
        if next_action:
            lead["next_action"] = next_action
        
        self.db.upsert_crm_lead(lead)
        self.db.log_audit("CRMTool", "STAGE_TRANSITION", "SUCCESS", f"Lead {lead_id} moved to {new_stage}", lead_id=lead_id)
        return True

    def get_pipeline_snapshot(self) -> Dict[str, Any]:
        """Returns executive KPI snapshot of the CRM pipeline."""
        return self.db.get_pipeline_metrics()

    def list_leads(self) -> List[Dict[str, Any]]:
        """Returns all leads in CRM table."""
        return self.db.get_all_leads()
