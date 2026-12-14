"""Claiming imported authors: claim links, registration, merge (E1-6)."""
from app.models import Message, Reaction, User
from tests.test_imports import _import, _slack_zip


def _setup(client, auth_headers, workspace):
    r = _import(client, auth_headers, workspace["id"], "slack.zip", _slack_zip())
    assert r.status_code == 201, r.text
    authors = client.get(f"/api/workspaces/{workspace['id']}/imported-authors", headers=auth_headers).json()
    tom = next(a for a in authors if a["user"]["full_name"] == "Tom")
    return tom


def test_admin_lists_authors_and_creates_link(client, workspace, auth_headers, other_auth_headers):
    tom = _setup(client, auth_headers, workspace)
    assert tom["message_count"] == 2 and tom["user"]["is_imported"]
    url = f"/api/workspaces/{workspace['id']}/imported-authors"
    assert client.get(url, headers=other_auth_headers).status_code == 403
    assert client.post(f"{url}/{tom['user']['id']}/claim-link", headers=other_auth_headers).status_code == 403
    link = client.post(f"{url}/{tom['user']['id']}/claim-link", headers=auth_headers).json()
    assert link["expires_at"].endswith("Z")
    preview = client.post("/api/auth/claim/preview", json={"token": link["token"]}).json()
    assert preview == {"display_name": "tom", "full_name": "Tom", "message_count": 2, "workspaces": [workspace["name"]]}
    # A claim token is not an access token.
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {link['token']}"}).status_code == 401
    # Real (non imported) users cannot get a claim link.
    me = client.get("/api/auth/me", headers=other_auth_headers).json()
    assert client.post(f"{url}/{me['id']}/claim-link", headers=auth_headers).status_code == 404


def test_register_with_claim_link(client, db, workspace, auth_headers):
    tom = _setup(client, auth_headers, workspace)
    token = client.post(
        f"/api/workspaces/{workspace['id']}/imported-authors/{tom['user']['id']}/claim-link", headers=auth_headers
    ).json()["token"]
    r = client.post("/api/auth/register", json={
        "email": "tom@nouveau.fr", "password": "motdepasse-tom", "display_name": "Tom R", "claim_token": token,
    })
    assert r.status_code == 201, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get("/api/auth/me", headers=headers).json()
    assert me["id"] == tom["user"]["id"] and me["email"] == "tom@nouveau.fr" and not me["is_imported"]
    assert [w["id"] for w in client.get("/api/workspaces", headers=headers).json()] == [workspace["id"]]
    # Single use.
    again = client.post("/api/auth/register", json={
        "email": "autre@x.fr", "password": "motdepasse-2", "display_name": "X", "claim_token": token,
    })
    assert again.status_code == 422


def test_merge_into_existing_account(client, db, workspace, auth_headers, other_auth_headers):
    tom = _setup(client, auth_headers, workspace)
    tom_id = tom["user"]["id"]
    bob = client.get("/api/auth/me", headers=other_auth_headers).json()
    parent = db.query(Message).filter_by(external_id="slack:1500000100.000200").one()
    assert f"<@{tom_id}>" in parent.content
    token = client.post(
        f"/api/workspaces/{workspace['id']}/imported-authors/{tom_id}/claim-link", headers=auth_headers
    ).json()["token"]
    assert client.post("/api/auth/claim", headers=other_auth_headers, json={"token": token}).status_code == 204
    db.expire_all()
    assert db.get(User, tom_id) is None
    assert db.query(Message).filter_by(user_id=bob["id"]).count() == 2
    assert db.query(Reaction).filter_by(user_id=bob["id"]).count() == 1
    parent = db.query(Message).filter_by(external_id="slack:1500000100.000200").one()
    assert f"<@{bob['id']}>" in parent.content and f"<@{tom_id}>" not in parent.content
    # Bob now sees the imported DM and the workspace, and search follows the rewrite.
    channels = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=other_auth_headers).json()
    assert any(c["kind"] == "dm" for c in channels)
    assert client.post("/api/auth/claim", headers=other_auth_headers, json={"token": token}).status_code == 422
    assert client.post("/api/auth/claim/preview", json={"token": "pas-un-jeton"}).status_code == 422
