"""Phase 7 End-to-End Business Workflow & Security Verification Test.

Runs inside a single rolled-back transaction against dairy_milk_ledger_test.
"""

from __future__ import annotations

import unittest
from datetime import date, timedelta
from decimal import Decimal

from sqlalchemy import text

from app.analytics_helpers import compute_dashboard_kpis, dataframe_to_csv_bytes
from database import create_db_engine, create_session_factory
from services import (
    close_cycle,
    correct_collection,
    create_cycle,
    finalize_statement,
    generate_statement,
    intake_collection,
    issue_advance,
    list_advance_balances,
    list_collections,
    list_farmers,
    list_refund_states,
    list_statement_payments,
    recalculate_draft,
    record_adjustment,
    record_payment,
    register_farmer,
    reverse_payment,
    settle_cycle,
    upsert_animals,
    void_collection,
)
from services.analytics import (
    build_period_report,
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    fetch_statement_outstanding_df,
)


class TestPhase7EndToEndWorkflow(unittest.TestCase):
    """Verify the full 18-step dairy workflow, security, and immutability."""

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

    def test_complete_end_to_end_business_workflow_and_security(self) -> None:
        # 1. Register farmer
        r_f = register_farmer(
            "E2E Test Farmer",
            "+91 99990-77777",
            "Anandpur",
            bank_account_number="123456789012",
            ifsc_code="SBIN0001234",
            session=self.db,
        )
        self.assertTrue(r_f.ok, r_f.error)
        fid = r_f.data["farmer_id"]

        # 2. Add cow/buffalo counts
        r_ani = upsert_animals(fid, 3, 2, notes="E2E herd", session=self.db)
        self.assertTrue(r_ani.ok, r_ani.error)
        self.assertEqual(r_ani.data["cow_count"], 3)
        self.assertEqual(r_ani.data["buffalo_count"], 2)

        # 3. Create open payment cycle (past isolated window)
        r_c1 = create_cycle(
            "E2E-Cycle-1",
            self.today - timedelta(days=95),
            self.today - timedelta(days=86),
            session=self.db,
        )
        self.assertTrue(r_c1.ok, r_c1.error)
        c1_id = r_c1.data["cycle_id"]

        # 4 & 5. Record morning and evening milk collections; verify qty, FAT, SNF, manual rate
        r_morn = intake_collection(
            fid,
            self.today - timedelta(days=90),
            "MORNING",
            "COW",
            Decimal("10.00"),
            Decimal("4.20"),
            Decimal("8.50"),
            Decimal("40.00"),
            remarks="Morning pour",
            session=self.db,
        )
        self.assertTrue(r_morn.ok, r_morn.error)
        self.assertEqual(r_morn.data["total_amount"], Decimal("400.00"))

        r_eve = intake_collection(
            fid,
            self.today - timedelta(days=90),
            "EVENING",
            "BUFFALO",
            Decimal("10.00"),
            Decimal("7.00"),
            Decimal("9.10"),
            Decimal("60.00"),
            remarks="Evening pour",
            session=self.db,
        )
        self.assertTrue(r_eve.ok, r_eve.error)
        self.assertEqual(r_eve.data["total_amount"], Decimal("600.00"))

        r_extra = intake_collection(
            fid,
            self.today - timedelta(days=89),
            "MORNING",
            "COW",
            Decimal("5.00"),
            Decimal("4.00"),
            Decimal("8.50"),
            Decimal("38.00"),
            remarks="To be voided",
            session=self.db,
        )
        self.assertTrue(r_extra.ok, r_extra.error)

        # 6. Correct eligible collection (evening -> 12.00 L @ 60.00 = 720.00)
        r_corr = correct_collection(
            r_eve.data["collection_id"],
            self.today - timedelta(days=90),
            "EVENING",
            "BUFFALO",
            Decimal("12.00"),
            Decimal("7.10"),
            Decimal("9.20"),
            Decimal("60.00"),
            remarks="Corrected evening",
            session=self.db,
        )
        self.assertTrue(r_corr.ok, r_corr.error)
        self.assertEqual(r_corr.data["total_amount"], Decimal("720.00"))

        # 7. Void eligible collection
        r_void = void_collection(r_extra.data["collection_id"], "Duplicate entry", session=self.db)
        self.assertTrue(r_void.ok, r_void.error)
        self.assertIsNotNone(r_void.data["voided_at"])

        # 8 (15). Issue two farmer advances for strict FIFO verification
        adv1 = issue_advance(
            fid, "CASH_ADVANCE", Decimal("300.00"),
            advance_date=self.today - timedelta(days=92), session=self.db,
        ).data["advance_id"]
        adv2 = issue_advance(
            fid, "CATTLE_FEED", Decimal("500.00"),
            advance_date=self.today - timedelta(days=91), session=self.db,
        ).data["advance_id"]

        # 9. Generate farmer statement (gross = 400 + 720 = 1120; FIFO ded = 300 + 500 = 800; net = 320)
        r_stmt = generate_statement(c1_id, fid, session=self.db)
        self.assertTrue(r_stmt.ok, r_stmt.error)
        sid = r_stmt.data["statement_id"]
        self.assertEqual(r_stmt.data["gross_milk_amount"], Decimal("1120.00"))
        self.assertEqual(r_stmt.data["total_deductions"], Decimal("800.00"))
        self.assertEqual(r_stmt.data["net_payable_amount"], Decimal("320.00"))

        # 10. Recalculate eligible draft statement (after adding another 2.00 L @ 40.00 = 80.00 -> net = 400.00)
        r_late = intake_collection(
            fid,
            self.today - timedelta(days=88),
            "EVENING",
            "COW",
            Decimal("2.00"),
            Decimal("4.10"),
            Decimal("8.50"),
            Decimal("40.00"),
            session=self.db,
        )
        self.assertTrue(r_late.ok, r_late.error)
        r_recalc = recalculate_draft(sid, session=self.db)
        self.assertTrue(r_recalc.ok, r_recalc.error)
        self.assertEqual(r_recalc.data["gross_milk_amount"], Decimal("1200.00"))
        self.assertEqual(r_recalc.data["net_payable_amount"], Decimal("400.00"))

        # 11. Finalize statement
        r_fin = finalize_statement(sid, session=self.db)
        self.assertTrue(r_fin.ok, r_fin.error)
        self.assertEqual(r_fin.data["payment_status"], "FINALIZED")

        # 12. Record partial payment (150.00)
        r_p1 = record_payment(sid, Decimal("150.00"), "CASH", payment_date=self.today, session=self.db)
        self.assertTrue(r_p1.ok, r_p1.error)

        out_mid = fetch_statement_outstanding_df(farmer_id=fid, session=self.db)
        self.assertEqual(float(out_mid.iloc[0]["remaining_payable"]), 250.0)
        self.assertEqual(out_mid.iloc[0]["payment_status"], "PARTIALLY_PAID")

        # 13. Record remaining payment (250.00)
        r_p2 = record_payment(sid, Decimal("250.00"), "UPI", payment_date=self.today, session=self.db)
        self.assertTrue(r_p2.ok, r_p2.error)

        # 14. Verify payment balances and statuses
        out_end = fetch_statement_outstanding_df(farmer_id=fid, session=self.db)
        self.assertEqual(float(out_end.iloc[0]["remaining_payable"]), 0.0)
        self.assertEqual(out_end.iloc[0]["payment_status"], "PAID")
        self.assertEqual(len(list_statement_payments(sid, session=self.db).data), 2)

        # Close and settle cycle after all statements PAID
        self.assertTrue(close_cycle(c1_id, session=self.db).ok)
        r_set = settle_cycle(c1_id, session=self.db)
        self.assertTrue(r_set.ok, r_set.error)
        self.assertEqual(r_set.data["status"], "PAID")

        # 16 & 17. Verify FIFO deductions, advance balances, and adjustment -> refund states
        bals = list_advance_balances(farmer_id=fid, session=self.db).data
        self.assertTrue(all(b["advance_status"] == "SETTLED" for b in bals))

        # Overstated adv2: principal 500 -> adjustment -150 -> effective 350 < 500 deducted -> 150 PENDING_REFUND
        r_adj = record_adjustment(adv2, Decimal("-150.00"), "Actual feed cost was 350", session=self.db)
        self.assertTrue(r_adj.ok, r_adj.error)
        self.assertEqual(r_adj.data["excess_recovered_amount"], Decimal("150.00"))
        refs = list_refund_states(farmer_id=fid, session=self.db).data
        self.assertEqual(refs[0]["refund_state"], "PENDING_REFUND")

        # 18. Verify analytics and reports reflect actual DB records
        coll_df = fetch_collections_df(farmer_id=fid, session=self.db)
        stmt_df = fetch_payment_statements_df(farmer_id=fid, session=self.db)
        adv_df = fetch_advance_summary_df(farmer_id=fid, session=self.db)
        farmers = list_farmers(session=self.db).data

        kpis = compute_dashboard_kpis(coll_df, farmers, stmt_df, adv_df, today=self.today)
        self.assertEqual(kpis["cow_milk_litres"], 12.0)
        self.assertEqual(kpis["buffalo_milk_litres"], 12.0)
        self.assertEqual(kpis["total_payable_amount"], 400.0)
        self.assertEqual(kpis["total_outstanding_amount"], 0.0)

        report = build_period_report(coll_df, stmt_df, adv_df)
        csv_bytes = dataframe_to_csv_bytes(report["farmer_rankings"])
        self.assertIn(b"E2E Test Farmer", csv_bytes)

        # 19. Historical immutability & security checks
        sp1 = self.db.begin_nested()
        r_bad_corr = correct_collection(
            r_morn.data["collection_id"],
            self.today - timedelta(days=90),
            "MORNING",
            "COW",
            Decimal("99.00"),
            Decimal("4.20"),
            Decimal("8.50"),
            Decimal("40.00"),
            session=self.db,
        )
        sp1.rollback()
        self.assertFalse(r_bad_corr.ok)

        sp2 = self.db.begin_nested()
        r_bad_rev = reverse_payment(r_p2.data["payment_id"], "Cannot reverse PAID", session=self.db)
        sp2.rollback()
        self.assertFalse(r_bad_rev.ok)

        # Verify dairy_app cannot INSERT directly
        sp3 = self.db.begin_nested()
        with self.assertRaises(Exception):
            self.db.execute(text("SET LOCAL ROLE dairy_app"))
            self.db.execute(
                text("INSERT INTO farmers (full_name, phone_number, village) VALUES ('X', '9999999998', 'V')")
            )
        sp3.rollback()


if __name__ == "__main__":
    unittest.main()
