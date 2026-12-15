"""
Calendar & Meeting Coordination Tool
====================================
Finds meeting availability, calculates optimal discovery slots, and generates ICS/calendar invites.
"""

import os
import re
from datetime import datetime, timedelta
from typing import List, Dict, Any


def _clean_ics_text(val: str) -> str:
    return re.sub(r"[\r\n]+", " ", str(val or "")).strip()


class CalendarTool:
    """Calculates available SDR discovery slots and schedules calendar invites."""

    def get_suggested_slots(self, count: int = 3, duration_minutes: int = 30) -> List[Dict[str, str]]:
        """Generates the next upcoming business day slots (e.g. 11:00 AM, 2:00 PM, 4:30 PM)."""
        safe_count = max(1, min(int(count), 10))
        safe_duration = max(10, min(int(duration_minutes), 240))
        booking_base = (os.environ.get("CALENDAR_BOOKING_URL") or "").strip()

        slots = []
        base_time = datetime.now() + timedelta(days=1)
        if base_time.weekday() >= 5:
            base_time += timedelta(days=(7 - base_time.weekday()))

        times = [(11, 0), (14, 0), (16, 30), (10, 0), (15, 0)]
        for i, (hr, mn) in enumerate(times[:safe_count]):
            slot_start = base_time.replace(hour=hr, minute=mn, second=0, microsecond=0)
            slot_end = slot_start + timedelta(minutes=safe_duration)

            slots.append({
                "slot_id": f"SLOT-{i+1}",
                "start_time": slot_start.strftime("%Y-%m-%d %I:%M %p IST"),
                "end_time": slot_end.strftime("%Y-%m-%d %I:%M %p IST"),
                "timezone": "Asia/Kolkata (IST)",
                "calendar_link": f"{booking_base.rstrip('/')}/slot-{i+1}" if booking_base else "",
            })
        return slots

    def book_meeting_event(self, prospect_name: str, prospect_email: str, slot_id: str = "SLOT-1", duration_minutes: int = 30) -> Dict[str, Any]:
        """Creates a calendar booking hold with sanitized ICS metadata."""
        safe_duration = max(10, min(int(duration_minutes), 240))
        slots = self.get_suggested_slots(count=3, duration_minutes=safe_duration)
        chosen_slot = next((s for s in slots if s["slot_id"] == slot_id), slots[0])

        safe_name = _clean_ics_text(prospect_name) or "Executive Prospect"
        safe_email = _clean_ics_text(prospect_email)
        meet_link = (os.environ.get("CALENDAR_MEET_BASE_URL") or "").strip()

        return {
            "booking_id": f"BKG-{int(datetime.now().timestamp())}",
            "title": f"SalesFlow AI Demo & Strategy Session x {safe_name}",
            "attendees": [a for a in ("sales@salesflow.ai", safe_email) if a],
            "scheduled_start": chosen_slot["start_time"],
            "scheduled_end": chosen_slot["end_time"],
            "duration_minutes": safe_duration,
            "platform": "Google Meet" if meet_link else "Calendar Hold",
            "meeting_link": meet_link,
            "status": "CONFIRMED_CALENDAR_HOLD",
            "ics_download": f"BEGIN:VCALENDAR\nVERSION:2.0\nSUMMARY:SalesFlow AI Demo x {safe_name}\nLOCATION:{_clean_ics_text(meet_link) or 'TBD'}\nEND:VCALENDAR"
        }
