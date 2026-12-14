"""Full-text-ish message search across the channels a user can read.

Every whitespace-separated term must match. With the SQLite FTS5 index
(app/db/fts.py, migration 0005) a term matches a word prefix, ignoring case
and accents; without it (other databases), a case-insensitive substring
(LIKE with escaped wildcards). Results are newest first.
"""
import re
from datetime import datetime

from sqlalchemy import and_, func, or_, select, text
from sqlalchemy.orm import Session

from app.core.time import to_naive_utc
from app.db.fts import FTS_TABLE, fts_available, match_query
from app.models import Channel, ChannelKind, ChannelMember, Message, User
from app.schemas.search import SearchHit, SearchResult
from app.services import message_service, workspace_service
from app.services.errors import ValidationError

MAX_TERMS = 8
_WORD = re.compile(r"[^\W_]")  # a letter or digit


def _escape(term: str) -> str:
    return term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


def search(
    db: Session,
    workspace_id: int,
    user: User,
    query: str,
    channel_id: int | None = None,
    author_id: int | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    limit: int = 30,
    offset: int = 0,
) -> SearchResult:
    workspace_service.get_membership(db, workspace_id, user)
    terms = [t for t in query.split() if t][:MAX_TERMS]
    if not terms:
        raise ValidationError("Saisissez au moins un mot à rechercher.")

    joined = select(ChannelMember.channel_id).where(ChannelMember.user_id == user.id)
    readable = select(Channel.id).where(
        Channel.workspace_id == workspace_id,
        or_(Channel.kind == ChannelKind.public, Channel.id.in_(joined)),
    )
    conditions = [
        Message.channel_id.in_(readable),
        Message.deleted_at.is_(None),
    ]
    # Punctuation-only terms ("%", "_") have no FTS token: substring match.
    word_terms = [t for t in terms if _WORD.search(t)]
    like_terms = terms
    if word_terms and fts_available(db.connection()):
        like_terms = [t for t in terms if not _WORD.search(t)]
        conditions.append(
            Message.id.in_(
                select(text("rowid")).select_from(text(FTS_TABLE)).where(
                    text(f"{FTS_TABLE} MATCH :fts_query")
                ).params(fts_query=match_query(word_terms))
            )
        )
    conditions.extend(
        func.lower(Message.content).like(f"%{_escape(t.lower())}%", escape="\\") for t in like_terms
    )
    if channel_id is not None:
        conditions.append(Message.channel_id == channel_id)
    if author_id is not None:
        conditions.append(Message.user_id == author_id)
    if date_from is not None:
        conditions.append(Message.created_at >= to_naive_utc(date_from))
    if date_to is not None:
        conditions.append(Message.created_at <= to_naive_utc(date_to))

    where = and_(*conditions)
    total = db.scalar(select(func.count()).select_from(Message).where(where)) or 0
    rows = list(
        db.scalars(
            select(Message)
            .where(where)
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(max(1, min(limit, 100)))
            .offset(max(0, offset))
        ).all()
    )
    channels = {
        c.id: c
        for c in db.scalars(select(Channel).where(Channel.id.in_({m.channel_id for m in rows}))).all()
    } if rows else {}
    serialized = message_service.serialize(db, rows)
    return SearchResult(
        total=total,
        items=[
            SearchHit(
                message=out,
                channel_id=out.channel_id,
                channel_name=channels[out.channel_id].name,
                channel_kind=channels[out.channel_id].kind,
            )
            for out in serialized
        ],
    )
