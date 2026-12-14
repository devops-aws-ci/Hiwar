"""History import routes (workspace admins): upload an archive, list runs."""
from typing import Annotated

from fastapi import APIRouter, File, Form, UploadFile, status

from app.api.deps import CurrentUser, DbSession
from app.models import ImportFormat
from app.schemas.imports import ImportBatchOut
from app.models import ImportStatus
from app.services import events, import_service, workspace_service

router = APIRouter()


@router.get("/{workspace_id}/imports", response_model=list[ImportBatchOut])
def list_imports(db: DbSession, user: CurrentUser, workspace_id: int) -> list[ImportBatchOut]:
    """Import log of the workspace, most recent first (admins only)."""
    membership = workspace_service.get_membership(db, workspace_id, user)
    workspace_service.require_admin(membership)
    return import_service.list_batches(db, workspace_id)


@router.post(
    "/{workspace_id}/imports",
    response_model=ImportBatchOut,
    status_code=status.HTTP_201_CREATED,
)
def create_import(
    db: DbSession,
    user: CurrentUser,
    workspace_id: int,
    file: Annotated[UploadFile, File()],
    format: Annotated[ImportFormat | None, Form()] = None,
    dry_run: Annotated[bool, Form()] = False,
) -> ImportBatchOut:
    """Import old messages (JSON Hiwar, CSV or Slack export .zip).

    Original creation/modification dates are preserved; re-importing the
    same file is a no-op. `dry_run=true` returns the counters without
    writing anything. Sync route on purpose: a long import runs in the
    threadpool instead of blocking the event loop (WebSockets).
    """
    membership = workspace_service.get_membership(db, workspace_id, user)
    workspace_service.require_admin(membership)
    data = file.file.read()
    batch = import_service.run_import(db, membership, data, file.filename, format, dry_run)
    if batch.status == ImportStatus.completed:
        events.workspace_changed(db, workspace_id)
    return batch
