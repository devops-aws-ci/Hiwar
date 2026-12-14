"""Workspaces: creation, invite code, members and roles."""
from tests.conftest import THIRD_EMAIL


def test_create_workspace_has_general_and_owner(client, auth_headers):
    r = client.post("/api/workspaces", headers=auth_headers, json={"name": "Équipe Produit"})
    assert r.status_code == 201
    ws = r.json()
    assert ws["slug"] == "equipe-produit"
    assert ws["role"] == "owner"
    assert ws["invite_code"]
    channels = client.get(f"/api/workspaces/{ws['id']}/channels", headers=auth_headers).json()
    assert [c["name"] for c in channels] == ["general"]
    assert channels[0]["is_default"] is True


def test_slug_is_unique(client, auth_headers):
    a = client.post("/api/workspaces", headers=auth_headers, json={"name": "Ops"}).json()
    b = client.post("/api/workspaces", headers=auth_headers, json={"name": "Ops"}).json()
    assert a["slug"] == "ops" and b["slug"] == "ops-2"


def test_join_by_code_adds_to_general(client, workspace, other_auth_headers):
    me = client.get(f"/api/workspaces/{workspace['id']}", headers=other_auth_headers).json()
    assert me["role"] == "member"
    assert me["invite_code"] is None  # hidden from plain members
    assert me["member_count"] == 2
    channels = client.get(
        f"/api/workspaces/{workspace['id']}/channels", headers=other_auth_headers
    ).json()
    assert channels[0]["name"] == "general" and channels[0]["is_member"]


def test_invalid_code(client, auth_headers):
    r = client.post("/api/workspaces/join", headers=auth_headers, json={"code": "nope-nope"})
    assert r.status_code == 404


def test_non_member_gets_404(client, workspace, third_auth_headers):
    r = client.get(f"/api/workspaces/{workspace['id']}", headers=third_auth_headers)
    assert r.status_code == 404


def test_admin_adds_member_by_email(client, workspace, auth_headers, other_auth_headers):
    url = f"/api/workspaces/{workspace['id']}/members"
    # Plain member cannot add.
    assert client.post(url, headers=other_auth_headers, json={"email": THIRD_EMAIL}).status_code == 403
    r = client.post(url, headers=auth_headers, json={"email": THIRD_EMAIL})
    assert r.status_code == 201
    assert r.json()["user"]["display_name"] == "Carol"
    assert client.post(url, headers=auth_headers, json={"email": THIRD_EMAIL}).status_code == 409
    assert client.post(url, headers=auth_headers, json={"email": "x@y.fr"}).status_code == 404
    members = client.get(url, headers=auth_headers).json()
    assert [m["user"]["display_name"] for m in members] == ["Alice", "Bob", "Carol"]


def test_roles_and_last_owner(client, workspace, auth_headers, other_auth_headers):
    base = f"/api/workspaces/{workspace['id']}/members"
    alice = client.get("/api/auth/me", headers=auth_headers).json()
    bob = client.get("/api/auth/me", headers=other_auth_headers).json()
    # Last owner cannot be demoted nor leave.
    r = client.patch(f"{base}/{alice['id']}", headers=auth_headers, json={"role": "member"})
    assert r.status_code == 422
    assert client.delete(f"{base}/{alice['id']}", headers=auth_headers).status_code == 422
    # Promote Bob to admin; admin cannot promote to owner.
    r = client.patch(f"{base}/{bob['id']}", headers=auth_headers, json={"role": "admin"})
    assert r.json()["role"] == "admin"
    r = client.patch(f"{base}/{bob['id']}", headers=other_auth_headers, json={"role": "owner"})
    assert r.status_code == 403
    # Bob leaves.
    assert client.delete(f"{base}/{bob['id']}", headers=other_auth_headers).status_code == 204
    assert client.get(f"/api/workspaces/{workspace['id']}", headers=other_auth_headers).status_code == 404


def test_regenerate_invite_code(client, workspace, auth_headers, other_auth_headers):
    url = f"/api/workspaces/{workspace['id']}/invite-code"
    assert client.post(url, headers=other_auth_headers).status_code == 403
    new = client.post(url, headers=auth_headers).json()["invite_code"]
    assert new != workspace["invite_code"]


def test_update_workspace(client, workspace, auth_headers):
    r = client.patch(
        f"/api/workspaces/{workspace['id']}", headers=auth_headers,
        json={"name": "Produit", "description": "Équipe produit"},
    )
    assert r.json()["name"] == "Produit" and r.json()["description"] == "Équipe produit"
