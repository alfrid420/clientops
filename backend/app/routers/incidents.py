"""Incidents: lifecycle, timeline, escalation routing.

Escalation rules (from config.ESCALATION_RULES, seeded in the DB too):
- P1/P2 auto-escalate on creation to their team with a response SLA.
- P3/P4 escalate only when staff raise them manually.
- Escalation is overdue while the incident is unresolved past its
  response deadline.
Customers can log incidents in their own workspace and see the
customer-facing timeline; internal notes and internal timeline events
are staff-only.
"""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import ESCALATION_RULES
from ..database import get_db
from ..logic import escalation_due, escalation_for_severity, escalation_is_overdue
from ..models import AuditLog, EscalationRule, Incident, IncidentEvent, User
from ..schemas import EscalateIn, IncidentCreate, IncidentEventCreate, IncidentUpdate
from ..security import get_current_user, is_staff, require_role, require_workspace_access
from ..serializers import incident_out

router = APIRouter(prefix="/api/workspaces/{workspace_id}/incidents", tags=["incidents"])


def _rule_for(db, severity):
    row = db.query(EscalationRule).filter(EscalationRule.severity == severity).first()
    if row:
        return {"team": row.team, "sla_minutes": row.sla_minutes, "auto": row.auto_escalate}
    return escalation_for_severity(severity, ESCALATION_RULES)


def _apply_auto_escalation(db, inc: Incident, user: User):
    rule = _rule_for(db, inc.severity)
    if rule and rule["auto"]:
        inc.escalated_to = rule["team"]
        inc.escalated_at = datetime.now(timezone.utc)
        inc.escalation_due = escalation_due(inc.created_at or datetime.now(timezone.utc),
                                            rule["sla_minutes"])
        db.add(IncidentEvent(
            incident_id=inc.id, author="ClientOps",
            kind="escalation",
            message=(f"Auto-escalated to {rule['team']} — response SLA "
                     f"{rule['sla_minutes']} minutes (severity {inc.severity})."),
            visible_to_customer=True))
    return rule


@router.get("")
def list_incidents(workspace_id: int, db: Session = Depends(get_db),
                   user: User = Depends(get_current_user)):
    require_workspace_access(db, user, workspace_id)
    rows = db.query(Incident).filter(Incident.workspace_id == workspace_id).order_by(
        Incident.id.desc()).all()
    out = []
    for inc in rows:
        d = incident_out(inc, is_staff(user))
        d["escalation_overdue"] = escalation_is_overdue(inc.escalation_due, inc.status)
        out.append(d)
    return out


@router.post("", status_code=201)
def create_incident(workspace_id: int, payload: IncidentCreate,
                    db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    """Any signed-in user with workspace access may log an incident —
    including the customer. Staff-only fields (internal_notes) are
    ignored when a customer submits them."""
    require_workspace_access(db, user, workspace_id)
    inc = Incident(workspace_id=workspace_id, title=payload.title,
                   severity=payload.severity, impact=payload.impact,
                   affected_service=payload.affected_service,
                   customer_message=payload.customer_message,
                   internal_notes=payload.internal_notes if is_staff(user) else None,
                   owner=None)
    db.add(inc)
    db.commit()
    db.refresh(inc)
    _apply_auto_escalation(db, inc, user)
    db.add(IncidentEvent(incident_id=inc.id, author=user.name, kind="status",
                         message=f"Incident logged (severity {inc.severity}).",
                         visible_to_customer=True))
    db.add(AuditLog(actor=user.email, action="create", entity="incident", entity_id=inc.id,
                    workspace_id=workspace_id, detail=f"Logged incident: {inc.title} [{inc.severity}]"))
    db.commit()
    db.refresh(inc)
    d = incident_out(inc, is_staff(user))
    d["escalation_overdue"] = escalation_is_overdue(inc.escalation_due, inc.status)
    return d


@router.get("/{incident_id}")
def get_incident(workspace_id: int, incident_id: int, db: Session = Depends(get_db),
                 user: User = Depends(get_current_user)):
    require_workspace_access(db, user, workspace_id)
    inc = db.query(Incident).filter(Incident.id == incident_id,
                                    Incident.workspace_id == workspace_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    d = incident_out(inc, is_staff(user))
    d["escalation_overdue"] = escalation_is_overdue(inc.escalation_due, inc.status)
    return d


@router.patch("/{incident_id}")
def update_incident(workspace_id: int, incident_id: int, payload: IncidentUpdate,
                    db: Session = Depends(get_db),
                    user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    inc = db.query(Incident).filter(Incident.id == incident_id,
                                    Incident.workspace_id == workspace_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    data = payload.model_dump(exclude_unset=True)
    old_status = inc.status
    for field in ("owner", "customer_message", "internal_notes", "workaround",
                  "resolution", "runbook_article_id"):
        if field in data:
            setattr(inc, field, data[field])
    if "status" in data:
        inc.status = data["status"]
        if data["status"] == "resolved" and not inc.resolved_at:
            inc.resolved_at = datetime.now(timezone.utc)
        if data["status"] in ("resolved", "closed") and not inc.resolution:
            raise HTTPException(status_code=400,
                                detail="A resolution note is required before resolving/closing")
        if data["status"] not in ("resolved", "closed"):
            inc.resolved_at = None
    db.commit()
    db.refresh(inc)
    if "status" in data and data["status"] != old_status:
        db.add(IncidentEvent(incident_id=inc.id, author=user.name, kind="status",
                             message=f"Status changed: {old_status} → {inc.status}.",
                             visible_to_customer=True))
        db.add(AuditLog(actor=user.email, action="update", entity="incident",
                        entity_id=inc.id, workspace_id=workspace_id,
                        detail=f"Incident '{inc.title}' -> {inc.status}"))
        db.commit()
    return incident_out(inc, True)


@router.post("/{incident_id}/escalate")
def escalate_incident(workspace_id: int, incident_id: int, payload: EscalateIn,
                      db: Session = Depends(get_db),
                      user: User = Depends(require_role("admin", "implementer"))):
    """Manual escalation: route to a team (default: the severity's rule
    team) with a fresh response SLA clock."""
    require_workspace_access(db, user, workspace_id)
    inc = db.query(Incident).filter(Incident.id == incident_id,
                                    Incident.workspace_id == workspace_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    if inc.status in ("resolved", "closed"):
        raise HTTPException(status_code=409, detail="Cannot escalate a resolved or closed incident")
    rule = _rule_for(db, inc.severity)
    team = payload.team or (rule["team"] if rule else "Support")
    sla = rule["sla_minutes"] if rule else 1440
    now = datetime.now(timezone.utc)
    inc.escalated_to = team
    inc.escalated_at = now
    inc.escalation_due = escalation_due(now, sla)
    db.add(IncidentEvent(incident_id=inc.id, author=user.name, kind="escalation",
                         message=(f"Escalated to {team} by {user.name} — response SLA "
                                  f"{sla} minutes." + (f" Note: {payload.note}" if payload.note else "")),
                         visible_to_customer=True))
    db.add(AuditLog(actor=user.email, action="escalate", entity="incident",
                    entity_id=inc.id, workspace_id=workspace_id,
                    detail=f"Escalated '{inc.title}' to {team}"))
    db.commit()
    db.refresh(inc)
    return incident_out(inc, True)


@router.post("/{incident_id}/events", status_code=201)
def add_event(workspace_id: int, incident_id: int, payload: IncidentEventCreate,
              db: Session = Depends(get_db),
              user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    inc = db.query(Incident).filter(Incident.id == incident_id,
                                    Incident.workspace_id == workspace_id).first()
    if not inc:
        raise HTTPException(status_code=404, detail="Incident not found")
    ev = IncidentEvent(incident_id=inc.id, author=user.name, kind=payload.kind,
                       message=payload.message,
                       visible_to_customer=payload.visible_to_customer)
    db.add(ev)
    db.commit()
    db.refresh(ev)
    return {"id": ev.id, "incident_id": ev.incident_id, "author": ev.author,
            "kind": ev.kind, "message": ev.message,
            "visible_to_customer": ev.visible_to_customer,
            "created_at": ev.created_at.isoformat() if ev.created_at else None}
