from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..database import get_db
from ..models.audit_log import AuditLog
from ..models.user import User
from ..models.workflow import ConfigurationRequest
from ..services import request_service as workflow
from .dependencies import current_session, current_user, require_admin, require_engineer

router = APIRouter(prefix="/requests", tags=["requests"])
ApprovalStatus = Literal["pending", "approved", "rejected", "cancelled"]


class ApprovalInput(BaseModel):
    administrator_id: UUID
    comment: str | None = Field(default=None, max_length=2000)


class DecisionInput(BaseModel):
    decision: Literal["approved", "rejected"]
    comment: str | None = Field(default=None, max_length=2000)


@router.get("")
def list_requests(status: ApprovalStatus | None = None, ready: bool = False, offset: int = Query(0, ge=0),
                  db: Session = Depends(get_db), actor=Depends(current_user)):
    rows = workflow.visible_requests(db, actor)
    if ready:
        rows = rows.filter(ConfigurationRequest.approval_status.in_(("approved", "not_required")),
                           ConfigurationRequest.sending_status == "not_sent")
    elif status:
        rows = rows.filter(ConfigurationRequest.approval_status == status, ConfigurationRequest.submitted_at.is_not(None))
    else:
        rows = rows.filter(ConfigurationRequest.submitted_at.is_not(None))
    return [workflow.serialize(db, row, details=False)
            for row in rows.order_by(ConfigurationRequest.created_at.desc(), ConfigurationRequest.request_id).offset(offset).limit(100)]


@router.get("/administrators")
def administrators(db: Session = Depends(get_db), actor=Depends(require_engineer)):
    return [{"user_id": str(user.user_id), "username": user.username}
            for user in workflow.administrator_query(db).order_by(User.username).all()]


@router.get("/{request_id}")
def request_details(request_id: UUID, db: Session = Depends(get_db), actor=Depends(current_user)):
    row = workflow.visible_requests(db, actor).filter(ConfigurationRequest.request_id == request_id).one_or_none()
    if row is None:
        raise HTTPException(404, "Request not found.")
    result = workflow.serialize(db, row)
    events = (db.query(AuditLog).filter_by(request_id=request_id)
              .order_by(AuditLog.created_at.desc(), AuditLog.audit_log_id.desc()).limit(100))
    result["events"] = [{"event_type": event.event_type, "status": event.event_status,
                         "summary": event.event_summary, "created_at": event.created_at} for event in events]
    return result


@router.post("/{request_id}/approval")
def approval(request_id: UUID, data: ApprovalInput, db: Session = Depends(get_db),
             actor=Depends(require_engineer), session=Depends(current_session)):
    return workflow.request_approval(db, actor, request_id, data.administrator_id, data.comment, session.token_digest)


@router.post("/{request_id}/decision")
def decision(request_id: UUID, data: DecisionInput, db: Session = Depends(get_db), actor=Depends(require_admin)):
    return workflow.decide(db, actor, request_id, data.decision, data.comment)


@router.post("/{request_id}/cancel")
def cancel(request_id: UUID, db: Session = Depends(get_db), actor=Depends(require_engineer)):
    return workflow.cancel(db, actor, request_id)


@router.post("/{request_id}/send")
def send(request_id: UUID, db: Session = Depends(get_db), actor=Depends(require_engineer), session=Depends(current_session)):
    return workflow.send(db, actor, request_id, session.token_digest)
