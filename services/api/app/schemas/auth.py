from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field

class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=254, description="Email or username")
    password: str = Field(min_length=8, max_length=128)
    portal: str = Field(pattern="^(admin|student)$")
    device_id: str | None = Field(default=None, max_length=100)

class RefreshRequest(BaseModel):
    refresh_token: str | None = None

class LogoutRequest(BaseModel):
    refresh_token: str | None = None
    all_devices: bool = False

class PasswordResetRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=254)

class PasswordResetConfirm(BaseModel):
    token: str
    new_password: str = Field(min_length=12, max_length=128)
    password_confirmation: str

class PasswordChangeRequest(BaseModel):
    current_password: str
    new_password: str = Field(min_length=12, max_length=128)
    password_confirmation: str

class RoleResponse(BaseModel):
    code: str
    name: str
    model_config = ConfigDict(from_attributes=True)

class UserResponse(BaseModel):
    public_id: str
    email: EmailStr
    phone_number: str | None
    username: str
    first_name: str
    last_name: str
    status: str
    roles: list[RoleResponse]
    last_login_at: datetime | None
    force_password_change: bool
    model_config = ConfigDict(from_attributes=True)

class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserResponse

class RefreshResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
