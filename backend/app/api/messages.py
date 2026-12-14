"""Message routes: edit/delete, threads, reactions."""
from fastapi import APIRouter, status

from app.api.deps import CurrentUser, DbSession
from app.schemas.message import (
    MessageCreate,
    MessageOut,
    MessageUpdate,
    ReactionToggle,
    ThreadOut,
)
from app.services import message_service

router = APIRouter()


@router.patch("/{message_id}", response_model=MessageOut)
def edit_message(
    db: DbSession, user: CurrentUser, message_id: int, payload: MessageUpdate
) -> MessageOut:
    message = message_service.edit_message(db, message_id, user, payload.content)
    return message_service.serialize_one(db, message)


@router.delete("/{message_id}", response_model=MessageOut)
def delete_message(db: DbSession, user: CurrentUser, message_id: int) -> MessageOut:
    message = message_service.delete_message(db, message_id, user)
    return message_service.serialize_one(db, message)


@router.get("/{message_id}/thread", response_model=ThreadOut)
def get_thread(db: DbSession, user: CurrentUser, message_id: int) -> ThreadOut:
    parent, replies = message_service.list_replies(db, message_id, user)
    serialized = message_service.serialize(db, [parent, *replies])
    return ThreadOut(parent=serialized[0], replies=serialized[1:])


@router.post(
    "/{message_id}/replies", response_model=MessageOut, status_code=status.HTTP_201_CREATED
)
def reply(db: DbSession, user: CurrentUser, message_id: int, payload: MessageCreate) -> MessageOut:
    parent, _channel = message_service.get_readable_message(db, message_id, user)
    message = message_service.post_message(
        db, parent.channel_id, user, payload.content, parent_id=parent.id,
        attachment_ids=payload.attachment_ids,
    )
    return message_service.serialize_one(db, message)


@router.post("/{message_id}/reactions", response_model=MessageOut)
def toggle_reaction(
    db: DbSession, user: CurrentUser, message_id: int, payload: ReactionToggle
) -> MessageOut:
    """Add the reaction, or remove it if the user already reacted with it."""
    message = message_service.toggle_reaction(db, message_id, user, payload.emoji)
    return message_service.serialize_one(db, message)
