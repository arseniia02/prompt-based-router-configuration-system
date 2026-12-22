import json
import logging
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException

from ..models.role import Role
from ..models.router_connection import RouterConnection
from ..models.router_network_state import RouterNetworkState
from .router_state_service import state_available
from ..models.user import User
from ..models.workflow import ConfigurationApprovalRequest, ConfigurationRequest
from ..utils.security import verify_password
from .audit_service import create_audit_log
from .auth_service import role_code
from .configuration_service import RouterEndpointChanged, check_router_endpoint, execute_authorized_snapshot
from .risk_service import RISK_ORDER

AUTH_WINDOW = timedelta(minutes=15)
logger = logging.getLogger(__name__)


def now():
    return datetime.now(timezone.utc)


def digest(snapshot):
    return sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()


def record(db, row, actor, event, category, status, summary, **details):
    create_audit_log(db, event_type=event, event_category=category, event_status=status,
                     event_summary=summary, user_id=actor.user_id, router_id=row.router_id,
                     request_id=row.request_id, event_details=details, commit=False)


def persist_generation(db, actor, original, result):
    snapshot = result.pop("_snapshot", None)
    if snapshot is None:
        return result
    read_only = snapshot.get("operation_type") == "current_state"
    domain = result.get("configuration_domain")
    assessment = result.get("risk_base_level")
    risk = "low" if read_only else assessment if assessment in RISK_ORDER else "critical"
    passed = read_only or snapshot.get("validation_passed") is True
    result["risk_base_level"] = risk
    row = ConfigurationRequest(
        request_id=UUID(result["generation_id"]), requester_id=actor.user_id, router_id=UUID(result["router_id"]),
        original_request=original, configuration_domain=domain, risk_level=risk, validation_passed=passed,
        configuration_hash=digest(snapshot), snapshot=snapshot, explanation=result.get("configuration_explanation"),
        privilege_at_submission=actor.privilege_level,
        approval_status="draft" if passed and risk != "critical" else "blocked",
    )
    db.add(row)
    db.flush()
    result["request_status"] = row.approval_status
    record(db, row, actor, "configuration_generated", "configuration", "success", "Configuration generated." if not read_only else "Read-only state request prepared.")
    if not read_only:
        record(db, row, actor, "configuration_validated", "validation", "success" if passed else "failed",
               "Configuration validation completed.", result=result["validation_result"])
        record(db, row, actor, "risk_assessed", "risk_assessment", "warning" if RISK_ORDER[risk] >= RISK_ORDER["high"] else "success",
               f"Configuration risk: {risk}.", domain=domain, risk_level=risk,
               policy_code=snapshot.get("policy_code"), configuration_hash=row.configuration_hash, pre_state_id=snapshot.get("pre_state_id"))
    db.commit()
    return result


def get_owned(db, request_id, actor, *, lock=False):
    query = db.query(ConfigurationRequest).filter_by(request_id=request_id, requester_id=actor.user_id)
    row = (query.with_for_update() if lock else query).one_or_none()
    if row is None:
        raise HTTPException(404, "Request not found.")
    return row


def administrator_query(db):
    return db.query(User).join(Role, User.role_id == Role.role_id).filter(
        Role.role_code == "ADMIN", User.account_status == "active")


def ensure_eligible(db, row):
    if (not row.validation_passed or row.risk_level not in RISK_ORDER or row.risk_level == "critical"
            or digest(row.snapshot) != row.configuration_hash):
        raise HTTPException(409, "This configuration cannot be sent. Review validation and risk or generate a new request.")
    if row.snapshot.get("operation_type") != "current_state":
        state_id = row.snapshot.get("pre_state_id")
        state = db.get(RouterNetworkState, state_id) if state_id else None
        if not state_available(state) or state.router_id != row.router_id or state.collection_phase != "pre_generation":
            raise HTTPException(409, "The saved router state is unavailable or incomplete. Generate a new request.")
    router = db.get(RouterConnection, row.router_id, populate_existing=True)
    if not router or router.administrative_status != "active":
        raise HTTPException(409, "Target router is no longer active.")
    try:
        check_router_endpoint(router, row.snapshot)
    except RouterEndpointChanged as exc:
        raise HTTPException(409, str(exc)) from exc


def locked_engineer(db, actor):
    actor = db.query(User).filter_by(user_id=actor.user_id).populate_existing().with_for_update().one()
    if actor.account_status != "active" or role_code(actor.role) != "NETWORK_ENGINEER":
        raise HTTPException(403, "Network engineer access is required.")
    return actor


def authorization_fingerprint(actor, session_digest):
    return digest([session_digest, actor.password_hash])


def authorize(db, actor, request_id, password, session_digest):
    actor = locked_engineer(db, actor)
    row = get_owned(db, request_id, actor, lock=True)
    if row.approval_status not in {"draft", "not_required", "requires_approval", "approved"} or row.sending_status != "not_sent":
        raise HTTPException(409, "This request cannot be authorized in its current state.")
    ensure_eligible(db, row)
    if not verify_password(password, actor.password_hash):
        record(db, row, actor, "deployment_authorization", "authorization", "failed", "Password confirmation failed.")
        db.commit()
        raise HTTPException(403, "Password confirmation failed.")
    row.authorized_at = now()
    row.authorization_fingerprint = authorization_fingerprint(actor, session_digest)
    if row.approval_status != "approved":
        row.approval_status = "not_required" if RISK_ORDER[row.risk_level] <= actor.privilege_level else "requires_approval"
    record(db, row, actor, "deployment_authorization", "authorization", "success", "Password confirmed.",
           approval_status=row.approval_status)
    state = row.approval_status
    db.commit()
    return {"authorization_status": state, "request_id": str(row.request_id)}


def require_fresh_authorization(row, actor, session_digest):
    if (not row.authorized_at or now() - row.authorized_at > AUTH_WINDOW
            or row.authorization_fingerprint != authorization_fingerprint(actor, session_digest)):
        raise HTTPException(409, "Confirm your password again before continuing.")


def request_approval(db, actor, request_id, administrator_id, comment, session_digest):
    actor = locked_engineer(db, actor)
    row = get_owned(db, request_id, actor, lock=True)
    if row.approval_status != "requires_approval" or row.sending_status != "not_sent":
        raise HTTPException(409, "This request is not ready to submit for approval.")
    require_fresh_authorization(row, actor, session_digest)
    ensure_eligible(db, row)
    administrator = administrator_query(db).filter(User.user_id == administrator_id).one_or_none()
    if administrator is None:
        raise HTTPException(400, "Select an active administrator.")
    row.approval_status = "pending"
    row.submitted_at = now()
    row.privilege_at_submission = actor.privilege_level
    db.add(ConfigurationApprovalRequest(request_id=row.request_id, administrator_id=administrator_id,
                                       configuration_hash=row.configuration_hash, engineer_comment=comment))
    record(db, row, actor, "approval_requested", "authorization", "pending", "Administrator approval requested.",
           administrator_id=str(administrator_id), configuration_hash=row.configuration_hash)
    db.commit()
    return serialize(db, row)


def decide(db, actor, request_id, decision, comment):
    row = db.query(ConfigurationRequest).filter_by(request_id=request_id).with_for_update().one_or_none()
    approval = db.get(ConfigurationApprovalRequest, request_id)
    if not row or not approval or approval.administrator_id != actor.user_id:
        raise HTTPException(404, "Request not found.")
    if row.approval_status != "pending" or row.sending_status != "not_sent":
        raise HTTPException(409, "This request already has a decision.")
    if decision == "approved":
        ensure_eligible(db, row)
        if approval.configuration_hash != row.configuration_hash:
            raise HTTPException(409, "The configuration no longer matches the submitted request.")
    row.approval_status = decision
    row.decided_at = now()
    row.authorized_at = None
    row.authorization_fingerprint = None
    approval.decided_by = actor.user_id
    approval.decision_comment = comment
    record(db, row, actor, "approval_decision", "authorization", "success" if decision == "approved" else "rejected",
           f"Administrator {decision} the request.", configuration_hash=row.configuration_hash)
    db.commit()
    return serialize(db, row)


def cancel(db, actor, request_id):
    row = get_owned(db, request_id, actor, lock=True)
    if row.approval_status not in {"requires_approval", "pending", "approved", "not_required"} or row.sending_status != "not_sent":
        raise HTTPException(409, "This request can no longer be canceled.")
    row.approval_status = "cancelled"
    row.decided_at = now()
    record(db, row, actor, "approval_cancelled", "authorization", "warning", "Requester canceled the request.")
    db.commit()
    return serialize(db, row)


def send(db, actor, request_id, session_digest):
    actor = locked_engineer(db, actor)
    row = get_owned(db, request_id, actor, lock=True)
    if row.sending_status != "not_sent" or row.approval_status not in {"not_required", "approved"}:
        raise HTTPException(409, "This request is not ready to send or has already been sent.")
    require_fresh_authorization(row, actor, session_digest)
    ensure_eligible(db, row)
    if row.approval_status == "approved":
        approval = db.get(ConfigurationApprovalRequest, request_id)
        if not approval or approval.configuration_hash != row.configuration_hash or approval.decided_by != approval.administrator_id:
            raise HTTPException(409, "The approval does not match the saved configuration.")
    elif RISK_ORDER[row.risk_level] > actor.privilege_level:
        raise HTTPException(409, "Your current privilege requires administrator approval. Reauthorize the request.")

    snapshot = row.snapshot
    actor_id = actor.user_id
    row.sending_status = "sending"
    row.sent_at = now()
    record(db, row, actor, "deployment_started", "deployment", "pending", "Authorized operation started.",
           configuration_hash=row.configuration_hash)
    db.commit()
    try:
        result = execute_authorized_snapshot(db, snapshot, user_id=actor_id, request_id=request_id)
    except RouterEndpointChanged as exc:
        row.sending_status = "failed"
        record(db, row, actor, "deployment_failed", "deployment", "failed", str(exc))
        db.commit()
        raise HTTPException(409, str(exc)) from exc
    except Exception:
        db.rollback()
        logger.exception("Could not confirm outcome for request %s", request_id)
        row.sending_status = "unknown"
        record(db, row, actor, "deployment_unknown", "deployment", "warning", "Outcome unknown. Verify router state before retrying.")
        db.commit()
        raise HTTPException(502, "The outcome is unknown. Check router state before trying again.")
    row.verification_status = result.get("verification_status") or "not_started"
    if result.get("deployment_status") == "failed":
        row.sending_status = "failed"
    elif snapshot.get("operation_type") == "current_state" or (
        result.get("deployment_status") == "successful" and row.verification_status == "passed"
    ):
        row.sending_status = "successful"
    else:
        row.sending_status = "unknown"
    if snapshot.get("operation_type") == "current_state":
        record(db, row, actor, "router_state_collected", "deployment", "success", "Read-only operation finished.")
    db.commit()
    return result


def serialize(db, row, *, details=True):
    router = db.get(RouterConnection, row.router_id)
    approval = db.get(ConfigurationApprovalRequest, row.request_id)
    output = {
        "request_id": str(row.request_id), "router_code": router.router_code if router else None,
        "risk_level": row.risk_level, "approval_status": row.approval_status, "sending_status": row.sending_status,
        "verification_status": row.verification_status, "submitted_at": row.submitted_at, "decided_at": row.decided_at,
        "sent_at": row.sent_at, "configuration_domain": row.configuration_domain, "router_id": str(row.router_id),
    }
    if details:
        requester = db.get(User, row.requester_id)
        reviewer = db.get(User, approval.administrator_id) if approval else None
        validation_result = row.snapshot.get("validation_result")
        if row.snapshot.get("operation_type") == "current_state":
            validation_result = "Authorization required"
        elif not validation_result:
            validation_result = "Passed" if row.validation_passed else "Failed"
        output.update(requester=requester.full_name or requester.username, privilege_at_submission=row.privilege_at_submission,
                      reviewed_by=reviewer.username if reviewer else None, original_request=row.original_request,
                      operation_type=row.snapshot.get("operation_type"),
                      validation_result=validation_result,
                      validation_explanation=row.snapshot.get("validation_explanation"),
                      risk_explanation=row.snapshot.get("risk_explanation"),
                      precheck_explanation=row.snapshot.get("precheck_explanation"),
                      generated_commands=row.snapshot.get("generated_commands", []), explanation=row.explanation,
                      comment=approval.engineer_comment if approval else None, decision_comment=approval.decision_comment if approval else None)
    return output


def visible_requests(db, actor):
    query = db.query(ConfigurationRequest)
    if role_code(actor.role) == "ADMIN":
        return query.join(ConfigurationApprovalRequest).filter(ConfigurationApprovalRequest.administrator_id == actor.user_id)
    return query.filter(ConfigurationRequest.requester_id == actor.user_id)
