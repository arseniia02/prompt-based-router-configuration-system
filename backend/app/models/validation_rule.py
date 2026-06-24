from sqlalchemy import Boolean, Column, DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from ..database import Base


class ValidationRule(Base):
    __tablename__ = "validation_rules"

    validation_rule_id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    rule_code = Column(String(100), unique=True, nullable=False)
    rule_name = Column(String(255), nullable=False)
    rule_description = Column(Text)
    validation_phase = Column(String(100))
    configuration_domain = Column(String(100))
    intent_type = Column(String(100))
    severity = Column(String(50))
    rule_logic_type = Column(String(100))
    required_state_sections = Column(JSONB, default=list)
    rule_parameters = Column(JSONB, default=dict)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
