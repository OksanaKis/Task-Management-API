"""Exercise FastAPI dependency caching with mocked database sessions."""

import unittest
from unittest.mock import Mock, patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


class DatabaseDependencyTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch("sqlalchemy.engine.Engine.connect", side_effect=AssertionError("Unexpected DB access"))
        )
        from app.router.tasks import router

        app = FastAPI()
        app.include_router(router)
        self.client = self.enterContext(TestClient(app))
        self.client.headers["Authorization"] = "Bearer dummy"
        self.factory = self.enterContext(patch("app.db.deps.SessionLocal"))
        self.enterContext(patch("app.router.deps_auth.decode_token", return_value="user"))

    def test_auth_and_tasks_share_one_session_per_request(self):
        sessions = [Mock(spec=Session), Mock(spec=Session)]
        self.factory.side_effect = sessions
        for index, session in enumerate(sessions, start=1):
            session.query.return_value.filter.return_value.first.return_value = Mock(id=1)
            session.scalars.return_value.all.return_value = []
            response = self.client.get("/tasks")
            self.assertEqual(response.status_code, 200)
            self.assertEqual(self.factory.call_count, index)
            session.query.assert_called_once()
            session.scalars.assert_called_once()
            session.close.assert_called_once_with()

    def test_session_closes_when_task_query_raises(self):
        session = Mock(spec=Session)
        self.factory.return_value = session
        session.query.return_value.filter.return_value.first.return_value = Mock(id=1)
        session.scalars.side_effect = RuntimeError("simulated failure")
        with self.assertRaisesRegex(RuntimeError, "simulated failure"):
            self.client.get("/tasks")
        self.factory.assert_called_once_with()
        session.close.assert_called_once_with()
