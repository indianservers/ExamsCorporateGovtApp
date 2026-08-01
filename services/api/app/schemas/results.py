from typing import Literal
from datetime import datetime
from pydantic import BaseModel, Field

class EvaluationRequest(BaseModel):
    request_id: str = Field(min_length=8, max_length=100)

class ReEvaluationRequest(EvaluationRequest):
    reason: str = Field(min_length=10, max_length=500)
    approved: bool = False

class PublicationRequest(BaseModel):
    publication_mode: Literal["immediate", "manual", "scheduled"] = "manual"
    scheduled_at: datetime | None = None
    remarks: str | None = Field(default=None, max_length=2000)

class WithholdRequest(BaseModel):
    reason: str = Field(min_length=10, max_length=500)

class IncidentCreateRequest(BaseModel):
    incident_type: Literal["technical_issue", "suspected_misconduct", "identity_concern", "connectivity_issue", "administrative_interruption"]
    severity: Literal["low", "medium", "high", "critical"]
    description: str = Field(min_length=10, max_length=4000)
    evidence_metadata: dict | None = None

class IncidentResolveRequest(BaseModel):
    status: Literal["resolved", "dismissed"] = "resolved"
    resolution: str = Field(min_length=10, max_length=4000)

class IncidentNoteRequest(BaseModel):
    note: str = Field(min_length=3, max_length=2000)

class AnnouncementRequest(BaseModel):
    message: str = Field(min_length=3, max_length=500)
