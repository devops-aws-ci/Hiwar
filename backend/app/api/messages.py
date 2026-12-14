"""Message routes: edit/delete, threads, reactions."""
from fastapi import APIRouter, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.models import Message
from app.schemas.message import (
    MessageCreate,
    MessageOut,
    MessageUpdate,
    ReactionToggle,
    ThreadOut,
)
from app.services import events, message_service

router = APIRouter()


def _publish_parent(db: Session, parent_id: int | None) -> None:
    """Thread parent changed (reply_count / last_reply_at): notify viewers."""
    if parent_id is None:
        return
    parent = db.get(Message, parent_id)
    if parent is not None:
        events.message_event(db, "message.updated", message_service.serialize_one(db, parent))


@router.patch("/{message_id}", response_model=MessageOut)
def edit_message(
    db: DbSession, user: CurrentUser, message_id: int, payload: MessageUpdate
) -> MessageOut:
    message = message_service.edit_message(db, message_id, user, payload.content)
    out = message_service.serialize_one(db, message)
    events.message_event(db, "message.updated", out)
    return out


@router.delete("/{message_id}", response_model=MessageOut)
def delete_message(db: DbSession, user: CurrentUser, message_id: int) -> MessageOut:
    message = message_service.delete_message(db, message_id, user)
    out = message_service.serialize_one(db, message)
    events.message_event(db, "message.deleted", out)
    _publish_parent(db, message.parent_id)
    return out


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
    out = message_service.serialize_one(db, message)
    events.message_event(db, "message.created", out)
    _publish_parent(db, parent.id)
    return out


@router.post("/{message_id}/reactions", response_model=MessageOut)
def toggle_reaction(
    db: DbSession, user: CurrentUser, message_id: int, payload: ReactionToggle
) -> MessageOut:
    """Add the reaction, or remove it if the user already reacted with it."""
    message = message_service.toggle_reaction(db, message_id, user, payload.emoji)
    out = message_service.serialize_one(db, message)
    events.message_event(db, "reaction.updated", out)
    return out
