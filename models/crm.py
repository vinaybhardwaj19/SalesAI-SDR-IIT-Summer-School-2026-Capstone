"""
Re-export CRM models
"""
from . import CRMRecordOutput, SalesSummaryReport

CRMRecord = CRMRecordOutput

class InteractionLog(CRMRecordOutput):
    pass

class PipelineMetrics(CRMRecordOutput):
    pass

__all__ = ["CRMRecordOutput", "SalesSummaryReport", "CRMRecord", "InteractionLog", "PipelineMetrics"]
