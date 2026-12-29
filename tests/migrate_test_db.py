"""Apply migrations only through the verified test connection."""

from alembic import command
from alembic.config import Config

from db_setup import build_test_engine, verify_test_connection


def migrate_test_database() -> None:
    engine = build_test_engine()
    try:
        with engine.begin() as connection:
            verify_test_connection(connection)
            config = Config("alembic.ini")
            config.attributes["connection"] = connection
            command.upgrade(config, "head")
    finally:
        engine.dispose()


if __name__ == "__main__":
    migrate_test_database()
