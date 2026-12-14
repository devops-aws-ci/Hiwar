"""Channel pins (shared) and saved items (personal bookmarks)."""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import Channel, ChannelKind, ChannelMember, Message, SavedMessage, User
from app.schemas.message import SavedItemOut
from app.services import channel_service, message_service, workspace_service
from app.services.errors import ValidationError

MAX_PINS_PER_CHANNEL = 100


def set_pinned(db: Session, message_id: int, user: User, pinned: bool) -> Message:
    """Pin / unpin a message; any member allowed to write in the channel may do it."""
    message, channel = message_service.get_readable_message(db, message_id, user)
    channel_service.get_writable(db, channel.id, user)
    if message.deleted_at is not None:
        raise ValidationError("Ce message a été supprimé.")
    if pinned and message.pinned_at is None:
        count = db.scalar(
            select(func.count()).where(
                Message.channel_id == channel.id,
                Message.pinned_at.is_not(None),
                Message.deleted_at.is_(None),
            )
        )
        if (count or 0) >= MAX_PINS_PER_CHANNEL:
            raise ValidationError(f"Ce canal a déjà {MAX_PINS_PER_CHANNEL} messages épinglés.")
        message.pinned_at = utcnow()
        message.pinned_by_id = user.id
    elif not pinned:
        message.pinned_at = None
        message.pinned_by_id = None
    db.commit()
    db.refresh(message)
    return message


def list_pins_raw(db: Session, channel_id: int) -> list[Message]:
    return list(
        db.scalars(
            select(Message)
            .where(
                Message.channel_id == channel_id,
                Message.pinned_at.is_not(None),
                Message.deleted_at.is_(None),
            )
            .order_by(Message.pinned_at.desc(), Message.id.desc())
        ).all()
    )


def list_pins(db: Session, channel_id: int, user: User) -> list[Message]:
    """Pinned messages of a readable channel, most recently pinned first."""
    channel, _ = channel_service.get_readable(db, channel_id, user)
    return list_pins_raw(db, channel.id)


def set_saved(db: Session, message_id: int, user: User, saved: bool) -> None:
    """Add / remove a personal bookmark (idempotent)."""
    message, _ = message_service.get_readable_message(db, message_id, user)
    existing = db.scalar(
        select(SavedMessage).where(SavedMessage.user_id == user.id, SavedMessage.message_id == message.id)
    )
    if saved and existing is None:
        if message.deleted_at is not None:
            raise ValidationError("Ce message a été supprimé.")
        db.add(SavedMessage(user_id=user.id, message_id=message.id))
    elif not saved and existing is not None:
        db.delete(existing)
    db.commit()


def list_saved(db: Session, workspace_id: int, user: User) -> list[SavedItemOut]:
    """The user's bookmarks in one workspace, newest first.

    Messages the user can no longer read (left a private channel) or that
    were deleted are filtered out, not revealed.
    """
    workspace_service.get_membership(db, workspace_id, user)
    joined = select(ChannelMember.channel_id).where(ChannelMember.user_id == user.id)
    rows = db.execute(
        select(SavedMessage, Message, Channel)
        .join(Message, Message.id == SavedMessage.message_id)
        .join(Channel, Channel.id == Message.channel_id)
        .where(
            SavedMessage.user_id == user.id,
            Channel.workspace_id == workspace_id,
            Message.deleted_at.is_(None),
            (Channel.kind == ChannelKind.public) | Channel.id.in_(joined),
        )
        .order_by(SavedMessage.created_at.desc(), SavedMessage.id.desc())
    ).all()
    messages = message_service.serialize(db, [m for _, m, _ in rows])
    return [
        SavedItemOut(saved_at=saved.created_at, channel_name=channel.name, message=out)
        for (saved, _, channel), out in zip(rows, messages, strict=True)
    ]

