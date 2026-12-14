"""Messages (top-level or thread replies) and emoji reactions."""
from datetime import datetime

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, Index, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import MessageSource, enum_values
from app.models.user import User


class Message(Base):
    """A chat message.

    History-import contract (see backlog "Règle de base"):
    - `created_at` / `updated_at` / `edited_at` carry the ORIGINAL dates for
      imported messages — never the import time;
    - ordering is always `(created_at, id)`;
    - `(channel_id, external_id)` is unique, which makes re-imports
      idempotent.
    """

    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("channel_id", "external_id"),
        Index("ix_messages_channel_chrono", "channel_id", "parent_id", "created_at", "id"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(ForeignKey("channels.id", ondelete="CASCADE"))
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # Thread parent (always a top-level message of the same channel).
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    # Mentions are stored as `<@user_id>` tokens and rendered client-side.
    content: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(default=utcnow)
    edited_at: Mapped[datetime | None] = mapped_column()
    # Soft delete: the row stays so threads keep their structure.
    deleted_at: Mapped[datetime | None] = mapped_column()
    reply_count: Mapped[int] = mapped_column(default=0)
    last_reply_at: Mapped[datetime | None] = mapped_column()
    # Channel pin (shared by every reader of the channel). Imported pins keep
    # pinned_by_id null when the source does not say who pinned.
    pinned_at: Mapped[datetime | None] = mapped_column()
    pinned_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    source: Mapped[MessageSource] = mapped_column(
        SAEnum(MessageSource, values_callable=enum_values, native_enum=False, length=16),
        default=MessageSource.native,
    )
    # Identifier in the source system (Slack `ts`, CSV id, content hash…).
    external_id: Mapped[str | None] = mapped_column(String(255))
    import_batch_id: Mapped[int | None] = mapped_column(
        ForeignKey("import_batches.id", ondelete="SET NULL"), index=True
    )

    user: Mapped[User] = relationship(foreign_keys=[user_id])
    reactions: Mapped[list["Reaction"]] = relationship(
        back_populates="message", cascade="all, delete-orphan"
    )


class Reaction(Base):
    __tablename__ = "reactions"
    __table_args__ = (UniqueConstraint("message_id", "user_id", "emoji"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # Unicode emoji ("👍") or a short name kept from an import (":partyparrot:").
    emoji: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    message: Mapped[Message] = relationship(back_populates="reactions")


class SavedMessage(Base):
    """Personal bookmark ("Éléments enregistrés"), private to its user."""

    __tablename__ = "saved_messages"
    __table_args__ = (UniqueConstraint("user_id", "message_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    message_id: Mapped[int] = mapped_column(
        ForeignKey("messages.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
