"""Auth routes: register, login, profile, password, imported users."""
from app.models import User
from tests.conftest import TEST_EMAIL, TEST_PASSWORD


def test_health(client):
    assert client.get("/api/health").json() == {"status": "ok"}


def test_login_and_me(client, auth_headers):
    me = client.get("/api/auth/me", headers=auth_headers).json()
    assert me["email"] == TEST_EMAIL
    assert me["display_name"] == "Alice"
    assert me["created_at"].endswith("Z")


def test_login_wrong_password(client):
    r = client.post("/api/auth/login", data={"username": TEST_EMAIL, "password": "nope"})
    assert r.status_code == 401
    assert r.json()["detail"] == "Email ou mot de passe incorrect."


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401


def test_register_then_login(client):
    r = client.post(
        "/api/auth/register",
        json={"email": "Dave@Hiwar.app", "password": "dave-password!", "display_name": "Dave"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).json()
    assert me["email"] == "dave@hiwar.app"


def test_register_duplicate_email(client):
    r = client.post(
        "/api/auth/register",
        json={"email": TEST_EMAIL, "password": "whatever-123", "display_name": "X"},
    )
    assert r.status_code == 409
    assert "existe déjà" in r.json()["detail"]


def test_register_claims_imported_user(client, db):
    db.add(User(email="old@corp.com", hashed_password=None, display_name="Old", is_imported=True))
    db.commit()
    # An imported user cannot log in...
    r = client.post("/api/auth/login", data={"username": "old@corp.com", "password": "x"})
    assert r.status_code == 401
    # ...until the account is claimed through registration.
    r = client.post(
        "/api/auth/register",
        json={"email": "old@corp.com", "password": "claimed-123", "display_name": "Olivier"},
    )
    assert r.status_code == 201
    db.expire_all()
    user = db.query(User).filter_by(email="old@corp.com").one()
    assert user.is_imported is False
    assert user.display_name == "Olivier"


def test_update_profile(client, auth_headers):
    r = client.patch(
        "/api/auth/me",
        headers=auth_headers,
        json={"title": "Dev", "status_text": "En réunion", "avatar_color": "#112233"},
    )
    assert r.status_code == 200
    assert r.json()["status_text"] == "En réunion"
    bad = client.patch("/api/auth/me", headers=auth_headers, json={"avatar_color": "red"})
    assert bad.status_code == 422


def test_change_password(client, auth_headers):
    r = client.post(
        "/api/auth/me/password",
        headers=auth_headers,
        json={"current_password": "wrong", "new_password": "new-password-1"},
    )
    assert r.status_code == 422
    r = client.post(
        "/api/auth/me/password",
        headers=auth_headers,
        json={"current_password": TEST_PASSWORD, "new_password": "new-password-1"},
    )
    assert r.status_code == 204
    r = client.post("/api/auth/login", data={"username": TEST_EMAIL, "password": "new-password-1"})
    assert r.status_code == 200
