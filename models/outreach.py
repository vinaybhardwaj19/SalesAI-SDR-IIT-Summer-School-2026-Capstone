"""
Re-export outreach models
"""
from . import EmailDraftOutput, MeetingSlot, MeetingPlanOutput, OutreachPackageOutput

EmailDraft = EmailDraftOutput
MeetingPlan = MeetingPlanOutput
OutreachPackage = OutreachPackageOutput

__all__ = ["EmailDraftOutput", "MeetingSlot", "MeetingPlanOutput", "OutreachPackageOutput", "EmailDraft", "MeetingPlan", "OutreachPackage"]
