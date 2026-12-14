"""Slack workspace export (.zip) — the format produced by "Export data".

Layout: users.json, channels.json, groups.json (private), dms.json,
mpims.json, and one folder per conversation holding `AAAA-MM-JJ.json`
files (list of messages). Slack identifies messages by `ts` (epoch with
micro-seconds) and threads by `thread_ts` = the parent's `ts`; both are
reused as external ids so re-importing the same export is a no-op.
"""
import io
import json
import re
import zipfile
from typing import Any

from app.importers.base import (
    ImportDocument,
    ImportedChannel,
    ImportedFile,
    ImportedMessage,
    ImportedReaction,
    ImportedUser,
    ImportParseError,
)
from app.importers.dates import parse_datetime

# System events that are not conversation content.
SKIPPED_SUBTYPES = {
    "channel_join", "channel_leave", "channel_topic", "channel_purpose",
    "channel_name", "channel_archive", "channel_unarchive", "group_join",
    "group_leave", "group_topic", "group_purpose", "group_name",
    "group_archive", "group_unarchive", "pinned_item", "unpinned_item",
    "bot_add", "bot_remove", "tombstone", "joiner_notification",
}

# Most frequent Slack reaction names → unicode (others kept as ":name:").
EMOJI = {
    "+1": "👍", "thumbsup": "👍", "-1": "👎", "thumbsdown": "👎", "heart": "❤️",
    "joy": "😂", "smile": "😄", "slightly_smiling_face": "🙂", "grinning": "😀",
    "tada": "🎉", "pray": "🙏", "clap": "👏", "fire": "🔥", "eyes": "👀",
    "white_check_mark": "✅", "heavy_check_mark": "✔️", "raised_hands": "🙌",
    "rocket": "🚀", "100": "💯", "ok_hand": "👌", "thinking_face": "🤔",
    "wave": "👋", "muscle": "💪", "sweat_smile": "😅", "cry": "😢",
    "x": "❌", "warning": "⚠️", "star": "⭐", "sunglasses": "😎", "wink": "😉",
}

_USER_REF = re.compile(r"<@([UW][A-Z0-9]+)(?:\|[^>]*)?>")
_CHANNEL_REF = re.compile(r"<#[CG][A-Z0-9]+\|([^>]*)>")
_LINK_LABEL = re.compile(r"<((?:https?|mailto):[^|>]+)\|([^>]+)>")
_LINK = re.compile(r"<((?:https?|mailto):[^>]+)>")
_SPECIAL = re.compile(r"<!(channel|here|everyone)(?:\|[^>]*)?>")


def emoji_for(name: str) -> str:
    base = name.split("::")[0]  # skin tones: "+1::skin-tone-2"
    return EMOJI.get(base, f":{base}:")


def _load(zf: zipfile.ZipFile, path: str) -> Any:
    try:
        with zf.open(path) as handle:
            return json.loads(handle.read().decode("utf-8-sig"))
    except KeyError:
        return None
    except (json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ImportParseError(f"{path} : JSON invalide ({exc}).") from exc


def convert_text(text: str) -> str:
    """Slack mrkdwn → Hiwar text. User refs become `<@slack:Uxxx>` markers,
    resolved to `<@hiwar_id>` by the import service once users exist."""
    text = _USER_REF.sub(lambda m: f"<@slack:{m.group(1)}>", text)
    text = _CHANNEL_REF.sub(lambda m: f"#{m.group(1)}", text)
    text = _LINK_LABEL.sub(lambda m: f"{m.group(2)} ({m.group(1)})", text)
    text = _LINK.sub(lambda m: m.group(1), text)
    text = _SPECIAL.sub(lambda m: f"@{m.group(1)}", text)
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&amp;", "&")


def parse(data: bytes) -> ImportDocument:
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise ImportParseError("Archive ZIP invalide.") from exc

    names = zf.namelist()
    # Exports are sometimes re-zipped inside a top folder: detect the prefix.
    users_path = next((n for n in names if n.endswith("users.json")), None)
    prefix = users_path[: -len("users.json")] if users_path else ""

    doc = ImportDocument()
    files = _file_index(names)
    for raw in _load(zf, f"{prefix}users.json") or []:
        profile = raw.get("profile") or {}
        doc.users[raw["id"]] = ImportedUser(
            key=raw["id"],
            email=profile.get("email") or None,
            display_name=profile.get("display_name") or raw.get("name") or raw["id"],
            full_name=profile.get("real_name") or raw.get("real_name"),
        )

    specs: list[tuple[str, str, dict[str, Any]]] = []
    for file_name, kind in (
        ("channels.json", "public"), ("groups.json", "private"),
        ("dms.json", "dm"), ("mpims.json", "group_dm"),
    ):
        for raw in _load(zf, f"{prefix}{file_name}") or []:
            specs.append((file_name, kind, raw))
    if not specs:
        raise ImportParseError("Export Slack non reconnu (channels.json introuvable).")

    for _file_name, kind, raw in specs:
        # Public/private channels are stored by name, DMs by id.
        folder = raw.get("name") if kind in ("public", "private", "group_dm") else raw.get("id")
        if kind == "group_dm" and not any(n.startswith(f"{prefix}{folder}/") for n in names):
            folder = raw.get("id")
        members = [str(m) for m in raw.get("members") or []]
        if kind == "dm" and len(set(members)) == 1:
            members = members * 2  # self-DM: treated as a regular 1-1 below
        channel = ImportedChannel(
            name=raw.get("name") if kind in ("public", "private") else None,
            kind="dm" if kind == "dm" and len(set(members)) <= 2 else kind,
            topic=(raw.get("topic") or {}).get("value") or None,
            description=(raw.get("purpose") or {}).get("value") or None,
            is_archived=bool(raw.get("is_archived")),
            created_at=parse_datetime(raw["created"]) if raw.get("created") else None,
            member_keys=sorted(set(members)),
        )
        day_files = sorted(n for n in names if n.startswith(f"{prefix}{folder}/") and n.endswith(".json"))
        for day_file in day_files:
            for raw_msg in _load(zf, day_file) or []:
                _message(doc, channel, raw_msg, day_file, zf, files)
        doc.channels.append(channel)
    return doc


_FILE_ID = re.compile(r"^F[A-Z0-9]{6,}$")


def _file_index(names: list[str]) -> dict[str, str]:
    """Slack file id → archive entry. Exports that include files store them
    as `__uploads/<file id>/<name>` (any folder level is accepted)."""
    index: dict[str, str] = {}
    for name in names:
        parts = name.split("/")
        if len(parts) >= 2 and parts[-1] and _FILE_ID.match(parts[-2]):
            index.setdefault(parts[-2], name)
    return index


def _files(
    raw: dict[str, Any], zf: zipfile.ZipFile, index: dict[str, str]
) -> tuple[list[ImportedFile], list[str]]:
    """Files found in the archive, and names of the ones that are not
    (metadata only: kept as a "📎 name" line in the message text)."""
    found: list[ImportedFile] = []
    missing: list[str] = []
    for f in raw.get("files") or []:
        name = str(f.get("name") or f.get("title") or "fichier")
        entry = index.get(str(f.get("id") or ""))
        if entry is None:
            missing.append(name)
            continue
        with zf.open(entry) as handle:
            found.append(ImportedFile(filename=name, content_type=f.get("mimetype"), data=handle.read()))
    return found, missing


def _message(
    doc: ImportDocument,
    channel: ImportedChannel,
    raw: dict[str, Any],
    origin: str,
    zf: zipfile.ZipFile,
    files_index: dict[str, str],
) -> None:
    if raw.get("type") != "message" or raw.get("subtype") in SKIPPED_SUBTYPES:
        return
    ts = raw.get("ts")
    if not ts:
        doc.warnings.append(f"{origin} : message sans « ts » ignoré.")
        return
    author = raw.get("user")
    if not author:
        # Bots and integrations: one placeholder per bot name.
        bot_name = raw.get("username") or (raw.get("bot_profile") or {}).get("name") or "bot"
        author = f"bot:{bot_name}"
        doc.users.setdefault(author, ImportedUser(key=author, display_name=str(bot_name)))
    elif author not in doc.users and raw.get("user_profile"):
        profile = raw["user_profile"]
        doc.users[author] = ImportedUser(
            key=author,
            display_name=profile.get("display_name") or profile.get("name") or author,
            full_name=profile.get("real_name"),
        )
    content = convert_text(raw.get("text") or "")
    files, missing = _files(raw, zf, files_index)
    for name in missing:
        content += f"\n📎 {name}"
    edited = raw.get("edited") or {}
    edited_at = parse_datetime(edited["ts"]) if edited.get("ts") else None
    thread_ts = raw.get("thread_ts")
    channel.messages.append(
        ImportedMessage(
            author_key=str(author),
            content=content.strip(),
            created_at=parse_datetime(ts),
            external_id=f"slack:{ts}",
            updated_at=edited_at,
            edited_at=edited_at,
            thread_parent_id=f"slack:{thread_ts}" if thread_ts and thread_ts != ts else None,
            reactions=[
                ImportedReaction(emoji=emoji_for(r["name"]), user_keys=[str(u) for u in r.get("users") or []])
                for r in raw.get("reactions") or []
                if r.get("name")
            ],
            pinned=bool(raw.get("pinned_to")),
            files=files,
        )
    )
