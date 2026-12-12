"""Offline unit tests for Stage 5 Dashboard IST shift, metrics, deltas, and empty-today states."""

from __future__ import annotations

import py_compile
import unittest
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from app.analytics_helpers import (
    LARGE_ADVANCE_THRESHOLD,
    compute_stage5_dashboard_metrics,
    get_ist_today_and_shift,
)


class TestStage5Dashboard(unittest.TestCase):
    """Verify IST shift detection, Stage 5 KPIs, deltas, and empty-today behavior."""

    def test_get_ist_today_and_shift(self) -> None:
        # 06:00 UTC = 11:30 IST -> MORNING
        d_m, s_m = get_ist_today_and_shift(datetime(2026, 12, 12, 6, 0, tzinfo=timezone.utc))
        self.assertEqual(d_m, date(2026, 12, 12))
        self.assertEqual(s_m, "MORNING")

        # 06:35 UTC = 12:05 IST -> EVENING
        d_e, s_e = get_ist_today_and_shift(datetime(2026, 12, 12, 6, 35, tzinfo=timezone.utc))
        self.assertEqual(d_e, date(2026, 12, 12))
        self.assertEqual(s_e, "EVENING")

    def test_empty_today_hides_fake_deltas_and_computes_attention(self) -> None:
        today = date(2026, 12, 12)
        metrics = compute_stage5_dashboard_metrics(
            today_ist=today,
            collections_df=pd.DataFrame(),
            farmers=[
                {"farmer_id": 1, "is_active": True},
                {"farmer_id": 2, "is_active": True},
            ],
            statements_df=pd.DataFrame(),
            advances_df=pd.DataFrame(),
            cycles=[],
        )
        self.assertEqual(metrics["today_litres"], 0.0)
        self.assertIsNone(metrics["litres_delta"])
        self.assertIsNone(metrics["today_fat"])
        self.assertIsNone(metrics["quality_delta"])
        self.assertEqual(metrics["delivered_active_today"], 0)
        self.assertEqual(metrics["active_farmers"], 2)
        self.assertEqual(metrics["attention"]["no_delivery_today_count"], 2)

    def test_deltas_attention_and_cycle_card_with_real_rows(self) -> None:
        today = date(2026, 12, 12)
        yesterday = date(2026, 12, 11)
        collections_df = pd.DataFrame(
            [
                {
                    "collection_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F-001",
                    "full_name": "Ramesh",
                    "collection_date": pd.Timestamp(yesterday),
                    "collected_at": pd.Timestamp("2026-12-11 07:00:00"),
                    "shift": "MORNING",
                    "milk_type": "COW",
                    "quantity_litres": 10.0,
                    "fat_percent": 4.0,
                    "snf_percent": 8.4,
                    "applied_rate_per_litre": 40.0,
                    "total_amount": 400.0,
                },
                {
                    "collection_id": 2,
                    "farmer_id": 1,
                    "farmer_code": "F-001",
                    "full_name": "Ramesh",
                    "collection_date": pd.Timestamp(today),
                    "collected_at": pd.Timestamp("2026-12-12 07:30:00"),
                    "shift": "MORNING",
                    "milk_type": "COW",
                    "quantity_litres": 15.0,
                    "fat_percent": 4.5,
                    "snf_percent": 8.6,
                    "applied_rate_per_litre": 42.0,
                    "total_amount": 630.0,
                },
            ]
        )
        statements_df = pd.DataFrame(
            [
                {
                    "statement_id": 10,
                    "cycle_id": 1,
                    "gross_milk_amount": 1030.0,
                    "advance_refund_credits": 0.0,
                    "total_deductions": 0.0,
                    "net_payable_amount": 1030.0,
                    "total_paid": 400.0,
                    "remaining_payable": 630.0,
                    "payment_status": "PARTIALLY_PAID",
                },
                {
                    "statement_id": 11,
                    "cycle_id": 1,
                    "gross_milk_amount": 200.0,
                    "advance_refund_credits": 0.0,
                    "total_deductions": 0.0,
                    "net_payable_amount": 200.0,
                    "total_paid": 0.0,
                    "remaining_payable": 200.0,
                    "payment_status": "DRAFT",
                },
            ]
        )
        advances_df = pd.DataFrame(
            [
                {
                    "advance_id": 1,
                    "farmer_id": 2,
                    "principal_amount": LARGE_ADVANCE_THRESHOLD + 500.0,
                    "effective_principal": LARGE_ADVANCE_THRESHOLD + 500.0,
                    "finalized_deductions": 0.0,
                    "outstanding_amount": LARGE_ADVANCE_THRESHOLD + 500.0,
                    "advance_status": "OPEN",
                }
            ]
        )
        cycles = [
            {
                "cycle_id": 1,
                "cycle_name": "Dec Cycle",
                "start_date": date(2026, 12, 1),
                "end_date": date(2026, 12, 15),
                "status": "OPEN",
            }
        ]
        metrics = compute_stage5_dashboard_metrics(
            today_ist=today,
            collections_df=collections_df,
            farmers=[
                {"farmer_id": 1, "is_active": True},
                {"farmer_id": 2, "is_active": True},
            ],
            statements_df=statements_df,
            advances_df=advances_df,
            cycles=cycles,
        )
        self.assertEqual(metrics["today_litres"], 15.0)
        self.assertIsNotNone(metrics["litres_delta"])
        self.assertIn("+5.00 L", metrics["litres_delta"])
        self.assertIsNotNone(metrics["quality_delta"])
        self.assertEqual(metrics["attention"]["open_cycle_days_left"], 3)
        self.assertEqual(metrics["attention"]["draft_count"], 1)
        self.assertEqual(metrics["attention"]["finalized_unpaid_count"], 1)
        self.assertEqual(metrics["attention"]["large_advance_count"], 1)
        self.assertEqual(metrics["cycle_card"]["paid"], 400.0)
        self.assertEqual(len(metrics["recent_df"]), 2)

    def test_stage5_files_compile_cleanly(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "app/dashboard_cache.py",
            "app/pages/dashboard.py",
            "app/pages/login.py",
            "app/theme.py",
            "streamlit_app.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
