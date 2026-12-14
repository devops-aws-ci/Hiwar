"""Pytest fixtures: isolated in-memory database per test + authenticated clients."""
import os
import sys
import tempfile
from pathlib import Path

import pytest

# Must be set before the first `get_settings()` call (it's @lru_cache'd).
os.environ.setdefault("TESTING", "true")
os.environ.setdefault("UPLOAD_DIR", tempfile.mkdtemp(prefix="hiwar-uploads-"))

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, event  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402
from sqlalchemy.pool import StaticPool  # noqa: E402

from app.db.fts import create_fts  # noqa: E402

from app.core.security import hash_password  # noqa: E402
from app.db import session as db_session  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models import User  # noqa: E402

TEST_EMAIL = "alice@hiwar.app"
TEST_PASSWORD = "alice-password-123!"
OTHER_EMAIL = "bob@hiwar.app"
OTHER_PASSWORD = "bob-password-123!"
THIRD_EMAIL = "carol@hiwar.app"
THIRD_PASSWORD = "carol-password-123!"


@pytest.fixture()
def session_factory(monkeypatch):
    """Fresh in-memory SQLite engine per test, schema created, users seeded."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_on(dbapi_connection, _record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    with engine.begin() as connection:
        create_fts(connection)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    # Code paths that open their own session (WebSocket endpoint) must also
    # hit the per-test database.
    monkeypatch.setattr(db_session, "SessionLocal", factory)

    with factory() as db:
        db.add_all(
            [
                User(email=TEST_EMAIL, hashed_password=hash_password(TEST_PASSWORD),
                     display_name="Alice", full_name="Alice Martin"),
                User(email=OTHER_EMAIL, hashed_password=hash_password(OTHER_PASSWORD),
                     display_name="Bob", full_name="Bob Durand"),
                User(email=THIRD_EMAIL, hashed_password=hash_password(THIRD_PASSWORD),
                     display_name="Carol"),
            ]
        )
        db.commit()

    yield factory
    engine.dispose()


@pytest.fixture()
def db(session_factory):
    """Direct ORM session on the per-test database (assertions, setup)."""
    with session_factory() as session:
        yield session


@pytest.fixture()
def client(session_factory):
    """TestClient wired to the per-test database."""

    def override_get_db():
        session = session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def auth_headers(client) -> dict[str, str]:
    """Authorization headers for Alice (seeded user)."""
    return _login(client, TEST_EMAIL, TEST_PASSWORD)


@pytest.fixture()
def other_auth_headers(client) -> dict[str, str]:
    """Authorization headers for Bob (second, distinct user)."""
    return _login(client, OTHER_EMAIL, OTHER_PASSWORD)


@pytest.fixture()
def third_auth_headers(client) -> dict[str, str]:
    """Authorization headers for Carol (third user)."""
    return _login(client, THIRD_EMAIL, THIRD_PASSWORD)


@pytest.fixture()
def workspace(client, auth_headers, other_auth_headers) -> dict:
    """Workspace owned by Alice, Bob joined via the invite code."""
    r = client.post("/api/workspaces", headers=auth_headers, json={"name": "Équipe Produit"})
    assert r.status_code == 201, r.text
    ws = r.json()
    r = client.post("/api/workspaces/join", headers=other_auth_headers, json={"code": ws["invite_code"]})
    assert r.status_code == 200, r.text
    return ws


@pytest.fixture()
def general(client, auth_headers, workspace) -> dict:
    """The #general channel of `workspace`."""
    channels = client.get(f"/api/workspaces/{workspace['id']}/channels", headers=auth_headers).json()
    return next(c for c in channels if c["name"] == "general")
