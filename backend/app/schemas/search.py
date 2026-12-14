"""Search schemas."""
from pydantic import BaseModel

from app.models.enums import ChannelKind
from app.schemas.message import MessageOut


class SearchHit(BaseModel):
    message: MessageOut
    channel_id: int
    channel_name: str | None
    channel_kind: ChannelKind


class SearchResult(BaseModel):
    total: int
    items: list[SearchHit]
