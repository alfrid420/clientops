"""Customer communication log: status updates, meeting notes, decisions,
blockers, assumptions and action items for a workspace."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, Communication, User
from ..schemas import CommunicationCreate
from ..security import get_current_user, is_staff, require_role, require_workspace_access
from ..serializers import comm_out

router = APIRouter(prefix="/api/workspaces/{workspace_id}/comms", tags=["communications"])


@router.get("")
def list_comms(workspace_id: int, db: Session = Depends(get_db),
               user: User = Depends(get_current_user)):
    require_workspace_access(db, user, workspace_id)
    rows = db.query(Communication).filter(Communication.workspace_id == workspace_id).order_by(
        Communication.id.desc()).all()
    if is_staff(user):
        return [comm_out(c) for c in rows]
    return [comm_out(c) for c in rows if c.visible_to_customer]


@router.post("", status_code=201)
def create_comm(workspace_id: int, payload: CommunicationCreate,
                db: Session = Depends(get_db),
                user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    c = Communication(workspace_id=workspace_id, kind=payload.kind, title=payload.title,
                      body=payload.body, author=user.name,
                      visible_to_customer=payload.visible_to_customer)
    db.add(c)
    db.commit()
    db.refresh(c)
    db.add(AuditLog(actor=user.email, action="create", entity="communication",
                    entity_id=c.id, workspace_id=workspace_id,
                    detail=f"{payload.kind}: {payload.title}"))
    db.commit()
    return comm_out(c)
