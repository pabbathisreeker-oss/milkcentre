"""Live integration test for Phase 6E Statement Payments & Farmer Advances."""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from database import create_db_engine, create_session_factory
from services.advance_service import (
    cancel_advance,
    issue_advance,
    list_advance_balances,
    list_refund_states,
    record_adjustment,
)
from services.analytics.queries import fetch_statement_outstanding_df
from services.collection_service import intake_collection
from services.farmer_service import register_farmer
from services.payment_service import (
    create_cycle,
    finalize_statement,
    generate_statement,
    list_statement_payments,
    record_payment,
    reverse_payment,
)


class TestLiveTransactionsFlow(unittest.TestCase):
    """Verify payments, reversals, advances, cancellations, adjustments, and refunds."""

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

    def test_payments_reversals_advances_and_refunds_flow(self) -> None:
        fid = register_farmer("Phase6E Farmer", "9999044444", "Anand", session=self.db).data["farmer_id"]

        c1 = create_cycle(
            "P6E-C1", self.today - timedelta(days=85), self.today - timedelta(days=76), session=self.db
        ).data["cycle_id"]
        c2 = create_cycle(
            "P6E-C2", self.today - timedelta(days=75), self.today - timedelta(days=66), session=self.db
        ).data["cycle_id"]

        # Issue advance & unused advance (cancel unused)
        adv_id = issue_advance(
            fid, "CASH_ADVANCE", Decimal("1000.00"),
            advance_date=self.today - timedelta(days=80), session=self.db,
        ).data["advance_id"]
        adv_cancel_id = issue_advance(
            fid, "OTHER", Decimal("250.00"),
            advance_date=self.today - timedelta(days=79), session=self.db,
        ).data["advance_id"]
        self.assertTrue(cancel_advance(adv_cancel_id, "Not needed", session=self.db).ok)

        # Cycle 1: 800 milk - 800 advance = 0 net -> PAID
        self.assertTrue(
            intake_collection(
                fid, self.today - timedelta(days=80), "MORNING", "COW",
                Decimal("20.00"), Decimal("4.00"), Decimal("8.50"), Decimal("40.00"),
                session=self.db,
            ).ok
        )
        s1_id = generate_statement(c1, fid, session=self.db).data["statement_id"]
        self.assertEqual(finalize_statement(s1_id, session=self.db).data["payment_status"], "PAID")

        # Adjust advance by -500 -> effective = 500, finalized ded = 800 -> excess = 300 PENDING_REFUND
        adj = record_adjustment(adv_id, Decimal("-500.00"), "Actual was 500", session=self.db)
        self.assertTrue(adj.ok, adj.error)
        self.assertEqual(adj.data["excess_recovered_amount"], Decimal("300.00"))

        bals = list_advance_balances(farmer_id=fid, session=self.db)
        self.assertTrue(bals.ok)
        refs = list_refund_states(farmer_id=fid, session=self.db)
        self.assertTrue(refs.ok)
        self.assertTrue(any(r["refund_state"] == "PENDING_REFUND" for r in refs.data))

        # Cycle 2: 400 milk + 300 refund = 700 net payable
        self.assertTrue(
            intake_collection(
                fid, self.today - timedelta(days=70), "MORNING", "COW",
                Decimal("10.00"), Decimal("4.00"), Decimal("8.50"), Decimal("40.00"),
                session=self.db,
            ).ok
        )
        s2_id = generate_statement(c2, fid, session=self.db).data["statement_id"]
        self.assertEqual(finalize_statement(s2_id, session=self.db).data["net_payable_amount"], Decimal("700.00"))

        # Check outstanding statements query
        out_df = fetch_statement_outstanding_df(farmer_id=fid, only_outstanding=True, session=self.db)
        self.assertEqual(len(out_df), 1)
        self.assertEqual(float(out_df.iloc[0]["remaining_payable"]), 700.0)

        # Partial payment -> Reverse -> Full payment
        p1 = record_payment(s2_id, Decimal("300.00"), "CASH", payment_date=self.today, session=self.db)
        self.assertTrue(p1.ok, p1.error)
        self.assertTrue(reverse_payment(p1.data["payment_id"], "Wrong amount", session=self.db).ok)
        p2 = record_payment(s2_id, Decimal("700.00"), "UPI", payment_date=self.today, transaction_reference="UPI-1", session=self.db)
        self.assertTrue(p2.ok, p2.error)

        hist = list_statement_payments(s2_id, session=self.db)
        self.assertTrue(hist.ok)
        self.assertEqual(len(hist.data), 2)

        refs_after = list_refund_states(farmer_id=fid, session=self.db)
        self.assertTrue(any(r["refund_state"] == "REFUNDED" for r in refs_after.data))


if __name__ == "__main__":
    unittest.main()
