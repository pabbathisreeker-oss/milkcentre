"""Live integration tests for all 18 service wrappers against dairy_milk_ledger_test.

Every test executes inside an outer transaction that rolls back in tearDown,
leaving dairy_milk_ledger_test completely clean.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from database import create_db_engine, create_session_factory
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
    list_advance_balances,
    list_refund_states,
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


class TestLiveServices(unittest.TestCase):
    """End-to-end verification of all 18 stored-procedure wrappers."""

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

    def _call_expecting_error(self, fn, *args, **kwargs):
        sp = self.db.begin_nested()
        res = fn(*args, session=self.db, **kwargs)
        sp.rollback()
        self.assertFalse(res.ok, f"Expected error from {fn.__name__}, but got ok=True")
        return res

    def test_all_18_procedures_and_error_guards(self) -> None:
        # 1. register_farmer + duplicate phone error
        r_f1 = register_farmer("Svc Farmer One", "+91 99990-00001", "Anand", session=self.db)
        self.assertTrue(r_f1.ok, r_f1.error)
        f1_id = r_f1.data["farmer_id"]

        r_dup = self._call_expecting_error(register_farmer, "Dup", "9999000001", "Anand")
        self.assertEqual(r_dup.pgcode, "23505")

        # 2. update_farmer
        r_upd = update_farmer(
            f1_id, "Svc Farmer One Updated", "9999000002", "Anandpur",
            bank_account_number="1234567890", ifsc_code="SBIN0001234",
            is_active=True, session=self.db,
        )
        self.assertTrue(r_upd.ok, r_upd.error)
        self.assertEqual(r_upd.data["farmer_code"], r_f1.data["farmer_code"])

        # 3. upsert_animals + negative error
        r_ani = upsert_animals(f1_id, 3, 2, notes="Test herd", session=self.db)
        self.assertTrue(r_ani.ok, r_ani.error)
        self._call_expecting_error(upsert_animals, f1_id, -1, 0)

        # 4. create_cycle (two past non-overlapping windows) + overlap error
        r_c1 = create_cycle("Svc-Test-C1", self.today - timedelta(days=60), self.today - timedelta(days=51), session=self.db)
        self.assertTrue(r_c1.ok, r_c1.error)
        c1_id = r_c1.data["cycle_id"]

        r_c2 = create_cycle("Svc-Test-C2", self.today - timedelta(days=50), self.today - timedelta(days=41), session=self.db)
        self.assertTrue(r_c2.ok, r_c2.error)
        c2_id = r_c2.data["cycle_id"]

        r_ov = self._call_expecting_error(
            create_cycle,
            "Svc-Test-Overlap",
            self.today - timedelta(days=55),
            self.today - timedelta(days=45),
        )
        self.assertEqual(r_ov.pgcode, "23P01")

        # 5. intake_collection + future-date error
        r_col1 = intake_collection(
            f1_id, self.today - timedelta(days=58), "MORNING", "COW",
            "10.00", "4.20", "8.50", "40.00", remarks="Pour 1", session=self.db,
        )
        self.assertTrue(r_col1.ok, r_col1.error)
        col1_id = r_col1.data["collection_id"]
        self.assertEqual(r_col1.data["total_amount"], Decimal("400.00"))

        r_col2 = intake_collection(
            f1_id, self.today - timedelta(days=58), "MORNING", "COW",
            "5.00", "4.50", "8.60", "42.00", remarks="Pour 2", session=self.db,
        )
        self.assertTrue(r_col2.ok, r_col2.error)
        col2_id = r_col2.data["collection_id"]

        self._call_expecting_error(
            intake_collection,
            f1_id,
            self.today + timedelta(days=1),
            "MORNING",
            "COW",
            "5.00",
            "4.00",
            "8.50",
            "40.00",
        )

        # 6. correct_collection
        r_corr = correct_collection(
            col2_id, self.today - timedelta(days=57), "EVENING", "BUFFALO",
            "10.00", "6.50", "9.00", "60.00", remarks="Corrected", session=self.db,
        )
        self.assertTrue(r_corr.ok, r_corr.error)
        self.assertEqual(r_corr.data["total_amount"], Decimal("600.00"))

        # 7. issue_advance + cancel_advance
        r_adv1 = issue_advance(
            f1_id, "CASH_ADVANCE", "1500.00",
            advance_date=self.today - timedelta(days=56), notes="Adv 1", session=self.db,
        )
        self.assertTrue(r_adv1.ok, r_adv1.error)
        adv1_id = r_adv1.data["advance_id"]

        r_adv_unused = issue_advance(
            f1_id, "OTHER", "200.00",
            advance_date=self.today - timedelta(days=55), notes="Unused", session=self.db,
        )
        self.assertTrue(r_adv_unused.ok, r_adv_unused.error)
        r_can = cancel_advance(r_adv_unused.data["advance_id"], "Cancelled unused", session=self.db)
        self.assertTrue(r_can.ok, r_can.error)

        # 8. generate_statement + recalculate_draft + delete_draft
        r_stmt_tmp = generate_statement(c1_id, f1_id, session=self.db)
        self.assertTrue(r_stmt_tmp.ok, r_stmt_tmp.error)
        r_recalc = recalculate_draft(r_stmt_tmp.data["statement_id"], session=self.db)
        self.assertTrue(r_recalc.ok, r_recalc.error)
        r_del = delete_draft(r_stmt_tmp.data["statement_id"], session=self.db)
        self.assertTrue(r_del.ok, r_del.error)

        # Void col1, re-generate Cycle 1 (gross = 600.00 <= 1500.00 -> net = 0.00), finalize -> PAID
        r_void = void_collection(col1_id, "Voiding pour 1", session=self.db)
        self.assertTrue(r_void.ok, r_void.error)

        r_s1 = generate_statement(c1_id, f1_id, session=self.db)
        self.assertTrue(r_s1.ok, r_s1.error)
        s1_id = r_s1.data["statement_id"]
        self.assertEqual(r_s1.data["net_payable_amount"], Decimal("0.00"))

        r_fin1 = finalize_statement(s1_id, session=self.db)
        self.assertTrue(r_fin1.ok, r_fin1.error)
        self.assertEqual(r_fin1.data["payment_status"], "PAID")

        # 9. record_adjustment creating excess recovery (1500 - 1200 = 300 effective < 600 deducted -> 300 refund)
        r_adj = record_adjustment(adv1_id, "-1200.00", "Actual advance was 300", session=self.db)
        self.assertTrue(r_adj.ok, r_adj.error)
        self.assertEqual(r_adj.data["excess_recovered_amount"], Decimal("300.00"))

        r_bals = list_advance_balances(farmer_id=f1_id, session=self.db)
        self.assertTrue(r_bals.ok)
        r_refs = list_refund_states(farmer_id=f1_id, session=self.db)
        self.assertTrue(r_refs.ok)

        # 10. Cycle 2 collection -> generate -> finalize -> partial payment -> reverse -> full payment
        r_c2_col = intake_collection(
            f1_id, self.today - timedelta(days=48), "MORNING", "COW",
            "10.00", "4.00", "8.50", "40.00", session=self.db,
        )
        self.assertTrue(r_c2_col.ok, r_c2_col.error)

        r_s2 = generate_statement(c2_id, f1_id, session=self.db)
        self.assertTrue(r_s2.ok, r_s2.error)
        s2_id = r_s2.data["statement_id"]
        self.assertEqual(r_s2.data["net_payable_amount"], Decimal("700.00"))  # 400 + 300 refund

        r_fin2 = finalize_statement(s2_id, session=self.db)
        self.assertTrue(r_fin2.ok, r_fin2.error)
        self.assertEqual(r_fin2.data["payment_status"], "FINALIZED")

        r_p1 = record_payment(s2_id, "200.00", "CASH", payment_date=self.today - timedelta(days=40), session=self.db)
        self.assertTrue(r_p1.ok, r_p1.error)

        self._call_expecting_error(record_payment, s2_id, "600.00", "UPI")

        r_rev = reverse_payment(r_p1.data["payment_id"], "Wrong amount", session=self.db)
        self.assertTrue(r_rev.ok, r_rev.error)

        r_p2 = record_payment(
            s2_id,
            "700.00",
            "BANK_TRANSFER",
            payment_date=self.today - timedelta(days=39),
            transaction_reference="NEFT-1",
            session=self.db,
        )
        self.assertTrue(r_p2.ok, r_p2.error)

        # 11. close_cycle & settle_cycle on Cycle 1
        r_close1 = close_cycle(c1_id, session=self.db)
        self.assertTrue(r_close1.ok, r_close1.error)
        r_settle1 = settle_cycle(c1_id, session=self.db)
        self.assertTrue(r_settle1.ok, r_settle1.error)
        self.assertEqual(r_settle1.data["status"], "PAID")


if __name__ == "__main__":
    unittest.main()
