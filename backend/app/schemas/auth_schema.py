from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    username_or_email: str
    password: str


class InitialAdminCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: str | None = None


class AuthUser(BaseModel):
    user_id: str
    username: str
    email: str
    full_name: str | None = None
    role: str
    account_status: str
    mfa_enabled: bool = False


class AuthResponse(BaseModel):
    user: AuthUser

