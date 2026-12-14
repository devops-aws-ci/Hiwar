"""Channel routes: details, settings, membership, read marker."""
from typing import Annotated

from fastapi import APIRouter, Query, status
from fastapi.responses import JSONResponse

from app.api.deps import CurrentUser, DbSession
from app.models import Channel
from app.schemas.auth import UserOut
from app.schemas.channel import ChannelArchive, ChannelMembersAdd, ChannelOut, ChannelUpdate
from app.schemas.message import MessageCreate, MessageOut, MessagePage
from app.services import bookmark_service, channel_service, events, export_service, message_service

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
    events.channel_changed(db, channel)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/archive", response_model=ChannelOut)
def archive_channel(
    db: DbSession, user: CurrentUser, channel_id: int, payload: ChannelArchive
) -> ChannelOut:
    channel = channel_service.set_archived(db, channel_id, user, payload.archived)
    events.channel_changed(db, channel)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/join", response_model=ChannelOut)
def join_channel(db: DbSession, user: CurrentUser, channel_id: int) -> ChannelOut:
    channel = channel_service.join(db, channel_id, user)
    events.channel_changed(db, channel, {user.id})
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/leave", status_code=status.HTTP_204_NO_CONTENT)
def leave_channel(db: DbSession, user: CurrentUser, channel_id: int) -> None:
    channel_service.leave(db, channel_id, user)
    channel = db.get(Channel, channel_id)
    if channel is not None:
        events.channel_changed(db, channel, {user.id})


@router.get("/{channel_id}/members", response_model=list[UserOut])
def list_channel_members(db: DbSession, user: CurrentUser, channel_id: int) -> list[UserOut]:
    return channel_service.list_members(db, channel_id, user)


@router.post("/{channel_id}/members", response_model=ChannelOut)
def add_channel_members(
    db: DbSession, user: CurrentUser, channel_id: int, payload: ChannelMembersAdd
) -> ChannelOut:
    channel = channel_service.add_members(db, channel_id, user, payload.user_ids)
    events.channel_changed(db, channel)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{channel_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def mark_channel_read(db: DbSession, user: CurrentUser, channel_id: int) -> None:
    membership = channel_service.mark_read(db, channel_id, user)
    channel, _ = channel_service.get_readable(db, membership.channel_id, user)
    events.channel_read(user.id, channel.workspace_id, channel.id)


@router.get("/{channel_id}/pins", response_model=list[MessageOut])
def list_pins(db: DbSession, user: CurrentUser, channel_id: int) -> list[MessageOut]:
    """Pinned messages, most recently pinned first."""
    return message_service.serialize(db, bookmark_service.list_pins(db, channel_id, user))


@router.get("/{channel_id}/export")
def export_channel(db: DbSession, user: CurrentUser, channel_id: int) -> JSONResponse:
    """Download the channel history as native Hiwar JSON (re-importable as-is)."""
    data = export_service.export_channel(db, channel_id, user)
    channel = db.get(Channel, channel_id)
    filename = export_service.export_filename(channel) if channel else "hiwar-export.json"
    return JSONResponse(
        content=data, headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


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
    out = message_service.serialize_one(db, message)
    events.message_event(db, "message.created", out)
    return out
