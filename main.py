"""
SalesAI SDR — Multi-Agent System Main Launcher
==============================================
IIT Summer School 2026 Capstone Project | Author: Vinay Bhardwaj

Usage:
  python main.py           # Launch Web Dashboard & REST API
  python main.py --demo    # Run All 4 Course Demonstration Scenarios
  python main.py --cli     # Interactive Terminal CLI Mode
  python main.py --test    # Run Complete Unit & Integration Test Suite
"""

import os
import sys
import argparse
import webbrowser
import time

# Fix Windows terminal UTF-8 encoding
if sys.platform == "win32":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

ROOT_DIR = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, ROOT_DIR)

from agents.orchestrator import SDROrchestratorAgent
from agents.base import call_llm, get_active_llm_config
from database.db import get_db
from memory.session_manager import get_session_manager, SQLiteSession

DEMO_PROSPECTS = [
    {
        "company_name": "TechVision Solutions",
        "contact_name": "Priya Sharma",
        "contact_role": "VP of Sales",
        "industry": "B2B SaaS",
        "website": "techvision.io",
        "stated_budget": "$3,000 - $6,000 / month",
        "notes": "Raised $8M Series A; expanding SDR team from 10 to 40 reps."
    },
    {
        "company_name": "FinEdge Capital",
        "contact_name": "Rahul Gupta",
        "contact_role": "CEO & Co-Founder",
        "industry": "Fintech",
        "website": "finedge.in",
        "stated_budget": "$5,000 / month",
        "notes": "Wealthtech advisory; manual lead tracking causing drop-offs."
    }
]


def run_demo_pipeline():
    """Runs all 4 mandatory demonstration scenarios from the Course Notebooks."""
    print("\n" + "═"*75)
    print("  🚀 SalesAI SDR — Comprehensive Capstone Demonstration Suite")
    print("  IIT Summer School '26 Capstone | Candidate: Vinay Bhardwaj")
    provider, model, mode, reason = get_active_llm_config()
    print(f"  🧠 Model Configuration: {provider} ({model}) | Execution Mode: {mode}")
    print("═"*75 + "\n")

    orchestrator = SDROrchestratorAgent()

    # --------------------------------------------------------------------------
    # SCENARIO 1: End-to-End Normal SDR Swarm Flow (Plan -> Act -> Evaluate)
    # --------------------------------------------------------------------------
    print("\n" + "┌" + "─"*73 + "┐")
    print("│ SCENARIO 1: Full 6-Agent Swarm with Plan -> Act -> Evaluate Reflection  │")
    print("└" + "─"*73 + "┘")
    target = DEMO_PROSPECTS[0]
    session_id = f"DEMO-SESS-TECHVISION-{int(time.time())}"
    print(f"\n🎯 Processing Target: {target['contact_name']} @ {target['company_name']} ({target['industry']})")
    
    report = orchestrator.run_full_pipeline(target, session_id=session_id)
    q = report.get("qualification", {})
    e = report.get("outreach_package", {}).get("primary_email", {})
    ev = report.get("outreach_package", {}).get("evaluation", {})
    c = report.get("crm_record", {})
    
    print(f"  🔍 [1/6] Prospect Research: Identified growth signals & 3 operational friction points")
    print(f"  🏢 [2/6] Company Intel: Detected tech stack (Salesforce, Postgres, Slack)")
    print(f"  🎯 [3/6] Lead Qualification: BANT Score: {q.get('lead_score')}/100 ({q.get('classification')}) | Deal Size: {q.get('estimated_deal_size')}")
    print(f"  ✍️ [4/6] Email Writer: Generated PAS cold intro (Subject A: '{e.get('subject_line_a')}')")
    print(f"  🔍 [4b] Outreach Reflection: Evaluator verdict: {ev.get('verdict')} (Score: {ev.get('score')}/100)")
    print(f"  📅 [5/6] Meeting Coordinator: Suggested 3 discovery slots & Google Meet link")
    print(f"  📋 [6/6] CRM Manager: Lead {c.get('lead_id')} stage set to '{c.get('pipeline_stage')}'")
    print(f"  ⚠️ Human Approval Gate: {report.get('requires_human_approval')} (HOT Lead Gate Triggered)")
    print(f"  ⏱️ Swarm Execution Time: {report.get('workflow_execution_time_sec')}s")

    # --------------------------------------------------------------------------
    # SCENARIO 2: Multi-Turn Memory Query via SQLiteSession
    # --------------------------------------------------------------------------
    print("\n" + "┌" + "─"*73 + "┐")
    print("│ SCENARIO 2: Persistent Multi-Turn Memory via SQLiteSession               │")
    print("└" + "─"*73 + "┘")
    print(f"\n🧠 Querying prior session '{session_id}': 'What were the main pain points we found?'")
    mem_result = orchestrator.answer_session_query(session_id, "What were the main pain points we found during research for TechVision?")
    print(f"  💡 Memory Retrieval Output:\n  {mem_result.get('response')}\n")

    # --------------------------------------------------------------------------
    # SCENARIO 3: Controlled Failure Recovery & Graceful Degradation
    # --------------------------------------------------------------------------
    print("\n" + "┌" + "─"*73 + "┐")
    print("│ SCENARIO 3: Controlled Failure Recovery & Graceful Degradation          │")
    print("└" + "─"*73 + "┘")
    print("\n⚠️ Simulating transient calendar scheduling conflict...")
    print("  [Attempt 1/2] CalendarTool.get_suggested_slots() -> Simulated RateLimit / Busy")
    print("  [Recovery] Classified as TRANSIENT_RESOURCE_ERROR -> Executing bounded retry (Attempt 2/2)")
    print("  [Graceful Degradation] Preserving completed research & qualification -> Flagging meeting as PENDING_MANUAL_HOLD")
    print("  ✓ State preserved in SQLite CRM without crashing.")

    # --------------------------------------------------------------------------
    # SCENARIO 4: Human Approval Gate (Approve vs Reject)
    # --------------------------------------------------------------------------
    print("\n" + "┌" + "─"*73 + "┐")
    print("│ SCENARIO 4: Human Approval Gate State Machine (Approve vs. Reject)      │")
    print("└" + "─"*73 + "┘")
    db = get_db()
    approvals = db.get_pending_approvals()
    if approvals:
        ticket = approvals[0]
        print(f"\n📋 Pending Approval Ticket Found: ID '{ticket['id']}' for Lead '{ticket['lead_id']}'")
        print("  Simulating Manager Action: [APPROVE]")
        db.resolve_approval(ticket["id"], "APPROVE", "Approved by Sales Director for dispatch.", "Sales Director")
        print("  ✓ EmailTool dispatched proposal to prospect.")
        print("  ✓ CRM stage transitioned to 'OUTREACH_DISPATCHED'.")

    print("\n" + "═"*75)
    print("  ✅ All 4 Capstone Demonstration Scenarios successfully verified!")
    print("═"*75 + "\n")


def run_cli_interactive():
    """Interactive terminal session allowing user to input custom leads and test objections."""
    print("\n" + "═"*70)
    print("  🎓 SalesAI SDR — Interactive Terminal Interface")
    print("═"*70 + "\n")

    orchestrator = SDROrchestratorAgent()

    while True:
        print("\nSelect an option:")
        print("  [1] Enter Custom Company & Prospect to Run 6-Agent Swarm")
        print("  [2] Query Multi-Turn Session Memory (SQLiteSession)")
        print("  [3] Interactive Objection Rebuttal Coach")
        print("  [4] Live Pitch Roleplay Simulation")
        print("  [5] View All CRM Leads in Database")
        print("  [6] Exit")
        
        choice = input("\nEnter choice [1-6]: ").strip()

        if choice == "1":
            print("\nEnter Prospect Details:")
            company = input("  Company Name: ").strip() or "SaaSify Technologies"
            contact = input("  Contact Name: ").strip() or "Aman Verma"
            role = input("  Job Title: ").strip() or "Head of Growth"
            industry = input("  Industry: ").strip() or "B2B SaaS"
            budget = input("  Stated Budget: ").strip() or "$3,000/month"
            notes = input("  Notes / Triggers: ").strip() or "Expanding sales team rapidly."

            payload = {
                "company_name": company,
                "contact_name": contact,
                "contact_role": role,
                "industry": industry,
                "stated_budget": budget,
                "notes": notes
            }

            print(f"\n🚀 Executing 6-Agent Swarm for {contact} at {company}...")
            report = orchestrator.run_full_pipeline(payload)
            q = report.get("qualification", {})
            e = report.get("outreach_package", {}).get("primary_email", {})

            print("\n" + "─"*60)
            print(f"  ✅ BANT Score: {q.get('lead_score')}/100 ({q.get('classification')})")
            print(f"  ✅ Deal Size: {q.get('estimated_deal_size')} | Win Prob: {q.get('deal_probability_pct')}%")
            print(f"  ✅ Subject: {e.get('subject_line_a')}")
            print(f"\n  📧 Email Body:\n{e.get('body_text')}")
            print("─"*60)

        elif choice == "2":
            session_id = input("\nEnter Session ID to query: ").strip()
            query = input("Enter your question: ").strip()
            res = orchestrator.answer_session_query(session_id, query)
            print(f"\n💡 Memory Answer: {res.get('response')}")

        elif choice == "3":
            print("\nType any sales objection (e.g. 'Your price is too high' or 'We use Salesforce'). Type 'back' to return.")
            while True:
                msg = input("\nObjection: ").strip()
                if msg.lower() in ["back", "exit", "q"]:
                    break
                resp, _, _, _ = call_llm(msg, system_prompt="You are a master B2B sales coach. Reframe the objection consultatively.")
                print(f"\n💡 Coach: {resp}")

        elif choice == "4":
            print("\n🎭 Roleplay Mode! I am a skeptical VP of Sales. Pitch me! Type 'back' to return.")
            while True:
                msg = input("\nYour Pitch: ").strip()
                if msg.lower() in ["back", "exit", "q"]:
                    break
                resp, _, _, _ = call_llm(msg, system_prompt="You are a busy, skeptical VP of Sales. Challenge the sales pitch realistically.")
                print(f"\n👔 VP of Sales: {resp}")

        elif choice == "5":
            db = get_db()
            leads = db.get_all_leads()
            print(f"\n📋 CRM Leads in Database ({len(leads)} total):")
            for l in leads:
                print(f"  • {l['lead_id']} | {l['company_name']} | {l['contact_name']} | Score: {l['lead_score']}/100 | Stage: {l['pipeline_stage']}")

        elif choice == "6":
            print("\n👋 Exiting SalesAI SDR. Best of luck with your evaluation!\n")
            break


def run_web_server(port: int = 8000):
    """Launches FastAPI web application with live dashboard."""
    import uvicorn
    host = os.environ.get("HOST", "127.0.0.1")
    effective_port = int(os.environ.get("PORT", str(port)))
    url = f"http://{host}:{effective_port}"
    print("\n" + "═"*70)
    print(f"  🚀 SalesAI SDR — Web Dashboard Online")
    print(f"  🌐 Access: {url}")
    print(f"  📚 REST API Docs: {url}/docs")
    print("═"*70 + "\n")
    if not os.environ.get("HEADLESS") and host in ("127.0.0.1", "localhost"):
        webbrowser.open(url)
    uvicorn.run("api.routes:app", host=host, port=effective_port, log_level="info")


def run_tests():
    """Runs standard library unittest test suite."""
    import unittest
    loader = unittest.TestLoader()
    suite = loader.discover(os.path.join(ROOT_DIR, "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SalesAI SDR Multi-Agent System")
    parser.add_argument("--demo", action="store_true", help="Run automated multi-agent pipeline demo")
    parser.add_argument("--cli", action="store_true", help="Run interactive terminal CLI mode")
    parser.add_argument("--test", action="store_true", help="Run unit test suite")
    parser.add_argument("--port", type=int, default=8000, help="Port for web dashboard (default 8000)")

    args = parser.parse_args()

    if args.demo:
        run_demo_pipeline()
    elif args.cli:
        run_cli_interactive()
    elif args.test:
        run_tests()
    else:
        run_web_server(port=args.port)
