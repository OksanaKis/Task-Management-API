from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from db_setup import build_test_engine
from isolated_client import isolated_client


@pytest.fixture(scope="session")
def database_engine() -> Iterator[Engine]:
    engine = build_test_engine()
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture
def client(database_engine: Engine) -> Iterator[TestClient]:
    with isolated_client(database_engine) as test_client:
        yield test_client
