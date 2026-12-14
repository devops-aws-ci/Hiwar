"""messages full-text index (FTS5)

Revision ID: 0005_messages_fts
Revises: 0004_pins_saved
Create Date: 2026-12-14 23:30:00

"""
from typing import Sequence, Union

from alembic import op

from app.db.fts import create_fts, drop_fts

revision: str = "0005_messages_fts"
down_revision: Union[str, None] = "0004_pins_saved"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        create_fts(bind)


def downgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "sqlite":
        drop_fts(bind)
