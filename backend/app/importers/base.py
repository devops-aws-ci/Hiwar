"""Normalized, format-independent representation of an archive to import."""
from dataclasses import dataclass, field
from datetime import datetime


class ImportParseError(Exception):
    """Fatal problem with the file itself (French message, shown to the user)."""


@dataclass
class ImportedUser:
    # Identifier used inside the archive to reference this person
    # (Slack user id, email, or a free key).
    key: str
    email: str | None = None
    display_name: str | None = None
    full_name: str | None = None


@dataclass
class ImportedReaction:
    emoji: str
    user_keys: list[str] = field(default_factory=list)


@dataclass
class ImportedFile:
    """A file shipped inside the archive (Slack `__uploads/<file id>/<name>`)."""

    filename: str
    content_type: str | None
    data: bytes


@dataclass
class ImportedMessage:
    author_key: str
    content: str
    created_at: datetime
    external_id: str | None = None
    updated_at: datetime | None = None
    edited_at: datetime | None = None
    # external_id of the thread's parent message (None = top-level).
    thread_parent_id: str | None = None
    reactions: list[ImportedReaction] = field(default_factory=list)
    # Pinned in the source channel (Slack `pinned_to`, Hiwar `pinned`).
    pinned: bool = False
    files: list[ImportedFile] = field(default_factory=list)


@dataclass
class ImportedChannel:
    # Channel name for public/private, None for direct conversations.
    name: str | None
    kind: str = "public"  # public | private | dm | group_dm
    topic: str | None = None
    description: str | None = None
    is_archived: bool = False
    created_at: datetime | None = None
    member_keys: list[str] = field(default_factory=list)
    messages: list[ImportedMessage] = field(default_factory=list)


@dataclass
class ImportDocument:
    users: dict[str, ImportedUser] = field(default_factory=dict)
    channels: list[ImportedChannel] = field(default_factory=list)
    # Non-fatal problems found while parsing (skipped records…).
    warnings: list[str] = field(default_factory=list)

    def user(self, key: str) -> ImportedUser:
        """Known user for `key`, or a minimal one inferred from the key."""
        found = self.users.get(key)
        if found is None:
            found = ImportedUser(key=key, email=key if "@" in key else None)
            self.users[key] = found
        return found

    @property
    def message_count(self) -> int:
        return sum(len(c.messages) for c in self.channels)
