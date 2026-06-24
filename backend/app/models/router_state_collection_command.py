from sqlalchemy import Boolean, Column, DateTime, String, Text, BigInteger, func
from sqlalchemy.dialects.postgresql import JSONB
from ..database import Base


class RouterStateCollectionCommand(Base):
    __tablename__ = "router_state_collection_commands"

    command_id = Column(BigInteger, primary_key=True)
    command_code = Column(String(120), unique=True, nullable=False)
    command_text = Column(Text, nullable=False)
    command_purpose = Column(Text)
    collection_phase = Column(String(40), nullable=False)
    configuration_domain = Column(String(80))
    intent_type = Column(String(120))
    output_section = Column(String(80), nullable=False)
    data_to_extract = Column(JSONB, nullable=False, default=list)
    is_general = Column(Boolean, nullable=False, default=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
