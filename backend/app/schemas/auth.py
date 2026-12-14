"""Auth and user-profile schemas."""
import re

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

from app.schemas.common import UtcDatetime

HEX_COLOR = re.compile(r"^#[0-9a-fA-F]{6}$")


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class RegisterPayload(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    display_name: str = Field(min_length=1, max_length=80)
    full_name: str | None = Field(default=None, max_length=255)


class UserOut(BaseModel):
    """Public profile (what other members see)."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    display_name: str
    full_name: str | None
    title: str | None
    status_text: str | None
    avatar_color: str
    is_imported: bool
    created_at: UtcDatetime


class ProfileUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=80)
    full_name: str | None = Field(default=None, max_length=255)
    title: str | None = Field(default=None, max_length=120)
    status_text: str | None = Field(default=None, max_length=120)
    avatar_color: str | None = None

    @field_validator("avatar_color")
    @classmethod
    def _check_color(cls, v: str | None) -> str | None:
        if v is not None and not HEX_COLOR.match(v):
            raise ValueError("Couleur invalide (format attendu : #RRGGBB).")
        return v


class PasswordChange(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=128)
