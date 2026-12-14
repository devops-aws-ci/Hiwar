"""Channel export in the native Hiwar JSON format (inverse of the importer).

The output re-imports losslessly with app/importers/hiwar_json.py: original
dates, edits, threads (nested `replies`), reactions, and mentions rewritten
from `<@id>` to `<@email>` so they resolve in any workspace.
"""
import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Channel, ChannelMember, Message, Reaction, User
from app.schemas.common import _serialize_utc
from app.services import channel_service

_MENTION = re.compile(r"<@(\d+)>")


def export_channel(db: Session, channel_id: int, user: User) -> dict[str, Any]:
    channel, _ = channel_service.get_readable(db, channel_id, user)
    messages = list(
        db.scalars(
            select(Message)
            .where(Message.channel_id == channel.id, Message.deleted_at.is_(None))
            .order_by(Message.created_at, Message.id)
        ).all()
    )
    member_ids = set(
        db.scalars(select(ChannelMember.user_id).where(ChannelMember.channel_id == channel.id)).all()
    )
    reactions: dict[int, dict[str, list[int]]] = {}
    if messages:
        for r in db.scalars(
            select(Reaction)
            .where(Reaction.message_id.in_([m.id for m in messages]))
            .order_by(Reaction.created_at, Reaction.id)
        ).all():
            reactions.setdefault(r.message_id, {}).setdefault(r.emoji, []).append(r.user_id)
    mentioned = {int(i) for m in messages for i in _MENTION.findall(m.content)}
    reactors = {uid for per in reactions.values() for ids in per.values() for uid in ids}
    user_ids = member_ids | {m.user_id for m in messages} | mentioned | reactors
    users = {u.id: u for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()}

    def email(uid: int) -> str:
        found = users.get(uid)
        return found.email if found else f"inconnu-{uid}@hiwar.invalid"

    def as_dict(m: Message) -> dict[str, Any]:
        item: dict[str, Any] = {
            "id": m.external_id or f"hiwar:{m.id}",
            "author": email(m.user_id),
            "author_name": users[m.user_id].display_name if m.user_id in users else None,
            "content": _MENTION.sub(lambda match: f"<@{email(int(match.group(1)))}>", m.content),
            "created_at": _serialize_utc(m.created_at),
            "updated_at": _serialize_utc(m.updated_at),
        }
        if m.edited_at:
            item["edited_at"] = _serialize_utc(m.edited_at)
        if m.pinned_at:
            item["pinned"] = True
        if m.id in reactions:
            item["reactions"] = [
                {"emoji": e, "users": [email(u) for u in ids]} for e, ids in reactions[m.id].items()
            ]
        return item

    top_level = [as_dict(m) for m in messages if m.parent_id is None]
    by_parent: dict[int, list[dict[str, Any]]] = {}
    for m in messages:
        if m.parent_id is not None:
            by_parent.setdefault(m.parent_id, []).append(as_dict(m))
    index = {m.id: i for i, m in enumerate([m for m in messages if m.parent_id is None])}
    for parent_id, replies in by_parent.items():
        if parent_id in index:
            top_level[index[parent_id]]["replies"] = replies

    exported: dict[str, Any] = {
        "kind": channel.kind.value,
        "members": sorted(email(uid) for uid in member_ids),
        "messages": top_level,
        "created_at": _serialize_utc(channel.created_at),
    }
    if not channel.is_conversation:
        exported.update(
            name=channel.name, topic=channel.topic, description=channel.description,
            is_archived=channel.is_archived,
        )
    return {
        "format": "hiwar_json",
        "version": 1,
        "users": [
            {"key": u.email, "email": u.email, "display_name": u.display_name, "full_name": u.full_name}
            for u in sorted(users.values(), key=lambda u: u.email)
        ],
        "channels": [exported],
    }


def export_filename(channel: Channel) -> str:
    return f"hiwar-{channel.name or f'conversation-{channel.id}'}.json"
