"""Validate local test configuration without importing the app or connecting."""

import re

from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError


def _parse_url(value: str | None, name: str) -> URL:
    """Accept only explicit, single-host PostgreSQL URLs without connection options."""
    if not value:
        raise ValueError(f"{name} is required.")
    if not value.isprintable() or any(c.isspace() or c in "?#" for c in value):
        raise ValueError(f"{name} contains unsupported characters or options.")

    try:
        url = make_url(value)
    except (ArgumentError, ValueError, OverflowError):
        # Parser errors may contain the original credentials.
        raise ValueError(f"{name} is malformed.") from None

    if (
        url.drivername not in {"postgresql", "postgresql+psycopg2"}
        or not url.host
        or not url.port
        or not url.database
        or not url.username
        or not url.password
        or not url.password.isprintable()
        or not url.password.strip()
    ):
        raise ValueError(f"{name} must specify a complete PostgreSQL connection.")
    return url


def _validated_target(test_database_url: str | None) -> URL:
    """Apply the same strict target and role checks locally and in CI."""
    test = _parse_url(test_database_url, "TEST_DATABASE_URL")
    if (
        test.drivername != "postgresql+psycopg2"
        or test.host != "127.0.0.1"
        or test.port != 5433
        or test.database != "tasks_test_db"
        or test.username != "test_runner"
    ):
        raise ValueError("Unrecognized local test target or role.")
    if not re.fullmatch(r"[A-Za-z0-9._~-]+", test.password or ""):
        raise ValueError("Use only URL-safe unreserved characters in the test password.")
    return test


def validate_test_database_url(
    test_database_url: str | None, development_database_url: str | None
) -> URL:
    """Require a separate, recognized development target for local runs."""
    test = _validated_target(test_database_url)
    development = _parse_url(development_database_url, "DATABASE_URL")
    if test.database == development.database:
        raise ValueError("Test and development database names must differ.")
    if (
        development.host not in {"db", "127.0.0.1", "localhost"}
        or development.port != 5432
        or development.database != "tasks_db"
    ):
        raise ValueError("Unrecognized local development target.")
    return test


def validate_ci_database_url(test_database_url: str | None, app_url: str | None) -> URL:
    """In Actions the application must use the exact disposable test URL."""
    test = _validated_target(test_database_url)
    if app_url != test_database_url:
        raise ValueError("CI requires identical application and test URLs.")
    return test
