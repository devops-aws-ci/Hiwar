"""History import: original dates, idempotency, dry run, JSON / CSV / Slack."""
import io
import json
import zipfile

from app.models import Message, MessageSource, User

NATIVE = {
    "users": [{"key": "zoe", "email": "zoe@old.corp", "display_name": "Zoé"}],
    "channels": [
        {
            "name": "Projet Phoenix",
            "kind": "public",
            "topic": "Archive 2019",
            "messages": [
                {
                    "id": "m1",
                    "author": "zoe",
                    "content": "Lancement du projet, bienvenue <@alice@hiwar.app> !",
                    "created_at": "2019-03-04T09:15:00+01:00",
                    "updated_at": "2019-03-04T10:00:00Z",
                    "edited_at": "2019-03-04T10:00:00Z",
                    "reactions": [{"emoji": "🎉", "users": ["zoe", "alice@hiwar.app"]}],
                    "replies": [
                        {"id": "m2", "author": "alice@hiwar.app", "content": "Merci !",
                         "created_at": "2019-03-04T09:20:00Z"},
                    ],
                },
                {"id": "m3", "author": "ghost@old.corp", "author_name": "Fantôme",
                 "content": "Dernier message", "created_at": "04/03/2019 18:00"},
            ],
        },
        {"kind": "dm", "members": ["zoe", "alice@hiwar.app"], "messages": [
            {"id": "d1", "author": "zoe", "content": "Petit message privé", "created_at": 1551690000},
        ]},
    ],
}


def _import(client, headers, ws_id, name, data, **form):
    return client.post(
        f"/api/workspaces/{ws_id}/imports",
        headers=headers,
        files={"file": (name, data, "application/octet-stream")},
        data={k: str(v).lower() if isinstance(v, bool) else v for k, v in form.items()},
    )


def test_native_json_import_keeps_original_dates(client, db, workspace, auth_headers):
    r = _import(client, auth_headers, workspace["id"], "export.json", json.dumps(NATIVE).encode())
    assert r.status_code == 201, r.text
    batch = r.json()
    assert batch["status"] == "completed"
    assert batch["stats"] == {
        "channels_created": 2, "users_created": 2, "messages_created": 3,
        "replies_created": 1, "messages_skipped": 0, "reactions_created": 2, "orphan_replies": 0, "attachments_created": 0,
    }
    assert batch["oldest_message_at"] == "2019-03-04T08:15:00Z"

    m1 = db.query(Message).filter_by(external_id="m1").one()
    assert m1.created_at.isoformat() == "2019-03-04T08:15:00"  # +01:00 → UTC
    assert m1.updated_at.isoformat() == "2019-03-04T10:00:00"
    assert m1.edited_at is not None
    assert m1.source == MessageSource.imported and m1.reply_count == 1
    alice = db.query(User).filter_by(email="alice@hiwar.app").one()
    assert f"<@{alice.id}>" in m1.content  # email mention resolved to a Hiwar id
    zoe = db.query(User).filter_by(email="zoe@old.corp").one()
    assert zoe.is_imported and zoe.hashed_password is None and zoe.display_name == "Zoé"

    channels = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers).json()
    phoenix = next(c for c in channels if c["name"] == "projet-phoenix")
    assert phoenix["unread_count"] == 0 and phoenix["is_member"]
    page = client.get(f"/api/channels/{phoenix['id']}/messages", headers=auth_headers).json()
    assert [i["content"] for i in page["items"]][1] == "Dernier message"
    first = page["items"][0]
    assert first["created_at"] == "2019-03-04T08:15:00Z"
    assert first["source"] == "imported" and first["imported_at"] is not None
    assert first["reactions"][0]["count"] == 2
    thread = client.get(f"/api/messages/{first['id']}/thread", headers=auth_headers).json()
    assert thread["replies"][0]["content"] == "Merci !"
    dm = next(c for c in channels if c["kind"] == "dm")
    assert {u["display_name"] for u in dm["dm_users"]} == {"Alice", "Zoé"}


def test_reimport_is_idempotent(client, db, workspace, auth_headers):
    data = json.dumps(NATIVE).encode()
    _import(client, auth_headers, workspace["id"], "export.json", data)
    again = _import(client, auth_headers, workspace["id"], "export.json", data).json()
    assert again["stats"]["messages_created"] == 0
    assert again["stats"]["replies_created"] == 0
    assert again["stats"]["messages_skipped"] == 4
    assert again["stats"]["channels_created"] == 0
    assert db.query(Message).count() == 4


def test_dry_run_writes_nothing(client, db, workspace, auth_headers):
    r = _import(client, auth_headers, workspace["id"], "export.json", json.dumps(NATIVE).encode(), dry_run=True)
    assert r.json()["status"] == "dry_run"
    assert r.json()["stats"]["messages_created"] == 3
    assert db.query(Message).count() == 0
    assert db.query(User).filter_by(email="zoe@old.corp").first() is None
    log = client.get(f"/api/workspaces/{workspace['id']}/imports", headers=auth_headers).json()
    assert [b["status"] for b in log] == ["dry_run"]


def test_only_admins_can_import(client, workspace, other_auth_headers):
    r = _import(client, other_auth_headers, workspace["id"], "x.json", b"{}")
    assert r.status_code == 403
    assert client.get(f"/api/workspaces/{workspace['id']}/imports", headers=other_auth_headers).status_code == 403


def test_invalid_file_is_logged(client, workspace, auth_headers):
    r = _import(client, auth_headers, workspace["id"], "x.json", b"{not json")
    assert r.status_code == 422
    assert "JSON invalide" in r.json()["detail"]
    log = client.get(f"/api/workspaces/{workspace['id']}/imports", headers=auth_headers).json()
    assert log[0]["status"] == "failed"
    assert _import(client, auth_headers, workspace["id"], "x.pdf", b"x").status_code == 422


def test_csv_import_semicolon_french_dates(client, db, workspace, auth_headers):
    csv_data = (
        "channel;author_email;author_name;content;created_at;edited_at;external_id;parent_external_id\n"
        "support;sam@old.corp;Sam;Ticket ouvert;15/06/2018 08:30;;t1;\n"
        "support;alice@hiwar.app;;Je regarde;15/06/2018 08:45;15/06/2018 09:00;t2;t1\n"
        "support;sam@old.corp;Sam;Réponse orpheline;15/06/2018 10:00;;t3;inconnu\n"
        "support;sam@old.corp;Sam;Date cassée;demain;;t4;\n"
    ).encode("utf-8")
    batch = _import(client, auth_headers, workspace["id"], "hist.csv", csv_data).json()
    assert batch["stats"]["messages_created"] == 2  # t1 + orphan t3 promoted
    assert batch["stats"]["replies_created"] == 1
    assert batch["stats"]["orphan_replies"] == 1
    assert any("Ligne 5" in e for e in batch["errors"])
    t2 = db.query(Message).filter_by(external_id="t2").one()
    assert t2.created_at.isoformat() == "2018-06-15T08:45:00"
    assert t2.edited_at.isoformat() == "2018-06-15T09:00:00"


def test_csv_without_ids_uses_fingerprint(client, db, workspace, auth_headers):
    csv_data = b"channel,author_email,content,created_at\ngeneral,x@y.fr,Salut,2017-01-01T10:00:00Z\n"
    _import(client, auth_headers, workspace["id"], "a.csv", csv_data)
    again = _import(client, auth_headers, workspace["id"], "a.csv", csv_data).json()
    assert again["stats"]["messages_skipped"] == 1
    assert db.query(Message).count() == 1


def _slack_zip() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("users.json", json.dumps([
            {"id": "U1", "name": "lea", "profile": {"email": "lea@old.corp", "display_name": "Léa", "real_name": "Léa B"}},
            {"id": "U2", "name": "tom", "profile": {"real_name": "Tom"}},
        ]))
        zf.writestr("channels.json", json.dumps([
            {"id": "C1", "name": "dev", "created": 1500000000, "members": ["U1", "U2"],
             "topic": {"value": "Le dev"}, "purpose": {"value": ""}},
        ]))
        zf.writestr("dms.json", json.dumps([{"id": "D1", "created": 1500000000, "members": ["U1", "U2"]}]))
        zf.writestr("dev/2017-07-14.json", json.dumps([
            {"type": "message", "subtype": "channel_join", "user": "U2", "text": "a rejoint", "ts": "1500000001.000100"},
            {"type": "message", "user": "U1", "text": "Bonjour <@U2>, voir <https://x.fr|le doc> &amp; <#C1|dev>",
             "ts": "1500000100.000200", "thread_ts": "1500000100.000200", "reply_count": 1,
             "edited": {"user": "U1", "ts": "1500000200.000000"},
             "reactions": [{"name": "+1", "users": ["U2"], "count": 1}, {"name": "partyparrot", "users": ["U1"], "count": 1}]},
            {"type": "message", "user": "U2", "text": "OK", "ts": "1500000300.000300", "thread_ts": "1500000100.000200"},
            {"type": "message", "subtype": "bot_message", "username": "CI", "text": "Build vert", "ts": "1500000400.000400",
             "files": [{"name": "rapport.pdf"}]},
        ]))
        zf.writestr("D1/2017-07-15.json", json.dumps([
            {"type": "message", "user": "U2", "text": "privé", "ts": "1500100000.000100"},
        ]))
    return buffer.getvalue()


def test_slack_export_import(client, db, workspace, auth_headers):
    r = _import(client, auth_headers, workspace["id"], "slack-export.zip", _slack_zip())
    assert r.status_code == 201, r.text
    stats = r.json()["stats"]
    assert stats["messages_created"] == 3 and stats["replies_created"] == 1
    assert stats["users_created"] == 3  # Léa, Tom (placeholder email), CI bot
    parent = db.query(Message).filter_by(external_id="slack:1500000100.000200").one()
    tom = db.query(User).filter(User.email.like("u2@%")).one()
    assert parent.content == f"Bonjour <@{tom.id}>, voir le doc (https://x.fr) & #dev"
    assert parent.created_at.isoformat() == "2017-07-14T02:41:40.000200"
    assert parent.edited_at is not None and parent.reply_count == 1
    emojis = sorted(r.emoji for r in parent.reactions)
    assert emojis == [":partyparrot:", "👍"]
    bot_msg = db.query(Message).filter_by(external_id="slack:1500000400.000400").one()
    assert "📎 rapport.pdf" in bot_msg.content
    again = _import(client, auth_headers, workspace["id"], "slack-export.zip", _slack_zip()).json()
    assert again["stats"]["messages_created"] == 0 and again["stats"]["messages_skipped"] == 4


def test_imported_user_can_claim_account(client, workspace, auth_headers):
    _import(client, auth_headers, workspace["id"], "export.json", json.dumps(NATIVE).encode())
    r = client.post("/api/auth/register",
                    json={"email": "zoe@old.corp", "password": "zoe-password-1", "display_name": "Zoé"})
    assert r.status_code == 201
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    spaces = client.get("/api/workspaces", headers=headers).json()
    assert [s["id"] for s in spaces] == [workspace["id"]]


def _slack_zip_with_files() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        zf.writestr("users.json", json.dumps([{"id": "U1", "name": "lea", "profile": {"display_name": "Léa"}}]))
        zf.writestr("channels.json", json.dumps([{"id": "C1", "name": "docs", "members": ["U1"]}]))
        zf.writestr("docs/2018-01-02.json", json.dumps([
            {"type": "message", "user": "U1", "text": "Le plan", "ts": "1514888000.000100",
             "files": [
                 {"id": "F0AAAAAAA", "name": "plan.png", "mimetype": "image/png"},
                 {"id": "F0BBBBBBB", "name": "piege.html", "mimetype": "text/html"},
                 {"id": "F0CCCCCCC", "name": "absent.pdf"},
             ]},
        ]))
        zf.writestr("__uploads/F0AAAAAAA/plan.png", b"\x89PNG fake")
        zf.writestr("__uploads/F0BBBBBBB/piege.html", b"<script>")
    return buffer.getvalue()


def test_slack_files_become_attachments(client, db, workspace, auth_headers):
    from app.core.config import get_settings
    from app.models import Attachment

    uploads = get_settings().upload_path / str(workspace["id"])
    before = set(uploads.glob("*")) if uploads.exists() else set()
    dry = _import(client, auth_headers, workspace["id"], "s.zip", _slack_zip_with_files(), dry_run="true").json()
    assert dry["stats"]["attachments_created"] == 1
    # A dry run never writes to the uploads dir.
    assert (set(uploads.glob("*")) if uploads.exists() else set()) == before

    batch = _import(client, auth_headers, workspace["id"], "s.zip", _slack_zip_with_files()).json()
    assert batch["stats"]["attachments_created"] == 1
    assert any("piege.html" in e for e in batch["errors"])
    msg = db.query(Message).filter_by(external_id="slack:1514888000.000100").one()
    # Files absent from the archive or refused stay visible as text.
    assert "📎 absent.pdf" in msg.content and "📎 piege.html" in msg.content
    assert "plan.png" not in msg.content
    att = db.query(Attachment).filter_by(message_id=msg.id).one()
    assert att.filename == "plan.png" and att.created_at == msg.created_at
    channel_id = msg.channel_id
    page = client.get(f"/api/channels/{channel_id}/messages", headers=auth_headers).json()
    served = page["items"][0]["attachments"][0]
    assert served["is_image"] and client.get(served["url"]).content == b"\x89PNG fake"
    # Re-import: message skipped, no duplicate file.
    again = _import(client, auth_headers, workspace["id"], "s.zip", _slack_zip_with_files()).json()
    assert again["stats"]["attachments_created"] == 0
