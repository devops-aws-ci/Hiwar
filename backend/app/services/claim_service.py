"""Claiming imported authors (backlog E1-6).

Imported history is attributed to placeholder users without a password.
A workspace admin generates a signed claim link for one of them (no SMTP
in this deployment: the admin sends the link, like the invite code). The
person who opens it either:
- creates their account from it (the placeholder becomes their account,
  see user_service.register), or
- already has an account and merges the placeholder into it (`merge`).

The link is single-use in practice: once claimed, the target is no longer
an imported user and the token is refused.
"""
import logging

from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.orm import Session

from app.core.security import create_purpose_token, decode_purpose_token
from app.models import (
    Attachment,
    Channel,
    ChannelMember,
    Message,
    Reaction,
    SavedMessage,
    User,
    Workspace,
    WorkspaceMember,
)
from app.schemas.auth import ClaimLinkOut, ClaimPreview, ImportedAuthorOut, UserOut
from app.services import workspace_service
from app.services.errors import NotFoundError, ValidationError

logger = logging.getLogger(__name__)

PURPOSE = "claim"
LINK_VALIDITY_MINUTES = 14 * 24 * 60


def _message_counts(db: Session, user_ids: list[int], workspace_id: int | None = None) -> dict[int, int]:
    if not user_ids:
        return {}
    query = (
        select(Message.user_id, func.count())
        .join(Channel, Channel.id == Message.channel_id)
        .where(Message.user_id.in_(user_ids), Message.deleted_at.is_(None))
        .group_by(Message.user_id)
    )
    if workspace_id is not None:
        query = query.where(Channel.workspace_id == workspace_id)
    return {uid: n for uid, n in db.execute(query).all()}


def _workspace_ids(db: Session, user_id: int) -> set[int]:
    """Workspaces where the user is a member or authored messages."""
    members = db.scalars(select(WorkspaceMember.workspace_id).where(WorkspaceMember.user_id == user_id))
    authored = db.scalars(
        select(Channel.workspace_id)
        .join(Message, Message.channel_id == Channel.id)
        .where(Message.user_id == user_id)
        .distinct()
    )
    return set(members.all()) | set(authored.all())


def list_imported_authors(db: Session, membership: WorkspaceMember) -> list[ImportedAuthorOut]:
    """Imported (unclaimed) users of the workspace, most prolific first."""
    workspace_service.require_admin(membership)
    wid = membership.workspace_id
    authored = (
        select(Message.user_id)
        .join(Channel, Channel.id == Message.channel_id)
        .where(Channel.workspace_id == wid)
    )
    members = select(WorkspaceMember.user_id).where(WorkspaceMember.workspace_id == wid)
    users = list(
        db.scalars(
            select(User).where(User.is_imported.is_(True), or_(User.id.in_(authored), User.id.in_(members)))
        ).all()
    )
    counts = _message_counts(db, [u.id for u in users], wid)
    result = [ImportedAuthorOut(user=UserOut.model_validate(u), message_count=counts.get(u.id, 0)) for u in users]
    return sorted(result, key=lambda a: (-a.message_count, a.user.display_name.lower()))


def create_link(db: Session, membership: WorkspaceMember, user_id: int) -> ClaimLinkOut:
    workspace_service.require_admin(membership)
    authors = {a.user.id for a in list_imported_authors(db, membership)}
    if user_id not in authors:
        raise NotFoundError("Auteur importé introuvable dans cet espace.")
    token, expires = create_purpose_token(str(user_id), PURPOSE, LINK_VALIDITY_MINUTES)
    logger.info("Claim link created for imported user %s by user %s", user_id, membership.user_id)
    return ClaimLinkOut(token=token, expires_at=expires.replace(tzinfo=None))


def resolve(db: Session, token: str) -> User:
    """Imported user targeted by a valid claim token."""
    sub = decode_purpose_token(token, PURPOSE)
    user = db.get(User, int(sub)) if sub and sub.isdigit() else None
    if user is None or not user.is_imported:
        raise ValidationError("Lien de réclamation invalide, expiré ou déjà utilisé.")
    return user


def preview(db: Session, token: str) -> ClaimPreview:
    user = resolve(db, token)
    names = db.scalars(select(Workspace.name).where(Workspace.id.in_(_workspace_ids(db, user.id)))).all()
    return ClaimPreview(
        display_name=user.display_name,
        full_name=user.full_name,
        message_count=_message_counts(db, [user.id]).get(user.id, 0),
        workspaces=sorted(names),
    )


def merge(db: Session, target: User, token: str) -> set[int]:
    """Move an imported author's whole history onto `target`, then delete it.

    Returns the affected workspace ids (callers notify their members).
    """
    source = resolve(db, token)
    if source.id == target.id:
        raise ValidationError("Ce compte est déjà le vôtre.")
    sid, tid = source.id, target.id
    workspaces = _workspace_ids(db, sid)

    # Memberships: keep the target's own rows, hand over the others.
    for model, key in ((WorkspaceMember, WorkspaceMember.workspace_id), (ChannelMember, ChannelMember.channel_id)):
        mine = select(key).where(model.user_id == tid)
        db.execute(delete(model).where(model.user_id == sid, key.in_(mine)))
        db.execute(update(model).where(model.user_id == sid).values(user_id=tid))
    for wid in workspaces:
        workspace = db.get(Workspace, wid)
        if workspace is not None:
            workspace_service.add_member(db, workspace, target)

    # Reactions: drop duplicates (same message + emoji), move the rest.
    own = {(r.message_id, r.emoji) for r in db.scalars(select(Reaction).where(Reaction.user_id == tid)).all()}
    for reaction in db.scalars(select(Reaction).where(Reaction.user_id == sid)).all():
        if (reaction.message_id, reaction.emoji) in own:
            db.delete(reaction)
        else:
            reaction.user_id = tid

    db.execute(update(Message).where(Message.user_id == sid).values(user_id=tid))
    db.execute(update(Message).where(Message.pinned_by_id == sid).values(pinned_by_id=tid))
    db.execute(update(Attachment).where(Attachment.uploader_id == sid).values(uploader_id=tid))
    db.execute(delete(SavedMessage).where(SavedMessage.user_id == sid))
    # Mentions are stored as `<@id>` tokens: rewrite them (FTS triggers follow).
    db.execute(
        update(Message)
        .where(Message.content.contains(f"<@{sid}>", autoescape=True))
        .values(content=func.replace(Message.content, f"<@{sid}>", f"<@{tid}>"))
    )
    db.flush()
    db.delete(source)
    db.commit()
    logger.info("Imported user %s merged into user %s", sid, tid)
    return workspaces
