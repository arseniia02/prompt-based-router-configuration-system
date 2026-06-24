from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy.orm import Session

from ..models.router_connection import RouterConnection
from ..utils.secrets import resolve_router_secret, save_router_secret_to_env
from ..utils.ssh_client import run_show_commands
from .audit_service import create_audit_log


def router_to_dict(router: RouterConnection) -> dict:
    return {
        "router_id": str(router.router_id),
        "router_code": router.router_code,
        "router_name": router.router_name,
        "hostname": router.hostname,
        "management_ip": str(router.management_ip),
        "vendor": router.vendor,
        "router_model": router.router_model,
        "connection_method": router.connection_method,
        "ssh_port": router.ssh_port,
        "ssh_username": router.ssh_username,
        "auth_method": router.auth_method,
        "credential_reference": router.credential_reference,
        "credential_storage_type": router.credential_storage_type,
        "administrative_status": router.administrative_status,
        "connection_status": router.connection_status,
        "last_connection_test": router.last_connection_test.isoformat() if router.last_connection_test else None,
    }


def list_routers(db: Session) -> list[dict]:
    routers = db.query(RouterConnection).order_by(RouterConnection.router_code.asc()).all()
    return [router_to_dict(router) for router in routers]


def get_router(db: Session, router_id: str) -> RouterConnection | None:
    return db.get(RouterConnection, UUID(router_id))


def get_active_router(db: Session) -> dict | None:
    router = (
        db.query(RouterConnection)
        .filter(RouterConnection.administrative_status == "active")
        .order_by(RouterConnection.created_at.asc())
        .first()
    )
    return router_to_dict(router) if router else None


def create_router(db: Session, data, created_by=None) -> dict:
    if data.secret_value:
        save_router_secret_to_env(data.credential_reference, data.secret_value)
    router = RouterConnection(
        router_code=data.router_code,
        router_name=data.router_name,
        hostname=data.hostname,
        management_ip=data.management_ip,
        vendor=data.vendor,
        router_model=data.router_model,
        connection_method=data.connection_method,
        ssh_port=data.ssh_port,
        ssh_username=data.ssh_username,
        auth_method=data.auth_method,
        credential_reference=data.credential_reference,
        credential_storage_type=data.credential_storage_type,
        administrative_status=data.administrative_status,
        connection_status="unknown",
        created_by=created_by,
    )
    db.add(router)
    db.commit()
    db.refresh(router)
    create_audit_log(
        db,
        event_type="router_created",
        event_category="router_connection",
        event_status="success",
        event_summary=f"Router connection metadata created for {router.router_code}.",
        router_id=router.router_id,
        event_details={
            "router_code": router.router_code,
            "management_ip": str(router.management_ip),
            "connection_method": router.connection_method,
            "credential_reference_configured": bool(router.credential_reference),
        },
    )
    return router_to_dict(router)


def update_router(db: Session, router_id: str, data) -> dict:
    router = get_router(db, router_id)
    if not router:
        raise ValueError("Router not found.")
    if data.secret_value:
        save_router_secret_to_env(data.credential_reference, data.secret_value)
    for field, value in data.model_dump(exclude={"secret_value"}).items():
        setattr(router, field, value)
    db.commit()
    db.refresh(router)
    create_audit_log(
        db,
        event_type="router_updated",
        event_category="router_connection",
        event_status="success",
        event_summary=f"Router connection metadata updated for {router.router_code}.",
        router_id=router.router_id,
        event_details={
            "router_code": router.router_code,
            "management_ip": str(router.management_ip),
            "administrative_status": router.administrative_status,
            "secret_updated": bool(data.secret_value),
        },
    )
    return router_to_dict(router)


def test_router_connection(db: Session, router_id: str, secret_value: str | None = None) -> dict:
    router = get_router(db, router_id)
    if not router:
        raise ValueError("Router not found.")
    if not router.management_ip or not router.ssh_port or not router.ssh_username or not router.credential_reference:
        router.connection_status = "incomplete"
        router.last_connection_test = datetime.now(timezone.utc)
        db.commit()
        create_audit_log(
            db,
            event_type="router_connection_test",
            event_category="router_connection",
            event_status="failed",
            event_summary=f"Connection test could not start for {router.router_code}; SSH metadata is incomplete.",
            router_id=router.router_id,
            event_details={"connection_status": "incomplete"},
        )
        return {
            "router_id": str(router.router_id),
            "connection_status": "incomplete",
            "last_connection_test": router.last_connection_test.isoformat(),
            "message": "Connection cannot start because router SSH login data is incomplete.",
        }
    if secret_value:
        save_router_secret_to_env(router.credential_reference, secret_value)
    secret = secret_value or resolve_router_secret(router.credential_reference)
    if not secret:
        router.connection_status = "credential_missing"
        router.last_connection_test = datetime.now(timezone.utc)
        db.commit()
        create_audit_log(
            db,
            event_type="router_connection_test",
            event_category="router_connection",
            event_status="failed",
            event_summary=f"Connection test failed for {router.router_code}; router secret is missing.",
            router_id=router.router_id,
            event_details={"connection_status": "credential_missing"},
        )
        return {
            "router_id": str(router.router_id),
            "connection_status": "credential_missing",
            "last_connection_test": router.last_connection_test.isoformat(),
            "message": "Router secret is missing. Enter password in the router form or add it to backend .env using the credential reference.",
        }

    result = run_show_commands(
        hostname=str(router.management_ip),
        port=router.ssh_port,
        username=router.ssh_username,
        password=secret,
        commands=["show version"],
    )
    router.connection_status = "reachable" if result.ok else "unreachable"
    router.last_connection_test = datetime.now(timezone.utc)
    db.commit()
    create_audit_log(
        db,
        event_type="router_connection_test",
        event_category="router_connection",
        event_status="success" if result.ok else "failed",
        event_summary=(
            f"Connection test succeeded for {router.router_code}."
            if result.ok
            else f"Connection test failed for {router.router_code}."
        ),
        router_id=router.router_id,
        event_details={
            "connection_status": router.connection_status,
            "message": result.message,
        },
    )
    return {
        "router_id": str(router.router_id),
        "connection_status": router.connection_status,
        "last_connection_test": router.last_connection_test.isoformat(),
        "message": result.message,
    }
