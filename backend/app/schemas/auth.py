"""Pydantic contracts for HPMO user sign-up, authentication, and sessions."""

from typing import Optional

from pydantic import BaseModel, Field, field_validator


def _validate_and_normalize_email(value: str) -> str:
    cleaned = value.strip().lower()
    if not cleaned or len(cleaned) > 254 or " " in cleaned or cleaned.count("@") != 1:
        raise ValueError("Please enter a valid email address.")
    local, domain = cleaned.split("@", 1)
    if not local or not domain or "." not in domain or domain.startswith(".") or domain.endswith("."):
        raise ValueError("Please enter a valid email address.")
    return cleaned


class SignUpRequest(BaseModel):
    """Payload for registering a new HPMO user account."""

    full_name: str = Field(..., min_length=2, max_length=100, description="User's full name")
    email: str = Field(..., max_length=254, description="Account email address")
    password: str = Field(..., min_length=8, max_length=128, description="Password (at least 8 characters)")
    organization: Optional[str] = Field(
        default=None,
        max_length=120,
        description="Optional HPC center, lab, or team name",
    )

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.strip().split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_and_normalize_email(value)

    @field_validator("organization")
    @classmethod
    def clean_organization(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class LoginRequest(BaseModel):
    """Payload for signing into an existing HPMO account."""

    email: str = Field(..., max_length=254, description="Registered email address")
    password: str = Field(..., min_length=1, max_length=128, description="Account password")

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        return _validate_and_normalize_email(value)


class UserProfile(BaseModel):
    """Public profile for an authenticated HPMO user."""

    user_id: str
    full_name: str
    email: str
    organization: Optional[str] = None
    created_at: str


class AuthResponse(BaseModel):
    """Authentication response containing session token and user profile."""

    access_token: str
    token_type: str = "bearer"
    user: UserProfile


class LogoutResponse(BaseModel):
    """Response confirming session termination."""

    status: str = "signed_out"
