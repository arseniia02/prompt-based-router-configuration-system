from sqlalchemy import Boolean, Column, DateTime, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from ..database import Base


class ConfigurationTemplate(Base):
    __tablename__ = "configuration_templates"

    template_id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    template_code = Column(String(120), unique=True, nullable=False)
    template_name = Column(String(255), nullable=False)
    vendor = Column(String(80), nullable=False)
    configuration_domain = Column(String(80), nullable=False)
    intent_type = Column(String(120), nullable=False)
    template_description = Column(Text)
    required_parameters = Column(JSONB, nullable=False, default=list)
    optional_parameters = Column(JSONB, nullable=False, default=list)
    template_content = Column(JSONB, nullable=False, default=list)
    repeatable_blocks = Column(JSONB, nullable=False, default=list)
    post_generation_checks = Column(JSONB, nullable=False, default=dict)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
