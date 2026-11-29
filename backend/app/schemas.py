"""Request/response schemas (input validation on every write)."""
from datetime import date
from typing import Optional

from pydantic import BaseModel, EmailStr, Field, field_validator


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class WorkspaceCreate(BaseModel):
    company: str = Field(min_length=2, max_length=120)
    industry: Optional[str] = Field(default=None, max_length=80)
    contact_name: str = Field(min_length=2, max_length=120)
    contact_email: EmailStr
    plan: str = Field(default="Standard", max_length=40)
    owner: Optional[str] = Field(default=None, max_length=120)
    target_go_live: Optional[date] = None


class WorkspaceUpdate(BaseModel):
    status: Optional[str] = None
    owner: Optional[str] = None
    target_go_live: Optional[date] = None
    notes: Optional[str] = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in (
            "kickoff", "configuring", "integration_testing", "training", "go_live", "live"
        ):
            raise ValueError("invalid status")
        return v


class MilestoneCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    description: Optional[str] = None
    acceptance_criteria: Optional[str] = None
    phase: str = Field(default="implementation", max_length=60)
    order: int = 0
    due_date: Optional[date] = None
    depends_on_id: Optional[int] = None


class MilestoneUpdate(BaseModel):
    status: Optional[str] = None
    evidence: Optional[str] = None
    due_date: Optional[date] = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in ("not_started", "in_progress", "blocked", "completed"):
            raise ValueError("invalid status")
        return v


class ChecklistCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    owner: Optional[str] = None


class ConfigCreate(BaseModel):
    key: str = Field(min_length=2, max_length=120)
    value: str = Field(min_length=1, max_length=2000)
    is_secret: bool = False
    category: str = Field(default="general", max_length=60)
    description: Optional[str] = None


class ConfigUpdate(BaseModel):
    value: str = Field(min_length=1, max_length=2000)


class IncidentCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    severity: str = Field(default="P3", max_length=4)
    impact: Optional[str] = None
    affected_service: Optional[str] = Field(default=None, max_length=120)
    customer_message: Optional[str] = None
    internal_notes: Optional[str] = None

    @field_validator("severity")
    @classmethod
    def _sev(cls, v):
        if v not in ("P1", "P2", "P3", "P4"):
            raise ValueError("severity must be P1, P2, P3 or P4")
        return v


class IncidentUpdate(BaseModel):
    status: Optional[str] = None
    owner: Optional[str] = None
    customer_message: Optional[str] = None
    internal_notes: Optional[str] = None
    workaround: Optional[str] = None
    resolution: Optional[str] = None
    runbook_article_id: Optional[int] = None

    @field_validator("status")
    @classmethod
    def _status(cls, v):
        if v is not None and v not in ("open", "investigating", "workaround", "resolved", "closed"):
            raise ValueError("invalid status")
        return v


class IncidentEventCreate(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    kind: str = Field(default="note", max_length=20)
    visible_to_customer: bool = True


class EscalateIn(BaseModel):
    team: Optional[str] = None
    note: Optional[str] = None


class KBCreate(BaseModel):
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=10)
    category: str = Field(default="Troubleshooting", max_length=60)
    tags: Optional[str] = None
    is_runbook: bool = False


class CommunicationCreate(BaseModel):
    kind: str = Field(default="status_update", max_length=20)
    title: str = Field(min_length=2, max_length=200)
    body: str = Field(min_length=1)
    visible_to_customer: bool = True

    @field_validator("kind")
    @classmethod
    def _kind(cls, v):
        if v not in ("status_update", "meeting_note", "decision", "blocker",
                     "assumption", "action_item"):
            raise ValueError("invalid kind")
        return v
