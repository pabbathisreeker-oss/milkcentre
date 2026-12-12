"""Offline unit tests for Phase 6F Analytics Dashboard & Reports UI helpers."""

from __future__ import annotations

import py_compile
import unittest
from datetime import date
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.figure import Figure

from app.analytics_helpers import (
    compute_dashboard_kpis,
    dataframe_to_csv_bytes,
    summarize_refund_overview,
)
from services.analytics import (
    build_period_report,
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
    validate_date_range,
)


class TestAnalyticsDashboardUI(unittest.TestCase):
    """Verify dashboard KPIs, refund summaries, CSV export, empty states, and charts."""

    def test_compute_dashboard_kpis_and_csv_export(self) -> None:
        today = date(2026, 12, 10)
        collections = pd.DataFrame(
            [
                {
                    "collection_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F000001",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "collection_date": pd.Timestamp("2026-12-10"),
                    "milk_type": "COW",
                    "quantity_litres": 12.0,
                    "fat_percent": 4.2,
                    "snf_percent": 8.5,
                    "total_amount": 462.0,
                },
                {
                    "collection_id": 2,
                    "farmer_id": 2,
                    "farmer_code": "F000002",
                    "full_name": "Sita",
                    "village": "Bori",
                    "collection_date": pd.Timestamp("2026-12-09"),
                    "milk_type": "BUFFALO",
                    "quantity_litres": 8.0,
                    "fat_percent": 7.0,
                    "snf_percent": 9.1,
                    "total_amount": 512.0,
                },
            ]
        )
        farmers = [
            {"farmer_id": 1, "is_active": True},
            {"farmer_id": 2, "is_active": False},
        ]
        statements = pd.DataFrame(
            [
                {
                    "statement_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F000001",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "gross_milk_amount": 462.0,
                    "advance_refund_credits": 0.0,
                    "total_deductions": 100.0,
                    "net_payable_amount": 362.0,
                    "total_paid": 200.0,
                    "remaining_payable": 162.0,
                    "payment_status": "PARTIALLY_PAID",
                }
            ]
        )
        advances = pd.DataFrame(
            [
                {
                    "advance_id": 1,
                    "farmer_id": 1,
                    "farmer_code": "F000001",
                    "full_name": "Ramesh",
                    "village": "Anand",
                    "principal_amount": 500.0,
                    "effective_principal": 500.0,
                    "finalized_deductions": 100.0,
                    "outstanding_amount": 400.0,
                    "advance_status": "PARTIALLY_SETTLED",
                }
            ]
        )

        kpis = compute_dashboard_kpis(
            collections, farmers, statements, advances, today=today
        )
        self.assertEqual(kpis["total_milk_litres"], 20.0)
        self.assertEqual(kpis["todays_milk_litres"], 12.0)
        self.assertEqual(kpis["active_farmer_count"], 1)
        self.assertEqual(kpis["cow_milk_litres"], 12.0)
        self.assertEqual(kpis["buffalo_milk_litres"], 8.0)
        self.assertEqual(kpis["total_payable_amount"], 362.0)
        self.assertEqual(kpis["total_outstanding_amount"], 162.0)
        self.assertEqual(kpis["outstanding_advances"], 400.0)

        report = build_period_report(
            collections,
            statements,
            advances,
            start_date=date(2026, 12, 1),
            end_date=date(2026, 12, 10),
        )
        csv_bytes = dataframe_to_csv_bytes(report["daily_summary"])
        csv_text = csv_bytes.decode("utf-8")
        self.assertIn("collection_date", csv_text)
        self.assertIn("total_litres", csv_text)

        for fig in (
            plot_daily_collection_trend(report["daily_summary"]),
            plot_cow_vs_buffalo(report["milk_type_comparison"]),
            plot_fat_snf_distribution(collections),
            plot_quality_trends(report["quality_trends"]),
            plot_top_farmers(report["farmer_rankings"]),
            plot_outstanding_balances(report["outstanding_balances"]),
        ):
            self.assertIsInstance(fig, Figure)
            plt.close(fig)

    def test_empty_datasets_refund_summary_and_invalid_dates(self) -> None:
        empty = pd.DataFrame()
        kpis = compute_dashboard_kpis(empty, [], empty, empty, today=date(2026, 12, 10))
        self.assertEqual(kpis["total_milk_litres"], 0.0)
        self.assertEqual(kpis["active_farmer_count"], 0)
        self.assertEqual(kpis["outstanding_advances"], 0.0)

        self.assertEqual(summarize_refund_overview([])["total_count"], 0)
        ref_summary = summarize_refund_overview(
            [
                {"refund_state": "PENDING_REFUND", "excess_recovered_amount": "250.00"},
                {"refund_state": "REFUNDED", "excess_recovered_amount": "150.00"},
            ]
        )
        self.assertEqual(ref_summary["total_count"], 2)
        self.assertEqual(ref_summary["by_state"]["PENDING_REFUND"]["amount"], 250.0)

        with self.assertRaises(ValueError):
            validate_date_range(date(2026, 12, 10), date(2026, 12, 1))

    def test_dashboard_and_analytics_pages_compile(self) -> None:
        root = Path(__file__).resolve().parent.parent
        for rel in (
            "streamlit_app.py",
            "app/analytics_helpers.py",
            "app/pages/dashboard.py",
            "app/pages/analytics.py",
        ):
            py_compile.compile(str(root / rel), doraise=True)


if __name__ == "__main__":
    unittest.main()
