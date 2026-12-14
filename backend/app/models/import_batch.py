"""History import batch (one uploaded file / CLI run) and its outcome."""
from datetime import datetime

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import ImportFormat, ImportStatus, enum_values


class ImportBatch(Base):
    __tablename__ = "import_batches"

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    format: Mapped[ImportFormat] = mapped_column(
        SAEnum(ImportFormat, values_callable=enum_values, native_enum=False, length=16)
    )
    filename: Mapped[str | None] = mapped_column(String(255))
    status: Mapped[ImportStatus] = mapped_column(
        SAEnum(ImportStatus, values_callable=enum_values, native_enum=False, length=16)
    )
    # Counters (channels_created, users_created, messages_created,
    # messages_skipped, replies_created, reactions_created) as JSON.
    stats_json: Mapped[str] = mapped_column(Text, default="{}")
    # Non-fatal per-record errors (list of strings, capped) as JSON.
    errors_json: Mapped[str] = mapped_column(Text, default="[]")
    # Oldest / newest original message date found in the file.
    oldest_message_at: Mapped[datetime | None] = mapped_column()
    newest_message_at: Mapped[datetime | None] = mapped_column()
    created_at: Mapped[datetime] = mapped_column(default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column()
