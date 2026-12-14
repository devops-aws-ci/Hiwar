"""Enumerations shared by models and schemas (stored as their string value)."""
import enum


class WorkspaceRole(str, enum.Enum):
    owner = "owner"
    admin = "admin"
    member = "member"


class ChannelKind(str, enum.Enum):
    public = "public"
    private = "private"
    dm = "dm"
    group_dm = "group_dm"


class MessageSource(str, enum.Enum):
    native = "native"
    imported = "imported"


class ImportFormat(str, enum.Enum):
    hiwar_json = "hiwar_json"
    csv = "csv"
    slack_zip = "slack_zip"


class ImportStatus(str, enum.Enum):
    completed = "completed"
    failed = "failed"
    dry_run = "dry_run"


def enum_values(e: type[enum.Enum]) -> list[str]:
    """values_callable for SAEnum: persist `.value`, not the member name."""
    return [m.value for m in e]
