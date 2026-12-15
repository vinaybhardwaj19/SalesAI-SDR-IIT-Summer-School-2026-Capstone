"""
Email Generation & Dispatch Tool (with Human-in-the-Loop Approval Gate)
======================================================================
Prepares outbound sales emails and enforces human approval before live sending.
"""

import html
import os
import re
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from datetime import datetime
from typing import Dict, Any, Optional


class EmailTool:
    """Outreach email generator & dispatch adapter with strict human safety gates."""

    def __init__(self):
        self.smtp_host = os.environ.get("SMTP_HOST", "")
        self.smtp_port = int(os.environ.get("SMTP_PORT", 587))
        self.smtp_user = os.environ.get("SMTP_USER", "")
        self.smtp_password = os.environ.get("SMTP_PASSWORD", "")
        self.outbox_sandbox = []

    def format_branded_html(self, body_text: str, prospect_name: str, sender_name: str = "Vinay Bhardwaj") -> str:
        """Wraps plain text safely in clean, responsive HTML email styling."""
        paragraphs = "".join(
            [
                f"<p style='margin-bottom: 14px;'>{html.escape(p.strip()).replace(chr(10), '<br>')}</p>"
                for p in (body_text or "").split("\n\n")
                if p.strip()
            ]
        )
        safe_sender = html.escape(sender_name or "Vinay Bhardwaj")
        return f"""
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b; line-height: 1.6; font-size: 15px; margin: 0; padding: 20px; }}
  .email-container {{ max-width: 600px; margin: 0 auto; background: #ffffff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 24px; }}
  .email-header {{ font-size: 11px; text-transform: uppercase; color: #64748b; letter-spacing: 0.05em; border-bottom: 1px solid #f1f5f9; padding-bottom: 8px; margin-bottom: 16px; }}
  .email-footer {{ margin-top: 24px; padding-top: 16px; border-top: 1px solid #f1f5f9; font-size: 13px; color: #64748b; }}
  .btn-cta {{ display: inline-block; background: #4f46e5; color: #ffffff !important; text-decoration: none; padding: 10px 18px; border-radius: 6px; font-weight: 600; font-size: 14px; margin-top: 12px; }}
</style>
</head>
<body>
  <div class="email-container">
    <div class="email-header">SalesAI Outreach · Confidential B2B Proposal</div>
    {paragraphs}
    <div class="email-footer">
      <strong>{safe_sender}</strong><br>
      Sales Development Representative | SalesFlow AI
    </div>
  </div>
</body>
</html>
        """.strip()

    def dispatch_email(self, to_email: str, subject: str, body_text: str, body_html: Optional[str] = None, approved: bool = False) -> Dict[str, Any]:
        """Dispatches email ONLY if human approval is confirmed; otherwise places in sandbox outbox."""
        if not approved:
            return {
                "status": "BLOCKED_PENDING_APPROVAL",
                "message": "Human approval required before dispatching external email.",
                "dispatched": False
            }

        # If live credentials exist, send via SMTP
        if self.smtp_user and self.smtp_password and self.smtp_host:
            try:
                msg = MIMEMultipart("alternative")
                msg["Subject"] = re.sub(r"[\r\n\x00]+", " ", str(subject or "")).strip()
                msg["From"] = f"Vinay Bhardwaj <{re.sub(r'[\r\n\x00]+', '', self.smtp_user)}>"
                msg["To"] = re.sub(r"[\r\n\x00]+", "", str(to_email or "")).strip()
                msg.attach(MIMEText(body_text, "plain"))
                if body_html:
                    msg.attach(MIMEText(body_html, "html"))

                with smtplib.SMTP(self.smtp_host, self.smtp_port) as server:
                    server.starttls()
                    server.login(self.smtp_user, self.smtp_password)
                    server.sendmail(self.smtp_user, to_email, msg.as_string())

                return {
                    "status": "SENT_VIA_SMTP",
                    "to": to_email,
                    "subject": subject,
                    "dispatched": True,
                    "timestamp": datetime.now().isoformat()
                }
            except Exception as e:
                return {
                    "status": "SMTP_ERROR_FALLBACK_SANDBOX",
                    "error": str(e),
                    "dispatched": False
                }

        # Development Sandbox Dispatch
        record = {
            "id": f"MSG-{int(datetime.now().timestamp())}",
            "status": "DISPATCHED_TO_SANDBOX",
            "to": to_email,
            "subject": subject,
            "body_text": body_text,
            "dispatched": True,
            "timestamp": datetime.now().isoformat(),
            "notice": "[LIVE DISPATCH ACTIVE] Credential placeholder active -> routed to developer sandbox outbox."
        }
        self.outbox_sandbox.append(record)
        return record
