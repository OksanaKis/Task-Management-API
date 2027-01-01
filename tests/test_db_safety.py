"""Run directly with unittest while the integration fixtures are unsafe."""

import unittest
from unittest.mock import patch

from db_safety import validate_test_database_url

TEST = "postgresql+psycopg2://test_runner:fake@127.0.0.1:5433/tasks_test_db"
DEV = "postgresql+psycopg2://developer:dummy@db:5432/tasks_db"


class DatabaseSafetyTests(unittest.TestCase):
    def test_local_compose_target(self):
        for host in ("db", "localhost", "127.0.0.1"):
            with self.subTest(host=host):
                url = validate_test_database_url(TEST, DEV.replace("@db", f"@{host}"))
                self.assertEqual(
                    (url.host, url.port, url.database),
                    ("127.0.0.1", 5433, "tasks_test_db"),
                )

    def test_missing_or_malformed_configuration(self):
        for value in (None, "", " ", "invalid", TEST.replace("5433", "invalid")):
            with self.assertRaises(ValueError):
                validate_test_database_url(value, DEV)
            with self.assertRaises(ValueError):
                validate_test_database_url(TEST, value)

    def test_same_database_even_with_different_credentials_or_alias(self):
        other_role = TEST.replace("test_runner:fake", "developer:dummy")
        alias = other_role.replace("127.0.0.1", "localhost")
        for development in (TEST, other_role, alias):
            with self.assertRaisesRegex(ValueError, "names must differ"):
                validate_test_database_url(TEST, development)

    def test_disallowed_test_configuration(self):
        for value in (
            DEV,
            TEST.replace("tasks_test_db", "production_test_backup"),
            TEST.replace("5433", "5432"),
            TEST.replace(":5433", ""),
            TEST.replace("127.0.0.1", "localhost"),
            TEST.replace("test_runner", "postgres"),
            TEST.replace("fake", ""),
            TEST.replace("fake", "%00"),
            TEST.replace("fake", "<test-only-runner-password>"),
            TEST.replace("psycopg2", "asyncpg"),
            TEST + "?host=db",
            TEST + "?service=other",
            TEST + "#fragment",
        ):
            with self.subTest(case=value), self.assertRaises(ValueError):
                validate_test_database_url(value, DEV)

    def test_unrecognized_development_target(self):
        for value in (DEV.replace("@db", "@unknown"), DEV + "?host=other"):
            with self.assertRaises(ValueError):
                validate_test_database_url(TEST, value)

    def test_parser_error_is_sanitized(self):
        with patch("db_safety.make_url", side_effect=ValueError("sensitive input")):
            message = "^TEST_DATABASE_URL is malformed[.]$"
            with self.assertRaisesRegex(ValueError, message):
                validate_test_database_url(TEST, DEV)


if __name__ == "__main__":
    unittest.main()
