"""Check the migration handoff without running Alembic or opening a database."""

import runpy
import unittest
from unittest.mock import patch

from migrate_test_db import migrate_test_database


@patch("migrate_test_db.command.upgrade")
@patch("migrate_test_db.build_test_engine")
class MigrationTests(unittest.TestCase):
    def test_wrong_role_stops_upgrade(self, build, upgrade):
        engine = build.return_value
        connection = engine.begin.return_value.__enter__.return_value
        connection.execute.return_value.one.return_value = (
            "tasks_test_db", "postgres", "postgres"
        )
        with self.assertRaises(RuntimeError):
            migrate_test_database()
        upgrade.assert_not_called()
        engine.dispose.assert_called_once_with()

    def test_verified_connection_reaches_alembic_context(self, build, upgrade):
        engine = build.return_value
        connection = engine.begin.return_value.__enter__.return_value
        connection.execute.return_value.one.return_value = (
            "tasks_test_db", "test_runner", "test_runner"
        )
        migrate_test_database()
        upgrade.assert_called_once()
        config, revision = upgrade.call_args.args
        self.assertEqual(revision, "head")
        self.assertIs(config.attributes["connection"], connection)
        engine.dispose.assert_called_once_with()

        with patch("alembic.context") as context, patch("sqlalchemy.engine_from_config") as factory:
            config.config_file_name = None
            context.config = config
            context.is_offline_mode.return_value = False
            runpy.run_path("alembic/env.py")
            factory.assert_not_called()
            self.assertIs(context.configure.call_args.kwargs["connection"], connection)
            context.run_migrations.assert_called_once_with()
