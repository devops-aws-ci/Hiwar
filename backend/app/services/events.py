"""Domain events → realtime notifications (recipient resolution lives here)."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, ChannelKind, ChannelMember, WorkspaceMember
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
