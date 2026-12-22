from sqlalchemy import or_
from sqlalchemy.orm import Session

from ..models.role import Role
from ..models.user import User
from ..utils.security import hash_password, verify_password


def role_code(role: Role | None) -> str | None:
    if not role:
        return None
    return (role.role_code or role.role_name or "").upper()


def serialize_auth_user(user: User) -> dict:
    return {
        "user_id": str(user.user_id),
        "username": user.username,
        "email": user.email,
        "full_name": user.full_name,
        "role": role_code(user.role) or "UNKNOWN",
        "account_status": user.account_status,
        "privilege_level": user.privilege_level if role_code(user.role) == "NETWORK_ENGINEER" else None,
        "mfa_enabled": False,
    }


def admin_exists(db: Session) -> bool:
    return (
        db.query(User)
        .join(Role, User.role_id == Role.role_id)
        .filter(or_(Role.role_code == "ADMIN", Role.role_name.ilike("%administrator%")))
        .first()
        is not None
    )


def create_initial_admin(db: Session, data) -> User:
    if admin_exists(db):
        raise ValueError("Initial administrator already exists. Please log in.")
    role = db.query(Role).filter(or_(Role.role_code == "ADMIN", Role.role_name.ilike("%administrator%"))).first()
    if not role:
        raise ValueError("ADMIN role is missing. Run role seed file first.")
    user = User(
        username=data.username,
        email=data.email,
        full_name=data.full_name,
        password_hash=hash_password(data.password),
        role_id=role.role_id,
        account_status="active",
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, username_or_email: str, password: str) -> User | None:
    user = (
        db.query(User)
        .filter(or_(User.username == username_or_email, User.email == username_or_email))
        .first()
    )
    if not user or not verify_password(password, user.password_hash):
        return None
    if user.account_status != "active":
        return None
    return user

