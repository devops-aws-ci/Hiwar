"""Message, thread and reaction schemas."""
from pydantic import BaseModel, Field

from app.models.enums import MessageSource
from app.schemas.auth import UserOut
from app.schemas.common import UtcDatetime

MAX_MESSAGE_LENGTH = 40000


class MessageCreate(BaseModel):
    content: str = Field(default="", max_length=MAX_MESSAGE_LENGTH)
    # Uploaded attachments to link to the message (backlog E11).
    attachment_ids: list[int] = Field(default_factory=list, max_length=10)


class MessageUpdate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_LENGTH)


class ReactionToggle(BaseModel):
    emoji: str = Field(min_length=1, max_length=64)


class ReactionSummary(BaseModel):
    emoji: str
    count: int
    user_ids: list[int]


class AttachmentOut(BaseModel):
    id: int
    filename: str
    content_type: str
    size: int
    url: str
    is_image: bool


class MessageOut(BaseModel):
    id: int
    channel_id: int
    parent_id: int | None
    user: UserOut
    content: str
    created_at: UtcDatetime
    updated_at: UtcDatetime
    edited_at: UtcDatetime | None
    is_deleted: bool
    reply_count: int
    last_reply_at: UtcDatetime | None
    pinned_at: UtcDatetime | None = None
    pinned_by_id: int | None = None
    reactions: list[ReactionSummary] = []
    attachments: list[AttachmentOut] = []
    # User ids referenced by `<@id>` tokens in the content.
    mentions: list[int] = []
    source: MessageSource
    # Date the message was imported (null for native messages): the UI shows
    # both the original date (created_at) and this one.
    imported_at: UtcDatetime | None = None


class MessagePage(BaseModel):
    """Chronological page (oldest → newest) + cursors for keyset paging."""

    items: list[MessageOut]
    has_more_before: bool
    has_more_after: bool
    # Opaque cursors: pass as `before` / `after` to fetch the next page.
    before_cursor: str | None
    after_cursor: str | None


class ThreadOut(BaseModel):
    parent: MessageOut
    replies: list[MessageOut]


class SavedItemOut(BaseModel):
    """A bookmarked message with where it lives and when it was saved."""

    saved_at: UtcDatetime
    channel_name: str | None
    message: MessageOut
