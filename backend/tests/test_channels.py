"""Channels: creation, visibility, membership, archive, direct messages."""


def _create(client, headers, ws_id, name, kind="public"):
    return client.post(
        f"/api/workspaces/{ws_id}/channels", headers=headers, json={"name": name, "kind": kind}
    )


def test_create_normalizes_name(client, workspace, auth_headers):
    r = _create(client, auth_headers, workspace["id"], "#Équipe  Dév !")
    assert r.status_code == 201
    assert r.json()["name"] == "equipe-dev"
    assert r.json()["is_member"] and r.json()["member_count"] == 1
    assert _create(client, auth_headers, workspace["id"], "equipe-dev").status_code == 409
    assert _create(client, auth_headers, workspace["id"], "!!!").status_code == 422


def test_public_browse_join_leave(client, workspace, auth_headers, other_auth_headers):
    ch = _create(client, auth_headers, workspace["id"], "random").json()
    browse = client.get(
        f"/api/workspaces/{workspace['id']}/channels/browse", headers=other_auth_headers
    ).json()
    assert {c["name"] for c in browse} == {"general", "random"}
    # Bob can read a public channel without joining it...
    assert client.get(f"/api/channels/{ch['id']}", headers=other_auth_headers).status_code == 200
    r = client.post(f"/api/channels/{ch['id']}/join", headers=other_auth_headers)
    assert r.json()["is_member"] and r.json()["member_count"] == 2
    assert client.post(f"/api/channels/{ch['id']}/leave", headers=other_auth_headers).status_code == 204


def test_cannot_leave_general(client, general, auth_headers):
    r = client.post(f"/api/channels/{general['id']}/leave", headers=auth_headers)
    assert r.status_code == 422


def test_private_channel_visibility(client, workspace, auth_headers, other_auth_headers):
    ch = _create(client, auth_headers, workspace["id"], "secret", "private").json()
    browse = client.get(
        f"/api/workspaces/{workspace['id']}/channels/browse", headers=other_auth_headers
    ).json()
    assert "secret" not in {c["name"] for c in browse}
    assert client.get(f"/api/channels/{ch['id']}", headers=other_auth_headers).status_code == 404
    assert client.post(f"/api/channels/{ch['id']}/join", headers=other_auth_headers).status_code == 404
    bob = client.get("/api/auth/me", headers=other_auth_headers).json()
    r = client.post(
        f"/api/channels/{ch['id']}/members", headers=auth_headers, json={"user_ids": [bob["id"]]}
    )
    assert r.json()["member_count"] == 2
    assert client.get(f"/api/channels/{ch['id']}", headers=other_auth_headers).status_code == 200
    members = client.get(f"/api/channels/{ch['id']}/members", headers=other_auth_headers).json()
    assert [m["display_name"] for m in members] == ["Alice", "Bob"]


def test_cannot_add_non_workspace_member(client, workspace, auth_headers, third_auth_headers):
    ch = _create(client, auth_headers, workspace["id"], "proj").json()
    carol = client.get("/api/auth/me", headers=third_auth_headers).json()
    r = client.post(
        f"/api/channels/{ch['id']}/members", headers=auth_headers, json={"user_ids": [carol["id"]]}
    )
    assert r.status_code == 422


def test_update_and_archive(client, workspace, auth_headers, other_auth_headers):
    ch = _create(client, auth_headers, workspace["id"], "projet-x").json()
    r = client.patch(f"/api/channels/{ch['id']}", headers=auth_headers, json={"topic": "Lancement"})
    assert r.json()["topic"] == "Lancement"
    client.post(f"/api/channels/{ch['id']}/join", headers=other_auth_headers)
    # Bob (plain member, not creator) cannot archive.
    r = client.post(f"/api/channels/{ch['id']}/archive", headers=other_auth_headers, json={})
    assert r.status_code == 403
    r = client.post(f"/api/channels/{ch['id']}/archive", headers=auth_headers, json={})
    assert r.json()["is_archived"] is True
    # Archived channels are read-only.
    r = client.patch(f"/api/channels/{ch['id']}", headers=auth_headers, json={"topic": "x"})
    assert r.status_code == 403


def test_direct_messages(client, workspace, auth_headers, other_auth_headers):
    bob = client.get("/api/auth/me", headers=other_auth_headers).json()
    url = f"/api/workspaces/{workspace['id']}/dms"
    dm = client.post(url, headers=auth_headers, json={"user_ids": [bob["id"]]}).json()
    assert dm["kind"] == "dm" and dm["name"] is None
    assert {u["display_name"] for u in dm["dm_users"]} == {"Alice", "Bob"}
    # Same pair from the other side → same conversation.
    alice = client.get("/api/auth/me", headers=auth_headers).json()
    again = client.post(url, headers=other_auth_headers, json={"user_ids": [alice["id"]]}).json()
    assert again["id"] == dm["id"]
    sidebar = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=other_auth_headers).json()
    assert dm["id"] in {c["id"] for c in sidebar}
    r = client.post(url, headers=auth_headers, json={"user_ids": [alice["id"]]})
    assert r.status_code == 422


def test_group_dm_requires_workspace_members(client, workspace, auth_headers, third_auth_headers):
    carol = client.get("/api/auth/me", headers=third_auth_headers).json()
    r = client.post(
        f"/api/workspaces/{workspace['id']}/dms", headers=auth_headers, json={"user_ids": [carol["id"]]}
    )
    assert r.status_code == 422
