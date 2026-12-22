from sqlalchemy import Column, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from ..database import Base


class AuditLog(Base):
    __tablename__ = "audit_logs"

    audit_log_id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    user_id = Column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    router_id = Column(UUID(as_uuid=True), ForeignKey("router_connections.router_id"))
    request_id = Column(UUID(as_uuid=True), ForeignKey("configuration_requests.request_id"))
    event_type = Column(String(100), nullable=False)
    event_category = Column(String(100))
    event_status = Column(String(50))
    event_summary = Column(Text)
    event_details = Column(JSONB, default=dict)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
