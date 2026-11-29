"""Workspaces router: CRUD, customer health view, handover export, audit log."""
import time
from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..logic import build_handover, health_score, milestone_is_overdue, plan_progress
from ..models import AuditLog, Communication, ConfigEntry, Incident, Milestone, User, Workspace
from ..schemas import WorkspaceCreate, WorkspaceUpdate
from ..security import get_current_user, is_staff, require_role, require_workspace_access
from ..serializers import audit_out, workspace_out

router = APIRouter(prefix="/api/workspaces", tags=["workspaces"])


def _audit(db, actor, action, entity, entity_id, workspace_id, detail=""):
    db.add(AuditLog(actor=actor, action=action, entity=entity, entity_id=entity_id,
                    workspace_id=workspace_id, detail=detail))


@router.get("")
def list_workspaces(db: Session = Depends(get_db), user: User = Depends(get_current_user)):
    """Customers see only their own workspace; staff see all."""
    if user.role == "customer":
        q = db.query(Workspace).filter(Workspace.id == user.workspace_id) if user.workspace_id else db.query(Workspace).filter(False)
    else:
        q = db.query(Workspace)
    return [workspace_out(w, is_staff(user)) for w in q.order_by(Workspace.id).all()]


@router.post("", status_code=201)
def create_workspace(payload: WorkspaceCreate, db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "implementer"))):
    ws = Workspace(company=payload.company, industry=payload.industry,
                   contact_name=payload.contact_name, contact_email=payload.contact_email,
                   plan=payload.plan, owner=payload.owner,
                   target_go_live=payload.target_go_live)
    db.add(ws)
    db.commit()
    db.refresh(ws)
    _audit(db, user.email, "create", "workspace", ws.id, ws.id, f"Created {ws.company}")
    db.commit()
    return workspace_out(ws, True)


@router.get("/{workspace_id}")
def get_workspace(workspace_id: int, db: Session = Depends(get_db),
                  user: User = Depends(get_current_user)):
    ws = require_workspace_access(db, user, workspace_id)
    return workspace_out(ws, is_staff(user))


@router.patch("/{workspace_id}")
def update_workspace(workspace_id: int, payload: WorkspaceUpdate,
                     db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "implementer"))):
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(ws, field, value)
    db.commit()
    db.refresh(ws)
    _audit(db, user.email, "update", "workspace", ws.id, ws.id, f"Updated {ws.company}")
    db.commit()
    return workspace_out(ws, True)


@router.get("/{workspace_id}/health")
def workspace_health(workspace_id: int, db: Session = Depends(get_db),
                     user: User = Depends(get_current_user)):
    """Customer health view: progress, open critical issues, overdue tasks,
    recent activity — the single screen a customer success lead checks."""
    ws = require_workspace_access(db, user, workspace_id)
    today = date.today()
    milestones = db.query(Milestone).filter(Milestone.workspace_id == ws.id).all()
    m_dicts = [{"status": m.status,
                "overdue": milestone_is_overdue(m.status, m.due_date, today)} for m in milestones]
    progress = plan_progress(m_dicts)
    open_inc = db.query(Incident).filter(
        Incident.workspace_id == ws.id,
        Incident.status.notin_(("resolved", "closed"))).all()
    open_critical = [i for i in open_inc if i.severity in ("P1", "P2")]
    overdue_list = [{"id": m.id, "title": m.title, "due_date": m.due_date.isoformat() if m.due_date else None}
                    for m in milestones if milestone_is_overdue(m.status, m.due_date, today)]
    recent = db.query(AuditLog).filter(AuditLog.workspace_id == ws.id).order_by(
        AuditLog.id.desc()).limit(10).all()
    label, score = health_score(progress["percent"], len(open_critical), progress["overdue"])
    return {
        "workspace_id": ws.id, "company": ws.company, "status": ws.status,
        "health": label, "health_score": score,
        "progress": progress,
        "open_incidents": len(open_inc),
        "open_critical_incidents": len(open_critical),
        "overdue_milestones": overdue_list,
        "target_go_live": ws.target_go_live.isoformat() if ws.target_go_live else None,
        "recent_activity": [audit_out(a) for a in recent],
    }


@router.get("/{workspace_id}/handover")
def workspace_handover(workspace_id: int, db: Session = Depends(get_db),
                       user: User = Depends(require_role("admin", "implementer"))):
    """Generate the go-live + support handover summary (JSON + markdown).
    Generation time is measured and reported — the evidence metric."""
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    started = time.perf_counter()
    milestones = db.query(Milestone).filter(Milestone.workspace_id == ws.id).order_by(Milestone.order).all()
    today = date.today()
    m_dicts = [{"title": m.title, "status": m.status, "due_date": m.due_date,
                "evidence": m.evidence,
                "overdue": milestone_is_overdue(m.status, m.due_date, today)} for m in milestones]
    incidents = db.query(Incident).filter(Incident.workspace_id == ws.id).all()
    i_dicts = [{"title": i.title, "severity": i.severity, "status": i.status,
                "resolution": i.resolution} for i in incidents]
    config_count = db.query(ConfigEntry).filter(ConfigEntry.workspace_id == ws.id).count()
    comms_count = db.query(Communication).filter(Communication.workspace_id == ws.id).count()
    ws_dict = {"id": ws.id, "company": ws.company, "plan": ws.plan, "status": ws.status,
               "target_go_live": ws.target_go_live, "owner": ws.owner,
               "contact_name": ws.contact_name, "contact_email": ws.contact_email}
    handover = build_handover(ws_dict, m_dicts, i_dicts, config_count, comms_count)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
    handover["generation_ms"] = elapsed_ms
    _audit(db, user.email, "generate", "handover", ws.id, ws.id,
           f"Handover generated in {elapsed_ms} ms")
    db.commit()
    return handover


@router.get("/{workspace_id}/audit")
def workspace_audit(workspace_id: int, db: Session = Depends(get_db),
                    user: User = Depends(require_role("admin", "implementer"))):
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=404, detail="Workspace not found")
    rows = db.query(AuditLog).filter(AuditLog.workspace_id == ws.id).order_by(
        AuditLog.id.desc()).limit(100).all()
    return [audit_out(a) for a in rows]
