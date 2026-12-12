"""Live integration tests against the dairy_milk_ledger_test PostgreSQL database.

Run explicitly:
    python -m unittest tests/integration/test_live_connection.py -v
"""

from __future__ import annotations

import unittest

from sqlalchemy import text

from database import (
    create_db_engine,
    create_session_factory,
    get_session,
    verify_connection,
)


class TestLivePostgresConnection(unittest.TestCase):
    """Verify real connectivity to dairy_milk_ledger_test via .env."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def test_verify_connection_returns_ok_and_asia_kolkata(self) -> None:
        result = verify_connection(engine=self.engine)
        self.assertTrue(result.ok, msg=f"Connection failed: {result.error}")
        self.assertEqual(result.select_one, 1)
        self.assertEqual(result.database, "dairy_milk_ledger_test")
        self.assertEqual(result.timezone, "Asia/Kolkata")

    def test_session_executes_read_query_and_closes_cleanly(self) -> None:
        with get_session(session_factory=self.session_factory, auto_commit=False) as db:
            val = db.execute(text("SELECT 1")).scalar_one()
            self.assertEqual(val, 1)


if __name__ == "__main__":
    unittest.main()
