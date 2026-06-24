from pydantic import BaseModel, Field


class AuditLogOut(BaseModel):
    audit_log_id: str
    user_id: str | None = None
    router_id: str | None = None
    router_code: str | None = None
    event_type: str
    event_category: str | None = None
    event_status: str | None = None
    event_summary: str | None = None
    event_details: dict = Field(default_factory=dict)
    created_at: str | None = None

