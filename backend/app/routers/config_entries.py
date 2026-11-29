"""Configuration register.

Secrets are Fernet-encrypted at rest and the API NEVER returns a full
secret value — only a masked preview (e.g. "sk••…••42"). Non-secret
values are returned in full to staff and to the owning customer.
Customers can read the register for their own workspace but cannot
change it. Rotating a secret overwrites the stored value; the old value
is never returned.
"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import AuditLog, ConfigEntry, User
from ..schemas import ConfigCreate, ConfigUpdate
from ..security import encrypt_value, get_current_user, is_staff, require_role, require_workspace_access
from ..serializers import config_out

router = APIRouter(prefix="/api/workspaces/{workspace_id}/config", tags=["config"])


@router.get("")
def list_config(workspace_id: int, db: Session = Depends(get_db),
                user: User = Depends(get_current_user)):
    require_workspace_access(db, user, workspace_id)
    rows = db.query(ConfigEntry).filter(ConfigEntry.workspace_id == workspace_id).order_by(
        ConfigEntry.category, ConfigEntry.key).all()
    return [config_out(r, is_staff(user)) for r in rows]


@router.post("", status_code=201)
def create_config(workspace_id: int, payload: ConfigCreate,
                  db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    existing = db.query(ConfigEntry).filter(
        ConfigEntry.workspace_id == workspace_id, ConfigEntry.key == payload.key).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Config key '{payload.key}' already exists — rotate it instead")
    entry = ConfigEntry(workspace_id=workspace_id, key=payload.key,
                        value_enc=encrypt_value(payload.value),
                        is_secret=payload.is_secret, category=payload.category,
                        description=payload.description, updated_by=user.email)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    db.add(AuditLog(actor=user.email, action="create", entity="config", entity_id=entry.id,
                    workspace_id=workspace_id,
                    detail=f"Registered config '{payload.key}' ({'secret' if payload.is_secret else 'plain'})"))
    db.commit()
    return config_out(entry, True)


@router.patch("/{entry_id}")
def rotate_config(workspace_id: int, entry_id: int, payload: ConfigUpdate,
                  db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin", "implementer"))):
    """Rotate (replace) a config value. The previous value is never
    returned — the response carries only the masked preview."""
    require_workspace_access(db, user, workspace_id)
    entry = db.query(ConfigEntry).filter(ConfigEntry.id == entry_id,
                                         ConfigEntry.workspace_id == workspace_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Config entry not found")
    entry.value_enc = encrypt_value(payload.value)
    entry.updated_by = user.email
    db.commit()
    db.refresh(entry)
    db.add(AuditLog(actor=user.email, action="rotate", entity="config", entity_id=entry.id,
                    workspace_id=workspace_id, detail=f"Rotated config '{entry.key}'"))
    db.commit()
    return config_out(entry, True)


@router.delete("/{entry_id}", status_code=204)
def delete_config(workspace_id: int, entry_id: int,
                  db: Session = Depends(get_db),
                  user: User = Depends(require_role("admin", "implementer"))):
    require_workspace_access(db, user, workspace_id)
    entry = db.query(ConfigEntry).filter(ConfigEntry.id == entry_id,
                                         ConfigEntry.workspace_id == workspace_id).first()
    if not entry:
        raise HTTPException(status_code=404, detail="Config entry not found")
    db.delete(entry)
    db.add(AuditLog(actor=user.email, action="delete", entity="config", entity_id=entry_id,
                    workspace_id=workspace_id, detail=f"Deleted config '{entry.key}'"))
    db.commit()
    return None
