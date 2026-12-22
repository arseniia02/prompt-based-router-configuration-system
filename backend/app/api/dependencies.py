from datetime import datetime, timezone
from hashlib import sha256

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.user import User
from ..models.workflow import UserSession
from ..services.auth_service import role_code

bearer = HTTPBearer(auto_error=False)


def digest_token(token: str) -> str:
    return sha256(token.encode()).hexdigest()


def current_session(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> UserSession:
    session = db.get(UserSession, digest_token(credentials.credentials)) if credentials else None
    if not session or session.expires_at <= datetime.now(timezone.utc):
        raise HTTPException(401, "Please log in.")
    return session


def current_user(session: UserSession = Depends(current_session), db: Session = Depends(get_db)) -> User:
    user = db.get(User, session.user_id)
    if not user or user.account_status != "active" or role_code(user.role) not in {"ADMIN", "NETWORK_ENGINEER"}:
        raise HTTPException(403, "This account cannot access the application.")
    return user


def require_admin(user: User = Depends(current_user)) -> User:
    if role_code(user.role) != "ADMIN":
        raise HTTPException(403, "Administrator access is required.")
    return user


def require_engineer(user: User = Depends(current_user)) -> User:
    if role_code(user.role) != "NETWORK_ENGINEER":
        raise HTTPException(403, "Network engineer access is required.")
    return user
