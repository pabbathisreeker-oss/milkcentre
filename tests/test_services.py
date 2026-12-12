"""Offline unit tests for all 18 service wrappers (mocked SQLAlchemy session)."""

from __future__ import annotations

import unittest
from datetime import date
from decimal import Decimal
from unittest.mock import MagicMock, patch

from sqlalchemy.exc import OperationalError

from services import (
    cancel_advance,
    close_cycle,
    correct_collection,
    create_cycle,
    delete_draft,
    finalize_statement,
    generate_statement,
    intake_collection,
    issue_advance,
    recalculate_draft,
    record_adjustment,
    record_payment,
    register_farmer,
    reverse_payment,
    settle_cycle,
    update_farmer,
    upsert_animals,
    void_collection,
)
from services.base import call_proc_one


def _mock_session_returning(row: dict) -> MagicMock:
    session = MagicMock()
    session.execute.return_value.mappings.return_value.one.return_value = row
    return session


class TestServiceWrappersOffline(unittest.TestCase):
    """Verify parameterized procedure calls, Decimal handling, and error envelopes."""

    def test_all_18_procedures_invoke_parameterized_sql(self) -> None:
        today = date(2026, 12, 10)
        cases = [
            (register_farmer, ("Ram", "9876543210", "Anand"), {"farmer_id": 1}, "register_farmer("),
            (update_farmer, (1, "Ram", "9876543210", "Anand"), {"farmer_id": 1}, "update_farmer("),
            (upsert_animals, (1, 2, 3), {"animal_record_id": 1}, "upsert_animals("),
            (intake_collection, (1, today, "MORNING", "COW", Decimal("5.5"), Decimal("4.2"), Decimal("8.5"), Decimal("38.5")), {"collection_id": 1}, "intake_collection("),
            (correct_collection, (1, today, "EVENING", "BUFFALO", "6.0", "6.5", "9.0", "60.0"), {"collection_id": 1}, "correct_collection("),
            (void_collection, (1, "Typo"), {"collection_id": 1}, "void_collection("),
            (create_cycle, ("C1", date(2026, 12, 1), date(2026, 12, 10)), {"cycle_id": 1}, "create_cycle("),
            (close_cycle, (1,), {"cycle_id": 1}, "close_cycle("),
            (settle_cycle, (1,), {"cycle_id": 1}, "settle_cycle("),
            (generate_statement, (1, 1), {"statement_id": 1}, "generate_statement("),
            (recalculate_draft, (1,), {"statement_id": 1}, "recalculate_draft("),
            (finalize_statement, (1,), {"statement_id": 1}, "finalize_statement("),
            (record_payment, (1, "500.00", "CASH"), {"payment_id": 1}, "record_payment("),
            (reverse_payment, (1, "Wrong entry"), {"payment_id": 1}, "reverse_payment("),
            (issue_advance, (1, "CASH_ADVANCE", "1000.00"), {"advance_id": 1}, "issue_advance("),
            (cancel_advance, (1, "Mistake"), {"advance_id": 1}, "cancel_advance("),
            (record_adjustment, (1, "-200.00", "Overstated"), {"adjustment_id": 1}, "record_adjustment("),
        ]

        for fn, args, expected_row, sql_marker in cases:
            with self.subTest(procedure=fn.__name__):
                sess = _mock_session_returning(expected_row)
                res = fn(*args, session=sess)
                self.assertTrue(res.ok)
                self.assertEqual(res.data, expected_row)
                executed_sql = str(sess.execute.call_args.args[0])
                self.assertIn(sql_marker, executed_sql)

        # delete_draft returns VOID
        sess_del = MagicMock()
        res_del = delete_draft(1, session=sess_del)
        self.assertTrue(res_del.ok)
        self.assertIsNone(res_del.data)
        self.assertIn("delete_draft(", str(sess_del.execute.call_args.args[0]))

    def test_error_envelope_extracts_pg_message_and_code(self) -> None:
        orig = MagicMock()
        orig.pgcode = "23514"
        orig.diag.message_primary = "Inactive farmer 1 cannot receive new milk collections."
        err = OperationalError("SELECT ...", {}, orig)

        sess = MagicMock()
        sess.execute.side_effect = err

        res = intake_collection(
            1, date(2026, 12, 10), "MORNING", "COW", "5.0", "4.0", "8.5", "38.0",
            session=sess,
        )
        self.assertFalse(res.ok)
        self.assertEqual(res.pgcode, "23514")
        self.assertIn("Inactive farmer", res.error or "")
        self.assertFalse(res.retryable)

    @patch("services.base.get_session")
    def test_retries_on_deadlock_or_lock_timeout(self, mock_get_session: MagicMock) -> None:
        orig = MagicMock()
        orig.pgcode = "40P01"
        orig.diag.message_primary = "deadlock detected"
        deadlock_err = OperationalError("SELECT ...", {}, orig)

        sess_fail = MagicMock()
        sess_fail.execute.side_effect = deadlock_err
        sess_ok = _mock_session_returning({"ok": 1})

        mock_get_session.return_value.__enter__.side_effect = [sess_fail, sess_ok]

        res = call_proc_one("SELECT 1 AS ok", max_retries=1)
        self.assertTrue(res.ok)
        self.assertEqual(res.data, {"ok": 1})
        self.assertEqual(mock_get_session.call_count, 2)


if __name__ == "__main__":
    unittest.main()
