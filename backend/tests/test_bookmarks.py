"""Pins (shared per channel) and saved items (personal bookmarks)."""
import json

from tests.test_imports import NATIVE, _import


def _post(client, headers, channel_id, content):
    r = client.post(f"/api/channels/{channel_id}/messages", headers=headers, json={"content": content})
    assert r.status_code == 201, r.text
    return r.json()


def test_pin_unpin_and_list(client, general, auth_headers, other_auth_headers):
    first = _post(client, auth_headers, general["id"], "règles de l'équipe")
    second = _post(client, auth_headers, general["id"], "planning")
    r = client.post(f"/api/messages/{first['id']}/pin", headers=other_auth_headers)
    assert r.status_code == 200 and r.json()["pinned_at"] is not None
    assert r.json()["pinned_by_id"] is not None
    client.post(f"/api/messages/{second['id']}/pin", headers=auth_headers)
    # Pinning twice is idempotent.
    client.post(f"/api/messages/{second['id']}/pin", headers=auth_headers)
    pins = client.get(f"/api/channels/{general['id']}/pins", headers=other_auth_headers).json()
    assert {p["id"] for p in pins} == {first["id"], second["id"]}
    assert client.delete(f"/api/messages/{first['id']}/pin", headers=auth_headers).json()["pinned_at"] is None
    pins = client.get(f"/api/channels/{general['id']}/pins", headers=auth_headers).json()
    assert [p["id"] for p in pins] == [second["id"]]
    # Deleting a message unpins it.
    client.delete(f"/api/messages/{second['id']}", headers=auth_headers)
    assert client.get(f"/api/channels/{general['id']}/pins", headers=auth_headers).json() == []


def test_pin_requires_write_access(client, workspace, auth_headers, other_auth_headers):
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    m = _post(client, auth_headers, secret["id"], "chut")
    assert client.post(f"/api/messages/{m['id']}/pin", headers=other_auth_headers).status_code == 404
    assert client.get(f"/api/channels/{secret['id']}/pins", headers=other_auth_headers).status_code == 404
    client.post(f"/api/channels/{secret['id']}/archive", headers=auth_headers, json={"archived": True})
    assert client.post(f"/api/messages/{m['id']}/pin", headers=auth_headers).status_code == 403


def test_saved_items_are_personal(client, workspace, general, auth_headers, other_auth_headers):
    m = _post(client, auth_headers, general["id"], "à relire")
    url = f"/api/workspaces/{workspace['id']}/saved"
    assert client.post(f"/api/messages/{m['id']}/save", headers=other_auth_headers).status_code == 204
    assert client.post(f"/api/messages/{m['id']}/save", headers=other_auth_headers).status_code == 204
    items = client.get(url, headers=other_auth_headers).json()
    assert len(items) == 1 and items[0]["message"]["id"] == m["id"]
    assert items[0]["channel_name"] == "general" and items[0]["saved_at"].endswith("Z")
    assert client.get(url, headers=auth_headers).json() == []
    assert client.delete(f"/api/messages/{m['id']}/save", headers=other_auth_headers).status_code == 204
    assert client.get(url, headers=other_auth_headers).json() == []


def test_saved_items_hide_lost_access(client, workspace, auth_headers, other_auth_headers):
    me = client.get("/api/auth/me", headers=other_auth_headers).json()
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    client.post(f"/api/channels/{secret['id']}/members", headers=auth_headers, json={"user_ids": [me["id"]]})
    m = _post(client, auth_headers, secret["id"], "confidentiel")
    client.post(f"/api/messages/{m['id']}/save", headers=other_auth_headers)
    url = f"/api/workspaces/{workspace['id']}/saved"
    assert len(client.get(url, headers=other_auth_headers).json()) == 1
    client.post(f"/api/channels/{secret['id']}/leave", headers=other_auth_headers)
    assert client.get(url, headers=other_auth_headers).json() == []


def test_imported_pins_roundtrip(client, workspace, auth_headers):
    doc = json.loads(json.dumps(NATIVE))
    doc["channels"][0]["messages"][0]["pinned"] = True
    _import(client, auth_headers, workspace["id"], "pins.json", json.dumps(doc).encode())
    channels = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers).json()
    phoenix = next(c for c in channels if c["name"] == "projet-phoenix")
    pins = client.get(f"/api/channels/{phoenix['id']}/pins", headers=auth_headers).json()
    assert len(pins) == 1
    # Original date reused as pin date; nobody known as pinner.
    assert pins[0]["pinned_at"] == pins[0]["created_at"] and pins[0]["pinned_by_id"] is None
    exported = client.get(f"/api/channels/{phoenix['id']}/export", headers=auth_headers).json()
    assert exported["channels"][0]["messages"][0]["pinned"] is True
