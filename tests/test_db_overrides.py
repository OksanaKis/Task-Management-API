"""Verify the API fixture's real override lifecycle without executing SQL."""

import os
import unittest
from unittest.mock import Mock, patch

from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from isolated_client import isolated_client


class OverrideTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(Engine, "connect", side_effect=AssertionError))
        self.reset = self.enterContext(patch("isolated_client.reset_test_data"))
        from app.db import deps, session
        from app.main import app

        self.engine = Mock(spec=Engine)
        self.application_engine = session.engine
        self.dependency = deps.get_db
        self.overrides = app.dependency_overrides
        self.previous = Mock()
        self.enterContext(patch.dict(self.overrides, {deps.get_db: self.previous}))

    def test_all_routes_use_test_sessions(self):
        from app.models.task import Task
        from app.models.user import User

        user = User(id=1, email="user@example.com", hashed_password="dummy")
        task = Task(id=1, user_id=1, title="Example", status="todo", priority="medium")
        sessions = []

        def make_session(**kwargs):
            db = Session(**kwargs)
            self.assertIs(db.get_bind(), self.engine)
            sessions.append(db)
            db.close = Mock(wraps=db.close)
            db.commit = Mock()
            db.refresh = Mock(side_effect=lambda obj: setattr(obj, "id", 1))
            db.scalar = Mock(return_value=user)
            db.query = Mock()
            db.query.return_value.filter.return_value.first.return_value = user
            db.scalars = Mock()
            db.scalars.return_value.all.return_value = [task]
            db.get = Mock(return_value=task)
            db.delete = Mock()
            return db

        with (
            patch("isolated_client.Session", side_effect=make_session),
            patch("app.router.auth.hash_password", return_value="dummy"),
            patch("app.router.auth.verify_password", return_value=True),
            isolated_client(self.engine) as client,
        ):
            payload = {"email": user.email, "password": "dummy-password"}
            self.assertEqual(client.post("/auth/register", json=payload).status_code, 201)
            credentials = {"username": user.email, "password": payload["password"]}
            login = client.post("/auth/login", data=credentials)
            self.assertEqual(login.status_code, 200)
            client.headers["Authorization"] = "Bearer " + login.json()["access_token"]
            created = client.post("/tasks", json={"title": "Example"})
            self.assertEqual(created.status_code, 201)
            self.assertEqual(client.get("/tasks").status_code, 200)
            self.assertEqual(client.get("/tasks/1").status_code, 200)
            edited = client.patch("/tasks/1", json={"title": "Edited"})
            self.assertEqual(edited.status_code, 200)
            self.assertEqual(client.delete("/tasks/1").status_code, 204)

        self.assertEqual(len(sessions), 7)
        for db in sessions:
            db.close.assert_called_once_with()
        self.assertIs(self.overrides[self.dependency], self.previous)

    def test_request_error_restores_previous_override(self):
        db = Session(bind=self.engine)
        db.close = Mock(wraps=db.close)
        db.scalar = Mock(side_effect=RuntimeError("lookup failed"))
        with (
            patch("isolated_client.Session", return_value=db),
            self.assertRaisesRegex(RuntimeError, "lookup failed"),
            isolated_client(self.engine) as client,
        ):
            client.post("/auth/login", data={"username": "dummy", "password": "dummy"})
        db.close.assert_called_once_with()
        self.assertIs(self.overrides[self.dependency], self.previous)

    def test_late_routing_setting_prevents_cleanup(self):
        with patch.dict(os.environ, PGSERVICE="unexpected"):
            with self.assertRaisesRegex(ValueError, "routing"):
                with isolated_client(self.engine):
                    self.fail("Client should not start")
        self.reset.assert_not_called()

    def test_failed_setup_restores_previous_override(self):
        self.reset.side_effect = RuntimeError("cleanup failed")
        with self.assertRaisesRegex(RuntimeError, "cleanup failed"):
            with isolated_client(self.engine):
                self.fail("Client should not start")
        self.assertIs(self.overrides[self.dependency], self.previous)

    def test_missing_override_cannot_fall_back(self):
        del self.overrides[self.dependency]
        with self.assertRaisesRegex(AssertionError, "Application database access"):
            with isolated_client(self.engine) as client:
                del self.overrides[self.dependency]
                client.get("/tasks")
        self.assertNotIn(self.dependency, self.overrides)

    def test_application_engine_rejected_before_cleanup(self):
        with self.assertRaisesRegex(RuntimeError, "application engine"):
            with isolated_client(self.application_engine):
                self.fail("Client should not start")
        self.reset.assert_not_called()
