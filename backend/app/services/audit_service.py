from sqlalchemy.orm import Session

from ..models.audit_log import AuditLog
from ..models.router_connection import RouterConnection
from ..models.user import User


def create_audit_log(
    db: Session,
    *,
    event_type: str,
    event_category: str,
    event_status: str,
    event_summary: str,
    user_id=None,
    router_id=None,
    request_id=None,
    event_details: dict | None = None,
    commit: bool = True,
) -> AuditLog:
    record = AuditLog(
        user_id=user_id,
        router_id=router_id,
        request_id=request_id,
        event_type=event_type,
        event_category=event_category,
        event_status=event_status,
        event_summary=event_summary,
        event_details=event_details or {},
    )
    db.add(record)
    if commit:
        db.commit()
        db.refresh(record)
    return record


def audit_log_to_dict(db: Session, row: AuditLog) -> dict:
    router = db.get(RouterConnection, row.router_id) if row.router_id else None
    user = db.get(User, row.user_id) if row.user_id else None
    return {
        "audit_log_id": str(row.audit_log_id),
        "user_id": str(row.user_id) if row.user_id else None,
        "username": user.username if user else None,
        "router_id": str(row.router_id) if row.router_id else None,
        "router_code": router.router_code if router else None,
        "request_id": str(row.request_id) if row.request_id else None,
        "event_type": row.event_type,
        "event_category": row.event_category,
        "event_status": row.event_status,
        "event_summary": row.event_summary,
        "event_details": row.event_details or {},
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }
