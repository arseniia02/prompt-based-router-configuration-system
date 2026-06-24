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


class RouterOut(RouterBase):
    router_id: str
    connection_status: str | None = "unknown"
    last_connection_test: str | None = None


class RouterConnectionTestOut(BaseModel):
    router_id: str
    connection_status: str
    message: str


class RouterConnectionTestRequest(BaseModel):
    secret_value: str | None = None


class BaselineCollectionOut(BaseModel):
    state_id: int | None = None
    collection_status: str
    message: str
