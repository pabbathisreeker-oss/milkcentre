"""Offline unit tests for database.engine and database.session (no PostgreSQL)."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import OperationalError

from database.config import DatabaseConfig
from database.engine import ConnectionCheckResult, create_db_engine, verify_connection
from database.session import create_session_factory, get_session


class TestDatabaseEngine(unittest.TestCase):
    """Verify engine creation options and sanitized connection checks."""

    @patch("database.engine.create_engine")
    @patch("database.engine.load_db_config")
    def test_create_db_engine_uses_config_and_pool_pre_ping(
        self, mock_load: MagicMock, mock_create_engine: MagicMock
    ) -> None:
        cfg = DatabaseConfig(
            host="localhost",
            port=5432,
            name="dairy_milk_ledger_test",
            user="postgres",
            password="super_secret_pw",
        )
        mock_load.return_value = cfg
        sentinel_engine = MagicMock()
        mock_create_engine.return_value = sentinel_engine

        engine = create_db_engine()

        self.assertIs(engine, sentinel_engine)
        mock_load.assert_called_once_with()
        _, kwargs = mock_create_engine.call_args
        self.assertTrue(kwargs["pool_pre_ping"])
        self.assertEqual(kwargs["pool_size"], 5)
        self.assertEqual(kwargs["max_overflow"], 10)
        self.assertEqual(kwargs["pool_timeout"], 30)
        self.assertEqual(kwargs["pool_recycle"], 1800)
        self.assertFalse(kwargs["echo"])

    def test_verify_connection_success(self) -> None:
        fake_row = MagicMock(ok=1, db_name="dairy_milk_ledger_test", tz="Asia/Kolkata")
        fake_conn = MagicMock()
        fake_conn.execute.return_value.one.return_value = fake_row

        fake_engine = MagicMock()
        fake_engine.url.password = "secret"
        fake_engine.connect.return_value.__enter__.return_value = fake_conn

        result = verify_connection(engine=fake_engine)

        self.assertEqual(
            result,
            ConnectionCheckResult(
                ok=True,
                database="dairy_milk_ledger_test",
                timezone="Asia/Kolkata",
                select_one=1,
            ),
        )

    def test_verify_connection_masks_password_on_error(self) -> None:
        fake_engine = MagicMock()
        fake_engine.url.password = "my_secret_123"
        fake_engine.connect.side_effect = OperationalError(
            "SELECT 1", {}, Exception("auth failed for my_secret_123")
        )

        result = verify_connection(engine=fake_engine)

        self.assertFalse(result.ok)
        self.assertIsNotNone(result.error)
        self.assertNotIn("my_secret_123", result.error or "")


class TestDatabaseSession(unittest.TestCase):
    """Verify sessionmaker configuration, commit, rollback, and close behavior."""

    def test_create_session_factory_binds_engine(self) -> None:
        fake_engine = MagicMock()
        factory = create_session_factory(engine=fake_engine)
        self.assertIs(factory.kw["bind"], fake_engine)
        self.assertFalse(factory.kw["autoflush"])
        self.assertFalse(factory.kw["expire_on_commit"])

    def test_get_session_commits_and_closes_on_success(self) -> None:
        fake_session = MagicMock()
        fake_factory = MagicMock(return_value=fake_session)

        with get_session(session_factory=fake_factory) as session:
            self.assertIs(session, fake_session)

        fake_session.commit.assert_called_once()
        fake_session.rollback.assert_not_called()
        fake_session.close.assert_called_once()

    def test_get_session_rolls_back_and_closes_on_exception(self) -> None:
        fake_session = MagicMock()
        fake_factory = MagicMock(return_value=fake_session)

        with self.assertRaises(RuntimeError):
            with get_session(session_factory=fake_factory):
                raise RuntimeError("boom")

        fake_session.commit.assert_not_called()
        fake_session.rollback.assert_called_once()
        fake_session.close.assert_called_once()

    def test_get_session_respects_auto_commit_false(self) -> None:
        fake_session = MagicMock()
        fake_factory = MagicMock(return_value=fake_session)

        with get_session(session_factory=fake_factory, auto_commit=False):
            pass

        fake_session.commit.assert_not_called()
        fake_session.rollback.assert_not_called()
        fake_session.close.assert_called_once()


if __name__ == "__main__":
    unittest.main()
