"""Implementation plans: milestones + checklists.

Rules enforced on the server:
- A milestone cannot be completed while its dependency is incomplete
  (HTTP 409 with a plain-language reason).
- Completing a milestone requires completion evidence.
- Customers can read the plan for their own workspace but cannot change it.
"""
from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..logic import milestone_can_complete
from ..models import AuditLog, ChecklistItem, Milestone, User
from ..schemas import ChecklistCreate, MilestoneCreate, MilestoneUpdate
from ..security import get_current_user, is_staff, require_role, require_workspace_access
from ..serializers import checklist_out, milestone_out

router = APIRouter(prefix="/api/workspaces/{workspace_id}/milestones", tags=["plans"])


@router.get("")
def list_milestones(workspace_id: int, db: Session = Depends(get_db),
                    user: User = Depends(get_current_user)):
    require_workspace_access(db, user, workspace_id)
    rows = db.query(Milestone).filter(Milestone.workspace_id == workspace_id).order_by(
        Milestone.order, Milestone.id).all()
    return [milestone_out(m) for m in rows]


@router.post("", status_code=201)
def create_milestone(workspace_id: int, payload: MilestoneCreate,
                     db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    if payload.depends_on_id is not None:
        dep = db.query(Milestone).filter(
            Milestone.id == payload.depends_on_id,
            Milestone.workspace_id == workspace_id).first()
        if not dep:
            raise HTTPException(status_code=400, detail="depends_on_id must be a milestone in this workspace")
    m = Milestone(workspace_id=workspace_id, title=payload.title,
                  description=payload.description,
                  acceptance_criteria=payload.acceptance_criteria,
                  phase=payload.phase, order=payload.order,
                  due_date=payload.due_date, depends_on_id=payload.depends_on_id)
    db.add(m)
    db.commit()
    db.refresh(m)
    db.add(AuditLog(actor=user.email, action="create", entity="milestone", entity_id=m.id,
                    workspace_id=workspace_id, detail=f"Added milestone: {m.title}"))
    db.commit()
    return milestone_out(m)


@router.patch("/{milestone_id}")
def update_milestone(workspace_id: int, milestone_id: int, payload: MilestoneUpdate,
                     db: Session = Depends(get_db),
                     user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    m = db.query(Milestone).filter(Milestone.id == milestone_id,
                                   Milestone.workspace_id == workspace_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Milestone not found")
    data = payload.model_dump(exclude_unset=True)
    if data.get("status") == "completed":
        dep_status = None
        if m.depends_on_id:
            dep = db.query(Milestone).filter(Milestone.id == m.depends_on_id).first()
            dep_status = dep.status if dep else None
        allowed, reason = milestone_can_complete(m.status, dep_status)
        if not allowed:
            raise HTTPException(status_code=409, detail=reason)
        evidence = data.get("evidence", m.evidence)
        if not evidence or not str(evidence).strip():
            raise HTTPException(status_code=400,
                                detail="Completion evidence is required to complete a milestone")
        m.evidence = evidence
        m.completed_at = datetime.now(timezone.utc)
    if "due_date" in data:
        m.due_date = data["due_date"]
    if "status" in data and data["status"] != "completed":
        m.status = data["status"]
        if data["status"] != "completed":
            m.completed_at = None
    if data.get("status") == "completed":
        m.status = "completed"
    db.commit()
    db.refresh(m)
    db.add(AuditLog(actor=user.email, action="update", entity="milestone", entity_id=m.id,
                    workspace_id=workspace_id, detail=f"Milestone '{m.title}' -> {m.status}"))
    db.commit()
    return milestone_out(m)


@router.post("/{milestone_id}/checklist", status_code=201)
def add_checklist_item(workspace_id: int, milestone_id: int, payload: ChecklistCreate,
                       db: Session = Depends(get_db),
                       user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    m = db.query(Milestone).filter(Milestone.id == milestone_id,
                                   Milestone.workspace_id == workspace_id).first()
    if not m:
        raise HTTPException(status_code=404, detail="Milestone not found")
    item = ChecklistItem(milestone_id=m.id, title=payload.title, owner=payload.owner)
    db.add(item)
    db.commit()
    db.refresh(item)
    return checklist_out(item)


@router.patch("/{milestone_id}/checklist/{item_id}")
def toggle_checklist_item(workspace_id: int, milestone_id: int, item_id: int,
                          db: Session = Depends(get_db),
                          user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    item = db.query(ChecklistItem).filter(
        ChecklistItem.id == item_id, ChecklistItem.milestone_id == milestone_id).first()
    if not item:
        raise HTTPException(status_code=404, detail="Checklist item not found")
    item.done = not item.done
    db.commit()
    db.refresh(item)
    return checklist_out(item)
