"""CSV history: one row = one message.

Required columns: channel, author_email, content, created_at.
Optional: author_name, updated_at, edited_at, external_id,
parent_external_id, channel_kind (public|private).
Delimiter auto-detected among `,` `;` and tab; UTF-8 (BOM ok) or Latin-1.
"""
import csv
import io

from app.importers.base import ImportDocument, ImportedChannel, ImportedMessage, ImportParseError
from app.importers.dates import parse_datetime, parse_optional

REQUIRED = ("channel", "author_email", "content", "created_at")


def _decode(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("latin-1")


def parse(data: bytes) -> ImportDocument:
    text = _decode(data)
    if not text.strip():
        raise ImportParseError("Le fichier CSV est vide.")
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h.strip().lower() for h in (reader.fieldnames or [])]
    missing = [c for c in REQUIRED if c not in headers]
    if missing:
        raise ImportParseError(f"Colonnes obligatoires manquantes : {', '.join(missing)}.")

    doc = ImportDocument()
    channels: dict[str, ImportedChannel] = {}
    for line_no, raw in enumerate(reader, start=2):
        row = {(k or "").strip().lower(): (v or "").strip() for k, v in raw.items()}
        channel_name = row.get("channel", "").lstrip("#")
        author = row.get("author_email", "")
        if not channel_name or not author:
            doc.warnings.append(f"Ligne {line_no} : canal ou auteur manquant, ignorée.")
            continue
        try:
            created_at = parse_datetime(row.get("created_at"))
            updated_at = parse_optional(row.get("updated_at"))
            edited_at = parse_optional(row.get("edited_at"))
        except ValueError as exc:
            doc.warnings.append(f"Ligne {line_no} : {exc}, ignorée.")
            continue
        kind = row.get("channel_kind") or "public"
        if kind not in ("public", "private"):
            doc.warnings.append(f"Ligne {line_no} : channel_kind « {kind} » inconnu, « public » utilisé.")
            kind = "public"
        channel = channels.get(channel_name)
        if channel is None:
            channel = ImportedChannel(name=channel_name, kind=kind)
            channels[channel_name] = channel
            doc.channels.append(channel)
        user = doc.user(author)
        if row.get("author_name") and not user.display_name:
            user.display_name = row["author_name"]
        channel.messages.append(
            ImportedMessage(
                author_key=author,
                content=row.get("content", ""),
                created_at=created_at,
                external_id=row.get("external_id") or None,
                updated_at=updated_at,
                edited_at=edited_at,
                thread_parent_id=row.get("parent_external_id") or None,
            )
        )
    if not doc.channels:
        raise ImportParseError("Aucun message valide dans le fichier CSV.")
    return doc
