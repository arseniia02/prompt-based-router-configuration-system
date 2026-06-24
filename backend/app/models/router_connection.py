from sqlalchemy import Column, DateTime, ForeignKey, Integer, String, func, text
from sqlalchemy.dialects.postgresql import INET, UUID
from ..database import Base


class RouterConnection(Base):
    __tablename__ = "router_connections"

    router_id = Column(UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()"))
    router_code = Column(String(100), unique=True, nullable=False)
    router_name = Column(String(255), nullable=False)
    hostname = Column(String(255))
    management_ip = Column(INET, nullable=False)
    vendor = Column(String(100), nullable=False)
    router_model = Column(String(100))
    connection_method = Column(String(50), default="SSH")
    ssh_port = Column(Integer, default=22)
    ssh_username = Column(String(100))
    auth_method = Column(String(50), default="password")
    credential_reference = Column(String(255))
    credential_storage_type = Column(String(50), default="environment_reference")
    administrative_status = Column(String(50), default="active")
    connection_status = Column(String(50), default="unknown")
    last_connection_test = Column(DateTime(timezone=True))
    created_by = Column(UUID(as_uuid=True), ForeignKey("users.user_id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), server_default=func.now())
