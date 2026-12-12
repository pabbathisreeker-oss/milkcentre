"""Live integration test for Phase 6D Payment Cycle & Statement workflow."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from app.payment_helpers import summarize_statement_collections
from database import create_db_engine, create_session_factory
from services.collection_service import intake_collection, list_collections
from services.farmer_service import register_farmer
from services.payment_service import (
    close_cycle,
    create_cycle,
    delete_draft,
    finalize_statement,
    generate_statement,
    list_cycles,
    list_statements,
    recalculate_draft,
    record_payment,
    settle_cycle,
)


class TestLivePaymentsAndStatementsFlow(unittest.TestCase):
    """Verify cycles, statement generation/recalc/delete/finalize, and breakdown."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def setUp(self) -> None:
        self.db = self.session_factory()
        self.today: date = self.db.execute(text("SELECT business_today()")).scalar_one()

    def tearDown(self) -> None:
        self.db.rollback()
        self.db.close()

    def test_cycle_and_statement_lifecycle(self) -> None:
        f_res = register_farmer("Phase6D Farmer", "9999033333", "Anand", session=self.db)
        self.assertTrue(f_res.ok, f_res.error)
        fid = f_res.data["farmer_id"]

        c_res = create_cycle(
            "P6D-Cycle",
            self.today - timedelta(days=75),
            self.today - timedelta(days=66),
            session=self.db,
        )
        self.assertTrue(c_res.ok, c_res.error)
        cid = c_res.data["cycle_id"]

        cycles = list_cycles(session=self.db)
        self.assertTrue(cycles.ok)
        self.assertTrue(any(c["cycle_id"] == cid for c in cycles.data))

        # Two collections (COW + BUFFALO)
        self.assertTrue(
            intake_collection(
                fid, self.today - timedelta(days=70), "MORNING", "COW",
                Decimal("10.00"), Decimal("4.00"), Decimal("8.50"), Decimal("38.00"),
                session=self.db,
            ).ok
        )
        self.assertTrue(
            intake_collection(
                fid, self.today - timedelta(days=70), "EVENING", "BUFFALO",
                Decimal("10.00"), Decimal("7.00"), Decimal("9.10"), Decimal("62.00"),
                session=self.db,
            ).ok
        )

        # Generate -> Recalculate -> Delete -> Re-generate
        s1 = generate_statement(cid, fid, session=self.db)
        self.assertTrue(s1.ok, s1.error)
        self.assertTrue(recalculate_draft(s1.data["statement_id"], session=self.db).ok)
        self.assertTrue(delete_draft(s1.data["statement_id"], session=self.db).ok)

        s2 = generate_statement(cid, fid, session=self.db)
        self.assertTrue(s2.ok, s2.error)
        sid = s2.data["statement_id"]

        # Statement breakdown
        colls = list_collections(farmer_id=fid, session=self.db)
        self.assertTrue(colls.ok)
        breakdown = summarize_statement_collections(colls.data, sid)
        self.assertEqual(breakdown["cow_litres"], Decimal("10.00"))
        self.assertEqual(breakdown["buffalo_litres"], Decimal("10.00"))
        self.assertEqual(breakdown["avg_fat"], 5.5)

        # Finalize -> Pay -> Close Cycle -> Settle Cycle
        fin = finalize_statement(sid, session=self.db)
        self.assertTrue(fin.ok, fin.error)
        self.assertEqual(fin.data["payment_status"], "FINALIZED")

        stmts = list_statements(cycle_id=cid, farmer_id=fid, session=self.db)
        self.assertTrue(stmts.ok)
        self.assertEqual(len(stmts.data), 1)

        pay = record_payment(sid, Decimal("1000.00"), "CASH", payment_date=self.today, session=self.db)
        self.assertTrue(pay.ok, pay.error)

        closed = close_cycle(cid, session=self.db)
        self.assertTrue(closed.ok, closed.error)
        settled = settle_cycle(cid, session=self.db)
        self.assertTrue(settled.ok, settled.error)
        self.assertEqual(settled.data["status"], "PAID")


if __name__ == "__main__":
    unittest.main()
