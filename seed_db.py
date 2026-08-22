"""
Database Cleanup & Seed Utility
===============================
Purges duplicate/test records and seeds 3 clean, realistic enterprise demo leads.
"""

import os
import sys
import sqlite3
import json

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

from database.db import DEFAULT_DB_PATH

def cleanup_and_seed():
    with sqlite3.connect(DEFAULT_DB_PATH, timeout=20.0) as conn:
        cursor = conn.cursor()
        
        # 1. Clear out confirmed demo/test rows and duplicates
        cursor.execute("DELETE FROM crm_leads")
        cursor.execute("DELETE FROM prospects WHERE company_name = ''")
        cursor.execute("DELETE FROM qualifications WHERE prospect_id LIKE '%target%' OR prospect_id = ''")
        cursor.execute("DELETE FROM outreach_emails WHERE prospect_id LIKE '%target%' OR prospect_id = ''")
        cursor.execute("DELETE FROM meetings WHERE prospect_id LIKE '%target%' OR prospect_id = ''")
        cursor.execute("DELETE FROM approval_requests")
        
        # 2. Seed clean demo leads
        clean_leads = [
            (
                "LEAD-TECH-7461",
                "TechVision Solutions",
                "Priya Sharma",
                "unavailable",
                "VP of Sales",
                "B2B SaaS",
                94,
                "HOT",
                "OUTREACH_PENDING_APPROVAL",
                "$36,000 ARR",
                85,
                "Vinay Bhardwaj",
                "Review AI outreach proposal & approve dispatch",
                "Within 24 Hours",
                "Raised $8M Series A; expanding SDR team from 10 to 40 reps. Acute need for automated lead triage.",
                "PENDING"
            ),
            (
                "LEAD-FINE-102",
                "FinEdge Capital",
                "Rahul Gupta",
                "unavailable",
                "CEO & Co-Founder",
                "Fintech",
                88,
                "HOT",
                "QUALIFIED_LEAD",
                "$60,000 ARR",
                80,
                "Vinay Bhardwaj",
                "Generate personalized wealthtech SDR sequence",
                "Tomorrow 11:00 AM",
                "High inbound volume; manual wealth advisor allocation causing 30% lead drop-off.",
                "NOT_REQUIRED"
            ),
            (
                "LEAD-MEDI-103",
                "MediCare HealthTech",
                "Dr. Ananya Roy",
                "unavailable",
                "Chief Commercial Officer",
                "Healthcare",
                78,
                "WARM",
                "OUTREACH_ACTIVE",
                "$48,000 ARR",
                65,
                "Vinay Bhardwaj",
                "Send follow-up touch 2 on hospital compliance",
                "Friday 3:00 PM",
                "Rolling out hospital patient CRM; requires strict HIPAA-compliant lead triage.",
                "APPROVED"
            )
        ]

        cursor.executemany("""
        INSERT OR REPLACE INTO crm_leads
        (lead_id, company_name, contact_name, contact_email, contact_role, industry, lead_score, lead_temperature, pipeline_stage, deal_size_estimate, win_probability_pct, assigned_rep, next_action, next_action_due, notes_summary, approval_status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, clean_leads)

        # Seed 1 initial pending approval request for TechVision
        approval_payload = {
            "lead_id": "LEAD-TECH-7461",
            "company_name": "TechVision Solutions",
            "contact_name": "Priya Sharma",
            "lead_score": 94,
            "lead_temperature": "HOT",
            "deal_size": "$36,000 ARR",
            "email_subject": "Scaling TechVision Solutions' SDR team, Priya?",
            "email_body": "Hi Priya,\n\nNoticed TechVision recently closed your Series A — huge congratulations on the milestone!\n\nAs you scale sales capacity from 10 to 40 reps, we help automate BANT qualification & cut lead response times to under 2 minutes.\n\nOpen to a 15-minute demo this Thursday?\n\nBest,\nVinay Bhardwaj",
            "meeting_plan": {
                "duration_minutes": 30,
                "agenda": ["Review SDR triage bottlenecks", "Live demo of automated BANT scoring", "Discuss CRM integration ROI"]
            }
        }
        
        cursor.execute("""
        INSERT OR REPLACE INTO approval_requests
        (id, lead_id, item_type, payload_json, status, comments)
        VALUES (?, ?, ?, ?, ?, ?)
        """, (
            "APPR-TECH-101",
            "LEAD-TECH-7461",
            "OUTREACH_EMAIL_DISPATCH",
            json.dumps(approval_payload),
            "PENDING",
            "Awaiting sales director clearance before external dispatch"
        ))

        conn.commit()
    print("[OK] SQLite CRM database cleaned and seeded with 3 realistic enterprise records.")

if __name__ == "__main__":
    cleanup_and_seed()
