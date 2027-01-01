"""Offline checks for the engine factory and cleanup order."""

import os
import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.engine import make_url

from db_setup import build_test_engine, reset_test_data

DEV = "postgresql+psycopg2://developer:dummy@db:5432/tasks_db"
TEST = "postgresql+psycopg2://test_runner:fake@127.0.0.1:5433/tasks_test_db"


@patch.dict(os.environ, {"DATABASE_URL": DEV}, clear=True)
@patch("db_setup.create_engine")
class EngineSetupTests(unittest.TestCase):
    def test_ci_requires_matching_approved_urls(self, create):
        os.environ["GITHUB_ACTIONS"] = "true"
        for app, test in ((DEV, DEV), (DEV, TEST), (TEST, DEV), (TEST, "")):
            with patch.dict(os.environ, DATABASE_URL=app, TEST_DATABASE_URL=test):
                with self.assertRaises(ValueError):
                    build_test_engine()
        create.assert_not_called()
        os.environ.update(DATABASE_URL=TEST, TEST_DATABASE_URL=TEST)
        build_test_engine()
        create.assert_called_once_with(make_url(TEST))

    def test_no_fallback(self, create):
        with self.assertRaises(ValueError):
            build_test_engine()
        create.assert_not_called()

    def test_rejects_development_before_engine_creation(self, create):
        os.environ["TEST_DATABASE_URL"] = DEV
        with self.assertRaises(ValueError):
            build_test_engine()
        create.assert_not_called()

    def test_rejects_external_routing(self, create):
        os.environ["TEST_DATABASE_URL"] = TEST
        for key in ("PGHOSTADDR", "PGSERVICE"):
            with patch.dict(os.environ, {key: "unexpected"}), self.assertRaises(ValueError):
                build_test_engine()
        create.assert_not_called()

    def test_uses_validated_url(self, create):
        os.environ["TEST_DATABASE_URL"] = TEST
        self.assertIs(build_test_engine(), create.return_value)
        create.assert_called_once_with(make_url(TEST))


class CleanupTests(unittest.TestCase):
    def setUp(self):
        self.engine = MagicMock()
        self.execute = self.engine.begin.return_value.__enter__.return_value.execute

    def test_unexpected_identity_stops_before_truncate(self):
        for identity in (
            ("tasks_db", "test_runner", "test_runner"),
            ("tasks_test_db", "other", "test_runner"),
            ("tasks_test_db", "test_runner", "other"),
        ):
            self.execute.reset_mock()
            self.execute.return_value.one.return_value = identity
            with self.assertRaises(RuntimeError):
                reset_test_data(self.engine)
            self.execute.assert_called_once()
            self.assertTrue(str(self.execute.call_args.args[0]).startswith("SELECT "))

    def test_cleanup_is_limited_to_two_tables(self):
        self.execute.return_value.one.return_value = (
            "tasks_test_db", "test_runner", "test_runner"
        )
        reset_test_data(self.engine)
        self.assertEqual(self.execute.call_count, 2)
        self.assertEqual(
            str(self.execute.call_args.args[0]),
            "TRUNCATE TABLE ONLY public.tasks, ONLY public.users RESTART IDENTITY",
        )


if __name__ == "__main__":
    unittest.main()
