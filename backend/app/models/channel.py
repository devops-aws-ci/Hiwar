"""Channel (public/private room or direct conversation) and its members."""
from datetime import datetime

from sqlalchemy import Enum as SAEnum
from sqlalchemy import ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.time import utcnow
from app.db.base import Base
from app.models.enums import ChannelKind, enum_values
from app.models.user import User


class Channel(Base):
    __tablename__ = "channels"
    __table_args__ = (
        # NULL names (direct messages) never collide in SQLite.
        UniqueConstraint("workspace_id", "name"),
        UniqueConstraint("workspace_id", "dm_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id", ondelete="CASCADE"), index=True
    )
    # Normalized "a-z0-9-_" name for public/private channels, NULL for DMs.
    name: Mapped[str | None] = mapped_column(String(80))
    kind: Mapped[ChannelKind] = mapped_column(
        SAEnum(ChannelKind, values_callable=enum_values, native_enum=False, length=16),
        default=ChannelKind.public,
    )
    # Sorted member ids ("3-7-12") identifying a DM / group DM uniquely.
    dm_key: Mapped[str | None] = mapped_column(String(255))
    topic: Mapped[str | None] = mapped_column(String(250))
    description: Mapped[str | None] = mapped_column(String(1000))
    # Default channels (#general) are joined automatically and cannot be left.
    is_default: Mapped[bool] = mapped_column(default=False)
    is_archived: Mapped[bool] = mapped_column(default=False)
    created_by_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(default=utcnow)

    members: Mapped[list["ChannelMember"]] = relationship(
        back_populates="channel", cascade="all, delete-orphan"
    )

    @property
    def is_conversation(self) -> bool:
        """True for direct messages (1-1 or group)."""
        return self.kind in (ChannelKind.dm, ChannelKind.group_dm)


class ChannelMember(Base):
    __tablename__ = "channel_members"
    __table_args__ = (UniqueConstraint("channel_id", "user_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    channel_id: Mapped[int] = mapped_column(
        ForeignKey("channels.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    joined_at: Mapped[datetime] = mapped_column(default=utcnow)
    # Read marker: a message is unread when created_at > last_read_at.
    # Timestamp-based on purpose — imported messages get recent ids but old
    # dates, so an id-based marker would flag years of history as unread.
    last_read_at: Mapped[datetime | None] = mapped_column()

    channel: Mapped[Channel] = relationship(back_populates="members")
    user: Mapped[User] = relationship()
