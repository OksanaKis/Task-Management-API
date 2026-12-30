"""Scope database overrides and fallback guards to the TestClient lifetime."""

from collections.abc import Iterator
from contextlib import contextmanager
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from db_setup import check_routing_environment, reset_test_data


@contextmanager
def isolated_client(database_engine: Engine) -> Iterator[TestClient]:
    from app.db import deps, session
    from app.main import app

    # Application imports may have loaded additional libpq settings via dotenv.
    check_routing_environment()
    if database_engine is session.engine:
        raise RuntimeError("The application engine cannot be used for test cleanup.")

    def override_get_db() -> Iterator[Session]:
        with Session(bind=database_engine, autoflush=False) as db:
            yield db

    blocked = AssertionError("Application database access during an API test")
    with (
        patch.object(deps, "SessionLocal", side_effect=blocked),
        patch.object(session, "SessionLocal", side_effect=blocked),
        patch.object(session.engine, "connect", side_effect=blocked),
        patch.dict(app.dependency_overrides, {deps.get_db: override_get_db}),
    ):
        reset_test_data(database_engine)
        with TestClient(app) as client:
            yield client
