"""Authentication and workspace schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)
    workspace_name: Optional[str] = Field(default=None, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=16)


class LogoutRequest(BaseModel):
    refresh_token: Optional[str] = None


class PasswordResetRequest(BaseModel):
    email: EmailStr


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=16)
    new_password: str = Field(min_length=8, max_length=128)


class DeleteAccountRequest(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirmation: str = Field(pattern="^DELETE$")


class WorkspaceOut(BaseModel):
    id: str
    name: str
    slug: str
    plan_tier: str
    monthly_minutes_limit: int
    storage_limit_mb: int

    model_config = {"from_attributes": True}


class UserOut(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    role: str
    auth_provider: str = "email"
    avatar_url: Optional[str] = None
    is_active: bool
    email_verified: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserOut
    workspace: WorkspaceOut


class MeResponse(BaseModel):
    user: UserOut
    workspace: WorkspaceOut


class AuthOAuthProviderOut(BaseModel):
    provider: str
    display_name: str
    configured: bool
    missing_env_keys: List[str]
    callback_path: str
    backend_callback_hint: str
    setup_url: str
    documentation_notes: str


class AuthOAuthAuthorizeRequest(BaseModel):
    redirect_uri: Optional[str] = None


class AuthOAuthAuthorizeResponse(BaseModel):
    provider: str
    state: str
    authorization_url: str


class AuthOAuthCallbackRequest(BaseModel):
    code: str = Field(min_length=1, max_length=2048)
    state: str = Field(min_length=8, max_length=256)
