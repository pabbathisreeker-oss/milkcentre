"""Live read-only integration test for Phase 6F Analytics Dashboard & Reports."""

from __future__ import annotations

import unittest

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from app.analytics_helpers import (
    compute_dashboard_kpis,
    dataframe_to_csv_bytes,
    summarize_refund_overview,
)
from database import create_db_engine, create_session_factory
from services.advance_service import list_refund_states
from services.analytics import (
    build_period_report,
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
)
from services.farmer_service import list_farmers


class TestLiveAnalyticsDashboardReadOnly(unittest.TestCase):
    """Verify live read-only KPIs, reports, CSV export, and charts on dairy_milk_ledger_test."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def test_dashboard_and_reports_read_only(self) -> None:
        with self.session_factory() as db:
            try:
                collections_df = fetch_collections_df(session=db)
                statements_df = fetch_payment_statements_df(session=db)
                advances_df = fetch_advance_summary_df(session=db)
                farmers_res = list_farmers(session=db)
                refunds_res = list_refund_states(session=db)

                self.assertTrue(farmers_res.ok, farmers_res.error)
                self.assertTrue(refunds_res.ok, refunds_res.error)

                kpis = compute_dashboard_kpis(
                    collections_df,
                    farmers_res.data or [],
                    statements_df,
                    advances_df,
                )
                self.assertIn("total_milk_litres", kpis)
                self.assertIn("outstanding_advances", kpis)

                ref_summary = summarize_refund_overview(refunds_res.data or [])
                self.assertIn("total_count", ref_summary)

                report = build_period_report(collections_df, statements_df, advances_df)
                self.assertIsInstance(dataframe_to_csv_bytes(report["daily_summary"]), bytes)
                self.assertIsInstance(dataframe_to_csv_bytes(report["outstanding_balances"]), bytes)

                for fig in (
                    plot_daily_collection_trend(report["daily_summary"]),
                    plot_cow_vs_buffalo(report["milk_type_comparison"]),
                    plot_fat_snf_distribution(collections_df),
                    plot_quality_trends(report["quality_trends"]),
                    plot_top_farmers(report["farmer_rankings"]),
                    plot_outstanding_balances(report["outstanding_balances"]),
                ):
                    self.assertIsInstance(fig, Figure)
                    plt.close(fig)
            finally:
                db.rollback()


if __name__ == "__main__":
    unittest.main()
