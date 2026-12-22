from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.audit_log import AuditLog
from ..models.router_connection import RouterConnection
from ..models.user import User
from ..services.audit_service import audit_log_to_dict
from .dependencies import require_admin

router = APIRouter(prefix="/audit-logs", tags=["audit"])


@router.get("", dependencies=[Depends(require_admin)])
def audit_logs(user: str = "", router_code: str = "", event_type: str = "", status: str = "",
               day: date | None = None, request_id: UUID | None = None, offset: int = Query(0, ge=0),
               db: Session = Depends(get_db)):
    rows = db.query(AuditLog)
    if user:
        rows = rows.outerjoin(User, AuditLog.user_id == User.user_id).filter(
            User.username.icontains(user, autoescape=True) |
            AuditLog.event_details["username_or_email"].astext.icontains(user, autoescape=True))
    if router_code:
        rows = rows.join(RouterConnection, AuditLog.router_id == RouterConnection.router_id).filter(
            RouterConnection.router_code.icontains(router_code, autoescape=True))
    if event_type:
        if event_type in {"approval_requested", "approval_decision"}:
            rows = rows.filter(AuditLog.event_type == event_type)
        else:
            rows = rows.filter(AuditLog.event_category == event_type)
    if status:
        rows = rows.filter(AuditLog.event_status == status)
    if day:
        start = datetime.combine(day, time.min, tzinfo=timezone.utc)
        rows = rows.filter(AuditLog.created_at >= start, AuditLog.created_at < start + timedelta(days=1))
    if request_id:
        rows = rows.filter(AuditLog.request_id == request_id)
    rows = rows.order_by(AuditLog.created_at.desc(), AuditLog.audit_log_id.desc()).offset(offset).limit(100)
    return [audit_log_to_dict(db, row) for row in rows]
