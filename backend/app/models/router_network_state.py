from sqlalchemy import Boolean, Column, DateTime, ForeignKey, String, Text, BigInteger, func
from sqlalchemy.dialects.postgresql import JSONB, UUID
from ..database import Base


class RouterNetworkState(Base):
    __tablename__ = "router_network_states"

    state_id = Column(BigInteger, primary_key=True)
    router_id = Column(UUID(as_uuid=True), ForeignKey("router_connections.router_id"), nullable=False)
    collection_phase = Column(String(40), nullable=False)
    related_intent_type = Column(String(120))
    related_policy_code = Column(String(120), ForeignKey("network_policies.policy_code"))
    related_template_code = Column(String(120), ForeignKey("configuration_templates.template_code"))
    related_deployment_id = Column(UUID(as_uuid=True))
    collection_status = Column(String(30), nullable=False)
    router_reachable = Column(Boolean, nullable=False, default=False)
    router_status = Column(String(80))
    raw_command_outputs = Column(JSONB, nullable=False, default=dict)
    raw_running_config = Column(Text)
    raw_config_json = Column(JSONB, nullable=False, default=dict)
    interfaces_data = Column(JSONB, nullable=False, default=dict)
    routing_data = Column(JSONB, nullable=False, default=dict)
    vlans_data = Column(JSONB, nullable=False, default=dict)
    access_control_data = Column(JSONB, nullable=False, default=dict)
    nat_data = Column(JSONB, nullable=False, default=dict)
    services_data = Column(JSONB, nullable=False, default=dict)
    management_access_data = Column(JSONB, nullable=False, default=dict)
    system_info = Column(JSONB, nullable=False, default=dict)
    parsed_network_objects = Column(JSONB, nullable=False, default=dict)
    verification_focus = Column(JSONB, nullable=False, default=dict)
    state_summary = Column(Text)
    ai_extraction_status = Column(String(40))
    ai_extraction_notes = Column(Text)
    collected_at = Column(DateTime(timezone=True), server_default=func.now())
