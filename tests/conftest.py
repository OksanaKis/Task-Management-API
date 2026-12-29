from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from db_setup import build_test_engine, reset_test_data


@pytest.fixture(scope="session")
def database_engine() -> Iterator[Engine]:
    engine = build_test_engine()
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(database_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    # Import the application only after validating the test configuration.
    from app.db.deps import get_db
    from app.db.session import get_db as task_get_db
    from app.main import app

    session_factory = sessionmaker(bind=database_engine, autoflush=False)

    def override_get_db() -> Iterator[Session]:
        with session_factory() as db:
            yield db

    # Both callables are in use until the routers share a single dependency.
    for dependency in (get_db, task_get_db):
        monkeypatch.setitem(app.dependency_overrides, dependency, override_get_db)

    reset_test_data(database_engine)
    with TestClient(app) as test_client:
        yield test_client
