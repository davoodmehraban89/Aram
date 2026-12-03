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
    """DB-backed API client with an isolated SQLite DB + source store."""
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
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)
    engine.dispose()
