from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from ..database import Base


class NetworkPolicy(Base):
    __tablename__ = "network_policies"

    policy_id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    policy_code = Column(String(120), unique=True, nullable=False)
    policy_name = Column(String(255), nullable=False)
    configuration_domain = Column(String(80), nullable=False)
    intent_type = Column(String(120), nullable=False)
    policy_description = Column(Text)
    required_intent_fields = Column(JSONB, nullable=False, default=list)
    optional_intent_fields = Column(JSONB, nullable=False, default=list)
    state_sections_needed = Column(JSONB, nullable=False, default=list)
    precheck_command_codes = Column(JSONB, nullable=False, default=list)
    precheck_extract_targets = Column(JSONB, nullable=False, default=dict)
    validation_rule_codes = Column(JSONB, nullable=False, default=list)
    conflict_check_type = Column(String(160))
    recommended_template_code = Column(String(120), ForeignKey("configuration_templates.template_code"), nullable=False)
    risk_base_level = Column(String(20), nullable=False, default="low")
    risk_factors = Column(JSONB, nullable=False, default=dict)
    clarification_strategy = Column(JSONB, nullable=False, default=dict)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
