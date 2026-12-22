from sqlalchemy import Boolean, Column, DateTime, ForeignKey, SmallInteger, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, UUID

from ..database import Base


class UserSession(Base):
    __tablename__ = "user_sessions"
    token_digest = Column(String(64), primary_key=True)
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)


class ConfigurationRequest(Base):
    __tablename__ = "configuration_requests"
    request_id = Column(UUID(as_uuid=True), primary_key=True)
    requester_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False)
    router_id = Column(UUID(as_uuid=True), ForeignKey("router_connections.router_id"), nullable=False)
    original_request = Column(Text, nullable=False)
    configuration_domain = Column(String(80))
    risk_level = Column(String(8), nullable=False)
    validation_passed = Column(Boolean, nullable=False)
    configuration_hash = Column(String(64), nullable=False)
    snapshot = Column(JSONB, nullable=False)
    explanation = Column(Text)
    privilege_at_submission = Column(SmallInteger, nullable=False)
    approval_status = Column(String(24), nullable=False, default="draft")
    sending_status = Column(String(16), nullable=False, default="not_sent")
    verification_status = Column(String(32), nullable=False, default="not_started")
    authorized_at = Column(DateTime(timezone=True))
    authorization_fingerprint = Column(String(64))
    submitted_at = Column(DateTime(timezone=True))
    decided_at = Column(DateTime(timezone=True))
    sent_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class ConfigurationApprovalRequest(Base):
    __tablename__ = "configuration_approval_requests"
    request_id = Column(UUID(as_uuid=True), ForeignKey("configuration_requests.request_id"), primary_key=True)
    administrator_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"), nullable=False)
    configuration_hash = Column(String(64), nullable=False)
    engineer_comment = Column(Text)
    decision_comment = Column(Text)
    decided_by = Column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    requested_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
