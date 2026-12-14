"""Channels: creation, access control, membership, direct conversations."""
import logging
import re
import unicodedata
from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.models import (
    Channel,
    ChannelKind,
    ChannelMember,
    User,
    WorkspaceMember,
    WorkspaceRole,
)
from app.schemas.channel import ChannelCreate, ChannelOut, ChannelUpdate
from app.schemas.auth import UserOut
from app.services import workspace_service
from app.services.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError

logger = logging.getLogger(__name__)

MAX_GROUP_DM = 8


def normalize_name(raw: str) -> str:
    """Slack-like channel name: lowercase ASCII, `a-z0-9-_`, no leading '#'."""
    value = unicodedata.normalize("NFKD", raw.strip().lstrip("#"))
    value = value.encode("ascii", "ignore").decode().lower()
    value = re.sub(r"\s+", "-", value)
    value = re.sub(r"[^a-z0-9_-]", "", value)
    value = re.sub(r"-{2,}", "-", value).strip("-")
    if not value:
        raise ValidationError("Nom de canal invalide (lettres, chiffres, - et _).")
    return value[:80]


# --- Access ------------------------------------------------------------------


def get_membership(db: Session, channel_id: int, user_id: int) -> ChannelMember | None:
    return db.scalar(
        select(ChannelMember).where(
            ChannelMember.channel_id == channel_id, ChannelMember.user_id == user_id
        )
    )


def get_readable(db: Session, channel_id: int, user: User) -> tuple[Channel, ChannelMember | None]:
    """Channel the user may read: public in one of their workspaces, or joined.

    Returns the channel and the user's channel membership (None for a public
    channel they have not joined). Raises 404 otherwise (no existence leak).
    """
    channel = db.get(Channel, channel_id)
    if channel is None or not workspace_service.is_member(db, channel.workspace_id, user.id):
        raise NotFoundError("Canal introuvable.")
    membership = get_membership(db, channel.id, user.id)
    if membership is None and channel.kind != ChannelKind.public:
        raise NotFoundError("Canal introuvable.")
    return channel, membership


def get_writable(db: Session, channel_id: int, user: User) -> tuple[Channel, ChannelMember]:
    """Channel the user may post in: joined and not archived."""
    channel, membership = get_readable(db, channel_id, user)
    if membership is None:
        raise ForbiddenError("Rejoignez le canal pour y écrire.")
    if channel.is_archived:
        raise ForbiddenError("Ce canal est archivé : il est en lecture seule.")
    return channel, membership


# --- Serialization -----------------------------------------------------------


def _member_counts(db: Session, channel_ids: list[int]) -> dict[int, int]:
    if not channel_ids:
        return {}
    rows = db.execute(
        select(ChannelMember.channel_id, func.count())
        .where(ChannelMember.channel_id.in_(channel_ids))
        .group_by(ChannelMember.channel_id)
    ).all()
    return {cid: n for cid, n in rows}


def _dm_users(db: Session, channel_ids: list[int]) -> dict[int, list[User]]:
    if not channel_ids:
        return {}
    rows = db.execute(
        select(ChannelMember.channel_id, User)
        .join(User, User.id == ChannelMember.user_id)
        .where(ChannelMember.channel_id.in_(channel_ids))
        .order_by(User.display_name)
    ).all()
    result: dict[int, list[User]] = {}
    for cid, u in rows:
        result.setdefault(cid, []).append(u)
    return result


def unread_counts(db: Session, user_id: int, memberships: list[ChannelMember]) -> dict[int, int]:
    """Unread top-level messages per channel (see message_service)."""
    from app.services import message_service  # local import: avoids a cycle

    return message_service.unread_counts(db, user_id, memberships)


def mention_counts(db: Session, user_id: int, memberships: list[ChannelMember]) -> dict[int, int]:
    """Unread mentions of the user per channel (see message_service)."""
    from app.services import message_service  # local import: avoids a cycle

    return message_service.mention_counts(db, user_id, memberships)


def serialize(db: Session, channels: Iterable[Channel], user: User) -> list[ChannelOut]:
    """Build ChannelOut objects with counts, membership and DM participants."""
    channels = list(channels)
    ids = [c.id for c in channels]
    counts = _member_counts(db, ids)
    memberships = {
        m.channel_id: m
        for m in db.scalars(
            select(ChannelMember).where(
                ChannelMember.user_id == user.id, ChannelMember.channel_id.in_(ids)
            )
        ).all()
    } if ids else {}
    unread = unread_counts(db, user.id, list(memberships.values()))
    mentions = mention_counts(db, user.id, list(memberships.values()))
    dm_ids = [c.id for c in channels if c.is_conversation]
    dm_users = _dm_users(db, dm_ids)

    result = []
    for c in channels:
        membership = memberships.get(c.id)
        out = ChannelOut.model_validate(c)
        out.member_count = counts.get(c.id, 0)
        out.is_member = membership is not None
        out.last_read_at = membership.last_read_at if membership else None
        out.unread_count = unread.get(c.id, 0)
        out.mention_count = mentions.get(c.id, 0)
        out.dm_users = [UserOut.model_validate(u) for u in dm_users.get(c.id, [])]
        result.append(out)
    return result


def serialize_one(db: Session, channel: Channel, user: User) -> ChannelOut:
    return serialize(db, [channel], user)[0]


# --- Queries -----------------------------------------------------------------


def list_mine(db: Session, workspace_id: int, user: User) -> list[Channel]:
    """Channels and conversations the user belongs to (sidebar)."""
    return list(
        db.scalars(
            select(Channel)
            .join(ChannelMember, ChannelMember.channel_id == Channel.id)
            .where(Channel.workspace_id == workspace_id, ChannelMember.user_id == user.id)
            .order_by(Channel.name)
        ).all()
    )


def browse_public(db: Session, workspace_id: int, include_archived: bool = False) -> list[Channel]:
    query = select(Channel).where(
        Channel.workspace_id == workspace_id, Channel.kind == ChannelKind.public
    )
    if not include_archived:
        query = query.where(Channel.is_archived.is_(False))
    return list(db.scalars(query.order_by(Channel.name)).all())


def find_by_name(db: Session, workspace_id: int, name: str) -> Channel | None:
    return db.scalar(
        select(Channel).where(Channel.workspace_id == workspace_id, Channel.name == name)
    )


# --- Commands ----------------------------------------------------------------


def create_channel(
    db: Session, workspace_member: WorkspaceMember, payload: ChannelCreate
) -> Channel:
    if payload.kind not in (ChannelKind.public, ChannelKind.private):
        raise ValidationError("Utilisez les messages directs pour une conversation privée.")
    name = normalize_name(payload.name)
    if find_by_name(db, workspace_member.workspace_id, name) is not None:
        raise ConflictError(f"Le canal #{name} existe déjà.")
    channel = Channel(
        workspace_id=workspace_member.workspace_id,
        name=name,
        kind=payload.kind,
        topic=payload.topic,
        description=payload.description,
        created_by_id=workspace_member.user_id,
    )
    db.add(channel)
    db.flush()
    db.add(ChannelMember(channel_id=channel.id, user_id=workspace_member.user_id, last_read_at=utcnow()))
    db.commit()
    db.refresh(channel)
    logger.info("Channel %s #%s created", channel.id, channel.name)
    return channel


def _ensure_member(db: Session, channel: Channel, user_id: int) -> ChannelMember:
    membership = get_membership(db, channel.id, user_id)
    if membership is None:
        membership = ChannelMember(channel_id=channel.id, user_id=user_id, last_read_at=utcnow())
        db.add(membership)
        db.flush()
    return membership


def join(db: Session, channel_id: int, user: User) -> Channel:
    channel, membership = get_readable(db, channel_id, user)
    if membership is None:
        if channel.is_archived:
            raise ForbiddenError("Impossible de rejoindre un canal archivé.")
        _ensure_member(db, channel, user.id)
        db.commit()
    return channel


def leave(db: Session, channel_id: int, user: User) -> None:
    channel, membership = get_readable(db, channel_id, user)
    if membership is None:
        return
    if channel.is_default:
        raise ValidationError(f"Impossible de quitter #{channel.name}.")
    if channel.is_conversation:
        raise ValidationError("Impossible de quitter une conversation directe.")
    db.delete(membership)
    db.commit()


def add_members(db: Session, channel_id: int, user: User, user_ids: list[int]) -> Channel:
    channel, _membership = get_writable(db, channel_id, user)
    if channel.is_conversation:
        raise ValidationError("Ouvrez une nouvelle conversation pour ajouter des participants.")
    for uid in set(user_ids):
        if not workspace_service.is_member(db, channel.workspace_id, uid):
            raise ValidationError("Seuls les membres de l'espace peuvent être ajoutés.")
        _ensure_member(db, channel, uid)
    db.commit()
    return channel


def list_members(db: Session, channel_id: int, user: User) -> list[User]:
    channel, _ = get_readable(db, channel_id, user)
    return list(
        db.scalars(
            select(User)
            .join(ChannelMember, ChannelMember.user_id == User.id)
            .where(ChannelMember.channel_id == channel.id)
            .order_by(User.display_name)
        ).all()
    )


def update_channel(db: Session, channel_id: int, user: User, payload: ChannelUpdate) -> Channel:
    channel, _ = get_writable(db, channel_id, user)
    data = payload.model_dump(exclude_unset=True)
    if "name" in data and data["name"] is not None:
        if channel.is_conversation or channel.is_default:
            raise ValidationError("Ce canal ne peut pas être renommé.")
        name = normalize_name(data["name"])
        other = find_by_name(db, channel.workspace_id, name)
        if other is not None and other.id != channel.id:
            raise ConflictError(f"Le canal #{name} existe déjà.")
        channel.name = name
    if "topic" in data:
        channel.topic = data["topic"]
    if "description" in data:
        channel.description = data["description"]
    db.commit()
    db.refresh(channel)
    return channel


def set_archived(db: Session, channel_id: int, user: User, archived: bool) -> Channel:
    channel, _ = get_readable(db, channel_id, user)
    ws_member = workspace_service.get_membership(db, channel.workspace_id, user)
    is_admin = ws_member.role in (WorkspaceRole.owner, WorkspaceRole.admin)
    if not is_admin and channel.created_by_id != user.id:
        raise ForbiddenError("Seuls le créateur du canal et les administrateurs peuvent l'archiver.")
    if channel.is_default or channel.is_conversation:
        raise ValidationError("Ce canal ne peut pas être archivé.")
    channel.is_archived = archived
    db.commit()
    db.refresh(channel)
    return channel


def mark_read(db: Session, channel_id: int, user: User) -> ChannelMember:
    _channel, membership = get_readable(db, channel_id, user)
    if membership is None:
        raise ForbiddenError("Rejoignez le canal pour le marquer comme lu.")
    membership.last_read_at = utcnow()
    db.commit()
    return membership


def open_direct(db: Session, workspace_id: int, user: User, other_ids: list[int]) -> Channel:
    """Find or create the DM / group DM between `user` and `other_ids`."""
    workspace_service.get_membership(db, workspace_id, user)
    ids = sorted(set(other_ids) | {user.id})
    if len(ids) < 2:
        raise ValidationError("Choisissez au moins une autre personne.")
    if len(ids) > MAX_GROUP_DM:
        raise ValidationError(f"Une conversation de groupe compte au plus {MAX_GROUP_DM} personnes.")
    for uid in ids:
        if not workspace_service.is_member(db, workspace_id, uid):
            raise ValidationError("Tous les participants doivent être membres de l'espace.")
    return get_or_create_direct(db, workspace_id, ids, creator_id=user.id, commit=True)


def get_or_create_direct(
    db: Session, workspace_id: int, user_ids: list[int], creator_id: int | None, commit: bool
) -> Channel:
    """Shared by the API and the history importer (which passes commit=False)."""
    ids = sorted(set(user_ids))
    dm_key = "-".join(str(i) for i in ids)
    channel = db.scalar(
        select(Channel).where(Channel.workspace_id == workspace_id, Channel.dm_key == dm_key)
    )
    if channel is not None:
        return channel
    channel = Channel(
        workspace_id=workspace_id,
        name=None,
        kind=ChannelKind.dm if len(ids) == 2 else ChannelKind.group_dm,
        dm_key=dm_key,
        created_by_id=creator_id,
    )
    db.add(channel)
    db.flush()
    for uid in ids:
        db.add(ChannelMember(channel_id=channel.id, user_id=uid))
    if commit:
        db.commit()
        db.refresh(channel)
    else:
        db.flush()
    return channel
