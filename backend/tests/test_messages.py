"""Messages: posting, chronological paging, threads, edits, reactions, unread."""
from datetime import datetime, timedelta

from app.models import Message, MessageSource


def _post(client, headers, channel_id, content):
    r = client.post(f"/api/channels/{channel_id}/messages", headers=headers, json={"content": content})
    assert r.status_code == 201, r.text
    return r.json()


def _me(client, headers):
    return client.get("/api/auth/me", headers=headers).json()


def test_post_and_list(client, general, auth_headers, other_auth_headers):
    m = _post(client, auth_headers, general["id"], "  Bonjour l'équipe  ")
    assert m["content"] == "Bonjour l'équipe"
    assert m["user"]["display_name"] == "Alice"
    assert m["source"] == "native" and m["imported_at"] is None
    page = client.get(f"/api/channels/{general['id']}/messages", headers=other_auth_headers).json()
    assert [i["id"] for i in page["items"]] == [m["id"]]
    assert page["has_more_before"] is False


def test_empty_message_rejected(client, general, auth_headers):
    r = client.post(f"/api/channels/{general['id']}/messages", headers=auth_headers, json={"content": "  "})
    assert r.status_code == 422


def test_non_member_cannot_post_in_public(client, workspace, auth_headers, other_auth_headers):
    ch = client.post(
        f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers, json={"name": "dev"}
    ).json()
    r = client.post(f"/api/channels/{ch['id']}/messages", headers=other_auth_headers, json={"content": "x"})
    assert r.status_code == 403
    # ...but can read it.
    assert client.get(f"/api/channels/{ch['id']}/messages", headers=other_auth_headers).status_code == 200


def test_chronological_paging_uses_created_at_not_id(client, db, general, auth_headers):
    """Imported messages (high ids, old dates) must sort by date."""
    alice = _me(client, auth_headers)
    recent = _post(client, auth_headers, general["id"], "récent")
    base = datetime(2020, 1, 1, 9, 0)
    for i in range(5):
        db.add(Message(channel_id=general["id"], user_id=alice["id"], content=f"ancien {i}",
                       created_at=base + timedelta(minutes=i), updated_at=base,
                       source=MessageSource.imported, external_id=f"x{i}"))
    db.commit()
    url = f"/api/channels/{general['id']}/messages"
    page = client.get(url, headers=auth_headers, params={"limit": 3}).json()
    assert [i["content"] for i in page["items"]] == ["ancien 3", "ancien 4", "récent"]
    assert page["has_more_before"] is True
    older = client.get(url, headers=auth_headers, params={"limit": 3, "before": page["before_cursor"]}).json()
    assert [i["content"] for i in older["items"]] == ["ancien 0", "ancien 1", "ancien 2"]
    assert older["has_more_before"] is False
    newer = client.get(url, headers=auth_headers, params={"limit": 10, "after": older["after_cursor"]}).json()
    assert [i["content"] for i in newer["items"]] == ["ancien 3", "ancien 4", "récent"]
    assert recent["id"] < page["items"][0]["id"]  # ids are NOT chronological here
    assert client.get(url, headers=auth_headers, params={"before": "garbage"}).status_code == 422


def test_edit_and_delete(client, general, auth_headers, other_auth_headers):
    m = _post(client, auth_headers, general["id"], "typo")
    url = f"/api/messages/{m['id']}"
    assert client.patch(url, headers=other_auth_headers, json={"content": "hack"}).status_code == 403
    edited = client.patch(url, headers=auth_headers, json={"content": "corrigé"}).json()
    assert edited["content"] == "corrigé" and edited["edited_at"] is not None
    assert client.delete(url, headers=other_auth_headers).status_code == 403
    deleted = client.delete(url, headers=auth_headers).json()
    assert deleted["is_deleted"] and deleted["content"] == ""


def test_admin_can_moderate(client, general, auth_headers, other_auth_headers):
    m = _post(client, other_auth_headers, general["id"], "spam")
    assert client.delete(f"/api/messages/{m['id']}", headers=auth_headers).json()["is_deleted"]


def test_threads(client, general, auth_headers, other_auth_headers):
    parent = _post(client, auth_headers, general["id"], "Question ?")
    r1 = client.post(f"/api/messages/{parent['id']}/replies", headers=other_auth_headers, json={"content": "Réponse 1"})
    assert r1.status_code == 201 and r1.json()["parent_id"] == parent["id"]
    client.post(f"/api/messages/{parent['id']}/replies", headers=auth_headers, json={"content": "Réponse 2"})
    # Replies don't show in the channel timeline.
    page = client.get(f"/api/channels/{general['id']}/messages", headers=auth_headers).json()
    assert [i["id"] for i in page["items"]] == [parent["id"]]
    assert page["items"][0]["reply_count"] == 2
    thread = client.get(f"/api/messages/{parent['id']}/thread", headers=auth_headers).json()
    assert [r["content"] for r in thread["replies"]] == ["Réponse 1", "Réponse 2"]
    # No nested threads.
    r = client.post(f"/api/messages/{r1.json()['id']}/replies", headers=auth_headers, json={"content": "x"})
    assert r.status_code == 422
    # Deleting a reply decrements the counter.
    client.delete(f"/api/messages/{r1.json()['id']}", headers=other_auth_headers)
    thread = client.get(f"/api/messages/{parent['id']}/thread", headers=auth_headers).json()
    assert thread["parent"]["reply_count"] == 1


def test_reactions_toggle(client, general, auth_headers, other_auth_headers):
    m = _post(client, auth_headers, general["id"], "Livré !")
    url = f"/api/messages/{m['id']}/reactions"
    client.post(url, headers=auth_headers, json={"emoji": "🎉"})
    r = client.post(url, headers=other_auth_headers, json={"emoji": "🎉"}).json()
    assert r["reactions"] == [{"emoji": "🎉", "count": 2, "user_ids": [_me(client, auth_headers)["id"], _me(client, other_auth_headers)["id"]]}]
    r = client.post(url, headers=auth_headers, json={"emoji": "🎉"}).json()
    assert r["reactions"][0]["count"] == 1


def test_mentions(client, general, auth_headers, other_auth_headers, third_auth_headers):
    bob = _me(client, other_auth_headers)
    m = _post(client, auth_headers, general["id"], f"Salut <@{bob['id']}> !")
    assert m["mentions"] == [bob["id"]]
    carol = _me(client, third_auth_headers)  # not in the workspace
    r = client.post(
        f"/api/channels/{general['id']}/messages", headers=auth_headers,
        json={"content": f"<@{carol['id']}>"},
    )
    assert r.status_code == 422


def test_unread_counts(client, workspace, general, auth_headers, other_auth_headers):
    url = f"/api/workspaces/{workspace['id']}/channels"
    _post(client, auth_headers, general["id"], "un")
    _post(client, auth_headers, general["id"], "deux")
    bob_view = {c["id"]: c for c in client.get(url, headers=other_auth_headers).json()}
    assert bob_view[general["id"]]["unread_count"] == 2
    # The author has no unread message.
    alice_view = {c["id"]: c for c in client.get(url, headers=auth_headers).json()}
    assert alice_view[general["id"]]["unread_count"] == 0
    assert client.post(f"/api/channels/{general['id']}/read", headers=other_auth_headers).status_code == 204
    bob_view = {c["id"]: c for c in client.get(url, headers=other_auth_headers).json()}
    assert bob_view[general["id"]]["unread_count"] == 0


def test_imported_history_is_never_unread(client, db, workspace, general, other_auth_headers, auth_headers):
    alice = _me(client, auth_headers)
    db.add(Message(channel_id=general["id"], user_id=alice["id"], content="vieux",
                   created_at=datetime(2030, 1, 1), updated_at=datetime(2030, 1, 1),
                   source=MessageSource.imported, external_id="old"))
    db.commit()
    bob_view = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=other_auth_headers).json()
    assert bob_view[0]["unread_count"] == 0


def test_attachments(client, workspace, general, auth_headers, other_auth_headers):
    url = f"/api/workspaces/{workspace['id']}/attachments"
    up = client.post(url, headers=auth_headers, files={"file": ("photo.png", b"\x89PNG data", "image/png")})
    assert up.status_code == 201, up.text
    att = up.json()
    assert att["is_image"] and att["url"].startswith(f"/uploads/{workspace['id']}/")
    assert client.get(att["url"]).content == b"\x89PNG data"
    bad = client.post(url, headers=auth_headers, files={"file": ("x.html", b"<script>", "text/html")})
    assert bad.status_code == 422
    # Bob cannot use Alice's upload.
    r = client.post(f"/api/channels/{general['id']}/messages", headers=other_auth_headers,
                    json={"content": "", "attachment_ids": [att["id"]]})
    assert r.status_code == 422
    m = client.post(f"/api/channels/{general['id']}/messages", headers=auth_headers,
                    json={"content": "", "attachment_ids": [att["id"]]}).json()
    assert m["attachments"][0]["filename"] == "photo.png"
    # An attachment can only be linked once.
    r = client.post(f"/api/channels/{general['id']}/messages", headers=auth_headers,
                    json={"content": "x", "attachment_ids": [att["id"]]})
    assert r.status_code == 422


def test_unread_mention_counts(client, workspace, general, auth_headers, other_auth_headers):
    bob = _me(client, other_auth_headers)
    url = f"/api/workspaces/{workspace['id']}/channels"
    parent = _post(client, auth_headers, general["id"], f"salut <@{bob['id']}>")
    _post(client, auth_headers, general["id"], "sans mention")
    client.post(f"/api/channels/{general['id']}/messages", headers=auth_headers,
                json={"content": f"dans le fil <@{bob['id']}>", "parent_id": parent["id"]})
    bob_view = {c["id"]: c for c in client.get(url, headers=other_auth_headers).json()}
    assert bob_view[general["id"]]["mention_count"] == 2
    assert bob_view[general["id"]]["unread_count"] == 3
    client.post(f"/api/channels/{general['id']}/read", headers=other_auth_headers)
    bob_view = {c["id"]: c for c in client.get(url, headers=other_auth_headers).json()}
    assert bob_view[general["id"]]["mention_count"] == 0
