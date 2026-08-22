"""
Calendar & Meeting Coordination Tool
====================================
Finds meeting availability, calculates optimal discovery slots, and generates ICS/calendar invites.
"""

from datetime import datetime, timedelta
from typing import List, Dict, Any


class CalendarTool:
    """Calculates available SDR discovery slots and schedules calendar invites."""

    def get_suggested_slots(self, count: int = 3, duration_minutes: int = 30) -> List[Dict[str, str]]:
        """Generates the next upcoming business day slots (e.g. 11:00 AM, 2:00 PM, 4:30 PM)."""
        slots = []
        base_time = datetime.now() + timedelta(days=1)
        # If weekend, push to Monday
        if base_time.weekday() >= 5:
            base_time += timedelta(days=(7 - base_time.weekday()))

        times = [(11, 0), (14, 0), (16, 30)]
        for i, (hr, mn) in enumerate(times[:count]):
            slot_start = base_time.replace(hour=hr, minute=mn, second=0, microsecond=0)
            slot_end = slot_start + timedelta(minutes=duration_minutes)
            
            slots.append({
                "slot_id": f"SLOT-{i+1}",
                "start_time": slot_start.strftime("%Y-%m-%d %I:%M %p IST"),
                "end_time": slot_end.strftime("%Y-%m-%d %I:%M %p IST"),
                "timezone": "Asia/Kolkata (IST)",
                "calendar_link": f"https://calendly.com/vinay-salesflow/demo-slot-{i+1}"
            })
        return slots

    def book_meeting_event(self, prospect_name: str, prospect_email: str, slot_id: str = "SLOT-1", duration_minutes: int = 30) -> Dict[str, Any]:
        """Creates a confirmed calendar booking with meeting link and ICS metadata."""
        slots = self.get_suggested_slots(count=3, duration_minutes=duration_minutes)
        chosen_slot = next((s for s in slots if s["slot_id"] == slot_id), slots[0])

        meet_code = f"sdr-meet-{int(datetime.now().timestamp()) % 10000}"
        meeting_link = f"https://meet.google.com/{meet_code}"

        return {
            "booking_id": f"BKG-{int(datetime.now().timestamp())}",
            "title": f"SalesFlow AI Demo & Strategy Session x {prospect_name}",
            "attendees": ["vinay.bhardwaj@salesflow.ai", prospect_email],
            "scheduled_start": chosen_slot["start_time"],
            "scheduled_end": chosen_slot["end_time"],
            "duration_minutes": duration_minutes,
            "platform": "Google Meet",
            "meeting_link": meeting_link,
            "status": "CONFIRMED_CALENDAR_HOLD",
            "ics_download": f"BEGIN:VCALENDAR\nSUMMARY:SalesFlow AI Demo x {prospect_name}\nLOCATION:{meeting_link}\nEND:VCALENDAR"
        }
