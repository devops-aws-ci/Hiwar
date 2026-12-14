"""History import: persist a parsed ImportDocument into a workspace.

Guarantees (backlog "Règle de base — import d'historique"):
- original `created_at` / `updated_at` / `edited_at` are kept as-is;
- idempotent: a message whose `(channel, external_id)` already exists is
  skipped, so the same archive can be imported again safely (records
  without an id get a deterministic content fingerprint as external_id);
- unknown authors become *imported users* (no password) and members of
  the workspace; missing channels / conversations are created;
- `dry_run` runs everything inside the transaction then rolls it back, so
  the counters are exact without writing anything (except the log entry).
"""
import hashlib
import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.time import utcnow
from app.importers import csv_import, hiwar_json, slack_export
from app.importers.base import ImportDocument, ImportedChannel, ImportedMessage, ImportParseError
from app.models import (
    Attachment,
    Channel,
    ChannelKind,
    ChannelMember,
    ImportBatch,
    ImportFormat,
    ImportStatus,
    Message,
    MessageSource,
    Reaction,
    User,
    Workspace,
    WorkspaceMember,
)
from app.services import attachment_service, channel_service, user_service, workspace_service
from app.services.errors import ValidationError

logger = logging.getLogger(__name__)

MAX_STORED_ERRORS = 200
# `<@slack:U123>` (from the Slack parser) or `<@key-or-email>` (JSON / CSV).
_MENTION = re.compile(r"<@([^>\s]+)>")

PARSERS = {
    ImportFormat.hiwar_json: hiwar_json.parse,
    ImportFormat.csv: csv_import.parse,
    ImportFormat.slack_zip: slack_export.parse,
}


def detect_format(filename: str | None) -> ImportFormat:
    name = (filename or "").lower()
    if name.endswith(".zip"):
        return ImportFormat.slack_zip
    if name.endswith(".csv") or name.endswith(".tsv"):
        return ImportFormat.csv
    if name.endswith(".json"):
        return ImportFormat.hiwar_json
    raise ValidationError("Format non reconnu : utilisez un fichier .json, .csv ou .zip (export Slack).")


@dataclass
class _Stats:
    channels_created: int = 0
    users_created: int = 0
    messages_created: int = 0
    replies_created: int = 0
    messages_skipped: int = 0
    reactions_created: int = 0
    orphan_replies: int = 0
    attachments_created: int = 0
    errors: list[str] = field(default_factory=list)
    oldest: datetime | None = None
    newest: datetime | None = None

    def counters(self) -> dict[str, int]:
        return {
            "channels_created": self.channels_created,
            "users_created": self.users_created,
            "messages_created": self.messages_created,
            "replies_created": self.replies_created,
            "messages_skipped": self.messages_skipped,
            "reactions_created": self.reactions_created,
            "orphan_replies": self.orphan_replies,
            "attachments_created": self.attachments_created,
        }

    def see(self, at: datetime) -> None:
        self.oldest = at if self.oldest is None or at < self.oldest else self.oldest
        self.newest = at if self.newest is None or at > self.newest else self.newest


class _Importer:
    """One import run inside a single transaction (never commits itself)."""

    def __init__(self, db: Session, workspace: Workspace, actor: User, doc: ImportDocument,
                 batch: ImportBatch, write_files: bool = True) -> None:
        self.db = db
        # Dry runs count attachments but never touch the uploads dir.
        self.write_files = write_files
        # Files written by this run, deleted again if the run is rolled back.
        self.written: list[str] = []
        self.workspace = workspace
        self.actor = actor
        self.doc = doc
        self.batch = batch
        self.stats = _Stats(errors=list(doc.warnings))
        self.users: dict[str, User] = {}
        self.domain = get_settings().imported_user_email_domain

    # --- users ---------------------------------------------------------------

    def user_for(self, key: str) -> User:
        cached = self.users.get(key)
        if cached is not None:
            return cached
        info = self.doc.user(key)
        email = info.email
        if not email or "@" not in email:
            local = re.sub(r"[^a-z0-9._-]+", "-", key.lower()).strip("-") or "inconnu"
            email = f"{local}@{self.domain}"
        user, created = user_service.get_or_create_imported(
            self.db, email, info.display_name or key, info.full_name
        )
        if created:
            self.stats.users_created += 1
        workspace_service.add_member(self.db, self.workspace, user)
        self.users[key] = user
        return user

    def resolve_mentions(self, content: str) -> str:
        """Rewrite archive user references into Hiwar `<@id>` tokens (one pass).

        Unknown references degrade to plain "@key" text: a raw numeric
        token from another system must never point at an unrelated user.
        """

        def replace(match: re.Match[str]) -> str:
            key = match.group(1)
            if key.startswith("slack:"):
                key = key[len("slack:"):]
                known = key in self.doc.users
            else:
                known = key in self.doc.users or "@" in key
            return f"<@{self.user_for(key).id}>" if known else f"@{key}"

        return _MENTION.sub(replace, content)

    # --- channels ------------------------------------------------------------

    def channel_for(self, spec: ImportedChannel) -> Channel | None:
        participants = list(dict.fromkeys(spec.member_keys + [m.author_key for m in spec.messages]))
        if spec.kind in ("dm", "group_dm"):
            ids = sorted({self.user_for(k).id for k in participants})
            if not ids:
                self.stats.errors.append("Conversation directe sans participant ignorée.")
                return None
            existed = self.db.scalar(
                select(Channel.id).where(
                    Channel.workspace_id == self.workspace.id,
                    Channel.dm_key == "-".join(str(i) for i in ids),
                )
            )
            channel = channel_service.get_or_create_direct(
                self.db, self.workspace.id, ids, creator_id=self.actor.id, commit=False
            )
            if existed is None:
                self.stats.channels_created += 1
            return channel

        try:
            name = channel_service.normalize_name(spec.name or "")
        except ValidationError:
            self.stats.errors.append(f"Canal « {spec.name} » : nom invalide, ignoré.")
            return None
        channel = channel_service.find_by_name(self.db, self.workspace.id, name)
        if channel is None:
            first = min((m.created_at for m in spec.messages), default=None)
            channel = Channel(
                workspace_id=self.workspace.id,
                name=name,
                kind=ChannelKind.private if spec.kind == "private" else ChannelKind.public,
                topic=(spec.topic or None) and spec.topic[:250],
                description=(spec.description or None) and spec.description[:1000],
                is_archived=spec.is_archived,
                created_by_id=self.actor.id,
                created_at=spec.created_at or first or utcnow(),
            )
            self.db.add(channel)
            self.db.flush()
            self.stats.channels_created += 1
        for key in participants:
            self._ensure_channel_member(channel, self.user_for(key).id)
        # The importing admin joins every imported channel so the result
        # shows up in their sidebar (and private channels stay checkable).
        self._ensure_channel_member(channel, self.actor.id)
        return channel

    def _ensure_channel_member(self, channel: Channel, user_id: int) -> None:
        exists = self.db.scalar(
            select(ChannelMember.id).where(
                ChannelMember.channel_id == channel.id, ChannelMember.user_id == user_id
            )
        )
        if exists is None:
            self.db.add(ChannelMember(channel_id=channel.id, user_id=user_id, last_read_at=utcnow()))
            self.db.flush()

    # --- messages ------------------------------------------------------------

    @staticmethod
    def fingerprint(msg: ImportedMessage) -> str:
        raw = f"{msg.author_key}|{msg.created_at.isoformat()}|{msg.content}"
        return "sha1:" + hashlib.sha1(raw.encode("utf-8")).hexdigest()

    def import_channel(self, spec: ImportedChannel) -> None:
        channel = self.channel_for(spec)
        if channel is None:
            return
        existing = set(
            self.db.scalars(
                select(Message.external_id).where(
                    Message.channel_id == channel.id, Message.external_id.is_not(None)
                )
            ).all()
        )
        by_external: dict[str, int] = {}
        ordered = sorted(spec.messages, key=lambda m: m.created_at)
        top_level = [m for m in ordered if m.thread_parent_id is None]
        replies = [m for m in ordered if m.thread_parent_id is not None]
        touched_parents: set[int] = set()

        for msg in top_level + replies:
            external_id = (msg.external_id or self.fingerprint(msg))[:255]
            self.stats.see(msg.created_at)
            if external_id in existing:
                self.stats.messages_skipped += 1
                continue
            parent_id = None
            if msg.thread_parent_id is not None:
                parent_id = by_external.get(msg.thread_parent_id) or self.db.scalar(
                    select(Message.id).where(
                        Message.channel_id == channel.id,
                        Message.external_id == msg.thread_parent_id,
                        Message.parent_id.is_(None),
                    )
                )
                if parent_id is None:
                    self.stats.orphan_replies += 1
                    self.stats.errors.append(
                        f"Réponse {external_id} : message parent {msg.thread_parent_id} "
                        "introuvable, importée comme message principal."
                    )
            author = self.user_for(msg.author_key)
            updated_at = msg.updated_at or msg.edited_at or msg.created_at
            files, rejected = self._prepare_files(external_id, msg)
            content = msg.content + "".join(f"\n📎 {name}" for name in rejected)
            message = Message(
                channel_id=channel.id,
                user_id=author.id,
                parent_id=parent_id,
                content=self.resolve_mentions(content),
                created_at=msg.created_at,
                updated_at=max(updated_at, msg.created_at),
                edited_at=msg.edited_at,
                # The source rarely says when/who pinned: use the original date.
                pinned_at=msg.created_at if msg.pinned else None,
                source=MessageSource.imported,
                external_id=external_id,
                import_batch_id=self.batch.id,
            )
            self.db.add(message)
            self.db.flush()
            existing.add(external_id)
            if parent_id is None:
                by_external[external_id] = message.id
                self.stats.messages_created += 1
            else:
                touched_parents.add(parent_id)
                self.stats.replies_created += 1
            self._reactions(message, msg)
            for attachment in files:
                attachment.message_id = message.id
                attachment.uploader_id = author.id
                attachment.created_at = message.created_at
                self.db.add(attachment)

        for parent_id in touched_parents:
            self._refresh_thread(parent_id)

    def _prepare_files(self, external_id: str, msg: ImportedMessage) -> tuple[list[Attachment], list[str]]:
        """Store the message's files; rejected ones stay as "📎 name" text."""
        stored: list[Attachment] = []
        rejected: list[str] = []
        for f in msg.files:
            try:
                if not self.write_files:
                    attachment_service.validate_file(f.filename, f.data)
                else:
                    attachment = attachment_service.store_file(
                        self.workspace.id, f.filename, f.content_type, f.data
                    )
                    self.written.append(attachment.stored_path)
                    stored.append(attachment)
            except ValidationError as exc:
                rejected.append(f.filename)
                self.stats.errors.append(f"Message {external_id} : pièce jointe « {f.filename} » ignorée ({exc}).")
                continue
            self.stats.attachments_created += 1
        return stored, rejected

    def _reactions(self, message: Message, msg: ImportedMessage) -> None:
        seen: set[tuple[str, int]] = set()
        for reaction in msg.reactions:
            emoji = reaction.emoji.strip()[:64]
            if not emoji:
                continue
            for key in reaction.user_keys:
                uid = self.user_for(key).id
                if (emoji, uid) in seen:
                    continue
                seen.add((emoji, uid))
                self.db.add(Reaction(message_id=message.id, user_id=uid, emoji=emoji,
                                     created_at=message.created_at))
                self.stats.reactions_created += 1

    def _refresh_thread(self, parent_id: int) -> None:
        count, last = self.db.execute(
            select(func.count(), func.max(Message.created_at)).where(
                Message.parent_id == parent_id, Message.deleted_at.is_(None)
            )
        ).one()
        parent = self.db.get(Message, parent_id)
        if parent is not None:
            parent.reply_count = count
            parent.last_reply_at = last

    def run(self) -> _Stats:
        for spec in self.doc.channels:
            self.import_channel(spec)
        self.db.flush()
        return self.stats


def _finish_batch(batch: ImportBatch, stats: _Stats, status: ImportStatus) -> None:
    batch.status = status
    batch.stats_json = json.dumps(stats.counters())
    batch.errors_json = json.dumps(stats.errors[:MAX_STORED_ERRORS], ensure_ascii=False)
    batch.oldest_message_at = stats.oldest
    batch.newest_message_at = stats.newest
    batch.finished_at = utcnow()


def _failed_batch(db: Session, workspace_id: int, actor: User, fmt: ImportFormat,
                  filename: str | None, error: str) -> ImportBatch:
    batch = ImportBatch(
        workspace_id=workspace_id, created_by_id=actor.id, format=fmt, filename=filename,
        status=ImportStatus.failed, stats_json="{}",
        errors_json=json.dumps([error], ensure_ascii=False), finished_at=utcnow(),
    )
    db.add(batch)
    db.commit()
    db.refresh(batch)
    return batch


def run_import(
    db: Session,
    membership: WorkspaceMember,
    data: bytes,
    filename: str | None,
    fmt: ImportFormat | None = None,
    dry_run: bool = False,
) -> ImportBatch:
    """Parse and import `data` into the member's workspace (admins only)."""
    workspace_service.require_admin(membership)
    settings = get_settings()
    if not data:
        raise ValidationError("Le fichier est vide.")
    if len(data) > settings.max_import_size_bytes:
        raise ValidationError(f"Fichier trop volumineux (max {settings.max_import_size_mb} Mo).")
    fmt = fmt or detect_format(filename)
    actor = membership.user
    workspace = membership.workspace

    try:
        doc = PARSERS[fmt](data)
    except ImportParseError as exc:
        _failed_batch(db, workspace.id, actor, fmt, filename, str(exc))
        raise ValidationError(f"Import impossible : {exc}") from exc

    batch = ImportBatch(
        workspace_id=workspace.id, created_by_id=actor.id, format=fmt, filename=filename,
        status=ImportStatus.completed,
    )
    db.add(batch)
    db.flush()
    importer = _Importer(db, workspace, actor, doc, batch, write_files=not dry_run)
    try:
        stats = importer.run()
    except Exception as exc:  # noqa: BLE001 — any failure must roll back the whole run
        db.rollback()
        attachment_service.delete_stored(importer.written)
        logger.exception("History import failed for workspace %s", workspace.id)
        _failed_batch(db, workspace.id, actor, fmt, filename, f"Erreur inattendue : {exc}")
        raise ValidationError("L'import a échoué ; aucune donnée n'a été enregistrée.") from exc

    if dry_run:
        db.rollback()
        batch = ImportBatch(
            workspace_id=workspace.id, created_by_id=actor.id, format=fmt, filename=filename,
            status=ImportStatus.dry_run,
        )
        db.add(batch)
        _finish_batch(batch, stats, ImportStatus.dry_run)
    else:
        _finish_batch(batch, stats, ImportStatus.completed)
    db.commit()
    db.refresh(batch)
    logger.info(
        "Import %s (%s, dry_run=%s) into workspace %s: %s",
        batch.id, fmt.value, dry_run, workspace.id, stats.counters(),
    )
    return batch


def list_batches(db: Session, workspace_id: int, limit: int = 50) -> list[ImportBatch]:
    return list(
        db.scalars(
            select(ImportBatch)
            .where(ImportBatch.workspace_id == workspace_id)
            .order_by(ImportBatch.created_at.desc(), ImportBatch.id.desc())
            .limit(limit)
        ).all()
    )
