"""Serializers: ORM -> JSON, with the customer/staff split enforced here.

Customer users NEVER receive:
- Incident.internal_notes
- IncidentEvent rows with visible_to_customer=False
- Workspace.notes (internal staff notes)
- A config secret's full value (masked for everyone, staff included)
"""
from datetime import date

from .logic import milestone_is_overdue
from .security import decrypt_value, mask_value


def _d(v):
    return v.isoformat() if v is not None else None


def user_out(u):
    return {"id": u.id, "email": u.email, "name": u.name, "role": u.role,
            "workspace_id": u.workspace_id}


def workspace_out(ws, staff: bool):
    data = {
        "id": ws.id, "company": ws.company, "industry": ws.industry,
        "contact_name": ws.contact_name, "contact_email": ws.contact_email,
        "plan": ws.plan, "status": ws.status, "owner": ws.owner,
        "target_go_live": _d(ws.target_go_live), "is_demo": ws.is_demo,
        "created_at": _d(ws.created_at),
    }
    if staff:
        data["notes"] = ws.notes
    return data


def milestone_out(m, today: date | None = None):
    return {
        "id": m.id, "workspace_id": m.workspace_id, "title": m.title,
        "description": m.description, "acceptance_criteria": m.acceptance_criteria,
        "phase": m.phase, "order": m.order, "status": m.status,
        "due_date": _d(m.due_date), "depends_on_id": m.depends_on_id,
        "evidence": m.evidence, "completed_at": _d(m.completed_at),
        "overdue": milestone_is_overdue(m.status, m.due_date, today),
        "checklist": [checklist_out(c) for c in m.checklist],
    }


def checklist_out(c):
    return {"id": c.id, "milestone_id": c.milestone_id, "title": c.title,
            "done": c.done, "owner": c.owner}


def config_out(entry, staff: bool):
    """Secrets are masked for everyone. Non-secret values are shown in
    full to staff and to the owning customer."""
    try:
        plain = decrypt_value(entry.value_enc)
    except Exception:
        plain = ""
    if entry.is_secret:
        value = mask_value(plain)
    else:
        value = plain
    return {
        "id": entry.id, "workspace_id": entry.workspace_id, "key": entry.key,
        "value": value, "is_secret": entry.is_secret, "masked": entry.is_secret,
        "category": entry.category, "description": entry.description,
        "updated_by": entry.updated_by, "updated_at": _d(entry.updated_at),
    }


def incident_out(inc, staff: bool):
    events = [e for e in inc.events if staff or e.visible_to_customer]
    data = {
        "id": inc.id, "workspace_id": inc.workspace_id, "title": inc.title,
        "severity": inc.severity, "impact": inc.impact,
        "affected_service": inc.affected_service, "status": inc.status,
        "owner": inc.owner, "customer_message": inc.customer_message,
        "workaround": inc.workaround, "resolution": inc.resolution,
        "runbook_article_id": inc.runbook_article_id,
        "escalated_to": inc.escalated_to, "escalation_due": _d(inc.escalation_due),
        "escalated_at": _d(inc.escalated_at), "resolved_at": _d(inc.resolved_at),
        "created_at": _d(inc.created_at),
        "events": [incident_event_out(e) for e in events],
    }
    if staff:
        data["internal_notes"] = inc.internal_notes
    return data


def incident_event_out(e):
    return {"id": e.id, "incident_id": e.incident_id, "author": e.author,
            "kind": e.kind, "message": e.message,
            "visible_to_customer": e.visible_to_customer, "created_at": _d(e.created_at)}


def kb_out(a):
    return {"id": a.id, "title": a.title, "body": a.body, "category": a.category,
            "tags": a.tags, "is_runbook": a.is_runbook,
            "helpful_count": a.helpful_count, "published": a.published,
            "created_at": _d(a.created_at)}


def comm_out(c):
    return {"id": c.id, "workspace_id": c.workspace_id, "kind": c.kind,
            "title": c.title, "body": c.body, "author": c.author,
            "visible_to_customer": c.visible_to_customer, "created_at": _d(c.created_at)}


def audit_out(a):
    return {"id": a.id, "actor": a.actor, "action": a.action, "entity": a.entity,
            "entity_id": a.entity_id, "workspace_id": a.workspace_id,
            "detail": a.detail, "created_at": _d(a.created_at)}
