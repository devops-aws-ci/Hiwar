"""Channel export (native JSON) and lossless round-trip through the importer."""
import json

from tests.test_imports import NATIVE, _import


def test_export_roundtrip_keeps_dates_threads_reactions(client, workspace, auth_headers):
    _import(client, auth_headers, workspace["id"], "export.json", json.dumps(NATIVE).encode())
    channels = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers).json()
    phoenix = next(c for c in channels if c["name"] == "projet-phoenix")
    r = client.get(f"/api/channels/{phoenix['id']}/export", headers=auth_headers)
    assert r.status_code == 200
    assert "hiwar-projet-phoenix.json" in r.headers["content-disposition"]
    data = r.json()
    exported = data["channels"][0]
    first = exported["messages"][0]
    assert first["created_at"] == "2019-03-04T08:15:00Z"
    assert first["edited_at"] == "2019-03-04T10:00:00Z"
    assert "<@alice@hiwar.app>" in first["content"]
    assert first["replies"][0]["content"] == "Merci !"
    assert {r["emoji"] for r in first["reactions"]} == {"🎉"}

    # Re-import into a brand-new workspace: same content, same dates.
    other = client.post("/api/workspaces", headers=auth_headers, json={"name": "Copie"}).json()
    batch = _import(client, auth_headers, other["id"], "copie.json", json.dumps(data).encode()).json()
    assert batch["stats"]["messages_created"] == 2
    assert batch["stats"]["replies_created"] == 1
    assert batch["stats"]["reactions_created"] == 2
    copy_channels = client.get(f"/api/workspaces/{other['id']}/channels", headers=auth_headers).json()
    copy = next(c for c in copy_channels if c["name"] == "projet-phoenix")
    page = client.get(f"/api/channels/{copy['id']}/messages", headers=auth_headers).json()
    assert [m["created_at"] for m in page["items"]] == ["2019-03-04T08:15:00Z", "2019-03-04T18:00:00Z"]


def test_export_requires_read_access(client, workspace, auth_headers, other_auth_headers):
    secret = client.post(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers,
                         json={"name": "secret", "kind": "private"}).json()
    assert client.get(f"/api/channels/{secret['id']}/export", headers=other_auth_headers).status_code == 404
