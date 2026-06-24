from sqlalchemy import func
from sqlalchemy.orm import Session

from ..models.audit_log import AuditLog
from ..models.router_connection import RouterConnection
from ..models.user import User


def get_dashboard_summary(db: Session) -> dict:
    total_users = db.query(func.count(User.user_id)).scalar() or 0
    active_users = db.query(func.count(User.user_id)).filter(User.account_status == "active").scalar() or 0
    disabled_users = db.query(func.count(User.user_id)).filter(User.account_status != "active").scalar() or 0

    total_routers = db.query(func.count(RouterConnection.router_id)).scalar() or 0
    active_routers = (
        db.query(func.count(RouterConnection.router_id))
        .filter(RouterConnection.administrative_status == "active")
        .scalar()
        or 0
    )
    reachable_routers = (
        db.query(func.count(RouterConnection.router_id))
        .filter(RouterConnection.connection_status == "reachable")
        .scalar()
        or 0
    )
    unreachable_routers = (
        db.query(func.count(RouterConnection.router_id))
        .filter(RouterConnection.connection_status.in_(["unreachable", "credential_missing", "incomplete"]))
        .scalar()
        or 0
    )
    last_tested_router = (
        db.query(RouterConnection)
        .filter(RouterConnection.last_connection_test.isnot(None))
        .order_by(RouterConnection.last_connection_test.desc())
        .first()
    )

    total_audit_events = db.query(func.count(AuditLog.audit_log_id)).scalar() or 0
    failed_audit_events = (
        db.query(func.count(AuditLog.audit_log_id))
        .filter(AuditLog.event_status == "failed")
        .scalar()
        or 0
    )
    latest_audit_event = db.query(AuditLog).order_by(AuditLog.created_at.desc()).first()

    return {
        "users": {
            "total": total_users,
            "active": active_users,
            "disabled": disabled_users,
        },
        "routers": {
            "total": total_routers,
            "active": active_routers,
            "reachable": reachable_routers,
            "unreachable_or_incomplete": unreachable_routers,
        },
        "connection_health": {
            "last_status": last_tested_router.connection_status if last_tested_router else None,
            "last_router_code": last_tested_router.router_code if last_tested_router else None,
            "last_connection_test": last_tested_router.last_connection_test.isoformat() if last_tested_router and last_tested_router.last_connection_test else None,
        },
        "audit": {
            "total": total_audit_events,
            "failed": failed_audit_events,
            "latest_event_type": latest_audit_event.event_type if latest_audit_event else None,
            "latest_event_time": latest_audit_event.created_at.isoformat() if latest_audit_event and latest_audit_event.created_at else None,
        },
    }
