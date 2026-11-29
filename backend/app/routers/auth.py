"""Auth router: login with rate limiting, /me, logout (client-side)."""
import time
from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from ..auth import create_access_token, verify_password
from ..config import LOGIN_LOCKOUT_SECONDS, LOGIN_MAX_ATTEMPTS
from ..database import get_db
from ..models import User
from ..schemas import LoginIn
from ..security import get_current_user
from ..serializers import user_out

router = APIRouter(prefix="/api/auth", tags=["auth"])

# In-memory failed-login tracking: {email: (count, first_fail_epoch)}.
# Good enough for a demo; a production deploy would use Redis.
_failed: dict[str, list] = defaultdict(list)


def _locked(email: str) -> bool:
    now = time.time()
    attempts = [t for t in _failed[email] if now - t < LOGIN_LOCKOUT_SECONDS]
    _failed[email] = attempts
    return len(attempts) >= LOGIN_MAX_ATTEMPTS


@router.post("/login")
def login(payload: LoginIn, db: Session = Depends(get_db)):
    email = payload.email.lower()
    if _locked(email):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed sign-in attempts — try again in a few minutes",
        )
    user = db.query(User).filter(User.email == email).first()
    if not user or not verify_password(payload.password, user.password_hash):
        _failed[email].append(time.time())
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED,
                            detail="Invalid email or password")
    _failed.pop(email, None)
    token = create_access_token(user.id, user.role)
    return {"access_token": token, "token_type": "bearer", "user": user_out(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_out(user)
