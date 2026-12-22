from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    username_or_email: str
    password: str


class InitialAdminCreate(BaseModel):
    username: str
    email: EmailStr
    password: str
    full_name: str | None = None
