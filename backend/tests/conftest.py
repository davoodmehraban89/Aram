import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session, sessionmaker

from aram_backend.config import Settings
from aram_backend.database import Base, build_engine, ensure_triggers, get_session
from aram_backend.main import app


@pytest.fixture
def session(tmp_path) -> Session:
    engine = build_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    with factory() as db:
        yield db
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def api_client(tmp_path, monkeypatch) -> TestClient:
    """DB-backed API client, isolated DB + store, **logged in as an ADMIN**.

    R1 (booklet 2.1): every route needs a session, so the default fixture performs
    the one-time first-admin bootstrap and a real login. Use ``anon_client`` for
    unauthenticated behaviour and ``make_user`` for other roles.
    """
    engine = build_engine(f"sqlite:///{tmp_path / 'api.db'}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with factory() as db:
            yield db

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(
        "aram_backend.statement_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    monkeypatch.setattr(
        "aram_backend.admin_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    with TestClient(app) as test_client:
        bootstrap = test_client.post(
            "/api/v1/users", json={"username": "root", "password": "supersecret"}
        )
        assert bootstrap.status_code == 200, bootstrap.text
        login(test_client, "root", "supersecret")
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def anon_client(tmp_path, monkeypatch) -> TestClient:
    """Same isolated app as ``api_client`` but with **no** session (R1 401 tests)."""
    engine = build_engine(f"sqlite:///{tmp_path / 'anon.db'}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with factory() as db:
            yield db

    app.dependency_overrides[get_session] = override_session
    monkeypatch.setattr(
        "aram_backend.statement_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    monkeypatch.setattr(
        "aram_backend.admin_api.get_settings",
        lambda: Settings(source_store_root=str(tmp_path / "store")),
    )
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


def login(client: TestClient, username: str, password: str) -> str:
    """Log in and return the bearer token (also sets the client's auth header)."""
    response = client.post(
        "/api/v1/auth/login", json={"username": username, "password": password}
    )
    assert response.status_code == 200, response.text
    token = response.json()["token"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return token


def make_user(client: TestClient, username: str, role: str, password: str = "supersecret") -> str:
    """Create a user as the authenticated admin and return a logged-in token."""
    response = client.post(
        "/api/v1/users",
        json={"username": username, "password": password, "role": role},
    )
    assert response.status_code == 200, response.text
    admin_auth = client.headers.get("Authorization")
    token = login(client, username, password)
    if admin_auth:
        client.headers.update({"Authorization": admin_auth})
    return token


@pytest.fixture
def pilot_client(tmp_path) -> TestClient:
    """The legacy pilot router, mounted **only in this test app** and authenticated.

    R1 (booklet 2.1) removed the pilot workbench from the shipped app; these tests
    keep covering its behaviour and prove it can never be anonymous if mounted.
    """
    from fastapi import FastAPI

    from aram_backend.admin_api import public_router
    from aram_backend.pilot_api import router as pilot_router

    engine = build_engine(f"sqlite:///{tmp_path / 'pilot.db'}")
    Base.metadata.create_all(engine)
    ensure_triggers(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_session():
        with factory() as db:
            yield db

    pilot_app = FastAPI()
    pilot_app.include_router(public_router)
    pilot_app.include_router(pilot_router)
    pilot_app.dependency_overrides[get_session] = override_session
    with TestClient(pilot_app) as test_client:
        test_client.post("/api/v1/users", json={"username": "root", "password": "supersecret"})
        login(test_client, "root", "supersecret")
        yield test_client
    pilot_app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def postgres_session():
    """Use the already-migrated PostgreSQL CI service when explicitly configured."""
    url = os.getenv("ARAM_IDENTITY_POSTGRES_URL")
    if not url:
        pytest.skip("PostgreSQL CI service is not configured for this test run")
    engine = build_engine(url)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    db = factory()
    try:
        yield db
    finally:
        db.rollback()
        db.close()
        engine.dispose()
