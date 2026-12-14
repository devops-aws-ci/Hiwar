"""Native Hiwar JSON archive (documented in docs/IMPORT.md).

{
  "users": [{"key": "u1", "email": "a@x.fr", "display_name": "Alice"}],
  "channels": [{
    "name": "general", "kind": "public", "topic": "…", "members": ["a@x.fr"],
    "messages": [{
      "id": "m1", "author": "a@x.fr", "author_name": "Alice",
      "content": "Bonjour <@b@x.fr>", "created_at": "2021-03-04T10:00:00Z",
      "updated_at": "…", "edited_at": "…",
      "reactions": [{"emoji": "👍", "users": ["b@x.fr"]}], "pinned": true,
      "replies": [ …same shape… ]          (or "thread_id": "<parent id>")
    }]
  }]
}
"""
import json
from typing import Any

from app.importers.base import (
    ImportDocument,
    ImportedChannel,
    ImportedMessage,
    ImportedReaction,
    ImportedUser,
    ImportParseError,
)
from app.importers.dates import parse_datetime, parse_optional

VALID_KINDS = {"public", "private", "dm", "group_dm"}


def parse(data: bytes) -> ImportDocument:
    try:
        root = json.loads(data.decode("utf-8-sig"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ImportParseError(f"JSON invalide : {exc}") from exc
    if not isinstance(root, dict) or not isinstance(root.get("channels"), list):
        raise ImportParseError("Le JSON doit contenir une liste « channels ».")

    doc = ImportDocument()
    for raw_user in root.get("users") or []:
        if not isinstance(raw_user, dict):
            continue
        key = str(raw_user.get("key") or raw_user.get("email") or "").strip()
        if not key:
            doc.warnings.append("Utilisateur sans « key » ni « email » ignoré.")
            continue
        doc.users[key] = ImportedUser(
            key=key,
            email=(raw_user.get("email") or None),
            display_name=raw_user.get("display_name") or raw_user.get("name"),
            full_name=raw_user.get("full_name"),
        )

    for index, raw_channel in enumerate(root["channels"]):
        if not isinstance(raw_channel, dict):
            doc.warnings.append(f"Canal n°{index + 1} ignoré (objet attendu).")
            continue
        doc.channels.append(_channel(doc, raw_channel, index))
    return doc


def _channel(doc: ImportDocument, raw: dict[str, Any], index: int) -> ImportedChannel:
    kind = str(raw.get("kind") or "public")
    if kind not in VALID_KINDS:
        raise ImportParseError(f"Canal n°{index + 1} : type « {kind} » inconnu.")
    name = raw.get("name")
    if kind in ("public", "private") and not name:
        raise ImportParseError(f"Canal n°{index + 1} : « name » obligatoire.")
    channel = ImportedChannel(
        name=str(name) if name else None,
        kind=kind,
        topic=raw.get("topic"),
        description=raw.get("description"),
        is_archived=bool(raw.get("is_archived", False)),
        created_at=_safe_date(doc, raw.get("created_at"), f"canal {name or index + 1}"),
        member_keys=[str(m) for m in raw.get("members") or []],
    )
    for raw_msg in raw.get("messages") or []:
        _collect(doc, channel, raw_msg, parent_id=None)
    return channel


def _collect(
    doc: ImportDocument, channel: ImportedChannel, raw: Any, parent_id: str | None
) -> None:
    label = f"#{channel.name or 'conversation'}"
    if not isinstance(raw, dict):
        doc.warnings.append(f"{label} : message ignoré (objet attendu).")
        return
    author = str(raw.get("author") or raw.get("author_email") or "").strip()
    if not author:
        doc.warnings.append(f"{label} : message sans auteur ignoré.")
        return
    try:
        created_at = parse_datetime(raw.get("created_at"))
        updated_at = parse_optional(raw.get("updated_at"))
        edited_at = parse_optional(raw.get("edited_at"))
    except ValueError as exc:
        doc.warnings.append(f"{label} : message ignoré ({exc}).")
        return
    user = doc.user(author)
    if raw.get("author_name") and not user.display_name:
        user.display_name = str(raw["author_name"])

    external_id = str(raw["id"]) if raw.get("id") is not None else None
    message = ImportedMessage(
        author_key=author,
        content=str(raw.get("content") or ""),
        created_at=created_at,
        external_id=external_id,
        updated_at=updated_at,
        edited_at=edited_at,
        thread_parent_id=parent_id or (str(raw["thread_id"]) if raw.get("thread_id") else None),
        reactions=[
            ImportedReaction(emoji=str(r.get("emoji")), user_keys=[str(u) for u in r.get("users") or []])
            for r in raw.get("reactions") or []
            if isinstance(r, dict) and r.get("emoji")
        ],
        pinned=raw.get("pinned") is True,
    )
    channel.messages.append(message)
    replies = raw.get("replies") or []
    if replies and external_id is None:
        doc.warnings.append(f"{label} : réponses ignorées (le message parent n'a pas d'« id »).")
        return
    for reply in replies:
        _collect(doc, channel, reply, parent_id=external_id)


def _safe_date(doc: ImportDocument, value: Any, label: str):
    try:
        return parse_optional(value)
    except ValueError as exc:
        doc.warnings.append(f"{label} : {exc}")
        return None
