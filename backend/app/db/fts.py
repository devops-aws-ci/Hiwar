"""SQLite FTS5 index over messages.content (backlog E10-2).

External-content table kept in sync by triggers, so every write path
(routes, history import, CLI) is indexed without application code.
`unicode61 remove_diacritics 2` makes search case- AND accent-insensitive
("equipe" finds "Équipe"). Created by migration 0005 (and by the test
fixtures); search falls back to LIKE when the table is absent (other DBs).

WARNING: a batch migration that rebuilds `messages` (SQLite "move and
copy") drops its triggers: such a migration must call `create_fts()` again.
"""
from sqlalchemy import Connection, text

FTS_TABLE = "messages_fts"

STATEMENTS = [
    f"""CREATE VIRTUAL TABLE IF NOT EXISTS {FTS_TABLE} USING fts5(
        content, content='messages', content_rowid='id',
        tokenize='unicode61 remove_diacritics 2')""",
    f"""CREATE TRIGGER IF NOT EXISTS messages_fts_ai AFTER INSERT ON messages BEGIN
        INSERT INTO {FTS_TABLE}(rowid, content) VALUES (new.id, new.content);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS messages_fts_ad AFTER DELETE ON messages BEGIN
        INSERT INTO {FTS_TABLE}({FTS_TABLE}, rowid, content) VALUES ('delete', old.id, old.content);
    END""",
    f"""CREATE TRIGGER IF NOT EXISTS messages_fts_au AFTER UPDATE OF content ON messages BEGIN
        INSERT INTO {FTS_TABLE}({FTS_TABLE}, rowid, content) VALUES ('delete', old.id, old.content);
        INSERT INTO {FTS_TABLE}(rowid, content) VALUES (new.id, new.content);
    END""",
]

DROP_STATEMENTS = [
    "DROP TRIGGER IF EXISTS messages_fts_au",
    "DROP TRIGGER IF EXISTS messages_fts_ad",
    "DROP TRIGGER IF EXISTS messages_fts_ai",
    f"DROP TABLE IF EXISTS {FTS_TABLE}",
]


def create_fts(connection: Connection) -> None:
    """Create the index + triggers and (re)index existing rows."""
    for statement in STATEMENTS:
        connection.execute(text(statement))
    connection.execute(text(f"INSERT INTO {FTS_TABLE}({FTS_TABLE}) VALUES ('rebuild')"))


def drop_fts(connection: Connection) -> None:
    for statement in DROP_STATEMENTS:
        connection.execute(text(statement))


def fts_available(connection: Connection) -> bool:
    if connection.dialect.name != "sqlite":
        return False
    return connection.execute(
        text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = :name"), {"name": FTS_TABLE}
    ).first() is not None


def match_query(terms: list[str]) -> str:
    """Every term must match as a word prefix: `"ter"* "mes"*`.

    Terms are quoted (FTS5 string syntax, `"` doubled) so user input can
    never inject FTS operators (AND/OR/NEAR, column filters, `-`…).
    """
    return " ".join('"' + t.replace('"', '""') + '"*' for t in terms)
