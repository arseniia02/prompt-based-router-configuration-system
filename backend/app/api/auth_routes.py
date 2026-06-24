from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.auth_schema import InitialAdminCreate, LoginRequest
from ..services.auth_service import admin_exists, authenticate_user, create_initial_admin, serialize_auth_user
from ..services.audit_service import create_audit_log

router = APIRouter(prefix="/auth", tags=["auth"])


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
    return {"user": serialize_auth_user(user)}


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
def current_user_placeholder():
    raise HTTPException(status_code=501, detail="Session endpoint will be implemented with JWT/session storage.")
