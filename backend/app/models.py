"""ClientOps models.

Honesty notes:
- ConfigEntry.value_enc is Fernet-encrypted at rest. The API NEVER
  returns a secret value — only a masked preview (see security.mask_value).
  Non-secret values are returned in full to staff and to the owning
  customer; secret values are masked for everyone, including admins.
- Incident.internal_notes and IncidentEvent rows with
  visible_to_customer=False are staff-only and are stripped from every
  response served to a customer user (see serializers.py).
- Seeded demo data is clearly fictional (Northwind Traders etc.) and is
  labelled "Demo data" in the UI and README. Nothing seeded here is a
  live integration.
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def _now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True)
    email = Column(String, unique=True, nullable=False, index=True)
    name = Column(String, nullable=False)
    password_hash = Column(String, nullable=False)
    # admin | implementer | customer
    role = Column(String, nullable=False, default="customer")
    # Customers are bound to exactly one workspace; staff have NULL.
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    workspace = relationship("Workspace", back_populates="customer_users",
                             foreign_keys=[workspace_id])


class Workspace(Base):
    """One customer onboarding workspace (one customer company)."""

    __tablename__ = "workspaces"

    id = Column(Integer, primary_key=True)
    company = Column(String, nullable=False)
    industry = Column(String, nullable=True)
    contact_name = Column(String, nullable=False)
    contact_email = Column(String, nullable=False)
    plan = Column(String, nullable=False, default="Standard")
    # kickoff | configuring | integration_testing | training | go_live | live
    status = Column(String, nullable=False, default="kickoff")
    owner = Column(String, nullable=True)  # implementer name
    target_go_live = Column(Date, nullable=True)
    notes = Column(Text, nullable=True)  # internal staff notes
    is_demo = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime, default=_now, nullable=False)

    customer_users = relationship("User", back_populates="workspace",
                                  foreign_keys=[User.workspace_id])
    milestones = relationship("Milestone", back_populates="workspace",
                              cascade="all, delete-orphan")
    config_entries = relationship("ConfigEntry", back_populates="workspace",
                                  cascade="all, delete-orphan")
    incidents = relationship("Incident", back_populates="workspace",
                             cascade="all, delete-orphan")
    communications = relationship("Communication", back_populates="workspace",
                                  cascade="all, delete-orphan")


class Milestone(Base):
    """One implementation-plan milestone, with acceptance criteria."""

    __tablename__ = "milestones"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    acceptance_criteria = Column(Text, nullable=True)
    phase = Column(String, nullable=False, default="implementation")
    order = Column(Integer, nullable=False, default=0)
    # not_started | in_progress | blocked | completed
    status = Column(String, nullable=False, default="not_started")
    due_date = Column(Date, nullable=True)
    depends_on_id = Column(Integer, ForeignKey("milestones.id"), nullable=True)
    evidence = Column(Text, nullable=True)  # completion evidence, filled on complete
    completed_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    workspace = relationship("Workspace", back_populates="milestones")
    depends_on = relationship("Milestone", remote_side=[id])
    checklist = relationship("ChecklistItem", back_populates="milestone",
                             cascade="all, delete-orphan")


class ChecklistItem(Base):
    __tablename__ = "checklist_items"

    id = Column(Integer, primary_key=True)
    milestone_id = Column(Integer, ForeignKey("milestones.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    done = Column(Boolean, nullable=False, default=False)
    owner = Column(String, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    milestone = relationship("Milestone", back_populates="checklist")


class ConfigEntry(Base):
    """One row of the configuration register. Secrets are encrypted and
    never returned in full — see security.mask_value."""

    __tablename__ = "config_entries"
    __table_args__ = (UniqueConstraint("workspace_id", "key", name="uq_ws_key"),)

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    key = Column(String, nullable=False)
    value_enc = Column(Text, nullable=False)  # Fernet ciphertext
    is_secret = Column(Boolean, nullable=False, default=False)
    category = Column(String, nullable=False, default="general")
    description = Column(Text, nullable=True)
    updated_by = Column(String, nullable=True)
    updated_at = Column(DateTime, default=_now, nullable=False)

    workspace = relationship("Workspace", back_populates="config_entries")


class Incident(Base):
    __tablename__ = "incidents"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    title = Column(String, nullable=False)
    # P1 critical | P2 high | P3 medium | P4 low
    severity = Column(String, nullable=False, default="P3")
    impact = Column(Text, nullable=True)
    affected_service = Column(String, nullable=True)
    # open | investigating | workaround | resolved | closed
    status = Column(String, nullable=False, default="open")
    owner = Column(String, nullable=True)
    # Customer-facing plain-language status (what the customer sees).
    customer_message = Column(Text, nullable=True)
    # Staff-only technical notes (never sent to customer users).
    internal_notes = Column(Text, nullable=True)
    workaround = Column(Text, nullable=True)
    resolution = Column(Text, nullable=True)
    runbook_article_id = Column(Integer, ForeignKey("kb_articles.id"), nullable=True)
    escalated_to = Column(String, nullable=True)  # team name
    escalation_due = Column(DateTime, nullable=True)
    escalated_at = Column(DateTime, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    workspace = relationship("Workspace", back_populates="incidents")
    events = relationship("IncidentEvent", back_populates="incident",
                          cascade="all, delete-orphan")


class IncidentEvent(Base):
    """One timeline entry on an incident. visible_to_customer=False rows
    are staff-only and are stripped from customer responses."""

    __tablename__ = "incident_events"

    id = Column(Integer, primary_key=True)
    incident_id = Column(Integer, ForeignKey("incidents.id"), nullable=False, index=True)
    author = Column(String, nullable=False)
    kind = Column(String, nullable=False, default="note")  # note | status | escalation | resolution
    message = Column(Text, nullable=False)
    visible_to_customer = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    incident = relationship("Incident", back_populates="events")


class KBArticle(Base):
    __tablename__ = "kb_articles"

    id = Column(Integer, primary_key=True)
    title = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    category = Column(String, nullable=False, default="Troubleshooting")
    tags = Column(String, nullable=True)  # comma-separated
    is_runbook = Column(Boolean, nullable=False, default=False)
    helpful_count = Column(Integer, nullable=False, default=0)
    published = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now, nullable=False)


class Communication(Base):
    """Status updates, meeting notes, decisions, blockers, assumptions,
    action items — the customer communication log."""

    __tablename__ = "communications"

    id = Column(Integer, primary_key=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=False, index=True)
    # status_update | meeting_note | decision | blocker | assumption | action_item
    kind = Column(String, nullable=False, default="status_update")
    title = Column(String, nullable=False)
    body = Column(Text, nullable=False)
    author = Column(String, nullable=False)
    visible_to_customer = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime, default=_now, nullable=False)

    workspace = relationship("Workspace", back_populates="communications")


class AuditLog(Base):
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True)
    actor = Column(String, nullable=False)
    action = Column(String, nullable=False)
    entity = Column(String, nullable=False)
    entity_id = Column(Integer, nullable=True)
    workspace_id = Column(Integer, ForeignKey("workspaces.id"), nullable=True)
    detail = Column(Text, nullable=True)
    created_at = Column(DateTime, default=_now, nullable=False)


class EscalationRule(Base):
    """Seeded routing table: severity -> team + response SLA."""

    __tablename__ = "escalation_rules"

    id = Column(Integer, primary_key=True)
    severity = Column(String, unique=True, nullable=False)
    team = Column(String, nullable=False)
    sla_minutes = Column(Integer, nullable=False)
    auto_escalate = Column(Boolean, nullable=False, default=False)
