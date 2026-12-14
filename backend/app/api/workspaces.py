"""Workspace routes: CRUD, invite code, members, channel listing, DMs."""
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, File, Query, UploadFile, status
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, DbSession
from app.models import WorkspaceMember, WorkspaceRole
from app.schemas.auth import ClaimLinkOut, ImportedAuthorOut
from app.schemas.channel import ChannelCreate, ChannelOut, DirectMessageOpen
from app.schemas.message import AttachmentOut, SavedItemOut
from app.schemas.search import SearchResult
from app.schemas.workspace import (
    JoinWorkspacePayload,
    MemberAdd,
    MemberOut,
    MemberRoleUpdate,
    PresenceOut,
    WorkspaceCreate,
    WorkspaceOut,
    WorkspaceUpdate,
)
from app.services import (
    attachment_service,
    bookmark_service,
    claim_service,
    channel_service,
    events,
    search_service,
    workspace_service,
)
from app.services.realtime import manager

router = APIRouter()


def _out(db: Session, membership: WorkspaceMember) -> WorkspaceOut:
    ws = membership.workspace
    is_admin = membership.role in (WorkspaceRole.owner, WorkspaceRole.admin)
    return WorkspaceOut(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        created_at=ws.created_at,
        role=membership.role,
        member_count=workspace_service.member_count(db, ws.id),
        invite_code=ws.invite_code if is_admin else None,
    )


@router.get("", response_model=list[WorkspaceOut])
def list_workspaces(db: DbSession, user: CurrentUser) -> list[WorkspaceOut]:
    return [_out(db, m) for _w, m in workspace_service.list_for_user(db, user)]


@router.post("", response_model=WorkspaceOut, status_code=status.HTTP_201_CREATED)
def create_workspace(db: DbSession, user: CurrentUser, payload: WorkspaceCreate) -> WorkspaceOut:
    ws = workspace_service.create_workspace(db, user, payload.name, payload.description)
    return _out(db, workspace_service.get_membership(db, ws.id, user))


@router.post("/join", response_model=WorkspaceOut)
def join_workspace(db: DbSession, user: CurrentUser, payload: JoinWorkspacePayload) -> WorkspaceOut:
    _ws, membership = workspace_service.join_by_code(db, user, payload.code)
    events.workspace_changed(db, membership.workspace_id)
    return _out(db, membership)


@router.get("/{workspace_id}", response_model=WorkspaceOut)
def get_workspace(db: DbSession, user: CurrentUser, workspace_id: int) -> WorkspaceOut:
    return _out(db, workspace_service.get_membership(db, workspace_id, user))


@router.patch("/{workspace_id}", response_model=WorkspaceOut)
def update_workspace(
    db: DbSession, user: CurrentUser, workspace_id: int, payload: WorkspaceUpdate
) -> WorkspaceOut:
    membership = workspace_service.get_membership(db, workspace_id, user)
    workspace_service.update_workspace(
        db, membership, payload.name, payload.description, payload.model_fields_set
    )
    return _out(db, membership)


@router.post("/{workspace_id}/invite-code", response_model=WorkspaceOut)
def regenerate_invite_code(db: DbSession, user: CurrentUser, workspace_id: int) -> WorkspaceOut:
    membership = workspace_service.get_membership(db, workspace_id, user)
    workspace_service.regenerate_invite_code(db, membership)
    return _out(db, membership)


# --- Members -----------------------------------------------------------------


@router.get("/{workspace_id}/members", response_model=list[MemberOut])
def list_members(db: DbSession, user: CurrentUser, workspace_id: int) -> list[MemberOut]:
    workspace_service.get_membership(db, workspace_id, user)
    return workspace_service.list_members(db, workspace_id)


@router.get("/{workspace_id}/saved", response_model=list[SavedItemOut])
def list_saved(db: DbSession, user: CurrentUser, workspace_id: int) -> list[SavedItemOut]:
    """The current user's saved messages in this workspace, newest first."""
    return bookmark_service.list_saved(db, workspace_id, user)


@router.get("/{workspace_id}/presence", response_model=PresenceOut)
def get_presence(db: DbSession, user: CurrentUser, workspace_id: int) -> PresenceOut:
    """Members currently connected (at least one open WebSocket)."""
    workspace_service.get_membership(db, workspace_id, user)
    member_ids = [m.user_id for m in workspace_service.list_members(db, workspace_id)]
    return PresenceOut(online_user_ids=manager.online_user_ids(member_ids))


@router.get("/{workspace_id}/imported-authors", response_model=list[ImportedAuthorOut])
def list_imported_authors(db: DbSession, user: CurrentUser, workspace_id: int) -> list[ImportedAuthorOut]:
    """Admins: imported (unclaimed) authors, with their message counts."""
    membership = workspace_service.get_membership(db, workspace_id, user)
    return claim_service.list_imported_authors(db, membership)


@router.post("/{workspace_id}/imported-authors/{user_id}/claim-link", response_model=ClaimLinkOut)
def create_claim_link(db: DbSession, user: CurrentUser, workspace_id: int, user_id: int) -> ClaimLinkOut:
    """Admins: signed link letting a person take over an imported author."""
    membership = workspace_service.get_membership(db, workspace_id, user)
    return claim_service.create_link(db, membership, user_id)


@router.post(
    "/{workspace_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED
)
def add_member(
    db: DbSession, user: CurrentUser, workspace_id: int, payload: MemberAdd
) -> MemberOut:
    membership = workspace_service.get_membership(db, workspace_id, user)
    new_member = workspace_service.add_member_by_email(db, membership, payload.email, payload.role)
    events.workspace_changed(db, workspace_id)
    return new_member


@router.patch("/{workspace_id}/members/{user_id}", response_model=MemberOut)
def update_member_role(
    db: DbSession, user: CurrentUser, workspace_id: int, user_id: int, payload: MemberRoleUpdate
) -> MemberOut:
    membership = workspace_service.get_membership(db, workspace_id, user)
    updated = workspace_service.update_member_role(db, membership, user_id, payload.role)
    events.workspace_changed(db, workspace_id)
    return updated


@router.delete("/{workspace_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(db: DbSession, user: CurrentUser, workspace_id: int, user_id: int) -> None:
    membership = workspace_service.get_membership(db, workspace_id, user)
    workspace_service.remove_member(db, membership, user_id)
    events.workspace_changed(db, workspace_id, {user_id})


# --- Channels ----------------------------------------------------------------


@router.get("/{workspace_id}/channels", response_model=list[ChannelOut])
def list_my_channels(db: DbSession, user: CurrentUser, workspace_id: int) -> list[ChannelOut]:
    """Sidebar: joined channels and direct conversations, with unread counts."""
    workspace_service.get_membership(db, workspace_id, user)
    return channel_service.serialize(db, channel_service.list_mine(db, workspace_id, user), user)


@router.get("/{workspace_id}/channels/browse", response_model=list[ChannelOut])
def browse_channels(
    db: DbSession, user: CurrentUser, workspace_id: int, include_archived: bool = False
) -> list[ChannelOut]:
    workspace_service.get_membership(db, workspace_id, user)
    channels = channel_service.browse_public(db, workspace_id, include_archived)
    return channel_service.serialize(db, channels, user)


@router.post(
    "/{workspace_id}/channels", response_model=ChannelOut, status_code=status.HTTP_201_CREATED
)
def create_channel(
    db: DbSession, user: CurrentUser, workspace_id: int, payload: ChannelCreate
) -> ChannelOut:
    membership = workspace_service.get_membership(db, workspace_id, user)
    channel = channel_service.create_channel(db, membership, payload)
    events.channel_changed(db, channel)
    return channel_service.serialize_one(db, channel, user)


@router.post("/{workspace_id}/dms", response_model=ChannelOut)
def open_direct_message(
    db: DbSession, user: CurrentUser, workspace_id: int, payload: DirectMessageOpen
) -> ChannelOut:
    """Find or create the conversation with the given members."""
    channel = channel_service.open_direct(db, workspace_id, user, payload.user_ids)
    events.channel_changed(db, channel)
    return channel_service.serialize_one(db, channel, user)


# --- Attachments -------------------------------------------------------------


@router.post(
    "/{workspace_id}/attachments",
    response_model=AttachmentOut,
    status_code=status.HTTP_201_CREATED,
)
def upload_attachment(
    db: DbSession, user: CurrentUser, workspace_id: int, file: UploadFile = File(...)
) -> AttachmentOut:
    """Upload a file; pass its id in `attachment_ids` when posting the message."""
    data = file.file.read()
    attachment = attachment_service.save_upload(
        db, workspace_id, user, file.filename or "fichier", file.content_type, data
    )
    return attachment_service.to_out(attachment)


# --- Search ------------------------------------------------------------------


@router.get("/{workspace_id}/search", response_model=SearchResult)
def search_messages(
    db: DbSession,
    user: CurrentUser,
    workspace_id: int,
    q: Annotated[str, Query(min_length=1, max_length=200)],
    channel_id: int | None = None,
    author_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> SearchResult:
    """Messages containing every word of `q`, newest first (readable channels only)."""
    return search_service.search(
        db, workspace_id, user, q, channel_id, author_id, date_from, date_to, limit, offset
    )
