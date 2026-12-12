"""Offline unit tests for Centre Performance Report data assembly and PDF export."""

from __future__ import annotations

import py_compile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from services.analytics.centre_report import (
    build_centre_performance_data,
    render_centre_performance_pdf,
)


class TestCentrePerformanceReport(unittest.TestCase):
    """Verify period calculations, empty-range handling, and ReportLab PDF generation."""

    def test_invalid_date_range_raises(self) -> None:
        with self.assertRaises(ValueError):
            build_centre_performance_data(
                from_date=date(2026, 12, 10),
                to_date=date(2026, 12, 1),
                collections_df=pd.DataFrame(),
                farmers=[],
                statements_df=pd.DataFrame(),
                advances_df=pd.DataFrame(),
                cycles=[],
                refunds=[],
            )

    def test_empty_period_distinguishes_zero_and_unavailable(self) -> None:
        report = build_centre_performance_data(
            from_date=date(2026, 1, 1),
            to_date=date(2026, 1, 10),
            collections_df=pd.DataFrame(),
            farmers=[
                {"farmer_id": 1, "is_active": True, "village": "Anand"},
                {"farmer_id": 2, "is_active": False, "village": "Kaira"},
            ],
            statements_df=pd.DataFrame(),
            advances_df=pd.DataFrame(),
            cycles=[],
            refunds=[],
            generated_at=datetime(2026, 1, 11, 9, 0, tzinfo=ZoneInfo("Asia/Kolkata")),
        )
        self.assertEqual(report["overview"]["total_farmers"], 2)
        self.assertEqual(report["overview"]["active_farmers"], 1)
        self.assertEqual(report["overview"]["villages_count"], 2)
        self.assertEqual(report["collections"]["total_litres"], 0.0)
        self.assertIsNone(report["collections"]["avg_per_collection_day"])
        self.assertIsNone(report["quality"]["weighted_avg_fat"])
        self.assertIsNone(report["quality"]["weighted_avg_snf"])

        pdf_bytes = render_centre_performance_pdf(report)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 1000)

    def test_full_period_calculations_and_pdf_bytes(self) -> None:
        collections_df = pd.DataFrame(
            [
                {
                    "collection_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F-001",
                    "full_name": "Ramesh Patel",
                    "village": "Anand",
                    "collection_date": pd.Timestamp("2026-12-01"),
                    "shift": "MORNING",
                    "milk_type": "COW",
                    "quantity_litres": 10.0,
                    "fat_percent": 4.0,
                    "snf_percent": 8.5,
                    "applied_rate_per_litre": 40.0,
                    "total_amount": 400.0,
                },
                {
                    "collection_id": 2,
                    "farmer_id": 2,
                    "farmer_code": "F-002",
                    "full_name": "Sita Devi",
                    "village": "Kaira",
                    "collection_date": pd.Timestamp("2026-12-02"),
                    "shift": "EVENING",
                    "milk_type": "BUFFALO",
                    "quantity_litres": 20.0,
                    "fat_percent": 7.0,
                    "snf_percent": 9.0,
                    "applied_rate_per_litre": 60.0,
                    "total_amount": 1200.0,
                },
            ]
        )
        statements_df = pd.DataFrame(
            [
                {
                    "statement_id": 10,
                    "cycle_id": 1,
                    "start_date": date(2026, 12, 1),
                    "end_date": date(2026, 12, 10),
                    "gross_milk_amount": 1600.0,
                    "advance_refund_credits": 0.0,
                    "total_deductions": 200.0,
                    "net_payable_amount": 1400.0,
                    "total_paid": 1000.0,
                    "remaining_payable": 400.0,
                    "payment_status": "PARTIALLY_PAID",
                }
            ]
        )
        advances_df = pd.DataFrame(
            [
                {
                    "advance_id": 5,
                    "advance_date": date(2026, 12, 1),
                    "principal_amount": 500.0,
                    "effective_principal": 500.0,
                    "finalized_deductions": 200.0,
                    "outstanding_amount": 300.0,
                    "advance_status": "PARTIALLY_SETTLED",
                },
                {
                    "advance_id": 6,
                    "advance_date": date(2026, 12, 2),
                    "principal_amount": 100.0,
                    "effective_principal": 100.0,
                    "finalized_deductions": 0.0,
                    "outstanding_amount": 0.0,
                    "advance_status": "CANCELLED",
                },
            ]
        )
        cycles = [
            {"cycle_id": 1, "start_date": date(2026, 12, 1), "end_date": date(2026, 12, 10), "status": "OPEN"}
        ]
        refunds = [{"refund_state": "PENDING_REFUND", "excess_recovered_amount": 150.0}]

        report = build_centre_performance_data(
            from_date=date(2026, 12, 1),
            to_date=date(2026, 12, 10),
            collections_df=collections_df,
            farmers=[
                {"farmer_id": 1, "is_active": True, "village": "Anand"},
                {"farmer_id": 2, "is_active": True, "village": "Kaira"},
            ],
            statements_df=statements_df,
            advances_df=advances_df,
            cycles=cycles,
            refunds=refunds,
        )

        self.assertEqual(report["collections"]["total_litres"], 30.0)
        self.assertEqual(report["collections"]["morning_litres"], 10.0)
        self.assertEqual(report["collections"]["evening_litres"], 20.0)
        self.assertEqual(report["collections"]["avg_per_collection_day"], 15.0)
        self.assertEqual(report["quality"]["weighted_avg_fat"], 6.0)
        self.assertEqual(report["financials"]["period_collection_value"], 1600.0)
        self.assertEqual(report["financials"]["pending_payments"], 400.0)
        self.assertEqual(report["advances_refunds"]["cancelled_count"], 1)
        self.assertEqual(report["advances_refunds"]["outstanding_amount"], 300.0)
        self.assertEqual(report["advances_refunds"]["pending_refund_amount"], 150.0)
        self.assertEqual(report["cycles_summary"]["open_cycles"], 1)
        self.assertEqual(report["cycles_summary"]["partially_paid_statements"], 1)

        pdf_bytes = render_centre_performance_pdf(report)
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 5000)

    def test_files_compile_cleanly(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "services/analytics/centre_report.py",
            "app/pages/centre_report.py",
            "streamlit_app.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
