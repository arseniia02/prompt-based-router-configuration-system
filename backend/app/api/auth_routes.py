from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from datetime import datetime, timedelta, timezone
from secrets import token_urlsafe

from ..database import get_db
from ..schemas.auth_schema import InitialAdminCreate, LoginRequest
from ..services.auth_service import admin_exists, authenticate_user, create_initial_admin, serialize_auth_user
from ..services.audit_service import create_audit_log
from ..models.workflow import UserSession
from ..models.user import User
from ..utils.security import hash_password, verify_password
from pydantic import BaseModel, EmailStr, Field
from .dependencies import current_session, current_user, digest_token

router = APIRouter(prefix="/auth", tags=["auth"])


class ProfileUpdate(BaseModel):
    full_name: str = Field(max_length=255)
    username: str = Field(min_length=1, max_length=100)
    email: EmailStr


class PasswordUpdate(BaseModel):
    current_password: str = Field(max_length=1024)
    new_password: str = Field(min_length=8, max_length=1024)


@router.patch("/me")
def update_profile(data: ProfileUpdate, user: User = Depends(current_user), db: Session = Depends(get_db)):
    username = data.username.strip()
    if not username:
        raise HTTPException(422, "Username is required.")
    if db.query(User).filter(User.user_id != user.user_id,
                             (User.username.in_((username, data.email))) | (User.email.in_((username, data.email)))).first():
        raise HTTPException(409, "That username or email is already in use.")
    user.full_name = data.full_name.strip() or None
    user.username = username
    user.email = data.email
    create_audit_log(db, event_type="profile_updated", event_category="user_management", event_status="success",
                     event_summary="User updated personal information.", user_id=user.user_id, commit=False)
    try:
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(409, "Could not save this username or email.") from exc
    return serialize_auth_user(user)


@router.post("/me/password", status_code=204)
def change_password(data: PasswordUpdate, session: UserSession = Depends(current_session),
                    user: User = Depends(current_user), db: Session = Depends(get_db)):
    user = db.query(User).filter_by(user_id=user.user_id).populate_existing().with_for_update().one()
    if not verify_password(data.current_password, user.password_hash):
        create_audit_log(db, event_type="password_change", event_category="user_management", event_status="failed",
                         event_summary="Current password confirmation failed.", user_id=user.user_id)
        raise HTTPException(403, "Current password is incorrect.")
    user.password_hash = hash_password(data.new_password)
    db.query(UserSession).filter(UserSession.user_id == user.user_id, UserSession.token_digest != session.token_digest).delete()
    create_audit_log(db, event_type="password_change", event_category="user_management", event_status="success",
                     event_summary="User changed their password.", user_id=user.user_id, commit=False)
    db.commit()


@router.get("/initial-admin-exists")
def initial_admin_exists(db: Session = Depends(get_db)):
    try:
        return {"adminExists": admin_exists(db), "databaseConnected": True}
    except Exception:
        return {
            "adminExists": None,
            "databaseConnected": False,
            "message": "Cannot verify administrator setup status because PostgreSQL is not reachable or schema is not ready.",
        }


@router.post("/login")
def login(payload: dict, db: Session = Depends(get_db)):
    username_or_email = payload.get("username_or_email") or payload.get("usernameOrEmail")
    password = payload.get("password")
    data = LoginRequest(username_or_email=username_or_email, password=password)
    user = authenticate_user(db, data.username_or_email, data.password)
    if not user:
        create_audit_log(
            db,
            event_type="login_failed",
            event_category="authentication",
            event_status="failed",
            event_summary="Login failed because credentials were invalid or the account is disabled.",
            event_details={"username_or_email": data.username_or_email},
        )
        raise HTTPException(status_code=401, detail="Invalid credentials or disabled account.")
    create_audit_log(
        db,
        event_type="login_success",
        event_category="authentication",
        event_status="success",
        event_summary=f"User {user.username} logged in.",
        user_id=user.user_id,
        event_details={"username": user.username},
    )
    token = token_urlsafe(32)
    db.add(UserSession(token_digest=digest_token(token), user_id=user.user_id,
                       expires_at=datetime.now(timezone.utc) + timedelta(hours=8)))
    db.commit()
    return {"user": serialize_auth_user(user), "access_token": token}


@router.post("/initial-admin")
def initial_admin(payload: dict, db: Session = Depends(get_db)):
    data = InitialAdminCreate(
        username=payload.get("username"),
        email=payload.get("email"),
        password=payload.get("password"),
        full_name=payload.get("full_name") or payload.get("fullName"),
    )
    try:
        user = create_initial_admin(db, data)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(status_code=400, detail="Could not create initial administrator.") from exc
    create_audit_log(
        db,
        event_type="initial_admin_created",
        event_category="authentication",
        event_status="success",
        event_summary=f"Initial administrator account created for {user.username}.",
        user_id=user.user_id,
        event_details={"username": user.username},
    )
    return {"user": serialize_auth_user(user)}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return serialize_auth_user(user)


@router.post("/logout", status_code=204)
def logout(session: UserSession = Depends(current_session), db: Session = Depends(get_db)):
    db.delete(session)
    db.commit()
