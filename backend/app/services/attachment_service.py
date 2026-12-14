"""Message attachments: upload to the local uploads dir, link, serialize."""
import logging
import mimetypes
import uuid
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import Attachment, Message, User
from app.schemas.message import AttachmentOut
from app.services import workspace_service
from app.services.errors import ValidationError

logger = logging.getLogger(__name__)

# Executable/active content is refused: files are served from our origin.
BLOCKED_EXTENSIONS = {".html", ".htm", ".svg", ".js", ".mjs", ".xhtml", ".php", ".exe", ".bat", ".sh"}


def _safe_filename(name: str) -> str:
    base = Path(name or "fichier").name.strip() or "fichier"
    return base[:255]


def validate_file(filename: str, data: bytes) -> str:
    """Raise ValidationError for an empty, too large or blocked file; return its safe name."""
    settings = get_settings()
    if not data:
        raise ValidationError("Le fichier est vide.")
    if len(data) > settings.max_upload_size_bytes:
        raise ValidationError(f"Fichier trop volumineux (max {settings.max_upload_size_mb} Mo).")
    clean_name = _safe_filename(filename)
    if Path(clean_name).suffix.lower() in BLOCKED_EXTENSIONS:
        raise ValidationError("Type de fichier non autorisé.")
    return clean_name


def store_file(workspace_id: int, filename: str, content_type: str | None, data: bytes) -> Attachment:
    """Validate and write a file to the uploads dir; return an unsaved row.

    Shared by uploads and history imports. Raises ValidationError (empty,
    too large, blocked type) before anything is written.
    """
    settings = get_settings()
    clean_name = validate_file(filename, data)
    ext = Path(clean_name).suffix.lower()
    stored = f"{workspace_id}/{uuid.uuid4().hex}{ext}"
    target = settings.upload_path / stored
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    mime = content_type or mimetypes.guess_type(clean_name)[0] or "application/octet-stream"
    return Attachment(
        workspace_id=workspace_id,
        filename=clean_name,
        stored_path=stored,
        content_type=mime[:127],
        size=len(data),
    )


def delete_stored(stored_paths: list[str]) -> None:
    """Remove files written by a run that was rolled back (best effort)."""
    root = get_settings().upload_path
    for stored in stored_paths:
        try:
            (root / stored).unlink(missing_ok=True)
        except OSError:
            logger.warning("Could not remove orphan upload %s", stored)


def save_upload(
    db: Session, workspace_id: int, user: User, filename: str, content_type: str | None, data: bytes
) -> Attachment:
    workspace_service.get_membership(db, workspace_id, user)
    attachment = store_file(workspace_id, filename, content_type, data)
    attachment.uploader_id = user.id
    db.add(attachment)
    db.commit()
    db.refresh(attachment)
    return attachment


def link(db: Session, attachment_ids: list[int], message: Message, user: User) -> None:
    """Attach previously uploaded files to `message` (no commit)."""
    from app.models import Channel

    channel = db.get(Channel, message.channel_id)
    for att_id in attachment_ids:
        att = db.get(Attachment, att_id)
        if (
            att is None
            or att.uploader_id != user.id
            or att.message_id is not None
            or channel is None
            or att.workspace_id != channel.workspace_id
        ):
            raise ValidationError("Pièce jointe invalide.")
        att.message_id = message.id


def to_out(att: Attachment) -> AttachmentOut:
    return AttachmentOut(
        id=att.id,
        filename=att.filename,
        content_type=att.content_type,
        size=att.size,
        url=f"/uploads/{att.stored_path}",
        is_image=att.content_type.startswith("image/") and att.content_type != "image/svg+xml",
    )


def for_messages(db: Session, message_ids: list[int]) -> dict[int, list[AttachmentOut]]:
    result: dict[int, list[AttachmentOut]] = {}
    if not message_ids:
        return result
    for att in db.scalars(
        select(Attachment).where(Attachment.message_id.in_(message_ids)).order_by(Attachment.id)
    ).all():
        if att.message_id is not None:
            result.setdefault(att.message_id, []).append(to_out(att))
    return result
