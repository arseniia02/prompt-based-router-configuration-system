from pydantic import BaseModel, Field


class RouterBase(BaseModel):
    router_code: str
    router_name: str
    hostname: str | None = None
    management_ip: str
    vendor: str
    router_model: str | None = None
    connection_method: str = "SSH"
    ssh_port: int = 22
    ssh_username: str | None = None
    auth_method: str = "password"
    credential_reference: str | None = None
    credential_storage_type: str = "environment_reference"
    administrative_status: str = "active"


class RouterCreate(RouterBase):
    secret_value: str | None = Field(default=None, description="Accepted by API but never stored in database.")


class RouterUpdate(RouterBase):
    secret_value: str | None = None


class RouterConnectionTestRequest(BaseModel):
    secret_value: str | None = None
