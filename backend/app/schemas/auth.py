import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")

# Roles a person may pick when signing up. Child and admin accounts can never be self-created:
# children come through a guardian (Phase 10) and admins need MFA (not built yet).
SelfSignupRole = Literal["learner", "graduate", "guardian", "educator", "employer"]
Locale = Literal["en", "te", "hi"]


def _norm_email(v: str) -> str:
    v = v.strip().lower()
    if len(v) > 254 or not EMAIL_RE.match(v):
        raise ValueError("Enter a valid email address")
    return v


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")  # unknown fields (e.g. "role": "admin" on PATCH) are rejected


class RegisterRequest(Strict):
    email: str
    password: str = Field(min_length=10, max_length=128)
    display_name: str = Field(min_length=1, max_length=60)
    role: SelfSignupRole
    locale: Locale = "en"
    adult_confirmed: bool

    norm_email = field_validator("email")(_norm_email)

    @field_validator("display_name")
    @classmethod
    def check_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("adult_confirmed")
    @classmethod
    def check_adult(cls, v: bool) -> bool:
        if not v:
            raise ValueError("You must confirm you are 18 or older. Children's accounts are created by a guardian.")
        return v


class LoginRequest(Strict):
    email: str
    password: str = Field(min_length=1, max_length=128)

    norm_email = field_validator("email")(_norm_email)


class TokenRequest(Strict):
    token: str = Field(min_length=10, max_length=200)


class EmailRequest(Strict):
    email: str

    norm_email = field_validator("email")(_norm_email)


class PasswordResetConfirm(Strict):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=10, max_length=128)


class ProfileUpdate(Strict):
    display_name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    locale: Optional[Locale] = None


class DeleteAccountRequest(Strict):
    password: str = Field(min_length=1, max_length=128)


class UserPublic(BaseModel):
    id: str
    email: str
    display_name: str
    role: str
    role_verified: bool
    status: str
    locale: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    user: UserPublic


class Message(BaseModel):
    message: str


def to_public(user: dict) -> UserPublic:
    return UserPublic(id=user["_id"], email=user["email"], display_name=user.get("display_name", ""),
                      role=user["role"], role_verified=bool(user.get("role_verified")),
                      status=user["status"], locale=user.get("locale", "en"))
