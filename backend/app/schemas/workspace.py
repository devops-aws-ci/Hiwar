"""Workspace and membership schemas."""
from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.models.enums import WorkspaceRole
from app.schemas.auth import UserOut
from app.schemas.common import UtcDatetime


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    slug: str
    description: str | None
    created_at: UtcDatetime
    # Current user's role in this workspace.
    role: WorkspaceRole
    member_count: int
    # Only exposed to owners/admins (null for plain members).
    invite_code: str | None


class JoinWorkspacePayload(BaseModel):
    code: str = Field(min_length=4, max_length=32)


class MemberOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user: UserOut
    role: WorkspaceRole
    joined_at: UtcDatetime


class MemberAdd(BaseModel):
    email: EmailStr
    role: WorkspaceRole = WorkspaceRole.member


class MemberRoleUpdate(BaseModel):
    role: WorkspaceRole


class PresenceOut(BaseModel):
    online_user_ids: list[int]
