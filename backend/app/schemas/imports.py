"""History import schemas."""
import json

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.enums import ImportFormat, ImportStatus
from app.schemas.common import UtcDatetime


class ImportStats(BaseModel):
    channels_created: int = 0
    users_created: int = 0
    messages_created: int = 0
    replies_created: int = 0
    messages_skipped: int = 0
    reactions_created: int = 0
    orphan_replies: int = 0
    attachments_created: int = 0


class ImportBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    workspace_id: int
    format: ImportFormat
    filename: str | None
    status: ImportStatus
    stats: ImportStats = Field(validation_alias="stats_json")
    errors: list[str] = Field(validation_alias="errors_json")
    oldest_message_at: UtcDatetime | None
    newest_message_at: UtcDatetime | None
    created_at: UtcDatetime
    finished_at: UtcDatetime | None

    @field_validator("stats", mode="before")
    @classmethod
    def _parse_stats(cls, v: object) -> object:
        return json.loads(v) if isinstance(v, str) else v

    @field_validator("errors", mode="before")
    @classmethod
    def _parse_errors(cls, v: object) -> object:
        return json.loads(v) if isinstance(v, str) else v
