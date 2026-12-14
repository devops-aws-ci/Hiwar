"""Channel routes: details, settings, membership, read marker."""
from typing import Annotated

from fastapi import APIRouter, Query, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.auth import UserOut
from app.schemas.channel import ChannelArchive, ChannelMembersAdd, ChannelOut, ChannelUpdate
from app.schemas.message import MessageCreate, MessageOut, MessagePage
from app.services import channel_service, message_service

router = APIRouter()


@router.get("/{channel_id}", response_model=ChannelOut)
def get_channel(db: DbSession, user: CurrentUser, channel_id: int) -> ChannelOut:
    channel, _ = channel_service.get_readable(db, channel_id, user)
    return channel_service.serialize_one(db, channel, user)


@router.patch("/{channel_id}", response_model=ChannelOut)
def update_channel(
    db: DbSession, user: CurrentUser, channel_id: int, payload: ChannelUpdate
) -> ChannelOut:
    channel = channel_service.update_channel(db, channel_id, user, payload)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/archive", response_model=ChannelOut)
def archive_channel(
    db: DbSession, user: CurrentUser, channel_id: int, payload: ChannelArchive
) -> ChannelOut:
    channel = channel_service.set_archived(db, channel_id, user, payload.archived)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/join", response_model=ChannelOut)
def join_channel(db: DbSession, user: CurrentUser, channel_id: int) -> ChannelOut:
    channel = channel_service.join(db, channel_id, user)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_channel(db: DbSession, user: CurrentUser, channel_id: int) -> None:
    channel_service.leave(db, channel_id, user)


@router.get("/{channel_id}/members", response_model=list[UserOut])
def list_channel_members(db: DbSession, user: CurrentUser, channel_id: int) -> list[UserOut]:
    return channel_service.list_members(db, channel_id, user)


@router.post("/{channel_id}/members", response_model=ChannelOut)
def add_channel_members(
    db: DbSession, user: CurrentUser, channel_id: int, payload: ChannelMembersAdd
) -> ChannelOut:
    channel = channel_service.add_members(db, channel_id, user, payload.user_ids)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_channel_read(db: DbSession, user: CurrentUser, channel_id: int) -> None:
    channel_service.mark_read(db, channel_id, user)


# --- Messages ----------------------------------------------------------------


@router.get("/{channel_id}/messages", response_model=MessagePage)
def list_messages(
    db: DbSession,
    user: CurrentUser,
    channel_id: int,
    before: str | None = None,
    after: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> MessagePage:
    """Top-level messages in chronological order (latest page by default)."""
    return message_service.list_messages(db, channel_id, user, before, after, limit)


@router.post(
    "/{channel_id}/messages", response_model=MessageOut, status_code=status.HTTP_201_CREATED
)
def post_message(
    db: DbSession, user: CurrentUser, channel_id: int, payload: MessageCreate
) -> MessageOut:
    message = message_service.post_message(
        db, channel_id, user, payload.content, attachment_ids=payload.attachment_ids
    )
    return message_service.serialize_one(db, message)
