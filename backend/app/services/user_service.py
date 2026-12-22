from sqlalchemy.orm import Session
from uuid import UUID

from ..models.role import Role
from ..models.user import User
from ..models.workflow import UserSession
from ..utils.security import hash_password
from .auth_service import role_code
from .audit_service import create_audit_log


def user_to_dict(user: User) -> dict:
    return {
        "user_id": str(user.user_id),
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": role_code(user.role),
        "account_status": user.account_status,
        "privilege_level": user.privilege_level if role_code(user.role) == "NETWORK_ENGINEER" else None,
    }


def list_users(db: Session) -> list[dict]:
    return [user_to_dict(user) for user in db.query(User).order_by(User.username.asc()).all()]


def create_user(db: Session, data, actor_id=None) -> dict:
    role = db.query(Role).filter(Role.role_code == data.role_code).first()
    if not role:
        raise ValueError("Selected role does not exist.")
    user = User(
        username=data.username,
        email=data.email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role_id=role.role_id,
        account_status=data.account_status,
        privilege_level=data.privilege_level if data.role_code == "NETWORK_ENGINEER" else 1,
    )
    db.add(user)
    db.flush()
    create_audit_log(
        db,
        event_type="user_created",
        event_category="user_management",
        event_status="success",
        event_summary=f"User account created for {user.username}.",
        user_id=actor_id,
        event_details={"target_user_id": str(user.user_id), "role": role_code(user.role),
                       "privilege_level": user.privilege_level},
        commit=False,
    )
    db.commit()
    return user_to_dict(user)


def update_privilege(db: Session, user_id: str, level: int, actor_id) -> dict:
    user = db.query(User).filter(User.user_id == UUID(user_id)).with_for_update().one_or_none()
    if not user or role_code(user.role) != "NETWORK_ENGINEER":
        raise ValueError("Select an existing network engineer.")
    if user.privilege_level != level:
        old = user.privilege_level
        user.privilege_level = level
        create_audit_log(db, event_type="privilege_changed", event_category="user_management",
                         event_status="success", event_summary=f"Privilege updated for {user.username}.",
                         user_id=actor_id, event_details={"target_user_id":str(user.user_id), "old_level":old, "new_level":level},
                         commit=False)
        db.commit()
    return user_to_dict(user)


def update_user_status(db: Session, user_id: str, account_status: str) -> dict:
    user = db.get(User, UUID(user_id))
    if not user:
        raise ValueError("User not found.")
    user.account_status = account_status
    db.commit()
    db.refresh(user)
    create_audit_log(
        db,
        event_type="user_status_updated",
        event_category="user_management",
        event_status="success",
        event_summary=f"User account status updated for {user.username}.",
        user_id=user.user_id,
        event_details={"username": user.username, "account_status": user.account_status},
    )
    return user_to_dict(user)


def reset_password(db: Session, user_id: str, temporary_password: str) -> dict:
    user = db.get(User, UUID(user_id))
    if not user:
        raise ValueError("User not found.")
    user.password_hash = hash_password(temporary_password)
    db.query(UserSession).filter(UserSession.user_id == user.user_id).delete()
    db.commit()
    create_audit_log(
        db,
        event_type="user_password_reset",
        event_category="user_management",
        event_status="success",
        event_summary=f"Temporary password reset for {user.username}.",
        user_id=user.user_id,
        event_details={"username": user.username},
    )
    return {"status": "password_reset"}
