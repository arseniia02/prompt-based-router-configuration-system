from pydantic import BaseModel, EmailStr


class UserCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: str | None = None
    role_code: str
    account_status: str = "active"


class UserStatusUpdate(BaseModel):
    account_status: str


class PasswordResetRequest(BaseModel):
    temporary_password: str


class UserOut(BaseModel):
    user_id: str
    username: str
    email: str
    full_name: str | None
    role: str | None
    account_status: str

