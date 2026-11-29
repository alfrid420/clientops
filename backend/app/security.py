"""Security: current-user dependency, role + tenant checks, secret handling.

Tenant rule (enforced on the SERVER on every request, never just by
hiding buttons in the UI): a customer user may only touch the workspace
their account is bound to. Staff (admin/implementer) may touch any
workspace. Anything that would leak another tenant's data is a 403/404.
"""
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from cryptography.fernet import Fernet

from .auth import decode_token
from .config import FERNET_KEY
from .database import get_db
from .models import User, Workspace

_bearer = HTTPBearer(auto_error=False)
_fernet = Fernet(FERNET_KEY.encode())


def get_current_user(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer),
    db: Session = Depends(get_db),
) -> User:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not signed in")
    payload = decode_token(credentials.credentials)
    if not payload:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    user = db.query(User).filter(User.id == int(payload["sub"])).first()
    if not user:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User not found")
    return user


def require_role(*roles: str):
    """Dependency factory: only users whose role is in `roles` may proceed."""

    def _check(user: User = Depends(get_current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Requires role: {' or '.join(roles)} (you are {user.role})",
            )
        return user

    return _check


def is_staff(user: User) -> bool:
    return user.role in ("admin", "implementer")


def get_workspace_or_404(db: Session, workspace_id: int) -> Workspace:
    ws = db.query(Workspace).filter(Workspace.id == workspace_id).first()
    if not ws:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return ws


def require_workspace_access(db: Session, user: User, workspace_id: int) -> Workspace:
    """Load a workspace and enforce tenant isolation for customer users.

    Customers get a 404 (not a 403 with a leak) for other tenants' data —
    the workspace must not be confirmable to exist from the outside.
    """
    ws = get_workspace_or_404(db, workspace_id)
    if user.role == "customer" and user.workspace_id != workspace_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")
    return ws


def require_staff_workspace(db: Session, user: User, workspace_id: int) -> Workspace:
    """Workspace access for staff-only mutations (plans, config, handover)."""
    ws = get_workspace_or_404(db, workspace_id)
    if not is_staff(user):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                            detail="Staff only — customers cannot change implementation plans")
    return ws


# --- secret handling -------------------------------------------------------

def encrypt_value(plain: str) -> str:
    return _fernet.encrypt(plain.encode()).decode()


def decrypt_value(enc: str) -> str:
    return _fernet.decrypt(enc.encode()).decode()


def mask_value(plain: str) -> str:
    """Masked preview for display. Never returns the full value.

    Secrets are masked for EVERYONE (admin included) — the full value is
    never sent to a browser and never written to a log.
    """
    if len(plain) <= 4:
        return "•" * len(plain)
    return f"{plain[:2]}{'•' * 6}{plain[-2:]}"
