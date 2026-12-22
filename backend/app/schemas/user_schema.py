from pydantic import BaseModel, EmailStr, Field


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: str | None = None
    role_code: str
    account_status: str = "active"
    privilege_level: int = Field(default=1, ge=1, le=3)


class UserPrivilegeUpdate(BaseModel):
    privilege_level: int = Field(ge=1, le=3)


class UserStatusUpdate(BaseModel):
    account_status: str
