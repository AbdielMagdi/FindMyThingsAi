"""Authentication and user profile schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserOut(BaseModel):
    model_config = ConfigDict(
        from_attributes=True,
        json_schema_extra={
            "example": {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "email": "alex@example.com",
                "full_name": "Alex Rivera",
                "avatar_url": None,
                "created_at": "2026-12-07T10:00:00Z",
                "updated_at": "2026-12-07T10:00:00Z",
            }
        },
    )

    id: str
    email: EmailStr
    full_name: str
    avatar_url: str | None = None
    created_at: datetime
    updated_at: datetime | None = None


class AuthTokens(BaseModel):
    access_token: str
    refresh_token: str | None = None
    token_type: Literal["bearer"] = "bearer"
    expires_in: int | None = None


class AuthResponse(BaseModel):
    user: UserOut
    tokens: AuthTokens


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "alex@example.com",
                "password": "StrongPassword123!",
                "full_name": "Alex Rivera",
            }
        }
    )

    email: EmailStr
    password: str = Field(..., min_length=8, max_length=128)
    full_name: str = Field(..., min_length=2, max_length=150)


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "alex@example.com",
                "password": "StrongPassword123!",
            }
        }
    )

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=150)
    avatar_url: str | None = Field(default=None, max_length=1024)


class LogoutResponse(BaseModel):
    message: str = "Signed out successfully."
