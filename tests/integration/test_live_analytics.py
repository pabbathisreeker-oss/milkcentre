"""Live read-only integration tests for services.analytics against dairy_milk_ledger_test."""

from __future__ import annotations

import unittest

from datetime import date

import matplotlib.pyplot as plt
from matplotlib.figure import Figure

from database import create_db_engine, create_session_factory
from services.analytics import (
    analyze_fat_snf_quality,
    analyze_quality_trends,
    build_outstanding_balance_report,
    build_period_report,
    compare_milk_types,
    fetch_advance_summary_df,
    fetch_collections_df,
    fetch_payment_statements_df,
    fetch_statement_outstanding_df,
    plot_cow_vs_buffalo,
    plot_daily_collection_trend,
    plot_fat_snf_distribution,
    plot_outstanding_balances,
    plot_quality_trends,
    plot_top_farmers,
    rank_farmer_performance,
    summarize_daily_collections,
    summarize_farmer_collections,
    summarize_monthly_collections,
    summarize_payments_and_advances,
)


class TestLiveAnalyticsReadOnly(unittest.TestCase):
    """Verify read-only analytics queries and pipelines on dairy_milk_ledger_test."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = create_db_engine()
        cls.session_factory = create_session_factory(engine=cls.engine)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.engine.dispose()

    def test_read_only_analytics_pipeline(self) -> None:
        with self.session_factory() as db:
            try:
                collections_df = fetch_collections_df(session=db)
                statements_df = fetch_payment_statements_df(session=db)
                outstanding_stmts_df = fetch_statement_outstanding_df(
                    only_outstanding=True, session=db
                )
                advances_df = fetch_advance_summary_df(session=db)

                daily_df = summarize_daily_collections(collections_df)
                monthly_df = summarize_monthly_collections(collections_df)
                comp_df = compare_milk_types(collections_df)
                quality = analyze_fat_snf_quality(collections_df)
                trends_df = analyze_quality_trends(collections_df, freq="D")
                farmer_df = summarize_farmer_collections(collections_df)
                ranked_df = rank_farmer_performance(collections_df)
                pa_summary = summarize_payments_and_advances(statements_df, advances_df)
                balances_df = build_outstanding_balance_report(statements_df, advances_df)
                period_report = build_period_report(collections_df, statements_df, advances_df)

                self.assertIn("sample_count", quality)
                self.assertIn("payments", pa_summary)
                self.assertIn("advances", pa_summary)
                self.assertIn("farmer_rankings", period_report)
                self.assertIsNotNone(monthly_df)
                self.assertIsNotNone(outstanding_stmts_df)
                self.assertIsNotNone(ranked_df)

                with self.assertRaises(ValueError):
                    fetch_collections_df(
                        start_date=date(2026, 12, 10),
                        end_date=date(2026, 12, 1),
                        session=db,
                    )

                for fig in (
                    plot_daily_collection_trend(daily_df),
                    plot_cow_vs_buffalo(comp_df),
                    plot_fat_snf_distribution(collections_df),
                    plot_top_farmers(farmer_df),
                    plot_quality_trends(trends_df),
                    plot_outstanding_balances(balances_df),
                ):
                    self.assertIsInstance(fig, Figure)
                    plt.close(fig)
            finally:
                db.rollback()


if __name__ == "__main__":
    unittest.main()
