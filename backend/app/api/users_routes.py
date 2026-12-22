from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..database import get_db
from ..schemas.user_schema import UserCreate, UserPrivilegeUpdate, UserStatusUpdate
from ..models.user import User
from ..services import user_service
from .dependencies import require_admin

router = APIRouter(prefix="/users", tags=["users"], dependencies=[Depends(require_admin)])


@router.get("")
def list_users(db: Session = Depends(get_db)):
    return user_service.list_users(db)


@router.post("")
def create_user(payload: dict, db: Session = Depends(get_db), actor: User = Depends(require_admin)):
    data = UserCreate(
        username=payload.get("username"),
        email=payload.get("email"),
        password=payload.get("password") or payload.get("temporaryPassword"),
        full_name=payload.get("full_name") or payload.get("fullName"),
        role_code=payload.get("role_code") or payload.get("role"),
        account_status=payload.get("account_status") or payload.get("accountStatus") or "active",
        privilege_level=payload.get("privilege_level", 1),
    )
    try:
        return user_service.create_user(db, data, actor.user_id)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{user_id}/privilege")
def update_privilege(user_id: str, data: UserPrivilegeUpdate, db: Session = Depends(get_db),
                     actor: User = Depends(require_admin)):
    try:
        return user_service.update_privilege(db, user_id, data.privilege_level, actor.user_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.patch("/{user_id}/status")
def update_user_status(user_id: str, data: UserStatusUpdate, db: Session = Depends(get_db)):
    try:
        return user_service.update_user_status(db, user_id, data.account_status)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/{user_id}/reset-password")
def reset_password(user_id: str, payload: dict | None = None, db: Session = Depends(get_db)):
    temporary_password = (payload or {}).get("temporary_password") or (payload or {}).get("temporaryPassword")
    if not temporary_password:
        raise HTTPException(status_code=400, detail="Temporary password is required.")
    try:
        return user_service.reset_password(db, user_id, temporary_password)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc

