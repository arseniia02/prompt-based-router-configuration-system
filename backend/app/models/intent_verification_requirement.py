from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, BigInteger, func
from sqlalchemy.dialects.postgresql import JSONB
from ..database import Base


class IntentVerificationRequirement(Base):
    __tablename__ = "intent_verification_requirements"

    verification_id = Column(BigInteger, primary_key=True)
    intent_type = Column(String(120), nullable=False)
    configuration_domain = Column(String(80), nullable=False)
    template_code = Column(String(120), ForeignKey("configuration_templates.template_code"), nullable=False)
    required_state_sections = Column(JSONB, nullable=False, default=list)
    verification_command_codes = Column(JSONB, nullable=False, default=list)
    expected_values_source = Column(JSONB, nullable=False, default=dict)
    verification_logic_type = Column(String(160), nullable=False)
    success_condition = Column(Text, nullable=False)
    failure_condition = Column(Text, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
