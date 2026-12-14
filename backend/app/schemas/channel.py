"""Channel schemas."""
from pydantic import BaseModel, ConfigDict, Field

from app.models.enums import ChannelKind
from app.schemas.auth import UserOut
from app.schemas.common import UtcDatetime


class ChannelCreate(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    kind: ChannelKind = ChannelKind.public
    topic: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, max_length=1000)


class ChannelUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=80)
    topic: str | None = Field(default=None, max_length=250)
    description: str | None = Field(default=None, max_length=1000)


class ChannelArchive(BaseModel):
    archived: bool = True


class ChannelOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    name: str | None
    kind: ChannelKind
    topic: str | None
    description: str | None
    is_default: bool
    is_archived: bool
    created_at: UtcDatetime
    member_count: int = 0
    is_member: bool = False
    unread_count: int = 0
    mention_count: int = 0
    last_read_at: UtcDatetime | None = None
    # Participants of a direct conversation (empty for regular channels).
    dm_users: list[UserOut] = []


class ChannelMembersAdd(BaseModel):
    user_ids: list[int] = Field(min_length=1, max_length=100)


class DirectMessageOpen(BaseModel):
    """Other participants (the current user is added automatically)."""

    user_ids: list[int] = Field(min_length=1, max_length=7)
