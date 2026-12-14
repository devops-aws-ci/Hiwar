"""Messages: posting, chronological paging, threads, edits, reactions, unread.

Chronology is always `(created_at, id)`: imported history gets fresh ids but
original dates, so `id` alone is NOT a time order. Cursors encode both.
"""
import base64
import logging
import re
from collections import defaultdict
from datetime import datetime

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import (
    Channel,
    ChannelMember,
    ImportBatch,
    Message,
    MessageSource,
    Reaction,
    User,
    WorkspaceRole,
)
from app.schemas.auth import UserOut
from app.schemas.message import MessageOut, MessagePage, ReactionSummary
from app.services import attachment_service, channel_service, workspace_service
from app.services.errors import ForbiddenError, NotFoundError, ValidationError

logger = logging.getLogger(__name__)

MENTION_RE = re.compile(r"<@(\d+)>")
DEFAULT_PAGE_SIZE = 50
MAX_PAGE_SIZE = 200


# --- Cursors -----------------------------------------------------------------


def encode_cursor(message: Message) -> str:
    raw = f"{message.created_at.isoformat()}|{message.id}"
    return base64.urlsafe_b64encode(raw.encode()).decode()


def decode_cursor(cursor: str) -> tuple[datetime, int]:
    try:
        raw = base64.urlsafe_b64decode(cursor.encode()).decode()
        stamp, msg_id = raw.rsplit("|", 1)
        return datetime.fromisoformat(stamp), int(msg_id)
    except (ValueError, UnicodeDecodeError) as exc:
        raise ValidationError("Curseur de pagination invalide.") from exc


def _before(cursor: tuple[datetime, int]):
    at, msg_id = cursor
    return or_(Message.created_at < at, and_(Message.created_at == at, Message.id < msg_id))


def _after(cursor: tuple[datetime, int]):
    at, msg_id = cursor
    return or_(Message.created_at > at, and_(Message.created_at == at, Message.id > msg_id))


# --- Serialization -----------------------------------------------------------


def extract_mentions(content: str) -> list[int]:
    seen: list[int] = []
    for match in MENTION_RE.finditer(content):
        uid = int(match.group(1))
        if uid not in seen:
            seen.append(uid)
    return seen


def serialize(db: Session, messages: list[Message]) -> list[MessageOut]:
    """Batch-serialize messages (authors, reactions, attachments, import info)."""
    if not messages:
        return []
    ids = [m.id for m in messages]

    reactions: dict[int, dict[str, list[int]]] = defaultdict(dict)
    for r in db.scalars(
        select(Reaction).where(Reaction.message_id.in_(ids)).order_by(Reaction.created_at, Reaction.id)
    ).all():
        reactions[r.message_id].setdefault(r.emoji, []).append(r.user_id)

    batch_ids = {m.import_batch_id for m in messages if m.import_batch_id}
    imported_at: dict[int, datetime] = {}
    if batch_ids:
        imported_at = {
            b.id: b.created_at
            for b in db.scalars(select(ImportBatch).where(ImportBatch.id.in_(batch_ids))).all()
        }

    attachments = attachment_service.for_messages(db, ids)

    result = []
    for m in messages:
        deleted = m.deleted_at is not None
        result.append(
            MessageOut(
                id=m.id,
                channel_id=m.channel_id,
                parent_id=m.parent_id,
                user=UserOut.model_validate(m.user),
                content="" if deleted else m.content,
                created_at=m.created_at,
                updated_at=m.updated_at,
                edited_at=m.edited_at,
                is_deleted=deleted,
                reply_count=m.reply_count,
                last_reply_at=m.last_reply_at,
                pinned_at=None if deleted else m.pinned_at,
                pinned_by_id=None if deleted else m.pinned_by_id,
                reactions=[]
                if deleted
                else [
                    ReactionSummary(emoji=e, count=len(u), user_ids=u)
                    for e, u in reactions.get(m.id, {}).items()
                ],
                attachments=[] if deleted else attachments.get(m.id, []),
                mentions=[] if deleted else extract_mentions(m.content),
                source=m.source,
                imported_at=imported_at.get(m.import_batch_id) if m.import_batch_id else None,
            )
        )
    return result


def serialize_one(db: Session, message: Message) -> MessageOut:
    return serialize(db, [message])[0]


# --- Reads -------------------------------------------------------------------


def list_messages(
    db: Session,
    channel_id: int,
    user: User,
    before: str | None = None,
    after: str | None = None,
    limit: int = DEFAULT_PAGE_SIZE,
) -> MessagePage:
    """Top-level messages, chronological. Default: the latest page."""
    channel, _ = channel_service.get_readable(db, channel_id, user)
    limit = max(1, min(limit, MAX_PAGE_SIZE))
    base = select(Message).where(Message.channel_id == channel.id, Message.parent_id.is_(None))

    if after:
        rows = list(
            db.scalars(
                base.where(_after(decode_cursor(after)))
                .order_by(Message.created_at, Message.id)
                .limit(limit + 1)
            ).all()
        )
        has_more_after = len(rows) > limit
        rows = rows[:limit]
        has_more_before = True
    else:
        query = base.where(_before(decode_cursor(before))) if before else base
        rows = list(
            db.scalars(
                query.order_by(Message.created_at.desc(), Message.id.desc()).limit(limit + 1)
            ).all()
        )
        has_more_before = len(rows) > limit
        rows = list(reversed(rows[:limit]))
        has_more_after = before is not None

    return MessagePage(
        items=serialize(db, rows),
        has_more_before=has_more_before,
        has_more_after=has_more_after,
        before_cursor=encode_cursor(rows[0]) if rows else None,
        after_cursor=encode_cursor(rows[-1]) if rows else None,
    )


def get_readable_message(db: Session, message_id: int, user: User) -> tuple[Message, Channel]:
    message = db.get(Message, message_id)
    if message is None:
        raise NotFoundError("Message introuvable.")
    channel, _ = channel_service.get_readable(db, message.channel_id, user)
    return message, channel


def list_replies(db: Session, message_id: int, user: User) -> tuple[Message, list[Message]]:
    parent, _ = get_readable_message(db, message_id, user)
    if parent.parent_id is not None:
        raise ValidationError("Ce message est déjà une réponse dans un fil.")
    replies = list(
        db.scalars(
            select(Message)
            .where(Message.parent_id == parent.id)
            .order_by(Message.created_at, Message.id)
        ).all()
    )
    return parent, replies


# --- Writes ------------------------------------------------------------------


def _check_mentions(db: Session, channel: Channel, content: str) -> None:
    """Reject `<@id>` tokens pointing outside the workspace (no id probing)."""
    for uid in extract_mentions(content):
        if not workspace_service.is_member(db, channel.workspace_id, uid):
            raise ValidationError("Mention d'un utilisateur inconnu dans cet espace.")


def post_message(
    db: Session,
    channel_id: int,
    user: User,
    content: str,
    parent_id: int | None = None,
    attachment_ids: list[int] | None = None,
) -> Message:
    channel, membership = channel_service.get_writable(db, channel_id, user)
    content = content.strip()
    attachment_ids = attachment_ids or []
    if not content and not attachment_ids:
        raise ValidationError("Le message est vide.")
    _check_mentions(db, channel, content)

    parent: Message | None = None
    if parent_id is not None:
        parent = db.get(Message, parent_id)
        if parent is None or parent.channel_id != channel.id:
            raise NotFoundError("Message parent introuvable.")
        if parent.parent_id is not None:
            raise ValidationError("Impossible de répondre à une réponse : répondez au fil.")
        if parent.deleted_at is not None and parent.reply_count == 0:
            raise ValidationError("Ce message a été supprimé.")

    now = utcnow()
    message = Message(
        channel_id=channel.id,
        user_id=user.id,
        parent_id=parent.id if parent else None,
        content=content,
        created_at=now,
        updated_at=now,
    )
    db.add(message)
    db.flush()
    if attachment_ids:
        attachment_service.link(db, attachment_ids, message, user)
    if parent is not None:
        parent.reply_count += 1
        parent.last_reply_at = now
    else:
        # The author has obviously read their own message.
        membership.last_read_at = now
    db.commit()
    db.refresh(message)
    return message


def edit_message(db: Session, message_id: int, user: User, content: str) -> Message:
    message, channel = get_readable_message(db, message_id, user)
    if message.user_id != user.id:
        raise ForbiddenError("Vous ne pouvez modifier que vos propres messages.")
    if message.deleted_at is not None:
        raise ValidationError("Ce message a été supprimé.")
    if channel.is_archived:
        raise ForbiddenError("Ce canal est archivé : il est en lecture seule.")
    _check_mentions(db, channel, content)
    now = utcnow()
    message.content = content.strip()
    message.edited_at = now
    message.updated_at = now
    db.commit()
    db.refresh(message)
    return message


def delete_message(db: Session, message_id: int, user: User) -> Message:
    """Soft delete (author, or workspace admin for moderation)."""
    message, channel = get_readable_message(db, message_id, user)
    if message.deleted_at is not None:
        return message
    if message.user_id != user.id:
        membership = workspace_service.get_membership(db, channel.workspace_id, user)
        if membership.role not in (WorkspaceRole.owner, WorkspaceRole.admin):
            raise ForbiddenError("Vous ne pouvez supprimer que vos propres messages.")
    now = utcnow()
    message.deleted_at = now
    message.updated_at = now
    message.pinned_at = None
    message.pinned_by_id = None
    for reaction in list(message.reactions):
        db.delete(reaction)
    if message.parent_id is not None:
        parent = db.get(Message, message.parent_id)
        if parent is not None and parent.reply_count > 0:
            parent.reply_count -= 1
    db.commit()
    db.refresh(message)
    return message


def toggle_reaction(db: Session, message_id: int, user: User, emoji: str) -> Message:
    message, channel = get_readable_message(db, message_id, user)
    if message.deleted_at is not None:
        raise ValidationError("Ce message a été supprimé.")
    if channel_service.get_membership(db, channel.id, user.id) is None:
        raise ForbiddenError("Rejoignez le canal pour réagir.")
    emoji = emoji.strip()
    existing = db.scalar(
        select(Reaction).where(
            Reaction.message_id == message.id,
            Reaction.user_id == user.id,
            Reaction.emoji == emoji,
        )
    )
    if existing is not None:
        db.delete(existing)
    else:
        db.add(Reaction(message_id=message.id, user_id=user.id, emoji=emoji))
    db.commit()
    db.refresh(message)
    return message


# --- Unread ------------------------------------------------------------------


def unread_counts(db: Session, user_id: int, memberships: list[ChannelMember]) -> dict[int, int]:
    """Unread top-level messages from others, per channel.

    Reference point = last_read_at, or joined_at if the channel was never
    opened. Purely timestamp-based (see ChannelMember.last_read_at).
    """
    if not memberships:
        return {}
    conditions = [
        and_(
            Message.channel_id == m.channel_id,
            Message.created_at > (m.last_read_at or m.joined_at),
        )
        for m in memberships
    ]
    rows = db.execute(
        select(Message.channel_id, func.count())
        .where(
            Message.parent_id.is_(None),
            Message.deleted_at.is_(None),
            Message.user_id != user_id,
            Message.source == MessageSource.native,
            or_(*conditions),
        )
        .group_by(Message.channel_id)
    ).all()
    return {cid: n for cid, n in rows}


def mention_counts(db: Session, user_id: int, memberships: list[ChannelMember]) -> dict[int, int]:
    """Unread messages (thread replies included) that mention the user, per channel.

    Same timestamp reference as unread_counts; matches the stored `<@id>`
    token (the trailing `>` prevents `<@1>` from matching `<@12>`).
    """
    if not memberships:
        return {}
    conditions = [
        and_(
            Message.channel_id == m.channel_id,
            Message.created_at > (m.last_read_at or m.joined_at),
        )
        for m in memberships
    ]
    rows = db.execute(
        select(Message.channel_id, func.count())
        .where(
            Message.deleted_at.is_(None),
            Message.user_id != user_id,
            Message.source == MessageSource.native,
            Message.content.contains(f"<@{user_id}>", autoescape=True),
            or_(*conditions),
        )
        .group_by(Message.channel_id)
    ).all()
    return {cid: n for cid, n in rows}
