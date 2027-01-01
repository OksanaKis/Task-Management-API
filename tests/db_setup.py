"""Database lifecycle helpers for API tests. Alembic owns the schema."""

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import Connection, Engine

from db_safety import validate_ci_database_url, validate_test_database_url


def build_test_engine() -> Engine:
    validate = (
        validate_ci_database_url
        if os.getenv("GITHUB_ACTIONS") == "true"
        else validate_test_database_url
    )
    url = validate(os.getenv("TEST_DATABASE_URL"), os.getenv("DATABASE_URL"))
    check_routing_environment()
    return create_engine(url)


def check_routing_environment() -> None:
    # libpq can route connections through settings outside the URL.
    if os.getenv("PGHOSTADDR") or os.getenv("PGSERVICE"):
        raise ValueError("Unsupported PostgreSQL routing environment.")


def verify_test_connection(connection: Connection) -> None:
    """Check the connected database and both roles before migrations or cleanup."""
    identity = connection.execute(
        text("SELECT current_database(), current_user, session_user")
    ).one()
    if tuple(identity) != ("tasks_test_db", "test_runner", "test_runner"):
        raise RuntimeError("Unexpected test database or role.")


def reset_test_data(engine: Engine) -> None:
    """Verify the active connection before resetting only the two migrated tables."""
    with engine.begin() as connection:
        verify_test_connection(connection)
        connection.execute(
            text("TRUNCATE TABLE ONLY public.tasks, ONLY public.users RESTART IDENTITY")
        )
