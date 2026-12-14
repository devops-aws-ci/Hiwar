"""Domain events → realtime notifications (recipient resolution lives here)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, ChannelKind, ChannelMember, User, WorkspaceMember
from app.schemas.message import MessageOut
from app.services.realtime import manager


def channel_audience(db: Session, channel: Channel) -> set[int]:
    """Public channels: whole workspace (anyone may read them). Others: members."""
    if channel.kind == ChannelKind.public:
        rows = db.scalars(
            select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == channel.workspace_id)
        )
    else:
        rows = db.scalars(select(ChannelMember.user_id).where(ChannelMember.channel_id == channel.id))
    return set(rows.all())


def workspace_audience(db: Session, workspace_id: int) -> set[int]:
    return set(
        db.scalars(
            select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == workspace_id)
        ).all()
    )


def message_event(db: Session, kind: str, message: MessageOut) -> None:
    """kind: message.created | message.updated | message.deleted | reaction.updated."""
    channel = db.get(Channel, message.channel_id)
    if channel is None:
        return
    manager.publish(
        channel_audience(db, channel),
        {
            "type": kind,
            "workspace_id": channel.workspace_id,
            "channel_id": channel.id,
            "message": message.model_dump(mode="json"),
        },
    )


def channel_changed(db: Session, channel: Channel, extra_user_ids: set[int] | None = None) -> None:
    """Sidebar refresh hint (created, renamed, archived, membership changed)."""
    audience = channel_audience(db, channel) | (extra_user_ids or set())
    manager.publish(
        audience,
        {"type": "channel.updated", "workspace_id": channel.workspace_id, "channel_id": channel.id},
    )


def workspace_changed(db: Session, workspace_id: int, extra_user_ids: set[int] | None = None) -> None:
    """Members / channels / import changed: clients reload workspace data."""
    manager.publish(
        workspace_audience(db, workspace_id) | (extra_user_ids or set()),
        {"type": "workspace.updated", "workspace_id": workspace_id},
    )


def channel_read(user_id: int, workspace_id: int, channel_id: int) -> None:
    """Sync the read marker across the user's own tabs/devices."""
    manager.publish(
        [user_id], {"type": "channel.read", "workspace_id": workspace_id, "channel_id": channel_id}
    )


def co_members(db: Session, user_id: int) -> set[int]:
    """Users sharing at least one workspace with `user_id` (presence audience)."""
    mine = select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user_id)
    rows = db.scalars(
        select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id.in_(mine)).distinct()
    ).all()
    return set(rows) - {user_id}


def presence_changed(db: Session, user_id: int, online: bool) -> None:
    """First socket opened / last socket closed: tell the user's co-members."""
    manager.publish(co_members(db, user_id), {"type": "presence.updated", "user_id": user_id, "online": online})


def typing(db: Session, user: User, channel_id: int, parent_id: int | None) -> None:
    """Ephemeral "is typing" signal; silently ignored when the user may not write."""
    from app.services import channel_service  # local import: avoids a cycle
    from app.services.errors import DomainError

    try:
        channel, _ = channel_service.get_writable(db, channel_id, user)
    except DomainError:
        return
    manager.publish(
        channel_audience(db, channel) - {user.id},
        {
            "type": "typing",
            "workspace_id": channel.workspace_id,
            "channel_id": channel.id,
            "parent_id": parent_id,
            "user": {"id": user.id, "display_name": user.display_name},
        },
    )
