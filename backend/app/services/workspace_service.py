"""Workspaces: creation, membership, roles, invite codes."""
import logging
import re
import secrets
import unicodedata

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Channel,
    ChannelKind,
    ChannelMember,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)
from app.services import user_service
from app.services.errors import ConflictError, ForbiddenError, NotFoundError, ValidationError

logger = logging.getLogger(__name__)

ADMIN_ROLES = {WorkspaceRole.owner, WorkspaceRole.admin}
DEFAULT_CHANNEL_NAME = "general"


def slugify(value: str) -> str:
    """ASCII, lowercase, dash-separated slug ("Équipe Ops" → "equipe-ops")."""
    ascii_value = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", ascii_value.lower()).strip("-")
    return slug[:60] or "espace"


def _unique_slug(db: Session, base: str) -> str:
    slug, n = base, 2
    while db.scalar(select(Workspace.id).where(Workspace.slug == slug)) is not None:
        slug = f"{base}-{n}"
        n += 1
    return slug


def _new_invite_code() -> str:
    return secrets.token_urlsafe(9)


def get_membership(db: Session, workspace_id: int, user: User) -> WorkspaceMember:
    """Membership of `user` in the workspace, or 404 (never leak existence)."""
    membership = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if membership is None:
        raise NotFoundError("Espace de travail introuvable.")
    return membership


def require_admin(membership: WorkspaceMember) -> None:
    if membership.role not in ADMIN_ROLES:
        raise ForbiddenError("Action réservée aux administrateurs de l'espace.")


def member_count(db: Session, workspace_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id
        )
    ) or 0


def _join_default_channels(db: Session, workspace_id: int, user_id: int) -> None:
    """Add the user to every default channel they are not in yet (no commit)."""
    channel_ids = db.scalars(
        select(Channel.id).where(Channel.workspace_id == workspace_id, Channel.is_default)
    ).all()
    for channel_id in channel_ids:
        exists = db.scalar(
            select(ChannelMember.id).where(
                ChannelMember.channel_id == channel_id, ChannelMember.user_id == user_id
            )
        )
        if exists is None:
            db.add(ChannelMember(channel_id=channel_id, user_id=user_id))


def add_member(
    db: Session, workspace: Workspace, user: User, role: WorkspaceRole = WorkspaceRole.member
) -> WorkspaceMember:
    """Add `user` to the workspace + its default channels (no commit).

    Idempotent: returns the existing membership if already a member.
    """
    existing = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace.id, WorkspaceMember.user_id == user.id
        )
    )
    if existing is not None:
        return existing
    membership = WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=role)
    db.add(membership)
    db.flush()
    _join_default_channels(db, workspace.id, user.id)
    # Sessions run with autoflush=False: make the new channel memberships
    # visible to the caller's next queries (e.g. the history importer).
    db.flush()
    return membership


def create_workspace(db: Session, user: User, name: str, description: str | None) -> Workspace:
    """Create a workspace owned by `user`, with its default #general channel."""
    workspace = Workspace(
        name=name.strip(),
        slug=_unique_slug(db, slugify(name)),
        description=description,
        invite_code=_new_invite_code(),
        created_by_id=user.id,
    )
    db.add(workspace)
    db.flush()
    db.add(
        Channel(
            workspace_id=workspace.id,
            name=DEFAULT_CHANNEL_NAME,
            kind=ChannelKind.public,
            topic="Annonces et discussions de toute l'équipe",
            is_default=True,
            created_by_id=user.id,
        )
    )
    db.flush()
    add_member(db, workspace, user, WorkspaceRole.owner)
    db.commit()
    db.refresh(workspace)
    logger.info("Workspace %s (%s) created by user %s", workspace.id, workspace.slug, user.id)
    return workspace


def list_for_user(db: Session, user: User) -> list[tuple[Workspace, WorkspaceMember]]:
    rows = db.execute(
        select(Workspace, WorkspaceMember)
        .join(WorkspaceMember, WorkspaceMember.workspace_id == Workspace.id)
        .where(WorkspaceMember.user_id == user.id)
        .order_by(Workspace.name)
    ).all()
    return [(w, m) for w, m in rows]


def update_workspace(
    db: Session, membership: WorkspaceMember, name: str | None, description: str | None,
    fields: set[str],
) -> Workspace:
    require_admin(membership)
    workspace = membership.workspace
    if "name" in fields and name is not None:
        workspace.name = name.strip()
    if "description" in fields:
        workspace.description = description
    db.commit()
    db.refresh(workspace)
    return workspace


def regenerate_invite_code(db: Session, membership: WorkspaceMember) -> Workspace:
    require_admin(membership)
    membership.workspace.invite_code = _new_invite_code()
    db.commit()
    return membership.workspace


def join_by_code(db: Session, user: User, code: str) -> tuple[Workspace, WorkspaceMember]:
    workspace = db.scalar(select(Workspace).where(Workspace.invite_code == code.strip()))
    if workspace is None:
        raise NotFoundError("Code d'invitation invalide.")
    membership = add_member(db, workspace, user)
    db.commit()
    return workspace, membership


def list_members(db: Session, workspace_id: int) -> list[WorkspaceMember]:
    return list(
        db.scalars(
            select(WorkspaceMember)
            .join(User, User.id == WorkspaceMember.user_id)
            .where(WorkspaceMember.workspace_id == workspace_id)
            .order_by(User.display_name)
        ).all()
    )


def add_member_by_email(
    db: Session, membership: WorkspaceMember, email: str, role: WorkspaceRole
) -> WorkspaceMember:
    require_admin(membership)
    if role == WorkspaceRole.owner and membership.role != WorkspaceRole.owner:
        raise ForbiddenError("Seul un propriétaire peut nommer un propriétaire.")
    user = user_service.get_by_email(db, email)
    if user is None:
        raise NotFoundError("Aucun compte Hiwar n'existe avec cet email.")
    existing = db.scalar(
        select(WorkspaceMember.id).where(
            WorkspaceMember.workspace_id == membership.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if existing is not None:
        raise ConflictError("Cette personne est déjà membre de l'espace.")
    new_member = add_member(db, membership.workspace, user, role)
    db.commit()
    db.refresh(new_member)
    return new_member


def _target(db: Session, workspace_id: int, user_id: int) -> WorkspaceMember:
    target = db.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id
        )
    )
    if target is None:
        raise NotFoundError("Membre introuvable.")
    return target


def _owner_count(db: Session, workspace_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.role == WorkspaceRole.owner,
        )
    ) or 0


def update_member_role(
    db: Session, membership: WorkspaceMember, user_id: int, role: WorkspaceRole
) -> WorkspaceMember:
    require_admin(membership)
    target = _target(db, membership.workspace_id, user_id)
    touches_owner = WorkspaceRole.owner in (role, target.role)
    if touches_owner and membership.role != WorkspaceRole.owner:
        raise ForbiddenError("Seul un propriétaire peut modifier le rôle de propriétaire.")
    if (
        target.role == WorkspaceRole.owner
        and role != WorkspaceRole.owner
        and _owner_count(db, membership.workspace_id) <= 1
    ):
        raise ValidationError("L'espace doit conserver au moins un propriétaire.")
    target.role = role
    db.commit()
    db.refresh(target)
    return target


def remove_member(db: Session, membership: WorkspaceMember, user_id: int) -> None:
    """Remove a member (admins) or leave the workspace (self)."""
    is_self = membership.user_id == user_id
    if not is_self:
        require_admin(membership)
    target = membership if is_self else _target(db, membership.workspace_id, user_id)
    if target.role == WorkspaceRole.owner:
        if not is_self and membership.role != WorkspaceRole.owner:
            raise ForbiddenError("Seul un propriétaire peut retirer un propriétaire.")
        if _owner_count(db, membership.workspace_id) <= 1:
            raise ValidationError("L'espace doit conserver au moins un propriétaire.")
    # Drop channel memberships inside this workspace too.
    channel_ids = select(Channel.id).where(Channel.workspace_id == membership.workspace_id)
    for cm in db.scalars(
        select(ChannelMember).where(
            ChannelMember.user_id == user_id, ChannelMember.channel_id.in_(channel_ids)
        )
    ).all():
        db.delete(cm)
    db.delete(target)
    db.commit()


def is_member(db: Session, workspace_id: int, user_id: int) -> bool:
    return db.scalar(
        select(WorkspaceMember.id).where(
            WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id
        )
    ) is not None
